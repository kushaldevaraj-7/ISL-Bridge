# Evaluation: Protocols, Measured Results, and Not-Run Items

## 1. Principles

1. Every number comes from a script run on this machine and is stored in
   `experiments/results/*.json`.
2. Missing experiments are reported as **Not run**. They are never estimated,
   interpolated or filled with plausible-looking values.
3. Recognition accuracy is not reported because there are no real enrolled samples.
4. The low-light experiment is a **controlled simulation** of real frames, clearly
   labelled as such.
5. Timings are wall-clock (`time.perf_counter`), warm-up excluded, and machine-specific.

## 2. Test suite

```powershell
.venv\Scripts\python.exe -m pytest -q
```

```
95 passed, 1 warning in 17.71s
```

The warning is a Starlette deprecation notice about `httpx` in `TestClient`; it does
not affect behaviour.

### Coverage areas

| Area | Representative tests |
|---|---|
| Enhancement | gamma monotonicity, bright-frame no-op, CLAHE/denoise behaviour, stats |
| Features | dimension, shoulder normalisation, missing-hand flags, motion energy |
| Landmarks | model availability, monotonic timestamps, resolution reset |
| DTW / template engine | distance properties, rejection by distance, rejection by margin, scoring |
| Segmenter / engine | motion burst detection, pause close, sliding window, dedup, finalisation |
| CTC | greedy collapse, blank handling, prefix beam |
| Enrolment | label validation, short sequence rejection, multi-region split, signer labels |
| API | health/config, history CRUD, library match/upload/delete, TTS, evaluation |
| WebSocket | ready handshake, frame round-trip, invalid command, size limit |
| Video | upload validation, analysis response, detection ratios |
| Evaluation metrics | top-1, coverage, macro-F1, rejection counts as error |

Tests use `tests/conftest.py` to redirect data, library, experiments and enrolment to
temporary directories. The real `data/app.db` and `isl_library/` are not mutated.

## 3. End-to-end integration

Script: `scripts/run_integration_eval.py`  
Result: `experiments/results/integration_eval.json`  
Protocol: real FastAPI app in-process, isolated temp data directory, real HTTP and
WebSocket calls, real ISL-CSLTR frames.

| # | Step | Passed | Latency | Key detail |
|---|---|---|---|---|
| 1 | REST health and component status | Yes | 756.45 ms | cold start includes TTS voice enumeration |
| 2 | Speech text → ISL phrase match | Yes | 66.76 ms | "Thank you" score 1.0, `supported:false`, honest reason |
| 3 | Text → speech synthesis and playback | Yes | 316.97 ms | 3.16 s WAV, 22050 Hz, 139,582 bytes, pyttsx3/SAPI5 |
| 4 | Live WebSocket frame round-trip | Yes | 229.65 ms | 3 real frames, pose 3/3, hands 3/3, server mean 222.38 ms |
| 5 | Prerecorded ISL video analysis | Yes | 1,905.91 ms | 6 frames, pose ratio 1.0, hand ratio 0.833 |
| 6 | History create/list/clear | Yes | 109.03 ms | created 1, listed 1, cleared 1 |
| 7 | Evaluation endpoint honesty | Yes | 15.18 ms | missing experiments listed as not run |

**Summary: 7/7 passed, 0 failed.**

### 3.1 Interpretation

- The communication paths are wired correctly end-to-end.
- Recognition output is empty because no signs are enrolled; the pipeline itself is
  exercised and reports that honestly.
- The cold health latency is dominated by first-time SAPI5 voice enumeration, not by
  the recognition path.
- Video analysis is slower than live because it processes 6 frames synchronously and
  includes a full MediaPipe graph lifetime.

## 4. Runtime benchmark

Script: `scripts/run_benchmarks.py`  
Result: `experiments/results/runtime_benchmark.json`  
Frame source: 4 real ISL-CSLTR word-level frames (A LOT, GRATEFUL, SHIRT, YOU),
640×480. DTW source: real 45-frame sentence sequence
(`This place is beautiful/5`).

Hardware recorded by the script:

```
Windows 11, AMD64
Intel64 Family 6 Model 183 Stepping 1 (Raptor Lake family)
Python 3.14.4, NumPy 2.5.4, OpenCV 5.0.0
CPU-only; RTX 3050 not used
```

### 4.1 Enhancement

