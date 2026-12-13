# Local benchmarks

## Phase 4 syntax and dependency analysis · 2026-12-13

Follow [the isolated setup](TESTING.md) in a dedicated PowerShell session with the Phase 4 variables. From the root, while the project is running, use the following command to write a fresh report. Change the output filename to keep the [recorded measurements](../evals/phase4.json).

```powershell
python evals/runners/syntax_bench.py --trials 2 --output evals/phase4.json
```

[Dataset generator](../infra/fixtures.py) and [runner with ground truth](../evals/runners/syntax_bench.py) are deterministic for a given size. Atlas20 and Atlas200 contain 20 or 200 Python rate modules and the same number of JS, TS, JSX and TSX views combined. In each family a module imports one named declaration from its successor, wrapping around. Each graph therefore has two file cycles. The separate billing fixture exercises cross-file aliases, barrel exports, malformed input and missing targets. No benchmark requests GitHub.

Each trial uses independent users and repositories. One analyzes base, then main with a trailing newline added to 10% of files. The other analyzes the identical main commit from scratch. The first repository cannot supply units to the second. The runner requires identical commits and semantic hashes, exact parser invocation counts, all manifest files and the expected directed file pairs. Test order is fixed. OS and service caches can be warm. These are small generated files with predictable topology. A newline change exercises byte invalidation with unchanged dependency topology. The integration suite separately changes exports and removes and renames targets.

Worker duration spans the persisted attempt through completion before final commit. Wall time includes API submission, relay and polling every 250 ms. Neither includes source acquisition. Throughput divides newly parsed files by the extraction stage including process startup, reuse checks and hashing. Graph latency is the median of five authenticated depth-five outgoing import walks through the local proxy. Each reached six vertices. Storage sums pg_column_size of the six new tables for the repository and subtracts the base total for incremental runs. It excludes source rows, indexes, page overhead, TOAST overhead and WAL. Values describe logical row space, not physical disk growth.

| Files | Trial | Mode | Worker ms | Wall ms | Parsed / reused | Parsed per extraction s | Graph ms | Added row bytes | Worker MiB after |
| ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 40 | 1 | Full | 736.28 | 2254.88 | 40 / 0 | 129.84 | 40.03 | 182680 | 146.59 |
| 40 | 1 | Incremental | 780.99 | 2296.82 | 4 / 36 | 11.23 | 48.18 | 111262 | 147.23 |
| 40 | 2 | Full | 909.30 | 2283.08 | 40 / 0 | 140.55 | 43.70 | 182680 | 170.58 |
| 40 | 2 | Incremental | 616.06 | 2507.75 | 4 / 36 | 14.67 | 39.91 | 111262 | 148.27 |
| 400 | 1 | Full | 4132.01 | 6154.81 | 400 / 0 | 544.25 | 180.68 | 1827782 | 178.32 |
| 400 | 1 | Incremental | 3446.79 | 4306.10 | 40 / 360 | 110.38 | 302.94 | 1109924 | 177.25 |
| 400 | 2 | Full | 4151.81 | 6210.86 | 400 / 0 | 587.58 | 343.14 | 1827782 | 178.69 |
| 400 | 2 | Incremental | 4079.58 | 4857.31 | 40 / 360 | 54.45 | 328.21 | 1109924 | 177.43 |

The median across twenty target graph requests per dataset was 43.00 ms at 40 files and 305.85 ms at 400 files. Every comparison matched. At 40 files the result had 100 symbols, 120 chunks, 140 nodes and 280 relationship records. At 400 it had 1,000 symbols, 1,200 chunks, 1,400 nodes and 2,800 relationships. Exact file imports matched 40/40 or 400/400 in each run with zero extra exact pairs. This measures controlled imports only. Calls such as String remain unresolved and name bindings can be heuristic. See the raw report for every graph sample, commit, fingerprint, base, stage timing and resolution count.

Mean worker times were 822.79 vs 698.53 ms and 4141.91 vs 3763.19 ms for full vs incremental respectively. Reusing 90% of units did not eliminate graph rebuilds. Publication alone took 2.71–3.24 seconds at 400 files. One small incremental attempt was slower than full, and both small end-to-end comparisons were slower. With two trials no general speedup follows. Worker cgroup memory.current was sampled after each measurement. Lifetime memory.peak reached 210.48 MiB for the first size and 264.95 MiB overall under the unchanged 320 MiB limit. These peaks include earlier worker activity, not isolated per-trial maxima.

Initial large trials hit the two-second SQL timeout on joined node and import pages. Membership lookup now uses a statement-level subquery, vertex labels load for the selected page, and the imports endpoint pages edges before looking up paths. The timeout was kept. Only complete reruns of both sizes are in the report. Follow up with representative real repositories, more independent trials and sparse as well as high-fan-out graphs before release.

