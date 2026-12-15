# Retrieval evaluation v1

[Phase 6 generated answers and investigations](AGENT_RESULTS.md) have separate cases, automated checks and a qualitative source review. The Phase 5 rankings below remain frozen.

On this corpus, exact vector search had the highest mean Recall@10 and MRR. Hybrid helped some error queries. Graph expansion recovered a few missing connections and displaced other relevant chunks. Treat these as results for three specific snapshots, with no implied answer-quality or production guarantee.

## Frozen design

The [development set](../evals/dev.json) has 12 questions including two absent cases. The [held-out set](../evals/held.json) has 84 distinct questions, 77 answerable and seven deliberately absent. The authoring assistant read fixture and public source and assigned path, line and grade before evaluation, independently of retrieved results. No second human reviewer or adjudication was involved. These judgments are incomplete, especially for documentation and alternate implementations. Development and held-out IDs and questions are separate, but the synthetic repositories are shared. No parameter selection used held-out outcomes. Reserve a new holdout before further tuning.

| Source | Commit | Held out | Answerable | Chunks |
| --- | --- | ---: | ---: | ---: |
| [Portal](../evals/portal.json), generated | edff97bdc670d6c37a7d342dee3f8311348d5954 | 52 | 48 | 53 |
| [Billing project](../infra/fixtures.py), generated | e09d289517913aaca9996ca8077f350b6bc7abb8 | 16 | 14 | 19 |
| [Pallets ItsDangerous](https://github.com/pallets/itsdangerous/tree/672971d66a2ef9f85151e53283113f33d642dabd), public GitHub | 672971d66a2ef9f85151e53283113f33d642dabd | 16 | 15 | 244 |

The [BSD-3-Clause license](https://github.com/pallets/itsdangerous/blob/672971d66a2ef9f85151e53283113f33d642dabd/LICENSE.txt) applies to ItsDangerous. The existing public reader retained 47 files and excluded three. The runner never checks out, executes, builds or redistributes the repository. Raw results store coordinates and rank diagnostics. All labeled paths were available. This single successful small import is limited evidence for GitHub acquisition. Billing has just 19 chunks, making top ten an easy cutoff. Portal dominates the macro means. The three snapshots are searched independently.

The [runner](../evals/runners/evaluate.py) used one enriched index per repository for all four modes, local MiniLM CPU embeddings, 50 candidates per branch, top ten, no filters, k=60, five graph seeds, 20 neighbors, graph weight 0.5, 24576 source bytes and no fallback. All 336 held-out requests completed without context truncation. Runs are sequential, in fixed mode order, with no cache flush or parallel load generator. Wall times include authentication, web proxy, database, encoder where applicable, network and JSON. They precede the lateral join refinement measured in [benchmarks](BENCHMARKS.md). Raw results retain stage durations. Rankings and budget settings were frozen across comparisons.

## Relevance and measures

[Scorer](../evals/runners/metrics.py) and [independent examples](../tests/test_metrics.py) define these rules.

- Each tuple is a repository-relative path, inclusive one-based line and grade. Grade 2 means primary evidence and 1 supporting evidence. Both count for binary relevance. Only the assigned commit is eligible. A correct file with no matching line earns no chunk credit.
- Traverse the returned top ten in order. An exact span can earn gain once. A fresh hit covering unused anchors earns the highest covered grade and consumes all those anchors. This is conservative when several anchors share a single chunk. Duplicate or overlapping hits on the same anchor consume ranks and earn zero additional gain. An unjudged query is skipped. Unlisted spans for a judged query receive zero.
- At cutoff K let H be the number of hits earning positive gain, and G the number of unique labeled anchors. Recall is H/G, precision H/K even for short lists and hit rate the indicator H > 0. File recall uses the first K distinct paths encountered within the ten results and counts matching gold files regardless of line. It is deliberately a different, looser measure.
- Reciprocal rank is 1 divided by the first positive rank, zero on a miss through rank ten. DCG at K sums (2^grade − 1)/log2(rank + 1). Divide by the ideal DCG from sorted gold grades. Average per query across the 77 answerable cases. Empty gold lists are excluded and scored separately by whether the actual list is empty.
- The runner verifies repository, snapshot, commit, file path, exact byte slice, SHA-256 and recomputed line endpoints against a separate file-content API read for every returned citation. Coordinate validity does not establish relevance. Latency percentiles use nearest rank over all 84 requests per mode, including absent questions.

## Held-out measurements on 2026-12-13

| Mode | R@1 | R@5 | R@10 | P@5 | P@10 | MRR@10 | nDCG@10 | Hit@10 | File R@10 | Empty on absent | Valid citations | p50 / p95 ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| BM25 | .416 | .550 | .584 | .143 | .077 | .537 | .527 | .636 | .688 | 5/7 | 500/500 | 47.3 / 93.0 |
| Vector | .606 | .823 | .918 | .208 | .119 | .794 | .801 | .935 | .942 | 0/7 | 840/840 | 57.3 / 108.3 |
| Hybrid | .519 | .760 | .851 | .192 | .109 | .687 | .703 | .870 | .909 | 0/7 | 840/840 | 58.2 / 126.5 |
| Hybrid with dependencies | .390 | .680 | .807 | .177 | .104 | .578 | .609 | .831 | .883 | 0/7 | 840/840 | 72.1 / 141.1 |

### Recall@10 by category and repository

| Slice | Answerable | BM25 | Vector | Hybrid | With dependencies |
| --- | ---: | ---: | ---: | ---: | ---: |
| Ambiguous | 4 | .667 | 1 | 1 | .875 |
| Authentication | 8 | .500 | .875 | .875 | .875 |
| Behavior | 9 | .444 | .889 | .778 | .667 |
| Class | 8 | 1 | 1 | 1 | 1 |
| Configuration | 6 | .333 | 1 | .667 | .500 |
| Cross-file | 14 | .595 | .905 | .750 | .762 |
| Description | 6 | .333 | 1 | 1 | .833 |
| Error | 7 | .714 | .714 | .857 | .857 |
| Identifier | 8 | 1 | 1 | 1 | 1 |
| Synonym | 7 | .143 | .857 | .714 | .714 |
| Portal | 48 | .510 | .941 | .844 | .774 |
| Billing | 14 | .750 | 1 | 1 | 1 |
| ItsDangerous | 15 | .667 | .767 | .733 | .733 |

### Metadata and failures

On ten answerable development questions, source-only vector search produced .800 Recall@5, .850 Recall@10 and .680 MRR. Enrichment yielded .800, 1.000 and .698. The sample supports testing enriched inputs further. No statistical significance or superiority over other encoders is established.

- Portal-28 asks about the lifetime of a signed-in account. Vector retrieved the policy constant within ten. BM25 ranked a UI member component first. RRF promoted login code and dropped the constant. A term match in both lists can outrank a strong single-branch candidate because rank fusion ignores score gaps.
- Portal-60 needs checkout and session verification. Graph expansion raised recall from .5 to 1. Portal-21 recovered session expiry only with expansion. Conversely, portal-24 lost the valid-login extension routine, and portal-55 lost one lockout evidence anchor. Graph proximity is an imperfect relevance signal. Compare a separately budgeted related-evidence panel on future development data.
- For the public compatibility query, vector ranked CHANGES.rst first and missed serializer.py line 287. For expired messages it chose docs/timed.rst over timed.py line 72. A general sentence encoder can find related prose without locating the implementation. Future tests should stratify documentation and executable declarations.
- Every dense mode returned candidates for all seven absent questions. There is no calibrated abstention threshold. Any future answer workflow needs an evidence sufficiency check and separate evaluation. Parameter changes require fresh unseen labels.

## Replay

Start the isolated semantic project described in [Testing](TESTING.md). Use host Python 3.12+ in the repository root. Prefer a new output directory for each comparison. The runner refuses an existing replay directory and keeps the reference data unchanged.

```powershell
python evals/runners/evaluate.py billing --replay-dir evals/results/billing-check
python evals/runners/evaluate.py portal --replay-dir evals/results/portal-check
```

Replay compares the commit, profile, index fingerprint, case identity, metrics, ordered positions, file and line coordinates, branch ranks, validity flags and recorded graph fields. It excludes floating-point scores and timings. The original v1 graph trace stored the seed position. Current responses also give the seed path and line. The comparator tolerates those additions only where the original lacked them. Changed seed positions or edge evidence still fail.

On 2026-12-14 the restored stack replayed billing with the refined pgvector lookup. All 64 held-out searches matched across four modes. A separate comparison also found identical scores on all 544 hits. The first comparison exposed the additional seed fields on 109 hits. The corrected comparator was checked against the same capture and a negative regression test. The new enriched index generated 19 vectors in 19 calls with 392.8 ms worker time and 1170.39 ms wall time. The local replay file is `evals/results/recovery-20261214/billing.json`, SHA-256 `711dd6a83234ba6273b8a1a2f4d41831aef8c7c8282b6deaf32a7e1b3adb07b2`. This ignored file includes separate development comparisons. The original reference set remains versioned.

### Refreshing the reference

The following commands replace the corresponding versioned measurements. Use a separate checkout to keep the originals. Only the pallets target requires GitHub. It checks the resolved commit and stops if main has moved. Anonymous acquisition may hit the request cap. Use the saved public results in that case.

```powershell
python evals/runners/evaluate.py report
python evals/runners/evaluate.py portal billing --max-queries 64
python evals/runners/evaluate.py pallets --max-queries 64
python evals/runners/evaluate.py report
python -m unittest discover -s tests -v
```

The first command rebuilds [the reference report](../backend/src/repomind/evaluation.json) offline from [Portal](../evals/phase5/portal.json), [billing](../evals/phase5/billing.json), [ItsDangerous](../evals/phase5/pallets.json) and the saved benchmark files. The last report incorporates new runs. Rebuild the API image to update the UI. The digest fingerprints the held-out definition. Runners enforce the isolated project and port, a per-source question budget (default 64, maximum 80), sequential execution, bounded job polling and HTTP timeouts. No backend endpoint accepts custom evaluation jobs or arbitrary files.
