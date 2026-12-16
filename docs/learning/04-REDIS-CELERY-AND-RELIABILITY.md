# 04 · What survives a worker crash?

**Prerequisites** — Module 03, transaction boundaries and queues.

## Concepts and implementation

Read `dispatch`, `relay`, `claim`, `transaction` and `finish` in [ingestion.py](../../backend/src/repomind/ingestion.py). The relay reserves due IDs through `rm_dispatch()`. [Celery](../../backend/src/repomind/worker.py) transports JSON tasks with late acknowledgement and prefetch one. Redis persistence is off. The durable job is in SQL.

Trace a worker that claims attempt 1 at t=0, then disappears. Its 45-second lease eventually expires without renewal. A later delivery may claim attempt 2 within the retry budget. Before publishing, `transaction` checks the requesting role, attempt number, lease and terminal state under locks. A late attempt 1 cannot publish just because it still has computed bytes. `publish` also guards branch generation so an older request cannot advance a newer pointer.

Short leases recover sooner but can duplicate computation. Long leases delay recovery. A probe checks a round trip, while [ingestion tests](../../backend/tests/test_ingestion.py) exercise the stronger invariants.

## Practice

Draw timelines for a lost message before claim, a duplicate during the lease and a stale completion. Mark the SQL write that protects each case.

**Ready to move on when** — Explain why late acknowledgement alone cannot guarantee exactly-once execution and distinguish a retryable failure from a lost lease.

[Official reference · Celery task semantics](https://docs.celeryq.dev/en/stable/userguide/tasks.html) · [Roadmap](00-LEARNING-ROADMAP.md) · [Next module](05-GIT-INGESTION-AND-INCREMENTAL-INDEXING.md)
