# Security design and risk register

## Screening before publication

Use [Gitleaks](https://github.com/gitleaks/gitleaks#configuration) 8.30.1 from the root. Run `gitleaks git --log-opts=--all --redact=100` and `gitleaks dir --redact=100 .` in a clean checkout before installing dependencies. For a development tree, copy the current bytes of every path from `git ls-files --cached --others --exclude-standard -z` into an empty private directory and run the directory check there. Include the config. Review ignored files separately. Never stage generated credentials. CI checks the full fetched history and clean source before builds.

The [configuration](../.gitleaks.toml) inherits the defaults. Only the generic API key rule may ignore the exact [MiniLM tokenizer](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/blob/1110a243fdf4706b3f48f1d95db1a4f5529b4d41/tokenizer.json) digest in three named files. All nine findings from ab9bff3 are tokenizer fields in the embedding profile and two saved trials. The [verifier](../backend/inference/model.py) checks the 466,247-byte file against SHA-256 before use. Its own literal produced no finding and has no exception. Run `python backend/inference/model.py` and compare `Get-FileHash .local/minilm/tokenizer.json` to the configured value. Check any future model revision independently.

In a disposable directory with the same config, a random 32-byte hex value assigned to api_key beside the accepted line and the original tokenizer assignment in an unrelated file must both trigger findings. Keep reports redacted. Stop publication and revoke any exposed credential before considering a separately authorized history repair. A clean scan cannot establish that all sensitive information is absent.

[Phase 8 trust boundaries](decisions/0012-integrations.md) cover anonymous GitHub reads and scoped MCP tokens. Keep the API on loopback. Never log authorization headers, clipboard contents or tool payloads.

## Phase 7 review

[Review](../backend/src/repomind/review.py) uses the existing session, CSRF, editor and snapshot checks on both sides. A patch stays in memory. Exact hunk matching and path and content screens precede parsing in the constrained child. Never paste credentials. Screening is heuristic. Only screened evidence from one finding can reach the optional local generator. The API releases database locks during generation and rechecks access before returning. Neither model output nor patch text can trigger tools, writes or publication.

## Phase 6 assistant

Treat questions, errors, comments, code, paths and generated content as hostile. Screen inputs before saving a turn and again at tool and provider boundaries. Reject common credential formats, control tokens, instruction overrides, shell requests, URL patterns and requests for secrets. These heuristics have false positives and false negatives. The actual authority limit is the fixed read-only planner and validated [tool schemas](../backend/src/repomind/agent_tools.py). No model text is dispatched, rendered as HTML, executed as a command or used to choose an endpoint. Provider data contains screened question and bounded source, never session tokens or a tool handle. LangGraph tracing is disabled in the invocation. Do not enable body logging.

Generation is local by default. The private service has no host port. The optional HTTPS adapter requires matching operator configuration, explicit repository allowlisting, an owner-only per-turn opt-in and an unchanged endpoint and model digest. It accepts no redirects. No automatic remote fallback. Treat an enabled endpoint as a data recipient and review the provider's retention and access policy before authorizing a turn. No live external transmission was tested.

Private turns require active membership, the initiating account, the original repository and snapshot, and a fenced attempt for worker updates. Revocation cannot recall content already delivered to a browser or provider. Secret detection and the citation gate cannot guarantee correct statements. Suggestions can repeat adversarial text or propose unsafe changes. Inspect evidence before acting. See [observed failures](AGENT_RESULTS.md).

## Phase 5 search trust boundary

Only the user-authorized snapshot and published index can supply occurrences, posting counts or graph candidates. Filters apply before cutoff. The API releases its connection during inference and rechecks the live session and repository membership before returning source. Worker transactions recheck role, attempt, lease and cancellation. Membership loss blocks future reads and publication. An already-running native call may finish. Runtime RLS is defense in depth and depends on correct trusted principal binding. Cache keys never deduplicate between repositories.

[Input checks](../backend/src/repomind/embeddings.py) apply the existing heuristic secret screen to the final assembled input. Query, path and kind fields are screened. Never enter credentials into the search box. Pattern detection cannot identify every secret and can reject legitimate source. The model receives only text and a token ceiling on a private Docker network. Authentication cookies, tokens, database credentials and Git metadata are excluded. No request-body logging, public model port, remote code loading, external inference or repository execution. Content and query strings remain untrusted even after screening. Excerpts are rendered as text. A deep link carries IDs and a line number only.

The inference service has no independent user authentication or TLS. Trust the Docker host and attached application containers. It uses a non-root user, read-only root and model mount, an internal-only network, bounded CPU, threads, payloads and memory. Its offline model has pinned hashes verified before use. A missing or invalid artifact affects dense availability. Treat stored embeddings, lexical postings and backups as sensitive derivatives. The shared dashboard contains only authored and public reference results. The [fault runner](../evals/runners/recovery.py) deliberately interrupts isolated QA services. Keep it off the main stack.

## Phase 4 syntax trust boundary

All members may read a retained projection of their repository. Only owners and maintainers may submit, retry or cancel jobs. Metadata credentials have no syntax access. Every read resolves the repository and pinned snapshot before accepting run, file or graph identifiers. Runtime permissions and RLS are described in [storage](DATABASE_DESIGN.md). A worker rechecks role, cancellation and lease on lock acquisition. Old workers cannot commit after losing their attempt. Only the job UUID travels through Redis.

[Parser supervisor](../backend/src/repomind/parser_pool.py) starts the [child](../backend/src/repomind/parser_child.py) with isolated Python, closed extra descriptors, empty environment and no bytecode writes. After loading trusted grammars it applies a Linux syscall allowlist, disables core dumps and limits address space to 120 MiB. File opens, sockets, exec and subprocess creation are unavailable during extraction. A real timer bounds each extraction. Worker and container limits still apply. Malformed input yields location codes. A native crash or timeout fails analysis without publishing incomplete data. No source or child stderr enters normal logs. Keep base images and native grammars patched and review isolation independently before hostile multi-tenant use.

The input is the same screened UTF-8 available through source browsing. Screening can miss secrets. Treat retained comments, signatures, documentation, path names and graph evidence as private untrusted source. Render as text, never as HTML or instructions. Resolve names only against the manifest and read a bounded JSON subset of tsconfig. Never load plugins, interpreters, package metadata scripts, dependencies or external modules from a snapshot. See [operator limits](DEPLOYMENT.md) and [known inference limits](SYNTAX.md).

## Phase 3 permission matrix

| Action | Viewer | Maintainer | Owner |
| --- | --- | --- | --- |
| List and read granted metadata | Yes | Yes | Yes |
| Update name and default branch | No | Yes | Yes |
| List, grant, change and remove members | No | No | Yes |
| Issue, list and revoke metadata keys | No | No | Yes |
| Archive repository | No | No | Yes |
| Read jobs, snapshots, changes and screened files | Yes | Yes | Yes |
| Submit, retry or cancel ingestion | No | Yes | Yes |

The metadata-only bearer credential is excluded from all ingestion operations. Removing a membership denies subsequent requests including pinned file reads. Previously delivered data cannot be recalled. Archive also removes visibility. Recheck the original requesting account on every worker checkpoint. Transaction-local job, actor and repository settings are discarded on commit or rollback.

Local registration alone cannot expose a Git store. Mount one approved object directory and separately authorize the repository creator as described in [deployment](DEPLOYMENT.md). That creator can share the resulting source with other members. The wildcard grant in the test override is for generated public fixtures only. Keep the host source stable, reject junctions at the mount boundary and use a trusted operator. Imported Git objects and names never become executable code, commands or output paths.

The worker has a separate outbound bridge for GitHub. The client pins a public address and uses only api.github.com and codeload.github.com over TLS. The network itself has no destination firewall. GitHub sees public repository identifiers and requested objects. No user credentials are sent. The local reader does no networking. PostgreSQL and Redis remain internal. Source text is retrieved as JSON and rendered as escaped text. See [filtering and its limitations](INGESTION.md).

Every signed-in account can create its own repository within quota. There is no global administrator. Public GitHub source does not make a workspace record public. Grant only to independently confirmed account UUIDs. Email ownership is unverified. A nonmember cannot distinguish a repository from an absent UUID. No role can remove the final owner. Metadata tokens permit one repository detail read operation only, for up to 24 hours. They cannot list repositories or grant privileges.

## Threats and controls implemented

- **Password theft and account discovery.** Normalize email with email-validator without DNS, trim whitespace and lowercase both parts. Require 15–128 characters, at least four distinct characters and a nonblank password. Argon2id uses randomized salts, 19 MiB, two iterations and one lane. Two hashing slots bound memory. Unknown users pay for a dummy verification. Valid new and duplicate registrations return the same 202. No email ownership, account recovery or MFA is provided.
- **Session theft and CSRF.** Login rotates the presented session and returns a new 256-bit opaque host-only cookie. Only its digest is persisted. Expiry is absolute, eight hours by default. Logout revokes the current row. Disabled accounts are denied. HTTPS uses the __Host-repomind name, Secure, HttpOnly, SameSite Strict and path /. Only explicit loopback HTTP uses repomind_local without Secure. Every write checks Origin. Anonymous auth also needs a custom header. Session writes compare an HMAC-derived CSRF value in constant time. No credentials in localStorage. Use only trusted local services on the same host because cookies are not port-isolated.
- **Abuse and failure.** Redis Lua counters allow 40 attempts per network peer and five per normalized account per 60-second fixed window, separately for registration and login. The Vite proxy can share a peer bucket across clients. Forwarded source headers are not trusted. Counters reset on broker loss. Redis failure blocks new logins and registration with 503. Existing PostgreSQL sessions can still be used and revoked. Required database failures return 503. Health remains independent. The API caps actual request bytes at 64 KiB and rejects unknown mutation fields. Default limits are 50 active visible creations per creator, 100 members and ten live keys per repository.
- **Unauthorized access.** The API binds actor identity from the credential, checks membership and permission on each request, and rechecks after acquiring mutation locks. RLS isolates transaction contexts. Runtime grants and fixed SQL helpers add containment. Database and Docker access remain privileged. Read [the decision](decisions/0006-identity.md) for the trust assumptions.
- **Audit privacy.** Record authentication outcomes, rotation and logout, throttling, repository writes, role transitions, key lifecycle and access denials. Store identifiers, controlled action names, decisions and timestamps. Anonymous failures have no actor. Denied resource IDs may be attacker-supplied. No password, cookie, bearer value, email, content or arbitrary exception text belongs in the audit table. The runtime cannot edit or delete events. Administrators can, so the log is not tamper-proof. The local database retains rows until operator maintenance. Restrict backups as personal data and establish a retention window, purge process and access review before external deployment.

## Local infrastructure boundary

Run only on a trusted development machine. The browser and API ports bind to IPv4 loopback. PostgreSQL and Redis have no published ports. The private Compose network is internal. The API bridges it to the web network. The application and worker use a restricted database role, non-root users, read-only filesystems, dropped capabilities and no new privileges. The Vite process runs as node. CORS allows no cross-origin reads by default. The CLI validates settings through the same Python models as the API.

Credentials are generated outside the repository. Keep that file private and preserve it with the volume. Environment variables are visible to privileged Docker users. Never share rendered Compose configuration, inspect output or raw environment dumps. Use `config --quiet` for validation. The application log formatter drops arbitrary message text, exception values, query strings and headers. HTTP exceptions omit inputs. Traces do not record automatic exception details. Docker engine logs and third-party startup banners are outside the formatter.

The operator diagnostic accepts no browser input. Redis requires a password and Celery accepts only JSON. The status endpoint reveals only coarse checks and last probe state and timestamps. TLS termination, production secret management, generalized API quotas and production model governance remain future work. Keep services and database backups private. A recognized secret excludes its entire file. Heuristic screening cannot guarantee secret-free storage.

## Required before enabling later workflows

The following are planned controls and negative tests. Treat local repositories as untrusted too.

## Identity and isolation

- Keep self-service enrollment restricted to trusted local development. Configure an explicit enrollment policy and separate audience-specific credentials before enabling remote clients.
- Check membership and action at each interface and service, including polling, file spans, graph traversal, search, cached results, external provider use and job resumption. Revoke access immediately on membership removal. Include repository, principal or permission version, snapshot and configuration in cache keys.
- Use [PostgreSQL row security](https://www.postgresql.org/docs/17/ddl-rowsecurity.html) as a second layer. Deny missing identity, avoid owner and bypass roles and reset transaction-local state on every pooled connection. Give the relay access to routing metadata only.
- Use same-origin defaults, explicit CORS allowlists, TLS across trust boundaries and redacted errors. Escape code and filenames. Sanitize Markdown, disallow raw HTML, remote images, active links with unsafe schemes and executable editor plugins. Follow [OWASP REST guidance](https://cheatsheetseries.owasp.org/cheatsheets/REST_Security_Cheat_Sheet.html).

## Untrusted input and resource budgets

See [the running configuration](DEPLOYMENT.md) for Phase 3 hard limits. The following are longer-term design targets including future parsers and AI services. Reject over-budget repositories without replacing an active snapshot. Report scope exclusions separately from failures.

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
