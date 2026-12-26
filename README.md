<div align="center">

# 📡 WallVision

**An FMCW radar pipeline you can look inside: from raw chirps to a person's position, breathing and
heart rate, without any radar hardware.**

[![CI](https://github.com/MuaazTasawar/wallvision/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/MuaazTasawar/wallvision/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
![Python](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-REST%20%2B%20WebSocket-009688?logo=fastapi&logoColor=white)
![NumPy](https://img.shields.io/badge/DSP-NumPy%20%2F%20SciPy-013243?logo=numpy&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-16%20%2F%20React%2019-000000?logo=nextdotjs&logoColor=white)
![Plotly](https://img.shields.io/badge/charts-Plotly-3F4F75?logo=plotly&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)

[Quick start](#quick-start) · [Screenshots](#screenshots) · [Architecture](#architecture) · [How it works](#how-it-works) · [Captures](#using-a-real-capture) · [API](#api-reference) · [Production](#running-in-production)

<img src="docs/images/dashboard-dark.png" alt="The dashboard: a detected target at 4.05 m, breathing at 15 BPM and heart rate at 66 BPM, with the Range-Doppler map, spectrogram and chest motion" width="900">

</div>

---

## Table of contents

1. [Overview](#overview)
2. [Highlights](#highlights)
3. [Screenshots](#screenshots)
4. [Quick start](#quick-start)
5. [Architecture](#architecture)
6. [How it works](#how-it-works)
7. [Accuracy](#accuracy)
8. [Using a real capture](#using-a-real-capture)
9. [API reference](#api-reference)
10. [Configuration](#configuration)
11. [Security model](#security-model)
12. [Running in production](#running-in-production)
13. [Development](#development)
14. [Testing and quality](#testing-and-quality)
15. [Repository layout](#repository-layout)
16. [Troubleshooting](#troubleshooting)
17. [Known limitations](#known-limitations)
18. [Roadmap](#roadmap)
19. [Project history](#project-history)
20. [License](#license)

---

## Overview

FMCW radar is the kind found in cars, and it can measure a chest that moves by less than a millimetre.
WallVision implements the whole processing chain in readable Python. It simulates a person in front of a
77 GHz radar, or reads a recording from a Texas Instruments board, and finds out where the person is, how
fast they move, and how they breathe. A web console shows every stage.

| Part | Technology | Folder |
|---|---|---|
| Signal processing | Python, NumPy, SciPy, PyWavelets | [`backend/core/`](backend/core) |
| API | FastAPI, REST and WebSocket | [`backend/api/`](backend/api) |
| Console | Next.js, React, Plotly, Tailwind CSS | [`frontend/`](frontend) |
| Delivery | Docker Compose, nginx | [`compose.yaml`](compose.yaml) |

> [!WARNING]
> WallVision is for education and research. It is not a medical device, and it must not be used to watch
> people without their knowledge.

## Highlights

- **Nothing is made up.** Vital signs are measured from the phase of the signal, for simulations and
  recordings alike. When they cannot be measured, the console says why.
- **Tested against physics.** Tests simulate known scenes and check that range, velocity, breathing and
  heart rate come back out, and that noise and still objects give no vital signs.
- **A calibrated detector.** The OS-CFAR threshold accounts for the FFT window, so the false alarm rate
  is the one you set.
- **Heartbeat next to breathing.** Breathing moves the chest several times farther than the heart. It is
  fitted and subtracted before the heartbeat is searched.
- **Live or at once.** The same pipeline answers a REST call or streams its six stages over a WebSocket.
- **Accepts recordings.** Raw DCA1000 captures with many frames, in two sample orders.
- **Safe to leave running.** Limits on size, rate and parallel work, metrics, structured logs, and
  read-only containers without root.

---

## Screenshots

All pictures show the real console, running from the containers in this repository.

### Live pipeline

Each stage lights up when its result arrives, and the charts fill in along the way.

![The live view during stage 5 of 6, with a target already found and vital signs still being measured](docs/images/live-running.png)

### Simulation and recording

| A scene in the light theme | An uploaded capture |
|---|---|
| ![Dashboard with a person at 7.5 m, breathing at 22 BPM](docs/images/dashboard-light.png) | ![Upload view with a processed capture, breathing at 18 BPM](docs/images/upload.png) |

### When something cannot be measured

![A target moving at 2.4 m/s, and a note that chest motion can only be measured at rest](docs/images/moving-target.png)

<details>
<summary><b>On a phone</b></summary>
<br>
<img src="docs/images/mobile.png" alt="The console in a single column on a phone-sized screen" width="300">
</details>

---

## Quick start

You need [Docker](https://www.docker.com/products/docker-desktop) and Git.

```bash
git clone https://github.com/MuaazTasawar/wallvision.git
cd wallvision
docker compose up -d --build
```

Open <http://localhost:3000> and press **Run simulation**.

Some things to try:

| Change | What happens |
|---|---|
| Velocity to 2 m/s | The target moves up the map, and vital signs are no longer possible |
| Chest motion to 0.1 mm | Still measured, although a range bin is 1,500 times wider |
| Bandwidth to 4 GHz | Range gets four times finer, but the radar only sees 4.8 m far |
| False alarms to 1 in 100 (under *Processing*) | Noise shows up as targets |

Stop it with `docker compose down`.

---

## Architecture

### System overview

```mermaid
flowchart LR
    USER(["Browser"])

    subgraph COMPOSE["Docker Compose"]
        subgraph FE["frontend"]
            NGINX["nginx<br/>rate limit, security headers"]
            STATIC["Console<br/>static files"]
        end
        subgraph BE["backend (FastAPI)"]
            REST["REST API"]
            WS["WebSocket"]
            JOBS["Job runner<br/>a few at a time"]
            CORE["Signal processing"]
        end
    end

    USER -->|"one address, port 3000"| NGINX
    NGINX --> STATIC
    NGINX -->|"/api"| REST
    NGINX -->|"/ws"| WS
    REST --> JOBS
    WS --> JOBS
    JOBS --> CORE
```

The browser talks to one address. Only nginx has a published port; the backend can be reached from
inside the Compose network only. Nothing is stored: a request goes in, and a result comes out.

### The pipeline

```mermaid
flowchart TD
    SIM["Simulated scene"] --> S0
    BIN["Recorded capture"] --> S0
    S0["1 · Beat signals<br/>chirps × samples"] --> S1["2 · Range FFT<br/>how far"]
    S1 --> S2["3 · Doppler FFT<br/>how fast"]
    S2 --> S3["4 · OS-CFAR<br/>target or noise?"]
    S3 --> Q{"Target at rest?"}
    Q -->|no| WHY["Reason instead of<br/>vital signs"]
    Q -->|yes| PH["Phase of the target<br/>over many frames"]
    PH --> S4["5 · Wavelet transform<br/>spectrogram"]
    PH --> S5["6 · Breathing, then heartbeat"]
    PH -->|"unsteady or too short"| WHY
```

[`run_stages`](backend/core/pipeline.py) is the only place that knows this order. REST collects its
stages and the WebSocket sends them one by one, so the two cannot disagree.

### A live run

```mermaid
sequenceDiagram
    autonumber
    participant C as Console
    participant W as WebSocket
    participant J as Job runner
    participant P as Pipeline

    C->>W: scene as JSON
    W->>W: check the origin and every value
    loop six stages
        W->>J: next stage
        J->>P: run in a worker thread
        P-->>W: result of the stage
        W-->>C: step
        Note over C: the matching chart fills in
    end
    W-->>C: complete
    Note over C,W: the connection stays open for the next run
```

### Modules

```mermaid
flowchart LR
    MAIN["main"] --> ROUTES["api/routes"]
    MAIN --> SOCKET["api/websocket"]
    MAIN --> CONFIG["config"]
    MAIN --> OBS["api/observability"]
    MAIN --> LIMITS["api/limits"]
    ROUTES --> PIPE["core/pipeline"]
    SOCKET --> PIPE
    PIPE --> CHIRP["chirp_simulator"]
    PIPE --> DATA["dataset_loader"]
    PIPE --> RD["range_doppler"]
    PIPE --> CFAR["cfar"]
    PIPE --> VITAL["vital_signs"]
    PIPE --> MICRO["micro_doppler"]
```

`core/` knows nothing about HTTP and can be used on its own.

---

## How it works

### Distance

The radar sends a chirp, a tone that rises steadily. The echo returns late, so at any moment it is lower
than what is being sent. Mixing the two gives a tone whose frequency grows with the distance:

```text
f_beat = 2 · BW · r / (c · Tc)
```

A Fourier transform finds that frequency. Resolution depends on bandwidth alone: `c / (2 · BW)`, which is
15 cm at 1 GHz.

### Velocity

A frame holds 128 chirps. Between two of them, a moving target shifts the phase of its echo a little. A
second Fourier transform, from chirp to chirp, turns this into a velocity. Positive means moving away.

### Target or noise

A fixed threshold fails as soon as the noise changes. OS-CFAR compares each cell with its neighbours: it
sorts 16 of them, takes the 12th smallest as the noise level, and multiplies it by a factor α that follows
from the false alarm rate you choose:

```text
Pfa = Π (M − i) / (M − i + α)     for i = 0 … k−1
```

The formula assumes independent cells, but the FFT window makes neighbours alike. WallVision corrects for
that. Afterwards, sidelobes of a strong target are removed so that they do not appear as targets.

### Breathing and heartbeat

A range bin is 15 cm wide, and a chest moves by 2 mm. The distance does not reveal that, but the phase
does:

```text
Δφ = 4π · Δr / λ        2 mm at 77 GHz → 6.5 rad
```

One frame takes 8 ms, far too short for a breath. The phase is therefore followed over many frames:

```mermaid
flowchart LR
    A["One value<br/>per frame"] --> B{"Steady<br/>amplitude?"}
    B -->|yes| C["Unwrap the phase,<br/>remove the trend"]
    C --> D["Strongest tone<br/>4–42 BPM"]
    D --> E["Fit it and<br/>subtract it"]
    E --> F["Strongest tone<br/>48–132 BPM"]
    D -.-> BR(["Breathing"])
    F -.-> HR(["Heart rate"])
```

A rate is reported only if its peak stands clearly above the noise: 15 dB for breathing, 11 dB for the
heartbeat.

The wavelet spectrogram shows the same motion over time. Its window gets shorter as the frequency rises,
which suits slow breathing and a faster heartbeat in one picture.

## Accuracy

The [tests](backend/tests) check these on simulated scenes:

| Quantity | Tested over | Error allowed |
|---|---|---|
| Range | 0.5 to 18.5 m | One range bin (15 cm) |
| Velocity | −5 to +5 m/s | One velocity bin (0.24 m/s) |
| Breathing | 5 to 40 BPM, 0.5 to 10 mm | 0.5 BPM |
| Heart rate | 24, 60, 77 and 81 GHz | 1.5 BPM |
| False alarm rate | 1 in 100 to 1 in 10,000, three windows | 25 % of the setting |

> [!NOTE]
> These are results for simulated signals: one person, regular breathing, white noise. Real rooms and
> real people are harder, and WallVision has not been compared with a reference sensor.

---

## Using a real capture

The **Upload** view takes raw `.bin` files from a TI DCA1000 board with one receive channel. The file does
not describe itself, so enter the settings it was recorded with.

| Setting | Meaning |
|---|---|
| Chirps, samples | Shape of one frame. If it is wrong, the picture is meaningless |
| Frames per second | Needed to turn motion into BPM |
| Sample order | `I Q I Q`, or `I I Q Q` as written by two-lane devices |

Vital signs need at least **10 seconds** at **8 frames per second** or more, and a person at rest. The map
shows the first frame.

**No hardware?** Make a sample. It is synthetic too, but takes the same path as a real file:

```bash
cd backend
python -m tools.make_capture sample.bin --breathing 18 --heart 75
```

Upload it, press *Use the sample capture settings*, then *Process capture*. With `--breathing 0 --heart 0`
it becomes an object, and WallVision reports no vital signs.

This needs the Python setup from [Development](#development).

## API reference

| Method and path | Purpose |
|---|---|
| `POST /api/simulate` | Run the pipeline on a simulated scene, JSON body |
| `POST /api/upload-dataset` | Run it on a capture, multipart form with `file` |
| `GET /api/pipeline-steps` | Name, description and formula of each stage |
| `WS /ws/radar-stream` | The same scene as for `/api/simulate`, answered stage by stage |
| `GET /health` | The process is running (inside the network only) |
| `GET /metrics` | Prometheus metrics (inside the network only) |

Every field has a default, so `{}` is a valid scene:

```bash
curl -X POST http://localhost:3000/api/simulate \
  -H "Content-Type: application/json" \
  -d '{"target_range_m": 6, "breathing_rate_bpm": 20, "seed": 1}'
```

<details>
<summary><b>All fields</b></summary>

| Field | Default | Range |
|---|---|---|
| `target_range_m` | 4 | 0.5 to 20 |
| `target_velocity_mps` | 0 | −5 to 5 |
| `breathing_rate_bpm` | 15 | 5 to 40 |
| `breathing_amplitude_mm` | 2 | 0.1 to 10 |
| `enable_heartbeat` | true | |
| `heart_rate_bpm` | 66 | 50 to 130 |
| `snr_db` | 20 | 0 to 50, per sample |
| `seed` | random | Any whole number from 0, for repeatable noise |
| `bandwidth_ghz` | 1 | 0.1 to 4 |
| `center_freq_ghz` | 77 | 24 to 81 |
| `chirp_duration_us` | 64 | 10 to 500 |
| `num_chirps` | 128 | 16 to 512 |
| `num_samples` | 256 | 64 to 1024 |
| `sample_rate_mhz` | 4 | 1 to 20 |
| `window_type` | `hann` | `hann`, `blackman`, `rectangular` |
| `cfar_guard_cells` | 2 | 1 to 5 |
| `cfar_training_cells` | 8 | 4 to 16, per side |
| `cfar_pfa` | 1e-6 | 1e-8 to 0.01 |

The samples must fit into the chirp: `num_samples / sample_rate_mhz ≤ chirp_duration_us`.

An upload takes the fields from `bandwidth_ghz` down, plus `frame_rate_hz` (20; 1 to 200) and `iq_order`
(`iq` or `iiqq`).

</details>

The answer holds the map, its axes, the detections, the spectrogram and the phase signal.
`vital_signs_status` tells whether there are vital signs, and if not, why:

| Status | Meaning |
|---|---|
| `ok` | Breathing was measured. `heart_rate_bpm` is still `null` if no heartbeat stood out |
| `no_target` | Nothing was detected |
| `target_moving` | The person is not at rest |
| `capture_too_short`, `frame_rate_too_low` | The recording cannot show a breath |
| `weak_signal` | The echo is too unsteady |
| `phase_ambiguous` | The chest moves too far between two frames |
| `not_detected` | There is a target, but it does not breathe |

<details>
<summary><b>WebSocket messages</b></summary>

```text
→ {"target_range_m": 6}
← {"type": "step", "index": 0, "name": "Chirp Generation", "data": {…}}
  … one per stage, up to index 5
← {"type": "complete", "summary": {"num_detections": 1, "vital_signs_status": "ok"}}
```

The `data` of all steps together equals the answer of `/api/simulate`. Invalid input is answered with
`{"type": "error", "message": "…"}`, and the connection stays open.

</details>

| HTTP status | Meaning |
|---|---|
| `400` | The file does not fit the given shape |
| `413` | The file or request is too large |
| `422` | A value is invalid; the message names the field |
| `429` | Too many requests from one address |
| `503` | All workers are busy; try again after the given time |

## Configuration

Docker Compose works without any settings. To change them, copy [`.env.example`](.env.example) to `.env`:

| Variable | Default | Meaning |
|---|---|---|
| `PORT` | `3000` | Port of the console |
| `BIND_ADDRESS` | `127.0.0.1` | Interface it listens on; `0.0.0.0` opens it to the network |
| `MAX_UPLOAD_MB` | `64` | Largest capture |
| `MAX_CONCURRENT_JOBS` | `2` | Pipelines at the same time |
| `ALLOWED_ORIGINS` | empty | Other websites that may use the API from a browser |

A backend outside Compose reads the variables in [`backend/.env.example`](backend/.env.example). A bad
value stops it at start-up with a message.

---

## Security model

```mermaid
flowchart LR
    B["Browser"] -->|"5 requests/s, bursts of 20<br/>10 live connections"| N["nginx"]
    N -->|"origin, size and<br/>value checks"| A["API"]
    A -->|"2 jobs at a time,<br/>others wait 10 s"| P["Pipeline"]
```

| Risk | Protection |
|---|---|
| One visitor uses up the server | Limits on rate, connections, parallel jobs and waiting time |
| Huge or endless uploads | Counted while they arrive, also without a declared length |
| Another website uses the API through a visitor | CORS for REST, an origin check for the WebSocket |
| Script injection | A content security policy that allows no other servers |
| Errors reveal internals | Details go to the log, the visitor gets a general message |
| A container is taken over | No root, no capabilities, read-only file system |
| Recordings of people leak | Captures are processed and dropped, never kept |

## Running in production

- **Add HTTPS and a login.** There are no user accounts. Before you open WallVision beyond your computer,
  put a reverse proxy such as Caddy in front that handles both.
- **Mind the rate limit behind a proxy.** nginx counts per address. Behind another proxy all visitors share
  one, unless you set up nginx's `real_ip` module.
- **Plan memory.** The backend may use 2 GB. Raise `mem_limit` together with the number of jobs or the
  upload size.
- **Watch it.** Scrape `/metrics` from inside the Compose network:

| Metric | Watch for |
|---|---|
| `wallvision_jobs_rejected_total` | Increases: more work than workers |
| `wallvision_stage_seconds` | Rising: the server is overloaded |
| `wallvision_http_requests_total` | Status 500: something is broken |
| `wallvision_websocket_connections` | Near 50, the default maximum |

Logs are JSON, one line per request. The `X-Request-ID` header of an answer leads to its line.

---

## Development

You need Python 3.12 or newer and Node.js 22 or newer. Run each part in its own terminal.

```powershell
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1      # Linux or macOS: source venv/bin/activate
pip install -r requirements-dev.txt
uvicorn main:app --reload
```

```powershell
cd frontend
npm install
npm run dev
```

The console is at <http://localhost:3000>, and interactive API documentation at
<http://localhost:8000/docs>.

## Testing and quality

```powershell
cd backend
ruff check .
pytest --cov
```

```powershell
cd frontend
npm run lint
npm test
npm run build
```

Check a running stack from the outside:

```bash
docker compose exec backend python -m tools.smoke_test http://frontend:8080
```

```mermaid
flowchart LR
    PR["Push or pull request"] --> B["Backend<br/>lint, tests, 90 % coverage,<br/>known vulnerabilities"]
    PR --> F["Frontend<br/>lint, tests, build,<br/>known vulnerabilities"]
    PR --> S["Full stack<br/>build, start, simulate,<br/>upload, stream"]
```

## Repository layout

```text
wallvision/
├── backend/
│   ├── core/                 Signal processing, independent of the API
│   │   ├── chirp_simulator.py    Waveform, person, beat signals
│   │   ├── range_doppler.py      Both Fourier transforms
│   │   ├── cfar.py               Detection
│   │   ├── vital_signs.py        Phase, breathing, heartbeat
│   │   ├── micro_doppler.py      Wavelet spectrogram
│   │   ├── dataset_loader.py     DCA1000 captures
│   │   └── pipeline.py           The order of the stages
│   ├── api/                  REST, WebSocket, limits, logs and metrics
│   ├── models/schemas.py     Requests and responses
│   ├── tools/                Sample captures, smoke test
│   ├── tests/
│   ├── config.py             Settings
│   └── main.py               Application
├── frontend/
│   ├── src/app/              Page, theme, fonts
│   ├── src/components/       Controls and charts
│   ├── src/hooks/            Pipeline state, socket, theme, view
│   ├── src/lib/              API client
│   └── nginx.conf            Static files and proxy
├── docs/                     Production plan, images
├── .github/                  CI, dependency updates
└── compose.yaml
```

## Troubleshooting

| Problem | Solution |
|---|---|
| "Connecting" does not turn into "Connected" | The backend is not reachable. See `docker compose logs backend` |
| Port 3000 is in use | Set `PORT` in `.env` |
| No target, but a warning about the maximum range | Lower the bandwidth |
| An upload shows only noise | Chirps, samples or sample order do not match the recording |
| "The chest moves too far between two frames" | Record at a higher frame rate |
| `No module named 'core'` | Run commands from the `backend` folder |

## Known limitations

- **No wall is simulated.** The name states the goal, not a tested ability. Walls weaken 77 GHz signals
  strongly; radars for looking through walls use much lower frequencies.
- **One person.** Vital signs come from the strongest target only.
- **A simple heart rate.** Real breathing has harmonics that can fall on the heart rate, and they are not
  removed.
- **Reflections from the room** in the same range bin distort the phase. They are not removed.
- **One receive channel**, so there is no direction, only distance.
- **Not tested with a real board.** The capture formats are implemented from documentation and tested with
  synthetic files.

## Roadmap

- [ ] Check against recordings from a real board and a reference sensor
- [ ] Remove static reflections
- [ ] Several receive channels, and with them direction
- [ ] Follow a target over time

## Project history

<details>
<summary><b>Built in 14 phases</b></summary>

| Phase | Name | What was built |
|---|---|---|
| 0 | Project Init | Repository, base application |
| 1 | Chirp Simulator | Beat signals, target model |
| 2 | Range-Doppler and CFAR | Two-dimensional FFT, detector |
| 3 | Micro-Doppler and Vital Signs | Wavelet transform, rates |
| 4 | Dataset Loader and API | Captures, REST, WebSocket |
| 5 | Frontend Foundation | Next.js application, hooks |
| 6 | Radar Visualization | Map, targets, stage tracker |
| 7 | Vitals and Upload | Spectrogram, phase chart, uploader |
| 8 | UI Redesign | Themes, navigation |
| 9 | Signal Processing | Corrected physics, calibrated detection, measured vital signs, tests |
| 10 | Production API | Limits, logs, metrics, one shared pipeline |
| 11 | Dashboard | Next.js 16, one state, reconnects, phone layout, tests |
| 12 | Containers and CI | Hardened images, Compose, GitHub Actions |
| 13 | Documentation | This README, screenshots, license |

The [production plan](docs/production-plan.md) explains phases 9 to 13 and the defects they fixed.

</details>

## License

[MIT](LICENSE)
