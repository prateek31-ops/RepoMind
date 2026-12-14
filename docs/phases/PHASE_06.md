# RepoMind — Phase 6: Agentic AI and Issue Investigation

Phase 5 is approved for its verified local scope.

## Previous checkpoint

- Latest commit: 687cec3.
- 169 automated tests passed.
- Six healthy Docker services.
- Approximately 620 MiB idle container memory.
- Local quantized ONNX all-MiniLM-L6-v2 embeddings with 384 dimensions.
- BM25, pgvector, RRF and dependency-aware retrieval implemented.
- Incremental embedding reuse verified.
- 84 held-out retrieval evaluation questions.
- Vector Recall@10: 91.8%.
- Hybrid Recall@10: 85.1%.
- Dependency hybrid Recall@10: 80.7%.
- Dense retrieval returned candidates for all seven unanswerable questions.
- No generative LLM or LangGraph implementation yet.

Read AGENTS.md, PLAN.md, PROGRESS.md, architecture documents, security documentation, retrieval documentation, evaluation artifacts and relevant ADRs.

Inspect the actual implementation. Do not assume previous conversation context is available.

Implement Phase 6 completely.

I am currently in build mode. Do not teach me programming. Work autonomously and preserve detailed documentation for future independent learning.

Save this specification or its complete actionable requirements in docs/phases/PHASE_06.md so implementation can resume if Codex usage limits interrupt development.

## 1. Development objective

Build a source-grounded AI codebase assistant and bounded agentic issue investigation system using the existing repository intelligence and retrieval infrastructure.

The system must provide meaningful agentic functionality, not merely send retrieved chunks to an LLM API.

Implement:
- Repository-grounded question answering.
- Stateful LangGraph workflows.
- Controlled read-only tools.
- Iterative evidence gathering.
- Evidence sufficiency checks.
- Citation validation.
- Issue investigation.
- Streaming responses.
- Persistent execution records.
- Evaluation of answer quality and agent reliability.

Automated PR reviews belong to the next phase.

## 2. LLM architecture and hardware constraints

The development machine has Windows, WSL 2, Docker Desktop and approximately 8 GB total RAM.

Evaluate practical lightweight local generative models supporting coding questions, instruction following, structured output and tool-oriented workflows.

Consider Ollama or another justified local CPU inference runtime.

Evaluate:
- Model license and revision.
- Quantized artifact size.
- Runtime memory.
- Context window.
- CPU inference speed.
- Structured output reliability.
- Coding capability.
- Compatibility with LangGraph.
- Resource impact on existing services.

Do not download multiple heavyweight models unnecessarily.

Select a practical small model only after checking available resources. Keep the generative model service isolated from the API, embedding service and Celery worker.

Use conservative context length and concurrency.

Do not download artifacts that exceed practical disk or memory budgets. Ask for approval before unusually large downloads or system-level installation.

Implement an LLM provider abstraction supporting:
- A real local provider.
- Configurable external providers for future use.
- Deterministic test doubles.

No mandatory paid services.

External providers must be explicitly configured and authorized before repository content is transmitted. Never use an external provider silently.

If local model quality is insufficient, report the limitation honestly rather than fabricating successful agent behavior.

## 3. LangGraph orchestration

Implement actual LangGraph-based stateful workflows.

Use a clear state model containing:
- Authorized repository and snapshot context.
- User question.
- Investigation objective.
- Retrieved evidence identifiers.
- Tool invocation history.
- Working hypotheses.
- Execution budgets.
- Failure information.
- Final response status.

Implement a bounded workflow covering:
1. Request validation.
2. Query understanding and planning.
3. Initial retrieval.
4. Evidence inspection.
5. Additional tool calls where needed.
6. Evidence sufficiency assessment.
7. Answer generation.
8. Citation and output validation.
9. Final response or explicit abstention.

Use conditional graph transitions where justified.

Implement:
- Maximum iteration count.
- Maximum tool calls.
- Context and token budgets.
- Execution deadlines.
- Cancellation.
- Bounded retries.
- Graceful model and tool failures.
- Structured terminal states.

Avoid unnecessary multi-agent complexity.

Distinguish model-selected tool calls from deterministic workflow-controlled tool calls. Document the actual implementation and do not claim autonomous tool selection if the model does not perform it.

