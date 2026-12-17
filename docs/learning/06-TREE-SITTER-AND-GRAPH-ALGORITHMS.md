# 06 · From syntax trees to dependencies

**Prerequisites** — Module 05, directed graphs, stacks and queues.

**Goal** — Separate reusable syntax from snapshot-specific edges. Watch [CS50 AI · Search](https://cs50.harvard.edu/ai/weeks/0/) for background, then trace this project from memory.

```text
screened bytes → syntax tree → declarations and chunks → resolved graph → BFS
```

## Concepts and implementation

Follow [analysis.analyze](../../backend/src/repomind/analysis.py) into the [parser pool](../../backend/src/repomind/parser_pool.py) and [syntax extraction](../../backend/src/repomind/syntax.py). Tree-sitter parses language structure without importing modules. A constrained child bounds native parsing. Syntax errors or unsupported languages can leave incomplete evidence. A byte offset in UTF-8 is not a display column.

[dependencies.resolve](../../backend/src/repomind/dependencies.py) projects imports in the current path context. Cached syntax may be reusable even when a target disappeared. `components` runs iterative Kosaraju. Finish vertices on the forward graph, then visit the transpose in reverse finish order. Multi-node components and self-loops receive cycle labels. Work is O(V + E) over the selected graph.

[intelligence.traverse](../../backend/src/repomind/intelligence.py) can follow dependencies or consumers. Breadth-first discovery gives shortest hop paths within the budget. A bounded search can miss a path. See [syntax limits](../SYNTAX.md).

## Interview check

**Which edges survive deletion of an imported module?** The import statement can survive in cached syntax. Resolution against the new manifest must reflect the missing target.

## Practice

Draw A → B, B → C, C → B, D → A. Label the cycle and give the inbound path from C to D. Now delete B without editing A.

**Ready to move on when** — Identify the B/C component, reconstruct C ← B ← A ← D and explain why reusing A's old resolved edge would be incorrect.

[Official reference · Tree-sitter parsing](https://tree-sitter.github.io/tree-sitter/using-parsers/2-basic-parsing.html) · [Roadmap](00-LEARNING-ROADMAP.md) · [Next module](07-EMBEDDINGS-BM25-PGVECTOR-AND-RRF.md)
