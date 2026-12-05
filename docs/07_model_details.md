# Model and Algorithm Details

This document describes exactly what runs in Phase 1. Every number below is derived
from the code, not from an external model card. Where a component is planned rather
than implemented, it is marked **Phase 2**.

## 1. Component stack

| Stage | Implementation | Model / algorithm |
|---|---|---|
| Landmark extraction | MediaPipe Tasks `HolisticLandmarker` 0.10.35 | BlazePose + hand + face networks, CPU, VIDEO mode |
| Low-light enhancement | OpenCV 5.0.0 | Adaptive gamma, CLAHE on LAB L, bilateral filter |
| Feature construction | NumPy | Shoulder-centre/scale normalisation, 165-D |
| Segmentation | Custom | Hysteresis + pause count + preroll |
| Recognition | Custom | Banded DTW + distance/margin rejection |
| Sequence decoding (Phase 2) | Custom | Greedy / prefix-beam CTC |
| Speech output | Browser + pyttsx3/SAPI5 | Existing TTS engines, no trained model |
| Speech input | Browser Web Speech API | Browser vendor ASR; typed fallback |

## 2. MediaPipe Holistic Landmarker

### 2.1 Why the Tasks API

MediaPipe 0.10.35 on Python 3.14 ships the Tasks API, not the legacy
`mp.solutions.holistic` namespace. The project therefore uses
`mp.tasks.vision.HolisticLandmarker`.

Official task file:

```
models/checkpoints/mediapipe/holistic_landmarker.task   (13,683,609 bytes)
```

Downloaded by `scripts/download_models.py` from:

```
https://storage.googleapis.com/mediapipe-models/holistic_landmarker/
holistic_landmarker/float16/1/holistic_landmarker.task
```

The script writes the size and SHA-256 next to the file. This is a real public model,
not a fabricated checkpoint.

### 2.2 Outputs

| Output | Shape | Used? |
|---|---|---|
| Pose landmarks | (33, 4): x, y, z, visibility | Yes, 9 points |
| Left hand | (21, 3): x, y, z | Yes |
| Right hand | (21, 3) | Yes |
| Face | (478, 3) | Extracted, **not used yet** |
| Segmentation mask | — | Disabled |
| Face blendshapes | — | Disabled |

### 2.3 VIDEO mode constraints

- Timestamps must be strictly increasing. The extractor enforces this by bumping the
  timestamp by at least 1 ms.
- The video graph is sized to the input frame. A mid-session resolution change would
  abort it, so `_reset_graph()` rebuilds the task when `(height, width)` changes.
- One extractor per WebSocket session; task objects are not thread-safe. A lock guards
  `process()` anyway.

### 2.4 Measured cost

| Resolution | Mean | p95 | Pose detection | Hand detection |
|---|---|---|---|---|
| 640×480 | 125.74 ms | 151.31 ms | 100% | 62.5% |
| 1280×720 | 137.88 ms | 179.73 ms | 100% | 50% |

Four real ISL-CSLTR frames, 2 repeats, CPU. Hand rates are frame-level availability,
not recognition accuracy. Some ISL-CSLTR frames show only one hand or occluded hands.

## 3. Feature vector (165-D)

### 3.1 Layout

| Block | Points | Values per point | Dimensions |
|---|---|---|---|
| Pose | 9: nose(0), shoulders(11,12), elbows(13,14), wrists(15,16), hips(23,24) | x, y, z, visibility | 36 |
| Left hand | 21 | x, y, z relative to left wrist | 63 |
| Right hand | 21 | x, y, z relative to right wrist | 63 |
| Presence flags | left, right, pose | 1 each | 3 |
| **Total** | | | **165** |

`FEATURE_DIM = 9*4 + 2*21*3 + 3 = 165`.

### 3.2 Normalisation

Let `L = pose[11, :2]` (left shoulder), `R = pose[12, :2]` (right shoulder).

```
centre = (L + R) / 2
scale  = ||L - R||          (fallback 0.15 if < 1e-3)
pose_xy = (pose_xy - centre) / scale
pose_z  = pose_z / scale
hand_xyz = (hand_xyz - wrist_xyz) / scale
```

Consequences:

- **Translation invariance**: shoulder centre subtraction.
- **Scale invariance**: division by shoulder width.
- **Hand shape separated from arm position**: hands are wrist-relative; the pose
  block already encodes where the wrist is.
- A partially visible signer does not explode the coordinates because of the
  fallback scale.

### 3.3 Missing landmarks

If pose is missing, the vector is all zeros. If a hand is missing, its 63 values are
zero and the corresponding presence flag is 0. This lets the segmenter see gaps
instead of silently interpolating.

### 3.4 Temporal resampling

For DTW, sequences longer than 72 frames are uniformly resampled to 72 with
`np.linspace`, preserving the first and last frame. Shorter sequences are kept as-is.
This normalises signing speed and bounds DTW cost.

### 3.5 Measured cost

| Operation | Mean | p95 |
|---|---|---|
| 165-D feature extraction | 0.194 ms | 0.283 ms |
| Resample 45 → 72 | 0.100 ms | — |

