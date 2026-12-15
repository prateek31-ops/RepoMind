# Local benchmarks

## Phase 6 assistant

See [the measured comparison](AGENT_RESULTS.md) for context usage, CPU decoding, cold and warm memory observations, per-tool and end-to-end latency and interruption recovery. See [the replay commands](TESTING.md).

## Phase 5 search · 2026-12-13

All runs used the local quantized CPU model and exact pgvector, with one user at a time per runner, Docker Desktop on the Windows development host, the existing worker and database limits and the default [search settings](RETRIEVAL.md). The [quality study](EVALUATION.md) is separate. No ANN timings are implied.

### Reproduction

Start the isolated semantic stack from [Testing](TESTING.md). Finish building services first. Do not replace containers during runs. These commands write new files in the ignored local directory. Use a fresh output path for each new experiment. The optional fault experiment kills only the isolated worker and stops and restores isolated inference. Run it on an otherwise idle, disposable QA project with no valuable pending work.

```powershell
python evals/runners/search_bench.py --trials 2 --output .local/whitespace.json
python evals/runners/search_bench.py --trials 2 --branch edited --output .local/edits.json
python evals/runners/recovery.py --interrupt-isolated-worker --output .local/recovery.json
```

[Runner](../evals/runners/search_bench.py) allows one to four trials and optional --resume to continue a partially written file from the same workload. Each trial processes base and target in one fresh repository and the same target independently in another. Every stage uses the authenticated API. It checks target commit, canonical document/posting fingerprint and MD5 over ordered PostgreSQL float-vector text for equality. MD5 here is a comparison checksum only. Every completed pair matched exactly on this host (eight comparisons). Identical floats are not assumed across different processor architectures. The report records worker time from attempt timestamps, wall time through polling, per-stage timings, actual native calls, execution plans, storage payloads and cgroup memory. Wall times include relay and worker scheduling. Inference throughput is newly generated inputs divided by embedding-stage seconds including transport and progress. Ingestion and syntax are prerequisites, timed separately in older studies.

### Changed bodies

[Raw code-edit trials](../evals/phase5-edits.json) change arithmetic in 10% of files, affecting one chunk per changed file. Atlas consists of linked Python and JS/TS-family modules. Each full target generated one vector per chunk. Counts in the last column apply to incremental builds and calls are actual ONNX invocations.

| Files / chunks | Trial | Full worker / wall ms | Incremental worker / wall ms | Full inputs/s | Generated / reused / invalidated / calls |
| --- | ---: | ---: | ---: | ---: | ---: |
| 40 / 120 | 1 | 1690 / 2878 | 285 / 1715 | 89.19 | 4 / 116 / 4 / 4 |
| 40 / 120 | 2 | 1669 / 2376 | 276 / 1727 | 86.71 | 4 / 116 / 4 / 4 |
| 400 / 1200 | 1 | 16929 / 18820 | 1960 / 2818 | 81.65 | 40 / 1160 / 40 / 40 |
| 400 / 1200 | 2 | 17196 / 18231 | 2089 / 2849 | 80.02 | 40 / 1160 / 40 / 40 |

The larger update reused 96.7% of inputs, but corpus assembly still took 429–432 ms and publication 999–1072 ms. An initial sandbox-created fixture directory was unreadable by Docker. The synthetic fixtures were regenerated as the host operator. A proxy rebuild interrupted polling before the last trial completed. That trial was restarted from scratch. Some browser work overlapped it. These are local measurements with scheduling noise.

### Unchanged assembled inputs

The [earlier whitespace trials](../evals/phase5-benchmark.json) add only a trailing newline to 10% of files. No chunk input changed. Both sizes reused every occurrence with zero native calls (full 120 and 1200 respectively). Small full worker times were 1570 and 1787 ms versus 214 and 348 ms incremental. Large full times were 16808 and 16350 ms versus 1317 and 2187 ms. One large incremental wall sample reached 26660 ms despite 2187 ms of worker time. The capture does not isolate the cause of this delay. Preserve that outlier when considering user-visible latency.

