# 0004 · Agent authority and model access

Accepted for design on 2026-12-12.

Repository text can contain adversarial instructions. Use one bounded LangGraph state machine with typed, read-only tools. The application supplies identity and snapshot scope and checks every invocation. Separate autonomous agents would duplicate context and complicate budget enforcement and audit.

Keep local models as the default. External inference requires explicit repository opt-in and a configured provider. No automatic cloud fallback. Treat embeddings as model calls too. Enforce a final secret check before each call and withhold uncertain inputs.

The review workflow produces drafts only. A separate service verifies a human approval bound to the final content and commit before a write. This adds a user step while keeping external credentials and side effects outside the model's reach. See [security](../SECURITY.md).
