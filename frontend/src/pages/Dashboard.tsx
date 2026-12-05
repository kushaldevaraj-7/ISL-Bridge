import {
  Activity,
  ArrowRight,
  BookOpen,
  CheckCircle2,
  Database,
  Hand,
  History as HistoryIcon,
  Languages,
  Mic,
  ScanFace,
  ShieldCheck,
  Sparkles,
  Volume2,
  XCircle,
} from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useSystem } from "../hooks/useSystem";
import { api, errorMessage, formatTime } from "../lib/api";
import type { HistoryItem } from "../lib/types";
import { Badge, Card, EmptyState, Note, SectionHeader, Spinner, Stat } from "../components/ui";

function ReadinessRow({
  ok,
  title,
  detail,
  pending = false,
}: {
  ok: boolean;
  title: string;
  detail: string;
  pending?: boolean;
}) {
  const Icon = pending ? Sparkles : ok ? CheckCircle2 : XCircle;
  return (
    <li className="readiness-row">
      <Icon
        size={18}
        className={pending ? "text-warn" : ok ? "text-ok" : "text-bad"}
        aria-hidden="true"
      />
      <div>
        <strong>{title}</strong>
        <small>{detail}</small>
      </div>
      <Badge tone={pending ? "warn" : ok ? "ok" : "bad"}>
        {pending ? "Pending data" : ok ? "Ready" : "Unavailable"}
      </Badge>
    </li>
  );
}

