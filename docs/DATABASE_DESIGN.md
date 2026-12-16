# Database design

Phase 8 stays at 0008_assistant. MCP grants expire in existing Redis. PostgreSQL records grant audit events. GitHub previews are temporary. Submitted investigations follow assistant history retention.

Phase 7 reads existing screened files, content, syntax units and graph projections at `0008_assistant`. Comparisons, pasted diffs and explanations are request-local. No migration or review history.

## Phase 6 private turns

The [upgrade rehearsal](../evals/phase6-migration.json) restored a custom-format dump of the retained Phase 5 test database into the new repomind-upgrade6 volume. All 222,271 rows in 24 application tables matched before backup, after restore and after upgrade using sorted digests of row JSONB excluding the added flag. All 373 historical jobs remained non-assistant. Alembic found no drift. Both isolated databases were stopped with volumes retained.

[0008_assistant](../backend/migrations/versions/0008_assistant.py) adds a non-null assistant discriminator defaulting to false for every existing job. No existing source or index rows are rewritten by application code. [Conversation and turn mappings](../backend/src/repomind/ai_store.py) bind the creator to repository and snapshot. The turn ID references the shared job, with composite keys for the conversation and published search index. Created times, screened question and objective, versioned settings, JSONB checkpoint and terminal result live beside the job and attempt timing records. Index history excludes assistant IDs.

Runtime RLS requires matching actor, bound repository and current owner or maintainer role. Inserts require a private conversation and a queued job for that actor. Only checkpoint and result can be updated, under a matching live job, epoch and unexpired lease with no prior result. Publication commits the result and terminal job together. The worker reconstructs source from immutable hash-checked references. Histories contain sensitive text. Protect backups, restrict the migrator and retain the existing archive semantics. No automatic purge or cross-user sharing is implemented.

## Phase 5 storage

[0006_search](../backend/migrations/versions/0006_search_search.py) and [0007_embedding_attempts](../backend/migrations/versions/0007_embedding_attempts.py) upgrade the Phase 4 head in place. Existing jobs have nullable search fields. A check pairs analysis and kind and a composite foreign key binds a search job to its repository, snapshot and analysis. Job attempts gain optional JSONB counters and a column-specific update grant. See [ORM mappings](../backend/src/repomind/search_store.py).

| Table | Keys and responsibility |
| --- | --- |
| embeddings | Primary key (repo_id, fingerprint), profile, pgvector vector(384), token and window counts. Each fingerprint includes complete input and profile. |
| search_indexes | Job UUID, composite links to the job target and analysis, latest-run B-tree, immutable profile JSON, fingerprint and statistics including N and average weighted length. |
| search_documents | Primary key (repo_id, index_id, position), unique file and ordinal per index. Composite links to index, manifest file, syntax chunk and optional vector. Stores term length, filters, node IDs, digest and coordinates. |
| search_postings | Primary key (repo_id, index_id, term). JSONB maps positions to positive weighted counts. Number of entries gives document frequency. |

All four tables use RLS and SELECT/INSERT grants. Reads require current membership and repository binding. Inserts require the submitting actor, writer role and an unfinished finalizing search lease. Occurrence and posting writes bind the job ID. Worker transactions enforce attempt identity and snapshot consistency. JSON posting positions, node references and profile-key hashing are application invariants. Index publication, vector inserts and completion share one commit. An uncommitted run is never a candidate. A dimension change needs a separate column/table migration and explicit rebuild. Do not downgrade a populated installation. Retained indexes grow until a future reachability and deletion policy exists.

Reference evaluations use versioned sanitized [files](EVALUATION.md). No operational query history table is created. See [exact plans and storage](BENCHMARKS.md).

## Implemented schema

PostgreSQL 17 initializes the vector extension and two login roles from [init.sql](../infra/init.sql) only on a new volume. The provisioning account stays in the database container. The migration role can create objects in public. The application role can read Alembic's revision, read and insert probes, and update only their state and completion time. It has no schema creation or migration update rights.

[Revision 0001_worker_probes](../backend/migrations/versions/0001_worker_probes.py) exercises the vector operator before creating the only domain-independent operational relation. Alembic manages its own version table.

| Column | Invariant |
| --- | --- |
| id | UUID primary key, also the Celery task ID |
| state | Required varchar(12), constrained to queued, running, succeeded or failed |
| queued_at | Required timestamptz with database time default, B-tree for newest-first status |
| finished_at | Nullable timestamptz, present exactly for terminal states and never before queued_at |

The worker locks a row before claiming it and uses a conditional terminal update. An expired or failed probe cannot overwrite a success. A client crash can leave an unfinished probe. There is no automatic cleanup or transactional outbox in Phase 1. Downgrading the initial migration discards check history and leaves the provisioned extension intact. Back up the volume first. Run `alembic check` and test the head against a clean volume after schema changes. Update the readiness revision with the migration.

