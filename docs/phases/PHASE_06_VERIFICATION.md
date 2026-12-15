# Phase 6 verification · 2026-12-15

**Completed for local use.** The [saved requirements](PHASE_06.md) were present. The assistant and investigation workflows ran through the real browser, FastAPI, PostgreSQL, Redis, Celery, LangGraph, MiniLM and Qwen. Treat the generated diagnosis as a draft. Both evaluated issues surfaced the right condition, but the generated explanations were unreliable. Nothing was pushed, published or deployed externally. Phase 7 remains unstarted.

## Recovery and implementation history

| Local commit | Scope |
| --- | --- |
| `c318ea2` | Saved the brief, pinned LangGraph and isolated CPU generation |
| `e99fb23` | Added private conversations, scoped tools, bounded execution, fenced checkpoints and citation validation |
| `2fb6c82` | Recorded the original real comparison, recovery trials and populated migration rehearsal |
| `fc76ccb` | Tightened identifier and range checks, corrected incoming path direction and added ranked failure branches |
| `f854042` | Completed the browser workflow, added live access-loss checks and recorded the agent replay |

At resume the first three commits existed. The web integration and technical guides were in the working tree. The final browser regression, main database upgrade and startup evidence were missing. Docker showed both projects stopped. The main database had no jobs. All 217 jobs on the Phase 6 volume were terminal. The inspected model and tokenizer sizes and SHA-256 values matched the repository pins. Reused the models, fixtures, dependency caches and volumes. No repository under investigation was executed.

## Acceptance evidence

Numbers follow section 17 of the saved specification. All 17 criteria were exercised for the local scope. Quality limitations and the extent of the checks are part of that assessment.

| Gate | Evidence |
| --- | --- |
| 1. Local generation | [Native integration](../../backend/tests/real_agent.py) verified token use and cited question and issue results through the actual worker. |
| 2. LangGraph | [StateGraph](../../backend/src/repomind/agent.py) runs conditional plan, gather, assess, generate and publish transitions. A deterministic planner chooses tools. The model selects a citation and generates text. |
| 3. Tools | [Eight read-only capabilities](../ASSISTANT.md) pin actor, repository, snapshot, index and analysis. Tests reject unknown operations, scope substitution, malformed ranges and foreign node or file IDs. |
| 4. Grounded questions | Vector-first retrieval, optional BM25 reformulation, exact symbols, graph neighbors and deduplicated excerpts feed constrained generation. [Examples](../AGENT_RESULTS.md) include correct multiplier, configuration and guard-order answers. |
| 5. Citations | All eight replay citations resolved against independently read file slices. Schema, allowed ID, lexical detail, path, line and digest checks are distinct from semantic review. |
| 6. Sufficiency | The agent abstained for missing, unrelated, conflicting and poisoned cases. Coverage, declaration and limit checks occur outside the model. |
| 7. Pasted issues | Optional errors, ranked source leads, import links, possible cause, correction and test are available. Two first-ranked branches matched reported messages. Neither generated diagnosis was dependable. |
| 8. Streaming | [Browser tests](../../web/e2e/identity.spec.ts) and [live SSE checks](../../evals/runners/agent_stream.py) exercised real progress and access loss. Only validated summaries stream as numbered fragments. A saved run supplies the final status. |
| 9. Persistence | [Migration and RLS](../DATABASE_DESIGN.md) bind private history to snapshot and creator. Browser reload recovered an abstention. An expired-lease test reconstructed worker state from durable references. |
| 10. Termination and recovery | [Deterministic tests](../../backend/tests/test_agent.py) covered duplicate delivery, exhausted budget, provider timeout, deadline and expired lease. [Real interruption](../../evals/phase6-recovery.json) covered cancellation, bounded retry and restart. |
| 11. AI authority | [Screening and isolation](../SECURITY.md) apply to input, model context and output. No model-to-tool dispatcher, write capability, raw HTML rendering or automatic remote fallback. A malicious request returned 422 and poisoned notes yielded abstention. |
| 12. Isolation | Cross-account history, evidence, stream and cancellation tests passed. Loss of a grant closed an active stream and a subsequent read returned 404. Logout closed a second stream and returned 401 on reread. |
| 13. Evaluation | [Three-strategy comparison](../../evals/phase6-held.json) plus a separate [agent replay](../../evals/phase6-agent-replay.json) and [offline scoring checks](../../tests/test_agent_metrics.py). |
| 14. Benchmarks | [Resources](../../evals/phase6-resources.json) and [latency tables](../AGENT_RESULTS.md) cover startup, memory, throughput, tokens, tool times, end-to-end latency and recovery. |
| 15. Data preservation | Matching contents across all 24 prior main tables before a new probe. Separate [populated rehearsal](../../evals/phase6-migration.json) compared 222,271 rows through restore and upgrade. |
| 16. Regression | The suite and static checks below passed locally. |
| 17. Documentation | [Architecture and sequence](../ASSISTANT.md), [decision 0010](../decisions/0010-assistant.md), [REST contracts](../API_CONTRACTS.md), [operations](../DEPLOYMENT.md) and [verification commands](../TESTING.md) cover the delivered workflow. |

