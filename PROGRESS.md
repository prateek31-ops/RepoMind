# Implementation progress

## Phase 3 — Safe incremental repository ingestion · 2026-12-13

Implemented authenticated asynchronous ingestion, GitHub and approved local Git object readers, filtering, immutable manifests, per-repository content reuse, branch pointers, job recovery and an authorized file explorer. [Implementation guide](docs/INGESTION.md), [ADR 0007](docs/decisions/0007-ingestion.md) and [benchmarks](docs/BENCHMARKS.md) preserve the design and measurements.

### Verification and limits

- Local verification covered 89 Pytest, nine Vitest, ten Playwright and five documentation tests, including all 70 earlier cases. Ruff, strict mypy, ESLint, Prettier, TypeScript, Vite, migration and smoke checks are described in [Testing](docs/TESTING.md).
- The main Phase 2 archive inventory contained all prior application tables. A separate populated migration rehearsal preserved one row in each of those seven tables. All eleven prior worker probes survived the main upgrade. The smoke check added a twelfth. Synthetic tests and benchmarks used isolated volumes.
- A killed test worker left the original manifest available. The replacement reclaimed the job at attempt two and published one new version. Real public GitHub acquisition was verified separately on octocat/Hello-World. Synthetic trials used controlled changes to 5% of files and matched full rebuild checksums.
- The public reader has anonymous GitHub and per-attempt limits. Local imports require approved SHA-1 Git metadata mounts. Secret detection is heuristic. Historical storage has no automatic purge. Hosted CI and external deployment have not run.

**Recommended next phase** is Phase 4, syntax and dependencies, pending approval. No AST parsing, model or embedding work started.

## Phase 2 — Identity and repository ownership · Completed locally 2026-12-12

Implemented registration, Argon2id login, expiring and revocable server sessions, CSRF protection, Redis throttling and database audit events. Added repository metadata, grants, scoped read credentials and archival. Browser routes use the same API with protected navigation, session expiry handling and responsive account and repository workflows. See [decision 0006](docs/decisions/0006-identity.md), [permissions](docs/SECURITY.md) and [contracts](docs/API_CONTRACTS.md).

### Verification and limits

- Passed 48 Pytest, nine Vitest, eight Playwright and five documentation tests. The [verification record](docs/TESTING.md) covers regression, role isolation, owner races, outage recovery and static checks. Production assets built locally. Hosted CI remains unverified.
- Verified a pre-upgrade database dump inventory and retained all nine probe records when migrating the main volume to 0002_identity. Alembic reported no drift. The main database had no synthetic accounts or repositories. All five services were healthy, with approximately 537 MiB combined in an [idle sample](docs/DEPLOYMENT.md). The separate test project was stopped without deleting its volume.
- Email remains unverified. No recovery flow, MFA, production TLS termination, automatic audit purge or tamper-proof storage. Local registration accepts only configured source identifiers. GitHub URLs are normalized without network access. No cloning, indexing, model downloads or external deployment.

Phase 2 was approved before Phase 3 began.

## Phase 1 — Reproducible foundation · Completed locally 2026-12-12

Implemented the Linux Python 3.12 API, Alembic migration, least-privilege PostgreSQL runtime, Redis broker, Celery probe, local Compose helper, web shell and GitHub Actions workflow. See [setup](docs/DEPLOYMENT.md), [verification](docs/TESTING.md) and [decision 0005](docs/decisions/0005-foundation.md).

Local checks passed on Windows with Docker Desktop. Pytest passed 18 tests, Vitest passed 9, and Playwright passed 4 on desktop and mobile Edge viewports. Ruff, strict mypy, ESLint, Prettier, strict TypeScript and Vite builds passed. A new volume migrated to 0001_worker_probes. The vector extension reported 1.0.0 and orthogonal cosine distance 1. A real Redis outage produced 503 readiness while liveness stayed at 200. Recovery and worker delivery succeeded. GitHub-hosted CI has not run.

### Reproduction and limits

- Rehearsed implementation commit `0a699c6` from a clean local Git clone with another Compose project, a fresh PostgreSQL volume and separate loopback ports. Docker could reuse cached image layers. All five services reached healthy and the migration exited zero. Alembic confirmed head and no schema drift.
- Repeated the 18 backend tests, 9 web unit tests, 5 documentation checks, lint, formatting, type checks, Linux Vite build and the outage smoke test. Stopping PostgreSQL separately returned 503 readiness and 200 liveness. The previous probe persisted across restart and a new worker round trip succeeded. Shut down the rehearsal containers and networks without deleting volumes.
- The [resource sample](docs/DEPLOYMENT.md) totaled roughly 512 MiB across the main containers. npm audit reported no known vulnerabilities. The PyPI metadata check found no active listed advisory for the 54 locked registry releases. These are point-in-time checks. Tracked files contained no generated local credentials or recognized private-key markers.
- No repository or identity endpoints, model downloads, evaluation results or external deployment. OpenTelemetry hooks have no exporter. GitHub Actions is configured and awaits its first hosted run.

Phase 1 was approved before Phase 2 began.

## Phase 0 — Design and readiness · Completed 2026-12-12

Scope is limited to planning, environment inspection, documentation and the directory scaffold. No application, schema migrations, live endpoints, model inference or benchmarks exist yet.

- Inspected the empty repository, Windows host, WSL, Docker, Git, Python and Node toolchains. Checked sampled release metadata, wheel tags, peer constraints and infrastructure support. See [deployment notes](docs/DEPLOYMENT.md).
- Mapped the [project requirements](docs/PROJECT_SPEC.md) to [phases and acceptance criteria](PLAN.md). Recorded [four design decisions](docs/decisions/README.md), the proposed schema, contracts, pipelines, agent limits, risk register and evaluation protocol.
- Created tracked roots for the backend, frontend, infrastructure and evaluations. Added standard-library documentation checks. Installed only isolated development checks for lint and type verification.

### Verification

- Passed five standard-library tests covering required documents, directory layout, local links, Markdown hygiene and phase gates.
- Ruff lint and formatting checks and strict mypy targeting Python 3.12 passed on the documentation tests. Git whitespace checks passed. No application test suite exists at this stage.

### Blockers and next phase

Docker Desktop is installed but its WSL 2 distribution was stopped and the Linux engine was unreachable. The CLI was accessible by explicit path. Python 3.12 is absent on the host. Target Linux containers for Python and Celery. The small memory budget warrants measuring model fit separately. No full application dependency resolution, native grammar loading, container smoke tests or model runs have been attempted.

This historical snapshot is superseded by the Phase 1 verification above.
