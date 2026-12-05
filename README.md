# ISL Bridge

**A bidirectional Indian Sign Language (ISL) communication prototype.**

ISL Bridge is a research prototype that connects a Deaf or hard-of-hearing ISL user
and a hearing person who does not sign. It provides:

1. **Sign → text → speech**: live webcam signs are segmented from continuous motion,
   matched against an enrolled vocabulary, shown as glosses/sentences, and spoken.
2. **Speech → sign**: browser or typed speech is matched to a curated ISL phrase
   library; a verified ISL clip is shown when one exists.
3. **Text → speech**: typed or recognised text is spoken by the browser or the
   operating-system voice.

The system is honest about its scope. The shipped recogniser is a **limited-vocabulary
continuous DTW template baseline**, not a general ISL translator. Recognition accuracy
and signer-generalisation metrics are **not run** because no real enrolled ISL samples
exist in this repository. Nothing in this project fabricates a model checkpoint,
recognition score, or ISL video.

---

## Current status

| Area | Status | Evidence |
|---|---|---|
| Continuous motion segmentation + sliding-window fallback | Implemented | `backend/recognition/segmenter.py`, `engine.py` |
| Limited-vocabulary sign recognition (DTW templates) | Implemented; vocabulary empty until enrolment | `backend/recognition/template_engine.py` |
| Low-light enhancement (adaptive gamma + CLAHE + denoise) | Implemented and measured | `experiments/results/runtime_benchmark.json`, `lowlight_benchmark.json` |
| MediaPipe Holistic landmark extraction | Implemented and measured | 165-D features, CPU latency measured |
| Sign → text → speech | Implemented | `/ws/recognize`, browser `SpeechSynthesis`, `/api/tts` |
| Speech → sign | Implemented; all 10 library phrases are `verified:false` | `isl_library/metadata/phrases.json` |
| Text → speech | Implemented; browser + pyttsx3/SAPI5 | `POST /api/tts` |
| Recognition history + clear | Implemented | SQLite `data/app.db` |
| Automated tests | **95 passed** | `pytest -q`, ~18 s |
| End-to-end integration | **7/7 steps passed** | `experiments/results/integration_eval.json` |
| Recognition accuracy / unseen signer | **Not run** — no real enrolled samples | `scripts/evaluate_recognition.py` |
| BiLSTM-CTC neural recogniser | Designed and documented, **not trained** | `docs/07_model_details.md` |

---

## Screens

| Page | Purpose |
|---|---|
| **Dashboard** | System status, vocabulary size, privacy notice, quick actions |
| **Live Sign Recognition** | Camera, WebSocket streaming, low-light toggle, sentence building, enrolment, prerecorded-video analysis |
| **Speech to Sign** | Browser speech recognition / typed text, phrase matching, verified clip playback |
| **Text to Speech** | Text or recognised sentence, browser voice or backend SAPI5 voice |
| **Recognition History** | Saved transcripts, delete one, clear all |
| **Model Performance** | Measured experiment JSON only; absent experiments show **Not run** |
| **About** | Scope, architecture, dataset and limitations |

---

## Architecture

```
Browser (React + Vite + TypeScript)
  │  webcam JPEG frames over WebSocket          │  Web Speech API / typed text
  ▼                                             ▼
FastAPI backend                                 REST API
  ├─ adaptive low-light enhancement (OpenCV)     ├─ phrase library + verified ISL clips
  ├─ MediaPipe Holistic Landmarker (CPU)         ├─ pyttsx3 / SAPI5 text-to-speech
  ├─ 165-D shoulder-normalised features          ├─ SQLite history + enrolment metadata
  ├─ motion segmenter + sliding window           └─ measured evaluation results
  ├─ DTW template recogniser
  └─ gloss → readable text → sentence
```

Detailed design: [`docs/04_system_architecture.md`](docs/04_system_architecture.md).

---

## Quick start

