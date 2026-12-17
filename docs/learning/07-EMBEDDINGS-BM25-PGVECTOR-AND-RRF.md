# 07 · Rank four ways

**Prerequisites** — Module 06, logarithms, vectors and sorting.

**Goal** — Reconstruct a vector and explain a fused ranking. Watch [3Blue1Brown · Transformers and embeddings](https://www.3blue1brown.com/lessons/gpt) for background, then trace this project from memory.

```text
text → token windows → ONNX hidden states → masked sum → unit vector → cosine ranks
```

## Concepts and implementation

An embedding places text at a point in a learned coordinate system. Nearby directions suggest similar meanings. Read [Encoder.encode](../../backend/inference/server.py) with a two-sentence example. Token IDs select model inputs. Each window reserves two places for boundary tokens. ONNX Runtime executes the quantized MiniLM graph on CPU. The attention mask excludes padding from pooling. The service sums hidden states across windows and divides by the vector length. It groups windows from one input at a time because dynamic quantization can otherwise change a document’s vector when its batch neighbors change.

For two unit vectors, the dot product is cosine similarity. The closer it is to one, the smaller the cosine distance used for ranking. Verify this by comparing (1, 0) to (0.8, 0.6) and (0, 1). Expect distances 0.2 and 1. The toy vectors illustrate the arithmetic. A real search also needs the same model profile and repository scope.

Read [ranking.py](../../backend/src/repomind/ranking.py). `terms` combines code, path, doc text and repeated symbol terms. `bm25` rewards rare words, saturates repeated terms and adjusts for length with k1=1.2 and b=0.75. This helps names such as `TimestampSigner`. [indexing.build_index](../../backend/src/repomind/indexing.py) can also persist 384-dimensional local MiniLM vectors. Exact cosine retrieval in PostgreSQL avoids another datastore and approximate-index tuning at this size. Scan cost grows with eligible rows.

Trace `lexical`, `dense`, `expand` and `retrieve` in [retrieval.py](../../backend/src/repomind/retrieval.py). Reciprocal rank fusion adds weight/(60 + rank) once per document per list. Ordering removes dependence on unrelated score scales but loses score margins. A graph neighbor can displace a more relevant hit. [Evaluation](../EVALUATION.md) shows this tradeoff.

## Interview check

**Why normalize after masking?** Padding would distort the direction. Normalizing a nonzero sum gives the same direction as normalizing the corresponding mean.

## Practice

Fuse two equally weighted lists [A,B] and [B,C]. Then remove the lexical list and ask why an absent concept might still return a vector neighbor.

**Ready to move on when** — B wins with 1/62 + 1/61. Explain why this value is not a probability and why the evaluation excludes absent questions from recall.

[Official reference · pgvector exact search](https://github.com/pgvector/pgvector) · [Roadmap](00-LEARNING-ROADMAP.md) · [Next module](08-RAG-LANGGRAPH-AND-LOCAL-INFERENCE.md)
