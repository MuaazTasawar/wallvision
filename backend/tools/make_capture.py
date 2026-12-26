"""
Writes a synthetic capture file, to try the upload without radar hardware.

    python -m tools.make_capture sample.bin

The defaults match the "Sample capture" settings of the dashboard.
"""

import argparse
from pathlib import Path

import numpy as np

from core.chirp_simulator import ChirpConfig, TargetConfig, simulate_chirps

SMALL = ChirpConfig(num_chirps=16, num_samples=64, sample_rate=1e6)


def recording(
    target: TargetConfig, seconds: float, frame_rate: float = 20.0, config: ChirpConfig = SMALL
) -> bytes:
    """The samples as a radar board would store them: 16-bit I and Q, frame after frame."""
    frames = int(seconds * frame_rate)
    start = np.arange(frames)[:, None] / frame_rate
    times = (start + np.arange(config.num_chirps) * config.chirp_duration).ravel()
    signal = 2000 * simulate_chirps(config, target, times, 20.0, np.random.default_rng(0))
    return np.stack([signal.real, signal.imag], axis=-1).round().astype("<i2").tobytes()


def main() -> None:
    parser = argparse.ArgumentParser(description="Write a synthetic radar capture.")
    parser.add_argument("output", type=Path)
    parser.add_argument("--seconds", type=float, default=30.0)
    parser.add_argument("--range", type=float, default=3.0, help="distance in metres")
    parser.add_argument("--breathing", type=float, default=18.0, help="BPM; 0 for an object")
    parser.add_argument("--heart", type=float, default=75.0, help="BPM; 0 for an object")
    args = parser.parse_args()

    target = TargetConfig(
        range_m=args.range,
        breathing_rate_hz=args.breathing / 60,
        heartbeat_rate_hz=args.heart / 60,
    )
    data = recording(target, args.seconds)
    args.output.write_bytes(data)
    print(
        f"{args.output}: {len(data):,} bytes, {SMALL.num_chirps} chirps x {SMALL.num_samples} "
        f"samples, 20 frames per second, ADC rate {SMALL.sample_rate / 1e6:g} MHz"
    )


if __name__ == "__main__":
    main()
