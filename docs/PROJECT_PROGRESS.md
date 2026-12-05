# Project Progress

**Last updated:** 2026-11-10  
**Version:** 0.1.0  
**Review status:** prototype complete for a first review; recognition accuracy and
verified ISL clips remain blocked.

---

## 1. Status at a glance

| Workstream | Status | Evidence |
|---|---|---|
| Backend API and services | Complete | FastAPI app, 106 tests |
| Continuous recognition pipeline | Complete (template baseline) | segmenter, DTW, engine, WS |
| Low-light enhancement | Complete and measured | `lowlight_benchmark.json` |
| MediaPipe landmark extraction | Complete and measured | `runtime_benchmark.json` |
| Sign → text → speech | Complete | WS + TTS + history |
| Speech → sign | Complete; 3 team-verified YouTube clips live | HELLO / GOOD MORNING / THANK YOU verified via Manage Clips; HELP pending |
| Text → speech | Complete | browser + SAPI5 |
| Frontend (7 pages) | Complete | production build |
| Automated tests | **106 passed** | pytest ~19 s (2026-11-10) |
| Integration evaluation | **7/7 passed** | `integration_eval.json` |
| Recognition accuracy | **Not run** | no real enrolment |
| Unseen-signer accuracy | **Not run** | no signer-labelled samples |
| Verified ISL clips | **3 of 9 phrases** | team-verified YouTube embeds; HELP and 5 others pending |
| Documentation | Complete | `docs/` |
| Review deck | Complete | `docs/10_review_presentation.md` |

---

## 2. Milestones

### M1 — Foundation (complete)

- FastAPI application, configuration, logging, error handling, CORS.
- React/Vite/TypeScript scaffold and design system.
- SQLite repository for history and sample metadata.
- Service container and lifespan/TTS shutdown.

### M2 — Vision pipeline (complete)

- MediaPipe Holistic Tasks integration.
- Python 3.14 compatibility (legacy `mp.solutions` unavailable).
- VIDEO-mode timestamps and resolution-change graph reset.
- 165-D shoulder-normalised features.
- Landmark drawing overlay.

### M3 — Low-light enhancement (complete)

- Luma/noise analysis, adaptive gamma, CLAHE, bilateral denoise.
- Before/after statistics and per-stage timing.
- Off/auto/on controls end-to-end.

### M4 — Continuous recognition (complete, limited vocabulary)

- Motion segmenter with hysteresis, pause, preroll, max length.
- Sliding-window fallback for held/pause-free signs.
- Banded DTW with distance and margin rejection.
- Cooldown, de-duplication, sentence finalisation.
- Gloss → readable surface text.
- Live enrolment with signer labels and motion-region splitting.

### M5 — Communication paths (complete)

- Sign → text → browser speech / SAPI5.
- Speech → phrase library → verified clip.
- Text → speech with voice/rate selection and cache.
- History save/delete/clear.
- Privacy indicators and no frame persistence.

### M6 — Evaluation and tests (complete for what can be measured)

- 106 automated tests.
- Runtime benchmark on real ISL-CSLTR frames.
- Low-light simulation benchmark.
- End-to-end HTTP/WebSocket integration (7/7).
- Recognition evaluation script that refuses to fabricate results.

### M7 — Documentation and review (complete)

- README, requirements, env example, gitignore.
- Problem, objectives, gap, architecture, model comparison, dataset comparison,
  model details, evaluation, limitations, progress.
- Slide-by-slide review deck and demo checklist.

---

## 3. Test log

```
Platform: Windows 11, Python 3.14.4, pytest 9.2.0
Command:  .venv\Scripts\python.exe -m pytest -q
Result:   95 passed, 1 warning in 17.71s      (2026-11-07 run)
Result:   104 passed, 1 warning in 33.63s     (2026-11-10 run)
Result:   106 passed, 1 warning in 18.52s     (2026-11-10, HELP cleanup)
```

Warning: Starlette deprecation notice for `httpx` in `TestClient` (non-blocking).
The 2026-11-10 delta (95 → 104) is nine new phrase-library tests: YouTube URL
acceptance/rejection matrices, embed availability gating, and the explicit
verification (PATCH) success/failure paths. The further delta (104 → 106) adds
the single-HELP phrase structure and matching tests.

