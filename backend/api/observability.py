"""Logging, metrics, and the middleware that records every request."""

import json
import logging
import re
import time
import uuid
from contextvars import ContextVar
from datetime import UTC, datetime

from prometheus_client import Counter, Gauge, Histogram
from starlette.types import ASGIApp, Message, Receive, Scope, Send

request_id: ContextVar[str] = ContextVar("request_id", default="-")
logger = logging.getLogger("wallvision")

REQUESTS = Counter("wallvision_http_requests_total", "HTTP requests", ["method", "route", "status"])
REQUEST_SECONDS = Histogram("wallvision_http_request_seconds", "HTTP request time", ["route"])
STAGE_SECONDS = Histogram(
    "wallvision_stage_seconds",
    "Processing time per pipeline stage",
    ["stage"],
    buckets=(0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5),
)
REJECTED = Counter("wallvision_jobs_rejected_total", "Jobs refused because the server was busy")
WS_CONNECTIONS = Gauge("wallvision_websocket_connections", "Open WebSocket connections")

_VALID_REQUEST_ID = re.compile(r"[A-Za-z0-9._-]{1,64}")


class _JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "message": record.getMessage(),
            "request_id": request_id.get(),
            **getattr(record, "fields", {}),
        }
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(entry)


def configure_logging(level: str, fmt: str) -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(
        _JsonFormatter()
        if fmt == "json"
        else logging.Formatter("%(asctime)s %(levelname)-7s %(message)s")
    )
    logger.handlers = [handler]
    logger.setLevel(level)
    logger.propagate = False


class RequestMiddleware:
    """Request ID, access log, metrics, and an answer to unexpected errors."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        incoming = dict(scope["headers"]).get(b"x-request-id", b"").decode("latin-1")
        current_id = incoming if _VALID_REQUEST_ID.fullmatch(incoming) else uuid.uuid4().hex
        token = request_id.set(current_id)
        started = time.perf_counter()
        status = 500

        async def send_with_headers(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                message["headers"] = [
                    *message.get("headers", []),
                    (b"x-request-id", current_id.encode()),
                    (b"x-content-type-options", b"nosniff"),
                ]
            await send(message)

        try:
            await self.app(scope, receive, send_with_headers)
        finally:
            seconds = time.perf_counter() - started
            # The route template, so that unknown paths cannot create endless metrics.
            route = getattr(scope.get("route"), "path", "unmatched")
            REQUESTS.labels(scope["method"], route, status).inc()
            REQUEST_SECONDS.labels(route).observe(seconds)
            if route not in ("/health", "/metrics"):
                duration_ms = round(seconds * 1000, 1)
                logger.info(
                    "%s %s %s %s ms",
                    scope["method"],
                    route,
                    status,
                    duration_ms,
                    extra={"fields": {"route": route, "status": status, "ms": duration_ms}},
                )
            request_id.reset(token)
