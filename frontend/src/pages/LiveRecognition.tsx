import {
  Activity,
  AlertTriangle,
  Camera,
  CameraOff,
  CheckCircle2,
  FileVideo,
  Gauge,
  Hand,
  Loader2,
  Play,
  RotateCcw,
  Save,
  ScanFace,
  ShieldCheck,
  Sparkles,
  Square,
  Sun,
  Trash2,
  Upload,
  Volume2,
} from "lucide-react";
import { useState } from "react";
import { Badge, Card, EmptyState, LivenessDot, Note, Progress, SectionHeader, Spinner, Stat } from "../components/ui";
import { useCamera } from "../hooks/useCamera";
import { useRecognitionSocket } from "../hooks/useRecognitionSocket";
import { useSystem } from "../hooks/useSystem";
import { useTTS } from "../hooks/useTTS";
import { api, errorMessage } from "../lib/api";
import type { RecognitionEvent, VideoAnalysis } from "../lib/types";

const EVENT_TONE: Record<string, "ok" | "warn" | "neutral" | "accent" | "bad"> = {
  sign: "ok",
  rejected: "warn",
  finalized: "accent",
  window: "neutral",
};

function MiniMetric({
  label,
  value,
  hint,
}: {
  label: string;
  value: string;
  hint?: string;
}) {
  return (
    <div className="mini-metric">
      <span>{label}</span>
      <strong className="mono">{value}</strong>
      {hint ? <small>{hint}</small> : null}
    </div>
  );
}

function EventsList({ events }: { events: RecognitionEvent[] }) {
  if (!events.length) {
    return <p className="muted small">Recognition events will appear here as you sign.</p>;
  }
  return (
    <ul className="event-list">
      {events.map((event, index) => (
        <li key={`${event.timestamp_ms}-${index}`}>
          <Badge tone={EVENT_TONE[event.kind] ?? "neutral"}>{event.kind}</Badge>
          <div>
            <strong>{event.label ?? "No accepted sign"}</strong>
            <small>{event.reason}</small>
          </div>
          <span className="mono small">{(event.timestamp_ms / 1000).toFixed(1)}s</span>
        </li>
      ))}
    </ul>
  );
}

