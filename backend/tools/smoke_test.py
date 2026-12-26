"""
Checks a running installation from the outside.

    docker compose exec backend python -m tools.smoke_test http://frontend:8080
"""

import json
import sys
import urllib.request
import uuid

from websockets.sync.client import connect

from core.chirp_simulator import TargetConfig
from tools.make_capture import SMALL, recording


def fetch(url: str, body: bytes | None = None, content_type: str = "application/json") -> bytes:
    request = urllib.request.Request(url, body, {"Content-Type": content_type})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def multipart(fields: dict[str, object], data: bytes) -> tuple[bytes, str]:
    boundary = uuid.uuid4().hex
    parts = [
        f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
        for name, value in fields.items()
    ]
    disposition = 'Content-Disposition: form-data; name="file"; filename="c.bin"'
    parts += [f"--{boundary}\r\n{disposition}\r\n\r\n".encode(), data]
    parts += [f"\r\n--{boundary}--\r\n".encode()]
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def check(name: str, passed: bool) -> None:
    print("ok    " if passed else "FAILED", name)
    if not passed:
        sys.exit(1)


def main(base: str) -> None:
    check("dashboard", b"WallVision" in fetch(base))

    result = json.loads(fetch(f"{base}/api/simulate", b'{"breathing_rate_bpm": 20}'))
    check("simulation", abs(result["breathing_rate_bpm"] - 20) < 1)

    person = TargetConfig(range_m=3.0, breathing_rate_hz=0.3)
    fields = {
        "num_chirps": SMALL.num_chirps,
        "num_samples": SMALL.num_samples,
        "sample_rate_mhz": SMALL.sample_rate / 1e6,
    }
    result = json.loads(
        fetch(f"{base}/api/upload-dataset", *multipart(fields, recording(person, 30)))
    )
    check("upload", abs(result["breathing_rate_bpm"] - 18) < 1)

    with connect(base.replace("http", "ws", 1) + "/ws/radar-stream", origin=base) as ws:
        ws.send("{}")
        types = [json.loads(ws.recv(timeout=30))["type"] for _ in range(7)]
    check("live pipeline", types == ["step"] * 6 + ["complete"])


if __name__ == "__main__":
    main(sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://localhost:3000")
