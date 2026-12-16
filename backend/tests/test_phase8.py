import json
from typing import Any
from uuid import uuid4

import pytest
from test_analysis import create, publish, snapshot
from test_identity import browser, enroll
from test_ingestion import headers, wait

from repomind.config import Settings
from repomind.github import Import, fetch, number
from repomind.security import digest
from repomind.sources import Budget, Failure, GitHub


@pytest.mark.parametrize(
    "url",
    [
        "https://github.com/x/y/pull/1",
        "https://github.com/a/b/issues/1",
        "https://github.com/a/b/pull/1?x",
        "0",
        "../pull/2",
        "https://github.com@host/a/b/pull/2",
    ],
)
def test_links(url: str) -> None:
    with pytest.raises(Failure):
        number("a/b", Import(kind="pull", url=url))


def test_acquire(monkeypatch: pytest.MonkeyPatch) -> None:
    gh = GitHub("a/b", Budget(Settings()))
    base = "1" * 40
    row = dict(
        number=1,
        title="Change",
        state="open",
        body="Example",
        base=dict(sha=base),
        head=dict(sha="2" * 40),
        changed_files=1,
    )

    def get(path: str, *args: Any) -> dict[str, Any]:
        if not path:
            return dict(
                private=False,
                visibility="public",
                full_name="a/b",
                default_branch="main",
            )
        if path.startswith("/compare"):
            return dict(merge_base_commit=dict(sha=base))
        return row

    monkeypatch.setattr(gh, "get", get)
    pages = []

    def download(host: str, path: str, *args: Any) -> bytes:
        pages.append(path)
        first = 50 if path.endswith("=2") else 0
        return json.dumps(
            [
                dict(
                    filename=f"x{i}.py",
                    sha="f" * 40,
                    status="modified",
                    patch="@@ -1 +1 @@\n-old\n+new",
                )
                for i in range(first, min(first + 50, int(str(row["changed_files"]))))
            ]
        ).encode()

    monkeypatch.setattr(gh, "download", download)
    request = Import(kind="pull", url="https://github.com/A/b/pull/1")
    assert fetch(gh, request, base)["patch"].startswith("--- a/x0.py")
    assert not fetch(gh, request, "3" * 40)["patch"]
    assert fetch(gh, Import(kind="issues", url="1"), base)["description"].endswith(
        "Example"
    )
    row["changed_files"] = 51
    assert not fetch(gh, request, base)["patch"] and pages[-1].endswith("page=2")

    def limited() -> str:
        raise Failure("rate_limited", True)

    monkeypatch.setattr(gh, "verify", limited)
    with pytest.raises(Failure, match="rate_limited"):
        fetch(gh, request, base)


@pytest.mark.integration
def test_grant() -> None:
    with browser(local_sources=["project"]) as c:
        enroll(c)
        repo = create(c)
        base = snapshot(c, repo, "base")
        run = publish(c, base)
        job = c.post(
            base.removesuffix("/analysis") + "/search-index",
            headers=headers(),
            json=dict(analysis_id=run["id"], kind="lexical"),
        )
        wait(c, job.headers["location"])
        token = "rm_" + uuid4().hex + "a" * 11
        grant = base + "/mcp-grant"
        url = base + "/mcp-call"
        auth = {"Authorization": "Bearer " + token}
        result = c.post(grant, json=dict(fingerprint=digest(token)))
        assert result.status_code == 200 and token not in result.text
        q = dict(name="find_symbol", query="tax")
        assert c.post(url, json=q).status_code == 401
        other = snapshot(c, repo, "main")
        assert c.post(other + "/mcp-call", headers=auth, json=q).status_code == 401
        assert (
            c.post(
                url.replace(repo.split("/")[-1], str(uuid4())), headers=auth, json=q
            ).status_code
            == 401
        )
        ref = c.post(url, headers=auth, json=q).json()["result"]["refs"][0]
        for args in [
            dict(name="read_source_range", file=ref["file_id"], start=1, end=41),
            q | {"path": "x"},
            dict(name="write"),
        ]:
            assert c.post(url, headers=auth, json=args).status_code == 422
        assert c.post(grant, json=dict(fingerprint=None)).status_code == 200
        assert c.post(url, headers=auth, json=q).status_code == 401
