# Grounded assistant and pasted issue investigation

See [model selection](decisions/0010-assistant.md), [API](API_CONTRACTS.md), [measurements](AGENT_RESULTS.md), [setup](DEPLOYMENT.md) and [verification](TESTING.md). The [original brief](phases/PHASE_06.md) defines the gate. There is no GitHub issue synchronization or automated review here.

## Phase 6.5 changes (evidence-v3)

This section supersedes the v1/v2 planner and output details below. The same StateGraph and eight capabilities remain. Search already supplies verified excerpts. The planner skips redundant range reads, checks missing named symbols, reformulates weak retrieval once and follows imports for unresolved free calls or investigation context. Incoming requests favor callers. New file reads exclude represented files and rank remaining paths against the objective. The path and range tools remain available without scheduled filler calls.

Answers can include up to three context IDs. A primary excerpt can be supplemented by a matching named definition containing a return or assignment. Name matches are static leads and can be misleading with aliases and shadowing. Each displayed observation is screened, tied to an excerpt and distinguished from model interpretation. If validation rejects unsupported detail, class ownership language or a suggested duplicate check, the service can return bounded source observations instead. Foreign IDs and unsafe drafts do not qualify. The validation is heuristic. A model can still misread a valid excerpt.

For issues, the service ranks nearby conditions and exceptions including inline JS throws, labels message matches and conflicts, and reports missing lookups separately. It withholds a diagnosis without a suitable branch. Suggestions use the observed condition to check caller inputs and test both sides. These are static recommendations. The model is still called and its summary must quote the guard and exception to survive. Screened selected lines can appear in the private terminal answer. Partial model transcripts stay out of checkpoints.

## Components and authority

```mermaid
flowchart LR
    UI[React assistant] -->|session, CSRF, nonce| API[FastAPI]
    API -->|private history and durable commands| DB[(PostgreSQL and pgvector)]
    DB -->|relay reads due IDs| API
    API -->|job UUID| Queue[Redis]
    Queue --> Worker[Celery and LangGraph]
    Worker -->|fenced checkpoint| DB
    Worker --> Tools[Validated capabilities]
    Tools --> DB
    Tools --> Encoder[Private MiniLM]
    Worker -->|screened context| LLM[Private llama.cpp]
    Worker -. explicit owner and operator opt in .-> External[Configured HTTPS endpoint]
    API -->|SSE and authorized ranges| UI
```

[Assistant.tsx](../web/src/Assistant.tsx) is scoped by the repository, selected snapshot and published index. Owners and maintainers can use their own conversations. Each question is self-contained. History provides navigation without automatically sending previous turns into a new prompt. The server stores the full screened question, including any reported error. Do not paste credentials. History is durable and has no automatic expiry in this release.

## One state machine, two objectives

[agent.py](../backend/src/repomind/agent.py) compiles a real StateGraph per execution. The service validates input and binds the actor, repository, commit, snapshot, search index and analysis before planning. The typed state carries that scope, question, objective, settings, calls, rounds, generation attempts, deadline, events, references, import links and neighbors, ranked candidate evidence IDs for investigation, reason and status. Volatile fields contain the pending action, source context, model draft and publication object. Only the validated result is stored separately. No hidden reasoning trace or provider transcript is requested or stored.

```mermaid
sequenceDiagram
    participant B as Browser
    participant A as Assistant API
    participant D as PostgreSQL
    participant W as Leased LangGraph worker
    participant L as Local generator
    B->>A: POST question or pasted issue
    A->>D: Check role and nonce, insert job and turn
    A-->>B: 202 and run URL
    B->>A: GET stream
    W->>D: Claim attempt and load pinned state
    loop While planner selects another action
        W->>D: Reserve call and checkpoint
        W->>D: Read authorized evidence, record outcomes
        W->>W: Assess coverage and plan again
        A->>D: Reauthenticate and read progress
        A-->>B: SSE progress
    end
    alt Sufficient evidence and generation requested
        W->>L: Tokenize and request constrained answer
        L-->>W: Private token stream and timings
        W->>W: Verify completion, schema and citation
    else Missing or conflicting evidence
        W->>W: Set an explicit abstention reason
    end
    W->>D: Recheck lease and hashes, publish once
    A-->>B: Validated summary fragments if any, terminal
    B->>A: GET saved run and cited excerpt
```

The planner controls tools deterministically. The model chooses one evidence ID and generates prose. It never calls tools. START enters plan, conditional routing chooses gather, generate or publish. Gather records a started event before work, then saves outcomes. Assess reranks, rebuilds the evidence budget and returns to plan. Generate leads to output validation inside publish and then END. Failures go through the shared job handler. The retrieval baseline stops after snapshot inspection and one search with the same context gate. Single-pass uses that context once. The agent can reformulate and expand.

## Capabilities

[agent_tools.py](../backend/src/repomind/agent_tools.py) rejects unknown names, extraneous arguments, malformed types and ranges. The leased transaction supplies identity and scope. Arguments cannot supply either. All IDs are resolved inside the pinned projection. No filesystem or network target appears in the capability schema.

| Capability | Inputs and bounded result |
| --- | --- |
| inspect_snapshot | Commit and counts from the selected snapshot and index |
| search_code | Question, mode and optional path prefix. Up to six hits through [Phase 5 retrieval](../backend/src/repomind/retrieval.py) |
| find_symbol | Exact declaration name or qualified identifier, at most five matches within the prefix |
| read_source_range | Immutable file UUID and one-based inclusive range of at most 40 lines |
| read_file | Immutable UUID, first 16 lines through [screened content](../backend/src/repomind/browsing.py) |
| get_dependencies | Projected node UUID, one outward import hop |
| get_reverse_dependencies | Projected node UUID, one inward import hop |
| find_dependency_path | Source and target node UUIDs, outward import BFS up to three hops |

