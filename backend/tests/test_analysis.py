"""End-to-end checks through the API, database role and Celery worker."""

from datetime import timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_identity import REPOS, browser, engine, enroll
from test_ingestion import headers, run, wait

from repomind import analysis
from repomind.config import Settings
from repomind.ingestion import LostLease, claim, execute, now, transaction
from repomind.models import Job
from repomind.parser_pool import ParserProcess
from repomind.security import bind
from repomind.sources import Failure
from repomind.syntax import Extraction
from repomind.syntax_store import Unit

pytestmark = pytest.mark.integration


def create(c: TestClient) -> str:
    resp = c.post(REPOS, json={"source_kind": "local", "source_locator": "project"})
    assert resp.status_code == 201
    return REPOS + "/" + str(resp.json()["id"])


def snapshot(c: TestClient, repo: str, branch: str) -> str:
    return repo + "/snapshots/" + str(run(c, repo, branch)["snapshot_id"]) + "/analysis"


def publish(c: TestClient, url: str) -> dict[str, Any]:
    key = headers()
    job = c.post(url, json={}, headers=key)
    assert job.status_code == 202, job.text
    assert c.post(url, json={}, headers=key).json()["id"] == job.json()["id"]
    wait(c, job.headers["location"])
    data: dict[str, Any] = c.get(url).json()["analysis"]
    return data


def test_history_graph_and_invalidation() -> None:
    with (
        browser(local_sources=["project"]) as c,
        browser(local_sources=["project"]) as other,
    ):
        enroll(c)
        who = enroll(other)
        repo = create(c)
        base = snapshot(c, repo, "base")
        assert c.get(base + "/symbols").status_code == 409
        first = publish(c, base)
        assert first["stats"]["cycles"] >= 1
        files = {
            f["path"]: f["id"]
            for f in c.get(base + "/nodes?files=true").json()["items"]
        }
        orders = files["billing/orders.py"]
        audit = files["billing/audit.py"]
        cli = files["cli.py"]
        graph = base + "/graph?node=" + orders
        assert {e["target"] for e in c.get(graph).json()["edges"]} == {
            audit,
            files["billing/rates.py"],
        }
        assert {
            e["source"] for e in c.get(graph + "&direction=incoming").json()["edges"]
        } == {cli, audit, files["billing/__init__.py"]}
        assert c.get(graph + "&depth=6").status_code == 422
        assert c.get(graph + "&limit=81").status_code == 422
        assert c.get(graph + "&limit=2").json()["truncated"]
        assert c.get(graph + "&order=dfs&depth=3").json()["nodes"]
        assert c.get(base + "/path?node=" + cli + "&target=" + audit).json()[
            "path"
        ] == [cli, orders, audit]
        assert {n["id"] for n in c.get(base + "/cycles").json()["items"]} >= {
            orders,
            audit,
        }
        symbol = c.get(base + "/symbols?q=total&kind=function").json()["items"][0]
        assert symbol["start_line"] == 4 and symbol["path"] == "billing/orders.py"
        assert c.get(base + "/symbols?file_id=" + symbol["file_id"]).json()[
            "items"
        ] == [symbol]
        assert (
            c.get(
                base.removesuffix("/analysis")
                + "/files/"
                + symbol["file_id"]
                + "/content?line=4"
            )
            .json()["text"]
            .startswith("def total")
        )
        assert c.get(base + "/chunks?limit=1").json()["next_offset"] == 1
        assert {d["status"] for d in c.get(base + "/diagnostics").json()["items"]} == {
            "partial",
            "unsupported",
        }
        for endpoint in (
            "",
            "/symbols",
            "/chunks",
            "/imports",
            "/nodes",
            "/cycles",
            "/diagnostics",
            "/graph?node=" + orders,
            "/path?node=" + cli + "&target=" + audit,
        ):
            assert other.get(base + endpoint).status_code == 404
        member = repo + "/members/" + who
        assert c.put(member, json={"role": "viewer"}).status_code == 204
        assert other.get(graph).status_code == 200
        assert other.post(base, json={}, headers=headers()).status_code == 403
        assert c.delete(member).status_code == 204
        assert other.get(graph).status_code == 404
        changed = snapshot(c, repo, "main")
        second = publish(c, changed)
        metrics = second["stats"]
        assert (
            metrics["parsed"] == 2
            and metrics["reused"] == 12
            and metrics["invalidated"] == 3
        )
        assert metrics["renamed"] == metrics["deleted"] == 1
        assert c.get(changed + "/graph?node=" + orders).status_code == 404
        assert c.get(changed + "/nodes?run_id=" + first["id"]).status_code == 404
        assert (
            c.get(changed + "/symbols?file_id=" + symbol["file_id"]).json()["items"]
            == []
        )
        missing = c.get(changed + "/imports?resolution=unresolved").json()["items"]
        assert {e["evidence"]["specifier"] for e in missing} >= {
            ".audit",
            ".rates",
            "./format",
        }
        assert c.get(base).json()["analysis"] == first
        full = snapshot(other, create(other), "main")
        assert publish(other, full)["fingerprint"] == second["fingerprint"]
        assert other.get(full + "/graph?node=" + cli).status_code == 404
        assert publish(c, changed)["stats"]["parsed"] == 0


