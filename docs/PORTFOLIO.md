# RepoMind portfolio notes

RepoMind is an AI-assisted engineering project for exploring committed code, investigating symptoms and reviewing changes with traceable source evidence. The [demo](DEMO.md) uses a real public Python library and an authored change.

## 30-second recruiter pitch

“Imagine changing a timestamp check in a library. Which callers should you inspect, and which test would catch a boundary mistake? RepoMind connects code search, dependency paths and read-only review to one Git commit. You can check the source behind the assistant's suggestions. It runs locally on a laptop. In a controlled 1,000-file test, incremental ingestion used about one seventh of the worker time of a full pass.”

## Two-minute technical pitch

“RepoMind starts with a versioning problem. A developer can ask a question today and follow the citation after the branch moves. The system resolves a commit, screens the source and records a snapshot. It never needs to run the imported project.

FastAPI accepts the request. PostgreSQL holds the job and repository permissions. Redis carries the job ID to Celery. Workers claim expiring attempts and check them before publishing, so a late worker cannot simply replace a newer result. Content can be reused within a repository. Even when syntax is unchanged, dependency edges need fresh resolution because a different file may have moved.

Tree-sitter supplies declarations and chunks. Search supports BM25, exact vector ranking in pgvector, rank fusion and graph expansion. In the held-out comparison, vector search led with 91.8% Recall@10 on 77 answerable queries. Graph expansion sometimes displaced better matches. The dashboard shows those tradeoffs.

A bounded LangGraph workflow chooses read-only tools and hands selected evidence to a small local model. On 32 synthetic tasks the revised workflow used 89 calls versus 234 previously. The source links are verifiable, but correct locations don't guarantee correct explanations. AI review credited 17 of 26 answerable tasks.

For a concrete example, the demo changes an expiry check from greater-than to greater-than-or-equal. The important question is what happens exactly at the age limit. The review identifies potential consumers and suggests tests. A person still decides whether the change is right.”

## Three résumé bullets

**RepoMind · AI-assisted project**

- Implemented a snapshot-based Git ingestion pipeline with PostgreSQL, Celery and Redis. Incremental processing achieved a **6.68× speedup in mean worker time** across two 1,000-file synthetic trials with 50 edits.
- Evaluated BM25, vector search, reciprocal rank fusion and graph expansion across 84 labeled queries. Exact pgvector search achieved **91.8% Recall@10** on the 77 answerable queries.
- Refined a bounded LangGraph workflow for code questions and issue investigation. Across 32 synthetic tasks, tool calls fell **62%** and median latency fell from **5.26 s to 3.98 s**.

### SDE alternatives

- Modeled versioned repository access and recoverable jobs with PostgreSQL row policies, scoped sessions, expiring worker leases and fenced publication.
- Combined Tree-sitter analysis with bounded reverse import traversal. Static review matched 37 impact labels and 21 expected findings across 14 authored scenarios.

### AI engineering alternatives

- Reused 1,160 of 1,200 MiniLM vectors after edits to 40 files in each of two synthetic trials, with matching full and incremental index fingerprints.
- Evaluated source grounding separately from answer quality. All 30 revised-agent citations resolved, while AI review credited 17 of 26 answerable cases.

## Evidence to open in an interview

| Claim | Primary evidence |
| --- | --- |
| Ingestion and embedding reuse | [Medium trials](../evals/phase3.json), [edited corpus](../evals/phase5-edits.json) |
| Search ranking | [Held-out labels](../evals/held.json), [rankings](../backend/src/repomind/evaluation.json) |
| Tool efficiency and interpretation | [Before](../evals/quality-before.json), [after](../evals/quality-agent.json), [grading notes](AGENT_RESULTS.md) |
| Static impact and review | [Scenarios](../evals/changes-v1.json), [replay](../evals/phase8-changes.json) |
| Public workflow | [Pipeline receipt](../evals/phase7-public.json), [later walkthrough](DEMO.md), [actual capture](screenshots/investigate.png) |

## Stack and follow-ups

Python 3.12, FastAPI, SQLAlchemy, Alembic, PostgreSQL 17, pgvector, Redis 8, Celery, Tree-sitter, MiniLM with ONNX Runtime, Qwen Coder via llama.cpp, LangGraph, TypeScript, React, TanStack Query, Vite, MCP SDK, Docker Compose, pytest, Vitest and Playwright.

Be ready to draw the [transaction boundaries](learning/04-REDIS-CELERY-AND-RELIABILITY.md), explain [exact versus inferred edges](SYNTAX.md), compare [ranking modes](RETRIEVAL.md) and describe [incorrect answers](AGENT_RESULTS.md). The local single-worker trials do not measure concurrent production throughput. Dynamic calls, missed secrets, false abstentions and storage growth remain risks.

## How to describe AI assistance

“I used AI assistance to implement, test and document RepoMind. AI also helped author evaluation cases and grade responses. I distinguish the measured results from what I personally verified.” Follow this with a specific example you have independently traced. Use only bullets you can defend. Do not claim sole authorship, independent human grading or autonomous debugging. See the [mock interview](learning/14-INTERVIEW-PREPARATION.md).
