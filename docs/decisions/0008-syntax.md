# 0008 · Reuse local syntax and rebuild snapshot relationships

Accepted locally for Phase 4 on 2026-12-13.

## Context

A source snapshot already records screened bytes, commit identity and path changes. A file digest uniquely identifies bytes within its repository. It cannot identify a module binding. A rename, exported name or tsconfig change can redirect a reference in another file.

## Decision

Make analysis an explicit job on a ready snapshot. Keep the one-slot Celery relay, principal checks, attempt fence and PostgreSQL commit. Store normalized declarations, byte windows and reference facts per repository, digest, detected language and extraction profile. Instantiate file and symbol vertices and rebuild every relationship per successful job. Include a semantic checksum independent of database UUIDs. Keep earlier successful runs addressable. See [the algorithm and diagrams](../SYNTAX.md).

Use the official [Python bindings](https://github.com/tree-sitter/py-tree-sitter), [parser](https://tree-sitter.github.io/py-tree-sitter/classes/tree_sitter.Parser.html), [node API](https://tree-sitter.github.io/py-tree-sitter/classes/tree_sitter.Node.html) and the [Python](https://github.com/tree-sitter/tree-sitter-python), [JavaScript](https://github.com/tree-sitter/tree-sitter-javascript) and [TypeScript/TSX](https://github.com/tree-sitter/tree-sitter-typescript) grammars. Lock the Linux wheel inputs in [uv.lock](../../backend/uv.lock). The separate TSX entry point matters for JSX syntax. Use a short-lived, isolated child per analysis with [resource limits](https://docs.python.org/3.12/library/resource.html), Linux syscall filtering and a wall timer around each file. This also gives the worker a process boundary for native crashes. Full compiler services, repository package loading and project executables would break the offline trust model.

PostgreSQL is sufficient for durable directed edges and indexed neighbor queries. Use iterative Kosaraju during construction and bounded SQL-backed BFS or DFS for reads. This avoids duplicating the entire graph in a second in-process representation on each API request. A small SVG with HTML controls keeps the browser dependency set unchanged. Revisit graph libraries when interaction or graph sizes warrant them.

## Consequences

- Content reuse saves parser calls. Reconstructing and storing the graph still costs work on every run. The [measurements](../BENCHMARKS.md) separate parsing from that cost. Selective invalidation would need transitive tracking of resolution candidates, missing files and configuration.
- A single transaction keeps partial data private. Worker memory and lease time bound the size of that transaction. Oversized analyses can fail without affecting source. Repeated analyses retain historical projections and require a future retention policy.
- UTF-8 bytes are stable and easy to verify against source. They do not predict a particular tokenizer. A change to chunk boundaries invalidates the extraction profile.
- [TypeScript paths](https://www.typescriptlang.org/tsconfig/paths.html) describe compiler lookup. Local mappings are heuristic evidence. Static syntax cannot establish runtime imports, execution, effects or type dispatch.
