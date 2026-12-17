# 02 · Trace an authenticated API call

**Prerequisites** — Module 01, HTTP methods, status codes and Python annotations.

**Goal** — Predict acceptance at each HTTP boundary. Watch [CS50 Web · Scalability and Security](https://cs50.harvard.edu/web/weeks/8/) for background, then trace this project from memory.

```text
bytes → request schema → authenticated actor → repository scope → command
```

## Concepts and implementation

Find `create_app` and `problem` in [api.py](../../backend/src/repomind/api.py). Follow `BodyLimit` and the `DB` and `Actor` dependencies in [security.py](../../backend/src/repomind/security.py). The body middleware counts received bytes, including streamed chunks, up to 65,536 bytes. Pydantic validates request shapes. FastAPI dependencies reuse request-scoped objects so different handlers can share principal and transaction setup.

In [browsing.py](../../backend/src/repomind/browsing.py) follow `scope` to `repositories.access` and `snapshot` to a pinned version. Look for `Idempotency-Key` on commands. A UUID identifies a retryable intent. It is separate from a session or a commit hash. In [assistant.py](../../backend/src/repomind/assistant.py), `stream` commits before waiting, then `refresh` opens a new session and rechecks access. This costs repeated queries but avoids holding locks across a long stream.

Use [the contracts](../API_CONTRACTS.md) to distinguish invalid data, missing authentication, hidden resources and a conflicting state.

## Interview check

**Can a client retry a lost response safely?** Reuse the idempotency key for the same command. A fresh key represents another intent and still faces admission limits.

## Practice

Compare GET /me and GET /me?optional=true in `test_optional_session_probe`. Predict the outcome with no cookie, a bad cookie and a valid login.

**Ready to move on when** — Predict 401 versus nullable 200 correctly, identify the dependency that checks writes, and explain why the UI cannot authorize a request.

[Official reference · FastAPI dependencies](https://fastapi.tiangolo.com/tutorial/dependencies/) · [Roadmap](00-LEARNING-ROADMAP.md) · [Next module](03-DATABASE-AND-SECURITY.md)
