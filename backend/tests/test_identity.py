from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, insert, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from repomind.api import create_app
from repomind.config import Settings
from repomind.models import AuditEvent, LoginSession, Member, Repository, User
from repomind.security import bind, digest

pytestmark = pytest.mark.integration
BASE = "/api/v1"
REPOS = BASE + "/repositories"
ME = BASE + "/me"
SESSIONS = BASE + "/sessions"
USERS = BASE + "/users"
ORIGIN = "https://localhost"
COOKIE = "__Host-repomind"
GH = {"source_kind": "github", "source_locator": "https://GitHub.com/ORG/Library.git"}


def new_login() -> dict[str, str]:
    return {"email": f"{uuid4()}@example.org", "password": str(uuid4())}


def engine(client: TestClient) -> Engine:
    assert isinstance(client.app, FastAPI)
    result: Engine = client.app.state.engine
    return result


def browser(**overrides: object) -> TestClient:
    settings = Settings(allow_registration=True, local_sources=["approved"]).model_copy(
        update=overrides
    )
    return TestClient(
        create_app(settings),
        base_url=ORIGIN,
        headers={"Origin": ORIGIN, "X-RepoMind": "1"},
        client=(uuid4().hex, 1234),
    )


def enroll(c: TestClient) -> str:
    data = new_login()
    assert c.post(USERS, json=data).status_code == 202
    response = c.post(SESSIONS, json=data)
    assert response.status_code == 201
    c.headers["X-CSRF-Token"] = response.json()["csrf_token"]
    return str(response.json()["id"])


@pytest.fixture
def owner() -> Iterator[TestClient]:
    with browser() as c:
        enroll(c)
        yield c


def create(c: TestClient) -> str:
    response = c.post(REPOS, json=GH)
    assert response.status_code == 201
    assert response.json()["role"] == "owner"
    assert response.json()["source_locator"] == "org/library"
    assert response.json()["indexing_status"] == "not_indexed"
    return REPOS + "/" + str(response.json()["id"])


def test_optional_session_probe() -> None:
    with browser() as c:
        url = ME + "?optional=true"
        response = c.get(url)
        assert response.status_code == 200 and response.json() is None
        assert c.get(ME).status_code == 401
        assert c.get(url, headers={"Authorization": "invalid"}).status_code == 401
        assert c.get(url, headers={"Cookie": f"{COOKIE}=bad"}).status_code == 401
        assert enroll(c) == c.get(url).json()["id"]


def test_registration_session_rotation_and_revocation() -> None:
    with browser() as c:
        data = new_login()
        assert c.get(ME).status_code == 401
        assert c.get(REPOS).status_code == 401
        assert c.post(REPOS, json=GH).status_code == 401
        first = c.post(USERS, json={**data, "email": " " + data["email"].upper() + " "})
        duplicate = c.post(USERS, json={**data, "password": str(uuid4())})
        assert (
            first.status_code == duplicate.status_code == 202
            and first.json() == duplicate.json()
        )
        wrong = c.post(SESSIONS, json={**data, "password": str(uuid4())})
        missing = c.post(SESSIONS, json=new_login())
        assert wrong.status_code == missing.status_code == 401
        assert wrong.json()["title"] == missing.json()["title"]
        authenticated = c.post(SESSIONS, json=data)
        assert authenticated.status_code == 201
        assert all(
            flag in authenticated.headers["set-cookie"].lower()
            for flag in ("secure", "httponly", "samesite=strict", "path=/")
        )
        assert (
            authenticated.json()["email"] == data["email"]
            and not authenticated.json()["email_verified"]
        )
        raw = c.cookies[COOKIE]
        assert c.get(ME).json() == authenticated.json()
        with Session(engine(c)) as db:
            bind(db, "actor", authenticated.json()["id"])
            user = db.scalar(select(User))
            assert (
                user
                and user.password_hash.startswith("$argon2id$")
                and data["password"] not in user.password_hash
            )
            bind(db, "session", digest(raw))
            row = db.scalar(select(LoginSession))
            assert row and row.token_digest == digest(raw) and raw != row.token_digest
        again = c.post(SESSIONS, json=data)
        assert again.status_code == 201 and c.cookies[COOKIE] != raw
        assert c.get(ME, headers={"Cookie": f"{COOKIE}={raw}"}).status_code == 401
        active = c.cookies[COOKIE]
        assert c.delete(SESSIONS + "/current").status_code == 403
        assert (
            c.delete(
                SESSIONS + "/current",
                headers={"X-CSRF-Token": again.json()["csrf_token"]},
            ).status_code
            == 204
        )
        assert c.get(ME, headers={"Cookie": f"{COOKIE}={active}"}).status_code == 401


