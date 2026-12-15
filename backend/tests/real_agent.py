"""Opt-in live worker and GGUF smoke. Never run in the offline suite."""

import time

import pytest
from test_agent import prepare
from test_identity import browser, enroll
from test_ingestion import headers


@pytest.mark.integration
def test_live_conversation_and_issue() -> None:
    with browser(local_sources=["agentlab"]) as c:
        enroll(c)
        _, root, conv = prepare(c, True)
        assert c.get(root + "/model").json()["available"]
        for task, question in (
            ("ask", "What does refund() return for an accepted refund?"),
            ("investigate", "checkout() fails when role is a guest."),
        ):
            response = c.post(
                root + "/runs/" + task,
                headers=headers(),
                json=dict(conversation_id=conv, question=question),
            )
            assert response.status_code == 202
            url = response.headers["location"]
            deadline = time.monotonic() + 130
            while time.monotonic() < deadline:
                record = c.get(url).json()
                if record["done"]:
                    break
                time.sleep(0.4)
            assert record["state"] == "completed", record
            event = record["events"][-1]
            assert event["outcome"] == "validated" and event["output_tokens"] > 0, (
                record
            )
            assert event["input_tokens"] + event["output_tokens"] <= 2048
            answer = record["result"]["answer"]
            assert bool(answer.get("test") and answer.get("fix")) == (
                task == "investigate"
            )
            if task == "investigate":
                lead = record["result"]["branches"][0]
                assert lead["guard_line"] == 5 and lead["exception_line"] == 6
                assert lead["evidence"] in record["result"]["context"]
                assert lead["related"]
                related = c.get(url + "/evidence/" + lead["related"][0]).json()
                assert related["symbol"] == "can_ship"
            ref = c.get(url + "/evidence/" + answer["evidence"]).json()
            assert ref["commit"] == record["commit"] and ref["text"]
        assert len(c.get(root + "/conversations/" + conv).json()["items"]) == 2