### Prerequisites

- Windows 11, Python **3.14**, Node.js **24**
- A webcam for live recognition
- No GPU is required; the pipeline runs on CPU
- The target machine used for the recorded benchmarks is an Intel Core i5-13450HX /
  16 GB RAM / RTX 3050 6 GB laptop; the GPU is not used

### 1. Backend

```powershell
cd C:\Users\mvkas\OneDrive\Desktop\miniproject
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe scripts\download_models.py
.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

`scripts/download_models.py` fetches the official MediaPipe Holistic Landmarker task
file (≈13.7 MB) and writes a SHA-256 metadata file beside it. It does not invent or
bundle a custom checkpoint.

Open <http://127.0.0.1:8000/docs> for the generated API documentation.

### 2. Frontend

Production build (served by FastAPI at <http://127.0.0.1:8000/>):

```powershell
cd frontend
npm install
npm run build
```

Development server with hot reload (proxy to port 8000):

```powershell
cd frontend
npm run dev
```

The Vite dev server runs at <http://127.0.0.1:5173>. The backend allows CORS from
5173 and 4173.

### 3. First run: enrol signs

The recogniser has no vocabulary until real samples are enrolled.

1. Open **Live Sign Recognition**.
2. Switch to **Enrolment** mode.
3. Enter a gloss label (e.g. `HELLO`), perform the sign clearly, pause, and commit.
4. Repeat **at least two samples per sign**, preferably from **more than one signer**.
5. Switch back to **Recognition** and sign continuously.

Enrolment stores only 165-D landmark sequences in `datasets/processed/enrollment/`
and metadata in SQLite. Camera frames and audio are not stored.

### 4. Speech → sign

All phrase entries in `isl_library/metadata/phrases.json` start with
`"verified": false` and no clip. The UI therefore reports the phrase as unsupported.
To make a phrase available:

1. Record or obtain an ISL clip with permission.
2. Verify it against a certified ISL demonstration.
3. Upload it through the Speech-to-Sign page or `POST /api/library/{id}/video`
   with `verified=true` and a source note.

No ASL clip, synthetic gesture, or unverified animation is substituted.

---

## Configuration

Copy `.env.example` to `.env` and edit values. Every setting uses the `ISL_` prefix.

Key values:

| Variable | Default | Meaning |
|---|---|---|
| `ISL_HOST`, `ISL_PORT` | `127.0.0.1`, `8000` | Bind address |
| `ISL_LOW_LIGHT_THRESHOLD` | `85` | Mean luma below this triggers enhancement |
| `ISL_VERY_DARK_THRESHOLD` | `40` | "very dark" classification |
| `ISL_ENHANCE_TARGET_MEAN` | `135` | Target mean luma for gamma |
| `ISL_TEMPLATE_MAX_DISTANCE` | `0.62` | Reject matches farther than this DTW distance |
| `ISL_TEMPLATE_MIN_MARGIN` | `0.035` | Reject ambiguous best/runner-up pairs |
| `ISL_SENTENCE_FINALIZE_S` | `2.5` | Quiet period before a sentence is finalised |
| `ISL_TTS_RATE` | `165` | SAPI5 speaking rate |
| `ISL_LIBRARY_MATCH_THRESHOLD` | `0.55` | Minimum phrase-match score |

---

## Tests and evaluation

### Automated tests

```powershell
.venv\Scripts\python.exe -m pytest -q
```

Current result: **95 passed, 1 warning in ~18 s**. Tests use an isolated temporary
data/library/experiments directory, so they do not mutate the real database or
phrase metadata.

### Reproduce measured experiments

The ISL-CSLTR archive is required for the vision benchmarks. It is **not** committed
because it is 8.3 GB; see [`docs/06_dataset_comparison.md`](docs/06_dataset_comparison.md).

```powershell
# Latency of enhancement, MediaPipe, features and DTW on real ISL-CSLTR frames
.venv\Scripts\python.exe scripts\run_benchmarks.py

