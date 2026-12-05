# ISL Bridge — Review Presentation

**Format:** 12–15 minute demo + 5–8 minutes Q&A  
**Audience:** internal project review panel  
**Version:** 0.1.0 · 2026-11-07

> This is a slide-by-slide script. Each slide has the visible content and speaker
> notes. The honest position is part of the presentation, not an apology at the end.

---

## Slide 1 — Title

**ISL Bridge**  
A bidirectional Indian Sign Language communication prototype

- Sign → text → speech
- Speech → verified ISL
- Low-light aware · CPU-only · privacy-first

*Speaker notes:*  
"We built a working two-way bridge for a limited ISL vocabulary. The emphasis is on a
real end-to-end pipeline and on measuring only what we can defend. I will show what
works, what is measured, and what is explicitly not claimed."

**Time:** 20 s

---

## Slide 2 — The problem

A Deaf ISL user and a hearing non-signer cannot communicate directly.

- Typing removes the Deaf user's preferred language.
- A hearing person cannot produce ISL.
- Interpreters are not always available.
- ISL ≠ English word order; ASL is not a substitute.

*Speaker notes:*  
"ISL is a full visual-spatial language. The practical gap is a short transactional
conversation: reception, clinic, counter. We are not trying to solve general
translation."

**Time:** 45 s

---

## Slide 3 — What we built

A local web application with two directions:

| Direction | Path |
|---|---|
| Deaf → hearing | Continuous webcam signs → glosses → text → speech |
| Hearing → Deaf | Speech/typed text → phrase match → verified ISL clip |
| Either | Text → speech |

Seven pages: Dashboard, Live Recognition, Speech-to-Sign, Text-to-Speech, History,
Performance, About.

*Speaker notes:*  
"Everything runs on one laptop. FastAPI backend, React frontend, MediaPipe on CPU,
SQLite locally. No cloud vision, no stored camera footage."

**Time:** 40 s

---

## Slide 4 — Live pipeline

```
Camera → JPEG over WebSocket
  → adaptive low-light enhancement
  → MediaPipe Holistic (pose + both hands)
  → 165-D shoulder-normalised features
  → motion segmenter (+ sliding window)
  → banded DTW template recogniser
  → gloss sequence → readable text
  → browser speech / SAPI5
```

Live numbers: ~222 ms server processing per frame, ~4.5 updates/s on CPU.

*Speaker notes:*  
"Continuity is real: the user just signs. The segmenter finds motion bursts, and a
45-frame sliding window covers held or pause-free signs. The recogniser only speaks
when the match passes a distance and ambiguity test."

**Time:** 60 s

---

## Slide 5 — Demo 1: sign → text → speech

**Live demo (or recorded fallback)**

1. Enrol `HELLO` twice and `THANK_YOU` twice.
2. Sign `HELLO`, pause, sign `THANK_YOU`.
3. Show glosses, sentence, rejection reasons, lighting stats, timing.
4. Press Speak.

*Speaker notes:*  
"Watch the gloss list and the text. The glosses preserve order; the surface text is a
readable form, not a translation. If I make an unclear sign, it should reject rather
than guess."

**Fallback:** if the camera fails, run the prerecorded ISL video analysis and show the
real detection ratios, or show the integration result.

**Time:** 2–3 min

---

## Slide 6 — Demo 2: speech → sign

1. Speak or type "Thank you".
2. Show match score 1.0 and `supported: false`.
3. Explain why: no verified clip exists.
4. Show the upload/verify path and the provenance fields.

*Speaker notes:*  
"This is the honest part. The phrase exists, the text matches, but no verified ISL clip
has been recorded. We will not show an ASL clip or a generated animation and call it
ISL. The team can upload and verify a clip; then it becomes available."

**Time:** 1–2 min

---

## Slide 7 — Demo 3: text → speech

- Type a sentence or send the recognised sentence.
- Choose a browser voice or the backend SAPI5 voice.
- Show generated WAV metadata and cache clearing.

*Speaker notes:*  
"Browser speech is instant; SAPI5 is the fallback. SAPI5 is thread-affine and hangs if
an engine is reused, so the backend uses a dedicated worker with a fresh engine per
job. That bug is fixed and tested."

**Time:** 45 s

---

## Slide 8 — Low-light enhancement

Adaptive: gamma → CLAHE on LAB L → bilateral denoise, only when needed.

| Level (simulated) | Brightness gain | Hand detection before → after |
|---|---|---|
| Moderate dim | +82.5 | 0.667 → 0.833 |
| Dim | +96.1 | 0.167 → 0.667 |
| Very dark | +92.1 | 0.000 → 0.333 |

Pose detection was already 100% before enhancement.

