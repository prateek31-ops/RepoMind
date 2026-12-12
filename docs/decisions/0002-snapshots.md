# 0002 · Immutable snapshots and idempotency

Accepted for design on 2026-12-12.

A branch may move while a user follows a citation. Resolve the ref once and publish an immutable snapshot by swapping one branch pointer. A monotonically increasing branch generation fences stale completions, including force pushes. A changed parser, policy or embedding profile can require a fresh snapshot of the same commit.

Reuse sanitized content and derived artifacts only inside the repository and under matching fingerprints. Preserve a complete path manifest for each snapshot. Re-resolve graph edges against that manifest. Updating a mutable file table in place would make crash recovery and historical citations unreliable.

This consumes extra metadata and requires garbage collection. Keep active and referenced snapshots, expire abandoned staging data and test publication races. See [schema](../DATABASE_DESIGN.md).
