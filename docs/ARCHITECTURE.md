# System architecture

## Current local release

Start with the [running components](../README.md#architecture). [Change review](decisions/0011-review.md) compares pinned inputs in a request and follows incoming edges. [GitHub and MCP](INTEGRATIONS.md) reuse the API's access checks. The [workspace](../web/src/Workspace.tsx) connects live repository data to these actions. [Results](../web/src/Results.tsx) reads saved aggregates. The target design below includes unimplemented options such as an external publisher. No current tool posts a review or modifies imported code.

## Phase 6 assistant

The [assistant architecture and sequence diagrams](ASSISTANT.md) describe the fourth durable command. [ADR 0010](decisions/0010-assistant.md) records the local runtime choice. Current limits and permissions in the assistant guide supersede earlier target values below. The [held comparison](AGENT_RESULTS.md) separates actual citation coordinates from answer quality.

## Phase 5 search

[Retrieval diagrams and rationale](RETRIEVAL.md) describe the third durable command. The API and worker share one optional CPU encoder on an internal network. The worker publishes an immutable index and PostgreSQL stores the vectors, postings and associations. The [React workspace](../web/src/Search.tsx) reads pinned evidence through the same authorized API. [Evaluation runners](EVALUATION.md) replay authored queries through the web proxy and verify citations against separate content reads. Only the frozen public and synthetic report ships with the application.

## Phase 4 syntax and dependencies

[Processing and sequence diagrams](SYNTAX.md) trace the second job stage from authorized snapshot selection through isolated parsing, normalization and graph publication. The worker reads screened database bytes, reuses repository-local units and recomputes resolution against the entire pinned path set. Job progress commits independently from the atomic artifact publication. The [API](../backend/src/repomind/intelligence.py) uses scoped SQL for filtering and bounded graph walks. The [React workspace](../web/src/Intelligence.tsx) pins reads to the completed run and source to the immutable file. [ADR 0008](decisions/0008-syntax.md) covers alternatives and performance tradeoffs. Search consumes the immutable analysis. The assistant consumes both search and analysis projections.

## Phase 3 source ingestion

The [ingestion guide](INGESTION.md) includes architecture and sequence diagrams. The [command and browsing routes](../backend/src/repomind/browsing.py) admit owner and maintainer jobs through the existing application session. [The relay and ingestion service](../backend/src/repomind/ingestion.py) share one durable job record. Celery receives only UUIDs. A worker resolves the principal from PostgreSQL, reads a bounded Git object graph, screens content and publishes a full path manifest under an attempt fence. The [browser](../web/src/Ingestion.tsx) polls live jobs, keeps query keys scoped to the user and resource, and reads source through immutable snapshot and file IDs.

The source job ends at screened source and path changes. See [ADR 0007](decisions/0007-ingestion.md) for the narrower resource envelope, admission serialization and consolidated outbox. The target architecture below retains later intelligence and retrieval stages.

## Phase 2 identity and ownership

The [identity router](../backend/src/repomind/identity.py) handles enrollment, authentication and logout. [Shared security code](../backend/src/repomind/security.py) enforces the request body budget, origin checks, digest lookup, session expiry and CSRF. The [repository router](../backend/src/repomind/repositories.py) centralizes authorization in access(), which joins the authenticated user to the requested repository. Metadata changes, grants, archival and credential revocation acquire a repository lock and re-read permissions. Authorization runs on every request and transaction-local context is reset on commit or rollback.

React Router retains the public status page at /. A TanStack Query request to /me gates workspace routes. The server sets the session cookie. The CSRF value lives in memory. Private query keys include the user and request path. Sign-in and sign-out clear prior repository queries and notify other tabs without sharing secrets. Expiry timers, 401 handling, focus checks and foreground polling update the UI. A denied data request hides stale results. Revocation is enforced on the next backend call even before a screen refresh.

The dashboard uses server-side filtering and cursor pagination. Repository details expose metadata edits to maintainers and owners, and account-ID grants and short-lived metadata keys to owners. Registration never resolves a filesystem path or contacts GitHub. See [decision 0006](decisions/0006-identity.md) and the [security matrix](SECURITY.md).

## Running foundation from Phase 1

The local stack has five long-lived services and one migration command. [Decision 0005](decisions/0005-foundation.md) covers implementation tradeoffs.

```text
Browser → Vite (5173) → FastAPI (8000) → PostgreSQL + pgvector
                            │                 ↑
                            └→ Redis          │
Operator → API container → Redis → Celery ────┘
Provisioning → PostgreSQL init → Alembic → API and worker startup
```

Vite proxies the API, health and documentation routes. TanStack Query refreshes the status view every 30 seconds in the foreground. The FastAPI factory owns a lifespan-scoped engine and Redis client. Synchronous dependencies provide a session per check. The transaction ends before Redis I/O. Liveness stays independent of these pools. Logs allowlist fields, correlate on UUIDs and use route templates. OpenTelemetry API spans surround HTTP and worker operations. Export is disabled until a provider is configured.

The operator command commits a queued probe before publishing its UUID. Celery accepts JSON, updates PostgreSQL and acknowledges after handling. Polling opens a fresh short session per read. Duplicate or late deliveries cannot change a terminal state. The web view shows the last requested check separately from current dependency health. A probe is optional and is never dispatched by opening the page.

## Target architecture

The remaining sections describe the roadmap including future AI components. [Decisions](decisions/README.md) explain the tradeoffs. [Contracts](API_CONTRACTS.md) define client boundaries.

## Components

```text
React client → HTTPS → FastAPI ─┐
MCP client → read-only adapter ─┼→ shared services → PostgreSQL + pgvector
Celery workers ─────────────────┘         │
                                          ├→ GitHub reader / local Git reader
                                          ├→ isolated parser / embedding adapter
                                          └→ LangGraph → model gateway + read tools

PostgreSQL outbox → relay → Redis broker → Celery workers
Approved publication → separate publisher → GitHub write adapter
```

The API owns authentication, validation, short reads and durable commands. Independently started workers perform expensive operations. Redis carries opaque task IDs and rate counters. PostgreSQL owns jobs, permissions, searchable evidence and workflow state. No direct database or provider access from the browser. The outbox relay can run as a periodic worker task with a startup reconciliation pass.

Use a modular monolith. Domain code depends on typed ports for source access, parsing, embeddings, retrieval, generation and publication. Infrastructure adapters implement those ports. HTTP, MCP and workers call the same application services. Keep ORM models and provider responses out of public schemas. Bound database pools per process and apply deadlines to external calls.

## Directory ownership

| Tracked root | Responsibility when implemented |
| --- | --- |
| `backend/src/repomind/` | Python package. Add `api`, `identity`, `repositories`, `indexing`, `intelligence`, `retrieval`, `workflows`, `reviews`, `mcp`, `workers` and infrastructure modules with their first use |
| `backend/migrations/` and `backend/tests/` | Alembic history and service, integration and adversarial fixtures |
| `web/src/` and `web/e2e/` | React feature views, generated API types, component tests and Playwright journeys |
| `infra/` | Compose definitions, build files, local setup and telemetry configuration |
| `evals/datasets/` and `evals/runners/` | Licensed fixtures, labels, manifests and repeatable evaluation commands |
| `tests/` and `docs/` | Repository-wide checks, technical guidance and decision history |

CI runs from `.github/workflows/ci.yml`. Compose lives at the repository root. Placeholder files keep the future evaluation roots in Git.

## Indexing pipeline

1. **Admit** an authorized repository and ref. Record the command, idempotency key, desired branch generation, job and outbox entry together. The relay retries unsent entries. The worker rechecks permissions, claims a time-limited lease and resolves the requested ref to a full commit ID once per job.
2. **Freeze** a snapshot key from repository, commit and pipeline fingerprint. Include policy, grammar, extraction, chunker, tokenizer, graph resolver and embedding revisions. Reuse a ready snapshot or join an existing build. An initial ingestion-only profile explicitly records absent capabilities.
3. **Enumerate** immutable tree entries through a public GitHub tree/blob reader or a local read-only Git object reader. Detect truncated GitHub responses and walk subtrees under the same limits. Never check out files. Apply [security filters and budgets](SECURITY.md) before indexing. Show skipped categories and incomplete coverage.
4. **Compare** the new manifest to the previous ready snapshot. Use Git object IDs for candidate reuse and a content digest for verified artifacts. Re-evaluate path rules, inherited ignores and language on moves. Share unchanged artifacts only for a matching policy and derivation key. Remove deleted paths from the new manifest. Hash identical content once per compatible profile. Reprocess changed or invalidated entries.
5. **Extract** declarations, nested scopes, exports, imports and call sites with Tree-sitter language-specific queries. Preserve zero-based byte offsets with exclusive ends and convert to one-based inclusive display lines using the last included byte. Save diagnostics on parse errors. Restrict fallback chunks to sanitized text and mark incomplete parses.
6. **Chunk and embed** by declaration with signatures and docstrings. Split oversized bodies on statement boundaries, then token windows for oversized leaves. Store only contiguous source spans. Track overlap, ordinal and tokenizer revision. Keep generated context prefixes separate from quoted lines. Bound batches by model token limit and memory. Cache embeddings by repository, model revision and actual input hash.
7. **Resolve and validate** relationships across the complete new manifest. Rebuild resolution initially even for reused files because exports, aliases and deleted modules can affect unchanged importers. Recompute corpus statistics. Verify counts, referential integrity, vector dimensions and declared capabilities before marking ready.
8. **Publish** in one transaction if lease, authorization and desired generation still match. Preserve the earlier snapshot on failure or cancellation. Update the job, pointer and events together. A superseded job cannot overwrite a newer request. Retain snapshots referenced by runs under the retention policy.

Jobs follow `queued → running → succeeded | failed | cancelled | superseded`, with `running → retry_wait → queued` for transient errors. Record stage, attempt, processed/total entries and bytes. Use unknown totals until enumeration finishes. Check cancellation between batches. Heartbeats extend leases, an incrementing lease token fences late writes, and a sweeper requeues abandoned work. Cap retries at three with jitter. Quota, authorization and invalid-input failures stop immediately. Recover unscheduled jobs even if Redis loses messages.

## Dependency and impact semantics

Represent a directed edge from consumer to provider. An exact edge requires a deterministic static rule, a unique target in the same snapshot and a source span. Examples include a relative JS import resolving to a single file and a statically resolved Python package import. Record the resolver rule. Exact describes the static relationship only.

Name matches, inferred calls, dynamic imports with uncertain targets and test naming conventions are heuristic. Retain rationale and optional calibrated scores separately. Leave unsupported or ambiguous targets unresolved when there is no defensible match. Never silently promote an inference to exact.

For dependencies, follow outbound edges. For change impact, walk inbound edges from selected files or symbols, tracking visited IDs, depth, edge types, path provenance and truncation. Highlight test files reached by a path and separately list possible tests by convention. Any heuristic step makes the entire path heuristic. Use indexed adjacency queries first. Use NetworkX only on bounded subgraphs when path analysis justifies it. React Flow renders a capped subgraph with keyboard-accessible list fallback.

## Retrieval pipeline

1. Authorize and pin one ready snapshot. Restrict candidates by repository, path prefix, language, symbol kind and test inclusion in both ranking branches and after graph expansion. Never filter an already global top K.
2. Tokenize queries and indexed text consistently, preserving full identifiers and splitting snake case and camel case. Score BM25 over snapshot chunks with positive IDF `ln(1 + (N - df + 0.5) / (df + 0.5))`, per-term factor `tf * (k1 + 1) / (tf + k1 * (1 - b + b * length / avg_length))`. Start at `k1=1.2`, `b=0.75`. Skip absent terms and empty corpora.
3. Encode a screened query with the snapshot's exact model and preprocessing revision. Rank by ascending pgvector cosine distance. Reject mixed profiles. Offer explicit keyword-only fallback on model failure when allowed and label the effective mode.
4. Start with 50 candidates per branch. Sum `1 / (60 + rank)` over present one-based ranks per snapshot chunk. Use path, start byte and ordinal for deterministic ties. Keep branch ranks for explanations. Make window sizes, weights and fusion constant versioned settings.
5. In dependency-aware mode, use the top five fused seeds. Follow one hop to permitted declarations or import spans. Rank neighbor chunks by seed rank, exact before heuristic, then stable ID. Add a third RRF list at weight 0.5 and deduplicate overlapping spans. Cap candidates and final context by count and token budget. These are starting parameters for evaluation.
6. Return evidence IDs mapped to snapshot, commit, normalized path, line range and digest. Resolve citations server-side from that set. Verify the quoted lines against stored text. Structural validation cannot establish that a claim follows from the lines. Assess support separately.

## Bounded agent workflows in the original target design

Use a single [LangGraph state machine](https://docs.langchain.com/oss/python/langgraph/persistence). Persist a versioned checkpoint at node boundaries with run ID, pinned scope, task kind, screened request, evidence IDs, tool outcomes, elapsed time, remaining budgets and stop reason. Store compact action summaries, never private reasoning or raw provider transcripts.

```text
authorize → normalize → plan → validate tool → gather → assess
                         ↑                                │
                         └──── need more, budget left ────┤
                                                          ↓
                finish or abstain ← validate citations ← draft
```

The draft follows assessment when evidence is sufficient. On exhaustion return supported partial results or abstain. Start with eight tool calls, two attempts per transient operation, 60 seconds total, 12,000 input tokens cumulatively and an output cap of 1,500 tokens, lowered to the model context limit. Charge retries too. Stop repeated identical requests, cancellation, revoked permission or lack of new evidence. Log safe action type, duration and status. On resume recheck scope, budgets and snapshot availability. Deduplicate completed tool calls by run, step and arguments digest.

- **Assistant** searches, resolves symbols, reads bounded ranges and checks dependencies. Unsupported claims become explicit unknowns. Model outage returns available evidence and a failure code.
- **Investigation** screens bug text or a GitHub issue, extracts identifiers and symptoms, tests hypotheses against related code and tests, and reports alternatives, uncertainty and suggested fixes. Never execute reproduction instructions.
- **Impact** uses deterministic traversal first. Optional generation summarizes paths without adding unsupported affected targets.
- **Review** freezes base and head, maps changed hunks to the correct side, retrieves surrounding definitions, callers and tests, then proposes findings. Validate locations, merge duplicates by category, location and normalized claim, retain supporting references and flag incomplete context. Publication is outside the graph.

## Web and operations

Use React, TypeScript, Vite and Tailwind. TanStack Query keys include principal, repository, snapshot and filters. Clear caches on logout or revocation. Poll durable job and run status with backoff, stop on terminal states and invalidate branch views on publication. Lazy-load Monaco for read-only navigation if its cost is justified. Render explicit pending, empty, degraded and error states on phone and desktop.

Correlate HTTP, job and workflow IDs through structured logs and OpenTelemetry spans. Track queue delay, stage durations, skipped counts, cache reuse, query latency, tool failures and truncation with bounded labels. Keep evaluation records separate from operational metrics. No dashboard counter without a backing query.
