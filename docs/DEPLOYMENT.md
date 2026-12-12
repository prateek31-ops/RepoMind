# Environment and deployment design

Phase 0 inventory on 2026-12-12. No application packages, container images, databases or models were installed by this phase. No service was started. The only installed verification tools were isolated under the ignored `.local/phase0-qa/` directory.

## Host evidence

| Check | Observed | Consequence |
| --- | --- | --- |
| Windows and hardware | Windows 11 Home x64 build 26300, 12 logical processors, about 7.9 GiB physical RAM, 114 GiB free on C at inspection, hypervisor present | Memory is near the [Docker Desktop Windows minimum](https://docs.docker.com/desktop/setup/install/windows-install/). Measure peak usage before enabling local LLMs |
| Workspace | Empty Git repository on master under OneDrive, Git 2.53.0.windows.1, local commit identity available, no remote configured | Keep databases, repository objects, credentials and model caches outside synced folders. Quote paths with spaces |
| Python | Launcher reports Python 3.14.0 only, pip 25.2. No uv, pytest, mypy or Ruff initially on PATH | Run backend and worker on Linux CPython 3.12. Host interpreter suffices for scaffold checks |
| Frontend | Node 24.11.1 and npm 11.6.2 | Engines match sampled frontend packages. Refresh to a supported patched 24.x before locking |
| Containers | Docker Desktop 4.102.0 registered per user. CLI 29.10.1 and Compose v5.8.1 work via explicit path outside sandbox. CLI absent from inspected PATH | Use explicit path or a fresh shell with the CLI exposed |
| Engine | WSL 2 default, docker-desktop distribution stopped. Local desktop-linux named pipe unavailable. No separate Linux development distribution listed | Live Compose, database, broker and worker verification blocked during inspection |
| Optional services | psql, pg_config, redis-cli and Ollama absent from inspected PATH. GPU capacity unverified | Use containerized services and a CPU-first baseline. Do not assume a local model is present |

To repeat the Windows checks in PowerShell, use the registered per-user installation path below. Engine status requires Docker Desktop running. The sandbox restricted WSL access, so status was verified separately with read-only host access.

```powershell
git --version
py -0p
node --version
npm.cmd --version
wsl.exe --list --verbose
$client = Join-Path $env:LOCALAPPDATA 'Programs\DockerDesktop\resources\bin\docker.exe'
& $client --version
& $client compose version
& $client --context desktop-linux version
```

## Candidate compatibility matrix

These are point-in-time registry observations and target families, not a lockfile. For sampled Python releases, checked non-prerelease metadata, Requires-Python against 3.12.12 and at least one non-yanked compatible pure-Python or Linux x86-64 wheel on a glibc 2.36 baseline. Compared selected direct constraints and npm engines and peer ranges. This does not prove complete transitive resolution, native ABI compatibility or successful startup.

| Area | Candidate set checked | Decision and remaining check |
| --- | --- | --- |
| API | FastAPI 0.168.0, Pydantic 2.14.4, pydantic-settings 2.16.4, Uvicorn 0.56.0 | Resolve together and smoke-test OpenAPI and settings |
| Persistence | SQLAlchemy 2.1.10, Alembic 1.20.1, psycopg and psycopg-binary 3.3.10, pgvector Python 0.5.1 | Test sync transactions, extension registration, pooling and migrations |
| Database | [PostgreSQL 17](https://www.postgresql.org/support/versioning/) supported through November 2029. [pgvector](https://github.com/pgvector/pgvector#docker) lists `pgvector/pgvector:1.0.0-pg17-bookworm` | Pin a tested image digest. Verify CREATE EXTENSION vector and cosine query on a clean volume. Python and server extension versions are independent |
| Tasks | [Celery 5.7.0](https://docs.celeryq.dev/en/stable/getting-started/introduction.html), Kombu 5.7.0 Redis extra requires redis-py >=6.4 and <9, observed 8.2.0 | Linux worker because native Windows is unsupported. Test Redis 8.x server against the [client matrix](https://github.com/redis/redis-py#supported-redis-versions), delivery, timeouts and recovery |
| Syntax | tree-sitter 0.27.0, Python and JavaScript grammars 0.25.0, TypeScript 0.23.2, NetworkX 3.7 | Optional core specifiers admit 0.27. Check [language ABI](https://tree-sitter.github.io/py-tree-sitter/classes/tree_sitter.Language.html), queries and TSX fixtures together before pinning |
| AI | LangGraph 1.3.3, MCP 2.3.0, [Sentence Transformers](https://www.sbert.net/docs/installation.html) 6.3.0, Transformers 5.27.1, torch 2.15.0, NumPy 2.5.5 | Transformers satisfies the observed >=5,<6 range. Verify a CPU-specific torch build separately, checkpoint adapter, MCP handshake and model memory. Defer Ollama and model selection to measured fit |
| Web | React and React DOM 19.3.1, TypeScript 7.0.2, [Vite](https://vite.dev/guide/) 8.4.2, plugin-react 6.3.1, Tailwind and Vite integration 4.3.5, TanStack Query 5.108.7, React Flow 13.1.0, Monaco 0.58.0 | [Node 24 LTS](https://nodejs.org/en/about/previous-releases) meets Vite's >=22.12 branch. Observed React and Vite peers align. Verify types, bundling and browser workers |
| Quality | pytest 9.2.0, Ruff 0.17.7, mypy 2.4.1, OpenTelemetry SDK 1.46.1, Vitest 5.1.2, Playwright 1.66.0 | Node meets Vitest and Playwright engine constraints. Match browser binaries and instrumentation versions in CI |

Recheck [PyPI JSON metadata](https://docs.pypi.org/api/json/) and [npm package metadata](https://docs.npmjs.com/cli/commands/npm-view) at adoption. Resolve each phase's complete dependency graph in a clean target environment before installation. Inspect license, security advisories and wheel availability. Pin Python dependencies with hashes, commit package-lock.json and use npm ci. Pin container and model digests. Confirm runtime behavior with integration tests before accepting upgrades.

## Planned local topology

1. Start Docker Desktop in Linux container mode for Phase 1 and verify the server section of the version probe. Validate the future Compose configuration before pulling images.
2. Use private PostgreSQL and Redis services with named Linux volumes, authenticated connections and health probes. Bind only the local web/API entry point to loopback. Run migrations once with a dedicated role before API and worker readiness.
3. Start one worker slot, API and web shell. Set [Redis visibility timeout](https://docs.celeryq.dev/en/stable/getting-started/backends-and-brokers/redis.html) above the longest bounded task and disable broker eviction. Reconcile outstanding jobs on restart. Keep model workloads and optional telemetry collectors off by default.
4. Use non-root processes, read-only source mounts, isolated temporary storage and explicit CPU/memory limits. Never mount the Docker socket. Keep secrets out of images, version control and OneDrive. Use a protected local secret source.
5. Back up PostgreSQL and necessary configuration before upgrades. Verify restore in an isolated environment and validate snapshot counts, access policies and citations. Redis can be repopulated from durable jobs. Roll back with compatible images and schema or restore a verified backup.

Compose files, package manifests, deployment commands and CI are Phase 1 deliverables. No external deployment is authorized.
