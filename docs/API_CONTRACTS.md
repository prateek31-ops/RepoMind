# API contracts

## Phase 8 · API 0.8.0

POST under `/api/v1/repositories/{repo_id}/snapshots/{snapshot_id}/analysis`. GitHub and grant requests require the usual same-origin session and CSRF.

| Suffix | Scope and response |
| --- | --- |
| /github | Owner or maintainer. Send kind (pull or issues) and url (HTTPS URL or number string). Returns issue preview or revision IDs, files and verified patch or reason. 10 requests per minute per actor. 422 invalid or unavailable, 429 throttled, 503 transient |
| /mcp-grant | Owner. Send fingerprint (lowercase SHA-256 hex of the client-generated token, null to revoke). Returns repository, snapshot and active status. 409 if unindexed |
| /mcp-call | Scoped bearer only. Send name and [tool arguments](INTEGRATIONS.md). Returns repository, snapshot, commit and result. 60 calls per minute per owner. 401 absent or invalid grant, 403/404 lost access, 413 output cap, 422 invalid arguments |

## Phase 7 review · API 0.7.0

`POST /api/v1/repositories/{repo_id}/snapshots/{snapshot_id}/analysis/review` requires an owner or maintainer session, origin and CSRF token. Send exactly one of `patch` (unified text) or `head` (same-repository snapshot UUID) and optionally `ai` (boolean, default false). Each stored side needs a completed analysis.

200 returns base/head and analysis IDs, file and symbol changes, per-side import graphs with direct and indirect paths, possible tests, findings and AI status. Stored evidence carries snapshot, file, path, one-based line and up to 300 characters. Proposed lines have null snapshot and file IDs and refer to the patched text. AI status is off, no candidate, withheld or hypothesis.

401/403/404 cover session, role, CSRF and hidden resources. 409 indicates missing analysis, 413 an oversized request, comparison or result, 422 invalid input including unsupported or stale hunks, and 429 a busy review slot. See [bounds and interpretation](decisions/0011-review.md).

## Phase 6 assistant · API 0.6.0

All paths below are relative to `/api/v1/repositories/{repo_id}/snapshots/{snapshot_id}/assistant`. Send the normal authenticated session and X-RepoMind header. POST requires a same-origin request and CSRF token. Owners and maintainers have private histories. Another member, including an owner, cannot open another actor's turn. See [routes](../backend/src/repomind/assistant.py).

| Method and suffix | Contract |
| --- | --- |
| POST /conversations | Empty body or empty object. 201 with conversation and snapshot IDs. Up to 30 creations per actor and repository per hour |
| GET /conversations | Up to 30 most recent private conversations on this snapshot |
| GET /conversations/{id} | Up to 40 recent runs with question previews, objective, state and timestamps |
| POST /runs/ask or /runs/investigate | Idempotency-Key required. Returns 202 with job ID, state and Location. Same request and key return the saved job. Conflicting key, missing index or busy repository returns 409. Up to 60 assistant jobs per repository per hour |
| GET /runs/{id} | Pinned settings, question, commit, state, error, elapsed_ms, attempt, evidence, graph, events and optional result |
| GET /runs/{id}/evidence/{evidence_id} | Re-read authorized source with file UUID, path, inclusive lines, hash, snapshot and commit. Unknown IDs give 404 |
| POST /runs/{id}/cancel | Cancel the active turn. Repeated cancellation returns the cancelled state. A different terminal state gives 409 |
| GET /runs/{id}/stream | Fetch SSE. Progress replaces previous events. Numbered validated summary fragments and terminal can resume with Last-Event-ID. Closed indicates lost access. Re-read the saved run after any interruption |
| GET /model | Local availability, model name, revision and context budget |
| GET /evaluation | Frozen synthetic comparison summary. No user answers |

Example submission for a known conversation, with an illustrative UUID.

```json
{"conversation_id":"57ff317d-8bea-49a2-a4ed-a5844495e60b","question":"checkout() fails for a guest","error":"PermissionError","mode":"vector","strategy":"agent","prefix":"","authorize_external":false}
```

