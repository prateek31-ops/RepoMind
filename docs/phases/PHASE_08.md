# RepoMind — Phase 8: Focused GitHub and MCP Integration

Phase 7 is approved.

Current checkpoint:
- Latest commit: c4a62f6.
- 224 regression tests passed.
- Seven main application services healthy.
- Main application running the latest verified implementation.
- Change-impact analysis and read-only diff review implemented.

Read AGENTS.md, PLAN.md, PROGRESS.md and the relevant implementation documents.

Save this specification in docs/phases/PHASE_08.md for interruption recovery.

Work autonomously. I am in build mode and do not require programming explanations.

## 1. GitHub integration

Extend the existing bounded GitHub acquisition infrastructure to support:

- Importing public pull requests using validated GitHub identifiers or URLs.
- Retrieving PR metadata, base and head commit identifiers, changed files and available diffs.
- Passing actual PR changes into the existing review and impact-analysis engines.
- Retrieving public GitHub issues and passing their descriptions into the existing investigation workflow.
- Handling pagination, rate limits, unavailable diffs and inaccessible commits.
- Preserving commit-specific source evidence and authorization.

Support securely configured authentication only where necessary.

Do not require a GitHub token for functionality that works anonymously.

Never expose credentials in logs, API responses or model inputs.

Keep all integration read-only. External review publication is deliberately deferred to avoid unnecessary complexity and permissions.

## 2. MCP server

Implement a minimal functional Model Context Protocol server using an appropriate compatible SDK and supported transport.

Expose existing repository intelligence capabilities through validated read-only tools:

- search_code
- find_symbol
- read_source_range
- get_dependencies
- analyze_impact

Reuse existing backend services.

Ensure:
- Explicit repository and snapshot scope.
- Repository authorization.
- Restricted and appropriately scoped credentials.
- Input validation.
- Bounded output and execution.
- Accurate source citations.
- No arbitrary filesystem access.
- No shell execution.
- No source modification.
- No access to unrelated repositories.

Verify actual tool discovery and invocation using a compatible MCP client or protocol-level integration test.

Provide concise configuration examples for using RepoMind from a compatible external AI assistant.

Do not implement an unnecessary custom MCP client, multi-agent infrastructure or separate public-facing service unless essential.

## 3. Frontend

Integrate the GitHub features into the existing workspace.

Allow users to:
- Enter a supported public GitHub PR URL.
- Retrieve real PR details.
- Initiate the existing review workflow.
- Enter a public GitHub issue URL.
- Start an evidence-assisted investigation.
- View relevant commit identifiers and source evidence.

Provide appropriate loading, error and permission states.

Add a concise integration settings page or documentation for MCP connectivity, if needed.

Do not redesign the entire frontend during this phase.

## 4. Verification

Use the existing reusable isolated testing environment.

Add targeted tests for:
- GitHub URL validation.
- PR and issue retrieval.
- Diff and commit mapping.
- Rate-limit handling.
- MCP tool discovery.
- Actual MCP tool invocation.
- Authorization and snapshot isolation.
- Invalid tool arguments.
- Resource limits.
- Credential protection.

Where network access permits, verify one real public GitHub pull request and one public issue.

Clearly distinguish successful source acquisition from a complete end-to-end review.

Run targeted tests during implementation and one complete regression suite at completion.

The Phase 7 controlled evaluation predates its final correctness fixes. Replay the compact Phase 7 evaluation against the current implementation if practical, rather than treating the earlier results as final.

## 5. Credit conservation

Keep this phase narrowly scoped.

- No new databases or unnecessary infrastructure.
- No additional AI models.
- No external review publication.
- No mandatory paid services.
- No unrelated refactoring.
- No repeated historical benchmarks.
- No unnecessary full container rebuilds.
- No additional enterprise authentication systems.
- Concise documentation updates.
- Commit verified milestones.

Preserve all existing application data, Docker volumes, models, backups and security controls.

Update only affected main application services to the verified implementation.

Stop isolated test services after verification.

## Completion report

Provide:
1. Implemented GitHub functionality.
2. Actual MCP functionality and invocation results.
3. Frontend integration.
4. Real GitHub verification results.
5. Actual regression test results.
6. Known limitations.
7. Git commits.
8. Application health.
9. Exact integration and startup instructions.

Do not push remotely, publish external comments or deploy publicly.

Stop after Phase 8. Do not start Phase 9.