| Resolution | Condition | Mean | p50 | p95 | Max | Applied | Brightness gain | Gamma |
|---|---|---|---|---|---|---|---|---|
| 320×240 | bright | 2.05 ms | 1.87 | 2.99 | 3.44 | 0% | 0.0 | 1.00 |
| 320×240 | low-light | 9.32 ms | 7.40 | 19.55 | 21.84 | 100% | 93.67 | 0.35 |
| 640×480 | bright | 10.77 ms | 10.48 | 13.96 | 16.58 | 0% | 0.0 | 1.00 |
| 640×480 | low-light | 23.03 ms | 20.89 | 35.04 | 41.09 | 100% | 89.24 | 0.35 |
| 1280×720 | bright | 25.62 ms | 24.48 | 36.83 | 43.94 | 0% | 0.0 | 1.00 |
| 1280×720 | low-light | 123.78 ms | 134.14 | 178.13 | 178.73 | 100% | 88.92 | 0.35 |

16 samples per row (4 frames × 4 repeats), after 2 warm-up passes. Low-light frames
are the same real frames attenuated with alpha = 0.18.

**Interpretation:** at 640×480, enhancement adds ~12 ms over the bright no-op path.
At 720p low-light it reaches ~124 ms, which is why the live socket bounds the long
side to 720 px and keeps enhancement optional.

### 4.2 MediaPipe Holistic

| Resolution | Mean | p50 | p95 | Min | Max | Pose rate | Hand rate |
|---|---|---|---|---|---|---|---|
| 640×480 | 125.74 ms | 119.68 | 151.31 | 107.35 | 157.64 | 1.00 | 0.625 |
| 1280×720 | 137.88 ms | 127.20 | 179.73 | 118.37 | 190.75 | 1.00 | 0.500 |

8 samples each (4 frames × 2 repeats).

**Interpretation:** MediaPipe dominates the frame budget. The 720p increase is modest
because the graph internally resizes; the long-side cap mainly protects enhancement
and JPEG cost.

### 4.3 Features, resampling and DTW

| Operation | Samples | Mean | p95 | Notes |
|---|---|---|---|---|
| 165-D feature extraction | 300 | 0.194 ms | 0.283 ms | 5161 fps equivalent |
| Resample 45 → 72 | — | 0.100 ms | — | Uniform, endpoints preserved |
| Banded DTW 45×165 vs 72×165 | 25 | 4.489 ms | 5.370 ms | band ratio 0.2 |

**Interpretation:** non-vision stages are negligible. Optimising features or DTW will
not materially improve the live frame rate; MediaPipe and network/JPEG dominate.

### 4.4 Derived live budget

Using the 640×480 measured values:

```
enhancement (low-light)  ~23 ms
MediaPipe                ~126 ms
features                 ~0.2 ms
DTW (per prediction)     ~4.5 ms
draw + JPEG encode       ~remainder
------------------------------------
measured server total    ~222 ms/frame (integration, real frames)
```

The integration server time (222 ms mean) is higher than the sum because it includes
JPEG decode/encode, drawing and scheduling.

## 5. Low-light experiment

Script: `scripts/run_lowlight_benchmark.py`  
Result: `experiments/results/lowlight_benchmark.json`  
Data: 6 real ISL-CSLTR word frames, deterministically attenuated and noised.

> **This is a simulation.** No low-light ISL corpus was available. Real bright frames
> were multiplied by alpha (0.35, 0.18, 0.08) and given Gaussian sensor noise
> (sigma = 3.5, seed 7). It is not real low-light footage.

| Level | Alpha | Mean luma before | Brightness gain | Contrast gain | Noise before → after | Correlation with original | Processing mean / p95 |
|---|---|---|---|---|---|---|---|
| Moderate dim | 0.35 | 55.19 | +82.51 | +14.61 | 22.24 → 23.73 | 0.850 | 63.12 / 178.38 ms |
| Dim | 0.18 | 28.39 | +96.05 | +19.55 | 20.76 → 47.94 | 0.752 | 121.86 / 136.83 ms |
| Very dark | 0.08 | 12.57 | +92.05 | +25.14 | 20.27 → 122.56 | 0.573 | 119.06 / 133.89 ms |

Downstream MediaPipe rates (6 frames, same frames before/after enhancement):

| Level | Pose before | Pose after | Hand before | Hand after |
|---|---|---|---|---|
| Moderate dim | 1.00 | 1.00 | 0.667 | **0.833** |
| Dim | 1.00 | 1.00 | 0.167 | **0.667** |
| Very dark | 1.00 | 1.00 | 0.000 | **0.333** |

### 5.1 What can be claimed

- Enhancement reliably raises brightness and local contrast.
- It improves hand landmark availability on attenuated frames, especially in dim and
  very dark conditions.
- Pose detection was already robust at these attenuation levels; **no pose-detection
  gain is claimed**.
- Very dark enhancement amplifies noise substantially (noise estimate 20 → 123) and
  loses structure (correlation 0.573). This is a real limitation, not a success.

### 5.2 What cannot be claimed

- That recognition accuracy improves in low light. Recognition accuracy was not
  measured at all.
