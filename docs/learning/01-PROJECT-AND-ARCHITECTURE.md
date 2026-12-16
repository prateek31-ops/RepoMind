# 01 · From a branch to an answer

**Prerequisites** — Module 00 and the difference between an HTTP request and a queued command.

## Concepts and implementation

Read [Compose](../../compose.yaml) alongside [the architecture](../ARCHITECTURE.md). Start at `api.create_app` and find the registered routers and lifespan. [browsing.py](../../backend/src/repomind/browsing.py) admits work for a repository. [ingestion.dispatch](../../backend/src/repomind/ingestion.py) reserves due jobs, sends IDs through Redis and [worker.ingest](../../backend/src/repomind/worker.py) calls `execute`. Different job fields select acquisition, parsing, indexing or an assistant turn.

PostgreSQL keeps source, permissions and work state close enough to publish a result in one transaction. Redis lets a slow operation leave the HTTP request. This costs a relay, retry logic and delayed visibility. A search against an existing index follows [search.run_search](../../backend/src/repomind/search.py) instead. It need not rebuild anything.

A branch can move while an answer remains open. Persisting an immutable commit and file association lets a reader inspect the same lines later. This also incurs a storage cost for retained history.

## Practice

Sketch the network hops for ingestion and an existing keyword search. Circle every component that sees source bytes. Cross out the two model services.

**Ready to move on when** — Explain why keyword search still works and why a successful HTTP job submission does not prove a snapshot exists.

[Official reference · Compose application model](https://docs.docker.com/compose/intro/compose-application-model/) · [Roadmap](00-LEARNING-ROADMAP.md) · [Next module](02-BACKEND-AND-APIS.md)