Question limit is 900 characters, error 250 for investigation only and prefix 256. The combined input is screened and limited to 128 distinct query tokens. Unknown fields are rejected. Mode accepts keyword, vector (default), hybrid and dependency_hybrid. Strategy accepts agent (default), single and retrieval. External use is separately gated. Completed results have status answered, investigated, abstained or retrieved, reason, answer, context IDs, candidate IDs and uncertainty. Generated answers have summary and one evidence ID. Investigations also return fix and test. Failed and cancelled jobs never publish an answer.

New turns use `settings.policy = evidence-v3`. The provider field distinguishes local and external runs. Revision identifies the pinned local weights or the approved external endpoint/model configuration digest (no claim of an immutable remote weight revision). A nonempty answer retains primary evidence and adds citations, observations and origin. Results also expose missing symbol lookups. Branch assessment distinguishes matching messages, conflicting messages and possible branches. The UI accepts older records. The optional result array `branches` gives up to three textual leads for investigations. Each entry has a context evidence ID, absolute `guard_line` and `exception_line`, a nullable `error_match` for a case-insensitive substring of the exception line, and `related` context IDs sharing a name used in the condition. A null match indicates no reported error. These are static observations even if generation abstains. Older turns remain readable without the array. The evaluation endpoint preserves the original evidence-v1 comparison.

## Phase 5 search · API 0.5.0

Let R be `/api/v1/repositories/{repo_id}` and S be `R/snapshots/{snapshot_id}`. All routes require a current browser session, X-RepoMind and repository membership. Use same-origin requests with the session CSRF token on POST. Scoped metadata credentials cannot read search results. Search itself is a member read carried by POST to avoid putting query text in URLs. See [routes](../backend/src/repomind/search.py) and [ranking](RETRIEVAL.md).

| Route | Contract |
| --- | --- |
| POST S/search-index | Owner or maintainer, UUID Idempotency-Key. Required analysis_id on S, kind enriched (default), source or lexical, optional retry UUID for a matching failed job. Returns 202, JobInfo and Location. Use a fresh key for retry. |
| GET S/search-index | Latest search job with attempts and latest published index, independently nullable. The index includes id, snapshot_id, commit_oid, analysis_id, configuration, profile, fingerprint, creation time and counts. A failed rebuild leaves the earlier index available. |
| GET R/index-jobs/{job_id} | Stage, progress, attempt outcomes, timings and optional embedding_stats. Search jobs carry target_id, search_analysis_id and search_kind. Source history list continues to show source jobs only. |
| POST R/index-jobs/{job_id}/cancel | Existing owner/maintainer cancellation contract. Use search-index for retries. |
| GET R/search-model | Encoder availability, pinned enriched profile and load_ms when online. No input or vector payload. |
| POST R/search | Bounded search of the selected published index. No pagination or write permission required. |
| GET R/evaluations | Saved reference report with dataset digest, settings, comparisons, categories, repository slices, throughput, reuse and individual query ranks. No tenant queries or private inputs. |

Example search body follows. Replace identifiers with actual IDs.

```json
{
  "snapshot_id": "00000000-0000-4000-8000-000000000001",
  "index_id": "00000000-0000-4000-8000-000000000002",
  "mode": "dependency_hybrid",
  "query": "calculate total price",
  "languages": ["python"],
  "path": "billing/",
  "kinds": ["function"],
  "include_tests": false,
  "candidates": 50,
  "rrf": 60,
  "top_k": 10,
  "fallback": false
}
```

Only snapshot_id and a screened nonblank query are mandatory. Omitted index_id pins the latest published index at admission. Modes are keyword, vector, hybrid (default) and dependency_hybrid. Path is a literal case-sensitive prefix. Empty filter arrays are unrestricted. Languages use the lower-case syntax IDs including text. Up to 16 kinds, 24 characters each. Tests are included by default. Top K defaults to ten and cannot exceed 50 or the candidate count. [Operator limits](RETRIEVAL.md) can reduce request limits.

