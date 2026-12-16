"""Opaque browser sessions and rate-limited account enrollment."""

from datetime import UTC, datetime, timedelta
from secrets import token_urlsafe
from threading import BoundedSemaphore
from uuid import UUID, uuid4

from argon2 import PasswordHasher, Type
from argon2.exceptions import VerificationError
from email_validator import EmailNotValidError, validate_email
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator
from redis import Redis
from sqlalchemy import func, insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from repomind.models import LoginSession, User
from repomind.security import (
    DB,
    Actor,
    audit,
    bind,
    check_origin,
    config,
    csrf,
    current,
    deny,
    digest,
)

router = APIRouter(prefix="/api/v1", tags=["identity"])
hasher = PasswordHasher(type=Type.ID, memory_cost=19456, time_cost=2, parallelism=1)
_hash_slots = BoundedSemaphore(2)
_dummy = hasher.hash(token_urlsafe(32))


class Login(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    email: str = Field(max_length=320)
    password: SecretStr = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize(cls, email: str) -> str:
        try:
            normalized = validate_email(
                email.strip(), check_deliverability=False, allow_smtputf8=False
            ).normalized.lower()
        except EmailNotValidError as error:
            raise ValueError("Invalid email") from error
        if len(normalized) > 254:
            raise ValueError("Email too long")
        return normalized


class Registration(Login):
    @field_validator("password")
    @classmethod
    def passphrase(cls, password: SecretStr) -> SecretStr:
        value = password.get_secret_value()
        if len(value) < 15 or not value.strip() or len(set(value)) < 4:
            raise ValueError("Use a longer passphrase")
        return password


class Identity(BaseModel):
    id: UUID
    email: str
    email_verified: bool = False
    expires_at: datetime
    csrf_token: str


def limit(request: Request, db: DB, login: Login, action: str) -> None:
    check_origin(request, db)
    if request.headers.get("x-repomind") != "1":
        deny(db, request, 403, "csrf.rejected")
    broker: Redis = request.app.state.broker
    source = request.client.host if request.client else "unknown"
    # Atomic fixed windows. Apply the coarser limit before allocating account keys.
    for dimension, value, maximum in (
        ("peer", source, 40),
        ("account", login.email, 5),
    ):
        key = f"rm:auth:{action}:{dimension}:{digest(value)}"
        count = broker.eval(
            "local c=redis.call('INCR',KEYS[1]); if c==1 then redis.call('EXPIRE',KEYS[1],60) end; return c",
            1,
            key,
        )
        if int(str(count)) > maximum:
            deny(db, request, 429, action + ".limited")


@router.post("/users", status_code=202)
def register(data: Registration, request: Request, db: DB) -> dict[str, str]:
    if not config(request).allow_registration:
        raise HTTPException(403)
    limit(request, db, data, "registration")
    with _hash_slots:
        password_hash = hasher.hash(data.password.get_secret_value())
    bind(db, "login", data.email)
    user_id = db.scalar(
        pg_insert(User)
        .values(id=uuid4(), normalized_email=data.email, password_hash=password_hash)
        .on_conflict_do_nothing(index_elements=[User.normalized_email])
        .returning(User.id)
    )
    if user_id:
        bind(db, "actor", user_id)
    audit(db, request, "registration", user_id, denied=user_id is None)
    db.commit()
    return {"status": "accepted"}


@router.post("/sessions", status_code=201)
def login(data: Login, request: Request, response: Response, db: DB) -> Identity:
    limit(request, db, data, "login")
    bind(db, "login", data.email)
    user = db.scalar(select(User).where(User.normalized_email == data.email))
    db.commit()
    valid: bool
    with _hash_slots:
        try:
            valid = hasher.verify(
                user.password_hash if user else _dummy, data.password.get_secret_value()
            )
        except VerificationError:
            valid = False
    if not valid or not user or user.disabled_at:
        deny(db, request, 401, "login")
    settings = config(request)
    old = request.cookies.get(settings.cookie_name)
    if old:
        bind(db, "session", digest(old))
        previous = db.scalar(
            select(LoginSession)
            .where(
                LoginSession.token_digest == digest(old),
                LoginSession.revoked_at.is_(None),
            )
            .with_for_update()
        )
        if previous:
            bind(db, "actor", previous.user_id)
            previous.revoked_at = datetime.now(UTC)
            audit(
                db, request, "session.rotated", previous.user_id, resource=previous.id
            )
            db.flush()
    bind(db, "actor", user.id)
    token = token_urlsafe(32)
    session_id = uuid4()
    expires = datetime.now(UTC) + timedelta(seconds=settings.session_seconds)
    db.execute(
        insert(LoginSession).values(
            id=session_id,
            user_id=user.id,
            token_digest=digest(token),
            expires_at=expires,
        )
    )
    audit(db, request, "login", user.id, resource=session_id)
    db.commit()
    response.set_cookie(
        settings.cookie_name,
        token,
        httponly=True,
        secure=settings.web_origin.scheme == "https",
        samesite="strict",
        max_age=settings.session_seconds,
        path="/",
    )
    return Identity(
        id=user.id,
        email=user.normalized_email,
        expires_at=expires,
        csrf_token=csrf(token),
    )


@router.get("/me")
def me(request: Request, db: DB, optional: bool = False) -> Identity | None:
    # A signed-out page load is expected. Always validate supplied credentials.
    if (
        optional
        and config(request).cookie_name not in request.cookies
        and "authorization" not in request.headers
    ):
        return None
    actor = current(request, db)
    return Identity(
        id=actor.user.id,
        email=actor.user.normalized_email,
        expires_at=actor.session.expires_at,
        csrf_token=actor.csrf_token,
    )


@router.delete("/sessions/current", status_code=204)
def logout(request: Request, response: Response, db: DB, actor: Actor) -> None:
    settings = config(request)
    db.execute(
        update(LoginSession)
        .where(LoginSession.id == actor.session.id)
        .values(revoked_at=func.now())
    )
    audit(db, request, "session.revoked", actor.user.id, resource=actor.session.id)
    db.commit()
    response.delete_cookie(
        settings.cookie_name,
        httponly=True,
        secure=settings.web_origin.scheme == "https",
        samesite="strict",
    )
