# Ingestion benchmark

## Reproduction

Run [the isolated verification setup](TESTING.md) through the browser tests. Keep its PowerShell variables and services running. From the root run the following command. It creates synthetic test accounts and repository rows. Reserve this stack for testing.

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
