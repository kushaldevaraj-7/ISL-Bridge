import {
  AudioLines,
  Download,
  Info,
  Languages,
  Loader2,
  Play,
  ShieldCheck,
  Sparkles,
  Square,
  Volume2,
  VolumeX,
} from "lucide-react";
import { useEffect, useState } from "react";
import { Badge, Card, EmptyState, Note, Progress, SectionHeader, Spinner } from "../components/ui";
import { useTTS } from "../hooks/useTTS";
import { api, errorMessage, mediaUrl } from "../lib/api";
import type { TTSResult, Voice } from "../lib/types";

const PRESETS = [
  "Hello, how are you?",
  "Thank you for your help.",
  "I am learning Indian Sign Language.",
  "Please speak slowly.",
  "Welcome to ISL Bridge.",
];

export function TextToSpeech() {
  const tts = useTTS();
  const [text, setText] = useState("Hello, how are you?");
  const [voices, setVoices] = useState<Voice[]>([]);
  const [voicesNote, setVoicesNote] = useState("");
  const [voiceId, setVoiceId] = useState<string | null>(null);
  const [rate, setRate] = useState(170);
  const [loadingVoices, setLoadingVoices] = useState(true);
  const [voicesError, setVoicesError] = useState<string | null>(null);
  const [synthesizing, setSynthesizing] = useState(false);
  const [result, setResult] = useState<TTSResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    api
      .ttsVoices()
      .then((response) => {
        if (cancelled) return;
        setVoices(response.voices);
        setVoicesNote(response.note);
        setVoiceId((current) => {
          if (current) return current;
          return response.voices.find((voice) => voice.selected)?.id ?? response.voices[0]?.id ?? null;
        });
        setVoicesError(null);
      })
      .catch((err) => {
        if (!cancelled) setVoicesError(errorMessage(err));
      })
      .finally(() => {
        if (!cancelled) setLoadingVoices(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const synthesize = async () => {
    const clean = text.trim();
    if (!clean) {
      setError("Enter some text to synthesize.");
      return;
    }
    setSynthesizing(true);
    setError(null);
    try {
      const response = await api.synthesize(clean, voiceId, rate);
      setResult(response);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSynthesizing(false);
    }
  };

  const selectedVoice = voices.find((voice) => voice.id === voiceId) ?? null;
  const hasIndianEnglish = voices.some((voice) =>
    voice.languages.some((language) => language.toLowerCase().includes("en-in")),
  );
  const characterCount = text.length;
  const browserRate = Math.min(2, Math.max(0.5, rate / 170));

  return (
    <div className="stack">
      {!hasIndianEnglish && !loadingVoices && voices.length > 0 ? (
        <Note tone="warn" title="No Indian English system voice is installed">
          The installed SAPI5 voices are {voices.map((voice) => voice.languages.join("/") || "unknown").join(", ")}.
          Text is spoken with an available English voice; pronunciation of Indian names and
          places is therefore approximate. Browser voices may offer additional options.
        </Note>
      ) : null}

      <div className="grid grid-2 grid--wide-left">
        <Card>
          <SectionHeader
            title="Compose speech"
            subtitle="Uses the operating system speech engine through pyttsx3/SAPI5. Text never leaves this machine."
            icon={Volume2}
            action={
              <Badge tone={voices.length ? "ok" : "warn"}>
                {loadingVoices ? "Checking voices…" : `${voices.length} system voice(s)`}
              </Badge>
            }
          />

          <label className="field">
            <span>Text</span>
            <textarea
              value={text}
              onChange={(event) => setText(event.target.value.slice(0, 500))}
              rows={6}
              maxLength={500}
              placeholder="Type what you want to say…"
            />
          </label>
          <div className="textarea-meta">
            <span className="muted small">Maximum 500 characters</span>
            <span className={`mono small${characterCount > 470 ? " text-warn" : ""}`}>
              {characterCount} / 500
            </span>
          </div>
          <Progress value={characterCount / 500} tone={characterCount > 470 ? "warn" : "accent"} />

          <div className="preset-row" aria-label="Example phrases">
            {PRESETS.map((preset) => (
              <button
                key={preset}
                type="button"
                className="chip-button"
                onClick={() => setText(preset)}
              >
                <Sparkles size={12} aria-hidden="true" />
                {preset}
              </button>
            ))}
          </div>

          <div className="form-grid form-grid--2">
            <label className="field">
              <span>System voice</span>
              <select
                value={voiceId ?? ""}
                onChange={(event) => setVoiceId(event.target.value || null)}
                disabled={loadingVoices || !voices.length}
              >
                {!voices.length ? <option value="">No system voices</option> : null}
                {voices.map((voice) => (
                  <option key={voice.id} value={voice.id}>
                    {voice.name} · {voice.languages.join(", ") || "unknown"}
                  </option>
                ))}
              </select>
            </label>
            <label className="field">
              <span>Speaking rate: {rate} words/min</span>
              <input
                type="range"
                min={80}
                max={320}
                step={5}
                value={rate}
                onChange={(event) => setRate(Number(event.target.value))}
              />
            </label>
          </div>

          <div className="btn-row">
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => void synthesize()}
              disabled={synthesizing || !text.trim()}
            >
              {synthesizing ? <Loader2 size={16} className="spin" aria-hidden="true" /> : <Volume2 size={16} aria-hidden="true" />}
              {synthesizing ? "Synthesizing…" : "Synthesize speech"}
            </button>
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => tts.speak(text, { rate: browserRate })}
              disabled={!text.trim() || !tts.supported}
            >
              {tts.speaking ? <AudioLines size={16} aria-hidden="true" /> : <Play size={16} aria-hidden="true" />}
              {tts.speaking ? "Speaking…" : "Speak in browser"}
            </button>
            <button
              type="button"
              className="btn btn-ghost"
              onClick={() => {
                tts.stop();
                setResult(null);
              }}
              disabled={!tts.speaking && !result}
            >
              <Square size={14} aria-hidden="true" />
              Stop / clear
            </button>
          </div>

          {error ? <Note tone="bad" title="Synthesis failed">{error}</Note> : null}
          {tts.error ? <Note tone="warn">{tts.error}</Note> : null}
          {voicesError ? <Note tone="warn" title="Could not enumerate voices">{voicesError}</Note> : null}
          {!tts.supported ? (
            <p className="muted small">
              Browser speech is unavailable; the server-side engine above still works.
            </p>
          ) : null}
        </Card>

        <Card>
          <SectionHeader
            title="Audio output"
            subtitle="The WAV file is cached locally by a hash of text, voice and rate."
            icon={AudioLines}
            action={result ? <Badge tone={result.cached ? "neutral" : "accent"}>{result.cached ? "Cached" : "New"}</Badge> : undefined}
          />

          {result ? (
            <div className="stack-sm">
              <audio
                key={result.filename}
                className="audio-player"
                controls
                preload="metadata"
                src={mediaUrl(result.audio_url)}
              />
              <dl className="detail-list">
                <div>
                  <dt>Duration</dt>
                  <dd className="mono">{result.duration_s.toFixed(2)} s</dd>
                </div>
                <div>
                  <dt>Sample rate</dt>
                  <dd className="mono">{result.sample_rate.toLocaleString()} Hz</dd>
                </div>
                <div>
                  <dt>Rate</dt>
                  <dd className="mono">{result.rate} words/min</dd>
                </div>
                <div>
                  <dt>Voice</dt>
                  <dd>
                    {voices.find((voice) => voice.id === result.voice)?.name ??
                      result.voice ??
                      "System default"}
                  </dd>
                </div>
              </dl>
              <a
                className="btn btn-secondary"
                href={mediaUrl(result.audio_url)}
                download={result.filename}
              >
                <Download size={15} aria-hidden="true" />
                Download WAV
              </a>
              <p className="muted small">
                Speaking: “{result.text}”
              </p>
            </div>
          ) : (
            <EmptyState icon={VolumeX} title="No audio yet">
              Synthesize text to generate a WAV file, or use the browser voice for instant
              feedback. Nothing is uploaded to a cloud service.
            </EmptyState>
          )}

          <div className="card-footer-note">
            <ShieldCheck size={15} aria-hidden="true" />
            Audio files are stored under <code>data/audio</code> on this machine.
          </div>
        </Card>
      </div>

      <Card>
        <SectionHeader
          title="Installed voices"
          subtitle={voicesNote || "Voices reported by the local speech engine."}
          icon={Languages}
          action={<Badge tone="neutral">pyttsx3 / SAPI5</Badge>}
        />
        {loadingVoices ? (
          <div className="center-pad">
            <Spinner label="Enumerating system voices…" />
          </div>
        ) : voices.length === 0 ? (
          <EmptyState icon={VolumeX} title="No system voices found">
            Install a Windows speech voice, or use the browser speech button above.
          </EmptyState>
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th scope="col">Name</th>
                  <th scope="col">Languages</th>
                  <th scope="col">Gender</th>
                  <th scope="col">Backend</th>
                  <th scope="col">Selected</th>
                </tr>
              </thead>
              <tbody>
                {voices.map((voice) => (
                  <tr key={voice.id}>
                    <td>{voice.name}</td>
                    <td className="mono small">{voice.languages.join(", ") || "unknown"}</td>
                    <td>{voice.gender ?? "—"}</td>
                    <td>{voice.backend}</td>
                    <td>
                      {voice.id === voiceId ? (
                        <Badge tone="accent">In use</Badge>
                      ) : (
                        <span className="muted small">—</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <p className="muted small card-footer-note">
          <Info size={14} aria-hidden="true" />
          {selectedVoice
            ? `Selected voice reports ${selectedVoice.languages.join(", ") || "no language metadata"}.`
            : "Select a voice above to inspect it."}
        </p>
      </Card>
    </div>
  );
}
