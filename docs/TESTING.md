# Verification and evaluation

## Phase 0

Run from the repository root with Python 3.12 or newer. The scaffold tests use only the standard library. They verify the tracked design surface, required roots, local Markdown targets with case-sensitive paths, text hygiene and ordered phase gates. They cannot verify design correctness, external links, package resolution or service behavior.

```sh
python -m unittest discover -s tests -v
ruff check tests
ruff format --check tests
mypy --strict --python-version 3.12 tests
git diff --check
git diff --cached --check
```

Ruff 0.17.7 and mypy 2.4.1 are verification tools. For an isolated pip target on Windows, set PYTHONPATH to the target and invoke the executables from its bin directory. No installed application or frontend code is required.

## Planned verification layers

| Layer | Acceptance evidence |
| --- | --- |
| Python | Pytest service and property tests, Ruff lint/format and strict mypy. Use deterministic clocks and bounded fake adapters for failures |
| Integration | Disposable Linux PostgreSQL with pgvector, real Redis and worker. Exercise schema upgrades, role isolation, duplicate delivery, cancellation, lease expiry, atomic publication and crash recovery |
| Intelligence | Golden files for each grammar, Unicode offsets, aliases, cycles and unresolved imports. Compare incremental outputs to a clean build on the same commit |
| AI and safety | Scripted tool and model responses for budgets, retries, prompt injection and missing evidence. Keep real local-model evaluation separate from deterministic tests. Assert canaries absent at every outbound boundary |
| HTTP and MCP | Schema compatibility, invalid input, expired credentials, repository isolation, request limits, fallback behavior and review approval replay |
| Browser | TypeScript strict checks, lint, Vitest interactions and Playwright desktop/mobile journeys against real services. Verify keyboard navigation, focus, empty and offline states |
| Delivery | GitHub Actions with locked inputs, migrations, smoke tests and artifact capture. No external writes, paid services or imported repository execution in tests |

## Reproducible evaluation protocol

Version the dataset manifest, redistribution license, repository identity and commit, setup and mutation sequence, expected paths, symbols, spans, queries and review labels. Prefer small self-authored multi-language fixtures first. Maintain held-out queries separately from tuning data. Record annotation criteria, adjudication and unknowns. Never run the sample repository. Derive an immutable corpus digest from the fixture files and labels.

Each runner records RepoMind commit, dataset hash, model revision and dimensions, parser and tokenizer revisions, retrieval settings, seed, hardware, concurrency, cache state, warmup count, repeats, timing source, failures and raw per-case output. Exclude credentials and raw private source. Store generated artifacts outside version control. Publish only authorized sanitized data.

Run **keyword**, **vector**, **hybrid** and **dependency_hybrid** over identical snapshots, queries, filters, candidate budgets and K values. Record actual modes. Disable fallback during comparisons. A failed mode stays failed. Start with K of 1, 5 and 10. Deduplicate hits at the labeled unit before scoring. Separate file-level and symbol-level results. Freeze relevance labels before comparing.

| Measure | Definition |
| --- | --- |
| Recall@K | Unique relevant items in the first K divided by all labeled relevant items, averaged over answerable queries |
| Mean reciprocal rank | Mean of 1 divided by first relevant rank, zero for a miss. Declare the evaluated ranking cutoff |
| Citation correctness | Report resolvable citations and human-judged supporting citations separately, each divided by all emitted citations. Also report claims lacking support and appropriate abstentions |
| Retrieval latency | Monotonic query-to-ranked-results duration including query embedding and expansion. Record cold/warm p50 and p95 with sample size and timeout rate |
| Indexing throughput | Eligible files and MiB per wall second from job start to ready. Report queue wait, skip counts and per-stage cost separately |
| Incremental performance | Compare clean rebuild and incremental wall time on the same target commit. Include no-op, edit, rename and delete cases, reused artifact counts and output equivalence |
| Agent execution latency | Accepted run to terminal response, p50/p95 by task and provider. Include queue time, tool/model counts, cancellations and errors |
| Review precision | Match deduplicated findings one-to-one to adjudicated defects by category, location and cause. Compute TP/(TP+FP) only on exhaustively labeled cases, and disclose excluded cases |

Report unavailable denominators as unavailable, never as a fabricated zero. Record raw ranks, missing labels, variability and sample sizes before interpreting differences. No benchmark has been run in Phase 0.
