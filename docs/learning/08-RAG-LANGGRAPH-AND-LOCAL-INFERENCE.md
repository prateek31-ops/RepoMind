# 08 · Trace a grounded answer

**Prerequisites** — Module 07, typed state and conditional transitions.

**Goal** — Explain retrieval-augmented generation (RAG) through a single citation. Watch [3Blue1Brown · Transformers and embeddings](https://www.3blue1brown.com/lessons/gpt) for background, then trace this project from memory.

```text
question → scoped retrieval → selected excerpts → generation → citation gate → UI
```

## Concepts and implementation

Start with `assistant.submit` and [execute_agent](../../backend/src/repomind/agent.py). `Execution.plan` asks the deterministic `choose` function which evidence gap to fill. `gather` records an action and dispatches a validated [Call](../../backend/src/repomind/agent_tools.py). `assess` integrates the evidence and loops to planning. Follow the conditional transition to generation, abstention or publication. Save points let a new attempt check scope and resume.

LangGraph makes transitions explicit. It does not decide which repository is accessible. The planner has a 12-round ceiling, the default tool budget is eight, and a duplicate successful call is rejected. The [generation adapter](../../backend/src/repomind/generation.py) sends bounded material to the local Qwen 0.5B service. The supplied stack disables remote inference. Model output has no tool dispatch path.

`grounded` and evidence resolution restrict what can be cited. A claim can still misinterpret a valid excerpt. Read the [error analysis](../AGENT_RESULTS.md) before describing accuracy.

## Interview check

**What does a valid citation prove?** A checked reference locates evidence. Establishing that it supports the conclusion still requires reading the code.

## Practice

Trace the [timestamp observation](../screenshots/ask.png) backwards from its line range. Draw a second path where the evidence is missing. Find a rejection test in [test_agent.py](../../backend/tests/test_agent.py).

**Ready to move on when** — Explain where plan selection, tool permission, citation verification and factual judgment each occur. Identify a failure the citation gate cannot catch.

[Official reference · LangGraph Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api) · [Roadmap](00-LEARNING-ROADMAP.md) · [Next module](09-CHANGE-IMPACT-AND-PR-REVIEW.md)
