# 0010 · Bound the workflow and isolate CPU generation

Accepted for the local Phase 6 scope on 2026-12-14. Implements [0004](0004-authority.md). See the [workflow](../ASSISTANT.md) and [measurements](../AGENT_RESULTS.md).

## Decision

Use [LangGraph 1.3.3](https://pypi.org/project/langgraph/1.3.3/) with explicit conditional edges and an application checkpoint under the existing PostgreSQL lease. A second independent checkpoint writer could commit state after a cancelled attempt. One deterministic planner chooses actions. The model has no dispatcher. This makes the workflow reproducible with a scripted provider and keeps the authority boundary outside generation. The [graph API](https://docs.langchain.com/oss/python/langgraph/graph-api) supports the typed state, cycles and conditional routing used here.

The host reported 8,254,788 KiB physical memory, 876,656 KiB initially free and about 243 GB free disk. Docker reported 4,037,820,416 bytes and 12 logical CPUs. Keep both embedding and generation weights outside the application processes. Use the [llama.cpp HTTP server](https://github.com/ggml-org/llama.cpp/tree/master/tools/server) directly for GGUF loading, tokenization, constrained JSON generation, streamed timings and explicit CPU and memory limits. A separate model manager and another copy of the weights would add operational cost. Service settings and the immutable server digest live in [Compose](../../compose.yaml).

## Artifact comparison

These are upstream metadata comparisons. Only the selected artifact ran here. No relative quality or speed inference follows from parameter counts.

| Apache 2.0 instruction model | Revision | Q4_K_M bytes | Decision |
| --- | --- | ---: | --- |
| [Qwen2.5 Coder 0.5B](https://huggingface.co/Qwen/Qwen2.5-Coder-0.5B-Instruct-GGUF/tree/ebb2015119c907b064c512bf053e945850b5875f) | ebb2015119c907b064c512bf053e945850b5875f | 491400064 | Coding specialization at the smallest footprint considered |
| [Qwen2.5 0.5B](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/tree/9217f5db79a29953eb74d5343926648285ec7e67) | 9217f5db79a29953eb74d5343926648285ec7e67 | 491400032 | Comparable weight size, general purpose |
| [Qwen2.5 Coder 1.5B](https://huggingface.co/Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF/tree/f86cb2c1fa58255f8052cc32aeede1b7482d4361) | f86cb2c1fa58255f8052cc32aeede1b7482d4361 | 1117320768 | Weights alone exceed the chosen generation container budget |

The [fetcher](../../infra/generator.py) pins the exact file and hash and verifies existing bytes. The server independently checks the same hash, runs as a non-root UID, mounts one read-only file, drops capabilities, disables the UI and request logs and publishes no port. One slot, 2,048 tokens, three threads, 128-token batches, no context shift or prompt reuse, and an 880 MiB cgroup bound the cost. This is the deployed context budget. It deliberately constrains long-file reasoning. Greedy sampling, a fixed seed and a schema reduce output variability without guaranteeing factual accuracy or bit-identical CPU results. The model can miss negation, invent relationships or repeat symptoms. Prefer explicit uncertainty and direct access to observed lines.

## Phase 6.5 refinement

Use the [evidence-v3 planner](../ASSISTANT.md) to stop on sufficient context. Deterministic excerpts and static issue suggestions can survive a weak interpretation. Preserve their origin so readers can distinguish what was generated. The [comparison](../AGENT_RESULTS.md) measures the composite answer and discloses fallback counts. External runs use the approved configuration fingerprint as revision metadata. The provider's actual weight revision remains unknown.
