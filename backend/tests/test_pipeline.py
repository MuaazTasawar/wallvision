import json

import numpy as np
import pytest

from core.chirp_simulator import ChirpConfig, TargetConfig
from core.dataset_loader import Capture
from core.pipeline import CaptureSource, ProcessingConfig, SimulatedSource, run_pipeline, run_stages
from core.vital_signs import VitalsUnavailable, extract_phase
from tools.make_capture import SMALL, recording


def simulate(config=None, snr_db=20.0, seed=0, **target):
    source = SimulatedSource(config or ChirpConfig(), TargetConfig(**target), snr_db, seed)
    return run_pipeline(source, ProcessingConfig())


def process(data, frame_rate=20.0):
    capture = Capture(data, SMALL.num_chirps, SMALL.num_samples)
    return run_pipeline(CaptureSource(SMALL, capture, frame_rate), ProcessingConfig())


@pytest.mark.parametrize("breathing_bpm", [5, 12, 15, 25, 40])
@pytest.mark.parametrize("amplitude_mm", [0.5, 2, 10])
def test_rates_match_the_scene(breathing_bpm, amplitude_mm):
    result = simulate(
        breathing_rate_hz=breathing_bpm / 60,
        breathing_amplitude_m=amplitude_mm / 1000,
        heartbeat_rate_hz=72 / 60,
    )
    assert result["vital_signs_status"] == "ok"
    assert result["breathing_rate_bpm"] == pytest.approx(breathing_bpm, abs=0.5)
    assert result["heart_rate_bpm"] == pytest.approx(72, abs=1.5)


@pytest.mark.parametrize("center_freq", [24e9, 60e9, 81e9])
def test_rates_do_not_depend_on_the_band(center_freq):
    result = simulate(config=ChirpConfig(center_freq=center_freq))
    assert result["breathing_rate_bpm"] == pytest.approx(15, abs=0.5)
    assert result["heart_rate_bpm"] == pytest.approx(66, abs=1.5)


def test_no_heart_rate_without_a_heartbeat():
    rates = [simulate(seed=s, enable_heartbeat=False)["heart_rate_bpm"] for s in range(30)]
    assert sum(r is not None for r in rates) <= 1


def test_a_still_object_has_no_vital_signs():
    for seed in range(20):
        result = simulate(seed=seed, breathing_amplitude_m=0.0, enable_heartbeat=False)
        assert len(result["detections"]) >= 1
        assert result["vital_signs_status"] == "not_detected"
        assert result["breathing_rate_bpm"] is None


def test_a_moving_target_has_no_vital_signs():
    result = simulate(velocity_mps=1.0)
    assert result["vital_signs_status"] == "target_moving"
    assert result["cwt_power_db"] is None


def test_out_of_range_target_is_explained():
    result = simulate(config=ChirpConfig(bandwidth=4e9), range_m=8.0)
    assert result["vital_signs_status"] == "no_target"
    assert "beyond the maximum range" in result["warnings"][0]


def test_recorded_person_is_measured():
    person = TargetConfig(range_m=3.0, breathing_rate_hz=0.3, heartbeat_rate_hz=1.3)
    result = process(recording(person, seconds=30))
    assert result["source"] == "capture"
    assert result["num_frames"] == 600
    assert result["breathing_rate_bpm"] == pytest.approx(18, abs=0.5)
    assert result["heart_rate_bpm"] == pytest.approx(78, abs=1.5)


def test_recorded_object_gets_no_invented_vital_signs():
    chair = TargetConfig(range_m=3.0, breathing_amplitude_m=0.0, enable_heartbeat=False)
    result = process(recording(chair, seconds=30))
    assert len(result["detections"]) == 1
    assert result["vital_signs_detected"] is False
    assert result["breathing_rate_bpm"] is None
    assert result["heart_rate_bpm"] is None


def test_single_frame_is_too_short_for_vital_signs():
    result = process(recording(TargetConfig(range_m=3.0), seconds=0.05))
    assert len(result["detections"]) == 1
    assert result["vital_signs_status"] == "capture_too_short"


def test_slow_frame_rate_is_reported():
    data = recording(TargetConfig(range_m=3.0), seconds=30, frame_rate=5)
    assert process(data, frame_rate=5)["vital_signs_status"] == "frame_rate_too_low"


def test_unusable_series_are_refused():
    rng = np.random.default_rng(0)
    noise = rng.normal(size=600) + 1j * rng.normal(size=600)
    with pytest.raises(VitalsUnavailable, match="weak_signal"):
        extract_phase(noise, 20.0)
    with pytest.raises(VitalsUnavailable, match="phase_ambiguous"):
        extract_phase(np.exp(1j * 3.0 * np.arange(600)), 20.0)


def test_all_zero_capture_is_harmless():
    result = process(b"\0" * (16 * 64 * 4 * 300))
    assert result["vital_signs_status"] == "no_target"
    json.dumps(result, allow_nan=False)


def test_stages_come_in_order_and_are_valid_json():
    source = SimulatedSource(ChirpConfig(), TargetConfig(), 20.0, seed=0)
    stages = list(run_stages(source, ProcessingConfig()))
    assert [s.index for s in stages] == [0, 1, 2, 3, 4, 5]
    for stage in stages:
        json.dumps(stage.data, allow_nan=False)


def test_same_seed_gives_the_same_result():
    assert simulate(seed=7) == simulate(seed=7)