The response gives requested and effective mode, fallback_reason, index_id, analysis_id, candidates, rrf, context_limited, timings_ms and items. Each item has repository, snapshot, commit, file, path, chunk identity, ordinal, position, language, symbol, kind, zero-based half-open byte range, one-based inclusive line range, SHA-256 digest, plain excerpt, rank and score. Nullable BM25 and cosine fields and one-based branch ranks explain contributions. Graph reasons include the seed position, path, line, direction, kind, rule and resolution. Source reads use the existing file endpoint. Scores cannot be interpreted as confidence.

Unknown or out-of-scope identifiers return 404. A missing published index, incompatible profile or unavailable required model returns 409. Only the JSON boolean `fallback: true` permits keyword degradation. A string such as `"yes"` is invalid. All modes enforce a maximum of 128 distinct lexical terms before inference. Invalid input returns 422, body overflow 413 and throttling 429. No lexical matches is 200 with an empty list. Membership is checked again after inference. Read limits are 240 searches per actor per minute and admission permits five jobs per stage per repository per hour.

## Phase 4 code intelligence

Use the existing session and membership scope on `S = /api/v1/repositories/{repo_id}/snapshots/{snapshot_id}`. Let A be `S/analysis`. Owners and maintainers may write with Origin, X-RepoMind, CSRF and a UUID Idempotency-Key. Every member may read. No metadata credential access. See [routes](../backend/src/repomind/intelligence.py) and [evidence conventions](SYNTAX.md).

| Request | Response and query |
| --- | --- |
| POST A | Send {} or {"retry":"failed-job-uuid"}. Returns 202 JobInfo with target_id, commit_oid and Location pointing to the shared index-jobs/{id} history. A repeat key with the same request returns the original job. Cancel through that job's /cancel route |
| GET A | Latest job including attempts and latest successful analysis independently nullable. Analysis includes id, snapshot_id, commit_oid, profile, versions, stats, fingerprint, created_at |
| GET A/symbols | Qualified name substring q, exact kind, optional file_id for an outline. Each item has graph id, unit, ordinal, parent ordinal, declaration metadata and evidence |
| GET A/chunks | Optional file_id. Unit and ordinal identify a chunk. Symbol is its local owner ordinal or null. Includes utf8_bytes and range. The id refers to the file vertex |
| GET A/diagnostics | Partial, limited and unsupported files with language, coded issues and available ranges |
| GET A/imports | Filter file_id or resolution. Evidence includes specifier, imported name, alias, owner and location. Source and target are run-local vertex IDs. Missing targets are null |
| GET A/nodes | Optional files=true or file_id. Vertex id, source identifiers, path, kind, symbol, name and cyclic component |
| GET A/cycles | Vertices of cyclic components, including self-loops. Group by component within this run |
| GET A/graph | Required node UUID. direction outgoing or incoming, kind imports by default, depth 1, limit 20, order bfs or dfs |
| GET A/path | Required node and target. BFS defaults to depth 3 and limit 40. Same direction and kind controls. Returns ordered path IDs and inspected subgraph |
| GET S/files/{file_id}/content | Optional one-based line starts a bounded source page. Cannot combine with nonzero byte offset. Continue via next_byte |

Artifact routes accept run_id to pin a completed analysis. Omission selects the most recent completed run within the authorized snapshot. Collection responses use items and next_offset. Default limit 25, range 1–100, offset 0–1,000,000. Follow next_offset because byte limits can shorten pages. Unknown or foreign file filters return no matches. Missing node, run, snapshot or hidden repository returns 404. No completed projection, conflicting command or active job returns 409. Invalid bounds return 422. Over-budget graphs return 413 and clients should narrow the query. Per-stage submission quota returns 429.

Graph kinds include all, imports (import, reexport, type_import, require and dynamic), individual static import kinds, contains, exports, inherits, implements and call. Edges keep their original orientation even on reverse walks. Results include run_id, nodes, edges, truncated and path. Each vertex carries repository, snapshot, commit and file identity. A path can include heuristics. Inspect resolution and rule on each hop. Truncation signals a result cap. Depth is always an explicit search horizon. Use the previous completed analysis during retries. Source history and source indexing status omit analysis jobs.

## Phase 3 ingestion API