export function LiveRecognition() {
  const camera = useCamera();
  const { vocabulary, refresh } = useSystem();
  const tts = useTTS();

  const [active, setActive] = useState(false);
  const [starting, setStarting] = useState(false);
  const [mode, setMode] = useState<"recognize" | "enroll">("recognize");
  const [enhance, setEnhance] = useState<"off" | "auto" | "on">("auto");
  const [denoise, setDenoise] = useState<"off" | "auto" | "on">("auto");
  const [signer, setSigner] = useState("");
  const [enrollLabel, setEnrollLabel] = useState("");
  const [saving, setSaving] = useState(false);
  const [saveMessage, setSaveMessage] = useState<string | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);

  const [videoFile, setVideoFile] = useState<File | null>(null);
  const [stride, setStride] = useState(2);
  const [analysis, setAnalysis] = useState<VideoAnalysis | null>(null);
  const [analyzing, setAnalyzing] = useState(false);
  const [analysisError, setAnalysisError] = useState<string | null>(null);

  const socket = useRecognitionSocket({
    videoRef: camera.videoRef,
    active,
    mode,
    enhance,
    denoise,
    signer,
    onEnrollment: () => {
      void refresh();
    },
  });

  const recognition = socket.recognition;
  const candidate = recognition.candidate;
  const recentEvents = recognition.events.slice(-6).reverse();
  const labelsEnrolled = vocabulary?.recognizer.labels.length ?? 0;
  const showServerFrame = active && Boolean(socket.frame);

  const startSession = async () => {
    if (starting) return;
    setStarting(true);
    setSaveError(null);
    setSaveMessage(null);
    try {
      const ok = camera.status === "active" ? true : await camera.start();
      if (ok) setActive(true);
    } finally {
      setStarting(false);
    }
  };

  const stopSession = () => {
    setActive(false);
    camera.stop();
    tts.stop();
  };

  const saveTranscript = async () => {
    const text = recognition.text.trim();
    if (!text) {
      setSaveError("There is no accepted text to save yet.");
      return;
    }
    setSaving(true);
    setSaveError(null);
    setSaveMessage(null);
    try {
      await api.addHistory({
        text,
        glosses: recognition.glosses,
        status: "recognized",
        confidence: recognition.confidence,
        source: "live",
      });
      setSaveMessage("Transcript saved to local history.");
    } catch (err) {
      setSaveError(errorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  const commitEnrolment = () => {
    setSaveError(null);
    setSaveMessage(null);
    if (!socket.connected) {
      setSaveError("The live session is not connected yet.");
      return;
    }
    if (!enrollLabel.trim()) {
      setSaveError("Enter a sign label before committing the demonstration.");
      return;
    }
    socket.sendCommand({ type: "enroll_commit", label: enrollLabel.trim() });
  };

  const analyseVideo = async () => {
    if (!videoFile) {
      setAnalysisError("Choose a video file first.");
      return;
    }
    setAnalyzing(true);
    setAnalysisError(null);
    setAnalysis(null);
    try {
      const result = await api.analyzeVideo(videoFile, stride);
      setAnalysis(result);
    } catch (err) {
      setAnalysisError(errorMessage(err));
    } finally {
      setAnalyzing(false);
    }
  };

  return (
    <div className="stack">
      {labelsEnrolled === 0 && mode === "recognize" ? (
        <Note tone="warn" title="No signs enrolled yet">
          The recognizer has no templates, so live recognition will honestly reject every
          segment. Switch to <strong>Enrol sign</strong>, record each sign a few times, then
          return to recognition. This is a limited-vocabulary template baseline, not a general
          ISL model.
        </Note>
      ) : null}

      <div className="live-grid">
        <Card className="stage-card">
          <div className="video-stage" aria-label="Live camera view">
            <video
              ref={camera.videoRef}
              className="video-feed is-mirrored"
              autoPlay
              playsInline
              muted
            />
            {showServerFrame ? (
              <div
                className="video-inset"
                title="Recognizer view — updates at the recognition processing rate, while your camera preview runs at full speed"
              >
                <img
                  className="video-inset__feed is-mirrored"
                  src={socket.frame ?? ""}
                  alt="Small annotated recognizer view with pose and hand landmarks"
                />
                <span className="video-inset__label">Recognizer view</span>
              </div>
            ) : null}

            <div className="video-stage__top">
              <LivenessDot
                active={active && camera.status === "active"}
                label={active ? (mode === "enroll" ? "ENROLLING" : "LIVE") : "PREVIEW"}
              />
              <div className="video-stage__chips">
                {socket.landmarks ? (
                  <span className="stage-chip">
                    <Hand size={13} aria-hidden="true" />
                    {socket.landmarks.hands_visible}/2 hands
                  </span>
                ) : null}
                {socket.timing ? (
                  <span className="stage-chip">
                    <Gauge size={13} aria-hidden="true" />
                    {socket.timing.fps_ema.toFixed(1)} fps
                  </span>
                ) : null}
                {socket.lighting ? (
                  <span className={`stage-chip${socket.lighting.applied ? " is-accent" : ""}`}>
                    <Sun size={13} aria-hidden="true" />
                    {socket.lighting.applied
                      ? `Enhanced · γ ${socket.lighting.gamma.toFixed(2)}`
                      : socket.lighting.before.condition}
                  </span>
                ) : null}
              </div>
            </div>

            {!active ? (
              <div className="video-stage__placeholder">
                <span className="video-stage__icon">
                  <ScanFace size={30} aria-hidden="true" />
                </span>
                <h3>Camera is off</h3>
                <p>
                  Start a session to stream frames to the local recognizer. Frames are processed
                  in memory and are not stored.
                </p>
                <button className="btn btn-primary" type="button" onClick={() => void startSession()} disabled={starting}>
                  {starting ? <Loader2 size={16} className="spin" aria-hidden="true" /> : <Camera size={16} aria-hidden="true" />}
                  Start camera
                </button>
              </div>
            ) : camera.status === "starting" ? (
              <div className="video-stage__placeholder">
                <Spinner label="Opening camera…" />
              </div>
            ) : active && !socket.connected ? (
              <div className="video-stage__placeholder video-stage__placeholder--transparent">
                <Spinner label="Connecting to the recognizer…" />
              </div>
            ) : null}

            <div className="video-stage__bottom">
              <span className="mono small">
                {socket.timing
                  ? `${socket.timing.total_ms.toFixed(0)} ms/frame · enhance ${socket.timing.enhance_ms.toFixed(
                      0,
                    )} ms · landmarks ${socket.timing.landmark_ms.toFixed(0)} ms`
                  : "Telemetry appears when the stream starts"}
              </span>
            </div>
          </div>

          {camera.error ? (
            <div className="stage-message">
              <Note tone="bad" title="Camera problem">
                {camera.error}
              </Note>
            </div>
          ) : null}

          {socket.error ? (
            <div className="stage-message">
              <Note tone="bad" title="Live session problem">
                {socket.error}
              </Note>
            </div>
          ) : null}

          <div className="stage-controls">
            <div className="segmented" role="group" aria-label="Session mode">
              <button
                type="button"
                className={mode === "recognize" ? "is-selected" : ""}
                onClick={() => setMode("recognize")}
                disabled={active}
                aria-pressed={mode === "recognize"}
              >
                <Hand size={15} aria-hidden="true" />
                Recognise
              </button>
              <button
                type="button"
                className={mode === "enroll" ? "is-selected" : ""}
                onClick={() => setMode("enroll")}
                disabled={active}
                aria-pressed={mode === "enroll"}
              >
                <Sparkles size={15} aria-hidden="true" />
                Enrol sign
              </button>
            </div>

            {active ? (
              <button type="button" className="btn btn-danger" onClick={stopSession}>
                <Square size={15} aria-hidden="true" />
                Stop session
              </button>
            ) : (
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => void startSession()}
                disabled={starting}
              >
                {starting ? (
                  <Loader2 size={16} className="spin" aria-hidden="true" />
                ) : (
                  <Play size={16} aria-hidden="true" />
                )}
                {mode === "enroll" ? "Start enrolment" : "Start recognition"}
              </button>
            )}
          </div>

          <div className="form-grid form-grid--3">
            <label className="field">
              <span>Low-light enhancement</span>
              <select
                value={enhance}
                onChange={(event) => setEnhance(event.target.value as typeof enhance)}
              >
                <option value="auto">Auto (measure brightness)</option>
                <option value="on">Always on</option>
                <option value="off">Off (raw frames)</option>
              </select>
            </label>
            <label className="field">
              <span>Denoising</span>
              <select
                value={denoise}
                onChange={(event) => setDenoise(event.target.value as typeof denoise)}
              >
                <option value="auto">Auto (in low light)</option>
                <option value="on">Always on</option>
                <option value="off">Off</option>
              </select>
            </label>
            <label className="field">
              <span>Signer ID (optional)</span>
              <input
                type="text"
                value={signer}
                maxLength={40}
                onChange={(event) => setSigner(event.target.value)}
                placeholder="e.g. signer-a"
                disabled={active}
              />
            </label>
          </div>
          <p className="muted small">
            Signer IDs are stored with enrolled samples so signer-held-out evaluation can be run.
            Leave blank to keep demonstrations anonymous.
          </p>
        </Card>

        <div className="stack">
          <Card>
            <SectionHeader
              title={mode === "enroll" ? "Enrolment" : "Recognised text"}
              subtitle={
                mode === "enroll"
                  ? "Perform one sign clearly, then commit the captured sequence."
                  : "Accepted glosses form the sentence. Match scores are similarity values, not calibrated probabilities."
              }
              icon={mode === "enroll" ? Sparkles : Hand}
              action={
                mode === "recognize" && recognition.text ? (
                  <Badge tone="accent">{recognition.glosses.length} sign(s)</Badge>
                ) : undefined
              }
            />

            {mode === "enroll" ? (
              <div className="stack-sm">
                <label className="field">
                  <span>Sign label</span>
                  <input
                    type="text"
                    value={enrollLabel}
                    onChange={(event) => setEnrollLabel(event.target.value)}
                    placeholder="e.g. HELLO or THANK_YOU"
                    maxLength={32}
                  />
                </label>
                <Progress
                  value={Math.min(1, socket.enrollmentFrames / 300)}
                  label={`Captured ${socket.enrollmentFrames} / 300 frames`}
                  tone={socket.enrollmentFrames >= 6 ? "ok" : "warn"}
                />
                <div className="btn-row">
                  <button
                    type="button"
                    className="btn btn-primary"
                    onClick={commitEnrolment}
                    disabled={!active || !socket.connected || socket.enrollmentFrames < 6}
                  >
                    <CheckCircle2 size={16} aria-hidden="true" />
                    Commit demonstration
                  </button>
                  <button
                    type="button"
                    className="btn btn-ghost"
                    onClick={() => socket.clearEnrollment()}
                    disabled={!active}
                  >
                    <RotateCcw size={15} aria-hidden="true" />
                    Clear buffer
                  </button>
                </div>
                <p className="muted small">
                  Record the same sign several times, ideally by more than one signer. Segmentation
                  keeps up to six motion bursts from one recording.
                </p>

                {socket.lastEnrollment ? (
                  <Note tone={socket.lastEnrollment.warnings.length ? "warn" : "ok"} title={`Saved "${socket.lastEnrollment.label}"`}>
                    <p>
                      {socket.lastEnrollment.saved_count} sample(s) stored. The vocabulary refreshes
                      automatically for the next session.
                    </p>
                    {socket.lastEnrollment.warnings.length ? (
                      <ul className="compact-list">
                        {socket.lastEnrollment.warnings.map((warning) => (
                          <li key={warning}>{warning}</li>
                        ))}
                      </ul>
                    ) : null}
                  </Note>
                ) : null}
              </div>
            ) : (
              <div className="stack-sm">
                <div className="transcript" aria-live="polite">
                  {recognition.text ? (
                    <p className="transcript__text">{recognition.text}</p>
                  ) : (
                    <p className="transcript__empty">
                      {active
                        ? "Waiting for a complete sign…"
                        : "Start a session, then perform an enrolled sign."}
                    </p>
                  )}
                  {recognition.glosses.length ? (
                    <div className="gloss-row">
                      {recognition.glosses.map((gloss, index) => (
                        <span className="gloss" key={`${gloss}-${index}`}>
                          {gloss}
                        </span>
                      ))}
                    </div>
                  ) : null}
                </div>

                <div className="btn-row">
                  <button
                    type="button"
                    className="btn btn-primary"
                    onClick={() => void saveTranscript()}
                    disabled={saving || !recognition.text}
                  >
                    {saving ? <Loader2 size={15} className="spin" aria-hidden="true" /> : <Save size={15} aria-hidden="true" />}
                    Save to history
                  </button>
                  <button
                    type="button"
                    className="btn btn-secondary"
                    onClick={() => tts.speak(recognition.text)}
                    disabled={!recognition.text || !tts.supported}
                  >
                    <Volume2 size={15} aria-hidden="true" />
                    {tts.speaking ? "Speaking…" : "Speak"}
                  </button>
                  <button
                    type="button"
                    className="btn btn-ghost"
                    onClick={() => {
                      socket.commitSentence();
                    }}
                    disabled={!active}
                  >
                    <CheckCircle2 size={15} aria-hidden="true" />
                    Commit sentence
                  </button>
                  <button
                    type="button"
                    className="btn btn-ghost"
                    onClick={() => {
                      socket.clearRecognition();
                      setSaveMessage(null);
                      setSaveError(null);
                    }}
                    disabled={!active}
                  >
                    <Trash2 size={15} aria-hidden="true" />
                    Clear
                  </button>
                </div>

                {saveMessage ? <Note tone="ok">{saveMessage}</Note> : null}
                {saveError ? <Note tone="bad">{saveError}</Note> : null}
                {tts.error ? <Note tone="warn">{tts.error}</Note> : null}
                {!tts.supported ? (
                  <p className="muted small">
                    This browser has no speech synthesizer. Use the Text to Speech page for the
                    server-side engine.
                  </p>
                ) : null}
              </div>
            )}
          </Card>

          <Card>
            <SectionHeader
              title="Candidate evidence"
              subtitle="Nearest template, runner-up and rejection reason for the latest segment."
              icon={Activity}
              action={
                candidate ? (
                  <Badge tone={candidate.accepted ? "ok" : "warn"}>
                    {candidate.accepted ? "Accepted" : "Rejected"}
                  </Badge>
                ) : undefined
              }
            />
            {candidate ? (
              <div className="stack-sm">
                <div className="candidate-head">
                  <div>
                    <span className="muted small">Best label</span>
                    <strong>{candidate.label ?? "None"}</strong>
                  </div>
                  <div className="candidate-score">
                    <span className="muted small">Match score</span>
                    <strong className="mono">
                      {candidate.distance === null ? "—" : candidate.score.toFixed(3)}
                    </strong>
                  </div>
                </div>
                <Progress
                  value={candidate.score}
                  label="Similarity (not a probability)"
                  tone={candidate.accepted ? "ok" : "warn"}
                />
                <div className="mini-grid">
                  <MiniMetric
                    label="DTW distance"
                    value={candidate.distance === null ? "—" : candidate.distance.toFixed(3)}
                  />
                  <MiniMetric
                    label="Runner-up"
                    value={candidate.runner_up ?? "—"}
                    hint={
                      candidate.runner_up_distance === null
                        ? undefined
                        : `d = ${candidate.runner_up_distance.toFixed(3)}`
                    }
                  />
                  <MiniMetric
                    label="Margin"
                    value={candidate.margin === null ? "—" : candidate.margin.toFixed(3)}
                  />
                </div>
                <p className="muted small">{candidate.reason}</p>
                {candidate.candidates.length > 1 ? (
                  <ul className="candidate-list">
                    {candidate.candidates.map((item) => (
                      <li key={item.label}>
                        <span>{item.label}</span>
                        <Progress value={item.score} />
                        <span className="mono small">{item.distance.toFixed(2)}</span>
                      </li>
                    ))}
                  </ul>
                ) : null}
              </div>
            ) : (
              <EmptyState icon={Activity} title="No segment evaluated yet">
                A candidate appears after motion segmentation finds a complete sign.
              </EmptyState>
            )}
          </Card>

          <Card>
            <SectionHeader
              title="Event log"
              subtitle="Accepted signs and rejected segments with the reason."
              icon={Gauge}
              action={<Badge tone="neutral">{recognition.segments_completed} segments</Badge>}
            />
            <EventsList events={recentEvents} />
          </Card>
        </div>
      </div>

      <div className="grid grid-3">
        <Card>
          <SectionHeader title="Lighting analysis" icon={Sun} />
          {socket.lighting ? (
            <div className="stack-sm">
              <div className="mini-grid">
                <MiniMetric
                  label="Condition"
                  value={socket.lighting.before.condition.replace("_", " ")}
                  hint={socket.lighting.applied ? "enhancement applied" : "enhancement skipped"}
                />
                <MiniMetric
                  label="Mean before"
                  value={socket.lighting.before.mean_luma.toFixed(1)}
                  hint={`noise σ ${socket.lighting.before.noise_sigma.toFixed(2)}`}
                />
                <MiniMetric
                  label="Mean after"
                  value={socket.lighting.after.mean_luma.toFixed(1)}
                  hint={`${socket.lighting.processing_ms.toFixed(1)} ms`}
                />
              </div>
              <div className="tag-row">
                <Badge tone={socket.lighting.applied ? "ok" : "neutral"}>
                  {socket.lighting.mode}
                </Badge>
                <Badge tone="neutral">γ {socket.lighting.gamma.toFixed(2)}</Badge>
                <Badge tone="neutral">CLAHE {socket.lighting.clahe ? "on" : "off"}</Badge>
                <Badge tone="neutral">denoise {socket.lighting.denoise}</Badge>
              </div>
            </div>
          ) : (
            <p className="muted small">Start a session to see before/after brightness and noise.</p>
          )}
        </Card>

        <Card>
          <SectionHeader title="Signals" icon={Hand} />
          {socket.landmarks ? (
            <div className="mini-grid">
              <MiniMetric label="Pose" value={socket.landmarks.pose ? "visible" : "missing"} />
              <MiniMetric label="Left hand" value={socket.landmarks.left_hand ? "visible" : "missing"} />
              <MiniMetric label="Right hand" value={socket.landmarks.right_hand ? "visible" : "missing"} />
              <MiniMetric label="Face" value={socket.landmarks.face ? "visible" : "missing"} />
            </div>
          ) : (
            <p className="muted small">Landmark presence appears when frames arrive.</p>
          )}
          <p className="muted small">
            Keep your upper body and both hands in frame. Face landmarks are used only for head
            normalisation and are not stored.
          </p>
        </Card>

        <Card>
          <SectionHeader title="Session counters" icon={Activity} />
          <div className="mini-grid">
            <MiniMetric label="Buffered frames" value={String(recognition.buffered_frames)} />
            <MiniMetric label="Segments" value={String(recognition.segments_completed)} />
            <MiniMetric label="Accepted" value={String(recognition.signs_accepted)} />
            <MiniMetric label="Rejected" value={String(recognition.signs_rejected)} />
          </div>
          <div className="tag-row">
            <Badge tone={recognition.active ? "ok" : "neutral"}>
              {recognition.active ? "Motion detected" : "Idle"}
            </Badge>
            <Badge tone="neutral">
              Prepared: {labelsEnrolled} label{labelsEnrolled === 1 ? "" : "s"}
            </Badge>
          </div>
        </Card>
      </div>

      <Card>
        <SectionHeader
          title="Analyse a prerecorded video"
          subtitle="Run the same enhancement, landmark and segmentation pipeline on an uploaded clip. Files are deleted after processing."
          icon={FileVideo}
          action={<Badge tone="neutral">No camera needed</Badge>}
        />
        <div className="form-grid form-grid--3">
          <label className="field field--wide">
            <span>Video file</span>
            <input
              type="file"
              accept="video/mp4,video/webm,video/quicktime"
              onChange={(event) => setVideoFile(event.target.files?.[0] ?? null)}
            />
          </label>
          <label className="field">
            <span>Frame stride</span>
            <select value={stride} onChange={(event) => setStride(Number(event.target.value))}>
              <option value={1}>Every frame (slowest)</option>
              <option value={2}>Every 2nd frame</option>
              <option value={3}>Every 3rd frame</option>
              <option value={4}>Every 4th frame</option>
              <option value={5}>Every 5th frame</option>
            </select>
          </label>
          <div className="field field--action">
            <span>&nbsp;</span>
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => void analyseVideo()}
              disabled={analyzing || !videoFile}
            >
              {analyzing ? <Loader2 size={15} className="spin" aria-hidden="true" /> : <Upload size={15} aria-hidden="true" />}
              {analyzing ? "Processing…" : "Analyse video"}
            </button>
          </div>
        </div>

        {analysisError ? <Note tone="bad" title="Analysis failed">{analysisError}</Note> : null}

        {analysis ? (
          <div className="analysis-result">
            <div className="tag-row">
              <Badge tone="accent">{analysis.filename}</Badge>
              <Badge tone="neutral">{analysis.video.frames_processed} frames</Badge>
              <Badge tone="neutral">{analysis.execution.processing_fps.toFixed(1)} fps</Badge>
              <Badge tone="neutral">
                pose {Math.round(analysis.detection.pose_frame_ratio * 100)}%
              </Badge>
            </div>
            <p className="analysis-text">
              {analysis.result.text || "No enrolled sign was accepted in this clip."}
            </p>
            {analysis.warnings.length ? (
              <Note tone="warn" title="Warnings">
                <ul className="compact-list">
                  {analysis.warnings.map((warning) => (
                    <li key={warning}>{warning}</li>
                  ))}
                </ul>
              </Note>
            ) : null}
            <EventsList events={analysis.events.slice(-8).reverse()} />
          </div>
        ) : null}

        <div className="card-footer-note">
          <ShieldCheck size={15} aria-hidden="true" />
          Uploads are processed in memory and removed after the request. No video is retained.
        </div>
      </Card>

      <div className="grid grid-3">
        <Stat label="Backend session" value={socket.connected ? "Connected" : "Idle"} hint="WebSocket /ws/recognize" icon={Play} tone={socket.connected ? "ok" : undefined} />
        <Stat label="Camera" value={camera.status === "active" ? camera.resolution ?? "Active" : camera.status} hint={camera.devices.length ? `${camera.devices.length} camera device(s)` : "No camera enumerations"} icon={camera.status === "active" ? Camera : CameraOff} />
        <Stat label="Vocabulary" value={labelsEnrolled} hint={labelsEnrolled ? "Template labels ready" : "Enrol signs to enable matches"} icon={Sparkles} tone={labelsEnrolled ? "accent" : "warn"} />
      </div>

      <Note tone="info" title="Privacy">
        The backend never writes camera frames to disk. Only the transcript you explicitly save is
        stored, in <code>data/app.db</code>, and you can clear it from the History page. The
        phrase library stores only clips your team uploads.
      </Note>

      {!socket.connected && active ? (
        <p className="muted small">
          <AlertTriangle size={13} aria-hidden="true" /> Waiting for the live recognition socket.
        </p>
      ) : null}
    </div>
  );
}
