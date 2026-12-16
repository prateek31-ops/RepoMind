"""Exercise the official client with a disposable single-snapshot grant."""

import hashlib
import os
import secrets
import subprocess

from agent_eval import wait
from ingestion import BASE, ROOT, Client

if (
    BASE != "http://127.0.0.1:15176"
    or os.environ.get("COMPOSE_PROJECT_NAME") != "repomind-p6"
):
    raise SystemExit("QA only")
c = Client()
repo = c.create("project")
c.run(repo, "base")
sid = c.call(repo + "/snapshots")["items"][0]["id"]
root = repo + "/snapshots/" + sid
stages: list[tuple[str, dict[str, str]]] = [
    ("/analysis", {}),
    ("/search-index", {"kind": "lexical"}),
]
for suffix, body in stages:
    if body:
        body["analysis_id"] = c.call(root + "/analysis")["analysis"]["id"]
    job = c.call(root + suffix, body)
    assert wait(c, repo + "/index-jobs/" + job["id"])["state"] == "completed"
token = "rm_" + secrets.token_urlsafe(32)
url = root + "/analysis/mcp-grant"
grant = c.call(url, {"fingerprint": hashlib.sha256(token.encode()).hexdigest()})
try:
    subprocess.run(
        ["node", str(ROOT / "mcp/check.mjs")],
        check=True,
        timeout=60,
        env=dict(
            os.environ, REPOMIND_TOKEN=token, REPO=grant["repository"], SNAPSHOT=sid
        ),
    )
finally:
    c.call(url, {"fingerprint": None})  # type: ignore[dict-item]