Graph tools reuse [traverse](../backend/src/repomind/intelligence.py) with at most eight vertices and edges per traversal, subject to lower operator limits. Edge resolution and source lines are preserved. Graph neighbors can lie outside a search prefix. The prefix filters source context and is never an authorization boundary. No call graph or runtime behavior is inferred from import direction alone.

## Evidence policy

Phase 5 measured the highest Recall@10 for vector on its [held set](EVALUATION.md), so vector starts an enriched run. Lexical-only indexes use BM25 in the browser. Hybrid and dependency hybrid remain selectable. A failed search is recorded and the agent can try a separate keyword action. Search scores never represent confidence.

1. Parse at most two explicit identifiers from calls, quoted names and naming conventions. When needed, reformulate up to eight non-stopword concepts for BM25. Inspect the leading range and follow relevant import directions within the remaining budget.
2. Re-read screened source, discard repeated file/range keys, rank exact declarations then token overlap, retain ten references. Assemble at most five non-overlapping excerpts within 2,600 UTF-8 bytes, respecting a smaller configured search limit. Skip excerpts above 4,096 bytes. Reject missing identifiers, empty context and low lexical coverage. For longer unnamed queries require two matched concepts. Multiple matching declarations trigger an ambiguity stop. This conservative heuristic can miss aliases or semantic conflicts and reject legitimate questions.
3. For a pasted issue, include the optional error in the objective, inspect incoming and outgoing dependencies when available and rank up to three locations to inspect. The generated summary proposes one unconfirmed cause with one fix and test. The browser separates the primary observed range, candidate locations and graph evidence from suggestions. Missing imports and time-limited searches can leave gaps. There is no reproduction or patch application.
4. [generation.py](../backend/src/repomind/generation.py) constrains the local response to a JSON schema with an enum of backend IDs. The worker rejects incomplete streams, foreign IDs, unexpected fields, unsafe content, unsupported explicit numeric or identifier details and summaries without lexical support. Before publication, re-read every retained range and verify its path and SHA-256. The evidence endpoint checks again. **Coordinate checks do not establish entailment.** A valid citation can accompany a misleading diagnosis. See the [claim review](AGENT_RESULTS.md).

### Observations separate from the model

The resumed evidence-v2 policy requires explicit range endpoints and checks case-sensitive whole identifiers or the qualified declaration retained with an excerpt. For a neighbor found by reverse lookup the path starts at the importer and ends at the imported file. The search ranking, prompt and generator are unchanged. The [original comparison](AGENT_RESULTS.md) remains available as evidence-v1.

For an investigation, `failure_branches` examines consecutive lines within selected context only. A Python if or elif followed by a more indented raise, or a JS/TS family if followed by throw, supplies a possible condition and exception. A literal case-insensitive match for the separately submitted error on the exception line ranks first. Equal matches preserve context and line order. The top three leads refer to the verified excerpt by ID and line numbers. Matching declaration names from other selected excerpts provide navigable checks on the condition. No new source text enters the checkpoint or result.

The UI presents this evidence before model suggestions. A missing substring may reflect a dynamic message or a different branch. Matching names can refer to different implementations. Multiline conditions, indirect exceptions, strings, comments and aliases can defeat this heuristic. Compare passing and failing inputs before treating a suggestion as actionable. The model can misread the very condition shown beside its output.

## Budgets, failure and recovery

The default limits are 8 tool reservations, 12 planning rounds, graph recursion limit 45, two generator attempts across retries, 35 seconds per generation and 105 seconds from the initial execution checkpoint. The provider counts the serialized prompt locally and reserves 180 output tokens inside 2,048 tokens. A long prompt can fail even under the byte budget. A socket stall can delay cancellation observation until a timeout. The caller can cancel immediately in PostgreSQL. Terminal publication remains fenced.

[ingestion.py](../backend/src/repomind/ingestion.py) owns claim, dispatch, retries and final states. The 45-second lease and attempt epoch fence writes. On a retry the worker reloads the original deadline and counters, marks unfinished actions interrupted, rechecks scope and reconstructs excerpts. Completed calls are skipped. A reserved operation can cost budget even if interrupted. Transient provider outages may retry once. No partial answer is published. A new explicit run can follow a terminal failure.

[assistant.py](../backend/src/repomind/assistant.py) rechecks session and scope on each stream read. Progress frames are replaceable snapshots. Only after terminal validation does the browser receive numbered summary fragments of up to 48 characters. The client reconnects with Last-Event-ID and reads the saved turn for definitive status. A disconnect leaves the job running. Authentication expiry or membership revocation closes access. A partial preview has no final label. Conversation cache entries are scoped by user and cleared on session changes. All model text renders as escaped text.

## Troubleshooting

- If the panel is absent, check membership and publish a search index on the selected snapshot. An older conversation stays on its original snapshot.
- For unavailable generation, verify the pinned file with the fetcher and start the assistant profile. CPU model loading and hash verification take time. The other workspace functions remain usable.
- For a conflict, check for an active repository job or a reused idempotency key with different parameters. A 422 can mean screened content or an invalid query. Do not weaken the filter to submit secrets.
- For an abstention, name the declaration, narrow the path or inspect the retrieved evidence. For a failed or interrupted run, check the saved status and worker health before submitting another command. Never interpret a suggested change as verified.
