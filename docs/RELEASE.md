# Portfolio release checklist

**Local release candidate · 2026-12-16.** Suitable for a portfolio demonstration on loopback. Feature development is frozen at [Phase 9](phases/PHASE_09.md). No public repository, external deployment or license grant was made. [Phase 10 scope](phases/PHASE_10.md) · [Changelog](../CHANGELOG.md) · [Quick start](../README.md)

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

- [x] Checked 34 pre-release commits and 497 reachable file blobs, commit messages, author metadata and tracked paths. Pattern and local credential screening found no confirmed secret. Reviewed hits were synthetic test strings, Git syntax, configuration references and a container home path. No history rewrite. Heuristic screening cannot certify absence.
- [x] Reviewed all five tracked PNGs and checked 32 evaluation JSON files for sensitive fields. Captures contain public code, sample prompts, timestamps and shortened demo identifiers. No account addresses or session credentials were apparent. [Upstream Pallets license](screenshots/ITSDANGEROUS-LICENSE.txt) accompanies the excerpts.
- [x] Checked ignore behavior for credentials, local configuration, generated data, model weights and database backups. No tracked environment template is needed. The helper generates four local credentials outside the checkout. Never publish a rendered Compose configuration, dump or model cache.
- [x] Reviewed locked JS package metadata and key installed Python package metadata. Web runtime packages declare MIT, ISC and OFL-1.1 (Inter). MCP runtime dependencies declare MIT, ISC and BSD variants. FastAPI, LangGraph and Tree-sitter use MIT, Celery uses BSD, psycopg reports LGPL-3.0-only and pathspec MPL-2.0. Preserve applicable notices when redistributing. This is a targeted inventory, not a complete transitive or container license opinion.
- [x] The [MiniLM](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) and [Qwen GGUF](https://huggingface.co/Qwen/Qwen2.5-Coder-0.5B-Instruct-GGUF) model cards list Apache-2.0. [Redis 8](https://redis.io/legal/licenses/) offers AGPLv3, RSALv2 or SSPLv1. The repository references separate artifacts and images. It does not ship weights or bundled services.
- [ ] Owner decision on a project license. [MIT](https://choosealicense.com/licenses/mit/) is a short permissive option for original RepoMind code if broad reuse is intended. Check ownership and third-party obligations first. No project license was added. Avoid advertising open-source reuse rights until approved.
- [ ] Obtain explicit publication approval. Recheck current Git author details, staged paths and visibility immediately before publication.

## Later GitHub publication

Only after approval, from the clean local `master` branch with GitHub CLI installed and no existing `origin`. Review status, identity and repository name before the last command. The [GitHub CLI create command](https://cli.github.com/manual/gh_repo_create) publishes history and can trigger the checked-in Actions workflow.

```powershell
git status --short
git branch --show-current
git remote -v
gh auth login
gh auth status
gh repo create RepoMind --public --source=. --remote=origin --push
```

No publishing command was run during verification.
