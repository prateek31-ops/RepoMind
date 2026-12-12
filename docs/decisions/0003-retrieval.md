# 0003 · Retrieval and evidence

Accepted for design on 2026-12-12.

Identifiers favor lexical matching while natural-language descriptions can benefit from embeddings. Store posting counts and lengths in PostgreSQL for explicit BM25 scoring and use pgvector for cosine similarity. Fuse ranks with [reciprocal rank fusion](https://www.elastic.co/docs/reference/elasticsearch/rest-apis/reciprocal-rank-fusion) because the raw score scales differ.

Start with exact filtered vector scans. Approximate indexes and an external search or graph service add operational cost and can affect filtered recall. Consider them after reproducible measurements. Use a bounded graph expansion as a separate experimental mode so its contribution is measurable.

Embedding space, tokenization and rank settings are versioned. A rank is not a confidence probability. Store the source span and evidence path behind each result. See [evaluation](../TESTING.md).