### Test isolation

`tests/conftest.py` redirects `data`, `isl_library`, `experiments` and enrolment
directories to a temporary environment. The real database and phrase metadata are not
mutated.

### Notable regression tests

| Bug fixed | Test coverage |
|---|---|
| Unknown `/api/*` returned SPA HTML | API 404 test |
| Resolution change crashed MediaPipe | Landmark reset test |
| SAPI5 hung on second synthesis | TTS tests + worker design |
| Gloss surface produced "Hello thank you" incorrectly | Engine/gloss tests |
| Rejected predictions appended text | Engine rejection tests |

---

## 4. Measured results (current)

### Integration

| Step | Result |
|---|---|
| Health/status | pass, 756 ms cold |
| Speech → phrase match | pass, 67 ms, honest unsupported |
| Text → speech | pass, 317 ms, 3.16 s WAV |
| Live WS with real ISL frames | pass, 222 ms/frame server |
| Video analysis | pass, 1.91 s for 6 frames |
| History CRUD | pass, 109 ms |
| Evaluation honesty | pass, 15 ms |
| **Total** | **7/7 passed** |

### Runtime

| Measurement | Result |
|---|---|
| Enhancement 640×480 bright | 10.77 ms |
| Enhancement 640×480 low-light | 23.03 ms |
| Enhancement 1280×720 low-light | 123.78 ms |
| MediaPipe 640×480 | 125.74 ms |
| MediaPipe 1280×720 | 137.88 ms |
| Features | 0.194 ms |
| DTW 45×165 | 4.489 ms |

### Low light (simulated)

| Level | Brightness gain | Hand rate before → after |
|---|---|---|
| Moderate dim | +82.5 | 0.667 → 0.833 |
| Dim | +96.1 | 0.167 → 0.667 |
| Very dark | +92.1 | 0.000 → 0.333 |

Pose rate was 1.0 before and after at all levels; no pose gain is claimed.

### Recognition

**Not run.** No real enrolled samples. No result file. The Performance page shows
"Not run".

---

## 5. Deliverables

### Code

```
backend/     FastAPI app, vision, recognition, speech, storage, services
frontend/    React + TypeScript UI, 7 pages
scripts/     model download, benchmarks, low-light, integration, recognition eval
tests/       106 tests
```

### Data and evidence

```
experiments/results/runtime_benchmark.json
experiments/results/lowlight_benchmark.json
experiments/results/integration_eval.json
experiments/results/experiment_log.json
```

`recognition_eval.json` is intentionally absent.

### Verification log (2026-11-07, session continuation)

- Docs, `requirements.txt`, `.env.example`, `.gitignore` written and corrected against
  the live API (real paths: `POST /api/tts`, `POST /api/recognition/analyze-video`,
  `GET /api/library`).
- `npm run build` succeeded: `dist/assets/index-CaqbkKFx.js` 381.6 kB (gzip 114.8 kB).
- Full smoke test against the running server:
  - `/`, `/live`, `/speech-to-sign`, `/text-to-speech`, `/history`, `/performance`,
    `/about` all render (**zero console errors on every page**; earlier `/recognition`
    check simply hit the SPA `NotFound` route — real route is `/live`).
  - Unknown `/api/*` returns JSON 404, not SPA HTML.
  - `GET /api/library` 200 (10 phrases, 0 available);
    `POST /api/library/match` "Thank you" → matched, score 1.0, `supported:false`,
    honest reason about missing verified clip.
  - `POST /api/tts` 200 → WAV cached (2.93 s); `GET /api/tts/audio/{name}` 200,
    `audio/wav`, 129,442 bytes; invalid filename correctly rejected
    (`validation_error`) by the hash regex.
  - History `POST` → id 1, `DELETE` → deleted (store left clean afterwards).
- Browser-verified honesty text: "No signs enrolled yet … honestly reject every
  segment", "limited-vocabulary template baseline", "Verified clips only … ASL footage
  or generated gestures are never substituted", "No Indian English system voice is
  installed", "Not run" badge for the recognition experiment.
