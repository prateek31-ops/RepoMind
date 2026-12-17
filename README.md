# RepoMind

**Which files depend on this code, and what might break if I change it?** RepoMind indexes a Git commit locally so you can search definitions, trace imports, investigate an issue and review a proposed change against the same source lines.

[Interview demo](docs/DEMO.md) · [Measured results](#measured-results) · [Quick start](#quick-start) · [Portfolio](docs/PORTFOLIO.md) · [Study guide](docs/learning/00-LEARNING-ROADMAP.md) · [v1.0.0 notes](docs/v1.0.0.md)

![ItsDangerous snapshot with 47 included files and 311 symbols in the RepoMind workspace](docs/screenshots/workspace.png)

## Follow a change

1. Import public GitHub history one branch snapshot at a time or use an approved local Git source. The worker reads committed objects, screens paths and content, and reuses unchanged data. It never executes imported code.
2. Explore Python, JavaScript, JSX, TypeScript and TSX with Tree-sitter. Follow import paths and cycles, inspect unresolved edges and jump from search hits to pinned source.
3. Ask a question or investigate a pasted report or public GitHub issue. A bounded LangGraph workflow gathers evidence through read-only tools. The UI separates observations from generated interpretations.
4. Compare analyzed snapshots, paste a unified diff or import a compatible public PR. Inspect potential consumers, suggested tests and static findings. Reviews stay local. Five [MCP tools](docs/INTEGRATIONS.md) expose scoped reads to a stdio client.

![Local assistant showing the source observation and exact citation for get_timestamp](docs/screenshots/ask.png)

[Issue investigation](docs/screenshots/investigate.png) · [Pinned source](docs/screenshots/source.png) · [Mobile search](docs/screenshots/mobile-search.png) · [Desktop results](docs/screenshots/results.png) · [Mobile results](docs/screenshots/mobile-results.png) · [Pallets source notice](docs/screenshots/ITSDANGEROUS-LICENSE.txt)

## Architecture

```mermaid
flowchart LR
    UI["React + TypeScript / Vite"] -->|HTTP and events| API["FastAPI"]
    Client["MCP client"] -->|stdio| Adapter["Node adapter"] -->|scoped HTTP| API
    API -->|sessions, jobs, reads| DB[("PostgreSQL 17 + pgvector")]
    API -->|relay and rate limits| Redis[("Redis 8")]
    Redis -->|job ID| Worker["Celery worker"]
    Worker -->|manifests, syntax, indexes, runs| DB
    Worker -->|read only| Sources["GitHub / approved Git objects"]
    API -->|public issues and PRs| GH["GitHub API"]
    Worker --> Models["Optional CPU services · MiniLM and Qwen"]
    API --> Models
```

SQLAlchemy and Alembic manage durable state. PostgreSQL row policies complement session and repository checks. Redis transports work, while persisted attempts and expiring leases let the worker recover. The web client uses TanStack Query. See [architecture](docs/ARCHITECTURE.md), [data model](docs/DATABASE_DESIGN.md), [API contracts](docs/API_CONTRACTS.md) and [decisions](docs/decisions/README.md).

## Quick start

Use PowerShell in the checkout root with Git, Python 3.12+ and Docker Desktop running Linux containers through [WSL 2](https://docs.docker.com/desktop/features/wsl/). First builds need internet access. The smallest tested host had a Ryzen 5 4600H, 8 GB RAM and a 3.76 GiB Docker VM. Smaller configurations are unverified. No GPU, paid API or GitHub account is required.

**Base stack** supports ingestion, analysis, keyword search and static review.

```powershell
python infra/compose.py config --quiet
python infra/compose.py up -d --build --wait --wait-timeout 200
python infra/smoke.py
```

The helper creates credentials outside the checkout. Compose initializes pgvector and runs Alembic before starting the application. Keep the password file and database volume together. Existing installations should follow the [backup and upgrade guide](docs/DEPLOYMENT.md) before changing versions.

**Optional local inference** uses an AVX2-capable x86-64 CPU. For the full experience run the following from a fresh checkout or after base startup. The scripts validate pinned SHA-256 hashes and reuse cached files. For embeddings alone omit the generator command and the assistant profile.

```powershell
python backend/inference/model.py
python infra/generator.py
python infra/compose.py --profile semantic --profile assistant up -d --build --wait --wait-timeout 200
python infra/smoke.py
```

Open [the app](http://127.0.0.1:5173/register), register with a passphrase of 15 to 128 characters with at least four distinct characters, sign in and add `https://github.com/pallets/itsdangerous`. Choose **Start ingestion → Analyze snapshot → Build hybrid index** (or **Build lexical index**). Search for `TimestampSigner`, open the source, then ask “What does get_timestamp() return?” with inference enabled. The [walkthrough](docs/DEMO.md) includes a boundary change, an offline fixture and MCP checks.

For subsequent starts with cached full-stack images and unchanged source, use the first two commands. The last command stops the stack and retains data.

```powershell
python infra/compose.py --profile semantic --profile assistant up -d --no-build --wait --wait-timeout 200
python infra/smoke.py
python infra/compose.py --profile semantic --profile assistant stop
```

## Measured results

| Question | Saved result | Scope |
| --- | --- | --- |
| Does reuse help? | [6.68× faster ingestion](evals/phase3.json) by mean worker time | Two synthetic trials, 1,000 files, 50 changed |
| How much embedding work remained? | [40 new vectors, 1,160 reused](evals/phase5-edits.json) (96.7% reuse) | Two 1,200-chunk trials with 40 edited files |
| Which ranking worked best? | [Recall@10](docs/EVALUATION.md) of 58.4% BM25, 91.8% vector, 85.1% hybrid, 80.7% hybrid with graph | 77 answerable of 84 queries, 68 synthetic and 16 public overall |
| Did the revised agent use fewer tools? | [234 → 89 calls](docs/AGENT_RESULTS.md), median run time 5.26 → 3.98 s | Same 32 synthetic tasks, one pass per version |
| Did static review match expectations? | [37/37 impact labels and 21/21 findings](evals/phase8-changes.json) | 14 authored scenarios on two fixtures |

Recall measures how much relevant material the ranking finds. Citation checks verify that referenced lines exist and match. Answer quality asks whether the explanation is right. All 30 revised agent citations resolved, while AI review credited 17 of 26 answerable tasks. No independent human grading was performed.

## Verify and understand the limits

```powershell
python -m unittest discover -s tests
```

These offline checks validate documentation and saved evidence. Follow [Testing](docs/TESTING.md) for isolated database, native inference, TypeScript, Vitest and Playwright checks. See [release verification](docs/RELEASE.md) and [changelog](CHANGELOG.md).

- Local portfolio build with a development web server. Keep it on loopback. Email is unverified and historical snapshots accumulate. See [security](docs/SECURITY.md).
- GitHub imports are public and request-limited. Secret screening and prompt screening are heuristic. Use only authorized data.
- Static edges and review rules can miss runtime behavior. The small CPU model can abstain or be wrong. Inspect the source before acting.
- AI-assisted development is documented in the [portfolio notes](docs/PORTFOLIO.md).

## License

RepoMind is available under the [MIT License](LICENSE). Copyright © 2026 Prateek Suthar. See [third-party notices](THIRD_PARTY_NOTICES.md) for screenshot attribution and the separate terms for dependencies, models and services.