Use the same authenticated session, Origin and CSRF headers as Phase 2. Metadata credentials cannot access these routes. R means `/api/v1/repositories/{repo_id}`, J means `R/index-jobs/{job_id}`, S means `R/snapshots/{snapshot_id}`. JSON names match [the typed handlers](../backend/src/repomind/browsing.py). OpenAPI is available at `/openapi.json`.

| Route | Contract |
| --- | --- |
| POST R/index-jobs | Owner or maintainer. JSON object with optional branch. Blank selection in the UI sends an empty object. Falls back to default_ref then provider default. UUID Idempotency-Key required. Returns 202, job and Location |
| GET R/index-jobs, GET J | Newest first. Stage, attempt, done, nullable total, requested and resolved refs, commit, snapshot, timestamps, cache_hit and safe error. Detail includes ordered attempts, outcomes and timings |
| POST J/cancel | Owner or maintainer. Empty JSON object. Returns 200 cancelled, including replay. Other terminal states return 409 |
| POST J/retry | Owner or maintainer. Empty JSON object and fresh UUID Idempotency-Key. A failed job creates a new command for the original requested branch. Returns 202 |
| GET R/branches | Name-ordered active pointers and generations |
| GET R/snapshots, GET S | Newest first. Commit, first branch, provider, policy, previous_id, manifest, acquisition and creation times, ready state, included/excluded/processed/reused counts, byte statistics, exclusion and change summaries |
| GET S/changes | Path-ordered change records with kind and optional old_path |
| GET S/files | Path-ordered file IDs, path, filename, extension, language, size, encoding, Git OID and SHA-256 digest |
| GET S/tree | Optional prefix, empty for root or ending in /. Direct children, directories first. Null file_id denotes directory |
| GET S/files/{file_id}/content | Optional UTF-8 byte offset. Returns text, path, commit_oid, snapshot_id, file_id, one-based start_line and end_line and nullable next_byte. Resume at next_byte. Very long lines can span pages |

All members can read. Every request checks current membership. List responses contain items and next_offset. Use offset from zero, limit 1–100, default 25 or 50 for tree. Follow the returned offset on the same resource. New jobs can shift a live page, so refresh from zero for changes. A repeated key and matching command replays its job. Changed payloads or a competing active job return 409. Admission allows five new jobs per repository per rolling hour. Excess returns 429. Failures after acceptance appear in the durable job. The [lifecycle](INGESTION.md) explains retries and recovery.

## Phase 2 API

All paths in this table are relative to /api/v1. Browser writes require an exact configured Origin. For POST, PUT and PATCH send application/json. Registration and login require X-RepoMind set to 1. For authenticated mutations send X-CSRF-Token from login or GET /me. The browser sends its HttpOnly cookie automatically on same-origin requests. No tokens belong in URLs.

| Method and resource | Inputs and response |
| --- | --- |
| POST /users | email and password. Identical 202 accepted for new and duplicate valid submissions. No session or verification email |
| POST /sessions | email and password. 201 sets a fresh cookie and returns id, email, email_verified false, expires_at and csrf_token. Unknown email and bad password produce the same 401 |
| GET /me | 200 with the same account fields or 401 when absent, revoked, disabled or expired |
| GET /me?optional=true | The browser session probe returns 200 with JSON null only when both session cookie and Authorization header are absent. Supplied credentials follow normal validation. |
| DELETE /sessions/current | 204 revokes the current session and expires its cookie |
| POST /repositories | source_kind, source_locator, optional display_name and default_ref. 201 returns metadata with role owner |
| GET /repositories | Filters q (literal case-insensitive name substring), source_kind and role. limit 1–100, default 20. Returns items and next_cursor |
| GET R | Metadata for a member or one matching read credential |
| PATCH R | One or both of display_name and default_ref. Use null to clear the branch. 200 updated metadata |
| DELETE R | 204 archives immediately and revokes all associated keys. No hard deletion |
| GET R/members | Owners see account UUIDs, roles and grant times in grant order |
| PUT R/members/{user_id} | Body contains only role in owner, maintainer or viewer. 204 after atomic add or change |
| DELETE R/members/{user_id} | 204 removes the grant. Last-owner changes return 409 |
| GET R/credentials | Owners see active credential IDs, issuing account, scope and expiry |
| POST R/credentials | Empty JSON object. 201 includes a one-time raw token. Scope and lifetime cannot be supplied |
| DELETE R/credentials/{key_id} | 204 revokes a matching credential |

