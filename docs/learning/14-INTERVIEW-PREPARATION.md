# 14 · Defend the design with evidence

**Prerequisites** — Modules 01–13. Read [the portfolio notes](../PORTFOLIO.md) and choose claims you can demonstrate.

**Goal** — Defend one claim under a changed assumption. Watch [CS50 Web · Scalability and Security](https://cs50.harvard.edu/web/weeks/8/) for background, then trace this project from memory.

```text
claim → code path → test or receipt → counterexample → limit
```

## Concepts and implementation

Start with `ingestion.claim`, follow `analysis.analyze` and `retrieval.retrieve`, then open a cited range. Use the questions below for a closed-book round. Answer from memory before checking the links.

**Why use PostgreSQL for both vectors and permissions?** [Index publication](../../backend/src/repomind/indexing.py) can associate vectors with the correct version under the same database scope. Exact scans are simple at this size. At much larger scale measure filtered latency and relevance loss before considering approximate indexes.

**How do you prevent two owners from simultaneously removing the last owner?** [Repository management](../../backend/src/repomind/repositories.py) coordinates writers with a repository lock. Recheck the member state after waiting. A count read outside this serialized section could be stale.

**What if a worker dies after reading a commit?** [Claim and recovery](../../backend/src/repomind/ingestion.py) rely on durable state and expiring attempts. A retry can use a persisted commit. A stale attempt cannot publish through a newer fence. Work can be repeated.

**What is the cost of impact analysis?** [Traversal](../../backend/src/repomind/intelligence.py) explores the bounded reachable subgraph. In memory BFS is linear in visited vertices and inspected edges. Database round trips, caps and truncation affect observed results.

**Why did hybrid lose to vector ranking?** [Fusion](../../backend/src/repomind/ranking.py) can promote lexical matches above relevant semantic hits. The scores show the outcome on this dataset. Establishing the precise cause requires per-query inspection.

**Can a code comment instruct the model to change files?** [Execution.gather](../../backend/src/repomind/agent.py) dispatches only validated reads chosen by application logic. Malicious text can still mislead an interpretation. The model has no write tool.

**How would you diagnose a plausible yet wrong answer?** Compare the frozen source, ranked chunks, chosen evidence and final statement in order. Distinguish a retrieval miss from interpretation error. Read the failing cases in [the evaluation](../AGENT_RESULTS.md).

**What did AI contribute?** State that AI assisted implementation, testing and documentation. Describe only the decisions and checks you personally reviewed. Demonstrate understanding with a concrete trace.

## Interview check

**What would you measure before adding workers?** Measure queue delay, database connections, model contention and memory under concurrent demand. A sequential timing cannot size the pool.

## Practice

**Why accept a job before its results exist?** A 202 lets the client poll while the worker computes. Preserve the idempotency key on retry. Check the job’s terminal state and verify the snapshot before using any evidence.

**What would you test if every answer lost its citations?** Use a known fixture and inspect the ranked chunks, selected spans and [reference resolver](../../backend/src/repomind/agent_tools.py). Test valid, wrong-snapshot and out-of-range spans separately before blaming generation.

**How would you move beyond Docker Desktop?** Replace the development web server, plan TLS and identity verification, isolate outbound access, budget model memory, test restore and enforce retention. Measure queue wait and service time separately before increasing concurrency.

Record a two-minute walkthrough. Ask a peer to interrupt at a random stage and ask what could fail there.

**Ready to move on when** — Answer one question in each area with a code location, a tradeoff and a falsifiable claim. Avoid presenting a proposed scale change as implemented.

[Official reference · PostgreSQL locking](https://www.postgresql.org/docs/17/explicit-locking.html) · [Roadmap](00-LEARNING-ROADMAP.md) · [Next module](15-HANDS-ON-EXERCISES.md)
