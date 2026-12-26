import numpy as np
import pytest

from core.cfar import cfar_alpha, cfar_candidates, os_cfar_2d
from core.chirp_simulator import ChirpConfig, TargetConfig, simulate_frame
from core.dataset_loader import Capture, DatasetLoadError
from core.range_doppler import compute_range_doppler, range_bin_series


def locate(target, config=None, snr_db=20.0, **cfar):
    config = config or ChirpConfig()
    frame = simulate_frame(config, target, snr_db, np.random.default_rng(1))
    rd = compute_range_doppler(frame, config)
    return [
        (rd.range_axis[d.range_bin], rd.velocity_axis[d.doppler_bin])
        for d in os_cfar_2d(rd.power, **cfar)
    ]


@pytest.mark.parametrize("range_m", [0.5, 1.0, 1.4, 4.0, 10.0, 18.5])
def test_target_is_found_once_at_its_range(range_m):
    config = ChirpConfig()
    found = locate(TargetConfig(range_m=range_m), config)
    assert len(found) == 1
    assert found[0][0] == pytest.approx(range_m, abs=config.range_bin_size)


@pytest.mark.parametrize("velocity", [-5.0, -1.0, 1.0, 3.0, 5.0])
def test_velocity_has_the_right_size_and_sign(velocity):
    config = ChirpConfig()
    found = locate(TargetConfig(velocity_mps=velocity), config)
    assert len(found) == 1
    assert found[0][1] == pytest.approx(velocity, abs=config.velocity_resolution)


@pytest.mark.parametrize("snr_db", [0, 10, 30, 50])
def test_sidelobes_are_not_reported_as_targets(snr_db):
    assert len(locate(TargetConfig(range_m=4.07, velocity_mps=0.6), snr_db=snr_db)) == 1


def test_two_targets_are_both_found():
    config = ChirpConfig()
    rng = np.random.default_rng(2)
    frame = simulate_frame(config, TargetConfig(range_m=3), 20, rng)
    frame = frame + simulate_frame(config, TargetConfig(range_m=6, velocity_mps=2), 20, rng)
    rd = compute_range_doppler(frame, config)
    ranges = sorted(rd.range_axis[d.range_bin] for d in os_cfar_2d(rd.power))
    assert ranges == pytest.approx([3, 6], abs=config.range_bin_size)


def test_target_beyond_maximum_range_is_not_seen():
    config = ChirpConfig(bandwidth=4e9)
    assert config.max_range == pytest.approx(4.8, abs=0.01)
    assert locate(TargetConfig(range_m=8), config) == []


@pytest.mark.parametrize("window", ["hann", "blackman", "rectangular"])
@pytest.mark.parametrize("pfa", [1e-2, 1e-3, 1e-4])
def test_false_alarm_rate_matches_the_setting(window, pfa):
    config = ChirpConfig(num_chirps=512, num_samples=512)
    rng = np.random.default_rng(3)
    alarms = cells = 0
    for _ in range(10):
        noise = compute_range_doppler(simulate_frame(config, rng=rng), config, window).power
        alarms += len(cfar_candidates(noise, 2, 8, pfa, window)[0])
        cells += noise.size
    assert alarms / cells == pytest.approx(pfa, rel=0.25)


def test_alpha_reproduces_the_false_alarm_formula():
    alpha = cfar_alpha(16, 12, 1e-4)
    remaining = 16 - np.arange(12)
    assert np.prod(remaining / (remaining + alpha)) == pytest.approx(1e-4, rel=1e-6)


def test_cfar_handles_empty_and_small_maps():
    assert os_cfar_2d(np.zeros((16, 32)), guard_cells=5, training_cells=16) == []
    with pytest.raises(ValueError):
        os_cfar_2d(np.ones((16, 8)), guard_cells=5)


def test_range_bin_series_equals_the_fft_column():
    config = ChirpConfig()
    frame = simulate_frame(config, TargetConfig(), 20, np.random.default_rng(4))
    window = 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(256) / 256)
    column = np.fft.fft(frame * window, axis=1)[:, 27]
    assert range_bin_series(frame, 27) == pytest.approx(column)


@pytest.mark.parametrize("order", ["iq", "iiqq"])
def test_capture_round_trip(order):
    rng = np.random.default_rng(5)
    i, q = rng.integers(-500, 500, (2, 3, 16, 64))
    pairs = np.stack([i, q], axis=-1)
    if order == "iiqq":
        pairs = pairs.reshape(3, 16, 32, 2, 2).swapaxes(-1, -2)
    capture = Capture(pairs.astype("<i2").tobytes() + b"xyz", 16, 64, order)
    assert capture.num_frames == 3
    assert capture.trailing_bytes == 3
    assert np.array_equal(capture.frame(2), i[2] + 1j * q[2])
    assert capture.mean_chirps()[1] == pytest.approx((i[1] + 1j * q[1]).mean(axis=0))


def test_capture_that_is_too_small_is_refused():
    with pytest.raises(DatasetLoadError, match="Check the capture shape"):
        Capture(b"\0" * 100, 16, 64)
