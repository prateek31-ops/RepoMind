"""Offline ranking and database tests. The deterministic encoder lives only here."""

import math
from datetime import timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_analysis import create, publish, snapshot
from test_identity import REPOS, browser, engine, enroll
from test_ingestion import headers, wait

from repomind import indexing, search
from repomind.config import Settings
from repomind.embeddings import Batch, Local, assemble, check_inputs, checked, key
from repomind.ingestion import LostLease, claim, execute, now, transaction
from repomind.models import Job
from repomind.ranking import bm25, fusion, order, terms, tokens
from repomind.search_store import Document, Embedding, Posting, SearchIndex
from repomind.security import bind
from repomind.sources import Failure


def test_enrichment_and_key() -> None:
    text = assemble("enriched", "return x", "p/a.py", "python", "A.get", "z" * 300)
    assert text == "python\np/a.py\nA.get\n" + "z" * 256 + "\nreturn x"
    assert key("a", text) != key("b", text)
    assert key("a", text) != key("a", text.replace("p/", "q/"))
    assert (
        assemble("source", "return x", "p/a.py", "python", "A.get", "doc") == "return x"
    )


@pytest.mark.parametrize(
    "inputs", [[], [""], ["x"] * 33, ["é" * 8193], ["token=" + "x" * 20]]
)
def test_reject(inputs: list[str]) -> None:
    with pytest.raises(Failure):
        check_inputs(inputs)


@pytest.mark.parametrize(
    "value", [[1.0], [0.0] * 384, [math.nan] * 384, [2.0] + [0.0] * 383]
)
def test_bad_vector(value: list[float]) -> None:
    with pytest.raises(Failure):
        checked(Batch([dict(value=value, tokens=1, windows=1)], 1), 1)


@pytest.mark.parametrize(
    "data",
    [
        {},
        {"rows": None, "calls": 1},
        {"rows": [None], "calls": 1},
        {"rows": [{}], "calls": "1"},
        {"rows": [dict(value=[1] + [0] * 383, windows=True, tokens=1)], "calls": 1},
        {"rows": [dict(value=[1] + [0] * 383, windows=1, tokens=255)], "calls": 1},
        {"rows": [dict(value=[10**500] + [0] * 383, windows=1, tokens=1)], "calls": 1},
    ],
)
def test_malformed_model_payload(
    monkeypatch: pytest.MonkeyPatch, data: dict[str, Any]
) -> None:
    provider = Local(1)
    monkeypatch.setattr(provider, "request", lambda body: data)
    with pytest.raises(Failure, match="model_response"):
        provider.encode(["total"], 256)


def test_scoring() -> None:
    assert {
        "src/httpserver.get_id",
        "httpserver",
        "http",
        "server",
        "get_id",
        "get",
        "id",
    } <= set(tokens("src/HTTPServer.get_id"))
    assert terms("def get_id", "p/a", "A.get_id", "get")["get"] == 5
    assert bm25(2, 1, 20, 3, 10) == pytest.approx(math.log(4 / 1.5) * 4.4 / 4.1)
    assert bm25(0, 0, 0, 0, 0) == 0
    scores = fusion([([1, 1, 2], 1), ([3, 2], 1)], 60)
    assert scores == {1: 1 / 61, 2: 2 / 62, 3: 1 / 61}
    assert order(scores, 3) == [2, 1, 3]


class Double:
    revision = "offline-v1"
    offline = False

    def __init__(self) -> None:
        self.inputs: list[str] = []

    def encode(self, inputs: list[str], limit: int) -> Batch:
        if self.offline:
            raise Failure("model_unavailable")
        self.inputs.extend(inputs)
        rows = []
        for s in inputs:
            values = (
                [1.0, 0.0] if s == "total" or "def total(" in s else [0.0, 1.0]
            ) + [0.0] * 382
            rows.append(dict(value=values, tokens=1, windows=1))
        return Batch(rows, len(rows))


@pytest.fixture
def double(monkeypatch: pytest.MonkeyPatch) -> Double:
    model = Double()
    for module in (indexing, search):
        monkeypatch.setattr(module, "Local", lambda timeout: model)
    return model


