# 0007 · Checkout-free ingestion and publication

Accepted 2026-12-13. Refines [snapshot identity](0002-snapshots.md) and implements the [durable delivery requirement](0005-foundation.md).

## Acquisition

Use the GitHub REST API for [public repositories](https://docs.github.com/en/rest/repos/repos#get-a-repository), [branch lookup](https://docs.github.com/en/rest/branches/branches#get-a-branch), [commit trees](https://docs.github.com/en/rest/git/trees) and [individual blobs](https://docs.github.com/en/rest/git/blobs). Fetching immutable objects individually avoids running Git, materializing a working tree and downloading unchanged blobs. A bounded number of requests limits the size of public imports. We prefer an explicit failure to silently incomplete coverage. No archive or unrestricted clone fallback. Anonymous [GitHub limits](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api) can be shared across users.

For local sources the operator grants an account access to an opaque ID and mounts exactly that Git metadata directory read-only. The small Linux reader implements a restricted subset of [Git storage](https://git-scm.com/docs/gitrepository-layout) and [pack format](https://git-scm.com/docs/gitformat-pack). It does not invoke Git, follow alternates or load repository configuration. This trades wider compatibility for a smaller execution surface. SHA-256 repositories, linked worktrees and unusually large pack indexes require future support. Revisit a maintained library if it can satisfy the same bounded decompression and path constraints.

## Admission, delivery and retention

A partial unique index admits one active job per repository. A conflicting new submission returns 409. Retrying an identical command with its original key returns the original row. Keep the idempotency identity for the lifetime of that row, beyond the planned 24-hour minimum. Assign a monotonically increasing repository generation under the same lock as authorization. This serializes different branches too.

The job itself is the transactional outbox. A polling task in the API reserves a small batch of due IDs using [SKIP LOCKED](https://www.postgresql.org/docs/17/sql-select.html). The worker can be offline when the API commits. A reservation expires unless claimed. Renew a time-limited lease in short transactions. Fence every progress update and publication by attempt number. Cancellation commits immediately, and running computation stops at its next checkpoint. A [Celery hard deadline](https://docs.celeryq.dev/en/stable/userguide/workers.html#time-limits) provides a final bound.

Build in bounded process memory. No on-disk staging files or staging tables exist to sweep. A database transaction inserts the complete snapshot and immutable files, updates a branch pointer and finishes the attempt and job. A single commit makes the result visible. Cache hits update the pointer and job without re-enumeration. A snapshot records its original comparison baseline. Returning to an existing commit retains that original change summary. Audit commands and keep attempt history instead of a separate stream of progress events.

Excluded paths can themselves be sensitive. Persist only aggregate reasons. The immutable content key is repository plus SHA-256. Changed policy invalidates screening reuse even when identical bytes can share storage after screening. Snapshots and historical content currently persist until operator maintenance. Plan reference-aware cleanup before any long-running deployment.
