"""Verify real SSE access loss on two new fixture accounts in isolated QA."""

import json
import os
import time
from urllib.error import HTTPError
from urllib.request import Request

from agent_eval import prepare
from ingestion import BASE, ROOT, Client


def change(c: Client, path: str, method: str) -> None:
    req = Request(
        BASE + "/api/v1" + path,
        b'{"role":"owner"}' if method == "PUT" else None,
        {
            "Origin": BASE,
            "Content-Type": "application/json",
            "X-RepoMind": "1",
            "X-CSRF-Token": c.csrf,
        },
        method=method,
    )
    with c.opener.open(req, timeout=12) as response:
        assert response.status == 204


def main() -> None:
    if (
        BASE != "http://127.0.0.1:15176"
        or os.environ.get("COMPOSE_PROJECT_NAME") != "repomind-p6"
    ):
        raise SystemExit("Select the isolated Phase 6 stack")
    dataset = json.loads((ROOT / "evals/agent-dev.json").read_bytes())
    actor, owner = Client(), Client()
    root, conv = prepare(actor, dataset)
    members = root.split("/snapshots/")[0] + "/members/"
    change(actor, members + owner.call("/me")["id"], "PUT")
    member = members + actor.call("/me")["id"]
    for session_loss in (False, True):
        if session_loss:
            actor = owner
            conv = actor.call(root + "/conversations", {})["id"]
        # Wait for the worker to observe revocation before the next admission.
        deadline = time.monotonic() + 60
        while True:
            try:
                job = actor.call(
                    root + "/runs/investigate",
                    {
                        "conversation_id": conv,
                        "question": dataset["cases"][1]["question"],
                    },
                )
                break
            except HTTPError as err:
                if err.code != 409 or not session_loss or time.monotonic() >= deadline:
                    raise
                time.sleep(1)
        path = root + "/runs/" + job["id"]
        req = Request(BASE + "/api/v1" + path + "/stream", headers={"X-RepoMind": "1"})
        with actor.opener.open(req, timeout=12) as stream:
            assert stream.readline() == b"event: progress\n"
            assert stream.readline().startswith(b"data: ")
            assert stream.readline() == b"\n"
            if session_loss:
                change(actor, "/sessions/current", "DELETE")
            else:
                change(owner, member, "DELETE")
            frames = stream.read(65536)
            assert b"event: closed" in frames
            assert b"event: fragment" not in frames and b"event: terminal" not in frames
        try:
            actor.call(path)
        except HTTPError as err:
            assert err.code == (401 if session_loss else 404)
            print("Stream closed without answer, subsequent GET", err.code)
        else:
            raise AssertionError("Access persisted")


if __name__ == "__main__":
    main()