*Speaker notes:*  
"This is a controlled degradation of real ISL frames, not real low-light footage. We
can claim improved visibility and hand detectability. We cannot claim a recognition
accuracy gain, because recognition accuracy was not measured. At the very dark level,
noise is amplified and structure is lost; that is in the limitations."

**Time:** 60 s

---

## Slide 9 — Is it real continuous recognition?

Yes, with a limited vocabulary.

- Motion bursts + pause rule (not a classify button).
- Sliding window for held/pause-free signs.
- Cooldown/de-duplication.
- Distance and margin rejection: unknown/ambiguous signs produce no text.
- The vocabulary is exactly what was enrolled.

*Speaker notes:*  
"We are careful with wording. This is continuous *interaction* with a template
recogniser. It is not a general ISL recogniser. The UI says 'limited vocabulary' and
'not a calibrated probability'."

**Time:** 45 s

---

## Slide 10 — Why not a neural model yet?

| Need | Reality |
|---|---|
| Continuous ISL corpus with signer IDs + boundaries | Not available in the repo |
| Compatible trained checkpoint | None |
| Training/evaluation time before review | Not enough |
| Honest signer-held-out metric | Impossible with word-level frames lacking signer IDs |

A BiLSTM-CTC design and decoder are implemented/documented, but **not trained**.

*Speaker notes:*  
"We could train a tiny model on one signer and report a high number on the enrolment
set. That would be leakage and would not survive one question. We chose the baseline
we can defend and documented the neural path."

**Time:** 60 s

---

## Slide 11 — Measured results

| Measurement | Result |
|---|---|
| Automated tests | **95 passed** |
| Integration | **7/7 passed** |
| Enhancement 640×480 low-light | 23.0 ms |
| MediaPipe 640×480 | 125.7 ms/frame |
| Features | 0.19 ms |
| DTW 45×165 | 4.5 ms |
| Live server processing | 222 ms/frame |
| TTS synthesis | 317 ms |
| Video analysis | 1.91 s / 6 frames |

All machine-specific; scripts reproduce them.

*Speaker notes:*  
"These are wall-clock measurements from scripts, not estimates. Warm-up is excluded.
The JSON is on the Performance page. The numbers will be re-run on the review laptop."

**Time:** 60 s

---

## Slide 12 — What is *not* measured

| Item | Status | Why |
|---|---|---|
| Recognition top-1 accuracy | **Not run** | No real enrolled signs |
| Unseen-signer accuracy | **Not run** | No multi-signer enrolment |
| Unknown-sign false accepts | **Not run** | No genuine negatives |
| Translation quality | **Not measured** | No parallel ISL–English test set |
| Real low-light footage | **Not measured** | Simulation only |
| User study | **Not measured** | No study conducted |

*Speaker notes:*  
"This slide is deliberate. The Performance page shows 'Not run' for recognition. The
evaluation script writes no file until real samples exist. We would rather show a gap
than a fabricated number."

**Time:** 60 s

---

## Slide 13 — Privacy and ethics

- Frames processed in memory; camera footage not stored.
- Enrolment stores landmark arrays, not images.
- History is visible, deletable and clearable.
- No ASL substitution; clips need permission + verification.
- Local-first; browser speech recognition may use the vendor service (disclosed).
- Not a substitute for an interpreter.

*Speaker notes:*  
"Privacy is a design constraint, not a settings page. The backend never writes frames.
The only persistent recognition data is text history and landmark arrays. The phrase
library is metadata-first so an unverified clip cannot silently appear."

**Time:** 45 s

---

## Slide 14 — Limitations

1. Limited vocabulary; no general ISL.
2. Template matching is signer-sensitive.
3. Segmentation is the main failure mode.
4. No non-manual grammar or fingerspelling.
5. ~4.5 updates/s; MediaPipe dominates.
6. Speech-to-sign has 0/10 verified clips.
7. Low-light evidence is simulated.
8. No Deaf community user study yet.

*Speaker notes:*  
"These are not surprises; they are in the limitations document and mostly in the UI.
The next phase is data collection and evaluation, not more UI."

**Time:** 45 s

---

## Slide 15 — What would make it credible next

| Priority | Action | Output |
|---|---|---|
| 1 | Enrol 5–10 signs from 3+ signers | First real top-1/coverage and signer-held-out result |
| 2 | Record/verify phrase clips with an ISL expert | Speech-to-sign coverage |
| 3 | Test in a real dim room | Replace the simulation |
| 4 | Add non-manual features | Better linguistic validity |
| 5 | Train BiLSTM-CTC on licensed continuous data | Move beyond templates |
| 6 | Small usability study | Evidence of real communication value |

