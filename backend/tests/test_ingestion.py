"""Real application credentials, database, broker and separate Celery process."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from time import monotonic, sleep
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select, update
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import Session
from test_identity import REPOS, browser, engine, enroll

from repomind import ingestion
from repomind.config import Settings
from repomind.ingestion import LostLease, claim, dispatch, execute, now, transaction
from repomind.models import Content, Job, Snapshot
from repomind.security import bind
from repomind.sources import Failure

pytestmark = pytest.mark.integration


def local(client: TestClient) -> str:
    response = client.post(
        REPOS, json={"source_kind": "local", "source_locator": "sample"}
    )
    assert response.status_code == 201
    return REPOS + "/" + str(response.json()["id"])


def headers() -> dict[str, str]:
    return {"Idempotency-Key": str(uuid4())}


def run(
    client: TestClient, repo: str, branch: str, failed: bool = False
) -> dict[str, Any]:
    response = client.post(
        repo + "/index-jobs", headers=headers(), json={"branch": branch}
    )
    assert response.status_code == 202
    return wait(client, response.headers["location"], failed)


def wait(client: TestClient, path: str, failed: bool = False) -> dict[str, Any]:
    until = monotonic() + 60
    while monotonic() < until:
        state = client.get(path)
        assert state.status_code == 200
        data: dict[str, Any] = state.json()
        if data["finished_at"]:
            assert data["state"] == ("failed" if failed else "completed"), data["error"]
            return data
        sleep(0.25)
    raise AssertionError("worker did not complete")


def test_real_worker_history_idempotency_and_isolation() -> None:
    with browser(local_sources=["sample"]) as owner, browser() as other:
        uid = enroll(owner)
        repo = local(owner)
        jobs = repo + "/index-jobs"
        assert other.get(jobs).status_code == 401
        who = enroll(other)
        assert other.get(repo + "/snapshots").status_code == 404
        assert (
            owner.post(
                jobs, json={}, headers={"X-CSRF-Token": "bad", **headers()}
            ).status_code
            == 403
        )
        assert (
            owner.post(jobs, json={"branch": "../x"}, headers=headers()).status_code
            == 422
        )
        assert owner.post(jobs, json={}).status_code == 422
        key = headers()
        start = owner.post(jobs, json={"branch": "base"}, headers=key)
        assert start.status_code == 202
        assert (
            owner.post(jobs, json={"branch": "base"}, headers=key).json()["id"]
            == start.json()["id"]
        )
        assert owner.post(jobs, json={}, headers=key).status_code == 409
        first = wait(owner, start.headers["location"])
        assert first["attempts"][0]["outcome"] == "completed"
        old = repo + "/snapshots/" + first["snapshot_id"]
        manifest = owner.get(old).json()
        assert manifest["state"] == "ready" and manifest["exclusions"]["secret"] == 1
        files = owner.get(old + "/files").json()["items"]
        file = next(f for f in files if f["path"] == "src/hello.py")
        assert all(f["path"] != "key.py" for f in files)
        url = "/files/" + file["id"] + "/content"
        assert "first" in owner.get(old + url).json()["text"]
        assert owner.get(old + "/tree", params={"prefix": "../"}).status_code == 422
        assert owner.get(old + "/files?limit=1").json()["next_offset"] == 1
        for path in [
            old,
            old + url,
            old + "/files",
            old + "/tree",
            old + "/changes",
            jobs,
            repo + "/branches",
            start.headers["location"],
        ]:
            assert other.get(path).status_code == 404
        member = repo + "/members/" + who
        assert owner.put(member, json={"role": "viewer"}).status_code == 204
        assert other.get(old + url).status_code == 200
        assert other.post(jobs, json={}, headers=headers()).status_code == 403
        assert owner.put(member, json={"role": "maintainer"}).status_code == 204
        second = run(other, repo, "main")
        current = repo + "/snapshots/" + second["snapshot_id"]
        stats = other.get(current).json()
        assert (
            stats["previous_id"] == manifest["id"]
            and stats["processed"] == 2
            and stats["reused"] > 0
        )
        assert stats["changes"]["renamed"] == 1 and stats["changes"]["deleted"] == 1
        assert other.get(current + url).status_code == 404
        assert owner.delete(member).status_code == 204
        assert other.get(old + url).status_code == 404
        assert other.get(current).status_code == 404
        hit = run(owner, repo, "main")
        assert hit["cache_hit"] and hit["snapshot_id"] == second["snapshot_id"]
        failure = run(owner, repo, "unsafe", True)
        assert failure["error"] == "unsafe_path"
        retry = owner.post(
            jobs + "/" + failure["id"] + "/retry", json={}, headers=headers()
        )
        assert retry.status_code == 202
        assert wait(owner, retry.headers["location"], True)["error"] == "unsafe_path"
        assert owner.post(jobs, json={}, headers=headers()).status_code == 429
        assert owner.get(old).json() == manifest
        assert len(owner.get(repo + "/snapshots").json()["items"]) == 2
        assert {
            b["snapshot_id"] for b in owner.get(repo + "/branches").json()["items"]
        } == {first["snapshot_id"], second["snapshot_id"]}
        rid = UUID(repo.split("/")[-1])
        with Session(engine(owner)) as db:
            bind(db, "actor", uid)
            bind(db, "repo", rid)
            rows = list(db.scalars(select(Content)))
            assert len(rows) == manifest["included"] + 2
            assert not any(b"fixture-canary" in r.data for r in rows)
            db.rollback()
            bind(db, "actor", who)
            bind(db, "repo", rid)
            assert db.scalar(select(Content)) is None
            db.rollback()
            bind(db, "actor", uid)
            assert db.scalar(select(Snapshot)) is None
            with pytest.raises(ProgrammingError):
                db.execute(update(Snapshot).values(branch="changed"))


def test_parallel_submission_and_cancellation() -> None:
    with browser(local_sources=["sample"]) as c:
        enroll(c)
        repo = local(c)
        jobs = repo + "/index-jobs"
        barrier = Barrier(2)

        def submit() -> int:
            barrier.wait(timeout=5)
            return c.post(jobs, json={}, headers=headers()).status_code

        with ThreadPoolExecutor(2) as pool:
            futures = [pool.submit(submit) for _ in range(2)]
            assert sorted(f.result() for f in futures) == [202, 409]
        job = c.get(jobs).json()["items"][0]
        url = jobs + "/" + job["id"] + "/cancel"
        response = c.post(url, json={})
        assert response.status_code == 200 and response.json()["state"] == "cancelled"
        execute(engine(c), Settings(), UUID(job["id"]))
        assert c.get(repo + "/snapshots").json()["items"] == []


def seed(c: TestClient) -> tuple[Engine, UUID, str]:
    # Reserve dispatch far in the future so the API relay cannot race the test.
    uid = enroll(c)
    repo = local(c)
    rid = UUID(repo.split("/")[-1])
    dbengine = engine(c)
    with Session(dbengine) as db, db.begin():
        bind(db, "actor", uid)
        bind(db, "repo", rid)
        key = uuid4()
        db.add(
            Job(
                id=key,
                repo_id=rid,
                actor_id=UUID(uid),
                command=uuid4(),
                request_digest="0" * 64,
                generation=1,
                due=now() + timedelta(hours=2),
            )
        )
    return dbengine, key, repo


def test_stale_attempt_and_duplicate_delivery() -> None:
    with browser(local_sources=["sample"]) as c:
        dbengine, key, repo = seed(c)
        cfg = Settings(local_grants={"sample": ["*"]})
        assert claim(dbengine, key, cfg)
        assert claim(dbengine, key, cfg) is None
        with transaction(dbengine, key, 1) as (_, job, _repo):
            job.lease_until = now() - timedelta(seconds=1)
        execute(dbengine, cfg, key)
        execute(dbengine, cfg, key)
        with pytest.raises(LostLease), transaction(dbengine, key, 1):
            pytest.fail("expired attempt acquired a write lock")
        state = c.get(repo + "/index-jobs/" + str(key)).json()
        assert [a["outcome"] for a in state["attempts"]] == [
            "lease_expired",
            "completed",
        ]
        assert len(c.get(repo + "/snapshots").json()["items"]) == 1


def test_retry_backoff_and_dispatch_recovery(monkeypatch: pytest.MonkeyPatch) -> None:
    with browser(local_sources=["sample"]) as c:
        dbengine, key, repo = seed(c)
        cfg = Settings(local_grants={"sample": ["*"]})

        def unavailable(*args: object) -> None:
            raise Failure("network", True)

        with monkeypatch.context() as patch:
            patch.setattr(ingestion, "acquire", unavailable)
            execute(dbengine, cfg, key)
        assert claim(dbengine, key, cfg) is None
        with transaction(dbengine, key) as (_, job, _repo):
            assert job.state == "retry_wait" and job.available_at > now()
            job.available_at = job.due = now() - timedelta(seconds=1)

        def disconnected(identifier: str) -> None:
            raise ConnectionError("offline")

        with pytest.raises(ConnectionError):
            dispatch(dbengine, disconnected)
        with transaction(dbengine, key) as (_, job, _repo):
            assert job.due > now()
            job.due = now() - timedelta(seconds=1)
        delivered: list[str] = []
        dispatch(dbengine, delivered.append)
        assert str(key) in delivered
        execute(dbengine, cfg, key)
        state = c.get(repo + "/index-jobs/" + str(key)).json()
        assert [a["outcome"] for a in state["attempts"]] == ["network", "completed"]


def test_worker_rejects_unapproved_source() -> None:
    with browser(local_sources=["sample"]) as c:
        dbengine, key, repo = seed(c)
        execute(dbengine, Settings(), key)
        assert (
            c.get(repo + "/index-jobs/" + str(key)).json()["error"]
            == "local_not_approved"
        )


def test_failure_mid_publication_rolls_back_everything(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with browser(local_sources=["sample"]) as c:
        dbengine, key, repo = seed(c)

        def fail_publish(*args: object) -> None:
            raise Failure("failed_validation")

        monkeypatch.setattr(ingestion, "publish", fail_publish)
        execute(dbengine, Settings(local_grants={"sample": ["*"]}), key)
        assert (
            c.get(repo + "/index-jobs/" + str(key)).json()["error"]
            == "failed_validation"
        )
        assert c.get(repo + "/snapshots").json()["items"] == []
        with Session(dbengine) as db:
            bind(db, "actor", c.get("/api/v1/me").json()["id"])
            bind(db, "repo", repo.split("/")[-1])
            assert db.scalar(select(Content)) is None


def test_deadline_retry_limit_and_inflight_cancel() -> None:
    with browser(local_sources=["sample"]) as c:
        dbengine, key, repo = seed(c)
        cfg = Settings(ingestion_retries=0)
        claimed = claim(dbengine, key, cfg)
        assert claimed
        ingestion.failure(dbengine, claimed[0], cfg, Failure("timeout", True))
        state = c.get(repo + "/index-jobs/" + str(key)).json()
        assert state["state"] == "failed" and state["attempt"] == 1
    with browser(local_sources=["sample"]) as c:
        dbengine, key, repo = seed(c)
        assert claim(dbengine, key, cfg)
        assert (
            c.post(repo + "/index-jobs/" + str(key) + "/cancel", json={}).status_code
            == 200
        )
        with pytest.raises(LostLease), transaction(dbengine, key, 1):
            pytest.fail("cancelled attempt retained access")


def test_revocation_fences_inflight_publication() -> None:
    with browser(local_sources=["sample"]) as c, browser() as other:
        dbengine, key, repo = seed(c)
        other_id = enroll(other)
        actor = c.get("/api/v1/me").json()["id"]
        assert (
            c.put(repo + "/members/" + other_id, json={"role": "owner"}).status_code
            == 204
        )
        assert claim(dbengine, key, Settings())
        assert other.delete(repo + "/members/" + actor).status_code == 204
        with pytest.raises(LostLease), transaction(dbengine, key, 1):
            pytest.fail("revoked actor reclaimed job")
        assert (
            other.get(repo + "/index-jobs/" + str(key)).json()["error"]
            == "access_revoked"
        )