def test_expired_session(owner: TestClient) -> None:
    uid = owner.get(ME).json()["id"]
    token = uuid4().hex
    now = datetime.now(UTC)
    with Session(engine(owner)) as db, db.begin():
        bind(db, "actor", uid)
        db.execute(
            insert(LoginSession).values(
                id=uuid4(),
                user_id=UUID(uid),
                token_digest=digest(token),
                created_at=now - timedelta(hours=2),
                expires_at=now - timedelta(hours=1),
            )
        )
    assert owner.get(ME, headers={"Cookie": f"{COOKIE}={token}"}).status_code == 401


def test_origin_csrf_size_validation(owner: TestClient) -> None:
    assert (
        owner.post(
            USERS, json=new_login(), headers={"Origin": "https://other.test"}
        ).status_code
        == 403
    )
    assert (
        owner.post(SESSIONS, json=new_login(), headers={"X-RepoMind": ""}).status_code
        == 403
    )
    assert (
        owner.post(REPOS, json=GH, headers={"X-CSRF-Token": "invalid"}).status_code
        == 403
    )
    assert owner.post(REPOS, json=GH, headers={"Origin": "null"}).status_code == 403
    assert owner.post(REPOS, json={**GH, "created_by": str(uuid4())}).status_code == 422
    assert (
        owner.post(USERS, json={**new_login(), "password": "short"}).status_code == 422
    )
    assert owner.post(USERS, json={**new_login(), "email": "bad"}).status_code == 422
    assert owner.post(USERS, json={**new_login(), "role": "owner"}).status_code == 422
    assert (
        owner.post(REPOS, content=iter([b"x" * 33000, b"x" * 33000])).status_code == 413
    )
    assert owner.get(ME).headers["x-content-type-options"] == "nosniff"
    assert owner.get(REPOS).json()["items"] == []


def test_account_throttling() -> None:
    with browser() as c:
        data = new_login()
        for _ in range(5):
            assert c.post(SESSIONS, json=data).status_code == 401
        blocked = c.post(SESSIONS, json={**data, "email": data["email"].upper()})
        assert blocked.status_code == 429 and int(blocked.headers["Retry-After"]) > 0


def test_storage_unavailable() -> None:
    with browser(redis_host="127.0.0.1") as c:
        assert c.post(USERS, json=new_login()).status_code == 503
        assert c.post(SESSIONS, json=new_login()).status_code == 503
    with browser(db_host="127.0.0.1") as c:
        assert c.post(SESSIONS, json=new_login()).status_code == 503
        assert c.get(ME, headers={"Cookie": f"{COOKIE}=invalid"}).status_code == 503
        assert c.get("/health/live").status_code == 200


def test_registration_filter_pagination_and_archive(owner: TestClient) -> None:
    path = create(owner)
    assert owner.post(REPOS, json=GH).status_code == 409
    for locator in ("../approved", "unapproved", "/etc", "C:\\temp"):
        assert (
            owner.post(
                REPOS, json={"source_kind": "local", "source_locator": locator}
            ).status_code
            == 422
        )
    local = owner.post(
        REPOS, json={"source_kind": "local", "source_locator": "approved"}
    )
    assert local.status_code == 201
    first = owner.get(REPOS, params={"limit": 1}).json()
    assert first["items"][0]["id"] == local.json()["id"]
    assert owner.get(REPOS, params={"limit": 1}).json() == first
    second = owner.get(REPOS, params={"cursor": first["next_cursor"]}).json()
    assert (
        second["next_cursor"] is None
        and second["items"][0]["id"] == path.split("/")[-1]
    )
    assert owner.get(REPOS, params={"cursor": "broken"}).status_code == 422
    assert owner.get(REPOS, params={"limit": 101}).status_code == 422
    assert owner.patch(path, json={"role": "owner"}).status_code == 422
    assert owner.patch(path, json={"default_ref": "../test"}).status_code == 422
    assert (
        owner.patch(
            path, json={"display_name": "Server", "default_ref": "feature/api"}
        ).status_code
        == 200
    )
    assert (
        len(
            owner.get(
                REPOS, params={"source_kind": "github", "q": "server", "role": "owner"}
            ).json()["items"]
        )
        == 1
    )
    assert owner.delete(path).status_code == 204
    assert owner.get(path).status_code == 404
    assert len(owner.get(REPOS).json()["items"]) == 1
    assert create(owner) != path


