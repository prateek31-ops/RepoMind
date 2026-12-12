# 0006 · Browser identity and repository boundaries

Accepted 2026-12-12 for Phase 2.

## Session choice

The browser already reaches the API through a same-origin proxy. We chose opaque, database-backed sessions over self-contained access and refresh JWTs. Every protected call requires a live database membership check anyway. A server lookup also makes logout and revocation effective on the next request, without long-lived client claims or a refresh-token family. Costs include a database read per request, CSRF defenses and an explicit outage policy.

Generate a new 32-byte random session secret on login. Store only SHA-256 of that high-entropy value. Derive a separate CSRF value with HMAC-SHA256 keyed by the raw session secret and a fixed domain label. This replaces the planned csrf_digest column. The browser can reacquire the CSRF value through /me after a reload. A database dump cannot be used directly as a session cookie. Passwords have much less entropy and use salted Argon2id.

Registration is self-service only when enabled. Local Compose opts in, superseding the initial operator bootstrap assumption for this phase. The first account has no privileged application role. Registration and duplicate requests for valid inputs take the password hashing path and return the same accepted response. Email is an unverified login identifier. Owners grant access by an independently confirmed account UUID. No email lookup or invitation service is exposed.

## Authorization choice

Use the name maintainer for the planned editor role. PostgreSQL stores each grant exactly once. The API checks current membership and action before responding. RLS adds protection if a query omits a scope predicate. A fixed-search-path SECURITY DEFINER function resolves only the transaction principal's role and avoids recursive membership policies. The runtime role cannot create schema objects or bypass RLS. The database trusts the application to set the transaction identity. This is not protection against stolen database credentials or arbitrary SQL execution.

An insert trigger atomically grants ownership to the repository creator. Ownership can be handed over by granting a second owner and then removing or demoting the first. This is two separately authorized operations, with no standalone transfer endpoint. The row lock, fresh role lookup and last-owner trigger prevent ownerless active repositories. Private analysis permissions never follow from the public status of a GitHub URL.

Metadata keys are separate 24-hour capabilities. They grant one GET operation and remain tied to the issuing owner. No refresh, write access, MCP audience, browser approval or key recovery. Disabling an account, archiving a repository or removing the relevant grant invalidates access.

## References

- [OWASP password storage](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html) and [authentication](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html)
- [OWASP session management](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html) and [CSRF prevention](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html)
- [PostgreSQL row security](https://www.postgresql.org/docs/17/ddl-rowsecurity.html) and [argon2-cffi API](https://argon2-cffi.readthedocs.io/en/stable/api.html)
