"""Request boundaries, security audit transactions and browser principals."""

import hmac
from collections.abc import Iterator
from dataclasses import dataclass
from hashlib import sha256
from typing import Annotated, Never
from uuid import UUID, uuid4

from fastapi import Depends, HTTPException, Request
from sqlalchemy import func, insert, select, text
from sqlalchemy.orm import Session
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from repomind.config import Settings
from repomind.models import AuditEvent, LoginSession, User


class BodyLimit:
    """Bound actual incoming bytes, including requests without Content-Length."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        body = bytearray()
        while True:
            msg = await receive()
            if msg["type"] == "http.disconnect":
                return
            if len(body) + len(msg.get("body", b"")) > 65536:
                from repomind.api import problem

                await problem(Request(scope), HTTPException(413))(scope, receive, send)
                return
            body.extend(msg.get("body", b""))
            if not msg.get("more_body"):
                break
        delivered = False

        async def replay() -> Message:
            nonlocal delivered
            if delivered:
                return await receive()
            delivered = True
            return {"type": "http.request", "body": bytes(body), "more_body": False}

        await self.app(scope, replay, send)


def get_session(request: Request) -> Iterator[Session]:
    with Session(request.app.state.engine, expire_on_commit=False) as session:
        yield session


DB = Annotated[Session, Depends(get_session)]


def config(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def bind(db: Session, key: str, value: str | UUID) -> None:
    db.execute(
        text("SELECT set_config(:key, :value, true)"),
        {"key": f"rm.{key}", "value": str(value)},
    )


def digest(value: str) -> str:
    return sha256(value.encode()).hexdigest()


def csrf(token: str) -> str:
    return hmac.new(token.encode(), b"repomind:csrf:v1", sha256).hexdigest()


def audit(
    db: Session,
    request: Request,
    action: str,
    actor: UUID | None = None,
    repo: UUID | None = None,
    resource: UUID | None = None,
    *,
    denied: bool = False,
) -> None:
    db.execute(
        insert(AuditEvent).values(
            id=uuid4(),
            actor_id=actor,
            repo_id=repo,
            resource_id=resource,
            action=action,
            decision="deny" if denied else "allow",
            request_id=UUID(request.state.request_id),
        )
    )


def deny(
    db: Session,
    request: Request,
    status: int,
    action: str,
    actor: UUID | None = None,
    resource: UUID | None = None,
) -> Never:
    # Do not commit any partially completed mutation when recording a denial.
    db.rollback()
    if actor:
        bind(db, "actor", actor)
    audit(db, request, action, actor, resource=resource, denied=True)
    db.commit()
    raise HTTPException(
        status, headers={"Retry-After": "60"} if status == 429 else None
    )


def check_origin(request: Request, db: Session) -> None:
    url = config(request).web_origin
    origins = {str(url).rstrip("/")}
    if url.scheme == "http":
        origins.update(
            f"http://{host}:{url.port}" for host in ("localhost", "127.0.0.1")
        )
    if request.headers.get("origin") not in origins:
        deny(db, request, 403, "origin.rejected")
    if (
        request.method in ("POST", "PUT", "PATCH")
        and request.headers.get("content-type", "").split(";")[0].strip().lower()
        != "application/json"
    ):
        raise HTTPException(415)


@dataclass(frozen=True)
class Principal:
    user: User
    session: LoginSession
    csrf_token: str


def current(request: Request, db: DB) -> Principal:
    if "authorization" in request.headers:
        deny(db, request, 401, "credential.unsupported")
    token = request.cookies.get(config(request).cookie_name)
    if not token:
        raise HTTPException(401)
    bind(db, "session", digest(token))
    query = select(LoginSession).where(
        LoginSession.token_digest == digest(token),
        LoginSession.revoked_at.is_(None),
        LoginSession.expires_at > func.now(),
    )
    if request.method == "DELETE" and request.url.path.endswith("/sessions/current"):
        query = query.with_for_update()
    else:
        query = query.with_for_update(read=True)
    session = db.scalar(query)
    if not session:
        raise HTTPException(401)
    bind(db, "actor", session.user_id)
    user = db.get(User, session.user_id)
    if not user or user.disabled_at:
        raise HTTPException(401)
    expected = csrf(token)
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        check_origin(request, db)
        supplied = request.headers.get("x-csrf-token", "")
        if not hmac.compare_digest(expected.encode(), supplied.encode()):
            deny(db, request, 403, "csrf.rejected", user.id)
    return Principal(user, session, expected)


Actor = Annotated[Principal, Depends(current)]