Never expose or persist private model chain-of-thought. Store structured execution events, tool names, parameters where safe, outcomes, evidence references and concise user-facing summaries.

## 4. Repository tools

Implement validated, read-only tools for:
- search_code.
- find_symbol.
- read_file.
- read_source_range.
- get_dependencies.
- get_reverse_dependencies.
- find_dependency_path.
- inspect_snapshot.

Reuse existing Phase 3–5 services rather than implementing duplicate retrieval and graph logic.

Every tool must enforce:
- Repository authorization.
- Snapshot isolation.
- Resource limits.
- Bounded output sizes.
- Valid identifiers.
- Safe error handling.
- Accurate source provenance.

The agent cannot access arbitrary host files, arbitrary URLs, shell execution or unrelated repositories.

Never execute imported repository code.

Tool arguments originating from the model are untrusted and must undergo normal validation and authorization.

## 5. Retrieval strategy

Use Phase 5 evaluation evidence to select the initial retrieval policy.

Vector retrieval performed best on the available held-out dataset. Use it as a justified initial default rather than assuming hybrid search is superior.

Retain lexical, hybrid and dependency-aware modes.

Allow targeted identifier lookup and graph expansion where appropriate.

Implement:
- Query reformulation where beneficial.
- Evidence deduplication.
- Bounded context assembly.
- Metadata-aware filtering.
- Exact symbol lookup.
- Source line references.
- Relevant dependency expansion.
- Context budget enforcement.

Any retrieval policy tuning must use development data, not the held-out evaluation set.

Do not claim improved retrieval quality without new measured evidence.

## 6. Grounded RAG answers

Implement repository-grounded question answering.

Support questions about:
- Application architecture.
- Functions and classes.
- Authentication and authorization.
- Request execution flows.
- Database interactions.
- Error handling.
- Configuration.
- Cross-module relationships.
- Code behavior.
- Potential causes of bugs.

Answers must:
- Refer to the selected immutable commit.
- Cite actual repository files and line ranges.
- Distinguish observed source behavior from inferred behavior.
- Explain uncertainty.
- Avoid invented functions, files and configuration.
- Avoid unsupported claims about runtime behavior.
- Abstain or qualify answers when evidence is insufficient.

Implement structured output validation.

Use evidence identifiers assigned by the backend rather than trusting arbitrary citation strings generated by the model.

Validate that cited files and line ranges belong to authorized retrieved evidence.

Distinguish citation coordinate validity from actual claim support. A real file reference does not automatically prove that a claim is correct.

## 7. Evidence sufficiency and abstention

Address the Phase 5 finding that dense retrieval returned candidates for all unanswerable questions.

Implement a justified evidence sufficiency mechanism.

Consider:
- Exact identifier existence.
- Retrieval relevance signals.
- Evidence coverage.
- Conflicting evidence.
- Missing dependencies.
- Model-based structured relevance judgments.
- Verification against source text.

Do not treat raw similarity scores as calibrated confidence probabilities.

Do not assume that receiving search results means a question is answerable.

When evidence is insufficient:
- Attempt bounded additional retrieval where justified.
- Stop when the execution budget is exhausted.
- Return a clear limitation rather than inventing an answer.

Measure abstention behavior separately from retrieval quality.

Avoid claiming that hallucinations have been eliminated.

## 8. Agentic issue investigation

Implement a separate investigation workflow accepting:
- Natural-language bug reports.
- Pasted issue descriptions.
- Relevant repository and snapshot selection.
- Optional user-provided error messages.

The investigation should:
1. Identify relevant concepts and symbols.
2. Retrieve candidate source files.
3. Trace relevant dependencies.
4. Inspect supporting and conflicting evidence.
5. Develop possible root-cause hypotheses.
6. Rank or qualify hypotheses based on evidence.
7. Suggest potential fixes.
8. Recommend relevant tests.

Provide structured results containing:
- Investigation summary.
- Affected files and symbols.
- Evidence-backed hypotheses.
- Supporting source citations.
- Suggested corrective actions.
- Testing recommendations.
- Uncertainty and limitations.

Do not modify repository files automatically.

Do not claim a suggested root cause is proven unless the available evidence establishes it.

