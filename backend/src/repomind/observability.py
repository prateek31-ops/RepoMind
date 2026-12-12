import json
import logging
from datetime import UTC, datetime
from time import monotonic
from uuid import UUID, uuid4

from fastapi import Request, Response
from opentelemetry import trace
from starlette.middleware.base import RequestResponseEndpoint

logger = logging.getLogger("repomind")
tracer = trace.get_tracer("repomind.api")


class SafeFormatter(logging.Formatter):
    """Serialize only explicitly selected fields, even for library exceptions."""

    def format(self, record: logging.LogRecord) -> str:
        event: dict[str, object] = {
            "at": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "source": record.name,
        }
        if record.name == "repomind":
            for field in (
                "event",
                "request_id",
                "route",
                "status",
                "elapsed_ms",
                "probe_id",
                "error_type",
            ):
                if hasattr(record, field):
                    event[field] = getattr(record, field)
        return json.dumps(event)


def configure_logs() -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(SafeFormatter())
    logging.basicConfig(level=logging.INFO, handlers=[handler], force=True)
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        library = logging.getLogger(name)
        library.handlers.clear()
        library.propagate = name != "uvicorn.access"


async def correlate(request: Request, call_next: RequestResponseEndpoint) -> Response:
    try:
        request_id = str(UUID(request.headers.get("X-Request-ID", "")))
    except ValueError:
        request_id = str(uuid4())
    request.state.request_id = request_id
    start = monotonic()
    with tracer.start_as_current_span(
        "http.request", record_exception=False, set_status_on_exception=False
    ) as span:
        span.set_attribute("repomind.request_id", request_id)
        response = await call_next(request)
        route = getattr(request.scope.get("route"), "path", "unmatched")
        span.set_attribute("http.route", route)
        span.set_attribute("http.response.status_code", response.status_code)
        response.headers["X-Request-ID"] = request_id
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        if request.url.path.startswith("/api/"):
            response.headers["Content-Security-Policy"] = (
                "default-src 'none'; frame-ancestors 'none'"
            )
        logger.info(
            "request",
            extra={
                "event": "request",
                "request_id": request_id,
                "route": route,
                "status": response.status_code,
                "elapsed_ms": round(1000 * (monotonic() - start), 2),
            },
        )
        return response
