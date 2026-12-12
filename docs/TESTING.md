# Verification and evaluation

## Phase 1 verification

Start with [local setup](DEPLOYMENT.md). Run from the project root. The test service is in the tools profile. Compose activates it when explicitly targeted. A new PostgreSQL volume exercises initialization and migration from empty. Repeated startup must preserve prior rows. Never reset an existing volume to test a fresh database.

```powershell
python -m unittest discover -s tests -v
python infra/compose.py build test
python infra/compose.py run --rm --no-deps migrate alembic current --check-heads
python infra/compose.py run --rm --no-deps migrate alembic check
python infra/compose.py run --rm --no-deps test ruff check .
python infra/compose.py run --rm --no-deps test ruff format --check .
python infra/compose.py run --rm --no-deps test mypy
python infra/compose.py run --rm --no-deps test pytest -p no:cacheprovider
python infra/compose.py run --rm --no-deps -v "${PWD}/infra:/tools:ro" -v "${PWD}/tests:/checks:ro" test sh -ec 'ruff check /tools /checks && ruff format --check /tools /checks && mypy --strict /tools /checks'
python infra/smoke.py --outage
```

The outage check intentionally stops **only this project's Redis** and restarts it in a finally block. Use it on a local test stack without valuable pending messages. It checks 503 readiness, 200 liveness, degraded status through Vite, recovery and a real worker round trip. Omit the flag for a non-interrupting check. Pytest runs unit and integration tests by default. Select unit tests alone with `-m "not integration"`. The integration suite creates diagnostic history including a deliberately failed dispatch and verifies grants, constraints, migration mismatch and duplicate delivery.

### Frontend

Use Node 24.11+ within major 24. Run a successful worker smoke check immediately before Playwright. Keep the web container running for browser checks. The following commands use installed Edge on Windows.

```powershell
Set-Location web
npm.cmd ci --ignore-scripts --strict-peer-deps
npm.cmd run format:check
npm.cmd run lint
npm.cmd test
npm.cmd run build
$env:BROWSER_CHANNEL="msedge"
npm.cmd run test:e2e
Set-Location ..
```

The build runs strict TypeScript before Vite. For Linux CI use npm, leave BROWSER_CHANNEL unset and run `npx --no-install playwright install --with-deps chromium` on the disposable runner before browser tests. The suite checks live API results through the proxy, both screen sizes, details, manual refresh, simulated request failure and recovery. Screenshots go into ignored test-results. For host Vite development stop the web container and use `npm.cmd run dev` in web. The API container must remain available.

### Locks and continuous integration

The [workflow](../.github/workflows/ci.yml) uses read-only repository permissions, pinned actions, a clean Ubuntu runner, real stores and a separate Celery process. CI does not push images or deploy. To deliberately update dependencies after compatibility checks, edit the direct pins then run these commands with Docker on PATH in PowerShell. Review lockfile changes, advisories and native wheel support before building.

```powershell
docker build --target tooling -t repomind-tooling:local backend
docker run --rm -v "${PWD}/backend:/app" -w /app repomind-tooling:local uv lock
docker run --rm -v "${PWD}/web:/app" -w /app node:24-bookworm-slim@sha256:115c0283a4266dd3efe6c0cd3841738842d8fd66fb8b4fd2eebbaee2ff7d27b8 npm install --package-lock-only --ignore-scripts --strict-peer-deps
```

## Documentation checks from Phase 0

Run from the repository root with Python 3.12 or newer. The scaffold tests use only the standard library. They verify the tracked design surface, required roots, local Markdown targets with case-sensitive paths, text hygiene and ordered phase gates. They cannot verify design correctness, external links, package resolution or service behavior.

```sh
python -m unittest discover -s tests -v
ruff check tests
ruff format --check tests
mypy --strict --python-version 3.12 tests
git diff --check
git diff --cached --check
```

Ruff 0.17.7 and mypy 2.4.1 are verification tools. For an isolated pip target on Windows, set PYTHONPATH to the target and invoke the executables from its bin directory. No installed application or frontend code is required.

## Planned verification layers

| Layer | Acceptance evidence |
| --- | --- |
| Python | Pytest service and property tests, Ruff lint/format and strict mypy. Use deterministic clocks and bounded fake adapters for failures |
| Integration | Disposable Linux PostgreSQL with pgvector, real Redis and worker. Exercise schema upgrades, role isolation, duplicate delivery, cancellation, lease expiry, atomic publication and crash recovery |
| Intelligence | Golden files for each grammar, Unicode offsets, aliases, cycles and unresolved imports. Compare incremental outputs to a clean build on the same commit |
| AI and safety | Scripted tool and model responses for budgets, retries, prompt injection and missing evidence. Keep real local-model evaluation separate from deterministic tests. Assert canaries absent at every outbound boundary |
| HTTP and MCP | Schema compatibility, invalid input, expired credentials, repository isolation, request limits, fallback behavior and review approval replay |
| Browser | TypeScript strict checks, lint, Vitest interactions and Playwright desktop/mobile journeys against real services. Verify keyboard navigation, focus, empty and offline states |
| Delivery | GitHub Actions with locked inputs, migrations, smoke tests and artifact capture. No external writes, paid services or imported repository execution in tests |

## Reproducible evaluation protocol

Version the dataset manifest, redistribution license, repository identity and commit, setup and mutation sequence, expected paths, symbols, spans, queries and review labels. Prefer small self-authored multi-language fixtures first. Maintain held-out queries separately from tuning data. Record annotation criteria, adjudication and unknowns. Never run the sample repository. Derive an immutable corpus digest from the fixture files and labels.

Each runner records RepoMind commit, dataset hash, model revision and dimensions, parser and tokenizer revisions, retrieval settings, seed, hardware, concurrency, cache state, warmup count, repeats, timing source, failures and raw per-case output. Exclude credentials and raw private source. Store generated artifacts outside version control. Publish only authorized sanitized data.

Run **keyword**, **vector**, **hybrid** and **dependency_hybrid** over identical snapshots, queries, filters, candidate budgets and K values. Record actual modes. Disable fallback during comparisons. A failed mode stays failed. Start with K of 1, 5 and 10. Deduplicate hits at the labeled unit before scoring. Separate file-level and symbol-level results. Freeze relevance labels before comparing.

| Measure | Definition |
| --- | --- |
| Recall@K | Unique relevant items in the first K divided by all labeled relevant items, averaged over answerable queries |
| Mean reciprocal rank | Mean of 1 divided by first relevant rank, zero for a miss. Declare the evaluated ranking cutoff |
| Citation correctness | Report resolvable citations and human-judged supporting citations separately, each divided by all emitted citations. Also report claims lacking support and appropriate abstentions |
| Retrieval latency | Monotonic query-to-ranked-results duration including query embedding and expansion. Record cold/warm p50 and p95 with sample size and timeout rate |
| Indexing throughput | Eligible files and MiB per wall second from job start to ready. Report queue wait, skip counts and per-stage cost separately |
| Incremental performance | Compare clean rebuild and incremental wall time on the same target commit. Include no-op, edit, rename and delete cases, reused artifact counts and output equivalence |
| Agent execution latency | Accepted run to terminal response, p50/p95 by task and provider. Include queue time, tool/model counts, cancellations and errors |
| Review precision | Match deduplicated findings one-to-one to adjudicated defects by category, location and cause. Compute TP/(TP+FP) only on exhaustively labeled cases, and disclose excluded cases |

Report unavailable denominators as unavailable, never as a fabricated zero. Record raw ranks, missing labels, variability and sample sizes before interpreting differences. No benchmark has been run in Phase 0.