def seed_analysis(c: TestClient, repo: str, url: str, generation: int) -> UUID:
    key = uuid4()
    uid = c.get("/api/v1/me").json()["id"]
    rid = UUID(repo.split("/")[-1])
    with Session(engine(c)) as db, db.begin():
        bind(db, "actor", uid)
        bind(db, "repo", rid)
        db.add(
            Job(
                id=key,
                target_id=UUID(url.split("/")[-2]),
                repo_id=rid,
                actor_id=UUID(uid),
                command=uuid4(),
                request_digest="0" * 64,
                generation=generation,
                due=now() + timedelta(hours=1),
            )
        )
    return key


def test_lease_and_parser_invocations(monkeypatch: pytest.MonkeyPatch) -> None:
    with browser(local_sources=["project"]) as c:
        enroll(c)
        repo = create(c)
        base = snapshot(c, repo, "base")
        publish(c, base)
        main = snapshot(c, repo, "main")
        job = seed_analysis(c, repo, main, 4)
        cfg = Settings()
        dbengine = engine(c)
        assert claim(dbengine, job, cfg)
        assert not claim(dbengine, job, cfg)
        with transaction(dbengine, job, 1) as (_, work, _repo):
            work.lease_until = now() - timedelta(seconds=1)
        calls = []
        original = ParserProcess.run

        def capture(parser: ParserProcess, language: str, data: bytes) -> Extraction:
            calls.append(data)
            return original(parser, language, data)

        monkeypatch.setattr(ParserProcess, "run", capture)
        execute(dbengine, cfg, job)
        execute(dbengine, cfg, job)
        with pytest.raises(LostLease), transaction(dbengine, job, 1):
            pytest.fail("stale worker")
        status = c.get(main).json()
        assert [a["outcome"] for a in status["job"]["attempts"]] == [
            "lease_expired",
            "completed",
        ]
        assert len(calls) == 2 and any(b"duty" in data for data in calls)
        monkeypatch.setitem(analysis.VERSIONS, "extractor", "future")
        execute(dbengine, cfg, seed_analysis(c, repo, main, 5))
        new = c.get(main).json()["analysis"]
        assert new["profile"] != status["analysis"]["profile"]
        assert new["stats"]["reused"] == 0 and len(calls) == 16


def test_analysis_atomic_failure_retry_and_cancel(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with browser(local_sources=["project"]) as c:
        uid = enroll(c)
        repo = create(c)
        url = snapshot(c, repo, "base")
        job = seed_analysis(c, repo, url, 2)
        dbengine = engine(c)
        original = analysis.store

        def fail(*args: Any) -> None:
            original(*args)
            raise Failure("failed_validation")

        with monkeypatch.context() as patch:
            patch.setattr(analysis, "store", fail)
            execute(dbengine, Settings(), job)
        state = c.get(url).json()
        assert (
            state["job"]["error"] == "failed_validation" and state["analysis"] is None
        )
        assert c.get(url.removesuffix("/analysis") + "/files").json()["items"]
        with Session(dbengine) as db:
            bind(db, "actor", uid)
            bind(db, "repo", repo.split("/")[-1])
            assert db.scalar(select(Unit)) is None
        wait(
            c,
            c.post(url, json={"retry": str(job)}, headers=headers()).headers[
                "location"
            ],
        )
        earlier = c.get(url).json()["analysis"]
        stop = seed_analysis(c, repo, url, 4)
        assert claim(dbengine, stop, Settings())
        assert (
            c.post(repo + "/index-jobs/" + str(stop) + "/cancel", json={}).status_code
            == 200
        )
        execute(dbengine, Settings(), stop)
        assert c.get(url).json()["analysis"] == earlier


def test_revocation_during_analysis_and_rls() -> None:
    with browser(local_sources=["project"]) as c, browser() as member:
        actor = enroll(c)
        who = enroll(member)
        repo = create(c)
        base = snapshot(c, repo, "base")
        publish(c, base)
        assert (
            c.put(repo + "/members/" + who, json={"role": "owner"}).status_code == 204
        )
        job = seed_analysis(c, repo, base, 3)
        dbengine = engine(c)
        assert claim(dbengine, job, Settings())
        assert member.delete(repo + "/members/" + actor).status_code == 204
        with pytest.raises(LostLease), transaction(dbengine, job, 1):
            pytest.fail("lost authorization")
        status = member.get(base).json()
        assert status["job"]["error"] == "access_revoked" and status["analysis"]
        with Session(dbengine) as db:
            bind(db, "repo", repo.split("/")[-1])
            bind(db, "actor", actor)
            assert db.scalar(select(Unit)) is None
            db.rollback()
            bind(db, "actor", who)
            assert db.scalar(select(Unit)) is None
            bind(db, "repo", repo.split("/")[-1])
            assert db.scalar(select(Unit)) is not None


def test_fresh_graph_pages_on_interconnected_project() -> None:
    with browser(local_sources=["atlas200"]) as c:
        enroll(c)
        response = c.post(
            REPOS, json={"source_kind": "local", "source_locator": "atlas200"}
        )
        repo = REPOS + "/" + response.json()["id"]
        base = snapshot(c, repo, "base")
        analysis_run = publish(c, base)
        assert analysis_run["stats"]["files"] == 400
        for endpoint in (
            "nodes?files=true&",
            "imports?",
            "symbols?",
            "chunks?",
            "cycles?",
        ):
            page = c.get(base + "/" + endpoint + "offset=200&limit=100")
            assert page.status_code == 200, endpoint
            assert page.json()["items"] and len(page.content) <= (128 << 10)
