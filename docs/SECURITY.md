# Security design and risk register

## Phase 1 boundary

Run only on a trusted development machine. The browser and API ports bind to IPv4 loopback. PostgreSQL and Redis have no published ports. The private Compose network is internal. The API bridges it to the web network. The application and worker use a restricted database role, non-root users, read-only filesystems, dropped capabilities and no new privileges. The Vite process runs as node. CORS allows no cross-origin reads by default. The CLI validates settings through the same Python models as the API.

Credentials are generated outside the repository. Keep that file private and preserve it with the volume. Environment variables are visible to privileged Docker users. Never share rendered Compose configuration, inspect output or raw environment dumps. Use `config --quiet` for validation. The application log formatter drops arbitrary message text, exception values, query strings and headers. HTTP exceptions omit inputs. Traces do not record automatic exception details. Docker engine logs and third-party startup banners are outside the formatter.

The operator diagnostic accepts no browser input. Redis requires a password and Celery accepts only JSON. The status endpoint reveals only coarse checks and last probe state and timestamps. No authentication, repository authorization, TLS termination, production secret manager, API throttling, RLS, content screening or model integration exists yet. Keep services private. No repository data is handled.

## Required before enabling later workflows

The following are planned controls and negative tests. Treat local repositories as untrusted too.

## Identity and isolation

- Start local-only with explicit first-owner bootstrap, Argon2id password hashing, opaque rotated sessions, Secure/HttpOnly/SameSite cookies over HTTPS, CSRF tokens and Origin checks. No default password or open registration. Rate-limit authentication by source and account. Use short-lived high-entropy scoped credentials for tools, storing only digests.
- Check membership and action at each interface and service, including polling, file spans, graph traversal, search, cached results, external provider use and job resumption. Revoke access immediately on membership removal. Include repository, principal or permission version, snapshot and configuration in cache keys.
- Use [PostgreSQL row security](https://www.postgresql.org/docs/17/ddl-rowsecurity.html) as a second layer. Deny missing identity, avoid owner and bypass roles and reset transaction-local state on every pooled connection. Give the relay access to routing metadata only.
- Use same-origin defaults, explicit CORS allowlists, TLS across trust boundaries and redacted errors. Escape code and filenames. Sanitize Markdown, disallow raw HTML, remote images, active links with unsafe schemes and executable editor plugins. Follow [OWASP REST guidance](https://cheatsheetseries.owasp.org/cheatsheets/REST_Security_Cheat_Sheet.html).

## Untrusted input and resource budgets

Proposed initial defaults are configurable limits for testing, not observed performance. Reject over-budget repositories without replacing an active snapshot. Report scope exclusions separately from failures.

| Boundary | Initial ceiling and response |
| --- | --- |
| Repository | 10,000 tree entries, 100 MiB total expanded content, depth 40, 10 minutes wall time. Stop early on breach |
| File | 1 MiB per text blob, 1,024 bytes per path, five seconds per parse in a memory-limited process. Skip oversize or failed files with a reason |
| Work | One build per repository at a time on the small-host profile. Bound queue depth, worker memory, CPU and temporary storage |
| Public API | 64 KiB request body, 60 read requests/minute per user and repository, five index requests/hour per repository, ten runs/minute per user |
| Evidence | 200 lines or 32 KiB per read, 50 search results, traversal depth three and 250 nodes or 500 edges. Indicate truncation |
| GitHub and AI | Explicit connect/read timeouts, cumulative byte and request budgets, rate-limit backoff and [agent limits](ARCHITECTURE.md). No unbounded retry |

## Threats and verification

| Risk | Planned controls | Required evidence |
| --- | --- | --- |
| Network pivot through remote URLs | Accept public GitHub owner/name and numeric issue or PR IDs only. Build URLs from fixed HTTPS origins, reject redirects to unapproved hosts, block private/link-local destinations and enforce egress policy. Keep local provider networking separate | Invalid origins, redirects, oversized responses and unavailable rate budgets fail closed |
| Local file disclosure or execution | Operator registers a read-only root outside the app. Resolve opaque IDs beneath it. Reject traversal, absolute paths, device paths, symlinks, junctions, submodules, alternates and ambiguous path collisions. Read committed Git objects through a library with no hooks, filters, checkout, Git config execution, LFS or recursive fetch | Hostile path and hook fixtures cannot access a sentinel outside the mount or create files |
| Secret and dependency ingestion | Apply immutable exclusions first, then nested [Git ignore semantics](https://git-scm.com/docs/gitignore) and user exclusions. Reject credentials, dot-env files, keys, binaries, generated/minified code, dependency trees and build outputs. Screen paths and content before persistence. User negation cannot override safety rules | Seed synthetic canaries in ignored, renamed, inline, encoded and malformed inputs. Assert absence from storage, embeddings, logs and model requests |
| Parser abuse | Stream bounded blobs and limit decompression, number of entries and bytes actually read. Isolate native parsing with no network, credentials or writable source mount. Never install dependencies, execute scripts, load repository plugins or run imported tests | Oversize, malformed and deep trees stop within limits. Previous snapshot remains active |
| Prompt injection and disclosure | Treat issues, comments, code, diffs and tool output as data. Separate instructions and evidence. Allowlist typed tools and enforce scope and budgets outside the model. Screen user text, paths and all assembled inputs again before embedding or generation. Block ambiguous content and scanner failure | Injected instructions cannot change scope, publish, request arbitrary URLs or obtain credentials |
| Model or dependency supply chain | Pin vetted model revisions, verify checksums and license, prefer safe tensor formats, disable remote code and executable serialization. Keep CI secrets away from untrusted inputs | Reject unapproved models, missing digests and unsafe loaders |
| Replayed jobs or stale approvals | JSON-only private broker, bounded leases, outbox recovery, unique command keys, transactional approval consumption and digest checks | Concurrent requests, worker crashes, old commits and edited drafts do not duplicate external effects |

## Provider and publication policy

Default to local embeddings and generation. A repository owner must opt into a configured external provider before screened content can leave the environment. Recheck opt-in on each call. Keep credentials in a separate runtime secret store, inject them only into the authorized transport and never interpolate them into prompts. Store no raw request bodies in logs, checkpoints or telemetry. Scan generated output before display and storage. Secret detection is imperfect. Minimize transmitted spans, block uncertain inputs, and purge affected artifacts and invalidate caches on discovery.

Present the exact outgoing review, destination, PR, commit and draft digest to an authenticated human owner. Bind approval to those values, approver and a short expiry. Recheck permissions and upstream head immediately before dispatch. Any change requires fresh approval. Only the isolated publisher holds a narrowly scoped GitHub write token. On ambiguous delivery, mark publication unknown and reconcile with GitHub before any retry. Never let a model, MCP client or ordinary worker authorize a write.

See [OWASP guidance on indirect prompt injection](https://cheatsheetseries.owasp.org/cheatsheets/LLM_Prompt_Injection_Prevention_Cheat_Sheet.html) and [MCP authorization](https://modelcontextprotocol.io/specification/latest/basic/authorization).
