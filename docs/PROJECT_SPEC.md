# RepoMind project specification

Design baseline adopted from the owner's master brief on 2026-12-12. This document defines the intended product. [Progress](../PROGRESS.md) records what exists.

## Goal

Build a portfolio-quality agentic software engineering and code intelligence platform. A developer should be able to follow an answer, hypothesis, predicted impact or review finding back to a specific version of the source, understand the evidence and see where the system is uncertain. Technical quality, maintainability and measured behavior take precedence over feature count.

## Capabilities and delivery map

| Area | Required behavior | Phases |
| --- | --- | --- |
| Repository ingestion | Public GitHub and local Git sources, branches and commits, ignore rules, safe exclusions, bounded background jobs, progress, deduplication and incremental indexing | 2–3 |
| Code intelligence | Tree-sitter for Python, JavaScript and TypeScript, syntax chunks, classes, functions, imports, symbols, lines, traversable dependencies and evidence quality | 4 |
| Retrieval | Configurable BM25 and embedding retrieval, pgvector, rank fusion, metadata filters, dependency expansion and verifiable citations | 5–6 |
| Agent | Stateful LangGraph loop with restricted search, file, symbol and graph tools, iterative evidence gathering, limits, traces and graceful errors | 6 |
| Issues | [Pasted bug reports](phases/PHASE_06.md), likely locations, dependency paths, hypotheses, uncertainty and possible fixes in Phase 6. GitHub inputs remain future work | 6–7 |
| Impact | Affected files, symbols, modules and tests, interactive graph and explanations of inferred impact | 7 |
| Review | GitHub PR diff and repository context, correctness, regressions, security concerns and missing tests, deduplicated findings with severity, confidence and sources, human-controlled publication | 8 |
| MCP | Authenticated, authorized, validated read-only access to code search, symbol lookup, file reading, dependency and impact analysis | 9 |
| Evaluation | Versioned fixtures and runners, four retrieval modes, recall, reciprocal rank, citation correctness, indexing and incremental cost, retrieval and agent latency, review precision where labeled | 3–10 |
| Dashboard | Responsive repository management and indexing, explorer, search, assistant, graph, investigations, reviews, traces, evaluations and settings using live data | 1–10 |

## Engineering constraints

- Use a typed, modular design with migrations, authentication, repository permissions, validation, rate and resource controls, idempotent jobs, observable failures, health checks and reproducible local deployment.
- Never execute code from an imported repository. Prevent credentials and secrets from reaching models. Treat instructions in source or external text as untrusted. Support local and configurable external AI without mandatory paid services.
- Verify stable dependencies before adopting them. Preserve the proposed stack and rationale for changes in [architecture](ARCHITECTURE.md) and [decisions](decisions/README.md).
- Require real tests and measured results. No fabricated data, automatic external posting, unauthorized deployment, remote pushes or destructive system operations. Preserve useful technical references and explanations throughout development.

The initial local import contract covers committed Git snapshots. Uncommitted working trees, private GitHub ingestion and autonomous code changes are outside the initial scope. No performance threshold has been measured or promised. See the [plan](../PLAN.md) for release gates.
