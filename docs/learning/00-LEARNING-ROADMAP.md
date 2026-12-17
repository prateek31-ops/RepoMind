# 00 · Learn RepoMind by following one change

**Prerequisites** — Basic Git, Python, SQL and JavaScript. Start with the [walkthrough](../DEMO.md) and a notebook. No AI subscription is needed.

**Goal** — Locate the version behind a displayed line. Watch [MIT · Version Control (Git)](https://missing.csail.mit.edu/2020/version-control/) for background, then trace this project from memory.

```text
branch → commit → snapshot → file → line
```

## Concepts and implementation

Use the authored `project` fixture on branch `base` throughout. In [fixtures.py](../../infra/fixtures.py), `project()` defines `billing/orders.py`. Its `total` function imports `tax` under the alias `vat`. Predict what a rename will change before opening the graph.

Trace one action from [App](../../web/src/main.tsx) through [create_app](../../backend/src/repomind/api.py), a job and a snapshot to a displayed line. A small static fixture makes this repeatable offline after setup. Its predictable structure also makes it easier than an unfamiliar codebase.

## Four weeks, five sessions per week

| Week | Sessions of 45–60 minutes | Deliverable |
| --- | --- | --- |
| 1 | 00, 01, 02, 03, redraw the request | Sequence diagram and access matrix |
| 2 | 04, 05, 06, 07, rank by hand | Lease timeline, invalidation table and graph |
| 3 | 08, 09, 10, 11, rehearse the demo | Evidence trace and review critique |
| 4 | 12, 13, 14, 15, mock interview | Recovery notes and defensible claims |

Spend ten minutes predicting, twenty tracing code, fifteen on an exercise and five explaining from memory. Keep a column for what the tests actually establish. The numbered links below form the complete syllabus.

## Interview check

**Why record both a branch and a commit?** The branch tells you what to refresh. The commit fixes the input for reproducing the answer.

## Practice

Write down the commit, filename, function and expected consumer before starting. Repeat the walkthrough with the browser closed using the code alone.

**Ready to move on when** — Draw where an ID changes from repository to snapshot to analysis to index. Mark which transitions need a worker.

[Official reference · Git objects](https://git-scm.com/book/en/v2/Git-Internals-Git-Objects) · [Release notes](../RELEASE.md)

## Syllabus

- [01 · From a branch to an answer](01-PROJECT-AND-ARCHITECTURE.md)
- [02 · Trace an authenticated API call](02-BACKEND-AND-APIS.md)
- [03 · Identity, isolation and concurrent writes](03-DATABASE-AND-SECURITY.md)
- [04 · What survives a worker crash?](04-REDIS-CELERY-AND-RELIABILITY.md)
- [05 · Reuse without carrying stale data](05-GIT-INGESTION-AND-INCREMENTAL-INDEXING.md)
- [06 · From syntax trees to dependencies](06-TREE-SITTER-AND-GRAPH-ALGORITHMS.md)
- [07 · Rank four ways](07-EMBEDDINGS-BM25-PGVECTOR-AND-RRF.md)
- [08 · Trace a grounded answer](08-RAG-LANGGRAPH-AND-LOCAL-INFERENCE.md)
- [09 · Explain why a change might matter](09-CHANGE-IMPACT-AND-PR-REVIEW.md)
- [10 · Two different trust boundaries](10-GITHUB-AND-MCP.md)
- [11 · Keep evidence tied to the right user](11-FRONTEND-ARCHITECTURE.md)
- [12 · Boot and verify a local stack](12-DOCKER-TESTING-AND-DEPLOYMENT.md)
- [13 · Audit a performance claim](13-BENCHMARKS-AND-TRADEOFFS.md)
- [14 · Defend the design with evidence](14-INTERVIEW-PREPARATION.md)
- [15 · Independent practical assessment](15-HANDS-ON-EXERCISES.md)
