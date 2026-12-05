# Dataset Comparison and Selection

## 1. Summary

| Dataset | Language | Type | Size | Signers | Licence / access | Used here? | Why |
|---|---|---|---|---|---|---|---|
| **ISL-CSLTR** (Mendeley) | ISL | Word and sentence frames + videos | 700 videos, 100 sentences, 1036 words, 19,899 JPGs, 687 MP4s | 7 | **CC BY 4.0** | **Yes** — real frames for benchmarks and integration | Licensed, downloadable, real ISL, manageable size |
| ISLTranslate | ISL | Sentence-level translation corpus | ~200 GB | Multiple | Research access | No | Too large for the deadline; no compatible checkpoint |
| INCLUDE | ISL | Word-level clips | Large (263 classes, thousands of clips) | Many | Research licence / request | No | Isolated signs; access and licence friction |
| isl6.h5 sample | ISL | 6 dynamic signs | Tiny | Unknown | GPL-3.0 + TensorFlow | No | Too small; GPL/TF integration not justified |
| ISLRTC dictionaries | ISL | Reference vocabulary and demonstrations | Reference | N/A | Reference use | Reference only | Not a trainable corpus; used for verification guidance |
| ASL datasets (e.g. WLASL) | **ASL** | Word clips | Large | Many | Various | **No** | Wrong language; substituting ASL would be dishonest |

## 2. Why ISL-CSLTR was selected

1. **It is Indian Sign Language**, not ASL.
2. **It is explicitly licensed CC BY 4.0**, so frames can be used in experiments
   with attribution.
3. **It contains real signers and real ISL sentences**, not synthetic data.
4. **It is small enough to download and inspect** (8.29 GB archive; 21,074 entries).
5. **It provides both word-level and sentence-level frames**, which is enough to
   benchmark enhancement, MediaPipe and DTW on genuine ISL imagery.
6. **It does not pretend to be a continuous, signer-labelled training set.** We use it
   for what it can support, and we say so.

### 2.1 What was verified locally

- Archive: `datasets/raw/isl_csltr.zip` (8.29 GB).
- Entries: 21,074 total; 19,899 JPG frames; 687 MP4 videos.
- Word-level frames organised by gloss folder.
- Sentence-level frames organised by sentence and clip folder.
- Sample glosses observed: `A LOT`, `DIFFERENCE`, `GRATEFUL`, `HELP`, `MEDICINE`,
  `POUR`, `SHIRT`, `TAKE TIME`, `YOU`.
- Sample sentence folder used in benchmarks:
  `Frames_Sentence_Level/This place is beautiful/5` (45 frames).
- Another sample: `Frames_Sentence_Level/He is going into the room/1` (12 frames).

### 2.2 What ISL-CSLTR does **not** provide for this project

- **Signer IDs on word-level frames.** Without signer IDs, a held-out signer split is
  impossible for those frames.
- **Continuous boundaries / unsegmented streams.** The word frames are isolated
  examples, not a continuous signing stream.
- **A train/validation/test protocol with signer separation.** We cannot invent one.
- **Low-light footage.** Hence the low-light experiment is a labelled simulation.

This is why the project uses ISL-CSLTR for **vision, latency and integration
evidence**, but reports recognition accuracy as **not run**.

## 3. Dataset comparison dimensions

### 3.1 Language and grammar

ISL has its own grammar and regional vocabulary. A model trained on ASL (or on
English word order) cannot be relabelled as ISL. The phrase library therefore uses
approximate ISL glosses (e.g. `YOU HOW` for "How are you?") and states that they are
not translations.

### 3.2 Level of annotation

| Level | What it supports | What it cannot support |
|---|---|---|
| Word clip with label | Isolated classification | Continuous segmentation |
| Word frames | Per-frame vision benchmarks | Sequence boundaries |
| Sentence video with text | Translation research | Gloss-level alignment without annotation |
| Continuous video + glosses + signer IDs | CTC training and signer-held-out evaluation | — (not available here) |

### 3.3 Size vs deadline

ISLTranslate is valuable but ~200 GB. Downloading, curating, preprocessing and
training on it is not compatible with the review deadline. A smaller, licensed corpus
that we can actually inspect is more credible than a large corpus we cannot process.

### 3.4 Licence

| Licence | Implication |
|---|---|
| CC BY 4.0 (ISL-CSLTR) | Use with attribution; suitable for a research prototype |
| GPL-3.0 (isl6.h5) | Copyleft implications for distributed code; avoided |
| Research-only datasets | May restrict redistribution and demo use |
| Unknown / scraped video | Cannot be used ethically or legally |

## 4. How each dataset is used

### ISL-CSLTR — used

| Purpose | Script | Output |
|---|---|---|
| Enhancement latency on real frames | `run_benchmarks.py` | `runtime_benchmark.json` |
| MediaPipe latency and detection rates | `run_benchmarks.py` | `runtime_benchmark.json` |
| DTW latency on a real 45-frame sequence | `run_benchmarks.py` | `runtime_benchmark.json` |
| Controlled low-light degradation | `run_lowlight_benchmark.py` | `lowlight_benchmark.json` |
| WebSocket and video-analysis integration | `run_integration_eval.py` | `integration_eval.json` |

The scripts select one middle frame from evenly spaced word folders (deterministic
ordering), resize to 640×480, and record the exact folder/labels in the JSON. They do
not claim these frames are a recognition test set.

### Other datasets — not used

- **ISLTranslate**: documented as future work. No checkpoint or metric is claimed.
- **INCLUDE**: documented as a candidate for Phase 2. No data was downloaded.
- **isl6.h5**: rejected because of size, licence, and TensorFlow dependency.
- **ASL datasets**: explicitly excluded to avoid language substitution.

## 5. Attribution

If you use the ISL-CSLTR frames or derived results, cite:

> ISL-CSLTR: Indian Sign Language Corpus. Mendeley Data.
> <https://data.mendeley.com/datasets/4xrzbz8kbk/1>
> Licence: CC BY 4.0.

The repository does not redistribute the archive. To reproduce the vision benchmarks,
download it from the official source and place it at `datasets/raw/isl_csltr.zip`.

## 6. Data hygiene and privacy

- The archive is read directly; frames are not copied into the repository.
- Only selected frames are decoded in memory during benchmarks.
- No personal data from the project team is stored.
- Enrolment data is landmark-only, not imagery.
- The phrase library stores metadata and explicitly verified clips only.