def test_isolation_rbac_and_audit(owner: TestClient) -> None:
    path = create(owner)
    uid = owner.get(ME).json()["id"]
    with browser() as other:
        other_id = enroll(other)
        member = path + "/members/" + other_id
        assert other.get(REPOS).json()["items"] == []
        for method in ("GET", "PATCH", "DELETE"):
            assert (
                other.request(method, path, json={"display_name": "X"}).status_code
                == 404
            )
        assert other.put(member, json={"role": "owner"}).status_code == 404
        assert other.get(path + "/members").status_code == 404
        assert owner.put(member, json={"role": "viewer"}).status_code == 204
        assert other.get(path).json()["role"] == "viewer"
        assert other.put(member, json={"role": "owner"}).status_code == 403
        assert other.patch(path, json={"display_name": "X"}).status_code == 403
        assert other.delete(path).status_code == 403
        assert other.get(path + "/credentials").status_code == 403
        assert owner.put(member, json={"role": "maintainer"}).status_code == 204
        assert other.delete(path + "/members/" + uid).status_code == 403
        assert other.patch(path, json={"display_name": "Updated"}).status_code == 200
        assert other.delete(path).status_code == 403
        assert other.get(path + "/members").status_code == 403
        assert owner.get(path).json()["display_name"] == "Updated"
        removed = owner.delete(member)
        assert removed.status_code == 204
        assert other.get(path).status_code == 404
        assert other.get(REPOS).json()["items"] == []
        assert owner.delete(path + "/members/" + uid).status_code == 409
        assert (
            owner.put(path + "/members/" + uid, json={"role": "viewer"}).status_code
            == 409
        )
        assert (
            owner.put(
                path + "/members/" + str(uuid4()), json={"role": "viewer"}
            ).status_code
            == 404
        )
        with Session(engine(owner)) as db:
            bind(db, "actor", uid)
            events = db.scalars(select(AuditEvent)).all()
            assert all(event.actor_id == UUID(uid) for event in events)
            assert {
                "login",
                "registration",
                "repository.created",
                "member.none.viewer",
                "member.viewer.maintainer",
                "member.maintainer.removed",
                "member.last_owner",
            } <= {e.action for e in events}
            assert any(
                e.request_id == UUID(removed.headers["X-Request-ID"]) for e in events
            )
            assert not db.scalar(
                text("SELECT has_table_privilege('audit_events','UPDATE')")
            )
            assert not db.scalar(
                text("SELECT has_table_privilege('audit_events','DELETE')")
            )
            db.commit()
            bind(db, "actor", other_id)
            assert db.scalar(
                select(AuditEvent).where(
                    AuditEvent.action == "repository.forbidden",
                    AuditEvent.decision == "deny",
                )
            )


def test_rls_on_same_connection_and_owner_guard(owner: TestClient) -> None:
    repo = UUID(create(owner).split("/")[-1])
    uid = UUID(owner.get(ME).json()["id"])
    with engine(owner).connect() as connection, Session(connection) as db:
        bind(db, "actor", uid)
        assert db.scalar(select(Repository.id)) == repo
        db.commit()
        assert db.scalar(select(Repository.id)) is None
        bind(db, "actor", uuid4())
        assert db.scalar(select(Repository.id)) is None
        assert db.scalar(select(Member.user_id)) is None
        db.rollback()
        bind(db, "actor", uid)
        with pytest.raises(IntegrityError):
            db.execute(text("DELETE FROM members WHERE repo_id=:id"), {"id": repo})
        db.rollback()
    assert owner.get(REPOS + "/" + str(repo)).json()["role"] == "owner"