- Stale browser tabs closed; one tab left on the running app.

### Verification log (2026-11-10, YouTube embed + verification support)

- Speech-to-Sign clip library extended with external YouTube embeds:
  - Backend: strict URL/ID validation (11-char ID, YouTube-host allowlist only,
    `youtube-nocookie.com/embed/` playback), `POST /api/library/{id}/youtube`,
    `_decorate()` now distinguishes local / YouTube / none;
    `available = verified AND (local file OR valid YouTube ID)`. Verified is never
    touched by a URL save. Local upload/delete routes unchanged.
  - Frontend: YouTube URL input + attach button, verification-pending statuses,
    iframe playback for verified YouTube clips only.
- Frozen-recognition cleanup: the 12 original 300-frame/99-frame smear enrolment
  samples were deleted from the active dataset via the per-sample REST endpoint
  after inspection and approval; all 10 healthy re-enrolled samples kept. Rollback
  copies retained in `backups/enrollment_2026-11-10/` (+ pre-YouTube phrase-metadata
  copy `backups/phrases.json.pre_youtube_2026-11-10`).
- HELLO configured with an ISLRTC candidate clip: YouTube ID `yBQA3coUjH0`
  ("hello", uploaded by Indian Sign Language Research and Training Centre
  `@ISLRTC` — confirmed via oEmbed metadata). Deliberately left `verified:false`
  and `available:false`; the other nine phrases received no URLs.
- New explicit "Verify YouTube clip" action (confirmation checkbox + button +
  confirm dialog) calls `PATCH /api/library/{id}` with `verified:true`; error
  paths surface as UI notes; no local upload required, URL and attribution
  untouched.
- Tests: `pytest -q` → 104 passed (see §3). `npm run build` green
  (`dist/assets/index-BcS8FZq4.js` 390.1 kB, gzip 117.3 kB).
- Pending: backend restart to activate the new library routes/decorations, then
  Ctrl+F5; HELLO stays unverified until the team performs the ISLRTC comparison.

### Verification log (2026-11-10, HELP phrase cleanup)

- The two multi-word HELP entries (`please_help_me` — gloss "PLEASE HELP ME", and
  `i_need_help` — gloss "I NEED HELP") were removed from
  `isl_library/metadata/phrases.json` after read-only inspection confirmed they
  carried no clips and no code/test references.
- Replaced by exactly ONE standalone entry: id `help`, display text "HELP",
  recognition gloss exactly `HELP`, no video (local or YouTube), unverified and
  unavailable. Library is now 9 phrases:
  `hello, good_morning, how_are_you, thank_you, help, what_is_your_name,
  my_name_is, where_are_you_going, goodbye`. Phrase-matching logic unchanged
  ("HELP"/"help" now resolve by exact match; the removed entries' spoken aliases
  were deliberately not carried over). Rollback copy:
  `backups/phrases.json.pre_help_cleanup_2026-11-10`.
- The team has meanwhile verified three YouTube clips via the Manage Clips UI
  (HELLO `yBQA3coUjH0`, GOOD MORNING `L37McuHckSI`, THANK YOU `wK8amEJAK1Y`) on the
  restarted backend; the cleanup preserved all three untouched. The new HELP
  phrase remains unverified with no clip.
- Tests: 2 new tests (single-HELP structure/matching, plus the exact-match
  honesty check); library tests made state-independent — each test arranges its
  preconditions via the API instead of assuming which phrases the team has
  verified. `pytest -q` → 106 passed (see §3). `npm run build` green
  (`dist/assets/index-gBtba9IF.js`, unchanged from the wording-only fix).

### Documentation

```
README.md
requirements.txt
.env.example
.gitignore
docs/01_problem_statement.md
docs/02_objectives.md
docs/03_research_gap.md
docs/04_system_architecture.md
docs/05_model_comparison.md
docs/06_dataset_comparison.md
docs/07_model_details.md
docs/08_evaluation.md
docs/09_limitations.md
docs/PROJECT_PROGRESS.md
docs/10_review_presentation.md
docs/11_review_checklist.md
```

---

## 6. Assets

