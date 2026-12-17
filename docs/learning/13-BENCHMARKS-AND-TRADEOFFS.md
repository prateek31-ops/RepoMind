# 13 · Audit a performance claim

**Prerequisites** — Module 07, ratios, percentiles and denominators.

**Goal** — Recompute one dashboard number from a receipt. Watch [CS50 Python · Unit Tests](https://cs50.harvard.edu/python/weeks/5/) for background, then trace this project from memory.

```text
fixture → runner → saved JSON → aggregate test → Results
```

## Concepts and implementation

Read `results` in [test_results.py](../../tests/test_results.py) and trace the bundled aggregates back to their JSON files. The offline test checks data equality. It cannot validate a study design. For medium ingestion, divide the sum of both full worker times by the sum of both incremental times. Each arm has two trials, so the ratio equals the ratio of means. Averaging speedups yields a different statistic.

For retrieval, rank a question's relevant chunks and count the fraction found in the top ten. Reciprocal rank considers the first relevant result. An absent question has no relevant-set denominator. Evaluate abstention separately. In [the agent comparison](../AGENT_RESULTS.md), 6 of 11 abstentions were appropriate. All six absent cases were covered, yet five answerable tasks were missed.

Local sequential trials are useful for repeatable comparisons but cannot establish a service-level latency guarantee. Separate worker elapsed time as reported by the runner from request wall time and queueing. Check [the benchmark notes](../BENCHMARKS.md) for measurement boundaries.

## Interview check

**Can fewer tool calls establish higher accuracy?** Count calls and grade answers separately. A premature abstention can reduce cost while missing an answerable case.

## Practice

Compute the reduction from 234 to 89 calls. Compute reuse from 40 generated vectors out of 1,200. Explain why the two percentages cannot be added.

**Ready to move on when** — Reproduce 62.0% fewer calls and 96.7% reuse, name both denominators and describe how a valid citation could accompany an incorrect answer.

[Official reference · Python statistics](https://docs.python.org/3/library/statistics.html) · [Roadmap](00-LEARNING-ROADMAP.md) · [Next module](14-INTERVIEW-PREPARATION.md)