def seed(c: TestClient, url: str, generation: int) -> UUID:
    repo = url.split("/snapshots/")[0]
    rid = UUID(repo.split("/")[-1])
    uid = c.get("/api/v1/me").json()["id"]
    key = uuid4()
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
                search_analysis_id=UUID(c.get(url).json()["analysis"]["id"]),
                search_kind="enriched",
            )
        )
    return key


def status(c: TestClient, url: str) -> dict[str, Any]:
    data: dict[str, Any] = c.get(url.removesuffix("/analysis") + "/search-index").json()
    return data


def build(c: TestClient, url: str, generation: int) -> dict[str, Any]:
    job = seed(c, url, generation)
    execute(engine(c), Settings(), job)
    response = status(c, url)
    assert response["job"]["state"] == "completed", response["job"]
    result: dict[str, Any] = response["index"]
    assert result["id"] == str(job)
    return result


@pytest.mark.integration
def test_lexical_job() -> None:
    with browser(local_sources=["project"]) as c:
        enroll(c)
        repo = create(c)
        url = snapshot(c, repo, "base")
        run = publish(c, url)
        endpoint = url.removesuffix("/analysis") + "/search-index"
        key = headers()
        body = dict(analysis_id=run["id"], kind="lexical")
        job = c.post(endpoint, headers=key, json=body)
        assert job.status_code == 202
        assert c.post(endpoint, headers=key, json=body).json()["id"] == job.json()["id"]
        assert (
            c.post(endpoint, headers=key, json=dict(body, kind="source")).status_code
            == 409
        )
        wait(c, job.headers["location"])
        assert c.get(url).json()["job"]["id"] == run["id"]
        q = dict(snapshot_id=url.split("/")[-2], query="total")
        assert c.post(repo + "/search", json=q).status_code == 409
        assert (
            c.post(repo + "/search", json=dict(q, fallback=True)).json()[
                "fallback_reason"
            ]
            == "lexical_only"
        )
        for value in (" ", "a" * 2001, "token=" + "x" * 20, "bad\x00value"):
            resp = c.post(repo + "/search", json=dict(q, query=value))
            assert resp.status_code == 422
            if value.strip():
                assert value not in resp.text
        assert not c.post(
            repo + "/search", json=dict(q, query="zqqx77", mode="keyword")
        ).json()["items"]


