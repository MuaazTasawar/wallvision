"""
OS-CFAR detection (ordered statistics, constant false alarm rate)
=================================================================
Every cell of the Range-Doppler power map is compared with the noise around it,
measured along the range axis:

    [ training | guard | CUT | guard | training ]

The k-th smallest of the M training cells is the noise estimate z. Unlike an
average, it is not disturbed by a second target among the training cells. A cell
is a detection when its power exceeds α·z. For noise with exponentially
distributed power (a square-law detector), α follows from the false alarm rate:

    Pfa = Π_{i=0}^{k−1} (M − i) / (M − i + α)

The formula expects independent cells, but a window function correlates
neighbours in range. M and k are therefore divided by the square root of
1 + 2·Σ|ρ|², with ρ the correlation between cells. The square root is an
empirical fit: with 8 training cells per side, the measured rate is within 10 %
of the setting for a Hann window (see tests/test_core.py).

Near the edges of the map, missing training cells are taken from the other side,
so close targets are detected too and M is the same everywhere.

One target lights up several cells: its main lobe, and the sidelobes of the
window functions. Both are removed afterwards.

H. Rohling, "Radar CFAR Thresholding in Clutter and Multiple Target Situations",
IEEE Trans. AES-19(4), 1983.
"""

from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from scipy.optimize import brentq
from scipy.special import gammaln

from .range_doppler import make_window

K_RANK = 0.75
MAX_DETECTIONS = 50
MAIN_LOBE_RANGE_BINS = 3
MAIN_LOBE_DOPPLER_BINS = 2
SIDELOBE_MARGIN_DB = 6.0
_CHUNK_ROWS = 64


@dataclass(frozen=True)
class Detection:
    range_bin: int
    doppler_bin: int
    snr_db: float
    power: float


@lru_cache(maxsize=256)
def cfar_alpha(num_training: float, k: float, pfa: float) -> float:
    """Threshold factor for the false alarm rate `pfa`. The counts may be fractions."""
    m = num_training

    def log_error(alpha: float) -> float:
        # The product above, written with gamma functions.
        log_pfa = gammaln(m + 1) - gammaln(m - k + 1)
        log_pfa += gammaln(m - k + alpha + 1) - gammaln(m + alpha + 1)
        return float(log_pfa - np.log(pfa))

    upper = 1.0
    while log_error(upper) > 0:
        upper *= 2.0
    return float(brentq(log_error, 0.0, upper))


@lru_cache(maxsize=8)
def _correlation_factor(window_type: str) -> float:
    """How many times fewer independent cells there are than training cells."""
    weights = make_window(window_type, 256) ** 2
    correlation = np.abs(np.fft.fft(weights)[1:8]) / weights.sum()
    return float(np.sqrt(1.0 + 2.0 * np.sum(correlation**2)))


def _training_indices(num_range: int, guard: int, training: int) -> np.ndarray:
    """Indices of the training cells for every range bin, shape (num_range, M)."""
    per_side = min(training, (num_range - 2 * guard - 1) // 2)
    if per_side < 1:
        raise ValueError("Too few range bins for the CFAR window.")
    rows = []
    for cut in range(num_range):
        left_available = max(0, cut - guard)
        right_available = max(0, num_range - (cut + guard + 1))
        left = min(per_side, left_available)
        right = min(2 * per_side - left, right_available)
        left = 2 * per_side - right
        rows.append(
            np.r_[cut - guard - left : cut - guard, cut + guard + 1 : cut + guard + 1 + right]
        )
    return np.array(rows)


def os_cfar_2d(
    power: np.ndarray,
    guard_cells: int = 2,
    training_cells: int = 8,
    pfa: float = 1e-6,
    window_type: str = "hann",
) -> list[Detection]:
    """Detections in a (doppler × range) power map, strongest first."""
    doppler_bins, range_bins, noise = cfar_candidates(
        power, guard_cells, training_cells, pfa, window_type
    )
    return _remove_duplicates(doppler_bins, range_bins, power, noise, window_type)


def cfar_candidates(
    power: np.ndarray, guard_cells: int, training_cells: int, pfa: float, window_type: str
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """All cells above the threshold: (doppler bins, range bins, noise power)."""
    indices = _training_indices(power.shape[1], guard_cells, training_cells)
    m = indices.shape[1]
    k = max(1, int(np.ceil(K_RANK * m)))
    factor = _correlation_factor(window_type)
    alpha = cfar_alpha(m / factor, k / factor, pfa)
    # The k-th smallest of M exponential values is this multiple of the mean.
    order_bias = float(np.sum(1.0 / (m - np.arange(k))))

    found_d, found_r, found_noise = [], [], []
    for start in range(0, power.shape[0], _CHUNK_ROWS):
        chunk = power[start : start + _CHUNK_ROWS]
        z = np.partition(chunk[:, indices], k - 1, axis=2)[:, :, k - 1]
        d, r = np.nonzero((chunk > alpha * z) & (z > 0))
        found_d.append(d + start)
        found_r.append(r)
        found_noise.append(z[d, r] / order_bias)
    return np.concatenate(found_d), np.concatenate(found_r), np.concatenate(found_noise)


def _sidelobe_level(distance: np.ndarray, window_type: str, main_lobe: int) -> np.ndarray:
    """Upper bound of a window's response, in power, `distance` bins from the peak."""
    d = np.maximum(distance - 0.5, main_lobe)  # the peak may lie between two bins
    if window_type == "rectangular":
        amplitude = 1.0 / (np.pi * d)
    elif window_type == "blackman":
        amplitude = np.full(d.shape, 10 ** (-58 / 20))
    else:
        amplitude = 1.0 / (np.pi * d * (d**2 - 1.0))
    margin = 10 ** (SIDELOBE_MARGIN_DB / 10)
    return np.where(distance <= main_lobe, 1.0, np.minimum(1.0, amplitude**2 * margin))


def _remove_duplicates(
    d_bins: np.ndarray,
    r_bins: np.ndarray,
    power: np.ndarray,
    noise: np.ndarray,
    window_type: str,
) -> list[Detection]:
    """Keep the strongest cell of each target; drop its main lobe and sidelobes."""
    num_doppler = power.shape[0]
    cell_power = power[d_bins, r_bins]
    alive = np.ones(len(cell_power), dtype=bool)
    kept: list[Detection] = []

    for i in np.argsort(cell_power)[::-1]:
        if not alive[i]:
            continue
        kept.append(
            Detection(
                range_bin=int(r_bins[i]),
                doppler_bin=int(d_bins[i]),
                snr_db=float(10.0 * np.log10(cell_power[i] / noise[i])),
                power=float(cell_power[i]),
            )
        )
        if len(kept) == MAX_DETECTIONS:
            break
        range_distance = np.abs(r_bins - r_bins[i])
        doppler_distance = np.abs(d_bins - d_bins[i])
        # The velocity axis wraps around.
        doppler_distance = np.minimum(doppler_distance, num_doppler - doppler_distance)
        leak = _sidelobe_level(range_distance, window_type, MAIN_LOBE_RANGE_BINS)
        leak = leak * _sidelobe_level(doppler_distance, "hann", MAIN_LOBE_DOPPLER_BINS)
        alive &= cell_power > cell_power[i] * leak
    return kept
