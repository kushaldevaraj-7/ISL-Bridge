# System Architecture

## 1. Overview

ISL Bridge is a local client–server application:

- **Frontend**: React 19 + TypeScript + Vite. It owns camera/microphone access,
  browser speech APIs, video playback and all visual feedback.
- **Backend**: FastAPI on Python 3.14. It owns MediaPipe inference, enhancement,
  recognition, phrase matching, SQLite persistence and SAPI5 speech synthesis.
- **Transport**: HTTP/JSON for request–response operations; one WebSocket per live
  recognition session for binary JPEG frames.

The backend also serves the built frontend, so a review demo needs only
`http://127.0.0.1:8000/`.

```mermaid
flowchart LR
    subgraph Browser
        CAM[Camera / getUserMedia]
        MIC[Web Speech API]
        UI[React pages]
        BVOICE[SpeechSynthesis]
        VID[Verified ISL video]
    end

    subgraph FastAPI[FastAPI backend]
        WS[WebSocket /ws/recognize]
        REST[REST routers]
        ENH[Adaptive enhancement]
        MP[MediaPipe Holistic]
        FEAT[165-D features]
        SEG[Motion segmenter]
        REC[DTW template recogniser]
        ENG[Continuous engine]
        LIB[Phrase library]
        TTS[SAPI5 TTS worker]
        DB[(SQLite)]
        FS[(Landmark .npz / audio / clips)]
        EVAL[(Measured JSON)]
    end

    CAM -->|JPEG frames| WS
    UI -->|HTTP JSON| REST
    MIC -->|transcript| REST
    WS --> ENH --> MP --> FEAT --> SEG --> REC --> ENG
    ENG -->|glosses + text + timing| WS
    WS -->|annotated JPEG| UI
    REST --> LIB
    REST --> TTS
    REST --> DB
    TTS --> FS
    LIB --> FS
    DB --> FS
    REST --> EVAL
    UI --> BVOICE
    UI --> VID
```

## 2. Component responsibilities

| Component | File | Responsibility |
|---|---|---|
| App + lifespan | `backend/main.py` | Routers, CORS, error handlers, SPA serving, TTS shutdown |
| Config | `backend/config.py` | `ISL_*` env settings, paths, thresholds |
| Service container | `backend/api/deps.py` | Repository, vocabulary, enrolment, TTS, library, start time |
| Live socket | `backend/api/ws.py` | Session lifecycle, frame decode, enhancement, landmarks, recognition, enrolment, timing |
| Landmarks | `backend/vision/landmarks.py` | MediaPipe Holistic Tasks API, VIDEO timestamps, graph reset on resolution change |
| Drawing | `backend/vision/drawing.py` | Pose/hand overlay on the returned frame |
| Enhancement | `backend/preprocessing/enhancement.py` | Luma analysis, gamma, CLAHE, bilateral denoise, before/after stats |
| Features | `backend/recognition/features.py` | Shoulder-centred, scale-normalised 165-D vectors; motion energy |
| Segmenter | `backend/recognition/segmenter.py` | Hysteresis start/stop, pause count, max length, preroll |
| Template recogniser | `backend/recognition/template_engine.py` | Banded DTW nearest template, distance/margin rejection |
| CTC decoder | `backend/recognition/ctc.py` | Greedy + prefix beam decode for the Phase-2 neural path |
| Continuous engine | `backend/recognition/engine.py` | Segment/window fusion, cooldown, sentence finalisation, gloss surface |
| Enrolment | `backend/services/enrollment.py` | Label validation, motion region split, segment storage |
| Vocabulary cache | `backend/services/vocabulary.py` | Loads templates, invalidates after enrolment |
| Repository | `backend/storage/repository.py` | SQLite history and sample metadata, `.npz` arrays |
| Phrase library | `backend/library/service.py` | Metadata, fuzzy match, verified clip upload/delete |
| TTS | `backend/speech/tts.py` | Dedicated worker thread, fresh SAPI5 engine per job, cache |
| Video recognition | `backend/services/video_recognition.py` | Uploaded video → sampled frames → landmarks → engine |
| Evaluation API | `backend/api/routes_evaluation.py` | Reads only measured JSON; reports missing experiments |

