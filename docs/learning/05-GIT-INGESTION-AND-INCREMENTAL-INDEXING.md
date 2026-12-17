# 05 · Reuse without carrying stale data

**Prerequisites** — Module 04 and Git commits, trees and blobs.

**Goal** — Predict reuse after a path change. Watch [MIT · Version Control (Git)](https://missing.csail.mit.edu/2020/version-control/) for background, then trace this project from memory.

```text
tree entry → path screening → verified blob → manifest → derived artifacts
```

## Concepts and implementation

Follow `acquire` in [ingestion.py](../../backend/src/repomind/ingestion.py) into `GitHub.resolve` or [LocalGit](../../backend/src/repomind/localgit.py). Resolution pins a commit for subsequent work. The reader walks objects without checking out or running the project. [manifest.build](../../backend/src/repomind/manifest.py) applies path and content policy, checks Git identity and reuses accepted blobs within a repository and policy. Follow `policy` and `changes` for invalidation and change classification.

A blob can be identical after a rename. Its new path still needs screening and can imply a different language. [analysis.identity](../../backend/src/repomind/analysis.py) includes digest, language and extraction revision. [indexing.corpus](../../backend/src/repomind/indexing.py) derives embedding keys from profile and model input. A valid syntax cache hit does not settle whether a vector can be reused.

Bounded readers and fresh manifest construction trade some work for reproducible comparisons. See [ingestion](../INGESTION.md) for exclusions and the limits of the custom Git reader.

## Interview check

**Does equal content imply an equal embedding?** A path can change the input text. Compare the actual input fingerprint and model profile before counting a hit.

## Practice

Predict reuse for a rename, a content edit, a parser revision and a model change. Compare the two medium trials in [phase3.json](../../evals/phase3.json), including the manifest fields.

**Ready to move on when** — Explain why 950 reused files still leave work to do and identify which cache must miss when screening policy changes.

[Official reference · Git object hashing](https://git-scm.com/docs/git-hash-object) · [Roadmap](00-LEARNING-ROADMAP.md) · [Next module](06-TREE-SITTER-AND-GRAPH-ALGORITHMS.md)
