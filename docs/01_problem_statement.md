# Problem Statement

## 1. Context

Indian Sign Language (ISL) is the primary language of many Deaf and hard-of-hearing
people in India. It is a visual-spatial language with its own grammar, vocabulary and
regional variation; it is not a word-for-word encoding of English or Hindi. ISLRTC
publishes ISL dictionaries and learning material, but everyday communication still
depends on the presence of a person who signs.

Two practical gaps follow:

1. **A Deaf ISL user cannot be understood by a hearing non-signer.** Writing on paper
   or typing helps, but it removes the user's preferred language and does not work
   in situations where hands are occupied, literacy is limited, or speed matters.
2. **A hearing non-signer cannot produce ISL.** Text or speech alone is inaccessible
   to a Deaf user who prefers sign. Machine-generated signing is difficult and easy
   to get wrong; substituting American Sign Language (ASL) is not acceptable.

## 2. Problem

> Build a working, honest, bidirectional communication bridge for a **limited,
> user-defined ISL vocabulary** that runs on commodity laptop hardware, recognises
> signs from a continuous webcam stream, produces readable text and speech, and
> presents verified ISL clips for spoken phrases — while making every unmeasured
> claim visible.

The prototype must remain useful in dim rooms and with different signers, and it
must not fabricate recognition accuracy or ISL content.

## 3. Target users and scenarios

| User | Need | Scenario |
|---|---|---|
| Deaf ISL signer | Express a short message without an interpreter | Reception desk, clinic, railway counter, classroom |
| Hearing non-signer | Understand the message and reply | Same conversation, using speech or typing |
| Reviewer / researcher | Judge whether the pipeline is genuine and measurable | Internal project review |
| Project team | Add and verify ISL vocabulary safely | Recording and verification workflow |

Primary scenario: a short, transactional conversation using a small vocabulary
(greetings, needs, help, directions, names). The system is **not** intended for
legal, medical or emergency communication without a human interpreter.

## 4. Constraints

| Constraint | Consequence |
|---|---|
| Internal review deadline is short | Ship a working Phase-1 baseline before a large neural model |
| Python 3.14 only | MediaPipe 0.10.35 exposes the Tasks API only; legacy `mp.solutions` is unavailable |
| i5-13450HX, 16 GB RAM, RTX 3050 6 GB | CPU-first pipeline; no large transformer at the edge |
| No real webcam/signing data in the build environment | Recognition accuracy cannot be measured or claimed |
| No verified ISL clips yet | Speech-to-sign must report unsupported phrases honestly |
| ISL must not be replaced by ASL | Only verified ISL clips may be shown |
| Privacy | Camera footage must not be stored by default |
| Academic honesty | No fabricated checkpoints, metrics, datasets or videos |

## 5. Scope

### In scope

- Continuous webcam capture in the browser and JPEG streaming to FastAPI.
- Adaptive low-light enhancement with measurable before/after statistics.
- MediaPipe Holistic landmark extraction and signer-normalised 165-D features.
- Motion-based segmentation with a sliding-window fallback for pause-free or
  held signs.
- A limited-vocabulary DTW template recogniser with explicit rejection rules.
- Enrolment of new signs from live demonstrations, with signer labels.
- Gloss → readable text → browser/SAPI5 speech.
- Speech recognition (browser Web Speech API, with typed fallback) → phrase match
  → verified ISL clip.
- Text-to-speech with browser and backend paths.
- Recognition history with deletion and clear-all.
- Measured latency, low-light and integration experiments, plus a recognition
  evaluation script that refuses to invent results.
- Tests, documentation and a review deck.

### Out of scope (Phase 1)

- General-purpose, open-vocabulary ISL recognition or translation.
- Fingerspelling recognition.
- Non-manual grammar (facial expression, mouthing, eyebrow movement) in the
  recognition vector. Face landmarks are extracted but not used yet.
- Generative sign avatars or synthetic ISL video.
- Multi-camera or multi-person tracking.
- Mobile deployment.
- Claims about Deaf community acceptance without user studies.

## 6. Why the problem is hard

1. **Continuity.** Real signing has no clean "start/stop" button. Signs co-articulate,
   hands cross the body, and epenthetic movement blurs boundaries.
2. **Signer variation.** Handshape, speed, size, handedness, clothing and camera
   angle differ. A recogniser that memorises one signer is not useful.
3. **Low light.** Webcams add noise and motion blur exactly when handshape detail
   matters. Enhancement can also amplify noise and destroy fine structure.
4. **Data scarcity.** Large, licensed, continuous ISL corpora with signer metadata
   are limited compared with ASL. Word-level frame dumps are not continuous clips.
5. **Evaluation honesty.** Word-level frames often lack signer IDs and segmentation
   boundaries, so they cannot support a genuine unseen-signer continuous-recognition
   claim.
6. **Language, not gesture classification.** ISL grammar is not English word order.
   A gloss sequence is not a translation.

## 7. Definition of success for the review

The review is successful if the team can demonstrate:

1. A real browser → WebSocket → MediaPipe → segmentation → recogniser → text → speech
   loop, using signs enrolled in front of the reviewer.
2. A real speech → phrase match → verified-clip path, with unsupported phrases
   reported honestly.
3. Measured latency and low-light numbers from scripts, reproducible on the review
   machine.
4. A clear statement that recognition accuracy and unseen-signer generalisation are
   **not run**, with the exact protocol and blocker.
5. No fabricated entity anywhere in the repository.

## 8. Ethical and accessibility position

- The prototype supplements, never replaces, a qualified ISL interpreter.
- The system should not be used to make consequential decisions about a person.
- Recording and upload are explicit user actions; live frames are ephemeral.
- ISL clips require permission, provenance and verification before display.
- The UI labels limited vocabulary, uncalibrated scores and simulated low-light
  results in plain language.