@pytest.mark.integration
def test_filters_cosine_graph_and_access(double: Double) -> None:
    with (
        browser(local_sources=["project"], search_neighbors=2) as c,
        browser() as other,
    ):
        enroll(c)
        who = enroll(other)
        repo = create(c)
        url = snapshot(c, repo, "base")
        publish(c, url)
        run = build(c, url, 3)
        endpoint = repo + "/search"
        q = dict(
            snapshot_id=run["snapshot_id"],
            index_id=run["id"],
            query="total",
            mode="vector",
        )
        before = len(double.inputs)
        for invalid in (
            {"query": " ".join(str(i) for i in range(129))},
            {"query": "token=" + "x" * 20},
            {"path": "password=" + "x" * 16},
            {"kinds": ["secret=canary"]},
            {"fallback": "yes"},
        ):
            denied = c.post(endpoint, json=q | invalid)
            assert denied.status_code == 422 and "canary" not in denied.text
        assert len(double.inputs) == before
        result = c.post(endpoint, json=q).json()["items"]
        assert result[0]["cosine"] == 1 and result[1]["cosine"] == 0
        assert result[0]["symbol"] == "total" and result[0]["start_line"] == 4
        assert (
            result[0]["commit_oid"] == run["commit_oid"]
            and "def total(" in result[0]["excerpt"]
        )
        assert all("value" not in h for h in result)
        assert c.post(endpoint, json=q).json()["items"] == result
        for mode in ("keyword", "vector", "hybrid", "dependency_hybrid"):
            selected = c.post(
                endpoint,
                json=dict(
                    q,
                    mode=mode,
                    kinds=["function"],
                    languages=["python"],
                    path="billing/orders",
                ),
            ).json()["items"]
            assert [h["symbol"] for h in selected] == ["total"]
            assert not c.post(endpoint, json=dict(q, mode=mode, path="%")).json()[
                "items"
            ]
        assert c.post(endpoint, json=dict(q, candidates=2)).status_code == 422
        expanded = c.post(
            endpoint, json=dict(q, mode="dependency_hybrid", top_k=20)
        ).json()["items"]
        assert len({h["chunk_id"] for h in expanded}) == len(expanded)
        links = [h["graph"] for h in expanded if h["graph"]]
        assert 0 < len(links) <= 2 and all(
            g["resolution"] in ("exact", "heuristic") for g in links
        )
        double.offline = True
        assert c.post(endpoint, json=q).status_code == 409
        assert c.post(endpoint, json=dict(q, fallback=True)).json()["mode"] == "keyword"
        double.offline = False
        member = repo + "/members/" + who
        assert c.put(member, json={"role": "viewer"}).status_code == 204
        assert other.post(endpoint, json=q).status_code == 200
        index = url.removesuffix("/analysis") + "/search-index"
        assert (
            other.post(
                index, headers=headers(), json=dict(analysis_id=run["analysis_id"])
            ).status_code
            == 403
        )
        assert c.delete(member).status_code == 204
        count = len(double.inputs)
        assert other.post(endpoint, json=q).status_code == 404
        assert len(double.inputs) == count
        for path in (index, repo + "/evaluations", repo + "/search-model"):
            assert other.get(path).status_code == 404
        with Session(engine(c)) as db:
            bind(db, "actor", who)
            bind(db, "repo", repo.split("/")[-1])
            for table in (SearchIndex, Embedding, Document, Posting):
                assert db.scalar(select(table)) is None


@pytest.mark.integration
def test_test_filter_applies_to_all_branches(double: Double) -> None:
    with browser(local_sources=["portal"]) as c:
        enroll(c)
        created = c.post(REPOS, json=dict(source_kind="local", source_locator="portal"))
        assert created.status_code == 201
        repo = REPOS + "/" + created.json()["id"]
        url = snapshot(c, repo, "main")
        publish(c, url)
        run = build(c, url, 3)
        for mode in ("keyword", "vector", "hybrid", "dependency_hybrid"):
            q = dict(
                snapshot_id=run["snapshot_id"],
                query="test_viewer_is_read_only",
                mode=mode,
                path="tests/",
            )
            assert c.post(repo + "/search", json=q).json()["items"]
            filtered = c.post(repo + "/search", json=dict(q, include_tests=False))
            assert not filtered.json()["items"]


@pytest.mark.integration
def test_reuse_rename_and_revision(double: Double) -> None:
    with (
        browser(local_sources=["project"]) as c,
        browser(local_sources=["project"]) as other,
    ):
        enroll(c)
        enroll(other)
        repo = create(c)
        base = snapshot(c, repo, "base")
        publish(c, base)
        first = build(c, base, 3)
        double.inputs.clear()
        repeat = build(c, base, 4)
        assert not double.inputs and repeat["fingerprint"] == first["fingerprint"]
        main = snapshot(c, repo, "main")
        publish(c, main)
        update = build(c, main, 7)
        assert update["stats"]["generated"] == len(double.inputs) == 4
        assert any("billing/ledger.py" in t for t in double.inputs)
        assert update["stats"]["invalidated"] >= 3
        q = dict(
            snapshot_id=first["snapshot_id"],
            index_id=first["id"],
            query="log",
            path="billing/audit",
        )
        assert c.post(repo + "/search", json=q).json()["items"]
        assert (
            c.post(
                repo + "/search", json=dict(q, snapshot_id=update["snapshot_id"])
            ).status_code
            == 404
        )
        fresh = snapshot(other, create(other), "main")
        publish(other, fresh)
        full = build(other, fresh, 3)
        assert (
            full["fingerprint"] == update["fingerprint"] and not full["stats"]["reused"]
        )
        double.revision = "offline-v2"
        assert c.post(repo + "/search", json=q).status_code == 409
        new = build(c, main, 8)
        assert new["profile"] != update["profile"] and new["stats"]["reused"] == 0


