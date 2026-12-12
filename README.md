# RepoMind

RepoMind is a planned code intelligence platform for answering questions about a repository, investigating issues, tracing change impact and reviewing pull requests with verifiable source references.

**Phase 0 contains design documents, a directory scaffold and documentation checks.** There is no application to launch, database to migrate or benchmark result to report yet.

## Start here

- [Project scope](docs/PROJECT_SPEC.md) · [Phase plan and acceptance criteria](PLAN.md) · [Verified progress](PROGRESS.md)
- [Architecture](docs/ARCHITECTURE.md) · [Database design](docs/DATABASE_DESIGN.md) · [API contracts](docs/API_CONTRACTS.md)
- [Security](docs/SECURITY.md) · [Environment and compatibility](docs/DEPLOYMENT.md) · [Verification and evaluation](docs/TESTING.md)
- [Architecture decisions](docs/decisions/README.md) · [Contributor instructions](AGENTS.md)

## Check the scaffold

From the repository root with Python 3.12 or newer, run the standard-library checks below. They require no containers or model downloads.

```sh
python -m unittest discover -s tests -v
git diff --check
```

Phase 1 will establish the development runtime, real database and queue connectivity, health checks and continuous integration. See the plan for what qualifies as complete.
