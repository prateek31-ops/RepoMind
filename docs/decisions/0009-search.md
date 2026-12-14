# 0009 · Shared local encoder and filtered exact retrieval

Accepted for Phase 5 on 2026-12-13. Implements [0003](0003-retrieval.md). [Retrieval](../RETRIEVAL.md), [measurements](../BENCHMARKS.md) and [evaluation](../EVALUATION.md) give the implementation and evidence.

## Model and runtime

The tested machine has roughly 8 GB of RAM, with Docker sharing a 3.8 GiB Linux VM. Prefer one optional CPU session, safe verified weights, no dynamic model code and independent lexical operation. Compare candidates on deployment cost and retrieval fit.

| Candidate | CPU artifact | Dimensions | Input | Evidence and tradeoff |
| --- | ---: | ---: | ---: | --- |
| [all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) | 23,046,789 bytes AVX2 quint8 plus 466,247 tokenizer | 384 | 256 tokens per window | Apache-2.0, general sentence similarity, verified here with usage and relevance results |
| [jina-embeddings-v2-base-code](https://huggingface.co/jinaai/jina-embeddings-v2-base-code) | 161,895,621 bytes quantized ONNX candidate | 768 | up to 8192 tokens | Apache-2.0, code training and longer context, larger downloads and double vector payload |

Only MiniLM was downloaded and run. A code-oriented alternative is plausible for implementation queries but the public slice has only 15 answerable questions. The evidence cannot establish an improvement that justifies the second artifact, native memory and migration cost. Measure it against exact search and new judgments before changing spaces. No GPU stack, PyTorch, remote custom code, generative model or neural reranker is required. [ONNX Runtime CPU](https://pypi.org/project/onnxruntime/1.32.0/), [tokenizers](https://pypi.org/project/tokenizers/0.23.3/) and [NumPy](https://pypi.org/project/numpy/2.5.5/) resolved as pinned Linux Python 3.12 wheels in a separate image. The measured latency and memory fit the test machine. There was no runtime speed comparison with PyTorch.

## Index and retrieval

Retain PostgreSQL for scoped postings, exact vector distance and graph projection. Avoid a second service carrying repository data and authorization state. RLS and composite keys bind each occurrence. Cache vectors only by repository and complete profile/input. The cost is rebuilding occurrences and postings on every run. Separate blob identity from document identity so repeated content never merges independent citations.

An exact scan is an auditable oracle at these sizes. A parameterized lookup addressed repeated inner scans without introducing approximate recall loss. Consider HNSW only after filtered comparisons justify its memory, build and maintenance overhead. Defer IVFFlat until partitions justify training. Use explicit BM25 and equal-weight RRF. Graph expansion is an experimental, separately measured mode. Keep the four results visible even when the simpler vector method wins.

## Operations and evidence

The optional process adds an internal trust boundary and contention between queries and jobs. Keep default concurrency one and label degradation. A repository can publish lexical indexes without inference. The test-only provider cannot be enabled by a runtime setting. Versioned files suit a small, reviewable reference experiment. Keep one digest and report built into the API. A per-tenant evaluation service would require its own grants, retention and resource scheduling. That is outside this phase.
