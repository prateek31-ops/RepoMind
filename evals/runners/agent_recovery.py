"""Outage test restricted to the disposable Phase 6 llama.cpp service."""

import argparse
import json
import os
import subprocess
import time
from pathlib import Path

from agent_eval import prepare, wait
from ingestion import BASE, ROOT, Client


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    out = parser.parse_args().output
    if (
        BASE != "http://127.0.0.1:15176"
        or os.environ.get("COMPOSE_PROJECT_NAME") != "repomind-p6"
        or out.exists()
    ):
        raise SystemExit("Use a fresh output and the local isolated Phase 6 project")
    name = "repomind-p6-generator-1"
    labels = json.loads(
        subprocess.check_output(
            ["docker", "inspect", "--format", "{{json .Config.Labels}}", name]
        )
    )
    if (
        labels["com.docker.compose.project"] != "repomind-p6"
        or labels["com.docker.compose.service"] != "generator"
    ):
        raise SystemExit("Wrong project")
    dataset = json.loads((ROOT / "evals/agent-dev.json").read_bytes())
    c = Client()
    root, conv = prepare(c, dataset)

    def start() -> str:
        job = c.call(
            root + "/runs/ask",
            {"question": dataset["cases"][0]["question"], "conversation_id": conv},
        )
        return root + "/runs/" + str(job["id"])

    path = start()
    deadline = time.monotonic() + 45
    while c.call(path)["state"] != "generating":
        if time.monotonic() > deadline:
            raise TimeoutError("No live generation observed")
        time.sleep(0.08)
    before = time.monotonic()
    cancelled = c.call(path + "/cancel", {})
    cancel_ms = round(1000 * (time.monotonic() - before), 2)
    assert cancelled["state"] == "cancelled" and cancelled["result"] is None
    try:
        subprocess.run(["docker", "stop", name], check=True, timeout=45)
        assert not c.call(root + "/model")["available"]
        failed = wait(c, start())
        assert (
            failed["state"] == "failed"
            and failed["result"] is None
            and failed["error"] == "model_unavailable"
        ), (failed["state"], failed["error"])
    finally:
        before = time.monotonic()
        subprocess.run(["docker", "start", name], check=True, timeout=60)
    while not c.call(root + "/model")["available"]:
        if time.monotonic() - before > 120:
            raise TimeoutError("Provider failed to restart")
        time.sleep(0.5)
    restart_ms = round(1000 * (time.monotonic() - before), 2)
    recovered = wait(c, start())
    assert recovered["state"] == "completed" and recovered["result"]["answer"]
    assert c.call(path)["state"] == "cancelled" and c.call(path)["result"] is None
    report = {
        "commit": dataset["commit"],
        "cancel_during": "generating",
        "cancel_ack_ms": cancel_ms,
        "cancel_result": None,
        "outage_error": failed["error"],
        "outage_attempts": failed["attempt"],
        "outage_elapsed_ms": failed["elapsed_ms"],
        "outage_events": [
            e["outcome"] for e in failed["events"] if e["stage"] != "tool"
        ],
        "restart_ready_ms": restart_ms,
        "new_run": recovered["result"]["status"],
        "new_run_ms": recovered["elapsed_ms"],
    }
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf8", newline="\n")
    print(report)


if __name__ == "__main__":
    main()