# Controlled low-light degradation of real ISL frames (simulation, labelled as such)
.venv\Scripts\python.exe scripts\run_lowlight_benchmark.py

# End-to-end HTTP/WebSocket integration (starts the real app in-process)
.venv\Scripts\python.exe scripts\run_integration_eval.py

# Recognition accuracy; writes nothing unless real enrolled samples exist
.venv\Scripts\python.exe scripts\evaluate_recognition.py
```

Results are written to `experiments/results/` and rendered by **Model Performance**.
`recognition_eval.json` is intentionally absent, so the page reports **Not run**.

### Measured highlights (current machine)

| Measurement | Result |
|---|---|
| Enhancement, 640×480 bright | 10.77 ms mean |
| Enhancement, 640×480 low-light | 23.03 ms mean |
| Enhancement, 1280×720 low-light | 123.78 ms mean |
| MediaPipe Holistic, 640×480 | 125.74 ms/frame |
| MediaPipe Holistic, 1280×720 | 137.88 ms/frame |
| 165-D feature extraction | 0.194 ms |
| Banded DTW, 45×165 vs 72×165 | 4.49 ms |
| Live WebSocket, real ISL frames | 222.38 ms/frame server time |
| Video analysis, 6 real frames | 1.91 s |
| Integration | 7/7 steps passed |

These are wall-clock measurements with warm-up excluded. They are machine-specific
and should be re-run on the review laptop. Full tables and interpretation:
[`docs/08_evaluation.md`](docs/08_evaluation.md).

---

## API overview

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/health` | Component status, model, TTS voices, counts |
| `GET` | `/api/config` | Runtime configuration and honest capability flags |
| `GET` | `/api/system/status` | Platform/library versions |
| `POST` | `/api/recognition/analyze-video` | Analyse an uploaded prerecorded video |
| `GET` | `/api/recognition/annotated/{name}` | Download an annotated analysis video |
| `WS` | `/ws/recognize` | Live frames, enrolment, sentence state |
| `GET/POST/DELETE` | `/api/enrollment/*` | Vocabulary, video import and sample management |
| `GET/POST/DELETE` | `/api/history/*` | Transcript history |
| `POST` | `/api/tts` | Render text to a WAV file |
| `GET` | `/api/tts/audio/{name}` | Retrieve generated audio |
| `GET` | `/api/library` | Phrase library and availability |
| `POST` | `/api/library/match` | Match text to a phrase |
| `POST/DELETE` | `/api/library/{id}/video` | Upload or remove a verified clip |
| `GET` | `/api/evaluation` | Measured results; missing experiments reported |

Interactive docs: `/docs`. Unknown `/api/*` paths return JSON 404, not the SPA.

### WebSocket protocol (summary)

Send:

- Binary JPEG frame
- `{"type":"config","enhance":"auto|off|on","denoise":"auto|off|on"}`
- `{"type":"clear"}` / `{"type":"finalize"}`
- `{"type":"enroll_commit","label":"HELLO"}` in `mode=enroll`
- `{"type":"enroll_clear"}`

Receive:

- `ready`, `frame`, `config`, `cleared`, `finalized`, `enrollment_result`, `error`

Each `frame` message includes the annotated JPEG (base64), lighting before/after
statistics, landmark status, recognition state, and per-stage timing.

---

## Project layout

```
backend/
  api/            FastAPI routes, WebSocket, dependencies
  core/           errors, logging
  library/        verified ISL phrase library
  preprocessing/  adaptive low-light enhancement
  recognition/    features, segmenter, DTW, template recogniser, CTC decoder, engine
  services/       enrolment, vocabulary
  speech/         pyttsx3 / SAPI5 TTS worker
  storage/        SQLite repository and landmark sample storage
  vision/         MediaPipe Holistic extractor, drawing
frontend/         React + TypeScript + Vite UI
scripts/          model download, benchmarks, low-light, integration, recognition evaluation
tests/            pytest suite (95 tests)
docs/             design, research, evaluation, limitations, progress, review deck
experiments/results/  measured JSON only (no invented numbers)
isl_library/      phrase metadata + verified clip storage
models/           downloaded model assets (not committed)
datasets/         raw/processed data (large archives not committed)
```

