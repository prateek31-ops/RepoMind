# Local setup and operations

## Requirements and startup

Use Docker Desktop with the WSL 2 Linux engine or Docker Engine on Linux, a current Docker Compose with health dependencies and development watch support, and host Python 3.12+ for the standard-library helper. The tested Windows configuration used Docker CLI 29.10.1, Compose 5.8.1, host Python 3.14.0 and a 3.8 GiB Linux VM. The host does not need a Python virtual environment, local database, Redis, Node or an AI model to run the stack.

Run in the repository root after starting the engine. Linux users may substitute python3 for python. First build needs internet access to public image and package registries.

```powershell
python infra/compose.py version
python infra/compose.py config --quiet
python infra/compose.py up -d --build --wait --wait-timeout 120
python infra/compose.py ps -a
python infra/smoke.py
```

The helper locates Docker on PATH or in the per-user Windows Desktop installation. It creates a file once at `%LOCALAPPDATA%\RepoMind\foundation.env` on Windows or `~/.config/RepoMind/foundation.env` on Linux. It passes this file to Compose. Use the helper consistently. If accessing Compose directly, supply the same file with `--env-file`. Never commit the file or publish rendered configuration.

A fresh PostgreSQL volume runs [init.sql](../infra/init.sql) to enable pgvector and provision roles. After PostgreSQL is healthy, the migrator runs once. Its expected status is Exited (0). The API and Celery require successful migration and healthy Redis. Web waits for API readiness. Open [web](http://127.0.0.1:5173/) and [API docs](http://127.0.0.1:8000/docs). No browser action can enqueue work. A blank worker history before the first check is expected.

## Local accounts

Open [registration](http://127.0.0.1:5173/register) and sign in through the same web origin. A fresh install has no default accounts. Use a unique passphrase of 15–128 characters with at least four distinct characters. Email is an unverified login name. To share a repository, privately confirm the recipient's account UUID from their signed-in workspace. See [permissions and limits](SECURITY.md).

Before upgrading an existing installation, back up the PostgreSQL database outside the checkout. The migration to 0002_identity retains probe history. Protect the dump and credentials separately. An archive operation hides metadata and revokes keys while retaining database records.

## Routine operations

```powershell
python infra/compose.py logs --tail 40 api worker
python infra/compose.py exec -T api python -m repomind.probe
python infra/compose.py run --rm --no-deps migrate alembic current --check-heads
python infra/compose.py run --rm --no-deps migrate alembic check
python infra/compose.py run --rm --no-deps migrate alembic upgrade head
python infra/compose.py stop
```

The database must be running for migration commands. Back it up before upgrading an existing installation. Stop writers for incompatible schema changes. To resume, repeat the startup command. To remove only this Compose project's service containers and networks, use `python infra/compose.py down` without volume removal. PostgreSQL data persists. Redis is intentionally ephemeral. An interrupted diagnostic may need a new run.

For frontend development use `python infra/compose.py watch web` after startup, or use [the host Node commands](TESTING.md) after stopping just the web service. Rebuild for backend edits and changes to build configuration. The web Dockerfile also has a build target for producing static assets. No production server or external deployment is configured.

## Configuration

All four credentials default to independently generated 256-bit hex values. Keep them private, store them with backups, and use only high-entropy hex for overrides. Environment overrides must match existing provisioned roles. Changing the file alone cannot rotate database passwords.

| Variable | Scope and default |
| --- | --- |
| RM_ADMIN_PASSWORD | Bootstrap account in the database container only |
| RM_MIGRATION_PASSWORD | Bootstrap and migration service, mapped to RM_DB_PASSWORD for Alembic |
| RM_APP_PASSWORD | Bootstrap and runtime, mapped to RM_DB_PASSWORD for API, worker and tests |
| RM_REDIS_PASSWORD | Broker and runtime clients. Redis uses REDISCLI_AUTH internally |
| RM_DB_HOST, RM_DB_PORT, RM_DB_USER | Python settings default to db, 5432 and repomind_app. Compose selects repomind_migrator for migrations |
| RM_REDIS_HOST, RM_REDIS_PORT | Python settings default to redis and 6379 |
| RM_WORKER_CONCURRENCY | Host override, one prefork slot by default. Accepted range 1–8. Reassess memory and connection budgets before raising |
| RM_CORS_ORIGINS | Host override, JSON array of exact HTTP origins. Empty by default. The same-origin Vite proxy requires no exceptions |
| RM_API_PORT, RM_WEB_PORT | Host loopback ports 8000 and 5173. Set in the shell for both the helper and smoke script |
| RM_WEB_ORIGIN | Application default https://localhost. Compose uses http://127.0.0.1 on the selected web port. HTTP is allowed only on localhost or 127.0.0.1 |
| RM_ALLOW_REGISTRATION | False by default in the application. Local Compose enables self-registration. Set to false and recreate the API to close enrollment |
| RM_LOCAL_SOURCES | JSON list of approved opaque source IDs, empty by default. For example set `$env:RM_LOCAL_SOURCES='["project-a"]'` before startup. No directories are mounted or read |
| RM_SESSION_SECONDS | Absolute lifetime in seconds, default 28800, range 60–86400 |
| RM_REPOSITORY_LIMIT | Active creations quota per account, default 50, range 1–1000 |
| API_TARGET | Server-side Vite proxy target. Compose uses http://api:8000 and host Vite defaults to http://127.0.0.1:8000 |
| WEB_URL, BROWSER_CHANNEL | Playwright base URL and optional browser channel. Defaults to local web and bundled Chromium |

## Resource budget

One Phase 2 Docker stats sample after the upgrade and smoke check on the 8 GB Windows host totaled about 537 MiB and 0.74% CPU. This idle sample excludes Docker Desktop, WSL overhead, the isolated test project and build peaks. Password hashing can use another 19 MiB per active hash, bounded to two concurrent hashes per API process.

| Container | Memory sample | Limit |
| --- | ---: | ---: |
| PostgreSQL 17.12 with vector 1.0.0 | 78.36 MiB | 384 MiB |
| Redis 8.12.2 | 9.89 MiB | 128 MiB |
| FastAPI | 78.66 MiB | 320 MiB |
| Celery | 130.70 MiB | 320 MiB |
| Vite | 238.90 MiB | 512 MiB |

PostgreSQL limits connections to 25, shared buffers to 64 MiB and work memory to 2 MiB. Application pools hold at most two connections per engine with zero overflow. Redis caps data at 48 MiB with no eviction. Celery prefetches one per slot, has 10/15 second soft/hard task limits, two transient database retries and a 60 second visibility timeout. A probe waits up to 20 seconds after publication. These settings apply to diagnostics only. Revisit them before indexing. The tools profile runs a separate short-lived test container with a 768 MiB limit.

## Troubleshooting

- **Missing engine pipe**. Start Docker Desktop, check Linux container mode and use `wsl.exe --list --verbose`. No machine-wide PATH edit is necessary.
- **Memory pressure**. Keep one worker, run checks sequentially and set `$env:COMPOSE_PARALLEL_LIMIT="2"` for builds. Inspect `python infra/compose.py stats --no-stream`.
- **Port collision**. Set the port variables in the same terminal before startup. Use the changed web URL for Playwright.
- **Migration or login failure**. Inspect `python infra/compose.py logs --tail 40 migrate db` privately. Verify the original credentials and volume association. Never delete an existing volume as a repair step.
- **API live but unready**. Inspect `/api/v1/status`, database and Redis health, vector version and migration head. A short dependency outage should recover automatically. After prolonged broker loss check worker status and restart the worker if its retry budget was exhausted.
- **No browser data**. Confirm the proxy target, refresh after startup and rebuild the web container after dependency changes. The status page uses local assets. Interactive Swagger UI may need access to its external documentation assets.
- **Updating dependencies**. Confirm current upstream constraints and advisories first. Recreate locks with the pinned tool images as described in [Testing](TESTING.md). Validate on a fresh checkout before adopting a new image digest. See [decision 0005](decisions/0005-foundation.md).
