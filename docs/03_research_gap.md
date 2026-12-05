# Research Gap and Related Work

## 1. How the field is usually divided

Sign language technology is commonly split into three tasks:

1. **Sign language recognition (SLR)**: video → gloss/sign sequence.
2. **Sign language translation (SLT)**: video → spoken-language text.
3. **Sign language generation (SLG)**: text/speech → sign video or avatar.

This project addresses a narrow, practical slice of SLR and SLG for **Indian Sign
Language**, with a measurable engineering pipeline and an explicit limited vocabulary.

## 2. Recognition approaches

### 2.1 Isolated classification

CNN or pose-based classifiers assign one label to a clipped sign. Public ISL work
often reports word-level accuracy on curated clips. This is useful, but it hides the
hard part of real use: finding sign boundaries in a continuous stream and rejecting
unknown signs.

### 2.2 Continuous recognition with sequence models

- **HMM / CNN-LSTM-HMM** systems model sequential structure and can discover
  parallelism in sign videos (Koller et al., 2019).
- **CTC-based networks** map frame sequences to gloss sequences without exact frame
  boundaries (Camgoz et al., 2018; Cui et al., 2019).
- **Transformers** improve long-range modelling and joint recognition/translation
  (Camgoz et al., 2020).
- **Graph / skeleton methods** exploit the kinematic structure of the body and hands.

These methods need substantial labelled continuous data. They are the right Phase-2
direction, but they are not a credible two-week deliverable without a compatible
checkpoint and a real evaluation set.

### 2.3 Template and DTW baselines

Dynamic Time Warping (Sakoe & Chiba, 1978) aligns two sequences that differ in speed.
With signer-normalised pose/hand features, DTW is a strong, explainable baseline for
small vocabularies. Its weaknesses are well known: it scales with the number of
templates, it is sensitive to segmentation, and it does not learn signer-invariant
representations. Those weaknesses are stated in the UI and documentation rather than
hidden.

## 3. Low-light sign recognition

Low-light enhancement is usually studied in general vision:

- **Gamma correction** remaps intensities; it is fast but global.
- **CLAHE** improves local contrast (Zuiderveld, 1994) and is widely used for faces
  and hands.
- **Zero-DCE** and **EnlightenGAN** learn illumination mapping (Guo et al., 2020;
  Jiang et al., 2021), but add a learned model, training data and latency.

Sign-language-specific low-light evaluation is rare. Most ISL datasets are captured
under controlled lighting, so a system deployed on a laptop webcam may face lighting
that the training data never covered. This project treats enhancement as a measurable
pre-processing stage and reports its cost and downstream landmark effect. It does not
claim a recognition-accuracy gain that was not measured.

## 4. Indian Sign Language resources

| Resource | What it offers | Why it is not enough alone |
|---|---|---|
| ISL-CSLTR (Mendeley, CC BY 4.0) | 700 videos, 100 sentences, 1036 words, 7 signers; word- and sentence-level frames | Frames lack signer IDs and continuous boundaries; word frames are isolated |
| ISLTranslate | Large sentence-level ISL translation corpus | ~200 GB; no ready compatible checkpoint; no paired continuous evaluation here |
| INCLUDE (2020) | Large ISL word-level dataset with many signers | Isolated signs, licence/access constraints, not continuous |
| isl6.h5 sample | 6 dynamic signs, TensorFlow | GPL-3.0, tiny, not a general vocabulary |
| ISLRTC dictionaries | Authoritative vocabulary and demonstrations | Reference material, not a trainable corpus |

The gap is not "no data exists". It is that **the data that exists does not directly
support a credible continuous, unseen-signer, low-light ISL claim within the project
constraints**. Pretending otherwise would be the dishonest path.

## 5. The specific gap addressed here

### G1 — Continuous behaviour on a small vocabulary

Most student ISL demos classify isolated clips. This project segments a continuous
stream, handles held signs with a sliding window, de-duplicates emissions, and
rejects unknown segments. The vocabulary is small, but the **interaction is
continuous**.

### G2 — Low-light handling with measured trade-offs

