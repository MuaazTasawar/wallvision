"""
Raw captures from Texas Instruments mmWave boards (DCA1000)
===========================================================
A capture is a headerless stream of little-endian 16-bit integers, so the number
of chirps and samples has to be known. One receive channel with complex samples
is supported, in either of two orders:

    iq     I0 Q0 I1 Q1 …     one sample after the other
    iiqq   I0 I1 Q0 Q1 …     two I values, then two Q values (two LVDS lanes)

A file may hold many frames. Vital signs need at least 10 seconds of them.
"""

import numpy as np

BYTES_PER_SAMPLE = 4  # int16 I + int16 Q
IQ_ORDERS = ("iq", "iiqq")


class DatasetLoadError(ValueError):
    """The file does not fit the declared shape. The message is safe to show."""


class Capture:
    """Frames of a capture, converted to complex numbers on demand."""

    def __init__(self, data: bytes, num_chirps: int, num_samples: int, iq_order: str = "iq"):
        if iq_order not in IQ_ORDERS:
            raise DatasetLoadError(f"Unknown sample order '{iq_order}'.")
        if iq_order == "iiqq" and num_samples % 2:
            raise DatasetLoadError("The iiqq order needs an even number of samples per chirp.")

        frame_bytes = num_chirps * num_samples * BYTES_PER_SAMPLE
        self.num_frames = len(data) // frame_bytes
        if self.num_frames == 0:
            raise DatasetLoadError(
                f"The file has {len(data):,} bytes, but one frame of {num_chirps} chirps × "
                f"{num_samples} samples needs {frame_bytes:,}. Check the capture shape."
            )
        self.trailing_bytes = len(data) - self.num_frames * frame_bytes
        self._iq_order = iq_order
        self._raw = np.frombuffer(
            data, dtype="<i2", count=self.num_frames * frame_bytes // 2
        ).reshape(self.num_frames, num_chirps, num_samples * 2)

    def frame(self, index: int) -> np.ndarray:
        """One frame, complex, shape (num_chirps, num_samples)."""
        raw = self._raw[index].astype(np.float64)
        if self._iq_order == "iq":
            return raw[:, 0::2] + 1j * raw[:, 1::2]
        groups = raw.reshape(raw.shape[0], -1, 4)
        return (groups[:, :, :2] + 1j * groups[:, :, 2:]).reshape(raw.shape[0], -1)

    def mean_chirps(self) -> np.ndarray:
        """The average chirp of every frame, shape (num_frames, num_samples)."""
        return np.stack([self.frame(i).mean(axis=0) for i in range(self.num_frames)])
