# RepoMind

RepoMind is a code intelligence platform in development. Phase 1 provides a working local stack, a responsive service status page and a real end-to-end worker check. Repository access, indexing and AI features are future phases.

## Run locally

Start Docker Desktop in Linux container mode. Use a terminal in the repository root with Python 3.12 or newer. The helper uses only the standard library on the host. Application Python runs inside Linux containers.

```powershell
python infra/compose.py config --quiet
python infra/compose.py up -d --build --wait --wait-timeout 120
python infra/smoke.py
```

Open [System status](http://127.0.0.1:5173), [API docs](http://127.0.0.1:8000/docs) or [readiness](http://127.0.0.1:8000/health/ready). The smoke check requests a real Celery task. Refresh the page to see its result.

```powershell
python infra/compose.py ps -a
python infra/compose.py stop
```

Use the same up command to resume. The helper generates local credentials outside the checkout on first use. Preserve them with the database volume. No model, external account or paid service is required.

## Project guide

- [Setup, configuration and troubleshooting](docs/DEPLOYMENT.md) · [Test commands](docs/TESTING.md) · [Verified progress](PROGRESS.md)
- [Scope](docs/PROJECT_SPEC.md) · [Plan and acceptance criteria](PLAN.md) · [Contributor instructions](AGENTS.md)
- [Architecture](docs/ARCHITECTURE.md) · [Database](docs/DATABASE_DESIGN.md) · [API](docs/API_CONTRACTS.md)
- [Security boundaries](docs/SECURITY.md) · [Decision records](docs/decisions/README.md)