| Asset | Path | Size | Notes |
|---|---|---|---|
| MediaPipe Holistic task | `models/checkpoints/mediapipe/holistic_landmarker.task` | 13.7 MB | Official, downloaded by script |
| ISL-CSLTR archive | `datasets/raw/isl_csltr.zip` | 8.29 GB | Not committed; CC BY 4.0 |
| Phrase metadata | `isl_library/metadata/phrases.json` | 5 KB | 9 phrases; HELLO/GOOD MORNING/THANK YOU carry team-verified YouTube clips; HELP pending |
| SQLite DB | `data/app.db` | ~28 KB | Local state; not committed |
| Generated TTS | `data/audio/*.wav` | ~0.4 MB | Local cache; not committed |
| Frontend build | `frontend/dist/` | 390.1 kB JS | Rebuilt 2026-11-10, served by FastAPI |

---

## 7. Blockers

| Blocker | Impact | Owner / next action |
|---|---|---|
| No real webcam/signing data in build environment | Recognition accuracy and unseen-signer metrics cannot be produced | Team: enrol 5–10 signs from 3+ signers on the review laptop |
| No signer IDs in ISL-CSLTR word frames | Cannot run signer-held-out evaluation on dataset frames | Use own enrolment with signer labels |
| No verified ISL clips for 6 of 9 phrases | Speech-to-sign coverage is partial (3/9) | Team: attach and verify the remaining clips (HELP next) against ISLRTC references |
| No Indian English SAPI5 voice | TTS sounds US English | Install a Hindi/Indian English voice or use browser voices |
| Low-light corpus absent | Low-light evidence is simulated | Record real dim-room clips in Phase 2 |
| No trained neural model | Vocabulary is limited and template-based | Phase-2 BiLSTM-CTC after data collection |

These blockers are disclosed, not hidden.

---

## 8. Known issues / technical debt

1. **Template scaling** — DTW is linear in template count; prune or cluster templates
   before a large vocabulary.
2. **Score calibration** — scores are distance-derived, not probabilities.
3. **Segmentation tuning** — thresholds are global, not per-signer.
4. **Frame rate** — ~4.5 recognition updates/s; MediaPipe dominates.
5. **Frontend build step** — FastAPI serves `frontend/dist`; rebuild after changes.
6. **No CI** — tests are run manually.
7. **No auth** — local-only by design.
8. **TTS worker** — one job at a time; concurrent requests queue.
9. **No frame dropping policy** — a slow client can lag.
10. **No automated browser test** — camera/mic paths are manually verified.

---

## 9. Next steps

### Before the review

1. Re-run pytest on an idle machine; confirm 106 passed.
2. Re-run benchmarks on the review laptop; confirm JSON and Performance page.
3. Rebuild the frontend (`npm run build`).
4. Start the server; smoke-test all 7 pages.
5. Prepare 3–5 demo signs and enrol two samples each.
6. Verify no camera footage is written to disk.
7. Rehearse the honest "not run" explanation.

### After the review (Phase 2)

1. Collect a licensed continuous ISL corpus with signer IDs and boundaries.
2. Enrol a 10–20 sign vocabulary from at least 3 signers.
3. Run signer-held-out evaluation; publish the first real accuracy/coverage.
4. Record and verify phrase-library clips with an ISL expert.
5. Add non-manual features (face/head).
6. Train BiLSTM-CTC; compare with DTW on the same split.
7. Calibrate scores (temperature scaling / ECE).
8. Run a small usability study with Deaf participants.
9. Add CI, packaging and a privacy/data-retention policy.

---

## 10. Review readiness checklist

- [x] Working backend and frontend
- [x] 106 automated tests passing
- [x] Real measured latency/low-light/integration results
- [x] Honest "not run" recognition evaluation
- [x] Zero verified ISL clips reported as unsupported
- [x] Documentation and limitations
- [x] Review deck and demo checklist
- [x] Frontend production build rebuilt (2026-11-07)
- [x] Full 7-page smoke test done; zero browser console errors (2026-11-07)
- [ ] Real enrolled signs on the review laptop (team action)
- [ ] Verified ISL clips for the remaining 6 phrases (team action; HELP next)
- [ ] Final idle-machine benchmark rerun (recommended)
