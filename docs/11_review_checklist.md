# Review Checklist and Demo Script

## 1. Before the review (T-1 day)

### Code and build

- [ ] `git status` clean or changes intentionally saved (this repo may not be a git repo)
- [ ] `.venv\Scripts\python.exe -m pytest -q` → **95 passed**
- [ ] `cd frontend; npm run build` → success
- [ ] `frontend/dist/index.html` exists
- [ ] `models/checkpoints/mediapipe/holistic_landmarker.task` exists (~13.7 MB)
- [ ] `isl_library/metadata/phrases.json` exists and is valid JSON
- [ ] No `.env` with secrets committed

### Data and state

- [ ] `data/app.db` opens; history is either empty or intentionally populated
- [ ] `datasets/processed/enrollment/` contains the demo samples (or is empty for a live enrol)
- [ ] No camera images or videos in `data/uploads/`
- [ ] `experiments/results/` contains the four measured JSON files
- [ ] `recognition_eval.json` is absent (honest "Not run")

### Machine

- [ ] Webcam works in the browser (test at <https://webcambrowsertest.com> or similar)
- [ ] Microphone works; browser speech permission granted
- [ ] Audio output works; volume audible
- [ ] Node 24 and Python 3.14 available
- [ ] Power plugged in; Windows power mode set to best performance
- [ ] Close heavy apps (Teams, Docker, Chrome tabs) for stable timings

### Rehearsal

- [ ] Run the full demo once end-to-end
- [ ] Enrol the demo signs twice each
- [ ] Verify "Thank you" shows `supported: false` and a clear reason
- [ ] Verify Performance shows measured JSON and "Not run" for recognition
- [ ] Practice the 60-second "what is not measured" explanation

---

## 2. Start-up sequence

```powershell
cd C:\Users\mvkas\OneDrive\Desktop\miniproject

# 1. Activate the environment (optional if using the full path)
.venv\Scripts\Activate.ps1

# 2. Confirm tests (optional on demo day; ~18 s)
.venv\Scripts\python.exe -m pytest -q

# 3. Start the server
.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open <http://127.0.0.1:8000/>.

If port 8000 is busy:

```powershell
Get-NetTCPConnection -LocalPort 8000 | Select-Object OwningProcess
Stop-Process -Id <PID>
```

Or start on another port:

```powershell
.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8001
```

The frontend build uses relative `/api` paths, so it works on any port.

---

## 3. Pre-demo checks (5 minutes before)

- [ ] Open the Dashboard; confirm status cards are green
- [ ] Confirm MediaPipe model found
- [ ] Confirm TTS voices > 0
- [ ] Confirm vocabulary count matches expectation
- [ ] Open Live Recognition; camera preview appears
- [ ] Open Speech-to-Sign; microphone permission is granted
- [ ] Open Text-to-Speech; click a short sample; audio plays
- [ ] Open Performance; JSON cards render
- [ ] Open History; clear any test entries
- [ ] Set browser zoom to 100%; close dev tools
- [ ] Silence notifications (Windows Focus Assist, phone)

---

## 4. Demo script (12–15 minutes)

### Part A — Context (1 min)

Say:

> "This is ISL Bridge. It lets a Deaf ISL user and a hearing non-signer exchange short
> messages. One direction is continuous sign to text to speech. The other is speech to
> a verified ISL clip. Everything runs locally on this laptop."

Show the Dashboard. Point at vocabulary count, MediaPipe status, TTS voices.

### Part B — Live continuous recognition (4 min)

1. Go to **Live Recognition**.
2. Switch to **Enrolment**.
3. Label `HELLO`; perform the sign; pause; commit. Repeat for a second sample.
4. Label `THANK_YOU`; perform twice; commit both.
5. Switch to **Recognition**.
6. Sign `HELLO`, pause, sign `THANK_YOU`.
7. Point out:
   - gloss list order;
   - readable sentence;
   - match score is labelled as a match score, not a probability;
   - rejection reason if a sign is unclear;
   - lighting before/after panel;
   - per-stage timing.
8. Press **Speak**.

Say:

> "The segmenter finds motion bursts. A sliding window covers held signs. The distance
> and margin rules reject unknown or ambiguous signs instead of guessing. The
> vocabulary is exactly what I enrolled."

### Part C — Speech to sign (2 min)

1. Go to **Speech to Sign**.
2. Say or type "Thank you".
3. Show score 1.0 and `supported: false`.
4. Read the reason aloud.
5. Show the upload/verify form and explain provenance.

Say:

> "The phrase matches, but no verified ISL clip exists. We will not show an ASL clip or
> a generated animation and call it ISL. Once the team records and verifies a clip, it
> becomes available here."

### Part D — Text to speech (1 min)

1. Go to **Text to Speech**.
2. Type "Thank you. Please help me."
3. Play the browser voice.
4. Play the backend SAPI5 voice.
5. Show voice list and cache clear.

Say:

> "Browser speech is preferred. The backend uses SAPI5 through a dedicated worker and a
> fresh engine per job, because reusing a SAPI5 engine hangs. That is fixed and
> covered by tests."

### Part E — Performance (2 min)

1. Go to **Performance**.
2. Show measured runtime, low-light and integration JSON.
3. Point at **Not run** for recognition.
4. Explain the protocol and the blocker.

Say:

> "These are measured values from scripts, not estimates. Recognition accuracy is not
> run because we have no real enrolled samples and the dataset word frames lack signer
> IDs. The script refuses to write a result until real data exists. We would rather
> show a gap than a fabricated number."

### Part F — History and privacy (1 min)

1. Go to **History**.
2. Show the saved transcript.
3. Delete one entry; clear all.
4. Point out the privacy note and no stored video.

Say:

> "Frames are processed in memory and never written. Only text history and landmark
> arrays persist, and both are deletable."

### Part G — Close (30 s)

> "Delivered: a working bidirectional prototype, genuine continuous segmentation,
> measured latency and low-light evidence, 95 passing tests, 7/7 integration steps.
> Not claimed: general ISL, recognition accuracy without data, verified clips that do
> not exist, or a trained neural checkpoint. Questions?"

---

## 5. What to do if the demo fails

| Failure | Immediate action | What to say |
|---|---|---|
| Camera permission denied | Re-enable in the address bar; restart the tab | "Browser permissions; the backend path is unaffected." |
| Camera busy in another app | Close Teams/Zoom/Camera; reload | "The camera is held by another process." |
| MediaPipe model missing | Run `scripts\download_models.py` | "The model is a downloaded asset, not committed." |
| Server not starting | Check port 8000; start on 8001 | "Port conflict; the app is stateless." |
| WebSocket disconnects | Reload the page; check server log | "The socket reconnects; state is per session." |
| TTS silent | Check Windows output device; try browser voice | "The browser voice has no server dependency." |
| Speech recognition unavailable | Type the phrase | "Typed input uses the same matching path." |
| No signs recognised | Check framing, lighting, hands visible; re-enrol | "The vocabulary must match the enrolled labels." |
| Performance page empty | Confirm JSON files exist; restart server | "The page reads measured files only." |
| Laptop slow | Reduce camera resolution; close apps | "MediaPipe dominates; the measured budget is on the slide." |

---

## 6. Questions to be ready for

### Technical

1. What exactly is continuous here?
2. How do you reject unknown signs?
3. What is the feature vector and why 165-D?
4. Why DTW and not a neural network?
5. What happens when hands are missing?
6. How do you handle resolution changes?
7. Why is the score not a probability?
8. How is the sentence finalised?
9. What is the frame rate and what dominates it?
10. How would you scale the vocabulary?

### Evaluation

11. What is the accuracy?
12. Why is it not run?
13. What protocol would you use for unseen signers?
14. Why not use ISL-CSLTR for recognition evaluation?
15. Is the low-light experiment real?
16. How many samples are the timings based on?
17. How do you reproduce the results?

### Product and ethics

18. Why are no sign videos shown?
19. How do you verify a clip?
20. Is this a substitute for an interpreter?
21. What happens with an unknown sign?
22. How is privacy protected?
23. Does browser speech recognition send audio to a server?
24. What about Indian English voices?
25. Have you tested with Deaf users?

### Project

26. What is the biggest risk?
27. What did you cut and why?
28. What is the next milestone?
29. What would you do with two more weeks?
30. What is genuinely novel here?

---

## 7. Short answers (cheat sheet)

- **Continuous:** motion-burst segmentation + sliding window on a live stream; not a
  per-clip classify button.
- **Accuracy:** not run; no real enrolled samples; script writes nothing until data
  exists.
- **Unknown signs:** rejected by distance > 0.62 or margin < 0.035; no text appended.
- **Features:** 9 pose points × (x,y,z,visibility) + 2 × 21 hand points × (x,y,z) +
  3 flags = 165.
- **Normalisation:** subtract shoulder centre, divide by shoulder width; hands relative
  to wrists.
- **Model:** banded DTW over resampled sequences; score = exp(-distance/0.18), not a
  probability.
- **Neural:** BiLSTM-CTC designed/documented; decoder implemented; **not trained**.
- **Low light:** simulated attenuation of real ISL frames; brightness/hand detection
  measured; no recognition-accuracy claim; pose already 100%.
- **Speech-to-sign:** verified-clip library; 0/10 clips; honest unsupported response.
- **Privacy:** frames in memory; no video storage; text history and landmarks only;
  deletable.
- **Speed:** ~222 ms/frame server; MediaPipe ~126 ms; ~4.5 updates/s.
- **Dataset:** ISL-CSLTR, CC BY 4.0, real frames; used for vision/latency/integration,
  not recognition accuracy.
- **Tests:** 95 passed; integration 7/7.
- **Biggest risk:** segmentation and signer variation; next step is multi-signer
  enrolment and signer-held-out evaluation.

---

## 8. Post-demo

- [ ] Stop the server cleanly (`Ctrl+C`)
- [ ] Clear any demo-only history entries if desired
- [ ] Remove any demo enrolment samples if they are not wanted
- [ ] Copy `experiments/results/` if numbers were regenerated
- [ ] Note questions that need follow-up
- [ ] Update `PROJECT_PROGRESS.md` with outcomes

---

## 9. Minimum viable demo (if time is cut to 5 minutes)

1. Dashboard: what it is (30 s).
2. Live Recognition: enrol `HELLO` once, sign it, speak it (2 min).
3. Speech to Sign: "Thank you" → unsupported, honest (1 min).
4. Performance: measured JSON + "Not run" (1 min).
5. Close: delivered/not claimed (30 s).

Skip video analysis, history, and TTS voice comparison unless asked.
