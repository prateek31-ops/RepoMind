# Local setup and operations

Use the [quick start](../README.md) for this release. Phase 9 installations need no new migration, runtime build or model. [MCP](INTEGRATIONS.md) runs on the client host. [Offline demo](DEMO.md) uses synthetic data in a separate Compose project.

## Windows preflight

Enable virtualization and install WSL 2 if absent using [Docker's WSL guide](https://docs.docker.com/desktop/features/wsl/). In Docker Desktop select the WSL 2 backend and Linux containers. In PowerShell check `wsl.exe --status`, `git --version`, `python --version` and `python infra/compose.py version`. Run from the checkout root. Use the same Windows account and shell family on subsequent starts. The Linux helper uses a different password file.

Leave COMPOSE_PROJECT_NAME, COMPOSE_FILE and test port overrides unset for the main stack. No .env template is required. Never replace existing credentials to resolve a startup error. See troubleshooting below. Use separate browser profiles for QA and main because cookies on the same hostname can cross ports.

## Phase 6 optional CPU assistant

In a normal project shell without test overrides, use the following commands after the backup step for existing installations. The fetchers verify cached artifacts. The generator file stays under the ignored .local/generator directory. Allow additional space for the pinned runtime image. Keep one worker and one generator slot for the 8 GB configuration. Avoid concurrent model workloads during builds.

```powershell
python backend/inference/model.py
python infra/generator.py
python infra/compose.py --profile semantic --profile assistant up -d --build --wait --wait-timeout 150
python infra/smoke.py
python infra/compose.py run --rm --no-deps migrate alembic current --check-heads
python infra/compose.py run --rm --no-deps migrate alembic check
python infra/compose.py --profile semantic --profile assistant ps -a
```

Stop with `python infra/compose.py --profile semantic --profile assistant stop`. Keep the database volume and credentials. Default startup requires neither model. Set RM_AI_SECONDS, RM_AI_TIMEOUT and RM_AI_TOOLS to adjust the bounded defaults 105, 35 and 8. [Troubleshooting and state transitions](ASSISTANT.md) include unavailable models and interrupted streams.

External inference stays disabled in supplied Compose. For future authorized use an operator can explicitly inject RM_EXTERNAL_URL (complete HTTPS chat completions path), RM_EXTERNAL_MODEL, RM_EXTERNAL_KEY (secret) and RM_EXTERNAL_REPOSITORIES (JSON array of exact repository UUID strings) into both API and worker via a protected local override. No query parameters, embedded credentials, redirects or request-supplied URLs. Even then an owner must explicitly authorize each turn through the API. The supplied UI always uses local generation. Never commit those values.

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

A fresh PostgreSQL volume runs [init.sql](../infra/init.sql) to enable pgvector and provision roles. After PostgreSQL is healthy, the migrator runs once. Its expected status is Exited (0). The API and Celery require successful migration and healthy Redis. Web waits for API readiness. Open [web](http://127.0.0.1:5173/) and [API docs](http://127.0.0.1:8000/docs). Owners and maintainers can submit ingestion through the workspace. The diagnostic probe remains operator-only.

## Optional semantic profile

Use an AVX2-capable x86-64 Linux environment for the tested quantized model. As the Windows user who runs Docker, execute the following from the project root. The download checks SHA-256 and length before writing and revalidates existing files. Never grant broad filesystem permissions to fix a mount. Use only the narrow model directory under the operator account.

```powershell
python backend/inference/model.py
python infra/compose.py --profile semantic up -d --build --wait --wait-timeout 120
python infra/smoke.py
python infra/compose.py --profile semantic ps -a
```

The model requires 23,513,036 bytes plus the inference image. Preserve the verified files for offline use. An absent directory prevents the optional mount, and invalid files leave inference unhealthy. Check the pinned hashes, host permissions and CPU. The API and worker do not depend on inference health. Use the default five-service startup for BM25, and explicitly stop inference with `python infra/compose.py --profile semantic stop inference` to release memory. Include `--profile semantic` when stopping the whole project. Docker limits inference to one CPU, 320 MiB and 40 processes/threads. Keep the default one concurrent request on the tested 8 GB host. [Limits and model details](RETRIEVAL.md) and [measurements](BENCHMARKS.md) include failure behavior. Back up vectors and all search tables with the rest of PostgreSQL.

## Local accounts

Open [registration](http://127.0.0.1:5173/register) and sign in through the same web origin. A fresh install has no default accounts. Use a unique passphrase of 15–128 characters with at least four distinct characters. Email is an unverified login name. To share a repository, privately confirm the recipient's account UUID from their signed-in workspace. See [permissions and limits](SECURITY.md).

Before upgrading an existing installation, back up the PostgreSQL database outside the checkout. Upgrade through 0006_search, 0007_embedding_attempts and 0008_assistant with the bundled migrator. These changes keep earlier jobs and source snapshots. Verify the head and schema before processing jobs. Protect the dump and credentials separately. Archive hides metadata and source, revokes keys and retains database records.

## Syntax operations

Linux images install the pinned native grammars via the existing frozen lock. The child requires libseccomp.so.2. Preserve the non-root user, read-only root, dropped capabilities and existing CPU and memory controls. No new service, model, host mount or outbound request is required. Analyze after ingestion, review diagnostics, and retry failed jobs with a new command key once the cause is addressed. Cancellation retains prior projections. Existing source snapshots need explicit analysis. Profile changes become effective on the next submitted run. Do not purge units that historical nodes reference.

| Compose variable | Default | Meaning |
| --- | ---: | --- |
| RM_PARSE_BYTES | 262144 | Maximum eligible file bytes |
| RM_PARSE_MS | 1500 | Per-file child wall timer in ms |
| RM_SYNTAX_NODES | 40000 | Tree descendants including punctuation |
| RM_SYNTAX_DEPTH | 128 | Maximum walk depth |
| RM_SYMBOLS_PER_FILE | 300 | Declarations, with four times this count for reference facts |
| RM_CHUNK_BYTES | 2048 | UTF-8 bytes per chunk |
| RM_CHUNKS_PER_FILE | 256 | Emitted chunks per file |
| RM_ANALYSIS_EDGES | 12000 | Maximum relationships per projection, also caps symbol occurrences |
| RM_GRAPH_DEPTH | 5 | Maximum hops |
| RM_GRAPH_LIMIT | 80 | Maximum returned nodes and edges each |

The [settings](../backend/src/repomind/config.py) validate bounds. The worker also enforces a 12 MiB serialized extraction budget, 20,000 chunk occurrences, a 4 MiB child response cap, one active job per repository, one execution slot, 320 MiB container memory and the existing 180 second soft deadline plus five seconds hard grace. Analysis has its own five submissions per stage per repository per hour. Query pages and graphs respect the response byte budget, default 128 KiB. Reduce the requested graph size for 413. Keep UI presets within configured limits or expect 422 for higher presets. Inspect attempt outcome codes and redacted service health before retrying. Raise budgets only after measuring real workloads.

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

## Backup, restore and updates

For a planned upgrade, finish active jobs, stop the web, API and worker, and leave PostgreSQL running. Use a private, access-controlled directory outside the checkout and sync folders. Keep the credential file separately. On Windows use binary-safe file copies. Check each command for success before continuing.

```powershell
$backup = Join-Path $env:LOCALAPPDATA ("RepoMind/backup-" + (Get-Date -Format yyyyMMdd-HHmmss))
New-Item -ItemType Directory -Path $backup -ErrorAction Stop
python infra/compose.py stop web api worker
python infra/compose.py exec -T db pg_dump -U postgres -Fc -f /tmp/repomind.dump repomind
python infra/compose.py exec -T db pg_restore --list /tmp/repomind.dump | Out-Null
if ($LASTEXITCODE) { throw "Unreadable archive" }
python infra/compose.py cp db:/tmp/repomind.dump "$backup/repomind.dump"
Get-FileHash "$backup/repomind.dump"
```

Treat the dump like private source and account data. Verify the saved checksum before recovery. Restore only trusted archives. To rehearse on a separate Compose project, use a new project name with no existing volume in another shell. Run **only db** until restore succeeds. Fresh initialization provisions the two required login roles. Keep this project isolated because restored jobs, credentials and sessions can still be valid.

```powershell
$env:COMPOSE_PROJECT_NAME = "repomind-restore-" + (Get-Date -Format yyyyMMddHHmmss)
# Set $backup to the private directory created above in the original shell.
python infra/compose.py up -d --wait db
python infra/compose.py cp "$backup/repomind.dump" db:/tmp/repomind.dump
python infra/compose.py exec -T db createdb -U postgres --template=template0 restore_check
python infra/compose.py exec -T db pg_restore -U postgres --exit-on-error --single-transaction -d restore_check /tmp/repomind.dump
python infra/compose.py exec -T db psql -U postgres -d restore_check -c "SELECT version_num FROM alembic_version; SELECT count(*) FROM snapshots; SELECT count(*) FROM search_indexes;"
python infra/compose.py stop db
```

Compare revision, counts and a representative set of content hashes with the pre-upgrade inventory. The rehearsal leaves the configured database untouched. For actual recovery on a replacement host, provision the same roles in an isolated cluster, restore to a fresh database from template0 and verify it before directing the app to it. Compose expects the name `repomind`. Preserve the original volume and credentials until the replacement passes smoke and source checks. See [PostgreSQL restore options](https://www.postgresql.org/docs/17/app-pgrestore.html).

For an update return to the original shell, confirm the intended project and revision, follow the applicable startup commands with `--build`, then check Alembic, smoke, a saved snapshot and its search results. A failed migration calls for investigation against the backup. Avoid downgrading a populated volume.

## Hosting limits

Public hosting requires a production static server and TLS, verified enrollment, isolated storage and secrets, restricted egress, tested restoration, retention rules, monitoring and quotas. Budget for an always-on worker, pgvector, persistent disk and CPU inference. Sleeping instances, ephemeral disks, memory caps, bandwidth charges and changing free allowances can break this setup. No hosting plan or cost is guaranteed.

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
| RM_LOCAL_SOURCES | JSON list of approved opaque registration IDs, empty by default. Ingestion also needs RM_LOCAL_GRANTS and an explicit read-only mount |
| RM_SESSION_SECONDS | Absolute lifetime in seconds, default 28800, range 60–86400 |
| RM_REPOSITORY_LIMIT | Active creations quota per account, default 50, range 1–1000 |
| API_TARGET | Server-side Vite proxy target. Compose uses http://api:8000 and host Vite defaults to http://127.0.0.1:8000 |
| WEB_URL, BROWSER_CHANNEL | Playwright base URL and optional browser channel. Defaults to local web and bundled Chromium |

## Approved local Git directories

Registration accepts an opaque ID from RM_LOCAL_SOURCES. The base stack has no host source mounts and no grants. For a private source, get the creator's account UUID from their workspace. Create a private Compose override at `.local/source.yaml` using a real absolute path to the single repository's .git directory or bare object store. Replace both placeholders. Ensure it is a real directory without host symlinks or junctions, readable by UID 10001. Keep it read-only and stable during acquisition.

```yaml
services:
  api:
    environment:
      RM_LOCAL_SOURCES: '["project-a"]'
  worker:
    environment:
      RM_LOCAL_GRANTS: '{"project-a":["CREATOR-UUID"]}'
    volumes:
      - type: bind
        source: "C:/approved/project-a/.git"
        target: /sources/project-a
        read_only: true
        bind:
          create_host_path: false
```

Run `python infra/compose.py -f compose.yaml -f .local/source.yaml up -d --build --wait --wait-timeout 120`. Use the same file flags for later management. The creator registers Local source with ID project-a. Other accounts cannot import through that ID unless separately authorized. Maintainers can refresh an authorized repository. Never give personal sources a wildcard grant. The separate [fixture project](TESTING.md) is exclusively for self-authored samples.

## Ingestion limits

Set shell overrides before startup. The worker runs non-root on a read-only filesystem, with dropped capabilities, a dedicated outbound network for GitHub, no Docker socket and one CPU. No worktree or acquisition directory is created. The process holds bounded objects in memory and the writable tmpfs is restricted. All acquisition state disappears when the task or process exits.

| Variable | Default and behavior |
| --- | --- |
| RM_ACQUISITION_BYTES | 33554432. Budget for GitHub response bodies or local Git object reads and expansion |
| RM_MAX_ENTRIES, RM_MAX_DEPTH | 5000 tree entries including directories, 32 components. Path cap 1024 UTF-8 bytes |
| RM_MAX_FILE_BYTES, RM_SOURCE_BYTES | 524288 bytes per accepted file and 8388608 per snapshot. Count every included path |
| RM_SOURCE_EXCLUDES | Empty JSON list of additional Git-style ignore rules |
| RM_RESPONSE_BYTES | 131072 for source text responses including room for JSON escaping and metadata |
| RM_NETWORK_SECONDS, RM_GITHUB_REQUESTS | 10 seconds per socket operation, 55 requests per attempt. GitHub metadata responses have independent 2–4 MiB ceilings |
| RM_INGESTION_SECONDS | 180 seconds per attempt with a hard deadline five seconds later |
| RM_INGESTION_RETRIES | 2 automatic retries including stale leases. Range 0–3 |
| RM_WORKER_CONCURRENCY, RM_TEMP_MIB | 1 shared worker slot and 16 MiB tmpfs. One active job per repository, five submissions per stage per repository per hour |

Local SHA-1 object support includes loose objects and v2 indexes for pack versions 2 and 3, up to 50000 indexed objects, a 2 MiB index per pack, 32 delta levels and 2 MiB materialized objects. Unsupported storage can fail the job. Check [job history](INGESTION.md) for the safe error code. The API relay starts automatically with Compose. A worker restart can leave an in-flight job waiting for its lease. Redis loss does not erase PostgreSQL jobs. Do not delete the volume to recover work.

## Resource budget

On 2026-12-14 a Phase 5 Docker sample after QA shutdown, main migration, smoke probe and a 384-component test encoding totaled 619.92 MiB across six containers. Web used 252.3 MiB, API 88.72 MiB, worker 136.7 MiB, inference 75.48 MiB, Redis 6.34 MiB and database 60.38 MiB. The model reported a load time of 1516.416 ms. These figures exclude Docker Desktop and VM overhead. See [benchmark peaks](BENCHMARKS.md) for indexing workloads. Keep one worker and one inference slot on this machine.

One Phase 4 Docker sample after QA shutdown totaled 527.96 MiB and 0.93% CPU. Web used 216.5 MiB, API 88.15 MiB, worker 137.4 MiB, Redis 22.2 MiB and database 63.71 MiB. The worker lifetime peak during the isolated [analysis benchmark](BENCHMARKS.md) reached 264.95 MiB. Treat idle statistics as snapshots because health checks, service age and caches vary.

One Phase 3 Docker stats sample between health checks after QA shutdown totaled 561.81 MiB and 0.85% CPU on the 8 GB Windows host. This excludes Docker Desktop, WSL overhead and build peaks. Worker CPU briefly reached one core in a separate sample. A worker health check timed out during verification and the next four passed. The worker remained healthy. Password hashing can use another 19 MiB per active hash, bounded to two concurrent hashes per API process.

| Container | Memory sample | Limit |
| --- | ---: | ---: |
| PostgreSQL 17.12 with vector 1.0.0 | 67.04 MiB | 384 MiB |
| Redis 8.12.2 | 17.76 MiB | 128 MiB |
| FastAPI | 86.81 MiB | 320 MiB |
| Celery | 139.50 MiB | 320 MiB |
| Vite | 250.70 MiB | 512 MiB |

PostgreSQL limits connections to 25, shared buffers to 64 MiB and work memory to 2 MiB. Application pools hold at most two connections per engine with zero overflow. Redis caps data at 48 MiB with no eviction. Celery prefetches one per slot, has 10/15 second soft/hard task limits, two transient database retries and a 60 second visibility timeout. A probe waits up to 20 seconds after publication. These settings apply to diagnostics only. Revisit them before indexing. The tools profile runs a separate short-lived test container with a 768 MiB limit.

## Troubleshooting

- **Missing engine pipe**. Start Docker Desktop, check Linux container mode and use `wsl.exe --list --verbose`. No machine-wide PATH edit is necessary.
- **Memory pressure**. Keep one worker, run checks sequentially and set `$env:COMPOSE_PARALLEL_LIMIT="2"` for builds. Inspect `python infra/compose.py stats --no-stream`.
- **Port collision**. Set the port variables in the same terminal before startup. Use the changed web URL for Playwright.
- **Migration or login failure**. Inspect `python infra/compose.py logs --tail 40 migrate db` privately. Verify the original credentials and volume association. Never delete an existing volume as a repair step.
- **API live but unready**. Inspect `/api/v1/status`, database and Redis health, vector version and migration head. A short dependency outage should recover automatically. After prolonged broker loss check worker status and restart the worker if its retry budget was exhausted.
- **No browser data**. Confirm the proxy target, refresh after startup and rebuild the web container after dependency changes. The status page uses local assets. Interactive Swagger UI may need access to its external documentation assets.
- **Updating dependencies**. Confirm current upstream constraints and advisories first. Recreate locks with the pinned tool images as described in [Testing](TESTING.md). Validate on a fresh checkout before adopting a new image digest. See [decision 0005](decisions/0005-foundation.md).
