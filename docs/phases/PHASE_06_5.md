# RepoMind — Phase 6.5: Focused Quality Improvement

The engineering audit of commit 8d126a1 is reviewed and approved.

The project is technically substantial, but we are spending too many credits on repeated infrastructure verification and unnecessary enterprise complexity.

Our objective is to create an outstanding placement portfolio project, not an enterprise production system.

Implement the following focused improvements. Do not expand the scope.

Save this specification in docs/phases/PHASE_06_5.md for interruption recovery.

## Priority 1 — Improve AI answer quality

Address the concrete factual errors identified in the audit.

- Improve evidence selection and context assembly.
- Support multiple citations for cross-file claims.
- Distinguish established source behavior from hypotheses.
- Reject unsupported relationships between functions and classes.
- Detect suggested fixes that merely repeat existing guards where practical.
- Improve evidence sufficiency and abstention behavior.
- Prefer accurate, concise answers over speculative explanations.
- Strengthen output validation without claiming that heuristic checks guarantee factual correctness.

Add regression cases covering the specific incorrect answers identified in the audit.

## Priority 2 — Make agent orchestration useful

The existing evaluation showed identical answer correctness for single-pass and agentic RAG, despite average tool counts of two and seven respectively.

Improve the workflow:

- Eliminate redundant source-range reads.
- Avoid retrieving evidence already available in state.
- Select dependency neighbors based on the investigation objective.
- Invoke additional tools only to address meaningful evidence gaps.
- Stop unnecessary iterations.
- Improve competing hypothesis representation where justified.
- Distinguish supporting, conflicting and missing evidence.

Measure tool calls, unique useful evidence gained, answer correctness and latency before and after these changes.

Do not add artificial tool calls merely to make the workflow appear agentic.

Do not introduce multi-agent architecture.

## Priority 3 — Improve issue investigation

Make the existing investigation feature more credible.

- Use existing Tree-sitter artifacts and dependency relationships where practical.
- Improve identification of relevant conditions and exception paths.
- Support evidence-backed root-cause hypotheses.
- Distinguish confirmed source behavior from potential runtime causes.
- Generate relevant corrective actions and test recommendations.
- Avoid claiming that a root cause is proven when only static evidence exists.

Keep all investigation tools read-only.

## Priority 4 — Practical GitHub ingestion

Address the existing 55-request acquisition budget, which limits ordinary repository imports.

Evaluate the simplest safe acquisition improvements, including bounded bulk acquisition using trusted Git functionality or another justified approach.

Maintain:

- GitHub destination restrictions.
- Immutable commit verification.
- Strict resource limits.
- Secret screening.
- Repository authorization.
- Incremental content reuse.
- Protection against unsafe paths and repository-controlled execution.

Do not simply remove existing safety limits.

Verify ingestion against at least one meaningful public repository with multiple interconnected source files.

Freeze the custom local Git reader's supported scope. Add a small number of differential correctness tests against trusted Git behavior if necessary.

Do not rewrite the entire ingestion architecture.

## Priority 5 — Evaluate one stronger local model

Retain the existing Qwen2.5-Coder-0.5B model.

Assess whether a quantized 1.5B-class coding model can run safely on my 8 GB RAM machine.

Before downloading:

- Inspect available RAM, Docker memory allocation and disk space.
- Verify model licensing, artifact size and compatibility with the existing llama.cpp runtime.
- Estimate memory requirements.
- Determine whether a controlled trial is practical.

If suitable, evaluate one stronger model using the existing inference infrastructure. Ask for approval before a large download or substantial resource-limit change.

Compare answer quality, latency, memory and abstention.

Retain the stronger model only if it provides meaningful benefits within practical resource constraints.

Fix provider-specific model identity and revision tracking.

External inference must remain disabled by default. Do not purchase API credits or require a paid service.

## Priority 6 — Improve evaluation credibility

Create a compact, versioned evaluation dataset with approximately 30–40 meaningful cases covering additional repositories.

Include direct code questions, cross-module questions, issue investigations and unanswerable questions.

Define expected answers and supporting evidence before evaluation.

Keep tuning cases separate from held-out cases.

Compare single-pass and improved agentic workflows fairly.

Measure:

- Factual answer correctness.
- Evidence coverage.
- Citation support.
- Abstention.
- Tool efficiency.
- Response latency.

Report actual results, including failures.

Do not claim independent human validation for AI-generated judgments.

Do not manipulate evaluation cases to demonstrate improvement.

## Priority 7 — Targeted Docker cleanup

I authorize removal of verified obsolete stopped RepoMind test containers from previous phases and individually identified obsolete unused RepoMind test image tags.

Before each removal, confirm the resource is obsolete and is not required by the main application or the retained Phase 6 regression environment.

Preserve:

- Main RepoMind containers and images.
- All database volumes.
- Phase 6 test environment.
- Downloaded models.
- Credentials and backups.
- Evaluation artifacts.
- Build cache.
- EventRelay and unrelated Docker resources.

Do not use global prune commands, forced image deletion or down -v.

Report actual cleanup operations and reclaimed disk space.

Use one reusable isolated test environment for future development.

## Credit conservation

This is a focused correction milestone.

- Do not introduce new infrastructure.
- Do not perform unrelated refactoring.
- Do not repeat old benchmarks whose implementation has not changed.
- Do not conduct unnecessary migration rehearsals.
- Do not rebuild unchanged containers.
- Use targeted tests while implementing.
- Run one complete regression suite before completion.
- Keep documentation updates concise.
- Record progress and commit verified milestones.

Preserve all existing functionality and meaningful technical documentation.

## Completion report

Provide a concise report containing:

1. Audit findings addressed.
2. Before-and-after answer quality.
3. Before-and-after agent tool efficiency.
4. Practical GitHub ingestion results.
5. Model comparison, if performed.
6. Actual evaluation results.
7. Regression test results.
8. Docker cleanup results.
9. Remaining limitations.
10. Git commits and application health.

If a proposed improvement fails to produce measurable benefits, report that honestly.

Stop after Phase 6.5. Do not start Phase 7.
