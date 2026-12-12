# 0001 · Runtime and process boundaries

Accepted for design on 2026-12-12.

Indexing and embedding can block requests and exhaust a small host. Use one Python codebase with independently started FastAPI and Linux Celery processes. Keep business rules in shared services. Use synchronous SQLAlchemy sessions for short transactions in worker tasks and sync route handlers. Never hold connections open during model calls or queue waits.

A single in-process background task would lose work on restart. Independent microservices would add deployment, authentication and consistency costs before workload boundaries are measured. Redis provides transport and limits. PostgreSQL holds truth and a transactional outbox covers the database-to-broker gap.

Start with one worker slot and optional model services. Queue delay and resident memory determine whether parsing, embedding and agent execution need separate worker pools. See [compatibility](../DEPLOYMENT.md).
