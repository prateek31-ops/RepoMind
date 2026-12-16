# RepoMind — Phase 7: PR Review and Change-Impact Analysis

Phase 6.5 is approved.

Current checkpoint:
- Latest commit: 6de7694.
- 202 passing regression tests.
- Improved evidence-driven LangGraph workflow.
- 62% reduction in agent tool calls.
- Bounded GitHub bulk acquisition.
- Existing local 0.5B generative model retained.
- Main application still uses older images.

Read AGENTS.md, PLAN.md, PROGRESS.md, the relevant architecture documents and Phase 6.5 results.

Save this specification in docs/phases/PHASE_07.md for interruption recovery.

I am in build mode. Work autonomously without teaching me programming.

## 1. Update the main application

Inspect the existing Docker configuration.

Update the main application to the verified Phase 6.5 implementation, rebuilding only services affected by code changes.

Preserve all database volumes, credentials, backups and downloaded models.

Verify readiness and the existing assistant functionality.

Do not perform unrelated infrastructure upgrades.

## 2. Change-impact analysis

Implement a focused change-impact engine using the existing immutable snapshots, Tree-sitter artifacts and dependency graphs.

Support:
- Comparing two repository snapshots.
- Parsing a bounded unified Git diff.
- Detecting changed files and symbols.
- Identifying added, modified, deleted and renamed source elements where reliable.
- Reverse dependency traversal.
- Direct and indirect potentially affected modules.
- Potentially affected tests.
- Dependency paths explaining why a component may be affected.
- Cycle handling and bounded traversal.

Distinguish exact relationships from heuristic predictions.

Do not present static impact predictions as guaranteed runtime effects.

Reuse existing graph algorithms and persistence rather than introducing another graph engine.

## 3. Read-only pull request review

Implement a review workflow accepting a pasted unified diff or a supported comparison between repository snapshots.

Analyze changes against relevant repository context.

Identify potential:
- Breaking interface changes.
- Missing or inconsistent validation.
- Changed exception behavior.
- Regressions involving existing dependencies.
- Removed or weakened guards.
- Missing relevant tests.
- Selected security and correctness concerns.

Combine deterministic static checks with grounded AI analysis where useful.

Each finding should include:
- Category.
- Severity.
- Affected file and line or diff location.
- Explanation.
- Supporting evidence.
- Suggested corrective action.
- Uncertainty or confidence rationale.

Deduplicate findings.

Validate all source references and distinguish deterministic findings from AI-generated hypotheses.

Do not force the model to generate findings when no meaningful issue is identified.

Do not automatically modify source code or publish external PR comments.

Live GitHub pull request retrieval belongs to Phase 8.

## 4. Frontend

Integrate both features into the existing repository workspace.

Implement:
- Snapshot comparison controls.
- Diff input and review initiation.
- Changed-file and changed-symbol summaries.
- Interactive impact graph using existing visualization components.
- Direct and indirect impact lists.
- Review findings grouped by severity.
- Clickable source evidence.
- Relevant test recommendations.
- Loading, empty and failure states.

Use actual backend data. Do not fabricate findings or metrics.

Maintain consistent developer-tool styling.

## 5. Security and correctness

Preserve existing repository authorization, snapshot isolation, resource limits and job recovery mechanisms.

Treat diffs, repository content and generated output as untrusted.

Do not execute imported source code.

Reject invalid paths and oversized diffs.

Prevent cross-repository evidence leakage.

Maintain local-first inference and existing resource constraints.

Do not download another AI model.

## 6. Focused evaluation

Create a compact evaluation dataset with approximately 10–15 meaningful change scenarios.

Include:
- Breaking interface changes.
- Deleted or renamed symbols.
- Changed validation conditions.
- Exception behavior changes.
- Cross-module effects.
- Harmless changes.
- Changes with missing or ambiguous evidence.

Define expected affected components and review findings before evaluation.

Measure actual:
- Impact detection precision and recall against known fixture relationships.
- Review finding precision where ground truth exists.
- False positives on harmless changes.
- Citation validity.
- Processing latency.

Report failures and limitations.

Use existing evaluation infrastructure. Do not create a new benchmarking platform.

Where practical, exercise one full end-to-end ingestion, syntax analysis and search workflow against a meaningful public repository, rather than only verifying acquisition.

## 7. Testing and credit conservation

Use the existing reusable isolated regression environment.

Add targeted tests for diff parsing, changed-symbol mapping, impact traversal, finding validation, false positives and authorization.

Run targeted checks during implementation and one complete regression suite at the end.

Do not repeat unrelated historical benchmarks, backup rehearsals or infrastructure verification.

Do not introduce unnecessary services, dependencies or abstractions.

Maintain concise documentation with actual implementation references and measured results.

Commit verified milestones so interrupted development can resume.

## Completion requirements

Provide:
1. Main application update and health status.
2. Implemented change-impact functionality.
3. Implemented read-only review functionality.
4. Frontend features.
5. Actual evaluation results.
6. Actual test results.
7. Remaining limitations.
8. Git commit hashes.
9. Recommended next phase.

Preserve all existing application data and Docker volumes.

Stop isolated testing services after verification.

Do not push remotely, deploy externally, download additional models or start Phase 8.

Stop after Phase 7.
