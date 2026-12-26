"""
Micro-Doppler spectrogram
=========================
A complex Morlet wavelet transform of the chest-motion phase. The wavelet gets
shorter as the frequency rises: fine frequency resolution for slow breathing,
fine time resolution for the faster heartbeat.
"""

from dataclasses import dataclass

import numpy as np
import pywt

from .range_doppler import to_relative_db
from .vital_signs import PhaseSignal

WAVELET = "cmor1.5-1.0"
FREQ_RANGE_HZ = (0.07, 3.0)
NUM_SCALES = 64
FLOOR_DB = -50.0


@dataclass(frozen=True)
class Spectrogram:
    power_db: np.ndarray  # (frequency, time), peak = 0 dB
    time_axis: np.ndarray  # s
    frequency_axis_bpm: np.ndarray  # descending


def compute_spectrogram(signal: PhaseSignal) -> Spectrogram:
    dt = 1.0 / signal.rate_hz
    freqs = np.geomspace(*FREQ_RANGE_HZ, NUM_SCALES)[::-1]
    scales = pywt.central_frequency(WAVELET) / (freqs * dt)
    coeffs, actual = pywt.cwt(signal.phase, scales, WAVELET, sampling_period=dt, method="fft")
    return Spectrogram(
        power_db=np.maximum(to_relative_db(np.abs(coeffs) ** 2), FLOOR_DB),
        time_axis=np.arange(len(signal.phase)) * dt,
        frequency_axis_bpm=actual * 60.0,
    )