R denotes /repositories/{repo_id}. A repository response contains id, display_name, source_kind, source_locator, default_ref, created_at, role and indexing_status. Status starts at not_indexed, reflects active work and shows ready when a published snapshot exists after a terminal job. Credential access uses Authorization Bearer on GET R alone and reports viewer-level access. It never falls back to a browser session for a mismatched key.

GitHub input must match https://github.com/owner/repository with optional .git suffix and trailing slash. Stored locators are lowercase owner/name. No credentials, query, fragment, custom port, encoded separators, extra paths or alternate protocols. Public visibility and existence are unchecked until ingestion. Local locators are allowlisted opaque IDs of 1–64 ASCII letters, digits, underscores or hyphens. No paths are accepted. Names are printable and limited to 80 characters. Branches use a restricted 120-character subset of Git refs.

Lists sort by created_at and UUID descending. Return next_cursor unchanged, URL-encoded with the same filters. The cursor supplies only a timestamp and UUID ordering boundary. Every page rechecks grants and filters, independently of cursor contents. Reset it when changing filters. Missing, archived and unrelated records return 404. A prohibited operation on a visible record returns 403. Additional failures include 409 for duplicate or quota conflicts, 413 for oversized requests, 422 for invalid input, 429 for throttling and 503 for unavailable required stores. See the [permission matrix](SECURITY.md).

## Implemented in Phase 1

These read-only routes require no login and are for loopback use. See [the API factory](../backend/src/repomind/api.py) and generated `/openapi.json`, `/docs` and `/redoc` on the API port. The web client validates the status payload at runtime. An optional X-Request-ID UUID is echoed in canonical form. Invalid or absent IDs are replaced. Application responses include Cache-Control no-store.

| GET route | Contract |
| --- | --- |
| /health/live | 200 with status alive, independent of external dependencies |
| /health/ready | 200 with status ready when PostgreSQL, vector version and cosine operation, migration revision, probe table and authenticated Redis ping pass. Otherwise 503 with Retry-After 5 |
| /api/v1/status | 200 with boolean database, vector, schema_current, redis and nullable last_probe. False means the check did not establish readiness, including a missing prerequisite |

last_probe holds state, queued_at and nullable finished_at. Timestamps include a timezone. Null indicates no visible probe or an unavailable history. Worker liveness is separate from readiness. There is no public task submission route. The CLI is documented in [Deployment](DEPLOYMENT.md).

Application errors use `application/problem+json` with type, title, status, code and request_id. The code is the lowercase HTTP status name. Validation errors omit input and internal failures omit exception details. Proxy and CORS preflight errors can originate outside these handlers.

## Proposed interfaces for later phases

Generate TypeScript clients from OpenAPI and check compatibility in CI as contracts grow. HTTP JSON uses snake_case, UUIDs, UTC RFC 3339 timestamps, opaque cursors and one-based inclusive display lines. Use additive changes within `/api/v1`.

## Access and transport

Use same-origin authenticated browser sessions with CSRF protection for mutations. Scoped service credentials never grant interactive approval. Resolve the principal from authentication. Reject unknown fields, caller-supplied identity, source roots and provider URLs. Apply [security controls](SECURITY.md) before queries, cache hits, job submission and every tool call.

`GET /health/live` tests process responsiveness. `GET /health/ready` checks required database schema, extension and broker with deadlines. Return 200 or 503 with coarse status and no infrastructure details. Worker heartbeat and optional model availability appear in authenticated capability data.

The following future routes are relative to `/api/v1`. R abbreviates `/repositories/{repo_id}`. A viewer may read authorized snapshots and create private read-only analyses within quota. Maintainers may also index and draft reviews. Owners administer membership, repository policy and publication. Runs default to the creator and authorized owners. Approval requires a fresh human owner session.

