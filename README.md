# RepoMind

[Walk through ItsDangerous](docs/DEMO.md) from search to a cited answer and a change review. Explore [GitHub and MCP integration](docs/INTEGRATIONS.md) or open [saved evaluation results](http://127.0.0.1:5173/results) with the app running.

RepoMind traces code changes to potential callers and tests. [Change review](docs/decisions/0011-review.md) compares analyzed snapshots or checks a pasted diff without writing to the repository. Explore Python, JavaScript, JSX, TypeScript and TSX declarations, search by keyword or vector, and investigate questions and pasted bug reports with the [local assistant](docs/ASSISTANT.md).

![RepoMind workspace after indexing ItsDangerous](docs/screenshots/workspace.png)

## Run locally

Start Docker Desktop in Linux container mode. Use a terminal in the repository root with Python 3.12 or newer. The helper uses only the standard library on the host. Application Python runs inside Linux containers.

```powershell
python infra/compose.py config --quiet
python infra/compose.py up -d --build --wait --wait-timeout 120
python infra/smoke.py
```

The default startup supports lexical indexes without downloading a model. To enable the private CPU encoder, run these commands in the same terminal.

```powershell
python backend/inference/model.py
python infra/compose.py --profile semantic up -d --build --wait --wait-timeout 120
python infra/smoke.py
```

For the full local assistant use the two private model services. Existing model files are verified and reused. See [hardware and model selection](docs/decisions/0010-assistant.md) and [measured limitations](docs/AGENT_RESULTS.md).

```powershell
python backend/inference/model.py
python infra/generator.py
python infra/compose.py --profile semantic --profile assistant up -d --build --wait --wait-timeout 150
python infra/smoke.py
```

Open [System status](http://127.0.0.1:5173), [API docs](http://127.0.0.1:8000/docs) or [readiness](http://127.0.0.1:8000/health/ready). The smoke check requests a real Celery task. Refresh the page to see its result.

## Use your workspace

1. [Create an account](http://127.0.0.1:5173/register) with a valid email and a 15–128 character passphrase containing at least four distinct characters. No email is sent and addresses are unverified.
2. Sign in and open [Repositories](http://127.0.0.1:5173/repositories). Choose **Add repository** and enter a public GitHub HTTPS URL. The application validates its shape offline. Local IDs require an operator allowlist.
3. Open the repository. Enter a branch or leave it blank to use the configured or source default. Choose **Start ingestion**. For a small public example use `https://github.com/octocat/Hello-World`. The worker checks public visibility without credentials. Large imports can exceed the anonymous request budget.
4. Review the job and its attempts. Choose a completed snapshot and navigate the file tree. Repeating the same commit and policy reuses the snapshot. Source is displayed as plain text. No imported code runs.
5. Choose **Analyze snapshot**. Search symbols by name or kind, click a result to open the exact source line, or choose a file and open **File outline**. Inspect imports and diagnostics. Use **Graph** to select a file, direction, relationship and depth. An analysis failure leaves source available.
6. In **Code search**, choose **Build hybrid index** with the encoder online or **Build lexical index** for BM25. Search for an identifier or behavior, choose a mode and narrow by path, declaration, language or test inclusion. **Allow BM25 fallback** lets a dense search return labeled keyword results when the encoder fails. **Source link** opens a pinned citation. **Evaluation** compares four modes on the saved reference corpus. Similarity measures ranking, never factual certainty.
7. As owner or maintainer, open **Repository assistant** below the index. Ask a self-contained question or choose **Investigate an issue** and paste a symptom and optional error without credentials. Inspect the timeline and open each citation. The assistant separates source observations from generated interpretation and static issue hypotheses. History is private to your account and snapshot. The small model can give incorrect answers even with valid citations.
8. In **Change review**, owners and maintainers can paste a unified diff against the selected base or choose another analyzed snapshot as head. **Run review** shows potential risks by severity. Expand a changed file to trace direct and indirect imports and suggested tests. Select evidence to inspect a line. Optional local AI can interpret one finding. No PR is fetched or published.
9. To share a record, ask the other user to copy their account ID from their workspace. Confirm it independently before granting a role. Every member can see retained source history. Only owners can grant access or archive the record.

The local stack accepts loopback HTTP and registration. Do not expose it externally. For upgrades, preserve the credential file and volume and follow the [deployment guide](docs/DEPLOYMENT.md).

## Stop the stack

```powershell
python infra/compose.py ps -a
python infra/compose.py --profile semantic --profile assistant stop
```

Use the same up command to resume. The helper generates local credentials outside the checkout on first use. Preserve them with the database volume. No model, external account or paid service is required.

## Project guide

- [Phase 6 verification report](docs/phases/PHASE_06_VERIFICATION.md) · [Assistant workflow](docs/ASSISTANT.md) · [Answer quality and benchmarks](docs/AGENT_RESULTS.md)
- [Retrieval algorithms](docs/RETRIEVAL.md) · [Evaluation and failure analysis](docs/EVALUATION.md)
- [Syntax and dependency guide](docs/SYNTAX.md) · [Ingestion and recovery](docs/INGESTION.md) · [Measured synthetic benchmarks](docs/BENCHMARKS.md)

- [Setup, configuration and troubleshooting](docs/DEPLOYMENT.md) · [Test commands](docs/TESTING.md) · [Verified progress](PROGRESS.md)
- [Scope](docs/PROJECT_SPEC.md) · [Plan and acceptance criteria](PLAN.md) · [Contributor instructions](AGENTS.md)
- [Architecture](docs/ARCHITECTURE.md) · [Database](docs/DATABASE_DESIGN.md) · [API](docs/API_CONTRACTS.md)
- [Security boundaries](docs/SECURITY.md) · [Decision records](docs/decisions/README.md)
