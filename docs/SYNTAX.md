# Syntax, chunks and dependencies

## Processing boundaries

[ADR 0008](decisions/0008-syntax.md) explains the choices. A member chooses a retained source commit. An owner or maintainer starts a separate analysis. Nothing in this stage fetches additional repository data.

```mermaid
flowchart LR
    UI[Snapshot workspace] --> API[Membership and pinned snapshot]
    API --> DB[(PostgreSQL with RLS)]
    DB --> Relay[Due job dispatcher]
    Relay --> Queue[Redis job UUID]
    Queue --> W[Single Celery worker]
    W --> Cache{Profile and digest hit}
    Cache -->|Yes| Facts[Normalized declarations and references]
    Cache -->|No| Child[Isolated Tree-sitter child]
    Child --> Walk[Adapter and chunk partition]
    Walk --> Facts
    Facts --> Resolve[Snapshot manifest resolution]
    Resolve --> SCC[Components and fingerprint]
    SCC --> Publish[Attempt-fenced publication]
    Publish --> DB
```

```mermaid
sequenceDiagram
    actor Member
    participant API
    participant DB as PostgreSQL
    participant Worker
    participant Child
    Member->>API: Submit snapshot and command UUID
    API->>DB: Lock repository, check role and enqueue
    API-->>Member: 202 and job URL
    Worker->>DB: Claim attempt and read scoped manifest
    loop Files in path order
        opt Uncached eligible bytes
            Worker->>Child: Language, limits and screened UTF-8
            Child-->>Worker: Symbols, spans, references and diagnostics
        end
        Worker->>DB: Periodic progress and lease renewal
    end
    Worker->>Worker: Resolve all files and label cycles
    Worker->>DB: Recheck access, lock job and verify epoch
    alt Valid through publication
        Worker->>DB: Commit units, graph and completed job together
    else Lost lease, cancellation or failure
        Worker->>DB: Roll back unpublished work
    end
    Member->>API: Read latest job and last completed projection
```

[Ingestion](INGESTION.md) remains independently usable. The shared [worker entry point](../backend/src/repomind/ingestion.py) selects analysis when target_id is present. Its attempt records progress through queued, parsing, resolving, finalizing and completed. Retry wait, failed and cancelled match ingestion. A 45-second lease, periodic file checkpoints and a final in-transaction clock check fence stale attempts. A kill before commit leaves no partial run. Recovery repeats uncommitted parser work. The relay redispatches due jobs, including after broker loss. The UI separates latest attempt from last completed result.

## From concrete syntax to declarations

[Detection and extraction](../backend/src/repomind/syntax.py) use Tree-sitter 0.27.0 with Python 0.25.0, JavaScript 0.25.0 and TypeScript 0.23.2. The tested Python and JavaScript grammars use ABI 15, TypeScript and TSX use 14. Case-insensitive suffixes choose py/pyi, js/mjs/cjs, jsx, ts/mts/cts and tsx. JSX shares the JavaScript grammar. Other files receive unsupported status and text fallback. An eligible file above the analysis size cap receives a size diagnostic. No full tree survives the parser process.

An iterative preorder stack carries syntax depth and nearest declaration ordinal. Anonymous tokens can report missing syntax. Named nodes drive adapter dispatch. The Python adapter unwraps decorators for source extent, recognizes functions, class methods, constructors, simple assignments and assigned lambdas, preserves async flags and first-statement docstrings. The script adapter handles typed declarations, methods, fields, classes, enums, overload signatures, variable declarators, arrows, anonymous callbacks, export wrappers and adjacent JSDoc. The declaration span can include a decorator or export even when the signature starts at the declaration. Header previews are capped at 768 bytes, documentation at 768 characters. Parse recovery retains useful subtrees as partial with up to sixteen coded diagnostics. A limit failure drops that file's partial extraction. Parser failure or timeout fails the job.

An ordinal distinguishes declarations with the same spelling. A qualified display name follows known parents. Anonymous names may be null. The unit key and ordinal identify a reusable fact in one repository. The association with a run, file and symbol determines the navigable node UUID. The same source can occur at two paths with distinct vertices. Python public names are a visibility heuristic. Script visibility reflects recognized export syntax. This is a syntactic outline, with no guarantee of runtime binding, overload dispatch or completeness on damaged source.

## Coordinates and chunk partition

Store zero-based, half-open UTF-8 byte ranges and one-based inclusive lines. LF advances the line. A span ending at the beginning of the next line belongs to the previous line. SHA-256 covers exactly the referenced bytes. To verify a chunk, slice the pinned content before decoding and compare its digest. Paths are manifest-relative. Never resolve them on the host.

