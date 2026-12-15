# Repository search and local embeddings

## Assistant consumer

The [Phase 6 workflow](ASSISTANT.md) pins one published index and reuses query vector fingerprint checks and ranked search. Initial vector retrieval follows the Phase 5 comparison. A separate bounded evidence gate applies to questions and investigations. See [answer and abstention results](AGENT_RESULTS.md).

The unit of retrieval is a Phase 4 chunk occurrence on one screened snapshot. [ADR 0009](decisions/0009-search.md) records why the initial implementation shares PostgreSQL and uses an optional CPU service. See [API](API_CONTRACTS.md), [schema](DATABASE_DESIGN.md), [operator commands](DEPLOYMENT.md), [quality](EVALUATION.md) and [measurements](BENCHMARKS.md).

## Publication

```mermaid
flowchart LR
  UI[Workspace] --> API[FastAPI]
  API --> J[(PostgreSQL job)]
  J --> R[Relay]
  R --> Q[Redis job UUID]
  Q --> W[Celery]
  S[(Screened snapshot and syntax run)] --> W
  W --> T[Terms and input fingerprints]
  T --> C[(Repository vector cache)]
  T -->|misses only| E[Private CPU ONNX]
  E --> P[Atomic publication]
  C --> P
  T --> P
  P --> I[(Index, documents, postings and vectors)]
  API -->|query| E
  API --> I
```

[Admission](../backend/src/repomind/browsing.py) pins the snapshot, analysis and preprocessing mode, checks membership and command identity, and allows one active job per repository across all stages. [Worker dispatch](../backend/src/repomind/ingestion.py) distinguishes source, parsing and indexing. Attempt claim is serialized. Progress and lease renewals use short transactions. Role, archive state and attempt identity are checked on re-entry. No database lock spans model inference. Cancellation or lost authorization fences the next write. Publication locks the job and repository and checks the lease again after inserts. A cancellation that loses the publication race sees a terminal state. A dead worker can leave uncommitted computation to repeat after lease expiry.

[Corpus assembly](../backend/src/repomind/indexing.py) sorts files by path and chunks by ordinal. It validates the SHA-256 of each original byte slice, joins the owning declaration and file node, and builds document lengths and postings. Lexical publishes without model calls. Source uses only the exact chunk. Enriched joins nonempty language, repository-relative path, qualified name (including parent when available), the first 256 documentation characters, then the full source, separated by newlines. The documentation prefix is a bounded duplicate hint. Syntax extraction and its fallback rules determine the searchable spans. No promise of coverage for every source byte.

The [provider contract](../backend/src/repomind/embeddings.py) uses a revision and a batch of vectors with token, window and invocation counts. Local is the sole deployed implementation. Test doubles have distinct revisions and cannot be selected over HTTP. Any remote implementation would need a new provider identity, data policy and explicit authorization. Current API and worker contact only the internal service.

The client limits the response to 1 MiB and checks the model revision, row count, component range, unit norm and integer counters. An invalid response fails the batch before publication. A failed query can return BM25 only with explicit consent. The workspace shows the requested mode, failure reason and effective result type. A status refresh retains the form while the same index is selected.

## Encoding and identity

The [fetcher](../backend/inference/model.py) pins the [model](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) to `1110a243fdf4706b3f48f1d95db1a4f5529b4d41` (Apache-2.0). Only the [quantized AVX2 ONNX](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/1110a243fdf4706b3f48f1d95db1a4f5529b4d41/onnx) and tokenizer JSON are fetched. The [locked CPU environment](../backend/inference/uv.lock) uses Python 3.12, ONNX Runtime 1.32.0, tokenizers 0.23.3 and NumPy 2.5.5. The tokenizer digest and pinned revision identify the files. Changing artifacts requires changing the profile and verification hashes together.

The [server](../backend/inference/server.py) verifies the files on startup, disables implicit tokenizer truncation and padding, and encodes actual WordPiece IDs. A byte ceiling alone cannot predict token count. Split every input into consecutive windows of at most 254 content IDs by default. Add CLS and SEP to each. Pool all non-padding hidden states including specials, sum across windows, then divide by the L2 norm. For nonzero vectors this equals normalizing the mean. Output must contain exactly 384 finite components with squared norm within 0.0001 of one. Reject over 64 windows explicitly. A long token can map to the vocabulary's unknown ID. Pooling preserves window coverage but loses cross-window attention.

Batch transport and tokenization amortize request overhead. ONNX batches up to four windows of **one** document. Dynamic int8 activation ranges can depend on batch companions. Keeping documents independent makes full and cached executions comparable. A one-window document costs one native call. The 244 real-world chunks included 44 split inputs, 337 windows and 253 native calls.

Cache identity is the repository plus a SHA-256 fingerprint over the exact assembled text and profile digest. The profile binds model, revision, tokenizer, weight variant, runtime, dimensions, window size, pooling, preprocessing version and distance. Changing a path affects enriched vectors even when syntax can be reused. A same-input rename in source mode may reuse. Different commits and paths still get separate occurrences. A new dimension requires a new typed storage migration. Historical indexes remain pinned. A mismatched model revision disables dense search of the old space. Rebuild from retained analysis or use BM25. No vector is reinterpreted under a new encoder.

Generated counts new distinct keys. Reused counts occurrences served without another new vector, including duplicates. Invalidated counts old distinct keys missing from this build relative to the latest index on the snapshot or its predecessor. Deleted keys remain available for history. Failed batch counts cover the rejected request, not unattempted inputs or work lost to a process kill. Progress counts covered occurrences. Index fingerprints bind positions through ordered document fields, input keys, configuration and postings. Benchmark equivalence separately checks stored vector values.

