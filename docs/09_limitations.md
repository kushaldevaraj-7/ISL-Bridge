# Limitations and Threats to Validity

This project is a research prototype. The following limitations are deliberate,
documented and visible in the UI. None of them are hidden behind a metric.

## 1. Recognition scope

### 1.1 Limited vocabulary

The recogniser only knows the gloss labels that were explicitly enrolled. Every other
sign is unknown. There is no open-vocabulary fallback.

- Default vocabulary: **empty**.
- The 10 phrase-library entries are for speech-to-sign matching, **not** recognition
  labels.
- The UI shows the enrolled label count and calls the system "limited vocabulary".

### 1.2 No recognition accuracy claim

Top-1 accuracy, coverage, macro-F1 and unseen-signer accuracy are **not run** because:

- no real ISL samples are enrolled in this repository;
- the build environment has no webcam or signer;
- ISL-CSLTR word-level frames lack signer IDs and continuous boundaries;
- evaluating on the enrolment set would be leakage.

`scripts/evaluate_recognition.py` writes no result file until real samples exist. The
Performance page therefore shows **Not run**.

### 1.3 Template limitations

- DTW memorises examples; it does not learn signer-invariant representations.
- Cost grows linearly with the number of templates.
- A sloppy template can attract wrong matches; the margin rule rejects some, not all.
- Thresholds (0.62 distance, 0.035 margin) are conservative defaults, not tuned on a
  validation set.
- The match score is **not a calibrated probability**. It is a distance-derived score.
- Handedness, body size, signing speed and style can shift distances.

### 1.4 Segmentation is the dominant failure mode

- A sign with very little endpoint motion may not start a segment.
- Two signs without a pause may merge into one segment or be split at the wrong point.
- Co-articulation and transitional movement can be captured as part of a sign.
- The sliding window helps but can produce a label at the wrong time.
- The 1.2 s cooldown can suppress a genuinely repeated sign.
- A 2.5 s quiet period may be too short or too long for a given signer.

### 1.5 No non-manual grammar

Face landmarks are extracted but **not used**. ISL grammar uses facial expression,
head movement, mouthing and eyebrow position. Ignoring them limits linguistic
correctness even for known signs.

### 1.6 No fingerspelling

Names and unknown words cannot be fingerspelt. The phrase library notes that a name
would normally be fingerspelt or signed separately.

## 2. Sign → text → speech

- Gloss → English uses a small surface map; it is **not** ISL-to-English translation.
- ISL word order (e.g. `YOU HOW`) is preserved in the gloss list but flattened into
  English-looking text. This can misrepresent grammar.
- The speech output is the operating system's voice, which may mispronounce Indian
  names and terminology.
- No punctuation or prosody is inferred from signing.
- Sentence finalisation is timer-based, not linguistically grounded.

## 3. Speech → sign

- It is a **verified-clip library**, not sign generation.
- All 10 phrases currently have `verified:false` and no clip, so every phrase is
  reported unsupported.
- A phrase can match textually but still be unavailable; the UI distinguishes these.
- Matching is fuzzy text matching (`SequenceMatcher` + token Jaccard), not semantic
  understanding. Paraphrases outside the aliases may not match.
- Only MP4/WebM/MOV/M4V clips up to 120 MB are accepted.
- Verification is a human process. The software cannot prove that a clip is correct
  ISL; it only records the `verified` flag and source.
- No ASL or synthetic substitute is used, which means coverage is honestly low rather
  than dishonestly broad.

## 4. Low-light enhancement

- The low-light experiment is a **simulation**: real bright ISL frames were attenuated
  (alpha 0.35/0.18/0.08) with Gaussian noise. It is not real low-light footage.
- Pose detection was already 100% before enhancement at all tested levels, so no
  pose-detection gain is claimed.
- Hand detection improved, but that is landmark availability, not recognition accuracy.
- At very dark levels, noise is strongly amplified (estimated 20 → 123) and structure
  correlation falls to 0.573. Enhancement can make an image look brighter while
  destroying fine handshape detail.
- No motion blur, rolling shutter, compression artefacts or colour cast from a real
  dim room is modelled.
- The bilateral filter is a compromise; non-local means may denoise better but is
  slower.

## 5. Performance

- MediaPipe dominates the frame budget (~126 ms at 640×480, ~138 ms at 720p).
- Measured server time is ~222 ms/frame, i.e. roughly 4.5 fps of recognition updates,
  not 30 fps.
- The browser sends JPEG over WebSocket, not WebRTC. This is simple and debuggable but
  adds encode/decode and network overhead.
- The pipeline is CPU-only. The RTX 3050 is not used.
- Timings are machine-specific; the recorded hardware is a Raptor Lake-class CPU on
  Windows 11 with Python 3.14.4.
