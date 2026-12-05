import {
  AlertTriangle,
  ArrowRight,
  BookOpen,
  CheckCircle2,
  ExternalLink,
  FileVideo,
  Languages,
  Loader2,
  Mic,
  MicOff,
  Play,
  Search,
  ShieldCheck,
  Trash2,
  Upload,
  Youtube,
} from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { Badge, Card, EmptyState, LivenessDot, Note, SectionHeader, Spinner } from "../components/ui";
import { useSpeechRecognition } from "../hooks/useSpeechRecognition";
import { api, errorMessage, mediaUrl } from "../lib/api";
import type { LibraryResponse, MatchResponse, Phrase } from "../lib/types";

export function SpeechToSign() {
  const [library, setLibrary] = useState<LibraryResponse | null>(null);
  const [libraryError, setLibraryError] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [match, setMatch] = useState<MatchResponse | null>(null);
  const [matching, setMatching] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [verified, setVerified] = useState(false);
  const [source, setSource] = useState("");
  const [uploading, setUploading] = useState(false);
  const [uploadMessage, setUploadMessage] = useState<string | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [ytUrl, setYtUrl] = useState("");
  const [ytSaving, setYtSaving] = useState(false);
  // Explicit human confirmation + in-flight guard for verifying an attached
  // YouTube clip (PATCH /api/library/{id}). Reset when the phrase changes so a
  // stale confirmation can never verify a different phrase.
  const [ytVerifiedChecked, setYtVerifiedChecked] = useState(false);
  const [verifying, setVerifying] = useState(false);
  const fileRef = useRef<HTMLInputElement | null>(null);

  const [language, setLanguage] = useState("en-IN");

  const loadLibrary = useCallback(async () => {
    try {
      const response = await api.library();
      setLibrary(response);
      setLibraryError(null);
    } catch (err) {
      setLibraryError(errorMessage(err));
    }
  }, []);

  useEffect(() => {
    void loadLibrary();
  }, [loadLibrary]);

  useEffect(() => {
    if (!library) return;
    setSelectedId((current) => {
      if (current && library.phrases.some((phrase) => phrase.id === current)) return current;
      return library.phrases[0]?.id ?? null;
    });
  }, [library]);

  // Never carry a YouTube-verification confirmation across phrases.
  useEffect(() => {
    setYtVerifiedChecked(false);
  }, [selectedId]);

  const runMatch = useCallback(async (raw: string) => {
    const text = raw.trim();
    if (!text) return;
    setQuery(text);
    setMatching(true);
    setError(null);
    try {
      const response = await api.matchPhrase(text);
      setMatch(response);
      if (response.phrase) setSelectedId(response.phrase.id);
    } catch (err) {
      setError(errorMessage(err));
      setMatch(null);
    } finally {
      setMatching(false);
    }
  }, []);

  const speech = useSpeechRecognition({
    lang: language,
    onFinal: (text) => {
      void runMatch(text);
    },
  });

  const selected: Phrase | null =
    (selectedId ? library?.phrases.find((phrase) => phrase.id === selectedId) : null) ??
    match?.phrase ??
    null;

  const toggleMicrophone = () => {
    if (speech.listening) {
      speech.stop();
      return;
    }
    speech.reset();
    speech.start();
  };

  const uploadClip = async () => {
    if (!selectedId) {
      setUploadError("Select a phrase first.");
      return;
    }
    if (!uploadFile) {
      setUploadError("Choose an MP4, WebM, MOV or M4V clip.");
      return;
    }
    setUploading(true);
    setUploadError(null);
    setUploadMessage(null);
    try {
      await api.uploadLibraryVideo(selectedId, uploadFile, verified, source);
      setUploadMessage(
        verified
          ? "Clip saved and marked verified. It is now available for speech-to-sign."
          : "Clip saved but left unverified. It will not be shown as ISL until verified.",
      );
      setUploadFile(null);
      setVerified(false);
      if (fileRef.current) fileRef.current.value = "";
      await loadLibrary();
    } catch (err) {
      setUploadError(errorMessage(err));
    } finally {
      setUploading(false);
    }
  };

  const deleteClip = async () => {
    if (!selectedId) return;
    if (!window.confirm("Remove this clip from the library? This cannot be undone.")) return;
    setUploading(true);
    setUploadError(null);
    setUploadMessage(null);
    try {
      await api.deleteLibraryVideo(selectedId);
      setUploadMessage("Clip removed. The phrase is now reported as unsupported.");
      await loadLibrary();
    } catch (err) {
      setUploadError(errorMessage(err));
    } finally {
      setUploading(false);
    }
  };

  //Saving a YouTube URL never sets verified=True. The phrase stays "unverified"
  // until the team ticks the human-verification checkbox against a certified
  // ISL reference; the clip is therefore unavailable until then.
  const saveYoutubeUrl = async () => {
    if (!selectedId) {
      setUploadError("Select a phrase first.");
      return;
    }
    const url = ytUrl.trim();
    if (!url) {
      setUploadError("Paste the YouTube share or watch URL for the clip.");
      return;
    }
    setYtSaving(true);
    setUploadError(null);
    setUploadMessage(null);
    try {
      await api.saveYoutubeClip(selectedId, url, source);
      setUploadMessage(
        "YouTube clip attached. Verification pending — it is an external embedded video and will not be shown as sign until the team marks it verified.",
      );
      setYtUrl("");
      await loadLibrary();
    } catch (err) {
      setUploadError(errorMessage(err));
    } finally {
      setYtSaving(false);
    }
  };

  // Explicit verification of an attached YouTube clip: a confirmation
  // checkbox plus a deliberate button press, then PATCH verified=true via the
  // existing updatePhrase endpoint. No local upload involved; nothing is sent
  // until the button is pressed. On failure nothing is changed client-side.
  const verifyYoutubeClip = async () => {
    if (!selectedId) {
      setUploadError("Select a phrase first.");
      return;
    }
    if (!ytVerifiedChecked) {
      setUploadError(
        "Tick the confirmation checkbox after checking this clip against a certified ISL reference.",
      );
      return;
    }
    if (
      !window.confirm(
        "Mark this YouTube clip as verified ISL for this phrase? Only confirm after comparing it with a certified ISL reference (e.g. ISLRTC).",
      )
    ) {
      return;
    }
    setVerifying(true);
    setUploadError(null);
    setUploadMessage(null);
    try {
      await api.updatePhrase(selectedId, { verified: true });
      setUploadMessage(
        "YouTube clip marked verified by the team for this phrase. The clip is now shown as available.",
      );
      setYtVerifiedChecked(false);
      await loadLibrary();
    } catch (err) {
      setUploadError(errorMessage(err));
    } finally {
      setVerifying(false);
    }
  };

  return (
    <div className="stack">
      <Note tone="warn" title="Verified clips only">
        The phrase library starts empty. A phrase is shown as sign only when your team uploads a
        clip and explicitly marks it verified against a certified ISL demonstration. ASL footage or
        generated gestures are never substituted.
      </Note>

      <div className="grid grid-2 grid--wide-left">
        <Card>
          <SectionHeader
            title="Speak or type a phrase"
            subtitle="Browser speech recognition (with a text fallback) is matched against the local phrase library."
            icon={Mic}
            action={
              <select
                className="select-inline"
                value={language}
                onChange={(event) => setLanguage(event.target.value)}
                disabled={speech.listening}
                aria-label="Speech recognition language"
              >
                <option value="en-IN">English (India)</option>
                <option value="en-US">English (US)</option>
                <option value="en-GB">English (UK)</option>
              </select>
            }
          />

          <div className="mic-panel">
            <button
              type="button"
              className={`mic-button${speech.listening ? " is-listening" : ""}`}
              onClick={toggleMicrophone}
              disabled={!speech.supported}
              aria-pressed={speech.listening}
              aria-label={speech.listening ? "Stop listening" : "Start listening"}
            >
              {speech.listening ? <MicOff size={26} /> : <Mic size={26} />}
            </button>
            <div>
              <LivenessDot
                active={speech.listening}
                label={speech.listening ? "Microphone active" : "Microphone idle"}
              />
              <p className="muted small">
                {speech.supported
                  ? "Tap the microphone, then speak clearly. Final phrases are matched automatically."
                  : "This browser does not expose speech recognition. Use the text input below."}
              </p>
            </div>
          </div>

          {speech.error ? <Note tone="warn">{speech.error}</Note> : null}

          <div className="heard">
            <span className="muted small">Heard</span>
            <p>
              {speech.transcript || "—"}
              {speech.interim ? <span className="heard__interim"> {speech.interim}</span> : null}
            </p>
            {speech.transcript || speech.interim ? (
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                onClick={() => {
                  speech.reset();
                  setMatch(null);
                }}
              >
                Reset utterance
              </button>
            ) : null}
          </div>

          <form
            className="search-row"
            onSubmit={(event) => {
              event.preventDefault();
              void runMatch(query);
            }}
          >
            <label className="field field--grow">
              <span>Text fallback</span>
              <input
                type="text"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="e.g. Thank you"
                maxLength={500}
              />
            </label>
            <button type="submit" className="btn btn-primary" disabled={matching || !query.trim()}>
              {matching ? <Loader2 size={15} className="spin" aria-hidden="true" /> : <Search size={15} aria-hidden="true" />}
              Match phrase
            </button>
          </form>

          {error ? (
            <Note tone="bad" title="Matching failed">
              {error}
            </Note>
          ) : null}

          {match ? (
            <div className="match-result">
              <div className="tag-row">
                <Badge tone={match.matched ? "accent" : "warn"}>
                  {match.matched ? "Library match" : "No library match"}
                </Badge>
                {typeof match.score === "number" ? (
                  <Badge tone="neutral">score {match.score.toFixed(3)}</Badge>
                ) : null}
                {match.partial ? <Badge tone="warn">template phrase</Badge> : null}
              </div>
              <p className="muted small">{match.reason}</p>
              {match.matched && match.phrase ? (
                <p className="analysis-text">{match.phrase.text}</p>
              ) : null}
              {match.suggestions && match.suggestions.length ? (
                <div className="suggestion-row">
                  <span className="muted small">Closest phrases:</span>
                  {match.suggestions.map((suggestion) => (
                    <button
                      key={suggestion.id}
                      type="button"
                      className="chip-button"
                      onClick={() => {
                        setSelectedId(suggestion.id);
                        void runMatch(suggestion.text);
                      }}
                    >
                      {suggestion.text}
                      <ArrowRight size={12} aria-hidden="true" />
                    </button>
                  ))}
                </div>
              ) : null}
            </div>
          ) : null}

          <Note tone="info" title="Speech recognition privacy">
            Chrome and Edge may send microphone audio to their vendor's speech service. The phrase
            matching, video playback and text fallback all run locally. For fully offline use, type
            the phrase instead.
          </Note>
        </Card>

        <Card>
          <SectionHeader
            title="ISL clip"
            subtitle={
              selected ? `Gloss: ${selected.isl_gloss}` : "Select a phrase to inspect its clip."
            }
            icon={Play}
            action={
              selected ? (
                <Badge tone={selected.available ? "ok" : "warn"}>
                  {selected.available ? "Verified & available" : "Clip needed"}
                </Badge>
              ) : undefined
            }
          />

          {selected ? (
            <div className="stack-sm">
              {selected.available && selected.video_url ? (
                <div className="phrase-video">
                  <video
                    src={mediaUrl(selected.video_url)}
                    controls
                    playsInline
                    preload="metadata"
                    aria-label={`ISL clip for ${selected.text}`}
                  />
                </div>
              ) : selected.available && selected.video_kind === "youtube" && selected.embed_url ? (
                <div>
                  <div className="phrase-video phrase-video--embed">
                    <iframe
                      src={selected.embed_url}
                      title={`External YouTube clip for ${selected.text}`}
                      allow="encrypted-media; picture-in-picture"
                      allowFullScreen
                      loading="lazy"
                      referrerPolicy="strict-origin-when-cross-origin"
                    />
                  </div>
                  <p className="muted small">
                    <Youtube size={13} aria-hidden="true" /> External embedded video
                    (YouTube). It is streamed in place and is not hosted or
                    downloaded by this application.
                  </p>
                </div>
              ) : (
                <div className="phrase-video phrase-video--empty">
                  <FileVideo size={34} aria-hidden="true" />
                  <h3>
                    {selected.verified
                      ? "No verified ISL clip yet"
                      : selected.video_exists || selected.youtube_id
                        ? "Clip attached — verification pending"
                        : "No verified ISL clip yet"}
                  </h3>
                  <p>
                    This phrase exists in the library, but showing a placeholder or an ASL clip
                    would misrepresent ISL.{" "}
                    {selected.verified
                      ? "Upload a verified demonstration below."
                      : "The clip is not shown as sign until the team verifies it against a certified ISL reference."}
                  </p>
                </div>
              )}

              <div>
                <h3 className="phrase-title">{selected.text}</h3>
                <p className="muted small">{selected.description}</p>
              </div>

              <dl className="detail-list">
                <div>
                  <dt>ISL gloss</dt>
                  <dd className="mono">{selected.isl_gloss}</dd>
                </div>
                <div>
                  <dt>Verified</dt>
                  <dd>
                    {selected.verified
                      ? "Yes, by the project team"
                      : "Verification pending"}
                  </dd>
                </div>
                <div>
                  <dt>Clip</dt>
                  <dd>
                    {selected.video_kind === "local"
                      ? "Local file"
                      : selected.video_kind === "youtube"
                        ? "External embedded video (YouTube)"
                        : "None"}
                  </dd>
                </div>
                <div>
                  <dt>Source</dt>
                  <dd>{selected.source || "—"}</dd>
                </div>
                <div>
                  <dt>Updated</dt>
                  <dd>{selected.updated_at ? new Date(selected.updated_at).toLocaleString() : "—"}</dd>
                </div>
              </dl>

              {selected.reference_url ? (
                <a
                  className="text-link"
                  href={selected.reference_url}
                  target="_blank"
                  rel="noreferrer"
                >
                  Reference: ISLRTC
                  <ExternalLink size={13} aria-hidden="true" />
                </a>
              ) : null}

              {match?.matched && match.phrase?.id === selected.id ? (
                <Note tone={selected.available ? "ok" : "warn"}>
                  {selected.available
                    ? "Match succeeded and a verified clip is available."
                    : "Match succeeded, but no verified clip is available. This is reported honestly rather than filled with unrelated footage."}
                </Note>
              ) : null}
            </div>
          ) : (
            <EmptyState icon={BookOpen} title="Choose a phrase">
              Matched phrases and library entries appear here.
            </EmptyState>
          )}
        </Card>
      </div>

      <Card>
        <SectionHeader
          title="Phrase library"
          subtitle={
            library
              ? `${library.available} of ${library.count} phrases have a verified clip.`
              : "Loading the local phrase library."
          }
          icon={Languages}
          action={
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => void loadLibrary()}>
              Refresh
            </button>
          }
        />

        {libraryError ? (
          <Note tone="bad" title="Library unavailable">{libraryError}</Note>
        ) : !library ? (
          <div className="center-pad">
            <Spinner label="Loading phrase library…" />
          </div>
        ) : library.count === 0 ? (
          <EmptyState icon={BookOpen} title="The library is empty" />
        ) : (
          <ul className="phrase-grid">
            {library.phrases.map((phrase) => (
              <li key={phrase.id}>
                <button
                  type="button"
                  className={`phrase-card${phrase.id === selectedId ? " is-selected" : ""}`}
                  onClick={() => setSelectedId(phrase.id)}
                >
                  <span className="phrase-card__top">
                    <span className="phrase-card__text">{phrase.text}</span>
                    <Badge tone={phrase.available ? "ok" : "warn"}>
                      {phrase.available ? "ISL ready" : "No clip"}
                    </Badge>
                  </span>
                  <span className="phrase-card__gloss mono">{phrase.isl_gloss}</span>
                  <span className="phrase-card__meta">
                    {phrase.verified ? (
                      <CheckCircle2 size={13} aria-hidden="true" />
                    ) : (
                      <AlertTriangle size={13} aria-hidden="true" />
                    )}
                    {phrase.verified ? "verified" : "unverified"}
                    {phrase.video_kind === "youtube" ? " · YouTube" : ""}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}

        <p className="muted small card-footer-note">
          <ShieldCheck size={14} aria-hidden="true" />
          {library?.note ?? "Only verified clips are presented as ISL."}
        </p>
      </Card>

      <details className="disclosure">
        <summary>
          <Upload size={16} aria-hidden="true" />
          Manage clips (project team)
        </summary>
        <div className="disclosure__body">
          <Note tone="info" title="Verification is a human responsibility">
            Upload only ISL demonstrations recorded by or with permission from the project team, and
            mark a clip verified only after checking the sign against a certified ISL source. The
            application cannot verify ISL correctness automatically.
          </Note>

          <div className="form-grid form-grid--2">
            <label className="field">
              <span>Phrase</span>
              <select
                value={selectedId ?? ""}
                onChange={(event) => setSelectedId(event.target.value || null)}
              >
                {library?.phrases.map((phrase) => (
                  <option key={phrase.id} value={phrase.id}>
                    {phrase.text}{" "}
                    {phrase.video_exists
                      ? "(clip present)"
                      : phrase.video_kind === "youtube"
                        ? "(YouTube clip)"
                        : "(no clip)"}
                  </option>
                ))}
              </select>
            </label>
            <label className="field">
              <span>Clip file (MP4, WebM, MOV, M4V)</span>
              <input
                ref={fileRef}
                type="file"
                accept="video/mp4,video/webm,video/quicktime,video/x-m4v"
                onChange={(event) => setUploadFile(event.target.files?.[0] ?? null)}
              />
            </label>
            <label className="field">
              <span>Source / attribution</span>
              <input
                type="text"
                value={source}
                onChange={(event) => setSource(event.target.value)}
                placeholder="e.g. Recorded by team, 2026"
                maxLength={500}
              />
            </label>
            <label className="checkbox-field">
              <input
                type="checkbox"
                checked={verified}
                onChange={(event) => setVerified(event.target.checked)}
              />
              <span>I have verified this clip against a certified ISL demonstration.</span>
            </label>
          </div>

          <div className="btn-row">
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => void uploadClip()}
              disabled={uploading || !selectedId || !uploadFile}
            >
              {uploading ? <Loader2 size={15} className="spin" aria-hidden="true" /> : <Upload size={15} aria-hidden="true" />}
              Upload clip
            </button>
            {selected?.video_exists || selected?.video_kind === "youtube" ? (
              <button type="button" className="btn btn-danger" onClick={() => void deleteClip()} disabled={uploading || ytSaving}>
                <Trash2 size={15} aria-hidden="true" />
                Remove existing clip
              </button>
            ) : null}
          </div>

          <Note tone="warn" title="YouTube clips stay external">
            YouTube clips are embedded with the official player (youtube-nocookie);
            they are never downloaded or re-hosted here. Attaching a URL does not
            verify it — the human-verification checkbox in the upload row applies to
            the local upload only; use the dedicated "Verify the attached YouTube
            clip" control below for YouTube clips. Either way a clip (local or
            YouTube) is shown as sign only after the team marks it verified against
            a certified ISL reference.
          </Note>

          <div className="form-grid form-grid--2">
            <label className="field">
              <span>YouTube clip URL (youtu.be / watch / shorts)</span>
              <input
                type="text"
                value={ytUrl}
                onChange={(event) => setYtUrl(event.target.value)}
                placeholder="https://youtu.be/VIDEO_ID"
                maxLength={500}
                autoComplete="off"
              />
            </label>
          </div>

          <div className="btn-row">
            <button
              type="button"
              className="btn btn-ghost"
              onClick={() => void saveYoutubeUrl()}
              disabled={ytSaving || uploading || !selectedId || !ytUrl.trim()}
            >
              {ytSaving ? <Loader2 size={15} className="spin" aria-hidden="true" /> : <Youtube size={15} aria-hidden="true" />}
              Attach YouTube clip
            </button>
          </div>

          {selected?.youtube_id ? (
            selected?.verified ? (
              <Note tone="ok" title="YouTube clip verified and available">
                The team has marked this clip verified against a certified ISL
                demonstration, so it is shown as sign for this phrase.
              </Note>
            ) : (
              <div className="stack-sm">
                <Note tone="info" title="Verify the attached YouTube clip">
                  Compare this clip with a certified ISL reference (for example the
                  ISLRTC reference listed on the phrase). The URL and attribution stay
                  unchanged; nothing is sent to the server until you press the button.
                </Note>
                <label className="checkbox-field">
                  <input
                    type="checkbox"
                    checked={ytVerifiedChecked}
                    onChange={(event) => setYtVerifiedChecked(event.target.checked)}
                  />
                  <span>
                    Verify YouTube clip — I have checked this clip against the official
                    ISLRTC reference demonstration.
                  </span>
                </label>
                <div className="btn-row">
                  <button
                    type="button"
                    className="btn btn-primary"
                    onClick={() => void verifyYoutubeClip()}
                    disabled={
                      verifying || !ytVerifiedChecked || uploading || ytSaving
                    }
                  >
                    {verifying ? <Loader2 size={15} className="spin" aria-hidden="true" /> : <ShieldCheck size={15} aria-hidden="true" />}
                    Mark YouTube clip verified
                  </button>
                </div>
              </div>
            )
          ) : null}

          {uploadMessage ? <Note tone="ok">{uploadMessage}</Note> : null}
          {uploadError ? <Note tone="bad">{uploadError}</Note> : null}
        </div>
      </details>
    </div>
  );
}