## 4. Motion energy and segmentation

### 4.1 Motion energy

```
pose_delta = max_i || wrist_i(t) - wrist_i(t-1) ||      # shoulder-normalised
hand_delta = max over visible hands of
             mean_j || (hand_j(t) - wrist(t)) - (hand_j(t-1) - wrist(t-1)) ||
energy = max(pose_delta, 0.6 * hand_delta)
```

Using the maximum over wrists and hands makes the signal robust to one hand entering
or leaving the frame. Finger movement contributes at 0.6 weight.

### 4.2 Start/stop rule

| Parameter | Value |
|---|---|
| Start threshold | 0.012 |
| Stop threshold | 0.005 |
| Start confirmations | 2 consecutive frames |
| Pause frames to close | 6 |
| Minimum segment | 6 frames |
| Maximum segment | 120 frames |
| Preroll | 2 frames |

Hysteresis (`start > stop`) prevents flicker. The segment is trimmed to the first and
last moving frames plus preroll, so leading/trailing stillness does not distort DTW.

### 4.3 Sliding window

- Window: last 45 feature frames.
- Stride: at least 15 new frames between predictions.
- Active only while the segmenter is active.
- Only **accepted** window predictions are appended.
- The same cooldown and de-duplication rules apply.

This covers pause-free signing and held static signs. It is not a second recogniser;
it is a second *trigger* for the same DTW matcher.

## 5. Banded DTW

### 5.1 Frame distance

For frames `a_i`, `b_j` of dimension `D = 165`:

```
d(i, j) = sqrt( mean_k (a_i[k] - b_j[k])^2 )
```

RMS difference keeps distances comparable across dimensions and roughly in `[0, 3]`
for normalised landmarks.

### 5.2 Dynamic programme

```
dp[0,0] = 0
dp[i,j] = d(i-1,j-1) + min(dp[i-1,j-1], dp[i-1,j], dp[i,j-1])
band radius = max(6, round(0.2 * max(n, m)))
distance = dp[n,m] / (n + m)
```

The band prevents degenerate warping and reduces cost. The normalisation by `n + m`
keeps distances comparable across sequence lengths.

### 5.3 Prediction

For each label, keep the minimum distance over its templates. Rank labels by distance.

```
score = exp(-best_distance / temperature)      temperature = 0.18
margin = second_distance - best_distance
```

Accept only if:

1. `best_distance <= 0.62` (not an unknown sign), and
2. `margin >= 0.035` (not an ambiguous tie).

Otherwise return `accepted=false` with a reason. Rejections never append text.

### 5.4 Interpretation of `score`

`score` is a **monotone match score**, not a calibrated probability. The UI and API
say so (`confidence_meaning`, `calibrated: false`). A score of 0.9 means "close to a
template", not "90% chance this is correct".

### 5.5 Complexity

For `Q` query frames, `T` template frames and `V` templates:

```
time  ≈ O(V * Q * T * D) with banding
memory ≈ O(Q * T) per comparison
```

At `Q = 45`, `T = 72`, `D = 165`, `V` small, measured 4.49 ms per comparison. With
`V = 20` templates, a full prediction is roughly 90 ms worst case, which is still
within the frame budget if predictions are not run every frame (they are not).

### 5.6 Known weaknesses

- Template count grows linearly with vocabulary × samples.
- A single sloppy template can attract wrong matches.
- Distance thresholds are not signer-calibrated.
- No learned invariance to handedness, body size or style.
- Segmentation errors dominate the final result.

These are reasons for Phase 2, not hidden defects.

## 6. Continuous engine

### 6.1 Per-frame logic

```
append feature to recent deque (max 45)
segment = segmenter.update(...)
if segment:
    prediction = recognizer.predict(segment)
    handle(prediction, source="segment")
    reset window counter/deque
elif segmenter.active and len(recent) >= 45 and frames_since_window >= 15:
    prediction = recognizer.predict(last 45)
    if accepted: handle(prediction, source="window")
maybe_finalize(timestamp)
```

### 6.2 De-duplication

A label is not appended if it is the same as the last label and less than
`recognition_cooldown_s = 1.2 s` has elapsed. This prevents the sliding window from
appending `HELLO` five times.

### 6.3 Sentence finalisation

After at least one accepted label, no active segment, and `2.5 s` since the last
emission, the sentence is finalised. The text gets a final period. The user can also
send `{"type":"finalize"}`.

### 6.4 Gloss → text

A small explicit map handles the default vocabulary:

```
HELLO, HI        → hello
THANK_YOU        → thank you
PLEASE, HELP     → please, help
I, ME, YOU       → I, me, you
...
```

Unknown glosses are lowercased and underscores become spaces. The first letter is
capitalised once. **This is not translation**: it is a readable surface form of the
gloss sequence. ISL grammar (e.g. `YOU HOW`) remains visible in the gloss list.

## 7. Enrolment algorithm

