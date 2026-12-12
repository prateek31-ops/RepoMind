# RepoMind

RepoMind is a code intelligence platform in development. Phase 2 supports local accounts, private workspaces, repository metadata, membership management, scoped read credentials and security audit events. The public service status page and worker diagnostic remain available. No source files are fetched or indexed yet.

## Run locally

Start Docker Desktop in Linux container mode. Use a terminal in the repository root with Python 3.12 or newer. The helper uses only the standard library on the host. Application Python runs inside Linux containers.

```powershell
python infra/compose.py config --quiet
python infra/compose.py up -d --build --wait --wait-timeout 120
python infra/smoke.py
```

Open [System status](http://127.0.0.1:5173), [API docs](http://127.0.0.1:8000/docs) or [readiness](http://127.0.0.1:8000/health/ready). The smoke check requests a real Celery task. Refresh the page to see its result.

## Use your workspace

1. [Create an account](http://127.0.0.1:5173/register) with a valid email and a 15–128 character passphrase containing at least four distinct characters. No email is sent and addresses are unverified.
2. Sign in and open [Repositories](http://127.0.0.1:5173/repositories). Choose **Add repository** and enter a public GitHub HTTPS URL. The application validates its shape offline. Local IDs require an operator allowlist.
3. To share a record, ask the other user to copy their account ID from their workspace. Confirm it independently before granting a role. Only owners can grant access or archive the record.

The local stack accepts loopback HTTP and registration. Do not expose it externally. For upgrades, preserve the credential file and volume and follow the [deployment guide](docs/DEPLOYMENT.md).

## Stop the stack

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
