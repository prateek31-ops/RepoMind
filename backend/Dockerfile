FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64 AS base
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/app/src PATH="/app/.venv/bin:$PATH"
WORKDIR /app
RUN useradd --uid 10001 --create-home --shell /usr/sbin/nologin app

FROM base AS tooling
COPY --from=ghcr.io/astral-sh/uv@sha256:9e1afff0fa28872489c48436636abdb8b81f1a7cb4ad2052e73cb28b834f0027 /uv /usr/local/bin/
ENV UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never

FROM tooling AS deps
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked --no-dev --no-build

FROM deps AS test
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked --no-build
COPY --chown=app:app . .
ENV MYPY_CACHE_DIR=/tmp/mypy RUFF_CACHE_DIR=/tmp/ruff
USER app
CMD ["pytest", "-p", "no:cacheprovider"]

FROM tooling AS inference-deps
COPY inference/pyproject.toml inference/uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked --no-dev --no-build

FROM base AS inference
COPY --from=inference-deps /app/.venv ./.venv
COPY inference/*.py ./
ENV HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
USER app
CMD ["python","server.py"]

FROM base AS runtime
COPY --from=deps /app/.venv ./.venv
COPY alembic.ini ./
COPY migrations ./migrations
COPY src ./src
USER app
CMD ["uvicorn", "repomind.api:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--no-access-log", "--no-proxy-headers", "--timeout-graceful-shutdown", "15"]