Full GitHub issue synchronization and external integrations can remain later-phase work if consistent with PLAN.md.

## 9. Persistence and execution lifecycle

Extend PostgreSQL through Alembic migrations.

Persist appropriate records for:
- AI conversations.
- User questions.
- Generated responses.
- Investigation runs.
- Agent execution state.
- Tool execution events.
- Evidence references.
- Model configuration versions.
- Execution timings.
- Token usage when actually available.
- Error and cancellation states.

Use durable background execution where appropriate.

Reuse the existing job lifecycle, lease fencing, retry and recovery mechanisms rather than creating incompatible infrastructure.

Ensure:
- Duplicate execution protection.
- Idempotent terminal publication.
- Cancellation and timeout handling.
- Safe behavior after model interruption.
- No stale worker publication after lease loss.
- Cross-user isolation.
- PostgreSQL row-level security where appropriate.
- Authorization revalidation.
- Historical snapshot consistency.

Protect sensitive conversation and repository data.

Do not log complete prompts or raw source code by default.

## 10. API and streaming

Extend the existing versioned REST API.

Implement endpoints for:
- Creating authorized conversations.
- Submitting repository questions.
- Starting issue investigations.
- Reading responses and execution history.
- Reading authorized evidence.
- Cancelling active runs.
- Retrieving model status.
- Viewing evaluation results.

Implement Server-Sent Events or another justified streaming transport.

Stream appropriate answer fragments and structured execution progress where supported.

Handle:
- Client disconnection.
- Stream reconnection where applicable.
- Authentication expiration.
- Cancellation.
- Model service interruption.
- Partial responses.
- Authorization revocation.

Never present incomplete or interrupted output as a verified final answer.

## 11. Frontend

Extend the existing developer workspace with:
- Repository AI assistant.
- Conversation history.
- Natural-language question input.
- Streaming answers.
- Clickable source citations.
- Repository and snapshot selection.
- Structured agent execution timeline.
- Tool execution summaries.
- Issue investigation workspace.
- Root-cause hypothesis cards.
- Suggested fixes.
- Relevant test recommendations.
- Insufficient-evidence states.
- Model availability indicators.
- Cancellation controls.
- Responsive loading and error states.

Display real execution events and actual backend data.

Do not fabricate reasoning traces, tool executions, answers or evaluation metrics.

Do not overinvest in final visual polish during this phase.

## 12. AI-specific security

Treat repository source files, comments, documentation, issue descriptions and model outputs as untrusted.

Implement layered prompt injection defenses.

Repository-controlled instructions must never override system instructions or authorization.

The model must not be able to:
- Execute shell commands.
- Read arbitrary filesystem paths.
- Access unrelated repositories.
- Retrieve authentication secrets.
- Modify imported repositories.
- Send repository content to unauthorized external services.
- Perform external actions.

Enforce these constraints at the tool and application layers, not solely through prompt instructions.

Use bounded tool permissions, strict schemas and validated outputs.

Render generated Markdown safely.

Add adversarial tests containing malicious repository instructions and fabricated tool arguments.

Document remaining prompt injection risks honestly.

## 13. AI evaluation framework

Extend the existing evaluation infrastructure to measure generated answers and investigation quality.

Create versioned evaluation cases with independently specified expected evidence and answer criteria.

Include:
- Direct code questions.
- Cross-file questions.
- Architecture questions.
- Bug investigation.
- Missing symbols.
- Unanswerable questions.
- Conflicting evidence.
- Prompt injection attempts.
- Unauthorized resource requests.

Keep development and held-out evaluation sets separate.

Compare where practical:
1. Retrieval-only baseline.
2. Single-pass grounded RAG.
3. Bounded agentic RAG.

Measure:
- Answer correctness against defined criteria.
- Required evidence coverage.
- Citation coordinate validity.
- Citation support where assessable.
- Unsupported claims.
- Abstention precision and recall.
- Investigation hypothesis quality.
- Tool execution success rate.
- Tool calls per run.
- Agent termination behavior.
- Generation latency.

Use deterministic checks where possible.

If using automated or LLM-based grading, identify it clearly and document its limitations.

Do not call automated judgments independently human-validated.

Save actual responses, evaluation configuration, model revision and reproducible result artifacts with safe handling of source content.