Enhancement is adaptive and instrumented, not a decorative filter. The evaluation
separates brightness/contrast gains from downstream landmark detection and explicitly
labels the low-light data as simulated.

### G3 — Evaluation honesty as a design constraint

The recogniser exposes distance, margin, runner-up and rejection reason. Accuracy is
not reported without real enrolment data. The Performance page reads measured JSON
and shows "Not run" for missing experiments. This is a deliberate response to a
common failure mode in student projects: impressive-looking numbers with no
reproducible protocol.

### G4 — Bidirectional, privacy-first communication

The system combines sign → text → speech and speech → verified ISL clip in one local
application, with no camera footage stored and no ASL substitution. The phrase
library is metadata-first: a phrase is only "supported" when a clip exists **and**
has been verified.

### G5 — Commodity hardware

The whole pipeline runs on CPU on a laptop. MediaPipe Holistic provides pose and both
hands in one pass; DTW avoids a training dependency. This makes the prototype
deployable in a review room without cloud inference.

## 6. What this project does *not* claim

- It does not propose a new state-of-the-art recognition architecture.
- It does not claim signer independence; that is the explicit Phase-2 evaluation.
- It does not claim ISL translation quality.
- It does not claim that gamma/CLAHE improve recognition accuracy; that was not
  measured.
- It does not claim Deaf community validation.

The contribution is an **honest, end-to-end, measurable prototype** that establishes
the interfaces, data contracts, privacy posture and evaluation harness needed for a
stronger learned model.

## 7. References

1. N. C. Camgoz, S. Hadfield, O. Koller, H. Ney, R. Bowden. "Neural Sign Language
   Translation." CVPR 2018.
2. N. C. Camgoz, O. Koller, S. Hadfield, R. Bowden. "Sign Language Transformers:
   Joint End-to-End Sign Language Recognition and Translation." CVPR 2020.
3. O. Koller, N. C. Camgoz, H. Ney, R. Bowden. "Weakly Supervised Learning with
   Multi-Stream CNN-LSTM-HMMs to Discover Sequential Parallelism in Sign Language
   Videos." IEEE TPAMI, 2019.
4. D. Bragg, O. Koller, M. Bellard, L. Berke, P. Boudreault, A. Braffort, N. Caselli,
   M. Dye, S. Goldin-Meadow, T. Huenerfauth, et al. "Sign Language Recognition,
   Generation, and Translation: An Interdisciplinary Perspective." ASSETS 2019.
5. H. Sakoe, S. Chiba. "Dynamic Programming Algorithm Optimization for Spoken Word
   Recognition." IEEE Transactions on Acoustics, Speech, and Signal Processing, 1978.
6. K. Zuiderveld. "Contrast Limited Adaptive Histogram Equalization." Graphics Gems
   IV, 1994.
7. C. Guo, C. Li, J. Guo, C. C. Loy, J. Hou, S. Kwong, R. Cong. "Zero-Reference Deep
   Curve Estimation for Low-Light Image Enhancement." CVPR 2020.
8. Y. Jiang, X. Gong, D. Liu, Y. Cheng, C. Fang, X. Shen, J. Yang, P. Zhou, Z. Wang.
   "EnlightenGAN: Deep Light Enhancement without Paired Supervision." IEEE Transactions
   on Image Processing, 2021.
9. Indian Sign Language Research and Training Centre (ISLRTC). Indian Sign Language
   Dictionary. <https://islrtc.nic.in/>
10. ISL-CSLTR Indian Sign Language Corpus. Mendeley Data.
    <https://data.mendeley.com/datasets/4xrzbz8kbk/1> (CC BY 4.0).
11. A. Sridhar, R. Ganesan, P. Kumar, M. Khapra. "INCLUDE: A Large Scale Dataset for
    Indian Sign Language Recognition." ACM Multimedia 2020.
12. V. Bazarevsky, I. Grishchenko, K. Raveendran, T. Zhu, F. Zhang, M. Grundmann.
    "BlazePose: On-device Real-time Body Pose Tracking." 2020.
