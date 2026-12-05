# Model Comparison and Selection

## 1. Decision summary

Phase 1 uses a **MediaPipe Holistic + 165-D signer-normalised features + motion
segmentation + banded DTW template matching** pipeline.

A **BiLSTM-CTC** recogniser is the documented Phase-2 path. It is **not implemented
or trained** in this repository, and no checkpoint is claimed.

The decision optimises for a **working, explainable, CPU-only prototype before the
review**, not for state-of-the-art accuracy.

## 2. Candidates considered

| # | Approach | Input | Strength | Weakness | Data need | CPU feasibility | Decision |
|---|---|---|---|---|---|---|---|
| A | DTW over pose/hand landmarks | 165-D sequence | No training; explainable; instant enrolment; easy rejection | Memorises templates; sensitive to segmentation/signer; scales with templates | A few samples per sign | Excellent (4.5 ms/query) | **Selected for Phase 1** |
| B | BiLSTM + CTC | 165-D or pose sequence | Learns temporal dynamics; handles unsegmented sequences; compact | Needs labelled continuous data and training; confidence calibration | Hundreds of sequences, multiple signers | Good | **Phase 2 (documented)** |
| C | Transformer encoder + CTC | Pose/graph sequence | Long-range context; strong results in SLR | More data/compute; harder to train/debug | Large corpus | Moderate | Phase 2/3 |
| D | 3D CNN (I3D / SlowFast) + CTC | RGB clips | Captures appearance and motion | Heavy; needs GPU; large data; privacy/latency cost | Very large | Poor on CPU | Rejected for this review |
| E | ST-GCN / skeleton graph | Body/hand graph | Exploits kinematic structure | Sensitive to missing landmarks; still needs training | Medium–large | Good | Future |
| F | MediaPipe Gesture Recognizer | Hand landmarks | Ready-made | Fixed generic gestures; not ISL; no continuous ISL vocabulary | None | Excellent | Rejected (wrong task) |
| G | Cloud sign API | Video | Potential accuracy | Privacy, cost, network, availability, no ISL guarantee | None | N/A | Rejected (privacy/local requirement) |

## 3. Why DTW is acceptable for Phase 1

1. **It is genuinely continuous at the interaction level.** The DTW matcher is only
   one component; the segmenter and sliding window decide *when* to recognise.
2. **It works with zero training data.** The team can enrol signs live during the
   review. This is a real capability, not a mocked model.
3. **Rejection is explicit.** A distance threshold and a best-vs-runner-up margin
   prevent low-quality matches from becoming text.
4. **It is fast.** 4.5 ms per 45×165 vs 72×165 comparison leaves the frame budget to
   MediaPipe (~126 ms).
5. **It is debuggable.** The UI can show distance, margin, runner-up and reason. A
   black-box classifier would be harder to defend under questioning.
6. **It creates the right interfaces.** The Phase-2 CTC model can implement the same
   `predict()` contract without changing the UI, storage or evaluation harness.

## 4. Why not the neural models now

| Blocker | Effect |
|---|---|
| No licensed continuous ISL corpus with signer IDs and boundaries in the repo | Cannot train or evaluate signer-held-out CTC honestly |
| ISL-CSLTR word frames are isolated and lack signer IDs | Useful for vision/latency benchmarks, not for continuous training |
| ISLTranslate is ~200 GB and has no compatible checkpoint | Not feasible within the deadline |
| No GPU training budget in the schedule | A small CTC could train on CPU, but not to a credible accuracy |
| No verified ISL clips | Speech-to-sign generation would be fabricated |

Training a tiny CTC on synthetic or single-signer data and reporting its accuracy
would be **worse** than shipping an honest template baseline. It would create a
number that does not generalise and invite exactly the criticism the project is
trying to avoid.

## 5. Selected pipeline specification

```
RGB frame (≤720 px long side)
  → adaptive enhancement (conditional)
  → MediaPipe Holistic Landmarker (VIDEO, CPU)
  → 165-D signer-normalised vector
  → motion segmenter (hysteresis + pause + max length)
      ↳ sliding-window fallback (45 frames, stride 15)
  → resample to ≤72 frames
  → banded DTW against every enrolled template
  → per-label best distance
  → accept if distance ≤ 0.62 AND margin ≥ 0.035
  → cooldown + de-duplication
  → gloss sequence → surface text → sentence finalisation
  → browser speech / backend SAPI5
```