## 3. Live recognition flow

```mermaid
sequenceDiagram
    participant B as Browser
    participant W as WebSocket
    participant E as Enhancement
    participant M as MediaPipe
    participant S as Segmenter
    participant R as DTW recogniser
    participant G as Engine

    B->>W: connect /ws/recognize?mode=recognize&enhance=auto
    W-->>B: ready {vocabulary, privacy}
    loop Every captured frame (~5–10 fps)
        B->>W: binary JPEG
        W->>E: decode + bound long side to 720 px
        E->>E: analyze luma/noise, gamma + CLAHE + optional denoise
        E->>M: enhanced BGR frame + monotonic timestamp
        M-->>W: pose(33), left hand(21), right hand(21), face(478)
        W->>W: features_from_landmarks -> 165-D
        W->>S: update(landmarks, feature, timestamp)
        alt motion burst complete
            S-->>G: Segment(T,165)
            G->>R: predict(segment)
            R-->>G: label / rejected + score + margin
        else pause-free or held sign
            G->>R: predict(last 45 frames)
            R-->>G: accepted label only
        end
        G-->>W: glosses, text, events, counters
        W->>W: draw landmarks + JPEG encode
        W-->>B: frame {image, lighting, landmarks, recognition, timing}
    end
    B->>W: {"type":"finalize"}
    W-->>B: finalized {text}
```

### 3.1 Frame path details

1. Browser captures at a capped rate and sends JPEG. The server rejects payloads over
   `ISL_MAX_FRAME_BYTES` (3 MB).
2. The server bounds the long side to 720 px with `INTER_AREA`. This keeps MediaPipe
   cost predictable while preserving finger detail.
3. Enhancement returns an image plus `LightingStats` before/after and per-stage time.
4. MediaPipe runs in VIDEO mode. Timestamps must be strictly increasing; the extractor
   enforces this. If the frame resolution changes mid-session, the task graph is
   rebuilt because MediaPipe's video graph is sized to the previous frame.
5. Features are computed even when pose is missing (zero vector + flags), so the
   segmenter can see gaps.
6. The engine either consumes a completed motion segment or a sliding window.
7. The server returns the annotated frame and a full state snapshot.

### 3.2 Why both segmentation and sliding windows?

| Situation | Segmenter | Sliding window |
|---|---|---|
| Sign with clear movement and pause | Produces one segment | Not needed |
| Several signs with short pauses | One segment per burst | Not needed |
| Continuous signing without pauses | Segment may be long or late | Provides periodic predictions |
| Static/held sign | Little endpoint motion; may not start | Provides predictions while active |
| Very short sign (< 6 frames) | Rejected as too short | May still be covered |

Window predictions are only emitted when accepted, and the same cooldown/dedup rules
apply, so the two paths do not double-append.

## 4. Recognition state machine

```mermaid
stateDiagram-v2
    [*] --> Idle
    Idle --> Buffering: energy ≥ start_threshold (2 confirmations)
    Buffering --> Buffering: energy ≥ stop_threshold
    Buffering --> Closing: energy < stop_threshold for 6 frames
    Buffering --> Closing: buffer reaches max_frames
    Closing --> Predict: build trimmed segment
    Predict --> Accepted: distance ≤ 0.62 and margin ≥ 0.035
    Predict --> Rejected: too far / ambiguous / too short
    Accepted --> Idle: append label (cooldown/dedup)
    Rejected --> Idle: emit reason, no text
    Accepted --> Finalized: quiet for 2.5 s
    Finalized --> Idle: new sign or clear
```

State held per WebSocket session:

