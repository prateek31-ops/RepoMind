# 10 · Two different trust boundaries

**Prerequisites** — Modules 03 and 09, HTTP and standard streams.

**Goal** — Trace two kinds of authority across process boundaries. Watch [CS50 Web · Scalability and Security](https://cs50.harvard.edu/web/weeks/8/) for background, then trace this project from memory.

```text
SDK → stdio → validated arguments → scoped grant → shared API → bounded result
```

## Concepts and implementation

[GitHub](../../backend/src/repomind/sources.py) uses fixed destinations and bounded downloads. [github.number](../../backend/src/repomind/github.py) recognizes the configured repository and item type. `fetch` verifies public visibility, screens issue text or collects PR files and checks commit consistency. `load` reauthorizes after network I/O. A proposed patch requires the selected merge base and reconstructed blob checks. A listing can be useful even when the diff is withheld.

The [stdio server](../../mcp/server.mjs) validates arguments and calls the loopback API. [grant and invoke](../../backend/src/repomind/mcp_tools.py) associate a fingerprint with an expiring session, repository, snapshot and index. The API checks live ownership and token state. Redis loss invalidates grants. A token gives a client read access to source, so keep it outside prompts and logs.

The SDK [check](../../mcp/check.mjs) exercises `find_symbol`, `search_code`, `read_source_range`, `get_dependencies` and `analyze_impact`. Using one API avoids a second authorization implementation but makes the adapter dependent on its availability.

## Interview check

**What happens if a grant outlives membership?** The next protected read still checks live authority. Revoking access cannot recall previously delivered text.

## Practice

Compare the SDK checks with [integration tests](../../backend/tests/test_phase8.py). Trace a token revocation and a merge-base mismatch without issuing a real token.

**Ready to move on when** — Explain why an MCP client cannot rely on a repository UUID alone and how a successful PR fetch can still produce no reviewable patch.

[Official reference · MCP architecture](https://modelcontextprotocol.io/docs/learn/architecture) · [Roadmap](00-LEARNING-ROADMAP.md) · [Next module](11-FRONTEND-ARCHITECTURE.md)
