# Verification and evaluation

## Release checks

See the [Phase 10 matrix](RELEASE.md) and [scanner procedure](SECURITY.md#screening-before-publication). CI uses the base profile with synthetic fixtures. The native tests, live GitHub reads and local model browser paths require the separate two-profile QA setup below. Check that the QA project name, credentials, ports and volumes are distinct from main before testing outages. The public demo and SDK check expect ports 15176 and 18006.

## Phase 9 workspace

The [placement demo](DEMO.md) is opt-in. For regression use the existing Phase 6 environment and cached test mounts below. Run the offline suite to compare the dashboard data with saved receipts. To regenerate the aggregate after a receipt change, run `python tests/test_results.py` then `web\node_modules\.bin\prettier.cmd --write web/src/results.json`. Review the accompanying study descriptions against [assistant quality](ASSISTANT.md) and the evaluation notes below. The public results page reads bundled aggregates only.

## Phase 8 integrations

With the isolated settings below, start the existing relay, worker and stores before running `tests/test_phase8.py`. Install [MCP dependencies](INTEGRATIONS.md) and run `python evals/runners/mcp_check.py` for live official SDK discovery, all five calls, invalid ranges and isolation. It revokes the disposable token on exit.

[Current replay](../evals/phase8-changes.json) of the same 14 frozen scenarios matched 37/37 impact labels and 21/21 findings with no extras, 43/43 citations and zero findings on three harmless changes. HTTP p50/p95 was 361.52/689.76 ms. This is a small static fixture check.

Anonymous QA ingestion and analysis of octocat/Hello-World at `7fd1a60b01f91b314f59955a4e4d4e80d8edf11d` supported [PR 11923](https://github.com/octocat/Hello-World/pull/11923) at head `cd07387cde60d193b55b3c17907ddab3b3221f75`. The reconstructed blob matched. Review returned one changed file and zero findings. [Issue 12000](https://github.com/octocat/Hello-World/issues/12000) supplied a 278-character investigation input. The local keyword investigation completed without an answer. This verifies workflow delivery only.

## Phase 7 change review

Use the Phase 6 isolated settings below. Reuse containers, models and fixtures. Build only changed API and web images. To use a cached test image, add `-v "${PWD}/backend/src:/app/src:ro" -v "${PWD}/backend/tests:/app/tests:ro"` before the test service name. Target `tests/test_review.py` and the Playwright “explore symbols” journey. Offline tests verify the saved labels, hash and summary. For a fresh focused run use `python evals/runners/changes.py --output .local/changes-replay.json` with an unused filename.

The [14 scenarios](../evals/changes-v1.json) frozen in `bce0c1d` cover two authored repositories. The [saved pass](../evals/phase7-changes.json) measured 37/37 reachable importing files with 37 predicted and 21/21 category and path pairs with 21 predicted. Micro precision and recall were 100% for both. Three harmless changes yielded zero findings. All 43 evidence occurrences matched the stored or reconstructed line. Review HTTP latency p50/p95 was 372.84/515.69 ms, excluding setup and AI. Broken syntax and documentation had incomplete symbol evidence.

This pre-interruption measurement predates final export, call filtering and authorization fixes. It measures static reachability and category labels on small fixtures. It cannot estimate real defect detection, AI correctness or runtime impact. The [public pipeline receipt](../evals/phase7-public.json) records pallets/itsdangerous at `672971d66a2ef9f85151e53283113f33d642dabd`, 47 included files, 15 parsed, 311 symbols, 660 edges and ten keyword hits for TimestampSigner in timed.py. This was a workflow check without relevance grading.

## Phase 6.5 comparison

Use the isolated PowerShell setup below. The [quality runner](../evals/runners/quality.py) takes one of `before` (worker at 8d126a1), `single` or `agent` (evidence-v3 workers). Run sequentially on a copy with fresh output paths. The runner refuses to overwrite saved receipts. The original and revised agent use the same 32 frozen cases. The standard-library suite replays labels, source hashes, observations, coordinate results and summaries offline. No new models or infrastructure are required.

## Phase 6 verification

See the [local verification report](phases/PHASE_06_VERIFICATION.md) for the acceptance evidence, separate repeat checks and unresolved quality risks.

Use a fresh PowerShell window in the repository root for this isolated project. Keep the regular stack in a separate shell. [Setup](DEPLOYMENT.md) covers the normal startup. Use the existing locked dependencies in web or first run `npm.cmd ci --ignore-scripts --strict-peer-deps` there if absent. Fixtures are self-authored Git data and never run as code.

```powershell
$env:COMPOSE_PROJECT_NAME="repomind-p6"
$env:COMPOSE_FILE="compose.yaml;compose.fixtures.yaml"
$env:RM_WEB_PORT="15176"
$env:RM_API_PORT="18006"
$env:WEB_URL="http://127.0.0.1:15176"
$env:RM_TEST_MODEL="1"
$env:BROWSER_CHANNEL="msedge"
$env:COMPOSE_PARALLEL_LIMIT="2"
$env:RM_TEST_GENERATOR="1"
python infra/fixtures.py
python backend/inference/model.py
python infra/generator.py
python infra/compose.py build api worker migrate web test inference
python infra/compose.py --profile assistant --profile semantic up -d --wait --wait-timeout 150
python infra/compose.py run --rm --no-deps migrate alembic current --check-heads
python infra/compose.py run --rm --no-deps migrate alembic check
python infra/compose.py run --rm --no-deps test pytest -q -p no:cacheprovider tests/test_agent.py
python infra/compose.py run --rm --no-deps -v "${PWD}/infra:/tools:ro" -v "${PWD}/tests:/checks:ro" -v "${PWD}/evals/runners:/runners:ro" test sh -ec 'ruff check /tools /checks /runners && ruff format --check /tools /checks /runners && mypy --strict /tools /checks /runners'
python infra/compose.py run --rm --no-deps test sh -ec 'ruff check . && ruff format --check . && mypy && pytest -p no:cacheprovider'
python infra/compose.py run --rm --no-deps test pytest -p no:cacheprovider -q tests/real_model.py tests/real_agent.py
python -m unittest discover -s tests -v
python evals/runners/agent_stream.py
python infra/smoke.py --outage
Set-Location web
npm.cmd run format:check
npm.cmd run lint
npm.cmd test
npm.cmd run build
npm.cmd run test:e2e
Set-Location ..
```

The explicit native tests, live browser branch, stream runner and evaluation use the model profiles. CI without model profiles should leave both RM_TEST_MODEL and RM_TEST_GENERATOR unset and omit native and live runners. The deterministic suite uses injected providers, genuine SQL/RLS, authorization, checkpoint recovery and replay. The live test checks structured delivery and resolvable evidence. Semantic grading is separate. Run measurements sequentially on a quiet test stack. Choose fresh filenames to preserve previous measurements.

```powershell
python evals/runners/agent_eval.py dev --output .local/dev-replay.json
python evals/runners/agent_eval.py held --output .local/held-replay.json
python evals/runners/agent_eval.py held --agent-only --output .local/agent-only-replay.json
docker stats --no-stream --format "{{.Name}} {{.MemUsage}}"
docker exec repomind-p6-generator-1 cat /sys/fs/cgroup/memory.current /sys/fs/cgroup/memory.peak /sys/fs/cgroup/memory.events
python evals/runners/agent_recovery.py --output .local/outage-replay.json
python infra/compose.py --profile assistant --profile semantic stop
```

The outage runner explicitly stops and restarts the isolated generator. It checks cancellation while generating, a provider outage, bounded retries, no publication after cancellation and a successful new run. Never run interruption checks on a shared stack. [Results and limitations](AGENT_RESULTS.md) identify the grading method and show why a valid citation alone is insufficient.

The [stream check](../evals/runners/agent_stream.py) grants a second synthetic user ownership of a fresh fixture repository. After observing progress it removes the submitting user's grant and verifies that the stream closes without returning an answer. The second test logs out the remaining owner. Allow any authorized work to settle before outage tests or shutdown. To check the model-free browser path at the end of the live run, use the same isolated variables and run the following before stopping the whole project.

```powershell
python infra/compose.py --profile assistant --profile semantic stop generator inference
$env:RM_TEST_GENERATOR=""
$env:RM_TEST_MODEL=""
Set-Location web
npm.cmd run test:e2e -- --project=desktop -g "private assistant"
Set-Location ..
python infra/compose.py --profile assistant --profile semantic stop
```

Use either the full held comparison or the agent-only replay when checking a policy change. The resumed run used only the latter. To reproduce the historical comparison exactly, use the version at `2fb6c82`. To reuse a current isolated environment, omit fixture creation and builds for unchanged inputs. Verify the model hashes and service health first. The recovery runner uses the Docker CLI directly. On a per-user Windows installation add its folder to the current PowerShell path with `$env:PATH="$env:LOCALAPPDATA\Programs\DockerDesktop\resources\bin;$env:PATH"`.

## Phase 5 verification and regression

Start with [local setup](DEPLOYMENT.md). Use a separate PowerShell window in the project root for all commands below. The integration and browser tests leave synthetic accounts, audit rows and repositories. Isolate them in a separate Compose project with its own volume and ports. The tools profile activates when explicitly targeted. A new volume exercises initialization and migration from empty. Repeated startup must preserve prior rows. Never reset an existing volume to test a fresh database.

```powershell
$env:COMPOSE_PROJECT_NAME="repomind-p5"
$env:COMPOSE_FILE="compose.yaml;compose.fixtures.yaml"
$env:RM_WEB_PORT="15175"
$env:RM_API_PORT="18005"
$env:WEB_URL="http://127.0.0.1:15175"
python infra/fixtures.py
python infra/compose.py up -d --build --wait --wait-timeout 120
python -m unittest discover -s tests -v
python infra/compose.py build test
python infra/compose.py run --rm --no-deps migrate alembic current --check-heads
python infra/compose.py run --rm --no-deps migrate alembic check
python infra/compose.py run --rm --no-deps test ruff check .
python infra/compose.py run --rm --no-deps test ruff format --check .
python infra/compose.py run --rm --no-deps test mypy
python infra/compose.py run --rm --no-deps test pytest -p no:cacheprovider
python infra/compose.py run --rm --no-deps -v "${PWD}/infra:/tools:ro" -v "${PWD}/tests:/checks:ro" -v "${PWD}/evals/runners:/runners:ro" test sh -ec 'ruff check /tools /checks /runners && ruff format --check /tools /checks /runners && mypy --strict /tools /checks /runners'
python infra/smoke.py --outage
```

The outage check intentionally stops **only this project's Redis** and restarts it in a finally block. Use it on a local test stack without valuable pending messages. It checks 503 readiness, 200 liveness, degraded status through Vite, recovery and a real worker round trip. Omit the flag for a non-interrupting check. Pytest runs unit and integration tests by default. Select unit tests alone with `-m "not integration"`. The integration suite creates diagnostic history including a deliberately failed dispatch and verifies grants, constraints, migration mismatch and duplicate delivery.

### Optional real-model integration

For the full local run, perform this step **before** the outage smoke and browser checks. The default CI path exercises BM25 and uses deterministic vectors only inside isolated Python tests. The two explicit tests require actual CPU inference. They check multi-window pooling, oversized-token rejection, stable vectors across batch composition, retrieval and rebuild invocation counts. Keep the same test project variables.

```powershell
python backend/inference/model.py
python infra/compose.py --profile semantic up -d --build --wait --wait-timeout 120
python infra/compose.py run --rm --no-deps test pytest -p no:cacheprovider -q tests/real_model.py
$env:RM_TEST_MODEL="1"
python infra/smoke.py --outage
```

The browser suite runs the search workflow on both layouts and compares the reference metrics with the actual response. With RM_TEST_MODEL set, it also checks real hybrid and graph evidence. [Evaluation](EVALUATION.md) and [benchmarking](BENCHMARKS.md) are separate from test counts.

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

Generate the fixtures using Python and host Git before starting services. On Linux separate Compose filenames with a colon. The [generator](../infra/fixtures.py) writes new bare Git fixture directories and invokes Git only to pack trusted generated objects. No network or imported project is required for ingestion tests. Use an isolated test project with no personal data or unrelated jobs. The fixture override grants access to synthetic repositories for test accounts.

Run [the benchmark](BENCHMARKS.md) before shutdown. With the Phase 3 project and ports described in the benchmark guide, the optional network smoke test is `python evals/runners/ingestion.py --github`. After testing, run `python infra/compose.py --profile semantic -p repomind-p5 down` from the root to stop the test project and retain its volume. Close that PowerShell window to discard the port and project overrides.

### Phase 5 local evidence on 2026-12-14

- The full local run passed 133 default Pytest cases, two explicit native encoder tests, nine Vitest tests, fourteen Playwright tests and eleven standard-library tests. The counts exclude earlier targeted checks, one-off smoke probes, benchmark trials and live evaluation requests.
- [Search tests](../backend/tests/test_search.py) exercise admission limits, rejection of credential canaries before inference, malformed responses, repository isolation, grants revoked during inference, RLS, cancellation, stale attempts, retries, rollback, revision changes, repeated inputs and full versus incremental fingerprints. All four methods respect path, language, declaration and test filters. [Real model tests](../backend/tests/real_model.py) used the pinned CPU ONNX files on the internal service. Existing files matched both hashes.
- The isolated database reached 0007_embedding_attempts with pgvector 1.0.0 and no Alembic drift. Inspection of the retained repomind-upgrade5 rehearsal at that revision found one row in each of the twenty earlier application tables. Redis outage yielded 503 readiness, 200 liveness and degraded proxy status. Restart restored readiness and worker delivery. The saved [worker and inference outage experiment](../evals/phase5-recovery.json) covers a separate earlier interruption.
- [Browser checks](../web/e2e/identity.spec.ts) on desktop and mobile Edge verified filtered and empty results, explicit fallback selection, dependency evidence, commit-specific navigation, reload and live dashboard values. The [offline checks](../tests/test_metrics.py) reconstructed the entire reference response and verified eight paired benchmark comparisons. The [billing replay](EVALUATION.md) matched all 64 held-out rankings. No new public import was needed.
- Ruff lint and formatting and strict mypy passed on 51 backend and 12 helper, runner and check files. Strict type checking initially exposed a nullable model status field. The adapter now rejects an absent load time. Prettier formatting was corrected before the passing frontend checks. ESLint, strict TypeScript and the production Vite build passed. The local run reused installed Node dependencies and Docker layers. Hosted CI and a full backup restoration remain unverified.

### Phase 4 local evidence on 2026-12-13

- All 109 Pytest cases passed, including the prior 89. [Parser cases](../backend/tests/test_syntax.py) cover all five language modes, byte and line goldens, overloads, decorators, Unicode windows, malformed and over-budget inputs, native parser timer, mapping, ambiguity, SCCs and version hashing. [Integration tests](../backend/tests/test_analysis.py) include rollback after inserts, lost authorization, direct RLS, lease expiry, duplicate delivery, actual parser invocation counts, historical analysis and new 400-file paging.
- Ruff lint and format plus strict mypy passed on 39 backend and six helper/check/runner files. Alembic reported head 0005_artifact_reads and no drift. A separate repomind-upgrade4 rehearsal moved one synthetic row in each of the fourteen previous application tables through both revisions. All fourteen counts remained one. The project was stopped with its volume retained.
- The isolated worker was killed while an atlas200 analysis was parsing. Its source remained ready with no analysis visible. After restarting the worker, the job reported lease_expired then completed in 52.64 seconds from submission, with 400 files, 1,000 symbols and 2,800 relationship records. The Redis outage check returned 503 readiness, 200 liveness and successful recovery. Do not run interruption tests on the main project.
- Nine Vitest tests, ESLint, Prettier, strict TypeScript and Vite passed. All twelve Playwright cases passed on desktop and mobile Edge, including authenticated symbol search, source navigation, graph filtering, inbound edges, cycles, diagnostics and changes across snapshots. Initial graph checks exposed a zero-height connector crossing another node. The layout now groups nodes by distance. Screenshot inspection also identified a source alignment issue below the selected line, covered by a regression assertion. Further reruns caught a snapshot transition where no request was submitted and an ambiguous filter selector. Submission is hidden while source ingestion or status loading is active. The test matches the exact combobox and checks HTTP 202 against the selected snapshot UUID.
- Run `python evals/runners/syntax_bench.py --trials 2 --output evals/phase4.json` on the isolated stack for the [performance comparisons](BENCHMARKS.md). Verify documentation with the unittest command above. Check both `git diff --check` and `git diff --cached --check`. Before committing, scan tracked files for local credential values, private key markers, GitHub and AWS key patterns and application tokens without printing secrets. Exclude local environments and fixture data from version control.

### Phase 3 local results on 2026-12-13

- Pytest passed 89 tests including the 48 earlier cases, 33 source and manifest cases and eight ingestion integration tests. Real PostgreSQL, Redis and Celery verified asynchronous publication, duplicate commands, retry, expired attempts, permission loss and historical source reads. Forced failure just before publication rolled back content and snapshot records.
- A separate crash rehearsal stopped only the test worker while processing a 1000-file revision. The baseline manifest stayed readable. Restart and lease recovery produced attempt outcomes lease_expired then completed, with exactly two snapshots. A real Redis outage returned 503 readiness and 200 liveness. Recovery and the Celery probe succeeded. Inspection of worker /tmp after ingestion showed only the multiprocessing runtime directory. Source acquisition never stages files there.
- A separate database containing one row in each of the seven prior application tables retained each record across 0002_identity to 0003_ingestion. Alembic reported no drift. No downgrade or existing volume removal was used.
- Vitest passed nine tests and Playwright passed ten desktop and mobile Edge cases. The new workflows exercised branch selection, an incremental update, file navigation, version switching, failure feedback and retry availability. ESLint, Prettier, strict TypeScript, production Vite build, Ruff lint and format and strict mypy passed. Hosted CI remains unverified.
- Separate anonymous GitHub smoke against octocat/Hello-World resolved commit `7fd1a60b01f91b314f59955a4e4d4e80d8edf11d`, included one 13-byte file and excluded none. No network-dependent assertions are part of the deterministic suite.

During development a registration test ran before Redis was ready and a smoke request overlapped web container replacement. Both passed after the readiness gates. A mock provider integrity test reused an exhausted path namespace. It now starts a fresh acquisition budget. The initial browser selector for the source menu timed out and was corrected to use its accessible role. All final suites ran without skips.

### Phase 2 local results on 2026-12-12

- Pytest passed 48 cases in Linux Python 3.12. This includes 18 foundation cases, 16 source validation cases and 14 identity and authorization cases. Tests cover generic duplicate and invalid login responses, expiry, revocation, request limits, CSRF, throttling, quotas and audit redaction.
- Real PostgreSQL and Redis tests exercised independent accounts, direct UUID substitution, forbidden elevation, revocation, scoped keys and tenant changes on a reused connection. When two owners concurrently removed or demoted themselves, each race produced one 204 and one 409 and kept a final owner.
- Vitest passed nine tests. Playwright passed eight on desktop and mobile Edge viewports, including four existing status checks and four identity and repository workflows. Real browser contexts exercised separate accounts through the web proxy.
- Five documentation checks passed. Ruff lint and format, strict mypy, Prettier, ESLint, strict TypeScript and the Vite production build passed locally. Hosted CI has not run.
- Alembic reached 0002_identity and reported no schema drift. An existing installation retained all nine prior worker records. During a test Redis outage readiness returned 503 and liveness returned 200. Readiness recovered and a new Celery round trip succeeded.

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

## Longer-term evaluation protocol

For the measured Phase 5 subset and the limits of its capture, see [evaluation](EVALUATION.md).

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