- segmenter buffer, previous landmarks, start confirmation, still count;
- recent 45-frame deque for the sliding window;
- accepted labels and scores;
- last label/time for cooldown;
- finalisation flag and event list;
- counters for segments, accepted and rejected.

No session state is shared between users.

## 5. Data model

### 5.1 SQLite (`data/app.db`)

```sql
history(
  id INTEGER PRIMARY KEY,
  text TEXT NOT NULL,
  glosses TEXT NOT NULL,      -- JSON array
  status TEXT NOT NULL,       -- recognized | manual | ...
  confidence REAL,            -- mean match score, not calibrated
  source TEXT NOT NULL,       -- live | video | manual
  created_at TEXT NOT NULL
)

samples(
  id TEXT PRIMARY KEY,        -- uuid hex
  label TEXT NOT NULL,        -- normalised gloss
  signer TEXT,                -- optional signer id
  source TEXT NOT NULL,       -- live-enrollment | import | ...
  path TEXT NOT NULL,         -- .npz path
  frames INTEGER NOT NULL,
  feature_dim INTEGER NOT NULL,
  created_at TEXT NOT NULL
)
```

`PRAGMA journal_mode=WAL` and `foreign_keys=ON`. Writes are guarded by a re-entrant lock.

### 5.2 Landmark samples

`datasets/processed/enrollment/<LABEL>/<uuid>.npz` contains:

- `features`: `(T, 165)` float32
- `label`, `signer`, `created_at`: string arrays

No image or video is stored.

### 5.3 Phrase library

`isl_library/metadata/phrases.json` is the source of truth:

```json
{
  "id": "thank_you",
  "text": "Thank you",
  "aliases": ["thanks", "thankyou"],
  "isl_gloss": "THANK YOU",
  "video": null,
  "verified": false,
  "available": false,
  "source": "To be recorded and verified...",
  "reference_url": "https://islrtc.nic.in/"
}
```

`available = verified && video file exists`. The API recomputes this on every read so
deleting a file cannot leave a stale "available" flag.

### 5.4 Measured results

`experiments/results/*.json` are written only by scripts. The API does not synthesise
or interpolate values. `recognition_eval.json` is deliberately absent.

## 6. REST and WebSocket interfaces

### 6.1 System

| Method | Path | Response |
|---|---|---|
| GET | `/api/health` | status, component health, model path/version, TTS voices, DB stats, library counts |
| GET | `/api/config` | feature dim, thresholds, privacy flags, methods |
| GET | `/api/system/status` | OS, Python, NumPy, OpenCV, MediaPipe versions |

### 6.2 Recognition

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/recognition/analyze-video` | Upload MP4/WebM/MOV; sample frames; return glosses, ratios, warnings |
| GET | `/api/recognition/annotated/{name}` | Download the annotated analysis video |
| WS | `/ws/recognize` | Live stream; query `mode`, `enhance`, `denoise`, `signer` |

### 6.3 Enrolment, history, TTS, library

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/enrollment/vocabulary` | Labels, sample counts, signers |
| POST | `/api/enrollment/video` | Import a sign sample from an uploaded video |
| DELETE | `/api/enrollment/label/{label}` | Delete all samples for a label |
| DELETE | `/api/enrollment/sample/{id}` | Delete one sample |
| GET | `/api/history` | Paginated history |
| POST | `/api/history` | Save transcript |
| DELETE | `/api/history/{id}` | Delete one |
| DELETE | `/api/history` | Clear all |
| GET | `/api/tts/voices` | SAPI5 voices |
| POST | `/api/tts` | Text, voice, rate → WAV metadata |
| GET | `/api/tts/audio/{name}` | WAV file (hash filename validation) |
| DELETE | `/api/tts/cache` | Clear generated audio |
| GET | `/api/library` | Phrase list with availability |
| POST | `/api/library/match` | Text → phrase, score, supported flag |
| POST | `/api/library/{id}/video` | Upload clip + verification |
| DELETE | `/api/library/{id}/video` | Remove clip |
| GET | `/api/library/{id}/video` | Stream clip |
| PATCH | `/api/library/{id}` | Update metadata/verification |