| Method and path | Behavior |
| --- | --- |
| GET R/symbols, GET R/dependencies | Qualified name lookup or traversal by file/symbol, direction, depth and edge class |
| POST R/runs, GET R/runs/{id}, GET R/runs/{id}/steps | Start and inspect question, investigation, impact or review workflows |
| POST R/runs/{id}/cancel | Stop future steps and preserve safe partial results |
| GET R/reviews/{id}, PATCH R/reviews/{id} | Read findings or edit a draft with If-Match. Invalidate prior approval |
| POST R/reviews/{id}/approvals, POST R/reviews/{id}/publications | Confirm exact draft revision, head and digest, then request separate publication with approval ID |
| GET R/evaluations, GET R/evaluations/{id} | Read run metadata, measured metrics, case counts and missing reasons |

## Request and result shapes

- **Index** follows the Phase 3 contract above. A snapshot ID becomes available after atomic publication. Unknown totals remain null.
- **Search** requires snapshot ID and a 1–2,000 character screened query. Select an optional mode in `keyword | vector | hybrid | dependency_hybrid`. Default top_k is 10, maximum 50. Filters include path prefix, languages, symbol kinds and include_tests. Return hits with file ID, chunk ID, excerpt, citation, per-list ranks and graph rationale where applicable. Reject unavailable modes with 409 unless explicit fallback is requested.
- **Citation** contains repository ID, snapshot ID, commit OID, file ID, path, start_line, end_line and span digest. Read with the same snapshot and file IDs. Return only authorized, screened content. Missing evidence never resolves against a newer branch.
- **Run** is a discriminated union. Question takes text and snapshot. Investigation takes exactly one of bug text or same-repository issue number plus snapshot. Impact takes snapshot and changed file or symbol IDs. Review takes a same-repository PR number and freezes base/head OIDs before analysis. Return 202 and a run URL. States are queued, running, completed, partial, failed or cancelled.
- **Result** includes stop reason, evidence, coverage limits and typed output. Hypotheses carry uncertainty and fix suggestions. Impact items include ordered edge paths and inferred status. Findings require category, severity, confidence, base/head side, path, line, explanation, recommendation and evidence IDs. Diff locations are verified against the pinned side.
- **Steps** include sequence, tool name, status, duration, evidence IDs and safe error codes. Never return hidden reasoning, credentials or raw model prompts.

## Reliability and errors

Require an Idempotency-Key on index, run, approval and publication commands. Within 24 hours replay the same resource for a matching actor, repository, operation, key and body digest. Reject changed bodies with 409. Publication uniqueness outlives key expiry. Cap page size at 100 and bind cursors to query, snapshot and stable order. Honor Retry-After for polling and throttling.

Use `application/problem+json` with type, title, status, stable code, request_id and optional field errors without input values. Return 401 for absent authentication, 404 for inaccessible objects, 403 for disallowed actions on visible resources, 409 for stale state, 412 for failed preconditions, 413 for oversize, 422 for invalid fields, 429 for limits and 503 for unavailable dependencies. An accepted operation reports later failures in job state.

## MCP adapter

Start with local stdio and a short-lived, revocable RepoMind credential supplied by the trusted host outside tool arguments. Require audience `repomind-mcp`, repository grant and matching read scope. Use strict schemas with the same snapshot, pagination and traversal limits. No arbitrary filesystem paths or raw database queries.

| Tool | Inputs beyond repository and snapshot | Scope |
| --- | --- | --- |
| search_code | query, filters, mode, top_k | search:read |
| find_symbol | name, language, cursor | symbols:read |
| read_file | file_id, start_line, end_line | files:read |
| get_dependencies | seed_id, direction, depth, edge_types | graph:read |
| analyze_impact | changed_ids, depth | graph:read |

Return screened structured results and explicit truncation. Require files:read for source excerpts. Impact uses bounded synchronous graph traversal with no model call or persistent workflow creation. No write or publisher capabilities. Remote HTTP transport is deferred pending the [MCP authorization requirements](https://modelcontextprotocol.io/specification/latest/basic/authorization) including protected resource metadata and audience checks.
