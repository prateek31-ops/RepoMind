"""Explicit semantic profile checks, excluded from offline test discovery."""

import math

import pytest
from test_analysis import create, publish, snapshot
from test_identity import browser, enroll
from test_ingestion import headers, wait

from repomind.embeddings import REVISION, Local
from repomind.sources import Failure


def test_native_encoder() -> None:
    provider = Local(12)
    assert provider.request()["revision"] == REVISION
    long = "code " * 1000
    result = provider.encode([long, "price"], 256)
    row = result.rows[0]
    assert row["tokens"] == 1000 and row["windows"] == 4
    assert len(row["value"]) == 384 and math.isclose(
        math.hypot(*row["value"]), 1, abs_tol=1e-5
    )
    assert row == provider.encode([long], 256).rows[0]
    with pytest.raises(Failure):
        provider.encode(["code " * 2000], 32)


def test_real_index() -> None:
    with browser(local_sources=["project"]) as c:
        enroll(c)
        repo = create(c)
        url = snapshot(c, repo, "base")
        analysis = publish(c, url)
        index = url.removesuffix("/analysis") + "/search-index"
        assert c.get(repo + "/search-model").json()["available"]
        for repeat in (False, True):
            job = c.post(
                index, headers=headers(), json=dict(analysis_id=analysis["id"])
            )
            wait(c, job.headers["location"])
            run = c.get(index).json()["index"]
            assert run["configuration"]["provider"] == "local"
            assert (run["stats"]["inference_calls"] == 0) == repeat
            result = c.post(
                repo + "/search",
                json=dict(
                    snapshot_id=run["snapshot_id"],
                    mode="vector",
                    query="calculate price including tax",
                ),
            ).json()
            assert result["mode"] == "vector" and result["items"][0]["cosine"] > 0