## 14. Performance and resource benchmarks

Measure actual:
- Model artifact size.
- Model startup time.
- Idle and peak memory.
- Time to first token where supported.
- Generation throughput.
- End-to-end response latency.
- Retrieval latency.
- Tool execution latency.
- Average tool calls per run.
- P50 and P95 latency where sufficient observations exist.
- Context and token usage where available.
- Cancellation and recovery behavior.

Use representative questions and repeated measurements where practical.

Keep the application functional on the 8 GB machine.

Do not invent speed, accuracy or resource metrics.

## 15. Automated testing

Add focused unit and integration tests for:
- Graph state transitions.
- Tool schemas.
- Tool authorization.
- Repository and snapshot isolation.
- Evidence assembly.
- Citation validation.
- Structured model output validation.
- Unsupported citation rejection.
- Insufficient-evidence handling.
- Agent execution limits.
- Prompt injection resistance.
- Model failure and timeout handling.
- Duplicate execution.
- Cancellation.
- Lease recovery.
- Conversation persistence.
- Streaming behavior.
- Issue investigation.
- Cross-user data isolation.
- Frontend workflows.
- Evaluation metric correctness.

Use deterministic model doubles for offline regression tests.

Also run separate genuine local LLM integration and evaluation tests.

Never present mocked responses as successful real-model evaluation.

Run targeted checks during development to conserve Codex usage. Run the complete existing regression suite and all code-quality checks before declaring Phase 6 complete.

## 16. Documentation

Update all relevant existing documentation and add dedicated AI agent documentation.

Document:
- LLM model selection and hardware tradeoffs.
- LangGraph architecture.
- State schema and transitions.
- Tool definitions.
- Retrieval strategy.
- Context assembly.
- RAG pipeline.
- Evidence sufficiency and abstention.
- Citation validation.
- Issue investigation.
- Streaming architecture.
- Persistence and recovery.
- Prompt injection defenses.
- Evaluation methodology.
- Actual measured results.
- Model limitations.

Include Mermaid architecture and sequence diagrams, relevant implementation file references, technical decisions, setup commands and troubleshooting guidance.

Preserve all previous technical debt.

Record completed work regularly in PROGRESS.md and create meaningful local Git commits at verified milestones so development can resume after usage-limit interruptions.

## 17. Acceptance criteria

Phase 6 is complete only when:
1. A real local generative model successfully produces responses.
2. LangGraph orchestrates actual bounded workflows.
3. Authorized repository tools operate correctly.
4. Grounded question answering works.
5. Responses contain validated source evidence.
6. Insufficient-evidence cases are explicitly handled.
7. Agentic issue investigation works.
8. Streaming and execution progress use real application data.
9. Conversations and execution state persist.
10. Cancellation, timeouts and failure recovery are verified.
11. Repository prompt injection cannot bypass tool authorization.
12. Cross-user isolation is verified.
13. Real-model evaluation results are recorded.
14. Actual resource and performance benchmarks exist.
15. Database migrations preserve existing data.
16. All previous regression tests and quality checks pass.
17. Documentation accurately reflects functionality and limitations.

Explicitly report any unverified criteria.

## Execution instructions

Work autonomously within the repository.

Preserve all existing code, data, model artifacts, security controls and Docker volumes.

Do not purchase services, push remotely, deploy externally or perform destructive system-wide operations.

Do not execute imported repository code.

Make sensible engineering decisions independently.

Avoid unnecessary infrastructure and dependencies.

After verification, stop isolated testing environments while preserving their data.

Leave the main application healthy.

## Final report

Provide:
- Implementation summary.
- Selected generative model and justification.
- Model license, size and resource measurements.
- LangGraph architecture.
- Tool definitions.
- Grounded RAG implementation.
- Evidence sufficiency and citation validation.
- Issue investigation functionality.
- Database and API changes.
- Frontend functionality.
- AI security controls.
- Actual automated test results.
- Real-model evaluation results.
- Answer quality and abstention measurements.
- Performance benchmarks.
- Failure recovery verification.
- Remaining limitations.
- Docker status.
- Git commits.
- Exact startup and verification commands.
- Recommended next phase.

Stop after Phase 6.

Do not implement automated PR reviews or Phase 7 automatically.
