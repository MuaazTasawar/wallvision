import threading
import time

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from starlette.websockets import WebSocketDisconnect

from config import Settings
from core.chirp_simulator import TargetConfig
from main import create_app
from models.schemas import RadarFrameResponse
from tools.make_capture import SMALL, recording

SHAPE = {
    "num_chirps": SMALL.num_chirps,
    "num_samples": SMALL.num_samples,
    "sample_rate_mhz": SMALL.sample_rate / 1e6,
}
WS = "/ws/radar-stream"


def make_client(**settings) -> TestClient:
    defaults = {"ws_stage_delay_ms": 0, "log_level": "WARNING"}
    app = create_app(Settings(_env_file=None, **(defaults | settings)))
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture(scope="module")
def client():
    with make_client(max_upload_mb=8) as c:
        yield c


def upload(client, data, **form):
    return client.post("/api/upload-dataset", files={"file": ("c.bin", data)}, data=SHAPE | form)


def test_health(client):
    assert client.get("/health").json() == {"status": "ok", "version": "2.0.0"}


def test_pipeline_steps(client):
    steps = client.get("/api/pipeline-steps").json()["steps"]
    assert [s["index"] for s in steps] == list(range(6))


def test_simulate_with_defaults(client):
    response = client.post("/api/simulate", json={"seed": 1})
    assert response.status_code == 200
    result = response.json()
    assert result["breathing_rate_bpm"] == pytest.approx(15, abs=0.5)
    assert result["heart_rate_bpm"] == pytest.approx(66, abs=1.5)
    assert len(result["range_doppler_db"]) == 128
    assert len(result["range_doppler_db"][0]) == len(result["range_axis"]) == 128


@pytest.mark.parametrize(
    "body",
    [
        {"bandwidth_ghz": 100},
        {"window_type": "triangle"},
        {"unknown_field": 1},
        {"num_samples": 1024},  # does not fit into the chirp
    ],
)
def test_invalid_scene_is_refused(client, body):
    assert client.post("/api/simulate", json=body).status_code == 422


def test_upload_measures_the_recording(client):
    person = TargetConfig(range_m=3.0, breathing_rate_hz=0.3)
    result = upload(client, recording(person, seconds=20)).json()
    assert result["source"] == "capture"
    assert result["breathing_rate_bpm"] == pytest.approx(18, abs=0.7)


@pytest.mark.parametrize("form", [{"window_type": "x"}, {"num_chirps": 1}, {"iq_order": "qi"}])
def test_upload_with_bad_settings_is_refused(client, form):
    response = upload(client, b"\0" * 8192, **form)
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", next(iter(form))]


def test_upload_that_is_too_small_is_explained(client):
    response = upload(client, b"\0" * 10)
    assert response.status_code == 400
    assert "Check the capture shape" in response.json()["detail"]


def test_upload_over_the_limit_is_refused(client):
    assert upload(client, b"\0" * (9 * 2**20)).status_code == 413


@pytest.mark.parametrize("path", ["/api/simulate", "/api/upload-dataset"])
def test_large_body_without_a_length_is_refused(client, path):
    chunks = (b" " * 2**20 for _ in range(10))
    headers = {"Content-Type": "application/json"}
    if "upload" in path:
        headers = {"Content-Type": "multipart/form-data; boundary=x"}
    response = client.post(path, content=chunks, headers=headers)
    assert response.status_code == 413


def test_request_id_is_returned_or_replaced(client):
    assert (
        client.get("/health", headers={"X-Request-ID": "abc-1"}).headers["x-request-id"] == "abc-1"
    )
    replaced = client.get("/health", headers={"X-Request-ID": "bad id!"}).headers["x-request-id"]
    assert len(replaced) == 32


def test_cors(client):
    def allowed(origin):
        headers = client.get("/health", headers={"Origin": origin}).headers
        return headers.get("access-control-allow-origin")

    assert allowed("http://localhost:3000") == "http://localhost:3000"
    assert allowed("http://evil.example") is None


def test_metrics_use_route_templates(client):
    client.get("/no/such/path")
    text = client.get("/metrics").text
    assert 'route="unmatched"' in text
    assert "no/such/path" not in text