### Parameter rationale

| Parameter | Value | Rationale |
|---|---|---|
| `motion_threshold` | 0.012 | Shoulder-normalised wrist/hand displacement; above webcam jitter |
| `motion_stop_threshold` | 0.005 | Hysteresis prevents flicker at the boundary |
| `segment_min_frames` | 6 | Below this, DTW is unreliable |
| `segment_max_frames` | 120 | Bounds memory and DTW cost |
| `pause_frames` | 6 | ~0.6–1.2 s of stillness at typical capture rates |
| `sliding_window_frames` | 45 | Covers a typical dynamic sign |
| `sliding_window_stride` | 15 | Emits at most every 15 frames |
| `template_max_distance` | 0.62 | Empirically conservative; rejects unknown signs |
| `template_min_margin` | 0.035 | Rejects near-ties between labels |
| `template_max_frames` | 72 | Speed/accuracy trade-off for DTW |
| `cooldown` | 1.2 s | Stops duplicate labels |
| `sentence_finalize_s` | 2.5 s | Quiet period before committing a sentence |
| DTW band | 20% | Prevents degenerate warping; ~linear cost |

These values are **defaults for the prototype**, not tuned on a large validation set.
They are configurable through `ISL_*` environment variables.

## 6. Phase-2 neural design (documented, not trained)

### 6.1 Architecture

```
Input: (T, 165) landmark features
  → linear projection to 256
  → 2-layer BiLSTM, hidden 256, dropout 0.3
  → linear to |V| + 1 (blank)
  → log-softmax
  → CTC loss / greedy or prefix-beam decode
```

- Vocabulary: enrolled gloss set + CTC blank.
- Optional auxiliary stream: face/upper-body features for non-manual cues.
- Optional RGB stream: MobileNet/ResNet features fused with pose.
- Decoder: `backend/recognition/ctc.py` already provides greedy and prefix-beam
  decoding, with tests.

### 6.2 Training protocol (when data exists)

1. Licence and curate a continuous ISL corpus with signer IDs and boundaries.
2. Split **by signer**, never by frame.
3. Normalise per signer using training-split statistics only.
4. Train with CTC, early stopping on a validation signer.
5. Report word error rate, gloss accuracy, coverage and calibration.
6. Compare against the DTW baseline on the same split.
7. Only then replace the template engine in production.

### 6.3 Why BiLSTM-CTC rather than a Transformer first

- Small enough to train on the available hardware.
- CTC matches unsegmented continuous input, which is the actual problem.
- Easier to debug and calibrate than a full transformer.
- A transformer can follow once the data pipeline and metrics are proven.

## 7. Evaluation comparison plan

| Metric | DTW baseline | CTC Phase 2 |
|---|---|---|
| Top-1 gloss accuracy | Yes | Yes |
| Coverage (accepted / queries) | Yes | Yes (confidence threshold) |
| Signer-held-out accuracy | Yes, when ≥2 signers | Yes, required |
| Word error rate on sequences | Derived from gloss edit distance | Native |
| Latency per query | Measured 4.5 ms | To measure |
| Calibration (ECE) | Not applicable (score not probability) | Required |
| Unknown-sign rejection | Distance + margin | Confidence/entropy threshold |

The existing `scripts/evaluate_recognition.py` already implements signer-held-out and
leave-one-sample-out protocols, confusion matrices, coverage and per-label support.

## 8. Rejected shortcuts

| Shortcut | Why rejected |
|---|---|
| Use an ASL model and relabel outputs as ISL | Factually wrong; ASL and ISL are different languages |
| Generate random confidence values | Fabrication; violates project rules |
| Ship a placeholder `.pt`/`.h5` and claim it is trained | Fabrication; cannot be defended |
| Report accuracy on the enrolment set | Leakage; meaningless |
| Use ISL-CSLTR word frames as if they were continuous signer-held-out data | Wrong protocol; frames lack signer IDs/boundaries |
| Replace missing clips with animations | Unverified ISL; misleading |
| Call the DTW score a probability | Statistically false; UI labels it as a match score |