*Speaker notes:*  
"The architecture is ready for these. The recogniser interface, evaluation script,
enrolment schema and UI already separate the model from the rest of the system."

**Time:** 45 s

---

## Slide 16 — Conclusion

**Delivered**

- A real, working, bidirectional prototype.
- Genuine continuous segmentation + limited-vocabulary recognition.
- Measured latency, low-light and integration evidence.
- 95 passing tests, 7/7 integration steps.
- Clear, visible limits.

**Not claimed**

- General ISL recognition or translation.
- Recognition accuracy without real data.
- Verified ISL clips that do not exist.
- A trained neural checkpoint.

*Speaker notes:*  
"The project is reviewable because every claim has a file, a script or a test behind
it, and every gap is labelled. We are ready for questions."

**Time:** 30 s

---

## Appendix A — Likely questions and short answers

**Q: Is this really continuous recognition or isolated classification?**  
A: It is continuous interaction: the segmenter finds motion bursts in a live stream,
and a sliding window covers held/pause-free signs. The recogniser itself is a
limited-vocabulary DTW template matcher, and we say so.

**Q: What is the accuracy?**  
A: Not run. There are no real enrolled samples. The script and protocol exist; we
refuse to report a number from the enrolment set or from frames without signer IDs.

**Q: Why not use a pretrained model?**  
A: No compatible ISL checkpoint exists here. ISLTranslate is ~200 GB and has no ready
checkpoint; isl6.h5 is 6 signs under GPL; ASL models are the wrong language. We
documented the BiLSTM-CTC path instead of faking one.

**Q: Why are no sign videos shown?**  
A: The phrase library is metadata-first and all entries are unverified. Showing an ASL
or synthetic clip would misrepresent ISL. The upload/verify workflow is implemented.

**Q: Does low-light enhancement improve recognition?**  
A: We measured brightness, contrast, processing cost and MediaPipe hand availability.
We did **not** measure recognition accuracy, so we do not claim an accuracy gain. Pose
detection was already 100% before enhancement.

**Q: How fast is it?**  
A: ~222 ms server processing per frame at 640×480, about 4.5 updates/s. MediaPipe is
~126 ms of that. Enhancement is ~23 ms in low light.

**Q: Is it private?**  
A: Frames are processed in memory and not stored. Only text history and landmark
arrays persist, and both are deletable. Browser speech recognition may use the
browser vendor's service; typed input is the private fallback.

**Q: What happens with an unknown sign?**  
A: The distance and margin rules reject it with a reason; no text is appended. The UI
shows the rejection and runner-up.

**Q: Can it handle two hands / one hand missing?**  
A: Yes; each hand has a presence flag and zero-filled block. The feature vector is
still 165-D. Motion energy is robust to a hand entering/leaving.

**Q: What is the biggest risk?**  
A: Segmentation and signer variation. A template baseline can look good on one signer
and fail on another. That is exactly why the next step is multi-signer evaluation.

**Q: How many signs can it handle?**  
A: Theoretically any number, but DTW cost grows linearly with templates and accuracy
degrades with similar signs. For a review demo, 5–10 signs with 2–3 samples each is
realistic.

**Q: Does it translate ISL grammar?**  
A: No. It preserves gloss order and applies a small surface map for readability. It is
not an ISL-to-English translator.

**Q: What about facial expressions?**  
A: Face landmarks are extracted but not used yet. Non-manual grammar is Phase 2.

**Q: Why SAPI5 and not a neural voice?**  
A: It is an existing OS engine, works offline and needs no model download. The browser
voice is preferred when available. No Indian English SAPI5 voice is installed on the
build machine; the UI lists actual voices.

**Q: How do we reproduce the numbers?**  
A: Run the four scripts in `scripts/`; results are written to `experiments/results/`
and rendered on the Performance page. The README has the commands.

---

## Appendix B — Demo fallback plan

| Failure | Fallback |
|---|---|
| Camera unavailable | Use prerecorded ISL video analysis; show real detection ratios |
| MediaPipe model missing | Run `scripts/download_models.py` before the review |
| Browser speech API unavailable | Type the phrase; matching path is identical |
| TTS voice missing | Use browser `SpeechSynthesis`; show backend voice list |
| Slow laptop | Reduce capture size; show measured JSON and explain the budget |
| No verified clips | Show the honest unsupported response and the upload workflow |
| No enrolled signs | Enrol live during the demo; if impossible, show the rejection reason and the evaluation "Not run" |

---

## Appendix C — One-sentence summary

> ISL Bridge is a working, privacy-first, CPU-only bidirectional ISL prototype for a
> limited vocabulary, with genuine continuous segmentation, measured low-light and
> latency evidence, 95 passing tests, and no fabricated accuracy or ISL content.