## Phase 3 ingestion benchmark

## Reproduction

For this historical ingestion runner use [the isolated verification setup](TESTING.md) with COMPOSE_PROJECT_NAME=repomind-p3, RM_WEB_PORT=15173, RM_API_PORT=18003 and WEB_URL=http://127.0.0.1:15173. Keep those settings for shutdown, explicitly targeting repomind-p3. From the root run the following command. It creates synthetic test accounts and repository rows. Reserve this stack for testing.

```powershell
python evals/runners/ingestion.py --trials 2 --output evals/phase3.json
```

See [the raw local results](../evals/phase3.json), [runner](../evals/runners/ingestion.py) and [fixture generator](../infra/fixtures.py). Workloads are self-authored, contain no third-party source and require no network access to GitHub. The generator uses fixed paths, timestamps and bytes. Each size has a base and main revision. Each main revision appends one line to 5% of the Python files. Two more files exercise environment and build exclusions.

Each trial registers two independent users. One ingests base then main on a single repository. The second ingests main with no prior snapshot. The runner requires matching manifest checksums and validates processed counts. The trial order is fixed, incremental before cold-repository full. Filesystem, database and Docker caches can be warm. A full trial has no reusable database content from the other user.

## Measurements on 2026-12-13

Windows, AMD Ryzen 5 4600H, approximately 8 GB host RAM, Docker Desktop Linux VM with 12 logical CPUs and 3.76 GiB RAM. One non-root Python 3.12 Celery slot, one CPU and 320 MiB container limits. The local Git stores are read-only Windows bind mounts. PostgreSQL 17, Redis and Vite run in the test Compose project.

Worker time measures persisted attempt start through completion, including resolution, scanning, screening, reuse and publication work up to the final commit. End-to-end time includes submission, relay delay, polling at 250 ms and reading the published snapshot. Persist time covers preparation and SQL writes of the immutable rows before the pointer switch and commit. See the JSON for individual stages, base runs, checksums and commit IDs. Durations are milliseconds.

| Dataset | Trial | Mode | Worker | End to end | Persist | Discovered | Included | Excluded | Processed | Reused | New bytes |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| small | 1 | full | 2695.89 | 3945.07 | 467.78 | 102 | 100 | 2 | 100 | 0 | 202745 |
| small | 1 | incremental | 753.58 | 2743.92 | 300.95 | 102 | 100 | 2 | 5 | 95 | 10185 |
| small | 2 | full | 3019.87 | 3744.15 | 448.71 | 102 | 100 | 2 | 100 | 0 | 202745 |
| small | 2 | incremental | 1093.17 | 2285.33 | 490.75 | 102 | 100 | 2 | 5 | 95 | 10185 |
| medium | 1 | full | 19659.29 | 21636.78 | 2122.33 | 1002 | 1000 | 2 | 1000 | 0 | 2028440 |
| medium | 1 | incremental | 2179.42 | 2356.17 | 1243.75 | 1002 | 1000 | 2 | 50 | 950 | 101890 |
| medium | 2 | full | 17622.24 | 18026.91 | 1902.26 | 1002 | 1000 | 2 | 1000 | 0 | 2028440 |
| medium | 2 | incremental | 3399.72 | 4453.47 | 1738.81 | 1002 | 1000 | 2 | 50 | 950 | 101890 |

Discovered counts leaf entries, including skips. The acquisition budget also counts tree nodes. Worker means were 2857.88 ms full and 923.38 ms incremental on the small set, then 18640.76 ms full and 2789.57 ms incremental on the medium set. The matching full and incremental manifests describe 202745 and 2028440 logical bytes respectively. Incremental runs accepted 10185 and 101890 new bytes, counting unique new sanitized blobs. Initial and revised snapshots share all remaining unchanged bytes inside their repository. Full manifest rows and comparison records are stored for every new commit.

The worker cgroup memory.current samples after each trial pair were 144.75, 148.57, 173.32, 174.29 MiB in table order. These include child processes and page cache. Sampling after a trial cannot establish peak usage. Logical content byte counts exclude PostgreSQL indexes, row overhead, compression and WAL. The runner records the final stats call in end-to-end time. Stage sums can differ from worker time due to claim, transaction and status overhead.

The final QA worker cgroup recorded a lifetime peak of 261.86 MiB against 320 MiB. This includes other tests and health checks. After testing, the entire QA source_content relation held 14724 rows, 28.20 MiB of logical bytes and 4.95 MiB by pg_total_relation_size including indexes. That aggregate includes repeated earlier trials and highly compressible fixtures. It excludes other tables and cannot predict full database size.

These four paired observations showed lower worker duration for the incremental fixture. They do not establish a general speedup. Filesystem latency, file size, host load, cache state, provider rate limits, branch history and policy changes can all affect reuse or runtime. The separate public GitHub smoke is a functional check only.