@pytest.mark.parametrize("demote", [False, True])
def test_owner_race(owner: TestClient, demote: bool) -> None:
    path = create(owner)
    uid = owner.get(ME).json()["id"]
    with browser() as second:
        second_id = enroll(second)
        assert (
            owner.put(
                path + "/members/" + second_id, json={"role": "owner"}
            ).status_code
            == 204
        )
        barrier = Barrier(2)

        def relinquish(client: TestClient, user_id: str) -> int:
            barrier.wait(timeout=5)
            url = path + "/members/" + user_id
            if demote:
                return client.put(url, json={"role": "viewer"}).status_code
            return client.delete(url).status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            calls = [
                pool.submit(relinquish, owner, uid),
                pool.submit(relinquish, second, second_id),
            ]
            results = [call.result(timeout=10) for call in calls]
        assert sorted(results) == [204, 409]
        survivor = owner if results[0] == 409 else second
        assert (
            sum(m["role"] == "owner" for m in survivor.get(path + "/members").json())
            == 1
        )


def test_scoped_key_and_revocation(owner: TestClient) -> None:
    path = create(owner)
    other = owner.post(
        REPOS, json={**GH, "source_locator": "https://github.com/org/other"}
    ).json()
    endpoint = path + "/credentials"
    assert owner.post(endpoint, json={"scope": "write"}).status_code == 422
    key = owner.post(endpoint, json={}).json()
    auth = {"Authorization": "Bearer " + key["token"]}
    assert "token" not in owner.get(endpoint).json()[0]
    with browser() as c:
        assert c.get(path, headers=auth).json()["role"] == "viewer"
        assert c.get(REPOS + "/" + other["id"], headers=auth).status_code == 401
        assert c.get(REPOS, headers=auth).status_code == 401
        assert c.delete(path, headers=auth).status_code == 401
        assert owner.delete(endpoint + "/" + key["id"]).status_code == 204
        assert c.get(path, headers=auth).status_code == 401


def test_owner_keys_stay_revoked_after_new_grant(owner: TestClient) -> None:
    path = create(owner)
    with browser() as second:
        grant = path + "/members/" + enroll(second)
        assert owner.put(grant, json={"role": "owner"}).status_code == 204
        key = second.post(path + "/credentials", json={}).json()
        headers = {"Authorization": "Bearer " + key["token"]}
        assert second.get(path, headers=headers).status_code == 200
        assert owner.put(grant, json={"role": "viewer"}).status_code == 204
        assert owner.put(grant, json={"role": "owner"}).status_code == 204
        assert second.get(path, headers=headers).status_code == 401


def test_audit_privacy_and_revocation() -> None:
    with browser() as c:
        data = new_login()
        c.post(USERS, json=data)
        principal = c.post(SESSIONS, json=data).json()
        cookie = c.cookies[COOKIE]
        c.headers["X-CSRF-Token"] = principal["csrf_token"]
        path = create(c)
        token = c.post(path + "/credentials", json={}).json()["token"]
        assert c.delete(path).status_code == 204
        assert c.delete(SESSIONS + "/current").status_code == 204
        assert (
            c.get(path, headers={"Authorization": "Bearer " + token}).status_code == 401
        )
        with Session(engine(c)) as db:
            bind(db, "actor", principal["id"])
            serialized = str(
                db.execute(text("SELECT row_to_json(a) FROM audit_events a")).all()
            )
            assert (
                "session.revoked" in serialized and "repository.archived" in serialized
            )
            for secret in (
                cookie,
                token,
                data["email"],
                data["password"],
                principal["csrf_token"],
                "org/library",
            ):
                assert secret not in serialized


def test_quota_and_registration_policy() -> None:
    with browser(allow_registration=False) as c:
        assert c.post(USERS, json=new_login()).status_code == 403
    with browser(repository_limit=1) as c:
        enroll(c)
        path = create(c)
        local = {"source_kind": "local", "source_locator": "approved"}
        assert c.post(REPOS, json=local).status_code == 409
        assert c.delete(path).status_code == 204
        assert c.post(REPOS, json=local).status_code == 201