Partition module code around non-overlapping direct declarations in source order. A declaration fitting the byte cap stays whole, including any nested members. For a larger declaration recursively preserve contained definitions and split the intervening fragments. Choose the last statement or block end inside the window, then a newline, then a Unicode scalar boundary. A final fragment can be shorter. Skip whitespace-only gaps. Documentation and unsupported text use line and byte windows marked text. The owning ordinal leads back to parent names, signatures and documentation without copying enclosing source into each chunk. The API reports actual byte length. Short chunks and missing whitespace gaps are intentional. There is no overlap padding, tokenizer or embedding. [Boundary tests](../backend/tests/test_syntax.py) show a declaration crossed by a fixed byte window and preserved by this partition.

## Static resolution and graph semantics

[Resolution](../backend/src/repomind/dependencies.py) operates on manifest keys. Each file vertex also represents its module. A symbol vertex represents one declaration. Contains and explicit script exports are syntax edges. Import-like edges start at the file, preserving lexical owner, alias, original name, specifier and source range as evidence. A matched named declaration records its ordinal. Calls and inheritance originate at their owning node where available.

- Python searches from repository root or steps from the package directory for leading dots. Check a named submodule, .py, .pyi and package initializers. Unknown top-level roots count as external. Missing members under known modules remain unresolved.
- Scripts handle ESM names, namespace/default imports, type imports, re-exports and literal CommonJS require. Check relative paths, supported suffixes and index files. Multiple matching paths remain ambiguous. Bare packages count as external unless mapped. Strict root tsconfig.json supports bounded compilerOptions.paths with baseUrl and at most one wildcard, 64 patterns and eight alternatives each. Invalid JSON, JSONC, inherited settings and files over 64 KiB yield no mappings. Mapping hits are heuristic.
- The resolver checks known named exports and recognizes immediate re-export declarations. It does not follow arbitrary barrel chains, prove default export availability, interpret package exports, resolve symlinks or reproduce interpreter search paths. Dynamic import expressions and nonliteral require have no target. The static module name can be retained as evidence. An exact edge indicates a unique match under these rules. It makes no claim about runtime loading.
- A unique simple local declaration or named import can support heuristic call or base evidence. Ambiguity or missing bindings never create an invented target. Shadowing, attribute chains, runtime mutation, alias chains, decorators, conditional imports, type erasure and wildcard exports limit inference. Diagnostics and unresolved results remain visible.

The worker builds forward and reverse adjacency only for resolved relationships excluding containment and exports. Iterative Kosaraju computes finishing order, then traverses the transpose in reverse finishing order in O(V + E). Multi-member components and self-loops receive run-local cycle labels. Cycles can include heuristic edges. The API traverses indexed neighbors by edge ordinal with a bounded deque. BFS records first parents for shortest hop paths in the chosen direction. DFS can revisit a vertex at a shallower depth. The response includes edge evidence, null targets and truncation. An empty path means no route found within the budget. A cycle label describes the entire run even with a narrower graph filter. The [workspace](../web/src/Intelligence.tsx) caps previews at fourteen nodes and edges. Dashed connectors indicate heuristic evidence. Use the relationship list to inspect parallel edges and exact line locations.

## Incremental correctness

[Analysis](../backend/src/repomind/analysis.py) reads snapshot change events and derives a key from SHA-256 content digest, detected language and profile. The profile includes parser, all grammar, extractor and chunk policy versions plus file limits. Bump the corresponding version constant on semantic changes. Resolver-only changes rebuild edges while allowing syntax hits. Reads are confined to the current repository. Repeated bytes can also hit earlier files within the run. A rename can reuse the same unit unless detection changes. A deletion leaves prior history intact. All current paths are resolved anew, including unchanged importers. Configuration bytes are reread even on cache hits.

Parsed counts actual supported parser invocations. Reused counts files using an existing unit. Unsupported, limited and partial count outcomes and can overlap reuse. Invalidated counts prior paths missing or with a different unit in the latest comparable analysis of this snapshot or its predecessor. Recomputed counts current file projections. Symbols and chunks count file occurrences. The semantic hash covers versions, profile, per-path content and normalized facts and ordered relationship records. It excludes job IDs, timing, cache counters and database-generated identities. Components derive deterministically from those edges. [Integration tests](../backend/tests/test_analysis.py) compare a full independent repository and a changed snapshot, instrument parser calls, change the extraction version, interrupt attempts and force a failure after inserts.

See [storage](DATABASE_DESIGN.md), [REST](API_CONTRACTS.md), [limits](DEPLOYMENT.md), [security](SECURITY.md), [reproduction](TESTING.md) and [measurements](BENCHMARKS.md).

## Search handoff

A published analysis ID pins an immutable graph and chunk projection. [Search](RETRIEVAL.md) verifies each source digest, enriches chunks with qualified names and bounded documentation, and applies a separate tokenizer window policy. Syntax reuse after a rename may still require a new path-sensitive embedding. Historical search keeps the analysis ID even when a later parser run completes. Dependency mode uses one bounded hop and reports each selected edge's resolution.
