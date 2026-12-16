# 07 · Rank four ways

**Prerequisites** — Module 06, logarithms, vectors and sorting.

## Concepts and implementation

Read [ranking.py](../../backend/src/repomind/ranking.py). `terms` combines code, path, doc text and repeated symbol terms. `bm25` rewards rare words, saturates repeated terms and adjusts for length with k1=1.2 and b=0.75. This helps names such as `TimestampSigner`. [indexing.build_index](../../backend/src/repomind/indexing.py) can also persist 384-dimensional local MiniLM vectors. Exact cosine retrieval in PostgreSQL avoids another datastore and approximate-index tuning at this size. Scan cost grows with eligible rows.

Trace `lexical`, `dense`, `expand` and `retrieve` in [retrieval.py](../../backend/src/repomind/retrieval.py). Reciprocal rank fusion adds weight/(60 + rank) once per document per list. Ordering removes dependence on unrelated score scales but loses score margins. A graph neighbor can displace a more relevant hit. [Evaluation](../EVALUATION.md) shows this tradeoff.

## Practice

Fuse two equally weighted lists [A,B] and [B,C]. Then remove the lexical list and ask why an absent concept might still return a vector neighbor.

**Ready to move on when** — B wins with 1/62 + 1/61. Explain why this value is not a probability and why the evaluation excludes absent questions from recall.

[Official reference · pgvector exact search](https://github.com/pgvector/pgvector) · [Roadmap](00-LEARNING-ROADMAP.md) · [Next module](08-RAG-LANGGRAPH-AND-LOCAL-INFERENCE.md)
