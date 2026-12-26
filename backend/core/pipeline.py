"""
The pipeline, stage by stage
============================
`run_stages` is the only place that knows the order of processing. The REST API
collects all stages into one answer, and the WebSocket sends each as it finishes,
so both always give the same result.

A source supplies the signals: a simulated scene or a recorded capture. Vital
signs are always measured from the source's own signal, never assumed.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any, Protocol

import numpy as np

from .cfar import os_cfar_2d
from .chirp_simulator import ChirpConfig, TargetConfig, simulate_chirps, simulate_frame
from .dataset_loader import Capture
from .micro_doppler import compute_spectrogram
from .range_doppler import compute_range_doppler, range_bin_series, to_relative_db
from .vital_signs import VitalsUnavailable, estimate_vital_signs, extract_phase

# Frames for vital signs in a simulated scene. Fast deep breathing (10 mm at
# 40 BPM) turns the phase by 2.5 rad between two frames at this rate.
SIM_FRAME_RATE_HZ = 60.0
SIM_DURATION_S = 30.0
# Slower than this counts as standing still.
STILL_SPEED_MPS = 0.1


@dataclass(frozen=True)
class ProcessingConfig:
    window_type: str = "hann"
    guard_cells: int = 2
    training_cells: int = 8
    pfa: float = 1e-6


@dataclass(frozen=True)
class Stage:
    index: int
    name: str
    data: dict[str, Any]


class Source(Protocol):
    kind: str
    num_frames: int
    config: ChirpConfig

    def warnings(self) -> list[str]: ...

    def frame(self) -> np.ndarray:
        """The frame for the Range-Doppler map."""

    def is_still(self, measured_velocity: float) -> bool: ...

    def slow_time(self) -> tuple[np.ndarray, float]:
        """One chirp per frame, and the frame rate in Hz."""


class SimulatedSource:
    kind = "simulation"

    def __init__(
        self,
        config: ChirpConfig,
        target: TargetConfig,
        snr_db: float,
        seed: int | None = None,
    ):
        self.config = config
        self.target = target
        self.snr_db = snr_db
        self.num_frames = int(SIM_FRAME_RATE_HZ * SIM_DURATION_S)
        self._rng = np.random.default_rng(seed)

    def warnings(self) -> list[str]:
        found = []
        if self.target.range_m >= self.config.max_range:
            found.append(
                f"The target at {self.target.range_m:g} m is beyond the maximum range of "
                f"{self.config.max_range:.1f} m. Lower the bandwidth to see farther."
            )
        if abs(self.target.velocity_mps) >= self.config.max_velocity:
            found.append(
                f"The target is faster than the unambiguous ±{self.config.max_velocity:.2f} m/s, "
                "so the velocity shown is wrapped around. Shorten the chirp to measure it."
            )
        return found

    def frame(self) -> np.ndarray:
        return simulate_frame(self.config, self.target, self.snr_db, self._rng)

    def is_still(self, measured_velocity: float) -> bool:
        return self.target.velocity_mps == 0.0

    def slow_time(self) -> tuple[np.ndarray, float]:
        times = np.arange(self.num_frames) / SIM_FRAME_RATE_HZ
        chirps = simulate_chirps(self.config, self.target, times, self.snr_db, self._rng)
        return chirps, SIM_FRAME_RATE_HZ


class CaptureSource:
    kind = "capture"

    def __init__(self, config: ChirpConfig, capture: Capture, frame_rate_hz: float):
        self.config = config
        self.capture = capture
        self.frame_rate_hz = frame_rate_hz
        self.num_frames = capture.num_frames

    def warnings(self) -> list[str]:
        if self.capture.trailing_bytes:
            return [
                f"The last {self.capture.trailing_bytes:,} bytes do not fill a frame and were "
                "ignored. If that is unexpected, check the capture shape."
            ]
        return []

    def frame(self) -> np.ndarray:
        return self.capture.frame(0)

    def is_still(self, measured_velocity: float) -> bool:
        limit = max(STILL_SPEED_MPS, 1.5 * self.config.velocity_resolution)
        return abs(measured_velocity) <= limit

    def slow_time(self) -> tuple[np.ndarray, float]:
        return self.capture.mean_chirps(), self.frame_rate_hz


def _rounded(values: np.ndarray, digits: int) -> list:
    return np.round(values, digits).tolist()


def run_stages(source: Source, processing: ProcessingConfig) -> Iterator[Stage]:
    config = source.config

    frame = source.frame()
    yield Stage(
        0,
        "Chirp Generation",
        {
            "source": source.kind,
            "num_frames": source.num_frames,
            "warnings": source.warnings(),
            "range_resolution_m": config.range_resolution,
            "velocity_resolution_mps": config.velocity_resolution,
            "max_range_m": config.max_range,
            "max_velocity_mps": config.max_velocity,
        },
    )

    rd = compute_range_doppler(frame, config, processing.window_type)
    yield Stage(
        1,
        "Range FFT",
        {
            "range_axis": _rounded(rd.range_axis, 4),
            "range_profile_db": _rounded(to_relative_db(rd.range_profile), 2),
        },
    )
    yield Stage(
        2,
        "Doppler FFT",
        {
            "velocity_axis": _rounded(rd.velocity_axis, 4),
            "range_doppler_db": _rounded(to_relative_db(rd.power), 1),
        },
    )

    detections = os_cfar_2d(
        rd.power,
        guard_cells=processing.guard_cells,
        training_cells=processing.training_cells,
        pfa=processing.pfa,
        window_type=processing.window_type,
    )
    yield Stage(
        3,
        "OS-CFAR Detection",
        {
            "detections": [
                {
                    "range_bin": d.range_bin,
                    "doppler_bin": d.doppler_bin,
                    "range_m": float(rd.range_axis[d.range_bin]),
                    "velocity_mps": float(rd.velocity_axis[d.doppler_bin]),
                    "snr_db": round(d.snr_db, 1),
                    "power": d.power,
                }
                for d in detections
            ]
        },
    )

    spectrogram: dict[str, Any] = {
        "cwt_power_db": None,
        "cwt_time_axis": None,
        "cwt_frequency_axis": None,
    }
    vitals: dict[str, Any] = {
        "breathing_rate_bpm": None,
        "heart_rate_bpm": None,
        "phase_signal": None,
        "breathing_signal": None,
        "phase_rate_hz": None,
    }
    signal = None
    try:
        if not detections:
            raise VitalsUnavailable("no_target")
        strongest = detections[0]
        if not source.is_still(float(rd.velocity_axis[strongest.doppler_bin])):
            raise VitalsUnavailable("target_moving")
        chirps, frame_rate = source.slow_time()
        series = range_bin_series(chirps, strongest.range_bin, processing.window_type)
        signal = extract_phase(series, frame_rate)
        status = "ok"
    except VitalsUnavailable as reason:
        status = reason.status

    if signal is not None:
        cwt = compute_spectrogram(signal)
        spectrogram = {
            "cwt_power_db": _rounded(cwt.power_db, 1),
            "cwt_time_axis": _rounded(cwt.time_axis, 3),
            "cwt_frequency_axis": _rounded(cwt.frequency_axis_bpm, 3),
        }
    yield Stage(4, "Micro-Doppler CWT", spectrogram)

    if signal is not None:
        result = estimate_vital_signs(signal)
        if result.breathing_rate_bpm is None:
            status = "not_detected"
        vitals = {
            "breathing_rate_bpm": result.breathing_rate_bpm,
            "heart_rate_bpm": result.heart_rate_bpm,
            "phase_signal": _rounded(signal.phase, 4),
            "breathing_signal": _rounded(result.breathing_signal, 4),
            "phase_rate_hz": signal.rate_hz,
        }
    yield Stage(
        5,
        "Vital Sign Extraction",
        {**vitals, "vital_signs_status": status, "vital_signs_detected": status == "ok"},
    )


def run_pipeline(source: Source, processing: ProcessingConfig) -> dict[str, Any]:
    """All stages merged into one result."""
    result: dict[str, Any] = {}
    for stage in run_stages(source, processing):
        result.update(stage.data)
    return result
