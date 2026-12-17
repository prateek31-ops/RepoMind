# 15 · Independent practical assessment

**Prerequisites** — Modules 00–14. Use only the approved synthetic QA project and trusted RepoMind tests.

**Goal** — Make a small change and demonstrate how a regression test catches it. Watch [CS50 Python · Unit Tests](https://cs50.harvard.edu/python/weeks/5/) for background, then trace this project from memory.

```text
prediction → failing assertion → minimal change → focused test → regression
```

## Concepts and implementation

Follow [QA setup](../TESTING.md) in a separate shell. Use the existing generated fixtures if available. Record predictions before each task. No model or GitHub request is needed for the first three.

1. **Trace a rename.** Register `project`, ingest `base`, run analysis and build a lexical index. Open `billing/orders.py` and identify the alias of `tax`. Paste the offline diff from [the demo](../DEMO.md). Trace [affected](../../backend/src/repomind/review.py). Save a table of consumer, evidence line and uncertainty. A file-level import does not prove a specific call executes.
2. **Trace a stale citation.** Ingest `sample` on `base` and `main`. Compare `hello.py` and switch back to the first snapshot. Explain the immutable identifier used by [Snapshot](../../web/src/Ingestion.tsx). Compare your observations with the first [browser test](../../web/e2e/identity.spec.ts).
3. **Trace a failure.** Find the lease checks in [transaction](../../backend/src/repomind/ingestion.py). On paper interleave two attempts around lease expiry. Identify the accepted write and the rejected one. Explain why a retry is cheaper than trying to roll back remote work.
4. **Challenge an AI claim.** Use the saved [investigation](../screenshots/investigate.png). Write one fact, one hypothesis and a boundary test. Follow `grounded` in [agent.py](../../backend/src/repomind/agent.py) to identify which checks can be automated. Keep imported code inert.
5. **Verify a result.** Read [the dashboard test](../../tests/test_results.py). Run `python -m unittest discover -s tests` from the root. Compute one metric by hand and give the path of its source receipt.

Stop the isolated services from the QA shell as described in the demo. Keep the volumes. Synthetic tests favor reproducibility but cannot establish production reliability.

## Interview check

**Why keep the fixture deterministic?** A fixed input isolates the effect of a code change. Follow it with a separate real-world check for external validity.

## Practice

In a separate practice checkout, write a small Python function that accepts two lists of unique document IDs and returns their fused ranking. Use equal weights, one-based ranks and the constant 60. Break equal scores by ID. Test empty lists, disjoint lists, ties and a shared ID. For [A,B] and [B,C], require B first and check both contributions. Compare the logic with [ranking.py](../../backend/src/repomind/ranking.py). Explain how a deterministic tie rule helps a replay.

Then extend the trusted [Playwright suite](../../web/e2e/identity.spec.ts) with a no-match keyword search against the synthetic project. Start with a successful search, submit an absent identifier and assert the old results disappear. Verify that switching back to the known identifier restores an openable source link on desktop and mobile. Keep the exercise separate from the release checkout.

Deliver a one-page incident note with expected behavior, actual observations, evidence and a proposed check. Do not include credentials or real private source.

**Ready to move on when** — Without notes, navigate from the alias to the consumer path, distinguish observations from hypotheses, explain stale-write prevention and reproduce a metric.

[Official reference · Playwright assertions](https://playwright.dev/docs/test-assertions) · [Roadmap](00-LEARNING-ROADMAP.md)