## Regression and operations

| Local suite | Passed |
| --- | ---: |
| Linux Python 3.12 default Pytest | 155 |
| Separate native MiniLM and Qwen tests | 3 |
| Vitest | 9 |
| Playwright on Edge, eight desktop and eight mobile | 16 |
| Standard-library documentation and metric tests | 16 |
| **Total** | **199** |

The 22 focused agent tests, standalone desktop check with both models offline, smoke probes, live stream tests and evaluation requests are excluded from the total to avoid counting repeat runs. Ruff lint and formatting, strict mypy, Prettier, ESLint, strict TypeScript, production Vite build, Compose configuration, Alembic head and schema checks, and Git whitespace checks passed. No hosted CI run was requested.

The isolated Redis outage produced 503 readiness, 200 liveness and a degraded web status. Restart restored readiness and worker delivery. During membership loss the database recorded cancellation with access_revoked and no result. Logout ended the stream while the authorized durable job could finish privately. Neither stream emitted a subsequent answer. The earlier generator outage failed safely after two attempts in 15.37 seconds. Restart took 50.61 seconds to API readiness. A new run answered in 9.03 seconds. Cancellation during generation was acknowledged in 206.8 ms with no later result. These are single observations. Provider timeout and lease loss were injected in tests.

Saved a fresh full PostgreSQL custom archive outside the checkout under the operator's RepoMind backups folder and read it end to end. The archive contained 25 table payloads including Alembic. Upgraded the main volume from 0007_embedding_attempts to 0008_assistant. Sorted COPY rows matched across all prior application tables. Only worker_probes was populated with 14 rows. PostgreSQL warned about circular foreign keys for the data-only comparison export. The full archive includes schema and constraints. A new diagnostic brought the probe count to 15. The populated restore rehearsal was separate. No restore over the main volume was attempted.

The main stack finished with seven healthy services and the migrator exited zero. The API confirmed generator availability. Liveness, readiness and web status returned 200. No jobs remained open in either active database before isolated shutdown. The Phase 6, Phase 5 and migration rehearsal projects are stopped with volumes retained.

## Model and performance

The Apache-2.0 Qwen2.5-Coder-0.5B-Instruct Q4_K_M artifact at revision `ebb2015119c907b064c512bf053e945850b5875f` is 491,400,064 bytes. The [selection record](../decisions/0010-assistant.md) compares alternatives under the 3.76 GiB Docker VM constraint. The private llama.cpp service uses one slot, three CPU threads, 2,048 tokens and an 880 MiB limit. Original startup to healthy took 30.67 seconds. Original idle generator samples were 189.4 MiB before use and 429.5 MiB after evaluation.

During resumed verification the generator and worker cgroup peaks sampled during browser testing were 712,609,792 and 346,394,624 bytes respectively. Neither recorded an OOM kill. A separate post-start main Docker stats sample totaled 748.22 MiB across web 278.4, API 91.65, worker 136.7, inference 80.49, generator 94.25, Redis 5.43 and PostgreSQL 61.3 MiB. Docker stats and cgroup peaks account for cache differently. This is a point sample before sustained generation.

The original 36-run comparison measured 5/8 automated answer passes for both single-pass and agent generation. Abstention recall was 3/4 for retrieval and single-pass versus 4/4 for the agent. All strategies covered the required anchors in the small fixture. The resumed agent repeated 12 tasks and two denials, completing 84/84 tool calls with a mean of seven per task. Median and p95 run latencies were 5.57 and 11.99 seconds. Worker first-token p50 was 1.52 seconds and median decoding was 21.25 tokens/s. Browser delivery waits for validation. See the [complete measurements and per-claim review](../AGENT_RESULTS.md).

Only three of eight agent summaries fully addressed their questions without an evident factual problem in the implementing AI's review. The replay preserved all eight original outputs. There was no independent human grading, unseen second corpus, live external provider test or production load test. Secret and injection screening, text matches and citations cannot guarantee safety or correctness. Prior [release risks](../../PLAN.md) remain open.

## Startup and verification

Run from the repository root with Docker Desktop running and no test overrides. On the verified machine the images and artifacts already exist.

```powershell
python infra/compose.py --profile semantic --profile assistant up -d --no-build --wait --wait-timeout 150
python infra/smoke.py
python infra/compose.py run --rm --no-deps migrate alembic current --check-heads
python infra/compose.py run --rm --no-deps migrate alembic check
python infra/compose.py --profile semantic --profile assistant ps -a
```

Use [first-build and upgrade commands](../DEPLOYMENT.md) on another installation. The [exact isolated setup, regression, evaluation, outage and stop commands](../TESTING.md) use separate ports and synthetic grants. Keep those overrides away from the main stack.

**Next phase, pending approval**, is public issue integration and impact exploration. Before relying on generated causes, prioritize independent review and new issue cases that test incorrect premises, conflicting conditions and cross-file claims. No Phase 7 implementation or review publication was started.
