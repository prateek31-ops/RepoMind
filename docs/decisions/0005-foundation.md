# 0005 · Local foundation and diagnostics

Accepted and exercised on 2026-12-12.

## Runtime and installation

Use Python 3.12 on glibc Linux with one prefork worker slot. The 8 GB Windows host has roughly 3.8 GiB available to Docker. Keep the test environment in an opt-in Compose profile. A short-lived migration command gates API and worker startup using [Compose completion conditions](https://docs.docker.com/compose/how-tos/startup-order/). The web shell uses the Vite [same-origin proxy](https://vite.dev/config/server-options#server-proxy) so development needs no wildcard CORS policy.

Use digest-pinned images, [uv locked sync](https://docs.astral.sh/uv/guides/integration/docker/), binary wheels and npm ci with install scripts disabled. Python's lock covers one minor version. psycopg binary avoids a compiler toolchain. The vector smoke test uses the native SQL operator, so no Python vector or numerical library is needed. TypeScript 5.9.3 fits the installed typescript-eslint 8.75.0 peer range below 6.1. Node 24.11.1 on Windows and 24.24.0 in Docker both built the app. The test client uses Starlette's recommended httpx2 adapter.

## State and access

Database initialization provisions pgvector and two limited roles once. Alembic owns schema changes. [SQLAlchemy pre-ping](https://docs.sqlalchemy.org/en/21/core/pooling.html#disconnect-handling-pessimistic) and two connections per engine limit stale sessions and memory. Use short sessions and no database transaction while waiting on Redis.

The first persistent record is an operator-initiated worker check. A queue UUID and PostgreSQL row verify cross-process delivery and give the UI a durable timestamp without exposing unauthenticated writes. Avoid an extra Celery result backend. The task is idempotent under redelivery. A crashed producer can leave a queued record, and broker messages are ephemeral. Phase 3 must implement the proposed job lease and transactional outbox before accepting real repository work.

Use a local helper to generate random credentials in per-user storage away from synced project files. This introduces a host Python prerequisite for the helper only. Anyone with Docker control can read container environments. Before production, adopt managed secrets, TLS and authenticated access. Keep private infrastructure ports unpublished.
