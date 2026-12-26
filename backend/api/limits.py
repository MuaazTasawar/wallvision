"""Protection against too much work and too much data."""

import asyncio
import json
import time
from collections.abc import Callable

from starlette.concurrency import run_in_threadpool
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from api.observability import REJECTED

UPLOAD_PATH = "/api/upload-dataset"
JSON_LIMIT = 64 * 1024
MULTIPART_OVERHEAD = 64 * 1024


class ServerBusy(Exception):
    """No worker became free in time."""


class JobRunner:
    """Runs signal processing in threads, a few at a time, so the server stays responsive."""

    def __init__(self, max_concurrent: int, queue_timeout_s: float):
        self._slots = asyncio.Semaphore(max_concurrent)
        self._queue_timeout_s = queue_timeout_s

    async def run[T](self, job: Callable[[], T]) -> T:
        try:
            async with asyncio.timeout(self._queue_timeout_s):
                await self._slots.acquire()
        except TimeoutError:
            REJECTED.inc()
            raise ServerBusy from None
        try:
            return await run_in_threadpool(job)
        finally:
            self._slots.release()


class BodyLimitMiddleware:
    """Refuses bodies that are too large, also when they come without a Content-Length."""

    def __init__(self, app: ASGIApp, max_upload_bytes: int):
        self.app = app
        self.max_upload_bytes = max_upload_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        is_upload = scope["path"] == UPLOAD_PATH
        limit = self.max_upload_bytes + MULTIPART_OVERHEAD if is_upload else JSON_LIMIT
        declared = dict(scope["headers"]).get(b"content-length", b"")
        if declared.isdigit() and int(declared) > limit:
            await self._refuse(send, is_upload)
            return

        received = 0
        exceeded = False

        async def limited_receive() -> Message:
            nonlocal received, exceeded
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    exceeded = True
                    return {"type": "http.disconnect"}
            return message

        async def guarded_send(message: Message) -> None:
            if not exceeded:
                await send(message)

        try:
            await self.app(scope, limited_receive, guarded_send)
        except Exception:
            if not exceeded:
                raise
        if exceeded:
            await self._refuse(send, is_upload)

    async def _refuse(self, send: Send, is_upload: bool) -> None:
        limit = f"{self.max_upload_bytes // 2**20} MB" if is_upload else f"{JSON_LIMIT // 1024} KB"
        body = json.dumps({"detail": f"The request is larger than the limit of {limit}."}).encode()
        headers = [
            (b"content-type", b"application/json"),
            (b"content-length", str(len(body)).encode()),
            (b"connection", b"close"),
        ]
        await send({"type": "http.response.start", "status": 413, "headers": headers})
        await send({"type": "http.response.body", "body": body})


def timed[T](observe: Callable[[float], None], job: Callable[[], T]) -> Callable[[], T]:
    """`job`, reporting its duration in seconds to `observe`."""

    def run() -> T:
        started = time.perf_counter()
        try:
            return job()
        finally:
            observe(time.perf_counter() - started)

    return run
