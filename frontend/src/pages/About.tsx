import {
  Activity,
  AlertTriangle,
  ArrowRight,
  BookOpen,
  CheckCircle2,
  Cpu,
  Database,
  ExternalLink,
  Hand,
  Info,
  Layers,
  Lock,
  Mic,
  ScanFace,
  ShieldCheck,
  Sun,
  Users,
  Volume2,
} from "lucide-react";
import { Badge, Card, Note, SectionHeader } from "../components/ui";
import { useSystem } from "../hooks/useSystem";

const SIGN_PIPELINE = [
  "Camera frame",
  "Adaptive low-light enhancement",
  "MediaPipe holistic landmarks",
  "165-D shoulder-normalised features",
  "Motion-energy segmentation",
  "Banded DTW against enrolled templates",
  "Gloss sequence → sentence → speech",
];

const SPEECH_PIPELINE = [
  "Speech or typed text",
  "Browser speech recognition (or text input)",
  "Local phrase matching",
  "Verified ISL clip lookup",
  "Clip playback, or an honest “unsupported” message",
];

export function About() {
  const { health, vocabulary } = useSystem();
  const recognizer = vocabulary?.recognizer;

  return (
    <div className="stack">
      <Card className="about-hero">
        <div>
          <Badge tone="accent" dot>
            Research prototype · limited vocabulary
          </Badge>
          <h2>Bridging Indian Sign Language and spoken conversation</h2>
          <p>
            ISL Bridge is a local-first, bidirectional communication prototype. It recognises a
            small, explicitly enrolled set of Indian Sign Language signs from a continuous camera
            stream, converts accepted signs into text and speech, and maps speech or typed text to
            verified ISL clips. It is a research and accessibility prototype, not a certified
            interpreter or a general-purpose ISL translation system.
          </p>
          <div className="tag-row">
            <Badge tone="ok">Camera frames never stored</Badge>
            <Badge tone="ok">Local SQLite history</Badge>
            <Badge tone="warn">Scores not calibrated</Badge>
            <Badge tone="warn">Full ISL grammar out of scope</Badge>
          </div>
        </div>
        <div className="about-hero__stats">
          <div>
            <span>Recognition</span>
            <strong>{recognizer?.kind ? "DTW templates" : "Template baseline"}</strong>
          </div>
          <div>
            <span>Enrolled labels</span>
            <strong className="mono">{recognizer?.labels.length ?? 0}</strong>
          </div>
          <div>
            <span>Feature vector</span>
            <strong className="mono">165-D</strong>
          </div>
          <div>
            <span>Build</span>
            <strong className="mono">{health ? `v${health.version}` : "—"}</strong>
          </div>
        </div>
      </Card>

      <div className="grid grid-2">
        <Card>
          <SectionHeader title="Problem statement" icon={Info} />
          <p>
            Most of India's deaf community communicates in Indian Sign Language, but mainstream
            interfaces assume speech or text. A deaf signer facing a hearing person often has no
            shared channel. Machine translation of ISL is hard because sign languages use their own
            grammar, continuous motion, co-articulation, signer variation and regional vocabulary —
            and public ISL resources are far scarcer than for ASL.
          </p>
          <p className="muted small">
            A credible first prototype should demonstrate the <strong>communication loop</strong>{" "}
            honestly at a limited vocabulary, while making every unmeasured claim visible.
          </p>
        </Card>

        <Card>
          <SectionHeader title="Objectives" icon={CheckCircle2} />
          <ul className="check-list">
            <li>Recognise continuous signing, not isolated labelled frames.</li>
            <li>Improve landmark stability in dim rooms with adaptive enhancement.</li>
            <li>Evaluate generalisation to unseen signers, not only seen signers.</li>
            <li>Convert accepted signs to text and natural speech.</li>
            <li>Map speech or text to verified ISL clips without substituting ASL.</li>
            <li>Keep processing local and give the user control over stored history.</li>
          </ul>
        </Card>
      </div>

      <Card>
        <SectionHeader
          title="System architecture"
          subtitle="Two directions, one local backend, one React front end."
          icon={Layers}
        />
        <div className="architecture-grid">
          <div className="arch-column">
            <h4>
              <Hand size={16} aria-hidden="true" />
              Sign → text → speech
            </h4>
            <ol className="arch-flow">
              {SIGN_PIPELINE.map((step, index) => (
                <li key={step}>
                  <span className="arch-flow__index mono">{String(index + 1).padStart(2, "0")}</span>
                  <span>{step}</span>
                  {index < SIGN_PIPELINE.length - 1 ? (
                    <ArrowRight size={13} aria-hidden="true" />
                  ) : null}
                </li>
              ))}
            </ol>
          </div>
          <div className="arch-column">
            <h4>
              <Mic size={16} aria-hidden="true" />
              Speech / text → sign
            </h4>
            <ol className="arch-flow">
              {SPEECH_PIPELINE.map((step, index) => (
                <li key={step}>
                  <span className="arch-flow__index mono">{String(index + 1).padStart(2, "0")}</span>
                  <span>{step}</span>
                  {index < SPEECH_PIPELINE.length - 1 ? (
                    <ArrowRight size={13} aria-hidden="true" />
                  ) : null}
                </li>
              ))}
            </ol>
            <div className="arch-note">
              <ShieldCheck size={15} aria-hidden="true" />
              If no verified clip exists, the app says so rather than showing unrelated footage.
            </div>
          </div>
        </div>
        <div className="arch-stack">
          <span>React + TypeScript</span>
          <ArrowRight size={13} aria-hidden="true" />
          <span>FastAPI</span>
          <ArrowRight size={13} aria-hidden="true" />
          <span>MediaPipe Tasks</span>
          <ArrowRight size={13} aria-hidden="true" />
          <span>OpenCV / NumPy</span>
          <ArrowRight size={13} aria-hidden="true" />
          <span>SQLite</span>
          <ArrowRight size={13} aria-hidden="true" />
          <span>pyttsx3 / SAPI5</span>
        </div>
      </Card>

      <div className="grid grid-2">
        <Card>
          <SectionHeader
            title="Recognition method"
            subtitle="A real continuous baseline that works with small data."
            icon={Hand}
          />
          <p>
            MediaPipe Holistic produces pose and both-hand landmarks. The feature vector contains
            9 pose points and 21 landmarks per hand, shoulder-normalised and augmented with presence
            flags. Motion energy over wrist and hand movement drives a hysteresis segmenter: a sign
            starts when movement rises, ends after a short pause, and each segment is compared with
            every enrolled template using banded dynamic time warping.
          </p>
          <p>
            A candidate is accepted only if its DTW distance is below the configured maximum and it
            beats the runner-up label by a minimum margin. This rejection step is as important as
            recognition: unknown signs should not silently become text.
          </p>
          <Note tone="warn" title="Match scores are not probabilities">
            The score is a monotone function of DTW distance. It has not been calibrated on real
            signer data, so the UI never labels it as confidence.
          </Note>
          <div className="kv-grid">
            <div>
              <dt>Max distance</dt>
              <dd className="mono">{recognizer?.max_distance ?? "—"}</dd>
            </div>
            <div>
              <dt>Min margin</dt>
              <dd className="mono">{recognizer?.min_margin ?? "—"}</dd>
            </div>
            <div>
              <dt>Calibrated</dt>
              <dd>
                <Badge tone="warn">{recognizer?.calibrated ? "Yes" : "No"}</Badge>
              </dd>
            </div>
          </div>
        </Card>

        <Card>
          <SectionHeader
            title="Low-light enhancement"
            subtitle="Applied adaptively before landmark extraction."
            icon={Sun}
          />
          <ul className="method-list">
            <li>
              <strong>Brightness measurement</strong>
              <span>Mean, median, 10th/90th percentiles and noise sigma on the luma channel.</span>
            </li>
            <li>
              <strong>Gamma correction</strong>
              <span>Brightens shadows when the frame is dim; uses gamma &lt; 1 with the correct direction.</span>
            </li>
            <li>
              <strong>CLAHE</strong>
              <span>Local contrast on the LAB lightness channel, with a configurable clip limit and tile grid.</span>
            </li>
            <li>
              <strong>Bilateral denoise</strong>
              <span>Reduces sensor noise while preserving hand edges, only when noise or darkness warrants it.</span>
            </li>
          </ul>
          <p className="muted small">
            Every processed frame reports before/after statistics and per-stage timings. The UI
            shows whether enhancement was applied and why.
          </p>
        </Card>
      </div>

      <Card>
        <SectionHeader
          title="Model comparison"
          subtitle="Why the running system uses templates, and what is planned."
          icon={Cpu}
        />
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th scope="col">Approach</th>
                <th scope="col">Status</th>
                <th scope="col">Strength</th>
                <th scope="col">Limitation</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td>Motion segmentation + banded DTW</td>
                <td><Badge tone="ok">Running baseline</Badge></td>
                <td>Works with a handful of demonstrations; fully interpretable; no training data required.</td>
                <td>Limited vocabulary; sensitive to signer style; scores not calibrated.</td>
              </tr>
              <tr>
                <td>BiLSTM + CTC</td>
                <td><Badge tone="warn">Designed, not trained</Badge></td>
                <td>Learns continuous temporal structure and can generalise across signers.</td>
                <td>Needs a licensed ISL dataset and careful decoding/segmentation; no checkpoint is bundled.</td>
              </tr>
              <tr>
                <td>Sign-language transformer</td>
                <td><Badge tone="neutral">Out of scope</Badge></td>
                <td>State of the art when large annotated corpora exist.</td>
                <td>Data and compute requirements exceed this prototype.</td>
              </tr>
              <tr>
                <td>ASL model transfer</td>
                <td><Badge tone="bad">Rejected</Badge></td>
                <td>Plenty of public ASL data and checkpoints.</td>
                <td>ASL is a different language; using it as ISL would be misrepresentation.</td>
              </tr>
            </tbody>
          </table>
        </div>
      </Card>

      <div className="grid grid-2">
        <Card>
          <SectionHeader title="Datasets" icon={Database} />
          <div className="dataset-list">
            <div className="dataset-item">
              <div className="dataset-item__head">
                <strong>ISL-CSLTR</strong>
                <Badge tone="accent">Selected for Phase 2</Badge>
              </div>
              <p className="muted small">
                700 videos · 100 sentences · 1,036 words · 7 signers · CC BY 4.0. Suitable for a
                future BiLSTM-CTC experiment. Not required by the current template baseline and not
                bundled in this repository.
              </p>
              <a className="text-link" href="https://doi.org/10.17632/kcmpdxky7p.1" target="_blank" rel="noreferrer">
                Mendeley Data DOI
                <ExternalLink size={12} aria-hidden="true" />
              </a>
            </div>
            <div className="dataset-item">
              <div className="dataset-item__head">
                <strong>ISLTranslate</strong>
                <Badge tone="neutral">Not used</Badge>
              </div>
              <p className="muted small">
                Large-scale continuous ISL corpus (roughly 200 GB). Valuable, but too large for this
                review cycle and without a ready compatible checkpoint.
              </p>
            </div>
            <div className="dataset-item">
              <div className="dataset-item__head">
                <strong>Team enrolment recordings</strong>
                <Badge tone="ok">Primary source now</Badge>
              </div>
              <p className="muted small">
                Short clips recorded by the project team with permission. Each sign is enrolled and
                split into motion segments; only landmark sequences are stored, not video.
              </p>
            </div>
          </div>
        </Card>

        <Card>
          <SectionHeader title="Evaluation protocol" icon={Activity} />
          <p>
            The honest test of signer generalisation is <strong>signer-held-out evaluation</strong>:
            enrol with some signers and test on a different signer whose data was never used as a
            template. Reported numbers will include top-1 accuracy, macro F1, rejection rate,
            false-accept rate and per-frame latency.
          </p>
          <Note tone="warn" title="Current status: not measured">
            There are no genuine webcam/signing recordings in this build, so no accuracy or
            signer-generalisation number is shown anywhere. The Model Performance page reads
            measured JSON files only.
          </Note>
          <p className="muted small">
            Signer IDs are optional and stored with enrolment samples precisely so this split can be
            run later.
          </p>
          <div className="tag-row">
            <Badge tone="warn">Accuracy pending</Badge>
            <Badge tone="warn">Unseen signer pending</Badge>
            <Badge tone="ok">Latency measurable</Badge>
            <Badge tone="ok">Low-light measurable</Badge>
          </div>
        </Card>
      </div>

      <div className="grid grid-2">
        <Card>
          <SectionHeader title="Privacy and ethics" icon={Lock} />
          <ul className="check-list">
            <li>Camera frames are processed in memory and never written by the backend.</li>
            <li>Only transcript text is stored, locally, and can be deleted or exported at any time.</li>
            <li>Microphone activity is explicit and indicated in the interface.</li>
            <li>Browser speech recognition may use the browser vendor's service; a text fallback is always available.</li>
            <li>ISL clips are shown only after human verification; no ASL or generated gesture substitutes.</li>
            <li>Signer IDs are optional and used for evaluation, not identification.</li>
          </ul>
        </Card>

        <Card>
          <SectionHeader title="Known limitations" icon={AlertTriangle} />
          <ul className="limitation-list">
            <li>Vocabulary and grammar are limited to enrolled signs; this is not full ISL translation.</li>
            <li>Template matching degrades with fast signing, occlusion or unusual camera angles.</li>
            <li>Scores are not calibrated probabilities and thresholds are untuned on real data.</li>
            <li>The neural path (BiLSTM-CTC) is documented but not trained in this build.</li>
            <li>Only English TTS voices are installed on the target machine; no Indian English voice yet.</li>
            <li>Speech-to-sign depends on clips supplied and verified by the team.</li>
            <li>Sign language is visual and spatial; text glosses cannot capture all meaning.</li>
          </ul>
        </Card>
      </div>

      <Card>
        <SectionHeader title="Technology stack" icon={Cpu} />
        <div className="stack-grid">
          <div>
            <span className="stack-label">Frontend</span>
            <p>React 19, TypeScript, Vite, React Router, hand-written CSS, Lucide icons.</p>
          </div>
          <div>
            <span className="stack-label">Backend</span>
            <p>FastAPI, Uvicorn, WebSocket streaming, Pydantic, SQLite.</p>
          </div>
          <div>
            <span className="stack-label">Vision</span>
            <p>MediaPipe Tasks Holistic Landmarker, OpenCV, NumPy, SciPy.</p>
          </div>
          <div>
            <span className="stack-label">Speech</span>
            <p>Browser Web Speech API, pyttsx3/SAPI5, WAV caching on disk.</p>
          </div>
        </div>
      </Card>

      <Card>
        <SectionHeader title="References" icon={BookOpen} />
        <ul className="reference-list">
          <li>
            <a href="https://islrtc.nic.in/" target="_blank" rel="noreferrer">
              Indian Sign Language Research and Training Centre (ISLRTC)
              <ExternalLink size={12} aria-hidden="true" />
            </a>
            <span className="muted small">Reference point for ISL vocabulary and verification guidance.</span>
          </li>
          <li>
            <a href="https://ai.google.dev/edge/mediapipe/solutions/vision/holistic_landmarker" target="_blank" rel="noreferrer">
              MediaPipe Holistic Landmarker
              <ExternalLink size={12} aria-hidden="true" />
            </a>
            <span className="muted small">Pose, hand and face landmark model used for feature extraction.</span>
          </li>
          <li>
            <a href="https://doi.org/10.17632/kcmpdxky7p.1" target="_blank" rel="noreferrer">
              ISL-CSLTR dataset (Mendeley Data, CC BY 4.0)
              <ExternalLink size={12} aria-hidden="true" />
            </a>
            <span className="muted small">Candidate corpus for the planned neural experiment.</span>
          </li>
        </ul>
        <p className="muted small">
          <Users size={13} aria-hidden="true" /> Built as an academic mini-project. Feedback from
          Deaf users and certified ISL experts is required before any deployment claim.
        </p>
      </Card>

      <div className="page-footnote">
        <Volume2 size={14} aria-hidden="true" />
        <ScanFace size={14} aria-hidden="true" />
        <span>
          Sign recognition and speech synthesis are assistive tools, not replacements for
          professional interpretation.
        </span>
      </div>
    </div>
  );
}
