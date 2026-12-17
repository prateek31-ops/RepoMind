# Portfolio release checklist

**Private release review · 2026-12-17.** Suitable for a portfolio demonstration on loopback. Feature development is frozen at [Phase 9](phases/PHASE_09.md). No public repository, external deployment or license grant was made. [Phase 10 scope](phases/PHASE_10.md) · [Changelog](../CHANGELOG.md) · [Quick start](../README.md)

## Recovery verification · 2026-12-17

A clean clone of `2705c19` supplied the unchanged application. The [original checklist](phases/PHASE_10.md) is retained. This pass extends the earlier local release with a separate private publication authorization. No schema or runtime change.

| Check and method | Expected | Observation and disposition |
| --- | --- | --- |
| New Compose project and fixture override | Start with independent credentials and storage | Pass. Six build targets, new volume, both profiles, seven healthy services, Alembic `0008_assistant` and no drift. Reused Docker layers and verified local models. Clean npm installs and uncached frozen uv installs succeeded after retrying Docker DNS on the QA outbound network. |
| [Regression](TESTING.md) | Preserve the full suite | Pass. 187 pytest, three native integrations, nine Vitest, 18 Edge and 19 offline checks. Ruff, formatting, strict mypy, ESLint, Prettier, TypeScript and Vite passed. |
| Edge at 1440×960 and 390×844 | Navigate and recover without stale private data | Pass. Status and refresh, register and sign in, dashboard, session loss, membership grants and revocation, metadata, source, graph, reviews, assistant and Results. The automated refresh failure uses an intercepted request. The public journey used live responses. |
| [Public import](screenshots/workspace.png) through Edge | Worker publishes the selected commit and index | Pass. ItsDangerous `672971d66a2ef9f85151e53283113f33d642dabd`. Repository 201, three commands 202. 47 included, three excluded, 15 parsed, 311 symbols, 660 edges and 104 unresolved. SQL confirmed 244 documents and 244 generated vectors. |
| [Search](screenshots/mobile-search.png) | Relevant results, empty state and source navigation | Pass. BM25 for TimestampSigner, vector for expired signatures, hybrid for TimestampSigner get_timestamp and graph hybrid for SignatureExpired max_age each returned ten hits including timed.py. Hybrid ranked line 29 first. Empty query disabled, absent identifier gave zero BM25 hits. |
| [Question](screenshots/ask.png) and [investigation](screenshots/investigate.png) | Verify exact citations | Pass. Checked lines 29–33 and 139–158 against stored content and matched the entire [upstream file](https://github.com/pallets/itsdangerous/blob/672971d66a2ef9f85151e53283113f33d642dabd/src/itsdangerous/timed.py) to GitHub blob `52deeeab44f09c1c7f54438c9f48f54d61366085`. Integer Unix time and two expiry branches were supported. No broader accuracy inference. |
| [Review and integrations](DEMO.md) | Read-only import and scope checks | Pass. Line 141 edit produced two potential consumers and validation and missing-test findings. All five SDK calls succeeded. Wrong snapshot and excessive range denied. Metadata token issued, dismissed and revoked. MCP grant revoked. |
| Live previews and transport | Safe rejection and successful load | Issue 443 triggered the input screen, returning 422 and failing the first extended console check. Confirmed the screen independently. Replay with issue 429 and PR 442 fetched and loaded both with 200. Zero console, page or HTTP errors on replay. Edge reported aborted stream fetches and interrupted icon and session requests during navigation and reload. Reopening restored the selected snapshot. |
| Invalid inputs and account boundaries | Visible failures and safe recovery | Pass. Two invalid URLs returned 422, duplicate 409, missing CSRF 403 and oversized request 413. Edge logged the three expected form refusals. A nonexistent GitHub source failed visibly, retry was accepted, filters and archive worked. |
| QA failure and restore | Preserve valid data and recover checks | Pass. Redis and database interruptions each produced ready 503 and live 200. Worker probe passed after recovery. While the worker was stopped, Edge queued, cancelled and resubmitted a job. After restart it completed, built a lexical index and cleared stale hits on a no-match query. A custom dump restored to a fresh database. Counts matched before restore, in the copy and after full restart for 44 snapshots, 36 analyses, 22 indexes and 758 vectors. Count comparison alone cannot prove full backup integrity. |
| Publication review | Protect private data and preserve dependencies | [Scanner controls](SECURITY.md#screening-before-publication) passed. No advisories reported by npm for either lock or in 101 version-specific public PyPI records. Checked screenshot contents and attribution. No full base-image vulnerability or legal audit. |

The [study path](learning/00-LEARNING-ROADMAP.md) now has a goal, video reference, flow and interview check per module. All 16 original reference pages were reachable, six via a second client after HTTP 403. Video landing pages were checked without playing every recording. [Portfolio claims](PORTFOLIO.md) still refer to saved workloads. No historic performance experiment was repeated.

Remaining limits include an entirely cold host install, human grading, production load and external inference. The desktop and mobile checks sample flows and screen sizes. They do not establish exhaustive coverage of every control combination or physical device.

### Hosted browser correction

The [first private push](https://github.com/prateek31-ops/RepoMind/actions/runs/49995740805) passed the server checks but eight Chromium tests stalled waiting for Approved source ID. The former substring selector also matched Filter by source on the departing dashboard. Both controls accept the local option. This creates a navigation race. A single local replay of the original case passed, so the failure was timing-sensitive. The [shared helper](../web/e2e/identity.spec.ts) now waits for the form, selects the exact accessible name and verifies both the choice and the field. All 18 cases passed on Windows and Ubuntu Chromium 160 with the base stack. No timeouts were extended.

## Original local review · 2026-12-16

## Engineering review

| Check | Evidence and boundary |
| --- | --- |
| Identity and isolation | [Session validation](../backend/src/repomind/security.py), [membership](../backend/src/repomind/repositories.py) and [identity tests](../backend/tests/test_identity.py) cover active sessions, CSRF, actor binding, hidden repositories and owner changes. Private assistant turns also require actor and snapshot. |
| Untrusted inputs | [Source reader](../backend/src/repomind/sources.py), [manifest](../backend/src/repomind/manifest.py), [patch application](../backend/src/repomind/patches.py) and [GitHub reads](../backend/src/repomind/github.py) bound downloads, filter paths and content, check exact hunks and verify supported PR mappings. Imported code is data. |
| AI and MCP | [Agent](../backend/src/repomind/agent.py) chooses validated read operations under budgets. Text cannot dispatch tools. [MCP](../backend/src/repomind/mcp_tools.py) rechecks session, owner and snapshot. [Review](../backend/src/repomind/review.py) checks access again after generation. No write or publication tool. |
| Consistency and recovery | [Ingestion](../backend/src/repomind/ingestion.py) reserves jobs in PostgreSQL, checks role and lease epoch, and guards branch updates by generation. Redis is disposable. Recovery depends on the relay and retry budget. |
| Setup | Removed outdated PR and upgrade guidance. The [operator guide](DEPLOYMENT.md) covers WSL 2, credentials, migrations, profiles and failure diagnosis. Separate QA and main browser profiles avoid shared loopback cookies. |

No high-impact runtime defect was confirmed during this focused review. This is a code and regression review. Independent security assessment, custom Git reader audit, hosted CI, disaster recovery, load testing and external inference remain unverified here. Screening can miss secrets and misleading instructions. Keep untrusted material out of privileged workflows. There is no automatic history purge.

## Verification record

- [x] Clean local clone of `745f8ea`, the unchanged runtime, with an empty Git status before and after. Reused pinned Linux layers, existing isolated database and credentials. Verified cached MiniLM files (23,513,036 bytes total) and Qwen (491,400,064 bytes) with the shipped fetchers. Generated the trusted synthetic fixtures. Refreshed only the stale QA API and web images.
- [x] Started both model profiles with `--no-build --wait` on QA ports 15176 and 18006. Live, ready and proxied status returned 200. Worker round trip succeeded. Alembic `current --check-heads` reported `0008_assistant` and `check` found no new operations. This exercises a clean source tree with warm caches. A cold internet installation and an empty-volume migration were not repeated.
- [x] [Test protocol](TESTING.md) with cached image and checkout mounts. 187 backend, three native, nine Vitest, 18 Edge browser cases and 19 offline tests, **236 passed**. Ruff lint, format and strict mypy covered 66 backend and 22 helper files. Prettier, ESLint, TypeScript and the Vite production build passed. Browser and web tooling used the existing locked host installation.
- [x] Zero outstanding jobs or probes before QA shutdown. All QA services stopped, 11 RepoMind volumes retained. All seven main containers healthy. Main API liveness, readiness, web status and a new worker probe passed. No main image changes were necessary.
- [x] [Demo](DEMO.md), five screenshots and [study materials](learning/00-LEARNING-ROADMAP.md) included. The public journey is prior evidence. Its final anonymous-session console assertion failed and the fix passed subsequent focused checks. No new GitHub import, external posting or historical benchmark run.

## Evidence behind the numbers

Recorded on the local Windows and Docker Desktop CPU setup with bounded workers. Compare within each study only. See [hardware, wall time and resource limits](BENCHMARKS.md).

| Saved workload | Calculation and interpretation |
| --- | --- |
| [Ingestion](../evals/phase3.json) | Two medium trials, 1,000 included files, 50 changed. Equal target manifests per pair. Mean full worker time 18.641 s divided by incremental 2.790 s gives **6.68×**. This excludes queue time. |
| [Embedding](../evals/phase5-edits.json) | Both atlas200edit trials reused 1,160 of 1,200 vectors (**96.7%**) and generated 40. Full and incremental target fingerprints matched. Reuse is a count, not elapsed time. |
| [Search](EVALUATION.md) | 68 synthetic and 16 public queries. Mean vector Recall@10 **91.8%** across 77 answerable cases. Seven absent cases were separate. Relevance labels were AI-authored and incomplete. |
| [Assistant](AGENT_RESULTS.md) | Same 32 synthetic prompts, one sequential pass per arm. 234 to 89 calls (**62.0% fewer**), p50 5.26 to 3.98 s and p95 10.74 to 6.22 s. 30 citations resolved, 28 overlapped labels. AI review credited 17/26 versus 5/26. Six appropriate and five false abstentions. No independent human validation. |
| [Static changes](../evals/phase8-changes.json) | 14 authored patches, two projects. 37/37 impact and 21/21 finding labels matched without extras. All 43 evidence references valid. No findings on three harmless cases. HTTP p50/p95 361.52/689.76 ms. Real defect sensitivity is unknown. |
| [ItsDangerous](DEMO.md) | Public commit `672971d66a2ef9f85151e53283113f33d642dabd`. 47 included files, 311 symbols and 244 vectors. Authored issue and change, two review findings and five SDK calls. Source observations were checked against saved lines. |

## Publication safety and third-party terms

The v1.0.0 packaging review covers seven screenshots, both npm lockfiles and the PyPI metadata for 101 distinct locked name and version pairs. See [third-party notices](../THIRD_PARTY_NOTICES.md). The [hosted rerun for 4dd45b5](https://github.com/prateek31-ops/RepoMind/actions/runs/50000360264) passed all steps, including browser checks. The checklist below records the earlier review.

- [x] Checked 34 pre-release commits and 497 reachable file blobs, commit messages, author metadata and tracked paths. Pattern and local credential screening found no confirmed secret. Reviewed hits were synthetic test strings, Git syntax, configuration references and a container home path. No history rewrite. Heuristic screening cannot certify absence.
- [x] Reviewed all five tracked PNGs and checked 32 evaluation JSON files for sensitive fields. Captures contain public code, sample prompts, timestamps and shortened demo identifiers. No account addresses or session credentials were apparent. [Upstream Pallets license](screenshots/ITSDANGEROUS-LICENSE.txt) accompanies the excerpts.
- [x] Checked ignore behavior for credentials, local configuration, generated data, model weights and database backups. No tracked environment template is needed. The helper generates four local credentials outside the checkout. Never publish a rendered Compose configuration, dump or model cache.
- [x] Reviewed locked JS package metadata and key installed Python package metadata. Web runtime packages declare MIT, ISC and OFL-1.1 (Inter). MCP runtime dependencies declare MIT, ISC and BSD variants. FastAPI, LangGraph and Tree-sitter use MIT, Celery uses BSD, psycopg reports LGPL-3.0-only and pathspec MPL-2.0. Preserve applicable notices when redistributing. This is a targeted inventory, not a complete transitive or container license opinion.
- [x] The [MiniLM](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) and [Qwen GGUF](https://huggingface.co/Qwen/Qwen2.5-Coder-0.5B-Instruct-GGUF) model cards list Apache-2.0. [Redis 8](https://redis.io/legal/licenses/) offers AGPLv3, RSALv2 or SSPLv1. The repository references separate artifacts and images. It does not ship weights or bundled services.
- [ ] Owner decision on a project license. [MIT](https://choosealicense.com/licenses/mit/) is a short permissive option for original RepoMind code if broad reuse is intended. Check ownership and third-party obligations first. No project license was added. Avoid advertising open-source reuse rights until approved.
- [x] Owner authorized a private repository only. Public visibility, a project license and any deployment require separate decisions.

## Private release procedure

Before a first push, check the authenticated owner, no unexpected remote, clean status, author privacy, scanner results and [workflow](../.github/workflows/ci.yml) budget. Only create a repository when the intended name is unused. Inspect visibility and ownership before sending history.

```powershell
gh repo create prateek31-ops/RepoMind --private --source=. --remote=origin
gh repo view prateek31-ops/RepoMind --json nameWithOwner,visibility
git remote get-url origin
# Continue only for the intended private destination.
git push -u origin master
git rev-parse HEAD
git ls-remote origin refs/heads/master
gh run list --branch master --limit 1
```

For an existing repository, skip creation and verify its history first. Never force an update. [Actions](https://github.com/prateek31-ops/RepoMind/actions) records run status by commit. A local pass does not establish hosted success.
