"""Requests and responses of the REST API and the WebSocket."""

from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from core.chirp_simulator import ChirpConfig, TargetConfig
from core.pipeline import ProcessingConfig

VitalSignsStatus = Literal[
    "ok",
    "no_target",
    "target_moving",
    "capture_too_short",
    "frame_rate_too_low",
    "weak_signal",
    "phase_ambiguous",
    "not_detected",
]


class RadarSettings(BaseModel):
    """Waveform and processing, for simulations and captures alike."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    bandwidth_ghz: float = Field(default=1.0, ge=0.1, le=4.0, description="Bandwidth [GHz]")
    center_freq_ghz: float = Field(default=77.0, ge=24.0, le=81.0, description="Centre [GHz]")
    chirp_duration_us: float = Field(default=64.0, ge=10.0, le=500.0, description="Chirp [µs]")
    num_chirps: int = Field(default=128, ge=16, le=512, description="Chirps per frame")
    num_samples: int = Field(default=256, ge=64, le=1024, description="ADC samples per chirp")
    sample_rate_mhz: float = Field(default=4.0, ge=1.0, le=20.0, description="ADC rate [MHz]")

    window_type: Literal["hann", "blackman", "rectangular"] = "hann"
    cfar_guard_cells: int = Field(default=2, ge=1, le=5)
    cfar_training_cells: int = Field(default=8, ge=4, le=16)
    cfar_pfa: float = Field(default=1e-6, ge=1e-8, le=0.01, description="False alarm rate")

    @model_validator(mode="after")
    def _samples_fit_into_chirp(self) -> Self:
        needed_us = self.num_samples / self.sample_rate_mhz
        if needed_us > self.chirp_duration_us * (1 + 1e-9):
            raise ValueError(
                f"{self.num_samples} samples at {self.sample_rate_mhz:g} MHz "
                f"take {needed_us:g} µs, longer than the chirp of {self.chirp_duration_us:g} µs"
            )
        return self

    def chirp_config(self) -> ChirpConfig:
        return ChirpConfig(
            bandwidth=self.bandwidth_ghz * 1e9,
            center_freq=self.center_freq_ghz * 1e9,
            chirp_duration=self.chirp_duration_us * 1e-6,
            num_chirps=self.num_chirps,
            num_samples=self.num_samples,
            sample_rate=self.sample_rate_mhz * 1e6,
        )

    def processing_config(self) -> ProcessingConfig:
        return ProcessingConfig(
            window_type=self.window_type,
            guard_cells=self.cfar_guard_cells,
            training_cells=self.cfar_training_cells,
            pfa=self.cfar_pfa,
        )


class ChirpConfigRequest(RadarSettings):
    """A simulated scene."""

    snr_db: float = Field(default=20.0, ge=0.0, le=50.0, description="SNR per sample [dB]")
    target_range_m: float = Field(default=4.0, ge=0.5, le=20.0)
    target_velocity_mps: float = Field(
        default=0.0, ge=-5.0, le=5.0, description="Positive = moving away"
    )
    breathing_rate_bpm: float = Field(default=15.0, ge=5.0, le=40.0)
    breathing_amplitude_mm: float = Field(default=2.0, ge=0.1, le=10.0)
    enable_heartbeat: bool = True
    heart_rate_bpm: float = Field(default=66.0, ge=50.0, le=130.0)
    seed: int | None = Field(default=None, ge=0, description="Repeatable noise")

    def target_config(self) -> TargetConfig:
        return TargetConfig(
            range_m=self.target_range_m,
            velocity_mps=self.target_velocity_mps,
            breathing_rate_hz=self.breathing_rate_bpm / 60.0,
            breathing_amplitude_m=self.breathing_amplitude_mm / 1000.0,
            heartbeat_rate_hz=self.heart_rate_bpm / 60.0,
            enable_heartbeat=self.enable_heartbeat,
        )


class CaptureRequest(RadarSettings):
    """How a capture was recorded."""

    iq_order: Literal["iq", "iiqq"] = "iq"
    frame_rate_hz: float = Field(default=20.0, ge=1.0, le=200.0)


class DetectionResult(BaseModel):
    range_bin: int
    doppler_bin: int
    range_m: float
    velocity_mps: float
    snr_db: float
    power: float


class RadarFrameResponse(BaseModel):
    """Everything the pipeline produced. The WebSocket sends the same fields, split by stage."""

    source: Literal["simulation", "capture"]
    num_frames: int
    warnings: list[str]
    range_resolution_m: float
    velocity_resolution_mps: float
    max_range_m: float
    max_velocity_mps: float

    range_axis: list[float]
    range_profile_db: list[float]
    velocity_axis: list[float]
    range_doppler_db: list[list[float]] = Field(description="[velocity][range], peak = 0 dB")

    detections: list[DetectionResult] = Field(description="Strongest first")

    cwt_power_db: list[list[float]] | None = Field(description="[frequency][time], peak = 0 dB")
    cwt_time_axis: list[float] | None
    cwt_frequency_axis: list[float] | None = Field(description="BPM")

    vital_signs_status: VitalSignsStatus
    vital_signs_detected: bool
    breathing_rate_bpm: float | None
    heart_rate_bpm: float | None
    phase_signal: list[float] | None = Field(description="Chest motion [rad]")
    breathing_signal: list[float] | None
    phase_rate_hz: float | None


class PipelineStep(BaseModel):
    index: int
    name: str
    description: str
    output: str
    formula: str


class PipelineStepsResponse(BaseModel):
    steps: list[PipelineStep]


class HealthResponse(BaseModel):
    status: Literal["ok"]
    version: str