## Phase 2 identity schema

[Migration 0002_identity](../backend/migrations/versions/0002_identity_access.py) adds six tables without replacing the existing probe or its history. [SQLAlchemy models](../backend/src/repomind/models.py) define the application mapping. UUID keys, timezone-aware timestamps, foreign keys and checked values are enforced in PostgreSQL. Hard deletes are restricted by foreign keys and the runtime role has no DELETE privilege except on memberships.

| Table | Stored state and constraints |
| --- | --- |
| users | Unique normalized_email, password_hash, created_at and optional disabled_at. No verified-email claim |
| sessions | User FK, unique SHA-256 token digest, created_at, indexed expires_at and optional revoked_at. Expiry must follow creation. User FK indexed |
| repositories | Creator FK, source_kind checked to github/local, immutable locator, nonblank display_name, optional default_ref, created_at and deleted_at. Unique creator, kind and locator among unarchived rows. Composite time and UUID ordering index |
| members | Composite repository and user PK with FKs, checked owner/maintainer/viewer role and granted_at. Reverse user and repository index |
| credentials | Repository and issuer FKs, unique digest, fixed metadata:read scope, creation, checked expiry and nullable revocation time. Index by repository |
| audit_events | Nullable actor and repository FKs, action, decision, resource_id, request_id and occurred_at. Indexes support actor or repository timelines and request correlation. A denied resource ID can refer to an absent target |

The migration grants limited operations to repomind_app and enables row security on all six tables. Transaction-local settings select a login identifier, session digest, credential digest or actor. The runtime cannot update passwords, change repository creators, edit audit events or create schema objects. The migration owner retains privileged access. The rm_role helper joins active repositories and memberships with a fixed search path. Repository INSERT creates the initial owner in a trigger. The last-owner trigger also protects direct membership writes.

Repository creation serializes quota checks by creator with a transaction-scoped advisory lock. The quota counts active records created by and still visible to that user. Changes to grants serialize on the repository row. Owner demotion or removal revokes their keys before the membership change. Archival preserves grant and audit history but hides the record and invalidates keys. Successful changes and their events commit together. Denials roll back work before separately committing an event. The migration downgrade discards Phase 2 data. Use a verified backup before any rollback.

## Phase 4 analysis schema

[0004_syntax](../backend/migrations/versions/0004_syntax_artifacts.py) extends index_jobs with nullable target_id, a same-repository snapshot FK. Historical ingestion jobs keep a null target. A completed job's snapshot_id is its result. The existing unique active-job index covers both types. Additional unique tuples let PostgreSQL verify the repository, target and job together and the repository, snapshot and file together.

| Relation | Durable identity and facts |
| --- | --- |
| analyses | Job UUID, composite job FK, latest-by-snapshot index, profile, versions, semantic checksum, aggregate statistics |
| syntax_units | Repository and content/language/profile key, content FK, coded diagnostics and ordered JSONB reference declarations with local ownership and spans |
| symbols | Repository, unit, ordinal, same-unit parent FK, qualified name, kind, signature and documentation previews, visibility, byte/line range and hash |
| syntax_chunks | Repository, unit, ordinal, optional owning declaration FK, range, kind and hash. Source remains in source_content |
| graph_nodes | Repository, analysis and node UUID, constrained file association, unit and nullable symbol, cyclic component. NULLS NOT DISTINCT allows one file vertex per file |
| dependency_edges | Repository, analysis and ordinal, same-run endpoints, kind, rule, resolution and evidence. Incoming and outgoing indexes include the relationship kind |

[Runtime mappings](../backend/src/repomind/syntax_store.py) use positive, ordered line and byte checks. Only exact and heuristic edges have targets. Reference arrays live with reusable units to avoid a separate row and join per unbound syntax fact. Each resolved edge retains origin evidence so a reader can validate it against the pinned source. Node, edge, extraction and job completion writes share one transaction. The job row and repository are locked during publication. Inserts require the live finalizing job context. SELECT and INSERT are the only grants on new tables for the shared runtime role. RLS requires current repository equality and live membership. [0005_artifact_reads](../backend/migrations/versions/0005_artifact_reads.py) makes the invariant role lookup an uncorrelated scalar subquery, preserving the per-row repository predicate. Downgrade below 0004 discards analysis data and is unsuitable for recovery.

## Phase 3 ingestion schema

[Revision 0003_ingestion](../backend/migrations/versions/0003_ingestion_ingestion.py) adds seven relations. All timestamps are timezone-aware. All seven have RLS. A transaction must set the principal and the matching repository. Read access requires live membership. Writes require owner or maintainer permission. Worker inserts also require a matching live job owned by the actor. The runtime cannot delete rows or modify published files, content, changes or snapshots.

