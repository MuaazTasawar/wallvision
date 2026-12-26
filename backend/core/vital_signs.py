"""
Vital signs from the phase of one range bin
===========================================
A displacement Δr of the chest changes the phase by Δφ = 4π·Δr/λ. At 77 GHz,
2 mm are about 6.5 rad, although a range bin is centimetres wide.

    complex range-bin series, one value per frame
      → checks: steady amplitude, unambiguous phase steps
      → unwrap, remove the trend, reduce to about 20 Hz
      → strongest tone between 4 and 42 BPM             = breathing
      → subtract that tone, strongest between 48 and 132 = heart

A rate is reported only when its peak stands clearly above the noise.
"""

from dataclasses import dataclass

import numpy as np
from scipy.optimize import minimize_scalar
from scipy.signal import butter, decimate, detrend, sosfiltfilt

BREATHING_BAND_HZ = (0.07, 0.7)
HEART_BAND_HZ = (0.8, 2.2)
NOISE_BAND_HZ = (2.4, 5.0)

MIN_DURATION_S = 10.0
MIN_FRAME_RATE_HZ = 8.0
WORKING_RATE_HZ = 20.0

# Mean / RMS amplitude: 1.0 for a steady reflection, 0.89 for pure noise.
MIN_AMPLITUDE_STEADINESS = 0.93
# A phase step near ±π cannot be told from one in the other direction.
LARGE_PHASE_STEP_RAD = 0.85 * np.pi
MAX_LARGE_STEP_SHARE = 0.01

BREATHING_MIN_SNR_DB = 15.0
HEART_MIN_SNR_DB = 11.0


@dataclass(frozen=True)
class PhaseSignal:
    phase: np.ndarray  # rad, without trend
    rate_hz: float


@dataclass(frozen=True)
class VitalSigns:
    breathing_rate_bpm: float | None
    heart_rate_bpm: float | None
    breathing_signal: np.ndarray


class VitalsUnavailable(Exception):
    """The series cannot carry vital signs. `status` is a machine-readable reason."""

    def __init__(self, status: str):
        super().__init__(status)
        self.status = status


def extract_phase(series: np.ndarray, frame_rate_hz: float) -> PhaseSignal:
    """Chest motion as a phase signal, or VitalsUnavailable with the reason."""
    if frame_rate_hz < MIN_FRAME_RATE_HZ:
        raise VitalsUnavailable("frame_rate_too_low")
    if len(series) < MIN_DURATION_S * frame_rate_hz:
        raise VitalsUnavailable("capture_too_short")

    amplitude = np.abs(series)
    rms = np.sqrt(np.mean(amplitude**2))
    if rms == 0 or amplitude.mean() / rms < MIN_AMPLITUDE_STEADINESS:
        raise VitalsUnavailable("weak_signal")

    steps = np.angle(series[1:] * np.conj(series[:-1]))
    if np.mean(np.abs(steps) > LARGE_PHASE_STEP_RAD) > MAX_LARGE_STEP_SHARE:
        raise VitalsUnavailable("phase_ambiguous")

    phase = detrend(np.unwrap(np.angle(series)))
    factor = int(frame_rate_hz // WORKING_RATE_HZ)
    if factor > 1:
        phase = decimate(phase, factor, ftype="fir")
        frame_rate_hz /= factor
    return PhaseSignal(phase=phase, rate_hz=frame_rate_hz)


def _spectrum(signal: np.ndarray, rate_hz: float) -> tuple[np.ndarray, np.ndarray]:
    """Zero-padded power spectrum and its frequencies."""
    n_fft = max(4096, 8 * len(signal))
    windowed = (signal - signal.mean()) * np.hanning(len(signal))
    return np.fft.rfftfreq(n_fft, 1.0 / rate_hz), np.abs(np.fft.rfft(windowed, n_fft)) ** 2


def _band(freqs: np.ndarray, limits: tuple[float, float]) -> np.ndarray:
    return (freqs >= limits[0]) & (freqs <= limits[1])


def _peak(freqs: np.ndarray, power: np.ndarray, band: tuple[float, float]) -> tuple[float, float]:
    """Frequency and power of the highest local maximum inside the band."""
    inside = _band(freqs, band)
    local_max = np.r_[False, (power[1:-1] >= power[:-2]) & (power[1:-1] > power[2:]), False]
    candidates = np.nonzero(inside & local_max)[0]
    if len(candidates) == 0:  # only the slope of something outside the band
        return 0.0, 0.0
    best = candidates[np.argmax(power[candidates])]
    return float(freqs[best]), float(power[best])


def _ratio_db(peak: float, floor: float) -> float:
    return 10.0 * np.log10(max(peak, 1e-30) / max(floor, 1e-30))


def _fit_tone(signal: np.ndarray, rate_hz: float, freq_hz: float) -> tuple[float, np.ndarray]:
    """Least-squares sinusoid near `freq_hz`: exact frequency and residual."""
    t = np.arange(len(signal)) / rate_hz

    def residual(f: float) -> np.ndarray:
        basis = np.column_stack(
            [np.ones_like(t), t, np.cos(2 * np.pi * f * t), np.sin(2 * np.pi * f * t)]
        )
        return signal - basis @ np.linalg.lstsq(basis, signal, rcond=None)[0]

    half_bin = 0.5 * rate_hz / len(signal)
    fit = minimize_scalar(
        lambda f: float(np.sum(residual(f) ** 2)),
        bounds=(max(freq_hz - half_bin, 0.01), freq_hz + half_bin),
        method="bounded",
        options={"xatol": 1e-5},
    )
    return float(fit.x), residual(fit.x)


def estimate_vital_signs(signal: PhaseSignal) -> VitalSigns:
    phase, rate = signal.phase, signal.rate_hz

    sos = butter(2, BREATHING_BAND_HZ, btype="band", fs=rate, output="sos")
    breathing_signal = sosfiltfilt(sos, phase)

    freqs, power = _spectrum(phase, rate)
    noise_floor = float(np.median(power[_band(freqs, NOISE_BAND_HZ)]))
    breathing_hz, peak = _peak(freqs, power, BREATHING_BAND_HZ)
    if breathing_hz == 0 or _ratio_db(peak, noise_floor) < BREATHING_MIN_SNR_DB:
        return VitalSigns(None, None, breathing_signal)

    # Breathing moves the chest far more than the heart does, so its skirts
    # would hide the heartbeat. Remove it before looking for the second tone.
    breathing_hz, residual = _fit_tone(phase, rate, breathing_hz)
    freqs, power = _spectrum(residual, rate)
    heart_hz, peak = _peak(freqs, power, HEART_BAND_HZ)
    heart_floor = float(np.median(power[_band(freqs, HEART_BAND_HZ)]))
    heart_found = heart_hz > 0 and _ratio_db(peak, heart_floor) >= HEART_MIN_SNR_DB

    return VitalSigns(
        breathing_rate_bpm=round(breathing_hz * 60.0, 1),
        heart_rate_bpm=round(heart_hz * 60.0, 1) if heart_found else None,
        breathing_signal=breathing_signal,
    )