def test_unexpected_errors_reveal_nothing(client, monkeypatch):
    monkeypatch.setattr("api.routes.run_pipeline", lambda *_: 1 / 0)
    response = client.post("/api/simulate", json={})
    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error."}


def test_busy_server_answers_503_and_stays_responsive(monkeypatch):
    started, release = threading.Event(), threading.Event()

    def slow(*_):
        started.set()
        release.wait(10)
        raise RuntimeError

    monkeypatch.setattr("api.routes.run_pipeline", slow)
    with make_client(max_concurrent_jobs=1, queue_timeout_s=0.1) as client:
        first = threading.Thread(target=client.post, args=("/api/simulate",), kwargs={"json": {}})
        first.start()
        started.wait(10)
        try:
            began = time.perf_counter()
            assert client.get("/health").status_code == 200
            assert time.perf_counter() - began < 1
            response = client.post("/api/simulate", json={})
            assert response.status_code == 503
            assert response.headers["retry-after"] == "5"
        finally:
            release.set()
            first.join()


def test_live_stages_add_up_to_the_rest_result(client):
    body = {"seed": 3, "target_range_m": 6.0}
    with client.websocket_connect(WS) as ws:
        ws.send_json(body)
        merged = {}
        for index in range(6):
            message = ws.receive_json()
            assert (message["type"], message["index"]) == ("step", index)
            merged |= message["data"]
        summary = ws.receive_json()
    assert summary == {
        "type": "complete",
        "summary": {"num_detections": 1, "vital_signs_status": "ok"},
    }
    expected = client.post("/api/simulate", json=body).json()
    assert RadarFrameResponse(**merged).model_dump() == expected


def test_live_errors_keep_the_connection_open(client):
    with client.websocket_connect(WS) as ws:
        ws.send_text("not json")
        assert ws.receive_json()["type"] == "error"
        ws.send_json({"snr_db": 900})
        assert ws.receive_json()["message"].startswith("snr_db:")
        ws.send_json({})
        assert ws.receive_json()["type"] == "step"


def test_live_failure_reveals_nothing(client, monkeypatch):
    monkeypatch.setattr("api.websocket.run_stages", lambda *_: iter(()))
    with client.websocket_connect(WS) as ws:
        ws.send_json({})
        assert ws.receive_json()["message"] == "The pipeline failed unexpectedly."


def test_live_checks_the_origin(client):
    for origin in ("http://localhost:3000", "http://testserver"):
        with client.websocket_connect(WS, headers={"Origin": origin}):
            pass
    with (
        pytest.raises(WebSocketDisconnect),
        client.websocket_connect(WS, headers={"Origin": "http://evil.example"}),
    ):
        pass


def test_live_limits():
    with make_client(ws_max_connections=1, ws_idle_timeout_s=0.2) as client:
        with client.websocket_connect(WS) as ws:
            with pytest.raises(WebSocketDisconnect), client.websocket_connect(WS):
                pass
            with pytest.raises(WebSocketDisconnect) as closed:
                ws.receive_json()
            assert closed.value.reason == "Idle for too long"
        with client.websocket_connect(WS) as ws:
            ws.send_text("x" * 20_000)
            with pytest.raises(WebSocketDisconnect):
                ws.receive_json()


def test_docs_can_be_disabled():
    with make_client(enable_docs=False) as client:
        assert client.get("/docs").status_code == 404
        assert client.get("/openapi.json").status_code == 404


def test_settings_from_the_environment(monkeypatch):
    monkeypatch.setenv("WALLVISION_ALLOWED_ORIGINS", "https://a.example/, https://b.example")
    assert Settings(_env_file=None).allowed_origins == ["https://a.example", "https://b.example"]
    monkeypatch.setenv("WALLVISION_ALLOWED_ORIGINS", "*")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_json_logs(capsys):
    with make_client(log_level="INFO", log_format="json") as client:
        client.get("/api/pipeline-steps", headers={"X-Request-ID": "log-1"})
    line = capsys.readouterr().err
    assert '"request_id": "log-1"' in line
    assert '"status": 200' in line