| Relation | Constraints and access paths |
| --- | --- |
| index_jobs | Repository and actor FKs, unique generation per repository, unique actor/repository command UUID, body digest, pinned branch and commit, nullable snapshot, timestamps, state, lease, progress and error. One unfinished row per repository. Partial due index for dispatch |
| job_attempts | Repository/job composite FK and numbered attempt PK, start, end, outcome and measured successful stages |
| snapshots | Unique repository, commit and policy. Composite FK to prior snapshot. Ordered creation index, manifest checksum, acquisition time, counts, logical bytes, aggregate exclusion reasons and change counts. Presence means ready |
| branches | Repository/name PK, generation and composite FK to active snapshot |
| source_content | Repository and SHA-256 PK, screened UTF-8 bytes. No cross-repository sharing |
| manifest_files | Stable UUID, unique repository/snapshot/path, composite snapshot and content FKs, blob OID, size and language. Filename and extension derive from path |
| snapshot_changes | Repository/snapshot/path PK and composite snapshot FK, checked kind and optional previous path |

Two fixed-search-path database helpers reserve due IDs and look up the requesting actor for a specific unfinished job. The latter closes a job when actor authorization is gone. The worker uses transaction-local settings, rechecks permissions after acquiring the repository lock and fences writes by lease and attempt. Dispatch and source I/O occur outside database transactions. Repository archival hides all related history immediately. A failed publication rolls back the complete write set. Downgrade removes Phase 3 data. Keep backups private and plan retention before long-term use.

## Proposed product schema

The following target design covers later extensions and earlier proposed shapes. The consolidated job outbox and actual source relations above take precedence in Phase 3.

The tables below are future work. Use UUID primary keys named `id` unless a composite key is given, UTC `timestamptz` for events, explicit foreign keys, non-null fields by default, checked status values and bounded JSONB only for versioned variable payloads. A question mark denotes a nullable field. U denotes a unique constraint.

## Access and work coordination

| Table | Essential fields and constraints |
| --- | --- |
| branches | repo_id, name, desired_generation, active_snapshot_id?, U(repo_id, name) |
| snapshots | repo_id, commit_oid, pipeline_digest, state, capabilities, embedding_profile_id?, created_at, ready_at?, U(repo_id, commit_oid, pipeline_digest) |
| jobs | repo_id, actor_id, branch_id, generation, requested_ref, commit_oid?, snapshot_id?, state, stage, attempt, lease_epoch, lease_until?, processed, total?, skipped, bytes_read, cancel_requested_at?, error_code?, timestamps, U(branch_id, generation) |
| job_events | PK(job_id, sequence), repo_id, state, stage, attempt, counts, safe_code?, occurred_at |
| commands | repo_id, actor_id, operation, key, payload_digest, resource_id, expires_at, U(repo_id, actor_id, operation, key) |
| outbox | repo_id, event_kind, aggregate_id, sequence, available_at, dispatched_at?, attempts, U(aggregate_id, event_kind, sequence) |

Lock the repository row for changes that could remove the last owner. Track ref names separately from commits. Validate full SHA-1 or SHA-256 hex OIDs with algorithm recorded. A local locator is an opaque registered source key. Public GitHub locators are canonical owner/name pairs.

Create a partial unique index on snapshot_id for running jobs in the build stage. Other jobs targeting that snapshot wait on the build and publish their own branch pointer conditionally. Serialize snapshot creation by its unique key. A failed build can be reclaimed with a new lease epoch. Fence all staging writes by the current build owner and epoch. Keep a partial index on pending outbox entries by available time and on active jobs by lease expiry. Enqueue IDs only after the command transaction commits.

## Source and retrieval

All following repository artifacts include `repo_id`. Snapshot-specific rows also carry `snapshot_id`. Use composite foreign keys to unique parent tuples such as `(repo_id, snapshot_id, id)` so two individually valid IDs cannot form a cross-snapshot edge.