- That the simulation represents a real dim room, camera sensor or motion blur.
- That enhancement is beneficial at every lighting level. At very dark levels the
  noise amplification may hurt.

## 6. Recognition evaluation — NOT RUN

Script: `scripts/evaluate_recognition.py`  
Expected output: `experiments/results/recognition_eval.json`  
Current output: **no file written**, by design.

### 6.1 Why

- The enrolment store contains **zero real sign samples**.
- The build environment has no webcam and no signer.
- ISL-CSLTR word-level frames do not carry signer IDs, so a signer-held-out split
  cannot be constructed from them.
- Using the same samples for templates and queries would be leakage, not evaluation.

### 6.2 Implemented protocol

**Signer-held-out (preferred, requires ≥ 2 signers):**

For each query sample:

1. Build templates from samples whose signer is different from the query's signer.
2. Skip the query if no template exists for its label.
3. Predict; count a rejection as an error.
4. Accumulate top-1 accuracy, coverage, accepted accuracy, macro-F1, per-label
   precision/recall/F1 and a confusion matrix.

**Leave-one-sample-out (single signer):**

Same, but exclude only the query sample. This measures template sensitivity, **not**
signer generalisation, and the JSON records that distinction.

**No result file** is written if the store is empty or no query can be formed.

### 6.3 What the page shows

Because `recognition_eval.json` is absent, **Model Performance** shows this experiment
as **Not run**, with the honest note that no result is estimated.

### 6.4 How to produce a real result

1. Enrol at least two signs, at least two samples each, from one signer.
2. For a generalisation claim, enrol at least two signers per label.
3. Run:

```powershell
.venv\Scripts\python.exe scripts\evaluate_recognition.py --protocol auto
```

4. The script writes `recognition_eval.json` and appends to the experiment log.
5. Reload **Model Performance**.

## 7. What is measured vs not measured

| Item | Status | Reason |
|---|---|---|
| Unit/integration tests | Measured (95 passed) | pytest |
| Enhancement latency | Measured | real frames |
| MediaPipe latency / detection rates | Measured | real frames |
| Feature / DTW latency | Measured | real sequence |
| WebSocket round-trip | Measured | real HTTP/WS |
| Video analysis | Measured | real frames |
| TTS synthesis latency | Measured | real SAPI5 |
| Phrase matching | Measured | integration |
| History CRUD | Measured | integration |
| Low-light brightness/contrast/hand rates | Measured (simulated low light) | controlled degradation |
| Recognition top-1 accuracy | **Not run** | no enrolled real signs |
| Unseen-signer accuracy | **Not run** | no multi-signer enrolment |
| Unknown-sign false-accept rate | **Not run** | no genuine unknown-sign recordings |
| ISL translation quality | **Not measured** | no parallel ISL–English test set; no translator |
| Browser speech recognition accuracy | **Not measured** | no audio device / vendor ASR is external |
| Deaf community usability | **Not measured** | no user study conducted |
| Real low-light footage | **Not measured** | no corpus; simulation only |

## 8. Threats to validity

| Threat | Effect | Mitigation / disclosure |
|---|---|---|
| Four to six benchmark frames | Latency variance; not a representative sample | Report mean, p50, p95; re-run with `--frames` on target |
| Machine-specific timings | Numbers may not transfer | Hardware and versions recorded; re-run script |
| CPU-only environment | No GPU comparison | Stated; GPU is not used by design |
| Simulated low light | Not real sensor/motion blur | Explicit simulation label |
| No real enrolment | No accuracy claim | Recognition evaluation intentionally not run |
| Template threshold defaults | Not tuned on validation data | Documented; configurable |
| No user study | Unknown real-world usability | Listed as future work |
| Hand detection rates vary by frame | Not recognition accuracy | Reported as detection availability only |
| SAPI5 voice set limited | No Indian English voice | UI lists installed voices; browser voices may differ |

## 9. Reproduction checklist

```powershell
# 1. Tests
.venv\Scripts\python.exe -m pytest -q

# 2. Vision/latency (needs datasets/raw/isl_csltr.zip)
.venv\Scripts\python.exe scripts\run_benchmarks.py --frames 8 --repeats 12

# 3. Low-light simulation
.venv\Scripts\python.exe scripts\run_lowlight_benchmark.py --frames 6

# 4. End-to-end
.venv\Scripts\python.exe scripts\run_integration_eval.py

# 5. Recognition (will report NOT RUN until samples exist)
.venv\Scripts\python.exe scripts\evaluate_recognition.py

# 6. View
#    http://127.0.0.1:8000/performance
```

Note: running the scripts overwrites the current JSON. If you want to preserve the
review numbers, copy `experiments/results/` first. Re-running on an idle machine is
recommended for stable timings.