### Storage and planner

For the edited targets, sums of pg_column_size for referenced vector values were 185280 and 1852800 bytes (1544 per occurrence), postings 32693 and 241742 bytes and shared document rows 45208 and 453768 bytes. These exclude relation indexes, free space, WAL and historical runs. Reused vectors referenced from another index are counted in its logical payload without allocating another cached row.

The original role-scoped EXPLAIN ANALYZE used a nested loop over the filtered documents and embeddings followed by a top-50 sort. At 1200 occurrences some plans visited an average 600 vector rows per inner scan and took 205–227 ms. One plan took 7.1 ms. The refined lateral lookup limits each full composite-key match to one vector before exact cosine sorting. The 1200-document edited target plans took 7.66–16.40 ms and the 120-document plans 1.45–2.86 ms. The probe uses a fixed unit vector and a profile subquery under the application role. This is a plan comparison across related workloads, not a controlled causal speedup. No HNSW or IVFFlat construction was justified.

### Query timing and memory

Each measurement issues eight distinct identifiers and descriptions per mode through the proxy, with no query result cache. Below are nearest-rank p50 / p95 wall milliseconds over 32 searches per cell from full and incremental edited targets. Stage medians pool both sizes, 64 searches per mode. Retrieval includes occurrence loading, SQL and lexical scoring. Evidence includes authorized source reads and digest checks. The wall clock includes authentication and transport. Stage medians do not sum to total latency.

| Mode | 120 chunks | 1200 chunks | Query encode | Retrieval | Fusion | Expansion | Evidence |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| BM25 | 39.0 / 69.9 | 78.0 / 212.7 | 0 | 14.68 | .01 | 0 | 5.41 |
| Vector | 50.8 / 76.8 | 101.7 / 239.4 | 6.38 | 19.38 | .03 | 0 | 6.48 |
| Hybrid | 51.3 / 80.6 | 98.5 / 211.2 | 6.12 | 21.68 | .06 | 0 | 6.20 |
| With dependencies | 66.8 / 116.1 | 141.3 / 463.1 | 6.74 | 27.50 | .13 | 20.78 | 6.62 |

Model load measured 1764 ms initially and 1294 ms after restart, including native imports, hash checks and session creation. [Recovery capture](../evals/phase5-recovery.json) separates startup from a first post-restart vector search of 85.0 ms (7.27 ms query encoding). The next five warm searches took 70.48, 70.39, 66.65, 70.64 and 328.55 ms. PostgreSQL and OS caches were not purged. The slow warm request spent 286.8 ms in retrieval before the lateral refinement. The recovery trial confirmed lease_expired then completed in 65.59 seconds after worker interruption. A subsequent encoder outage produced HTTP 409, explicit keyword fallback and a rejected eight-input batch. The earlier index stayed available.

Cgroup lifetime peaks sampled across both campaigns reached 191.63 MiB for inference, 288.46 MiB for the worker and 297.41 MiB for PostgreSQL. Peaks need not coincide and include other activity in each container. Existing memory limits were unchanged. The default concurrency was one. Maximum settings, simultaneous builds and multi-user saturation have not been validated. The public ItsDangerous run indexed 244 chunks in 24.43 s worker time (27.61 s wall). Its 22.18 s embedding stage yielded approximately 11 inputs/s. More and longer token windows make the small synthetic input rate a poor predictor of real code throughput.

## Phase 4 syntax and dependency analysis · 2026-12-13

Follow [the isolated setup](TESTING.md) in a dedicated PowerShell session with the earlier Phase 4 variables (project repomind-p4, web 15174 and API 18004). From the root, while the project is running, use the following command to write a fresh report. Change the output filename to keep the [recorded measurements](../evals/phase4.json).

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