| Table | Essential fields and constraints |
| --- | --- |
| contents | sanitized_sha256, text, byte_count, line_count, policy_digest, U(repo_id, sanitized_sha256, policy_digest) |
| artifacts | content_id, language, extractor_digest, input_context_digest, diagnostics, U(repo_id, content_id, language, extractor_digest, input_context_digest) |
| files | snapshot_id, path, git_blob_oid, artifact_id?, skip_code?, is_test, U(snapshot_id, path). Exactly one of artifact or skip reason for recorded entries |
| symbols | artifact_id, parent_id?, qualified_name, kind, start_byte, end_byte, start_line, end_line, U(artifact_id, kind, start_byte, end_byte, qualified_name) |
| references_raw | artifact_id, enclosing_symbol_id?, relation, specifier, target_name?, start_line, end_line. Unresolved syntactic evidence |
| edges | snapshot_id, from_file_id, from_symbol_id?, to_file_id?, to_symbol_id?, reference_id, relation, resolution, rule, rationale, score?, U NULLS NOT DISTINCT(snapshot_id, from_file_id, reference_id, to_file_id, to_symbol_id, relation) |
| chunks | artifact_id, ordinal, symbol_id?, start_byte, end_byte, start_line, end_line, token_count, tokenizer_digest, U(artifact_id, tokenizer_digest, ordinal) |
| postings | PK(chunk_id, term), tf greater than zero. Index (repo_id, term, chunk_id) |
| corpus_stats | PK(snapshot_id, tokenizer_digest), chunk_count, avg_length |
| term_stats | PK(snapshot_id, tokenizer_digest, term), document_frequency |
| embedding_profiles | model_id, immutable_revision, dimensions, preprocessing_digest, distance_metric, U(model_id, immutable_revision, preprocessing_digest, dimensions, distance_metric). Global public configuration |
| embeddings | profile_id, input_digest, value vector, U(repo_id, profile_id, input_digest) |
| chunk_embeddings | PK(chunk_id, profile_id), embedding_id. Enforce matching repository and profile |

Use the tuple `(snapshot_id, file_id, chunk_id)` as the result identity. A shared artifact in two paths produces two documents for BM25. Join through the authorized manifest before ranking. Count document frequency by path and chunk. Include path-dependent extraction inputs in the context digest. When an embedding includes a path, bind it via a path-specific artifact. Skipped content is never persisted. Aggregate sensitive skip reasons without storing revealing paths.

Validate byte spans against the content length and require `1 <= start_line <= end_line`. Match each reference and symbol to its file's artifact using composite keys or constraint triggers. Exact and heuristic edges require a target. Unresolved references have none. Index both edge directions on snapshot, endpoint, relation and resolution. Index qualified names, artifact spans, and snapshot paths for prefix scans. Validate finite nonzero vectors and profile dimensions on insertion. Use exact cosine scans on one profile initially. A later HNSW index needs a measured recall case and a fixed-dimension expression or partition per profile.

## Workflows and evaluation

| Table | Essential fields and constraints |
| --- | --- |
| runs | repo_id, actor_id, kind, snapshot_id, state, screened_input, config_digest, budget, checkpoint_version, checkpoint, stop_reason?, started_at, ended_at? |
| run_steps | PK(run_id, sequence), action, arguments_digest, status, latency_ms, evidence_ids, safe_error_code? |
| evidence | repo_id, run_id, snapshot_id, file_id, chunk_id?, start_line, end_line, span_digest, side?, U(run_id, file_id, start_line, end_line) |
| investigations | run_id PK, issue_number?, issue_digest?, hypotheses, proposed_fixes, uncertainties |
| reviews | run_id PK, repo_id, pr_number, base_snapshot_id, head_snapshot_id, diff_digest, draft_revision, payload_digest |
| findings | review_id, dedup_key, category, severity, confidence, side, path, line, description, recommendation, U(review_id, dedup_key) |
| finding_evidence | PK(finding_id, evidence_id). Both must belong to the same review run |
| approvals | review_id, approver_id, draft_revision, head_oid, payload_digest, approved_at, expires_at, consumed_at?, revoked_at? |
| publications | review_id, approval_id U, payload_digest, state, external_id?, attempted_at?, U(review_id, payload_digest) |
| evaluation_runs | repo_id, snapshot_id, dataset_digest, code_revision, configuration, hardware, seed, state, started_at, finished_at? |
| measurements | evaluation_run_id, case_id, mode, repetition, metric, value?, unit, missing_reason?, artifact_digest?, U(evaluation_run_id, case_id, mode, repetition, metric) |

Index runs and jobs by repository and descending creation time plus ID. Enforce nonnegative durations and confidence in [0,1] when supplied. A missing measurement needs a reason. Restrict evidence to the run snapshot or its review's frozen sides. Reject dangling evidence before completing a run.

## Isolation, migrations and retention

- Enable row-level security on repository tables, including join tables through their parents. Use a non-owner runtime role without bypass privileges, transaction-local identity, explicit membership predicates and deny-by-default policies. Use a narrowly scoped membership lookup to avoid recursive policies. Separate migration and relay privileges. Exercise isolation with pooled connections.
- Apply the vector extension with a provisioning role before dependent migrations. Check extension version and migration head on readiness. Add schema by phase, backfill before tightening constraints, test upgrade from the previous revision and rehearse restore for irreversible changes.
- Pin active, in-flight and cited snapshots. Garbage-collect superseded snapshots after the configured retention period, then unreferenced artifacts in bounded transactions. Repository deletion revokes access first, cancels pending work and purges derived data, caches, traces and credentials. Retain only non-content audit records per policy. Secret discovery takes precedence over historical citation availability. Return unavailable evidence after purge.
