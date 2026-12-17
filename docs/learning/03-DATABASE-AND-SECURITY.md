# 03 · Identity, isolation and concurrent writes

**Prerequisites** — Module 02, transactions, joins and foreign keys.

**Goal** — Trace actor identity through a pooled database connection. Watch [CS50 SQL · Scaling](https://cs50.harvard.edu/sql/weeks/6/) for background, then trace this project from memory.

```text
cookie → session digest → actor → membership → scoped SQL → commit
```

## Concepts and implementation

Trace [identity.login](../../backend/src/repomind/identity.py) through password verification and session issuance. A browser carries an HttpOnly session cookie. [current](../../backend/src/repomind/security.py) checks its digest, expiry, revocation and active user. Browser mutations check the origin and CSRF proof. A session grants identity, while membership determines allowed operations.

`bind` uses transaction-local PostgreSQL settings. Read [init.sql](../../infra/init.sql) for separate migration and application roles and [the schema](../DATABASE_DESIGN.md) for row policies. A commit clears transaction-local state. Code doing slow work outside the transaction must bind and authorize again. `assistant.lookup` further restricts turns by actor, repository and snapshot.

[access](../../backend/src/repomind/repositories.py) checks membership, can lock the repository and rereads membership after waiting. Serializing grant changes simplifies concurrent owner checks but slows competing writers. Row-level security adds defense in depth while requiring careful role and connection-pool tests.

## Interview check

**Why check access again after inference?** The role can change while the connection is released. A fresh transaction needs its own identity and permission check.

## Practice

Make an owner, maintainer, viewer and outsider matrix for reading, reviewing and issuing an MCP grant. Check [membership](../../backend/tests/test_identity.py), [review permissions](../../backend/tests/test_review.py) and [MCP grants](../../backend/tests/test_phase8.py).

**Ready to move on when** — Explain the difference between a CSRF failure and a hidden repository. Trace how a reused database connection loses the previous actor and how a concurrent role change is handled.

[Official reference · PostgreSQL row security](https://www.postgresql.org/docs/17/ddl-rowsecurity.html) · [Roadmap](00-LEARNING-ROADMAP.md) · [Next module](04-REDIS-CELERY-AND-RELIABILITY.md)