### 6.4 Evaluation

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/evaluation` | All present result JSON + missing keys |
| GET | `/api/evaluation/experiment-log` | Append-only experiment log |

## 7. Frontend architecture

- `App.tsx` defines the seven routes.
- `Layout.tsx` provides navigation, camera/mic indicators and system status.
- `useSystem.tsx` polls `/api/health` and vocabulary.
- `useCamera.ts` owns `getUserMedia`, device selection and frame capture.
- `useRecognitionSocket.ts` manages the WebSocket, binary frames, reconnection,
  state updates and commands.
- `useSpeechRecognition.ts` wraps `webkitSpeechRecognition` with typed fallback.
- `useTTS.ts` prefers `speechSynthesis`, falls back to `POST /api/tts`.
- `lib/api.ts` is the typed API client; `lib/types.ts` mirrors backend payloads.
- `styles.css` is a single design system with responsive layout and dark surfaces.

The UI never computes recognition itself; it renders backend state. This keeps the
demo honest and the logic testable.

## 8. Failure handling

| Failure | Behaviour |
|---|---|
| Missing MediaPipe model | Health shows `ok:false`; socket sends `error` and closes 1011; README/script to fix |
| Camera denied | UI shows a clear message; typed/text-to-speech remain usable |
| Frame too large | `error` message; frame skipped |
| JPEG decode failure | `error` message; session continues |
| Resolution change | Extract graph rebuilt; session continues |
| Enhancement error | `error` message; frame skipped |
| No enrolled vocabulary | Predictions rejected with "No enrolled signs yet" |
| Ambiguous/far match | Rejected with reason and runner-up; no text appended |
| TTS engine hang | 90 s job timeout; dedicated worker; fresh engine per job |
| Missing verified clip | `supported:false` + honest reason + suggestions |
| Unknown API path | JSON 404, not SPA HTML |
| Unhandled exception | JSON 500 + logged traceback |

## 9. Performance design choices

| Choice | Reason |
|---|---|
| JPEG over WebSocket (not WebRTC) | Simple, debuggable, works through FastAPI; ~222 ms/frame measured |
| Bound long side to 720 px | Keeps MediaPipe CPU cost ~126–138 ms/frame |
| 165-D features, not raw video | Small, fast, privacy-friendly, trainable later |
| Resample to 72 frames for DTW | Bounds cost (4.5 ms) and normalises speed |
| Banded DTW (20%) | Avoids pathological alignments and halves cost |
| Sliding window 45 / stride 15 | Covers held/pause-free signs without emitting every frame |
| Cooldown 1.2 s | Prevents duplicate labels |
| Enhancement auto-off in bright light | Saves ~10–25 ms/frame when not needed |
| CPU only | Reproducible on the target laptop; GPU not required |

## 10. Security and privacy boundaries

- Bind to `127.0.0.1` by default.
- CORS restricted to local dev ports.
- Frame size and video upload size bounded.
- TTS filenames validated with a strict hash regex (no path traversal).
- Label validation prevents path injection in enrolment folders.
- Phrase IDs are fixed metadata keys.
- No authentication: it is a local prototype, not a multi-user service.
- No camera/audio persistence; only explicit transcript save and enrolment arrays.
- Browser speech recognition may leave the machine depending on browser vendor; the
  UI discloses this and offers typed input.

## 11. Extension points

1. Replace `TemplateRecognizer` with a CTC model implementing the same
   `predict(features) -> Prediction` interface.
2. Add a signer-normalisation adapter (per-signer mean/variance) before features.
3. Feed face/upper-body non-manual features into a second stream.
4. Add a verified-clip recorder directly in the browser.
5. Replace the gloss surface map with a learned ISL→English translation model once
   a parallel corpus is licensed.