- The recognition loop has no frame dropping policy beyond browser-side capture rate;
  a slow machine will lag.
- DTW cost grows with vocabulary × samples; a large enrolment set will need pruning or
  a neural replacement.

## 6. Vision and capture conditions

- One person only; no multi-person tracking.
- Upper body should be visible; extreme cropping loses pose/hip references.
- Hands must be visible; occlusion by sleeves, hair or the body reduces features.
- Very small hands in frame reduce landmark precision.
- Strong backlight, direct sunlight and motion blur are not specifically handled.
- The shoulder-width normalisation fails if shoulders are not detected; a fallback
  scale of 0.15 is used, which may distort features.
- MediaPipe's hand detector missed hands in some real ISL-CSLTR frames (hand rate
  0.5–0.625 in the benchmark), showing that detection is not guaranteed.

## 7. Evaluation and evidence

- No real recognition accuracy, coverage or unseen-signer metric.
- No false-accept rate on genuinely unknown signs.
- No statistical significance testing; latency samples are small (4–8 frames).
- No comparison against a trained neural baseline on the same data.
- No user study with Deaf signers, interpreters or hearing non-signers.
- No measurement of communication success, time-to-understand or user satisfaction.
- The low-light data is simulated.
- The phrase library has no verified clips, so speech-to-sign coverage is 0/10.
- Browser speech recognition accuracy is not measured and depends on the browser
  vendor's service.

## 8. Data and licensing

- ISL-CSLTR is CC BY 4.0 and used with attribution for frames; the 8.29 GB archive is
  not redistributed.
- Word-level frames lack signer IDs; this blocks signer-held-out evaluation on them.
- ISLTranslate (~200 GB) was not downloaded or used.
- INCLUDE was not used.
- isl6.h5 was rejected (GPL-3.0, TensorFlow, tiny).
- No ASL dataset was used as a substitute.
- The phrase library is metadata-only until the team records/obtains and verifies
  clips with permission.

## 9. Privacy and security

- The app has no authentication. It binds to `127.0.0.1` and is intended for local
  use; exposing it on a network would require auth and HTTPS.
- Browser speech recognition may send audio to the browser vendor's service. This is
  disclosed; typed input is the private fallback.
- Live frames are not stored, but they exist in memory and in browser buffers during
  the session.
- Enrolment stores landmark arrays, which are less sensitive than video but still
  biometric-adjacent. They should be treated as personal data and deleted when no
  longer needed.
- History stores recognised text, which may contain personal information. The user can
  delete it.
- TTS audio is cached locally; the cache can be cleared.
- No audit log of who accessed the local app.

## 10. Deployment and engineering

- Windows-oriented TTS path (SAPI5). Other platforms need a different pyttsx3 backend
  and were not tested.
- Python 3.14 + MediaPipe 0.10.35 constraint; older/newer combinations may differ.
- The MediaPipe task file is downloaded, not committed; a fresh clone needs
  `scripts/download_models.py`.
- The ISL-CSLTR archive is not committed; vision benchmarks need a manual download.
- SQLite is appropriate for a single local user, not concurrent multi-user use.
- The frontend is served from `frontend/dist`; it must be rebuilt after changes.
- No CI pipeline is configured.
- No packaging/installer; the app runs from the repository.

## 11. Ethical and usage limits

- **Not a substitute for a qualified ISL interpreter**, especially in medical, legal,
  financial or emergency settings.
- Do not use recognition output to make decisions about a person.
- Do not present the system as understanding ISL generally.
- Do not upload clips you do not have permission to use.
- Do not claim Deaf community endorsement without a study.
- The system can fail silently in poor conditions; users should have a fallback
  (writing, typing, interpreter).
- A wrong sign recognition can change meaning; the UI shows glosses and allows
  editing/history rather than silently trusting the output.

## 12. What would most improve credibility next

| Priority | Action | Why |
|---|---|---|
| 1 | Enrol 5–10 signs from 3+ signers and run signer-held-out evaluation | Produces the first real accuracy/coverage number |
| 2 | Record and verify the 10 phrase clips with an ISL expert | Makes speech-to-sign genuinely available |
| 3 | Test in a real dim room and compare recognition with enhancement off/on | Replaces the simulation with real evidence |
| 4 | Add non-manual features | Improves linguistic validity |
| 5 | Train BiLSTM-CTC on a licensed continuous corpus | Moves beyond template matching |
| 6 | Conduct a small usability study with Deaf participants | Tests whether the bridge is actually usable |
| 7 | Calibrate scores and report ECE | Makes confidence meaningful |

Each of these is future work, not a claim of current capability.
