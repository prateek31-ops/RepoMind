# 12 · Boot and verify a local stack

**Prerequisites** — Modules 01 and 04, processes, ports and volumes.

**Goal** — Isolate a failed dependency using three probes. Watch [CS50 Web · Testing, CI/CD](https://cs50.harvard.edu/web/weeks/7/) for background, then trace this project from memory.

```text
PostgreSQL → migrator → API and worker → web proxy → operator probe
```

## Concepts and implementation

[compose.py](../../infra/compose.py) creates a random credential file once and runs Docker Compose from the checkout root. [compose.yaml](../../compose.yaml) pins service images and separates networks. PostgreSQL initializes roles on first volume creation. The migrator runs to head after database health. Redis health and successful migration gate the API and worker. Web waits for API readiness.

A healthy HTTP process does not prove a job can finish. [smoke.main](../../infra/smoke.py) checks liveness, readiness and the web proxy, then asks the API container to run the [probe](../../backend/src/repomind/probe.py). Follow `worker.process_probe` to the persisted result. The optional semantic and assistant profiles keep the default install light. Cached images save time but may contain older source.

Use [deployment](../DEPLOYMENT.md) and [testing](../TESTING.md) for exact commands. Keep fixture mounts and wildcard grants confined to QA. The local Vite server and unverified accounts are unsuitable for a public endpoint.

## Interview check

**Why can Docker show a successful exited service?** The migration command is finite. A zero exit permits dependent services to start. Check schema currency separately.

## Practice

Validate configuration with `python infra/compose.py config --quiet`. Read `ps -a` via the helper. Explain why an exited migrator with code zero is expected. Do not print expanded configuration.

**Ready to move on when** — Diagnose a ready API with a pending probe, a missing model mount and a failed migration separately. Name both items needed to keep access to the database after a restart.

[Official reference · Compose startup order](https://docs.docker.com/compose/how-tos/startup-order/) · [Roadmap](00-LEARNING-ROADMAP.md) · [Next module](13-BENCHMARKS-AND-TRADEOFFS.md)
