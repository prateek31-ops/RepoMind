# Implementation progress

## Phase 1 — Reproducible foundation · 2026-12-12

Implemented the Linux Python 3.12 API, Alembic migration, least-privilege PostgreSQL runtime, Redis broker, Celery probe, local Compose helper, web shell and GitHub Actions workflow. See [setup](docs/DEPLOYMENT.md), [verification](docs/TESTING.md) and [decision 0005](docs/decisions/0005-foundation.md).

Local checks passed on Windows with Docker Desktop. Pytest passed 18 tests, Vitest passed 9, and Playwright passed 4 on desktop and mobile Edge viewports. Ruff, strict mypy, ESLint, Prettier, strict TypeScript and Vite builds passed. A new volume migrated to 0001_worker_probes. The vector extension reported 1.0.0 and orthogonal cosine distance 1. A real Redis outage produced 503 readiness while liveness stayed at 200. Recovery and worker delivery succeeded. GitHub-hosted CI has not run.

No repository or identity endpoints, model downloads, evaluation results or external deployment. A clean-checkout rehearsal is the remaining Phase 1 release check.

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
