"""
REST API
========
    GET  /api/pipeline-steps    what each stage does
    POST /api/simulate          the pipeline on a simulated scene
    POST /api/upload-dataset    the pipeline on a recorded capture
"""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError

from api.limits import timed
from api.observability import STAGE_SECONDS
from core.dataset_loader import Capture, DatasetLoadError
from core.pipeline import CaptureSource, SimulatedSource, Source, run_pipeline
from models.schemas import (
    CaptureRequest,
    ChirpConfigRequest,
    PipelineStep,
    PipelineStepsResponse,
    RadarFrameResponse,
    RadarSettings,
)

router = APIRouter(prefix="/api")

PIPELINE_STEPS = [
    PipelineStep(
        index=0,
        name="Chirp Generation",
        description="Simulates the beat signal of the scene, or reads it from a capture.",
        output="Complex frame (chirps × samples)",
        formula="s(t) = exp(j·(2π·f_b·t + 2π·f_c·τ)),  f_b = 2·BW·r / (c·Tc)",
    ),
    PipelineStep(
        index=1,
        name="Range FFT",
        description="A Fourier transform along each chirp separates targets by distance.",
        output="Range profile (dB)",
        formula="r = f_b · c · Tc / (2·BW)",
    ),
    PipelineStep(
        index=2,
        name="Doppler FFT",
        description="A second transform from chirp to chirp separates them by velocity.",
        output="Range-Doppler map (dB)",
        formula="v = f_d · λ / 2",
    ),
    PipelineStep(
        index=3,
        name="OS-CFAR Detection",
        description="Compares every cell with the noise around it.",
        output="Targets with range, velocity and SNR",
        formula="Pfa = Π (M − i) / (M − i + α),  threshold = α · z_k",
    ),
    PipelineStep(
        index=4,
        name="Micro-Doppler CWT",
        description="A wavelet transform shows how the chest moves over time.",
        output="Spectrogram (BPM × seconds)",
        formula="CWT(a,b) = a^(−1/2) · ∫ φ(t) · ψ*((t − b)/a) dt",
    ),
    PipelineStep(
        index=5,
        name="Vital Sign Extraction",
        description="Finds breathing, subtracts it, then finds the heartbeat.",
        output="Breathing and heart rate (BPM)",
        formula="Δφ = 4π · Δr / λ",
    ),
]


@router.get("/pipeline-steps")
async def get_pipeline_steps() -> PipelineStepsResponse:
    return PipelineStepsResponse(steps=PIPELINE_STEPS)


async def _process(request: Request, source: Source, settings: RadarSettings) -> dict[str, Any]:
    job = timed(
        STAGE_SECONDS.labels("all").observe,
        lambda: run_pipeline(source, settings.processing_config()),
    )
    return await request.app.state.jobs.run(job)


@router.post("/simulate", response_model=RadarFrameResponse)
async def simulate(body: ChirpConfigRequest, request: Request) -> dict[str, Any]:
    source = SimulatedSource(body.chirp_config(), body.target_config(), body.snr_db, body.seed)
    return await _process(request, source, body)


def _capture_request(
    bandwidth_ghz: Annotated[float, Form()] = 1.0,
    center_freq_ghz: Annotated[float, Form()] = 77.0,
    chirp_duration_us: Annotated[float, Form()] = 64.0,
    num_chirps: Annotated[int, Form()] = 128,
    num_samples: Annotated[int, Form()] = 256,
    sample_rate_mhz: Annotated[float, Form()] = 4.0,
    window_type: Annotated[str, Form()] = "hann",
    cfar_guard_cells: Annotated[int, Form()] = 2,
    cfar_training_cells: Annotated[int, Form()] = 8,
    cfar_pfa: Annotated[float, Form()] = 1e-6,
    iq_order: Annotated[str, Form()] = "iq",
    frame_rate_hz: Annotated[float, Form()] = 20.0,
) -> CaptureRequest:
    """Form fields, held to the same rules as the JSON body of /simulate."""
    values = locals()
    try:
        return CaptureRequest(**values)
    except ValidationError as error:
        details = [{**e, "loc": ("body", *e["loc"])} for e in error.errors()]
        raise RequestValidationError(details) from None


@router.post("/upload-dataset", response_model=RadarFrameResponse)
async def upload_dataset(
    request: Request,
    file: Annotated[UploadFile, File(description="Raw DCA1000 capture (.bin)")],
    body: Annotated[CaptureRequest, Depends(_capture_request)],
) -> dict[str, Any]:
    data = await file.read()
    try:
        capture = Capture(data, body.num_chirps, body.num_samples, body.iq_order)
    except DatasetLoadError as error:
        raise HTTPException(status_code=400, detail=str(error)) from None
    return await _process(
        request, CaptureSource(body.chirp_config(), capture, body.frame_rate_hz), body
    )
