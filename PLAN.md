# Implementation plan

Each phase delivers a usable slice and updates [progress](PROGRESS.md). The [approved quality milestone](docs/phases/PHASE_06_5.md) is the current authorization boundary. Later gates describe future work. Complete each gate with the relevant tests, lint and type checks in [Testing](docs/TESTING.md), current docs and decisions, then a verified local commit. Record failures and blocked checks explicitly.

## Phase 0 — Design and readiness

- Inventory host tools, compare package and infrastructure constraints, and distinguish metadata evidence from runtime verification.
- Cover every capability in the [specification](docs/PROJECT_SPEC.md) with a phase, design the schema, API, pipelines, agent controls and trust boundaries, and record risks and alternatives.
- Create the tracked layout and required documentation. Pass scaffold tests, lint, type and Git whitespace checks. No application runtime, model downloads or external deployment.

## Phase 1 — Reproducible foundation

- Resolve and lock the foundation subset on Linux and Node. Build the API, one worker, PostgreSQL with pgvector, Redis and a minimal responsive web shell. Configure typed settings, structured redacted logs, correlation IDs and OpenTelemetry hooks.
- From a clean checkout, validate Compose, migrate an empty database and verify extension version and a vector distance query. Run a real worker round trip and show the live API readiness state in the web shell.
- CI runs backend, migration, frontend and smoke checks. With a dependency stopped, readiness reports failure, liveness stays healthy and recovery needs no code change. No source import yet.

## Phase 2 — Identity and repository ownership

- Deliver authenticated sessions, CSRF protection, owner-managed grants, repository registration and settings, scoped credentials, quotas and an audit trail. Show real repositories and empty states.
- Demonstrate that two users cannot see each other's records, including through direct IDs, connection reuse or revoked grants. Test owner invariants, duplicate creation, invalid origins, expiry and throttling. Migrate from Phase 1.
- Verify independent accounts in desktop and mobile browsers. Exercise simultaneous owner departures, credential revocation, and PostgreSQL audit persistence. Keep GitHub and approved local registration metadata-only. See [decision 0006](docs/decisions/0006-identity.md).

## Phase 3 — Safe, incremental ingestion

Implementation details are in [ADR 0007](docs/decisions/0007-ingestion.md), the [ingestion guide](docs/INGESTION.md) and [measurements](docs/BENCHMARKS.md).

- Import public GitHub and approved local Git commits. Persist branches, manifests, progress, skip reasons, job history and a browsable sanitized file tree. Start full and incremental timing capture.
- Golden fixtures cover ignores, secrets, binaries, generated and vendored code, hostile paths, symlinks, quota breaches and moving branches. Verify no imported code runs.
- Repeating the same input does no duplicate extraction. Compare add, edit, delete and rename results to a clean rebuild. Kill and redeliver a job and prove the previous snapshot remains readable until atomic publication.

## Phase 4 — Syntax and dependencies

See [the implemented algorithms](docs/SYNTAX.md) and [ADR 0008](docs/decisions/0008-syntax.md).

- Add pinned Tree-sitter grammars and syntax chunks, symbol navigation, imports and graph queries. Display evidence and unresolved edges.
- Golden Python, JS/JSX and TS/TSX fixtures verify Unicode lines, nested declarations, aliases, malformed files, cycles and ambiguous targets. Demonstrate exact versus heuristic paths and full versus incremental graph equivalence after changing an exported name.

### Release risks carried forward

- Anonymous acquisition is limited to 55 GitHub requests per attempt. The first public smoke test used one file. The Phase 5 public evaluation retained 47 files. Before release, plan scalable authenticated or batched acquisition with least privilege, cost limits and controlled representative real repositories. Evaluate graph speed, accuracy, native parser resilience and error handling on those workloads.
- Commission an independent review of the custom local Git object reader. Define retention, reachability checks and garbage collection for historical snapshots, content and syntax runs. Operators manage storage today.
- Investigate the Phase 3 worker health timeout observed under load. Verify hosted CI and perform a full disaster-recovery restore before release. A dump inventory and populated migration test cover only part of recovery.
- These risks do not block local Phase 5 because the worker searches screened data and the bounded corpus fits the tested resources. They limit claims about production readiness.

## Phase 5 — Search and evaluation baseline

See [the implementation](docs/RETRIEVAL.md), [ADR 0009](docs/decisions/0009-search.md) and [frozen comparisons](docs/EVALUATION.md). Phase 5 was approved for its verified local scope.

- Add versioned local embeddings, BM25 postings, exact vector search, filtered fusion and bounded graph expansion. Deliver search with source previews and deep links.
- On a frozen labeled corpus run all four retrieval modes, store raw ranks, Recall@K, MRR and latency. Verify stable tie breaks, no out-of-scope candidates, explicit degradation, and valid line ranges. Do not assume hybrid wins.

## Phase 6 — Grounded assistant and pasted issue investigation

The [approved specification](docs/phases/PHASE_06.md) brings pasted issue investigation into this phase. Public issue synchronization, impact visualization and automated reviews remain outside this gate.

- Connect a bounded LangGraph workflow to shared tools, a local CPU generation adapter and a configurable external adapter. Display citations, traces, cancellation and failure states.
- Investigate pasted symptoms and optional errors, qualify possible causes against supporting and conflicting evidence and suggest fixes and tests. Record real local measurements and compare with a retrieval baseline.
- Demonstrate multi-step evidence collection, abstention, checkpoint recovery, revoked access, prompt injection rejection, budget termination and provider timeouts. Verify local operation without paid credentials. Evaluate citation support and end-to-end latency.

See [implemented workflow](docs/ASSISTANT.md) and [evaluation](docs/AGENT_RESULTS.md). Stop at Phase 6 pending explicit approval.

## Phase 7 — Change impact and read-only review

- The [approved brief](docs/phases/PHASE_07.md) moves read-only review here. Compare analyzed snapshots or a pasted patch, explain impact paths and evaluate evidence-backed findings. Live GitHub integration stays deferred.
- Use labeled examples with cycles, absent tests and misleading issue instructions. Every impact item exposes a path or labeled heuristic. Unknown causes remain uncertain. Enforce traversal bounds and accessible list navigation.

## Phase 8 — Pull request review

- Analyze pinned base/head diffs with contextual retrieval. Show structured, deduplicated findings across all four categories and measure precision when labels exist.
- Test renames, deletions, incomplete diffs, repeated findings and invalid lines. A simulated publisher receives zero writes for missing, stale, edited or reused approvals. Verify an exact approved payload publishes once under retry using a test double. No live posting for acceptance.

## Phase 9 — Read-only MCP

- Expose five validated tools through the same repository services. Document client configuration and revocation.
- Contract tests cover tool discovery, REST parity, wrong token audience, missing scopes, cross-repository access, oversized input and revoked tokens. No tool can write, execute source or publish.

## Phase 10 — Evaluation dashboard and release validation

- Complete the responsive dashboard including settings, run comparisons and accessible loading, error and empty states. Validate core journeys on desktop and mobile with Playwright.
- Reproduce the [evaluation protocol](docs/TESTING.md) from a clean checkout. Report raw artifacts, hardware, variability, quality, latency, throughput and limitations. Display missing measurements explicitly.
- Verify resource limits, observability redaction, migrations, backup/restore, retention and restart behavior. Rehearse documented local installation without paid services. External deployment remains a separate authorized action.
