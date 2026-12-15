# Repository ingestion

The application reads committed Git data only. A snapshot contains a complete screened manifest of one commit. The status dashboard remains independent of ingestion. [ADR 0007](decisions/0007-ingestion.md) records the decisions and references.

## Phase 6.5 bulk acquisition

The [reader](../backend/src/repomind/sources.py) uses the API tree as its manifest and skips known object IDs. Above 20 eligible new object IDs or the remaining request budget, it fetches one commit-pinned gzip tar from codeload.github.com. Only regular members matching tree paths and blob hashes populate an in-memory cache. No archive path is opened on disk. Missing or substituted members use normal bounded blob reads. Existing authorization, ignore handling, screening and the 55-request ceiling remain. Both compressed (8 MiB) and expanded (20 MiB) sizes count against the shared acquisition budget. Oversized archives can fail even if the final screened manifest would fit. The local Git format scope is frozen.

## Service boundaries

```mermaid
flowchart LR
    UI[React workspace] -->|session and CSRF| API[FastAPI]
    API -->|job and command key| DB[(PostgreSQL)]
    DB -->|due UUIDs| Relay[API relay]
    Relay --> Redis[(Redis broker)]
    Redis --> Worker[Celery worker]
    Worker -->|scope and lease| DB
    Worker -->|public HTTPS| GitHub[GitHub Git objects]
    Worker -->|read only| Mount[Approved local metadata]
    Worker --> Policy[Filter and compare]
    Policy -->|one transaction| DB
    DB -->|authorized pinned reads| API
```

```mermaid
sequenceDiagram
    participant B as Browser
    participant A as API and relay
    participant D as PostgreSQL
    participant Q as Redis
    participant W as Worker
    B->>A: Start branch ingestion with UUID key
    A->>D: Lock repository, authorize and commit queued job
    A-->>B: 202 and polling URL
    A->>D: Reserve due job
    A->>Q: Send job UUID
    Q->>W: Deliver
    W->>D: Recheck actor, claim epoch and lease
    W->>D: Pin resolved branch and commit
    alt Matching snapshot
        W->>D: Advance branch and complete job atomically
    else New snapshot
        W->>W: Read tree, evaluate policy and reuse blobs
        W->>D: Renew lease and persist progress
        W->>D: Lock, recheck and publish files, changes, pointer and completion
    end
    B->>A: Read snapshot and file by IDs
    A->>D: Check live membership and pinned manifest
    A-->>B: Escaped text data and commit identity
```

## Acquisition and filtering

- [Sources](../backend/src/repomind/sources.py) accepts canonical GitHub owner/name only. Requests use two fixed GitHub hosts, TLS hostname verification, validated public IPv4 addresses, no redirects, no supplied credentials and no proxy settings. Confirm public visibility, resolve the selected or default branch and fetch its exact commit. A truncated recursive tree falls back to bounded nonrecursive traversal. A truncated individual tree fails. HTTP and provider failures produce controlled codes.
- [Local reader](../backend/src/repomind/localgit.py) starts at a read-only Git metadata mount. Directory-relative opens refuse symlinks and special files. Only HEAD, heads, packed refs, object indexes and objects are used. The reader rejects alternates on resolution, ignores configuration, validates object hashes and bounds inflate and delta expansion. No shell, checkout, hooks, submodule fetch, LFS downloads, prompt, dependency installation or repository execution.
- [Manifest construction](../backend/src/repomind/manifest.py) validates relative, printable UTF-8 paths and rejects traversal, device separators, ambiguous normalized names, excessive depth and long paths. A malformed tree fails the job. Regular empty files are valid. Unicode names and internal spaces survive. Nonregular modes, dependency and build paths, generated and minified files, known media types, credential paths, oversized blobs, binary data, non-UTF-8 and LFS pointers are excluded.
- Evaluate nested .gitignore controls with pathspec and an independent operator exclusion list. A negation cannot undo a hard exclusion or reinclude a child through an excluded directory. Ignore controls are re-read each scan. The supported subset bounds each file to 64 KiB, 512 lines, 512 characters and 12 stars per line, with at most 64 control files. Invalid controls can fail the scan.
- [Screening](../backend/src/repomind/screening.py) checks common credential assignments, token prefixes, key headers, credential-bearing URLs and selected Base64-encoded material. A match excludes the entire file. Never assume complete coverage. Split, obfuscated or unfamiliar secrets may pass. Innocent examples can be excluded. Source is untrusted text, including comments and documentation. No prompt or model is involved.

## Reuse and invalidation

The [worker service](../backend/src/repomind/ingestion.py) resolves once per job. Automatic attempts retain the pinned commit. A manual retry creates a new job that resolves the branch again. Use the previous pointer for this branch or the newest ready repository snapshot on first import of a branch. Compare against an empty manifest when there is no baseline.

The policy fingerprint includes the screening revision, file and source limits, depth, entry limit and operator exclusions. Bump its revision whenever filtering or derived file metadata changes. A mismatch forces a fresh screening pass. Reapply path and ignore checks before reuse. Look up previously accepted blob IDs only inside the same repository and matching policy. Missing blobs are read, checked against Git identity, screened and hashed with SHA-256. Same-scan duplicates share the accepted artifact. Recalculate language from the new path.

Each included path counts toward total bytes. Processed files count newly accepted unique blobs. Reused files count other accepted paths, including exact moves and duplicates. These measures exclude rejected bodies, tree reads, ignore checks and underlying pack delta bases. The manifest fingerprint hashes sorted path, Git ID, SHA-256 and size tuples plus sorted aggregate exclusion counts. A repeated repository, commit and policy yields the same snapshot with zero additional extraction.

The typed Invalidation records and the changes API distinguish additions, modifications, deletions, unchanged files and unambiguous one-to-one renames by matching digest. Ambiguous moves are separate additions and deletions. Paths absent from the new screened manifest are removed only from that version. Later consumers must invalidate both ends of moves and pin the repository and snapshot.

## Failure and recovery

Clients poll [job status](API_CONTRACTS.md). The normal states are queued, acquiring, scanning, processing, finalizing and completed. A cache hit skips scanning work. Total is unknown until enumeration. Counts describe visited leaf entries. A cancelled or failed job has no published snapshot. The previous branch pointer remains usable.

Every two seconds the relay reserves up to eight IDs for 12 seconds. If publication or broker storage fails they become eligible again. Workers renew a 45-second lease at checkpoints about five seconds apart. A stale attempt is closed as lease_expired and reclaimed within the retry budget. Network, provider, timeout and storage failures can enter retry_wait with exponential delay and jitter. Rate limits use a 60-second base delay. Invalid inputs, missing branches and policy limits terminate without automatic retry. An unavailable database can leave a lease for reconciliation. The latest epoch and repository lock fence delayed results. No connection remains open during acquisition.

## From snapshot to retrieval

A completed ingestion allows a separate [analysis](SYNTAX.md), then a [search index](RETRIEVAL.md). These commands do not reread Git. Status and retries remain stage-specific. The worker reuses the durable relay, generation order, role checks, active job exclusion, lease recovery and atomic publication. The [public retrieval fixture](EVALUATION.md) used the existing anonymous GitHub path. Its success does not remove the request limit.