## Query execution

```mermaid
sequenceDiagram
  participant UI
  participant API
  participant DB as PostgreSQL
  participant CPU as Private encoder
  UI->>API: POST search with session and CSRF
  API->>DB: Authorize repository and pin published index
  DB-->>API: Snapshot and profile
  opt Dense branch
    API->>CPU: Screened query, pinned token limit
    CPU-->>API: Unit vector or bounded failure
  end
  API->>DB: Recheck session and access, bind repository
  API->>DB: Filter occurrences and read term counts or cosine top K
  opt Graph mode
    API->>DB: One hop on the pinned analysis
  end
  API->>DB: Read original bytes for final ranks
  API-->>UI: Checked evidence, diagnostics and effective mode
```

[Ranking](../backend/src/repomind/ranking.py) casefolds Unicode words, retaining dotted and slash-qualified identifiers and their components. Split underscores and ASCII camel/acronym boundaries. For example HTTPServer.get_id also matches server and id. Components over 128 characters are omitted. There is no arbitrary substring search or stemming. Source, path and extracted documentation each contribute once. Qualified names contribute three times. Repetition increases both frequency and document length. This is a weighted single field, distinct from BM25F.

For each distinct query term, let N be the index's document count, df the posting length, f its frequency in the document, L its weighted length and A the corpus mean. Sum positive-IDF BM25 terms with k1 = 1.2 and b = 0.75.

```text
IDF(t) = ln(1 + (N - df + 0.5) / (df + 0.5))
BM25(d,q) = sum_t IDF(t) * f * (k1 + 1) / (f + k1 * (1 - b + b * L/A))
cosine(q,d) = 1 - (d <=> q)
RRF(d) = sum over lists containing d of weight / (k + one_based_rank(d))
```

[Retrieval](../backend/src/repomind/retrieval.py) uses a PostgreSQL inverted map keyed by index and term. Missing terms score nothing. Filters restrict candidates, while df and mean length stay fixed for the entire authorized index. Exact cosine uses a keyed lateral lookup for each eligible occurrence, orders by pgvector distance then position and applies the limit. This preserves filtered top K. Complexity includes loading O(D) authorized occurrence metadata and up to O(D × 384) vector arithmetic, plus posting visits and sorting. A global ANN shortlist could exhaust its candidates on unrelated rows. See [pgvector filtering](https://github.com/pgvector/pgvector#filtering). Evaluate HNSW build memory, size, write cost, filtered recall and tail latency against these scans before adoption. IVFFlat would add training and probe tuning for small, changing partitions.

The test filter is a path heuristic. It recognizes directory components named `test`, `tests` or `__tests__`, filenames starting with `test_`, and stems ending with `_test`, `.test` or `.spec`, ignoring case. Other naming conventions may pass through. [Regression cases](../backend/tests/test_search.py) restrict all four modes to the Portal tests directory and check that excluding tests produces no hits.

BM25 depends on corpus frequencies and query length. Cosine is bounded and signed. Adding them directly would let a changing lexical scale dominate. RRF uses equal branch weights with k = 60 and one contribution per occurrence per list. Position breaks ties. Rank scores convey no probability. Empty lexical results remain empty in keyword mode. Nearest neighbors can be irrelevant even at rank one.

Graph mode starts with the top five fused occurrences. For each seed, read at most the configured budget of resolved inbound and outbound edges in resolution and ordinal order. Use the pinned file and declaration nodes. Skip self-links and unrelated containment. Prefer a named target or the chunk covering incoming evidence, otherwise the first eligible representative. Adjacent chunks must share file and owner. Only already-filtered occurrences can enter the extra list. First reason wins. One hop and deduplication bound cycles. Resolution describes the edge, while representative choice is a heuristic. The ordered list contributes weight 0.5 in a second fusion alongside the original ranks. A neighbor need not reach the final cutoff. The [measured comparison](EVALUATION.md) shows both gains and displacements.

The response rechecks each source digest and stops before the next whole excerpt would exceed the context or serialized response allowance. Links include snapshot, file and one-based line. A shared link confers no access. Search returns no vector array.

## Operator limits

Set these Compose variables before rebuilding services. Limits apply in the shared execution path. Raising them needs new memory and timing measurements.

| Setting | Default | Range or effect |
| --- | ---: | --- |
| RM_EMBED_BATCH | 8 | 1–32 inputs per request |
| RM_EMBED_TOKENS | 256 | 32–256 including specials |
| RM_EMBED_TIMEOUT | 12 | 1–25 seconds per socket operation |
| RM_INFERENCE_CONCURRENCY | 1 | 1–2 active requests sharing one CPU session |
| RM_SEARCH_SECONDS | 165 | 5–600, capped by ingestion attempt limit |
| RM_SEARCH_CHUNKS | 5000 | 1–10000 plus 60000 terms and 240000 posting pairs |
| RM_SEARCH_QUERY | 2000 | 1–2000 characters, max 128 distinct lexical terms |
| RM_SEARCH_CANDIDATES | 50 | 1–150 per branch |
| RM_SEARCH_RRF | 60 | 1–200 |
| RM_SEARCH_NEIGHBORS | 20 | 0–80, also capped by graph and candidate limits |
| RM_SEARCH_CONTEXT | 24576 | 1024–65536 UTF-8 bytes, also subject to RM_RESPONSE_BYTES |

Each encoded input is limited to 16384 UTF-8 bytes. The server bounds request bodies at 600000 bytes. A request timeout does not preempt native code already running. The default one slot can delay interactive queries during builds. The service runs without public ports or remote model code. See [security](SECURITY.md) for residual risks.
