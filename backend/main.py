"""WallVision API. Start it with: uvicorn main:app"""

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from api.limits import BodyLimitMiddleware, JobRunner, ServerBusy
from api.observability import RequestMiddleware, configure_logging, logger
from api.routes import router as api_router
from api.websocket import router as ws_router
from config import Settings
from models.schemas import HealthResponse

VERSION = "2.0.0"


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    configure_logging(settings.log_level, settings.log_format)

    app = FastAPI(
        title="WallVision API",
        description="FMCW radar signal processing: from chirps to breathing and heart rate.",
        version=VERSION,
        docs_url="/docs" if settings.enable_docs else None,
        redoc_url=None,
        openapi_url="/openapi.json" if settings.enable_docs else None,
    )
    app.state.settings = settings
    app.state.jobs = JobRunner(settings.max_concurrent_jobs, settings.queue_timeout_s)
    app.state.ws_connections = 0

    # The last one added is the outermost.
    app.add_middleware(BodyLimitMiddleware, max_upload_bytes=settings.max_upload_mb * 2**20)
    app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=5)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
    )
    app.add_middleware(RequestMiddleware)

    app.include_router(api_router)
    app.include_router(ws_router)

    @app.get("/health")
    async def health() -> HealthResponse:
        return HealthResponse(status="ok", version=VERSION)

    @app.get("/metrics", include_in_schema=False)
    async def metrics() -> Response:
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    @app.exception_handler(ServerBusy)
    async def busy(request: Request, error: ServerBusy) -> JSONResponse:
        return JSONResponse(
            {"detail": "The server is busy. Try again in a moment."},
            status_code=503,
            headers={"Retry-After": "5"},
        )

    @app.exception_handler(Exception)
    async def unexpected(request: Request, error: Exception) -> JSONResponse:
        logger.error("Unexpected error", exc_info=error)
        return JSONResponse({"detail": "Internal server error."}, status_code=500)

    return app


app = create_app()
