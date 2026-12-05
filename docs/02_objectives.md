# Objectives and Success Criteria

## 1. Primary objective

Deliver a **working, testable, bidirectional ISL communication prototype** for a
limited vocabulary on commodity laptop hardware, with honest reporting of what was
and was not measured.

## 2. Objective breakdown

### O1 — Continuous sign capture and recognition

Build a genuine continuous pipeline: webcam → JPEG frames → MediaPipe Holistic →
signer-normalised features → motion segmentation → DTW template matching → gloss
sequence.

**Acceptance criteria**

- No per-frame "classify" button is required during recognition.
- Motion bursts are segmented with hysteresis and a pause rule.
- A sliding-window fallback handles pause-free or held signs.
- Duplicate emissions are suppressed by a cooldown.
- The vocabulary is explicitly limited to enrolled labels.
- Unmatched or ambiguous segments are rejected, not forced to a label.

**Status:** implemented; pipeline exercised on real ISL-CSLTR frames. Accuracy
**not run** because no real signs are enrolled.

### O2 — Low-light robustness

Apply adaptive enhancement only when needed, expose before/after statistics, and
measure its cost and downstream effect.

**Acceptance criteria**

- Gamma is derived from measured mean luma, not hard-coded per frame.
- CLAHE is applied on the LAB L channel.
- Denoising is conditional on measured noise.
- Enhancement can be toggled off/auto/on from the UI.
- Cost and effect are measured on real frames.

**Status:** implemented and measured. Brightness gain 82–96 luma units; 640×480
processing 10.8 ms bright / 23.0 ms low-light. Hand detection improved on attenuated
frames; pose detection was already 100%, so no pose-accuracy gain is claimed.

### O3 — Unseen-signer evaluation

Provide a real evaluation protocol that holds out signers, and do not report a
number unless the data supports it.

**Acceptance criteria**

- Signer-held-out evaluation is preferred when ≥2 signers exist.
- Leave-one-sample-out is clearly labelled as template sensitivity, not
  generalisation.
- Rejections count as errors for top-1 accuracy; coverage is reported separately.
- An empty store produces **no result file** and prints reproduction instructions.

**Status:** protocol and script implemented. **Not run** — zero real enrolled
samples and no signer IDs in word-level frames.

### O4 — Sign → text → speech

Convert accepted glosses into a readable sentence and speak it.

**Acceptance criteria**

- Gloss sequence and surface text are both exposed.
- A small surface map handles natural phrases (`THANK_YOU` → "thank you").
- Sentence finalisation occurs after a quiet period.
- Browser speech synthesis is used when available; backend SAPI5 is the fallback.
- The user can save a transcript to history.

**Status:** implemented. Backend TTS measured at ~317 ms for a short sentence;
browser path is manual (requires a browser audio device).

### O5 — Speech → ISL

Capture speech in the browser, match it to the phrase library, and show a verified
ISL clip.

**Acceptance criteria**

- Browser speech recognition is used with a typed fallback.
- Matching tolerates aliases and punctuation.
- Phrases without a verified clip are explicitly unsupported.
- No ASL or synthetic substitute is shown.
- The team can upload and verify a clip with provenance.

**Status:** implemented. All 10 phrases are `verified:false`; integration confirms
the honest unsupported response.

### O6 — Text → speech

Speak arbitrary user text through browser and backend voices.

**Acceptance criteria**

- Text length is bounded and sanitised.
- Voice and rate are selectable.
- Generated audio is cached and retrievable.
- Cache can be cleared.
- SAPI5 threading bug is avoided (fresh engine per job, dedicated worker thread).

**Status:** implemented and exercised by integration test.

### O7 — Privacy and history

Store only what is needed, and let the user delete it.

**Acceptance criteria**

- Live frames are processed in memory; not written to disk.
- History stores text/glosses/score/source/time only.
- One item and all items can be deleted.
- Enrolment stores landmark arrays, not images.
- Camera/microphone activity is visible in the UI.

**Status:** implemented.

### O8 — Verification and documentation

Provide automated tests, real measured results, and reproducible instructions.

**Acceptance criteria**

- Automated tests cover API, WebSocket, enhancement, features, segmentation,
  recognition, TTS, library, history and metrics.
- Measured scripts write JSON without fabricating missing runs.
- Documentation states scope, architecture, datasets, evaluation and limitations.
- The Performance page renders measured JSON and "Not run" honestly.

**Status:** **95 tests passed**; 7/7 integration steps passed; measured JSON present;
documents complete.

## 3. Non-objectives

- General ISL translation.
- A trained neural recogniser in Phase 1.
- A synthetic signing avatar.
- A production accessibility certification.
- A user study with the Deaf community (planned, not claimed).

## 4. Measurable success criteria and current result

| Criterion | Target | Current result | Verdict |
|---|---|---|---|
| Automated tests | ≥ 60, all passing | 95 passed | Met |
| End-to-end flows | All critical paths pass | 7/7 integration steps | Met |
| Live loop latency | Interactive on CPU | ~222 ms/frame server processing | Met for prototype |
| Enhancement 640×480 low-light | < 100 ms | 23.0 ms | Met |
| MediaPipe 640×480 | < 250 ms/frame | 125.7 ms | Met |
| Recognition top-1 accuracy | Report real value | Not run | **Not met / blocked** |
| Unseen-signer accuracy | Report real value | Not run | **Not met / blocked** |
| Speech-to-sign coverage | Report verified clips | 0/10 verified | **Not met / content blocked** |
| Fabricated claims | Zero | Zero found | Met |

The blocked items are reported as blocked, not converted into invented numbers.

## 5. Phase-2 objectives (not part of this review)

1. Collect a licensed continuous ISL corpus with signer IDs and boundaries.
2. Train a BiLSTM-CTC or Transformer recogniser on 165-D features (or RGB + pose).
3. Run signer-held-out evaluation and calibrate confidence.
4. Add non-manual features and proper ISL grammar handling.
5. Record and verify a larger phrase library with the Deaf community.
6. Conduct a usability study with Deaf participants and interpreters.