@pytest.mark.integration
def test_recovery_atomicity_cancellation(
    double: Double, monkeypatch: pytest.MonkeyPatch
) -> None:
    with browser(local_sources=["project"]) as c, browser() as m:
        uid = enroll(c)
        who = enroll(m)
        repo = create(c)
        url = snapshot(c, repo, "base")
        publish(c, url)
        cfg = Settings()
        dbengine = engine(c)
        original = indexing.publish

        def fail(*args: Any) -> None:
            original(*args)
            raise Failure("test_rollback")

        job = seed(c, url, 3)
        with monkeypatch.context() as patch:
            patch.setattr(indexing, "publish", fail)
            execute(dbengine, cfg, job)
        assert (
            status(c, url)["job"]["error"] == "test_rollback"
            and status(c, url)["index"] is None
        )
        execute(dbengine, cfg, job)
        stop = seed(c, url, 4)
        assert claim(dbengine, stop, cfg)
        assert (
            c.post(repo + "/index-jobs/" + str(stop) + "/cancel", json={}).status_code
            == 200
        )
        execute(dbengine, cfg, stop)
        assert status(c, url)["index"] is None
        job = seed(c, url, 5)
        assert claim(dbengine, job, cfg) and not claim(dbengine, job, cfg)
        with transaction(dbengine, job, 1) as (_, work, _repo):
            work.lease_until = now() - timedelta(seconds=1)
        execute(dbengine, cfg, job)
        execute(dbengine, cfg, job)
        with pytest.raises(LostLease), transaction(dbengine, job, 1):
            pytest.fail("stale worker")
        state = status(c, url)
        assert state["index"]["stats"]["reused"] == 0
        assert [x["outcome"] for x in state["job"]["attempts"]] == [
            "lease_expired",
            "completed",
        ]
        assert (
            c.put(repo + "/members/" + who, json={"role": "owner"}).status_code == 204
        )
        job = seed(c, url, 6)
        assert claim(dbengine, job, cfg)
        assert m.delete(repo + "/members/" + uid).status_code == 204
        with pytest.raises(LostLease), transaction(dbengine, job, 1):
            pytest.fail("revoked")
        assert status(m, url)["index"] == state["index"]


@pytest.mark.integration
def test_search_retry_failure_and_permissions(
    double: Double, monkeypatch: pytest.MonkeyPatch
) -> None:
    with browser(local_sources=["project"]) as c, browser() as m:
        uid = enroll(c)
        who = enroll(m)
        repo = create(c)
        url = snapshot(c, repo, "base")
        run = publish(c, url)
        index = url.removesuffix("/analysis") + "/search-index"
        double.offline = True
        job = seed(c, url, 3)
        execute(engine(c), Settings(), job)
        state = status(c, url)
        assert (
            state["index"] is None
            and state["job"]["attempts"][0]["embedding_stats"]["failed"] == 8
        )
        retry = dict(retry=str(job), analysis_id=run["id"])
        assert (
            c.post(
                index, headers=headers(), json=dict(retry, kind="lexical")
            ).status_code
            == 409
        )
        assert c.post(index, headers=headers(), json=retry).status_code == 202
        next_job = status(c, url)["job"]
        if not next_job["finished_at"]:
            c.post(repo + "/index-jobs/" + next_job["id"] + "/cancel", json={})
        double.offline = False
        ready = build(c, url, 5)
        assert (
            c.put(repo + "/members/" + who, json={"role": "owner"}).status_code == 204
        )
        encode = double.encode

        def revoke(inputs: list[str], limit: int) -> Batch:
            assert m.delete(repo + "/members/" + uid).status_code == 204
            return encode(inputs, limit)

        monkeypatch.setattr(double, "encode", revoke)
        result = c.post(
            repo + "/search", json=dict(query="total", snapshot_id=ready["snapshot_id"])
        )
        assert result.status_code == 404 and "excerpt" not in result.text
