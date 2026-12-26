"""
Live pipeline
=============
    WS /ws/radar-stream

The client sends the same JSON as for POST /api/simulate. The server answers with
one "step" message per stage as it finishes, then "complete". A problem is
answered with "error", and the connection stays open for the next run.
"""

import asyncio
from urllib.parse import urlsplit

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, status
from pydantic import ValidationError

from api.limits import ServerBusy, timed
from api.observability import STAGE_SECONDS, WS_CONNECTIONS, logger
from core.pipeline import SimulatedSource, run_stages
from models.schemas import ChirpConfigRequest

router = APIRouter()

MAX_MESSAGE_CHARS = 16 * 1024


def _origin_allowed(websocket: WebSocket, allowed: list[str]) -> bool:
    """Browsers do not apply CORS to WebSockets, so the server has to check."""
    origin = websocket.headers.get("origin")
    if origin is None:  # not a browser
        return True
    return origin in allowed or urlsplit(origin).netloc == websocket.headers.get("host")


def _describe(error: ValidationError) -> str:
    parts = []
    for e in error.errors():
        field = ".".join(str(part) for part in e["loc"])
        parts.append(f"{field}: {e['msg']}" if field else e["msg"])
    return "; ".join(parts)


async def _run(websocket: WebSocket, request: ChirpConfigRequest) -> None:
    state = websocket.app.state
    source = SimulatedSource(
        request.chirp_config(), request.target_config(), request.snr_db, request.seed
    )
    stages = run_stages(source, request.processing_config())
    summary = {}
    for index in range(6):
        job = timed(STAGE_SECONDS.labels(str(index)).observe, lambda: next(stages))
        stage = await state.jobs.run(job)
        await websocket.send_json(
            {"type": "step", "index": stage.index, "name": stage.name, "data": stage.data}
        )
        if stage.name == "OS-CFAR Detection":
            summary["num_detections"] = len(stage.data["detections"])
        elif stage.name == "Vital Sign Extraction":
            summary["vital_signs_status"] = stage.data["vital_signs_status"]
        # Leaves time to follow the stages on screen.
        await asyncio.sleep(state.settings.ws_stage_delay_ms / 1000)
    await websocket.send_json({"type": "complete", "summary": summary})


async def _serve(websocket: WebSocket) -> None:
    idle_timeout = websocket.app.state.settings.ws_idle_timeout_s
    while True:
        try:
            async with asyncio.timeout(idle_timeout):
                text = await websocket.receive_text()
        except TimeoutError:
            await websocket.close(status.WS_1000_NORMAL_CLOSURE, "Idle for too long")
            return
        if len(text) > MAX_MESSAGE_CHARS:
            await websocket.close(status.WS_1009_MESSAGE_TOO_BIG)
            return

        try:
            await _run(websocket, ChirpConfigRequest.model_validate_json(text))
        except ValidationError as error:
            await websocket.send_json({"type": "error", "message": _describe(error)})
        except ServerBusy:
            message = "The server is busy. Try again in a moment."
            await websocket.send_json({"type": "error", "message": message})
        except WebSocketDisconnect:
            raise
        except Exception:
            logger.exception("Live pipeline failed")
            message = "The pipeline failed unexpectedly."
            await websocket.send_json({"type": "error", "message": message})


@router.websocket("/ws/radar-stream")
async def radar_stream(websocket: WebSocket) -> None:
    state = websocket.app.state
    if not _origin_allowed(websocket, state.settings.allowed_origins):
        await websocket.close(status.WS_1008_POLICY_VIOLATION)
        return
    if state.ws_connections >= state.settings.ws_max_connections:
        await websocket.close(status.WS_1013_TRY_AGAIN_LATER)
        return

    state.ws_connections += 1
    WS_CONNECTIONS.inc()
    try:
        await websocket.accept()
        await _serve(websocket)
    except WebSocketDisconnect:
        pass
    finally:
        state.ws_connections -= 1
        WS_CONNECTIONS.dec()
