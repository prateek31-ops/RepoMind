# 11 · Keep evidence tied to the right user

**Prerequisites** — Module 02, React state, promises and browser focus.

**Goal** — Connect a React selection to the correct cached evidence. Watch [CS50 Web · User Interfaces](https://cs50.harvard.edu/web/weeks/6/) for background, then trace this project from memory.

```text
session → query key → snapshot selection → file and line → focus return
```

## Concepts and implementation

Start at [App](../../web/src/main.tsx). Follow [Details](../../web/src/Workspace.tsx) into [Ingestion](../../web/src/Ingestion.tsx), `Snapshot` and [Intelligence](../../web/src/Intelligence.tsx). Distinguish local selection state from TanStack Query's cached repository responses. Read a query key and identify which part makes it account-specific. `api` in [client.ts](../../web/src/client.ts) adds CSRF proof to authenticated requests. `switchSession` removes repository queries and notifies other tabs.

[Search](../../web/src/Search.tsx) and [Assistant](../../web/src/Assistant.tsx) pass evidence through navigation callbacks. The snapshot records the active element so returning to evidence can restore focus. [Sections](../../web/src/Sections.tsx) tracks the available panels and scroll position. [Results](../../web/src/Results.tsx) uses bundled aggregates so it can render without an account.

Short cache lifetimes help avoid stale views but cause extra reads. Removing a button improves usability, while server authorization must independently deny forbidden actions.

## Interview check

**Should one repository denial sign the user out everywhere?** A repository can become inaccessible while the session remains valid. Hide denied results and keep unrelated authorized navigation usable.

## Practice

Follow the pinned search test in [identity.spec.ts](../../web/e2e/identity.spec.ts). Predict focus after Return to evidence and after choosing Analysis on the mobile selector. Find the assertions.

**Ready to move on when** — Distinguish losing a session from losing access to one repository. Explain which cached data must disappear and why feedback must work without color.

[Official reference · TanStack Query keys](https://tanstack.com/query/latest/docs/framework/react/guides/query-keys) · [Roadmap](00-LEARNING-ROADMAP.md) · [Next module](12-DOCKER-TESTING-AND-DEPLOYMENT.md)