export function Dashboard() {
  const { health, vocabulary, loading, error } = useSystem();
  const [recent, setRecent] = useState<HistoryItem[]>([]);
  const [recentError, setRecentError] = useState<string | null>(null);
  const [recentLoading, setRecentLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    api
      .history(5, 0)
      .then((response) => {
        if (!cancelled) {
          setRecent(response.items);
          setRecentError(null);
        }
      })
      .catch((err) => {
        if (!cancelled) setRecentError(errorMessage(err));
      })
      .finally(() => {
        if (!cancelled) setRecentLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const labels = vocabulary?.recognizer.labels.length ?? 0;
  const samples = vocabulary?.samples ?? 0;
  const availableClips = health?.components.library.available ?? 0;
  const phrases = health?.components.library.phrases ?? 0;
  const voices = health?.components.speech_synthesis.voices ?? 0;

  return (
    <div className="stack">
      <section className="hero">
        <div className="hero__content">
          <Badge tone="accent" dot>
            Bidirectional communication prototype
          </Badge>
          <h2>
            Sign. Speak.
            <br />
            Understand each other.
          </h2>
          <p>
            ISL Bridge turns a continuous Indian Sign Language demonstration into text and
            speech, and turns speech or typed text into verified ISL clips. All frame
            processing happens on this machine; nothing is recorded by default.
          </p>
          <div className="hero__actions">
            <Link className="btn btn-primary" to="/live">
              <Hand size={17} aria-hidden="true" />
              Start live recognition
            </Link>
            <Link className="btn btn-secondary" to="/speech-to-sign">
              <Mic size={17} aria-hidden="true" />
              Speech to sign
            </Link>
          </div>
        </div>
        <div className="hero__panel" aria-label="Communication directions">
          <div className="hero__flow">
            <span className="hero__flow-icon">
              <Hand size={20} aria-hidden="true" />
            </span>
            <div>
              <small>Sign → text → speech</small>
              <strong>Continuous recognition</strong>
            </div>
            <ArrowRight size={16} aria-hidden="true" />
          </div>
          <div className="hero__flow">
            <span className="hero__flow-icon">
              <Mic size={20} aria-hidden="true" />
            </span>
            <div>
              <small>Speech or text → sign</small>
              <strong>Verified ISL library</strong>
            </div>
            <ArrowRight size={16} aria-hidden="true" />
          </div>
          <div className="hero__flow">
            <span className="hero__flow-icon">
              <Volume2 size={20} aria-hidden="true" />
            </span>
            <div>
              <small>Text → speech</small>
              <strong>On-device voices</strong>
            </div>
            <ArrowRight size={16} aria-hidden="true" />
          </div>
          <p className="hero__panel-note">
            <ShieldCheck size={15} aria-hidden="true" />
            Frames are processed in memory and never stored.
          </p>
        </div>
      </section>

      <div className="grid grid-4">
        <Stat
          label="Enrolled signs"
          value={loading && !vocabulary ? "—" : labels}
          hint={labels ? "Labels in the template vocabulary" : "Enrol a sign to start"}
          icon={Hand}
          tone={labels ? "accent" : "warn"}
        />
        <Stat
          label="Training samples"
          value={loading && !vocabulary ? "—" : samples}
          hint="Recorded sign demonstrations"
          icon={Database}
        />
        <Stat
          label="Verified ISL clips"
          value={loading && !health ? "—" : `${availableClips} / ${phrases}`}
          hint="Only verified clips are shown"
          icon={BookOpen}
          tone={availableClips ? "ok" : "warn"}
        />
        <Stat
          label="System voices"
          value={loading && !health ? "—" : voices}
          hint="pyttsx3 / SAPI5 on this machine"
          icon={Volume2}
        />
      </div>

      {error ? (
        <Note tone="bad" title="Backend not reachable">
          {error}. Start the API with <code>.venv\Scripts\python.exe -m uvicorn backend.main:app</code>{" "}
          and refresh.
        </Note>
      ) : null}

      <div className="grid grid-2">
        <Card>
          <SectionHeader
            title="System readiness"
            subtitle="What is usable right now, based on live backend checks."
            icon={Activity}
            action={<Badge tone={health ? "ok" : "bad"}>{health ? "Live" : "No data"}</Badge>}
          />
          {health ? (
            <ul className="readiness-list">
              <ReadinessRow
                ok={health.components.mediapipe_model.ok}
                title="MediaPipe landmark model"
                detail={
                  health.components.mediapipe_model.ok
                    ? `Holistic Landmarker · MediaPipe ${String(
                        health.components.mediapipe_model.version ?? "",
                      )}`
                    : "Model file missing — run scripts/download_models.py"
                }
              />
              <ReadinessRow
                ok={labels > 0}
                title="Continuous recognizer"
                detail={
                  labels > 0
                    ? `${labels} label${labels === 1 ? "" : "s"} · ${samples} sample${
                        samples === 1 ? "" : "s"
                      } · DTW template baseline`
                    : "No signs enrolled yet — recognition will honestly report no match"
                }
                pending={labels === 0}
              />
              <ReadinessRow
                ok={health.components.speech_synthesis.ok}
                title="Text-to-speech engine"
                detail={
                  health.components.speech_synthesis.ok
                    ? `${voices} system voice${voices === 1 ? "" : "s"} available`
                    : "No system voices found — browser speech may still work"
                }
              />
              <ReadinessRow
                ok={health.components.database.samples >= 0}
                title="Local SQLite store"
                detail={`${health.components.database.history} history item${
                  health.components.database.history === 1 ? "" : "s"
                } · ${health.components.database.signers} signer${
                  health.components.database.signers === 1 ? "" : "s"
                }`}
              />
              <ReadinessRow
                ok={availableClips > 0}
                title="ISL phrase library"
                detail={
                  availableClips > 0
                    ? `${availableClips} verified clip${availableClips === 1 ? "" : "s"} ready`
                    : "No verified ISL clips yet — phrases are reported as unsupported"
                }
                pending={availableClips === 0}
              />
            </ul>
          ) : (
            <div className="center-pad">
              {loading ? <Spinner label="Checking system…" /> : <span className="muted">No status.</span>}
            </div>
          )}
        </Card>

        <Card>
          <SectionHeader
            title="Prototype scope"
            subtitle="What this build does — and what it deliberately does not claim."
            icon={ShieldCheck}
          />
          <ul className="scope-list">
            <li>
              <CheckCircle2 size={17} className="text-ok" aria-hidden="true" />
              <span>
                <strong>Genuine continuous segmentation.</strong> Motion energy splits a signing
                stream into candidate signs; each segment is matched with banded DTW.
              </span>
            </li>
            <li>
              <CheckCircle2 size={17} className="text-ok" aria-hidden="true" />
              <span>
                <strong>Low-light enhancement.</strong> Adaptive gamma, CLAHE and bilateral
                denoising run before landmarks, with before/after statistics.
              </span>
            </li>
            <li>
              <CheckCircle2 size={17} className="text-ok" aria-hidden="true" />
              <span>
                <strong>Local, editable history.</strong> Only transcript text is stored, in a
                local SQLite database you can clear.
              </span>
            </li>
            <li>
              <XCircle size={17} className="text-warn" aria-hidden="true" />
              <span>
                <strong>Not a full ISL translator.</strong> The vocabulary is the set of signs
                your team enrols. Word order is not ISL grammar.
              </span>
            </li>
            <li>
              <XCircle size={17} className="text-warn" aria-hidden="true" />
              <span>
                <strong>No fabricated accuracy.</strong> Match scores are similarity values, not
                calibrated probabilities. Held-out signer evaluation is pending real data.
              </span>
            </li>
          </ul>
          <div className="scope-footer">
            <Badge tone="warn">Limited vocabulary</Badge>
            <Badge tone="warn">Scores not calibrated</Badge>
            <Badge tone={labels ? "ok" : "warn"}>
              {labels ? `${labels} sign${labels === 1 ? "" : "s"} enrolled` : "Enrolment needed"}
            </Badge>
          </div>
        </Card>
      </div>

      <div className="grid grid-2">
        <Card>
          <SectionHeader
            title="Recent transcripts"
            subtitle="Saved locally by you. Nothing is recorded automatically."
            icon={HistoryIcon}
            action={
              <Link className="btn btn-ghost btn-sm" to="/history">
                View all
                <ArrowRight size={14} aria-hidden="true" />
              </Link>
            }
          />
          {recentLoading ? (
            <div className="center-pad">
              <Spinner label="Loading history…" />
            </div>
          ) : recentError ? (
            <Note tone="bad" title="Could not load history">
              {recentError}
            </Note>
          ) : recent.length === 0 ? (
            <EmptyState
              icon={HistoryIcon}
              title="No saved transcripts yet"
              action={
                <Link className="btn btn-secondary btn-sm" to="/live">
                  Open live recognition
                </Link>
              }
            >
              Commit a sentence during a live session to store it here.
            </EmptyState>
          ) : (
            <ul className="transcript-list">
              {recent.map((item) => (
                <li key={item.id}>
                  <div className="transcript-list__text">{item.text}</div>
                  <div className="transcript-list__meta">
                    <span>{formatTime(item.created_at)}</span>
                    <Badge tone={item.status === "recognized" ? "accent" : "neutral"}>
                      {item.status}
                    </Badge>
                    <span className="mono">{item.source}</span>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card>
          <SectionHeader
            title="How the pipeline works"
            subtitle="Every stage is implemented in this repository."
            icon={Languages}
          />
          <ol className="pipeline">
            <li>
              <span className="pipeline__step">01</span>
              <div>
                <strong>Enhance the frame</strong>
                <small>
                  Gamma correction, CLAHE on the LAB lightness channel, and bilateral denoise
                  adapt to measured brightness.
                </small>
              </div>
              <ScanFace size={18} aria-hidden="true" />
            </li>
            <li>
              <span className="pipeline__step">02</span>
              <div>
                <strong>Extract 165-D features</strong>
                <small>
                  Pose and both hands, shoulder-normalised so camera distance and position
                  matter less.
                </small>
              </div>
              <Hand size={18} aria-hidden="true" />
            </li>
            <li>
              <span className="pipeline__step">03</span>
              <div>
                <strong>Segment and recognise</strong>
                <small>
                  Motion energy detects sign boundaries; banded DTW compares each segment with
                  enrolled templates.
                </small>
              </div>
              <Activity size={18} aria-hidden="true" />
            </li>
            <li>
              <span className="pipeline__step">04</span>
              <div>
                <strong>Speak or show</strong>
                <small>
                  Accepted glosses become a sentence for speech, or speech becomes a verified
                  ISL clip.
                </small>
              </div>
              <Volume2 size={18} aria-hidden="true" />
            </li>
          </ol>
          <div className="scope-footer">
            <Link className="btn btn-ghost btn-sm" to="/performance">
              <Activity size={14} aria-hidden="true" />
              See measured results
            </Link>
            <Link className="btn btn-ghost btn-sm" to="/about">
              <BookOpen size={14} aria-hidden="true" />
              Read methodology
            </Link>
          </div>
        </Card>
      </div>
    </div>
  );
}
