"""
FMCW chirp simulator
====================
Synthetic beat signals for a scene with one breathing human target.

    TX chirp     s_tx(t) = exp(j·2π·(fc·t + k·t²/2)),   k = BW / Tc
    RX           s_rx(t) = s_tx(t − τ),                 τ = 2r / c
    Beat signal  s_b(t)  = s_tx(t) · conj(s_rx(t))
                         ≈ exp(j·(2π·k·τ·t + 2π·fc·τ))

The beat frequency k·τ gives the range. The carrier phase 2π·fc·τ moves by
4π·Δr/λ for a displacement Δr, which gives the velocity from chirp to chirp
and the chest motion over several seconds. Positive velocity means that the
target moves away from the radar.
"""

from dataclasses import dataclass

import numpy as np

SPEED_OF_LIGHT = 299_792_458.0  # m/s


@dataclass(frozen=True)
class ChirpConfig:
    """Radar waveform in SI units."""

    bandwidth: float = 1e9  # Hz
    center_freq: float = 77e9  # Hz
    chirp_duration: float = 64e-6  # s
    num_chirps: int = 128  # slow-time samples per frame
    num_samples: int = 256  # fast-time ADC samples per chirp
    sample_rate: float = 4e6  # Hz

    @property
    def wavelength(self) -> float:
        return SPEED_OF_LIGHT / self.center_freq

    @property
    def slope(self) -> float:
        """Chirp slope k = BW / Tc [Hz/s]."""
        return self.bandwidth / self.chirp_duration

    @property
    def num_range_bins(self) -> int:
        """Only the positive half of the beat spectrum is kept."""
        return self.num_samples // 2

    @property
    def range_bin_size(self) -> float:
        """Distance between two range bins [m]."""
        return SPEED_OF_LIGHT * (self.sample_rate / self.num_samples) / (2.0 * self.slope)

    @property
    def range_resolution(self) -> float:
        """
        Smallest separable distance [m].

        c / (2·B), where B is the bandwidth swept while the ADC samples. That is
        less than the full sweep when sampling stops before the chirp ends.
        """
        return self.range_bin_size

    @property
    def max_range(self) -> float:
        """Range at which the beat frequency reaches fs / 2 [m]."""
        return self.num_range_bins * self.range_bin_size

    @property
    def velocity_resolution(self) -> float:
        return self.wavelength / (2.0 * self.num_chirps * self.chirp_duration)

    @property
    def max_velocity(self) -> float:
        """Unambiguous velocity, ±λ / (4·Tc) [m/s]."""
        return self.wavelength / (4.0 * self.chirp_duration)


@dataclass(frozen=True)
class TargetConfig:
    """A person at `range_m` whose chest moves with breathing and heartbeat."""

    range_m: float = 4.0
    velocity_mps: float = 0.0
    breathing_rate_hz: float = 0.25
    breathing_amplitude_m: float = 0.002
    heartbeat_rate_hz: float = 1.1
    heartbeat_amplitude_m: float = 0.0004
    enable_heartbeat: bool = True

    def range_at(self, t: np.ndarray) -> np.ndarray:
        """Distance from the radar at times `t` [m]."""
        r = self.range_m + self.velocity_mps * t
        r = r + self.breathing_amplitude_m * np.sin(2 * np.pi * self.breathing_rate_hz * t)
        if self.enable_heartbeat:
            r = r + self.heartbeat_amplitude_m * np.sin(2 * np.pi * self.heartbeat_rate_hz * t)
        return r


def simulate_chirps(
    config: ChirpConfig,
    target: TargetConfig | None,
    chirp_times: np.ndarray,
    snr_db: float,
    rng: np.random.Generator,
) -> np.ndarray:
    """
    Beat signals of chirps sent at `chirp_times`, with white Gaussian noise.

    `snr_db` is the signal-to-noise ratio of one ADC sample. Without a target
    the result is noise of unit power. Shape: (len(chirp_times), num_samples).
    """
    shape = (len(chirp_times), config.num_samples)
    noise_power = 10.0 ** (-snr_db / 10.0) if target is not None else 1.0
    noise_std = np.sqrt(noise_power / 2.0)
    signal = noise_std * (rng.standard_normal(shape) + 1j * rng.standard_normal(shape))

    if target is not None:
        t_fast = np.arange(config.num_samples) / config.sample_rate
        tau = 2.0 * target.range_at(chirp_times) / SPEED_OF_LIGHT
        beat_freq = config.slope * tau
        if target.range_m < config.max_range:
            phase = 2 * np.pi * (np.outer(beat_freq, t_fast) + (config.center_freq * tau)[:, None])
            signal += np.exp(1j * phase)
        # Beyond max_range the receiver's anti-aliasing filter removes the tone.
    return signal


def simulate_frame(
    config: ChirpConfig,
    target: TargetConfig | None = None,
    snr_db: float = 20.0,
    rng: np.random.Generator | None = None,
) -> np.ndarray:
    """One radar frame, shape (num_chirps, num_samples)."""
    times = np.arange(config.num_chirps) * config.chirp_duration
    return simulate_chirps(config, target, times, snr_db, rng or np.random.default_rng())
