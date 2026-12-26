"""
Range-Doppler processing
========================
    frame (chirps × samples)
      → window + FFT over fast time   → range
      → window + FFT over slow time   → velocity (0 m/s in the centre)
      → |·|²                          → Range-Doppler power map
"""

from dataclasses import dataclass

import numpy as np
from scipy.signal import windows

from .chirp_simulator import ChirpConfig

DB_FLOOR = 1e-15


def make_window(name: str, length: int) -> np.ndarray:
    """Periodic window, the right kind for spectral analysis."""
    if name == "hann":
        return windows.hann(length, sym=False)
    if name == "blackman":
        return windows.blackman(length, sym=False)
    if name == "rectangular":
        return np.ones(length)
    raise ValueError(f"Unknown window '{name}'. Use hann, blackman or rectangular.")


def to_relative_db(power: np.ndarray) -> np.ndarray:
    """Power in dB relative to its maximum, so the peak is 0 dB."""
    db = 10.0 * np.log10(np.maximum(power, DB_FLOOR))
    return db - db.max()


@dataclass(frozen=True)
class RangeDopplerMap:
    power: np.ndarray  # (num_chirps, num_range_bins), linear
    range_axis: np.ndarray  # m
    velocity_axis: np.ndarray  # m/s, positive = moving away
    range_profile: np.ndarray  # mean power over all chirps, linear


def compute_range_doppler(
    frame: np.ndarray, config: ChirpConfig, window_type: str = "hann"
) -> RangeDopplerMap:
    num_chirps, num_samples = frame.shape

    fast_window = make_window(window_type, num_samples)
    range_fft = np.fft.fft(frame * fast_window, axis=1)[:, : config.num_range_bins]

    slow_window = make_window("hann", num_chirps)[:, None]
    doppler_fft = np.fft.fftshift(np.fft.fft(range_fft * slow_window, axis=0), axes=0)

    doppler_freq = np.fft.fftshift(np.fft.fftfreq(num_chirps, d=config.chirp_duration))
    return RangeDopplerMap(
        power=np.abs(doppler_fft) ** 2,
        range_axis=np.arange(config.num_range_bins) * config.range_bin_size,
        velocity_axis=doppler_freq * config.wavelength / 2.0,
        range_profile=np.mean(np.abs(range_fft) ** 2, axis=0),
    )


def range_bin_series(chirps: np.ndarray, range_bin: int, window_type: str = "hann") -> np.ndarray:
    """
    Complex value of one range bin for every chirp.

    The same as one column of the range FFT, without computing the others.
    """
    num_samples = chirps.shape[1]
    tone = np.exp(-2j * np.pi * range_bin * np.arange(num_samples) / num_samples)
    return chirps @ (make_window(window_type, num_samples) * tone)