---

## Privacy

- Camera frames are processed **in memory** for the current WebSocket session and
  are not stored by the backend.
- Audio is not recorded by the backend. Browser speech recognition may use the
  browser vendor's service depending on the browser; this is disclosed in the UI.
- History contains text, glosses, source and score only; the user can delete one
  entry or clear all entries.
- Generated TTS WAV files are cached locally in `data/audio/` and can be cleared.
- Enrolment stores landmark sequences, not images.
- Everything except optional browser speech recognition runs locally.

---

## Honest limitations (short version)

- **Limited vocabulary.** The recogniser only knows signs that were explicitly
  enrolled; it is not a general ISL recogniser.
- **No recognition accuracy claim.** No real ISL enrolment data exists yet, so
  accuracy, coverage and unseen-signer metrics are not reported.
- **No ISL translation.** Glosses are converted with a small surface map into
  readable English; this is not grammatical ISL-to-English translation.
- **Speech-to-sign is a verified-clip library.** It cannot synthesise arbitrary ISL.
- **Low-light results are a simulation.** Real bright ISL frames were attenuated;
  pose detection was already robust, so the measured benefit is mainly visibility,
  contrast and hand detection, not a proven recognition-accuracy gain.
- **Scores are not calibrated probabilities.** They are distance-derived match
  scores, labelled as such in the UI.

Full discussion: [`docs/09_limitations.md`](docs/09_limitations.md).

---

## Documentation map

| Document | Contents |
|---|---|
| [`docs/01_problem_statement.md`](docs/01_problem_statement.md) | Problem, users, constraints, scope |
| [`docs/02_objectives.md`](docs/02_objectives.md) | Objectives and measurable success criteria |
| [`docs/03_research_gap.md`](docs/03_research_gap.md) | Related work and the gap addressed |
| [`docs/04_system_architecture.md`](docs/04_system_architecture.md) | Components, flows, APIs, data model |
| [`docs/05_model_comparison.md`](docs/05_model_comparison.md) | Candidate recognition models and decision |
| [`docs/06_dataset_comparison.md`](docs/06_dataset_comparison.md) | ISL dataset comparison and licensing |
| [`docs/07_model_details.md`](docs/07_model_details.md) | Features, segmenter, DTW, neural roadmap |
| [`docs/08_evaluation.md`](docs/08_evaluation.md) | Protocols, measured results, not-run items |
| [`docs/09_limitations.md`](docs/09_limitations.md) | Threats to validity and ethical limits |
| [`docs/PROJECT_PROGRESS.md`](docs/PROJECT_PROGRESS.md) | Build/test progress and remaining work |
| [`docs/10_review_presentation.md`](docs/10_review_presentation.md) | Slide-by-slide review deck |
| [`docs/11_review_checklist.md`](docs/11_review_checklist.md) | Demo script, checklist, likely questions |

---

## References and licences

- **ISL-CSLTR**: Indian Sign Language Corpus, Mendeley Data,
  <https://data.mendeley.com/datasets/4xrzbz8kbk/1>, **CC BY 4.0**.
- **MediaPipe Holistic Landmarker**: Google MediaPipe, Apache 2.0.
- **ISLRTC**: Indian Sign Language Research and Training Centre,
  <https://islrtc.nic.in/>, reference for ISL vocabulary and verification.
- Python packages retain their own licences; see `requirements.txt`.

This project is a research prototype, not a certified accessibility or medical
device. Do not use it as the sole communication channel in an emergency.