1. Validate label (`^[A-Za-z0-9][A-Za-z0-9 _-]{0,31}$`), uppercase, spaces → `_`.
2. Require a `(T, 165)` finite array with `T >= 6` and non-zero content.
3. Cap to the last `3 × segment_max_frames` frames.
4. Compute per-frame energy from the stored feature vector.
5. Split into motion regions with the same hysteresis/pause logic.
6. Save each region (up to 6) as a separate `.npz` sample; warn if multiple.
7. If no motion is found, save the full recording and warn (static sign).
8. Invalidate the recogniser cache.

Storing multiple motion regions lets one recording contain repeated demonstrations.
It also documents a limitation: if the signer moves twice with different meanings, both
are saved under the same label.

## 8. Low-light enhancement

### 8.1 Analysis

```
gray = BGR → GRAY
mean, median, p10, p90, std = statistics
noise = 1.4826 * MAD(Laplacian(gray))
condition = very_dark if mean < 40
            dim       if mean < 85
            normal    otherwise
```

The Laplacian MAD is robust to genuine edges (fingers, clothing) compared with
variance, so a textured scene is not mistaken for a noisy sensor.

### 8.2 Gamma

```
gamma = log(target/255) / log(mean/255)     target = 135
gamma = clip(gamma, 0.35, 1.0)
```

A lookup table applies the gamma. Gamma is 1.0 when the frame is already bright.

### 8.3 CLAHE

CLAHE with `clipLimit=2.0`, `tileGridSize=(8,8)` on the L channel of LAB. Colour is
preserved; local contrast around hands and fingers is recovered.

### 8.4 Denoise

A bilateral filter (`d=5`, `sigmaColor=28`, `sigmaSpace=28`) is applied when
`noise_sigma > 14`, or forced. It is edge-preserving and much faster than non-local
means at 640×480.

### 8.5 Modes

| Mode | Behaviour |
|---|---|
| `off` | Analyse only; return original |
| `auto` | Enhance only if `condition != normal` |
| `on` | Always gamma + CLAHE (+ denoise per denoise mode) |

Every result carries before/after `LightingStats`, per-stage timing and the actual
gamma/clahe/denoise choices. The UI displays them.

### 8.6 What the measurements showed

- Brightness gain of 82–96 luma units on attenuated frames.
- Contrast gain of 14.6–25.1.
- Structure correlation with the original bright frame dropped from 0.85 (moderate)
  to 0.573 (very dark): enhancement cannot recover lost information.
- Pose detection was already 100% before enhancement; hand detection improved on
  attenuated frames (0.667→0.833, 0.167→0.667, 0→0.333).
- Therefore the claim is **visibility and hand-detectability improvement**, not a
  proven recognition-accuracy gain.

## 9. CTC decoder (Phase 2)

`backend/recognition/ctc.py` implements:

### 9.1 Greedy decode

```
ids = argmax(logits, axis=1)
collapse repeats; blank resets the repeat state
```

Correct CTC behaviour: `a a blank a` → `a a`, while `a a` → `a`.

### 9.2 Per-token score

Softmax per timestep, take the max probability for each emitted token. The docstring
explicitly says these are **not calibrated**.

### 9.3 Prefix beam decode

The module provides prefix beam search with blank/non-blank probabilities. This is the
decoder intended for the BiLSTM-CTC Phase-2 model. It is tested but currently unused
by the live path because no CTC model is trained.

## 10. Text-to-speech

### 10.1 Browser path

`SpeechSynthesis` with a selected `SpeechSynthesisVoice`, rate and pitch. Instant,
no server round-trip, voice availability depends on the OS/browser.

### 10.2 Backend path

`pyttsx3` on Windows → SAPI5.

Critical implementation detail: **SAPI5 COM objects are thread-affine, and reusing an
engine for a second synthesis can hang.** The service therefore:

1. Owns one dedicated worker thread (`isl-tts`).
2. Creates a **fresh engine per job** inside that thread.
3. Runs `save_to_file` + `runAndWait`.
4. Stops the engine in `finally`.
5. Times out after 90 s.
6. Shuts down cleanly via FastAPI lifespan (`services.tts.close()`).

Generated WAVs are cached by SHA-256 of `text|voice|rate`, with a strict filename
regex (`[a-f0-9]{20}\.wav`) to prevent path traversal.

### 10.3 Voice availability

The build machine exposes two en-US SAPI5 voices:

```
TTS_MS_EN-US_DAVID_11.0
TTS_MS_EN-US_ZIRA_11.0
```

No Indian English system voice is installed. The UI lists what exists rather than
pretending an Indian voice is present.

## 11. Speech recognition

Browser `webkitSpeechRecognition` / `SpeechRecognition`, `en-IN` where available,
with interim results and a typed fallback. If the browser or microphone is unavailable,
the user can still type. The backend does not record or transcribe audio.

## 12. Reproducibility notes

- All thresholds are environment-configurable.
- Scripts record hardware, dataset source, frame selection and protocol in JSON.
- Random noise in the low-light simulation uses a fixed seed (7).
- Timings exclude warm-up and use `time.perf_counter`.
- Tests use isolated temp directories; they do not mutate real data.
- No model weights other than the official MediaPipe task are required.
