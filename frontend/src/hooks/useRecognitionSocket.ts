import { useCallback, useEffect, useRef, useState } from "react";
import { recognitionSocketUrl } from "../lib/api";
import type {
  EnrollmentResult,
  LandmarkStatus,
  Lighting,
  LiveVocabulary,
  Recognition,
  WsMessage,
} from "../lib/types";

type SocketOptions = {
  videoRef: React.RefObject<HTMLVideoElement | null>;
  active: boolean;
  mode: "recognize" | "enroll";
  enhance: "off" | "auto" | "on";
  denoise: "off" | "auto" | "on";
  signer: string;
  onEnrollment?: (result: EnrollmentResult) => void;
};

const EMPTY_RECOGNITION: Recognition = {
  glosses: [],
  text: "",
  confidence: null,
  confidence_meaning: "",
  active: false,
  energy: 0,
  buffered_frames: 0,
  finalized: false,
  candidate: null,
  events: [],
  segments_completed: 0,
  signs_accepted: 0,
  signs_rejected: 0,
};

export function useRecognitionSocket(options: SocketOptions) {
  const { videoRef, active, mode, enhance, denoise, signer, onEnrollment } = options;
  const [connected, setConnected] = useState(false);
  const [ready, setReady] = useState<LiveVocabulary | null>(null);
  const [frame, setFrame] = useState<string | null>(null);
  const [lighting, setLighting] = useState<Lighting | null>(null);
  const [landmarks, setLandmarks] = useState<LandmarkStatus | null>(null);
  const [recognition, setRecognition] = useState<Recognition>(EMPTY_RECOGNITION);
  const [enrollmentFrames, setEnrollmentFrames] = useState(0);
  const [lastEnrollment, setLastEnrollment] = useState<EnrollmentResult | null>(null);
  const [timing, setTiming] = useState<WsMessage["timing"] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const wsRef = useRef<WebSocket | null>(null);
  const activeRef = useRef(active);
  const inFlightRef = useRef(false);
  const timerRef = useRef<number | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const lastSendAtRef = useRef(0);
  const lastStallLogRef = useRef({ key: "", at: 0, count: 0 });
  // --- Temporary log-only freeze diagnosis (Nov 9 2026) -------------------
  // Incoming-reply counters, maintained BEFORE any guard in onmessage so a
  // silent discard (stale-socket guard, JSON.parse failure, or no dispatch
  // at all) is measurable. `lastType` records the last SUCCESSFULLY parsed
  // message type; these numbers are surfaced by the awaiting-reply warning.
  const msgStatsRef = useRef({ count: 0, lastType: "", parseFailures: 0, staleGuard: 0 });
  const onEnrollmentRef = useRef(onEnrollment);
  const configRef = useRef({ enhance, denoise, mode, signer });

  activeRef.current = active;
  onEnrollmentRef.current = onEnrollment;
  configRef.current = { enhance, denoise, mode, signer };

  const clearTimer = () => {
    if (timerRef.current !== null) {
      window.clearTimeout(timerRef.current);
      timerRef.current = null;
    }
  };

  const resetStallLog = () => {
    lastStallLogRef.current = { key: "", at: 0, count: 0 };
  };

  // Rate-limited console logging for capture/send hiccups. Repeats of the same
  // reason are suppressed within a 10-second window; the next report carries
  // how many messages were suppressed, so the console never floods.
  const logStall = useCallback((key: string, detail: string) => {
    const entry = lastStallLogRef.current;
    const now = Date.now();
    if (entry.key === key && now - entry.at < 10_000) {
      entry.count += 1;
      return;
    }
    const suppressed = entry.key === key ? entry.count : 0;
    lastStallLogRef.current = { key, at: now, count: 0 };
    console.warn(
      `[live-session] ${detail}${
        suppressed ? ` (${suppressed} similar messages suppressed)` : ""
      }`,
    );
  }, []);

  const scheduleNext = useCallback((delay = 8) => {
    clearTimer();
    if (!activeRef.current) return;
    timerRef.current = window.setTimeout(() => {
      void captureAndSend();
    }, delay);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // One self-scheduling capture loop: exactly one frame is ever in flight and
  // the next send is scheduled ~6 ms after the previous frame's reply arrives
  // (scheduleNext in onmessage). Every failure path below keeps the loop alive
  // by scheduling a retry; the loop only stops when the session is over.
  const captureAndSend = useCallback(async () => {
    const video = videoRef.current;
    if (!activeRef.current) return; // session ended: stop cleanly

    const socket = wsRef.current;
    if (!socket || socket.readyState !== WebSocket.OPEN) {
      // Not connected yet, or the connection just went away (onclose resets
      // inFlight). Keep nudging so the loop resumes with the next usable socket.
      logStall(
        "socket-not-open",
        `Capture skipped — socket ${socket ? `readyState=${socket.readyState}` : "detached (null)"}; still nudging.`,
      );
      scheduleNext(120);
      return;
    }
    if (inFlightRef.current) {
      // Waiting for the reply to the in-flight frame. Never send a second frame
      // (strict one-frame-in-flight); surface a hang after 10 s so a stalled
      // stream is visible in the console instead of looking like a freeze.
      const waitedMs = lastSendAtRef.current ? Date.now() - lastSendAtRef.current : 0;
      if (waitedMs > 10_000) {
        const msgs = msgStatsRef.current;
        logStall(
          "awaiting-reply",
          `No reply for the in-flight frame for ${Math.round(waitedMs / 1000)} s — socket.bufferedAmount=${
            socket ? socket.bufferedAmount : "n/a"
          }; messages=${msgs.count} last=${msgs.lastType || "none"} parseFailures=${msgs.parseFailures} staleGuard=${msgs.staleGuard}; still waiting.`,
        );
      }
      scheduleNext(120);
      return;
    }
    if (!video || video.readyState < 2 || !video.videoWidth) {
      scheduleNext(150);
      return;
    }
    let canvas = canvasRef.current;
    if (!canvas) {
      canvas = document.createElement("canvas");
      canvasRef.current = canvas;
    }
    const scale = Math.min(1, 640 / Math.max(video.videoWidth, video.videoHeight));
    canvas.width = Math.max(2, Math.round(video.videoWidth * scale));
    canvas.height = Math.max(2, Math.round(video.videoHeight * scale));
    const ctx = canvas.getContext("2d");
    if (!ctx) {
      logStall("canvas-context", "Canvas 2-D context is unavailable; retrying frame capture.");
      scheduleNext(200);
      return;
    }
    try {
      ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
      // Bounded encode: a wedged canvas.toBlob() callback must not hang the
      // capture loop forever. A per-attempt `settled` flag guarantees that
      // the timeout and the real callback cannot both act, and a late
      // callback after recovery is a no-op — no duplicate send is possible.
      let encodeTimedOut = false;
      const blob = await new Promise<Blob | null>((resolve) => {
        let settled = false;
        const finish = (value: Blob | null) => {
          if (settled) return; // ignore late callback after timeout recovery
          settled = true;
          window.clearTimeout(encodeTimer);
          resolve(value);
        };
        const encodeTimer = window.setTimeout(() => {
          encodeTimedOut = true;
          logStall(
            "blob-timeout",
            "Frame encode (canvas.toBlob) did not finish within 2 s; retrying capture.",
          );
          finish(null);
        }, 2_000);
        try {
          canvas.toBlob(finish, "image/jpeg", 0.72);
        } catch {
          finish(null);
        }
      });
      if (!activeRef.current) return; // session ended while capturing
      if (encodeTimedOut) {
        // Nothing was sent for this attempt (in-flight is only set after this
        // encode step), so the loop state is already clean — just retry.
        inFlightRef.current = false;
        scheduleNext(120);
        return;
      }
      if (!blob) {
        logStall("blob-null", "Could not encode a camera frame (null blob); retrying capture.");
        scheduleNext(120);
        return;
      }
      if (socket.readyState !== WebSocket.OPEN) {
        scheduleNext(250);
        return;
      }
      // Bounded read: a Blob handed back by a wedged canvas.toBlob() can have
      // an unreadable backing buffer in rare Chromium conditions, and
      // blob.arrayBuffer() must not be able to suspend this capture chain
      // forever. Same settled-flag pattern as the encode step: first call
      // wins (timeout or real result), a late resolution or rejection after
      // recovery is a no-op — no duplicate send is possible.
      let readTimedOut = false;
      const buffer = await new Promise<ArrayBuffer | null>((resolve) => {
        let settled = false;
        const finish = (value: ArrayBuffer | null) => {
          if (settled) return; // ignore late resolution/rejection after timeout recovery
          settled = true;
          window.clearTimeout(readTimer);
          resolve(value);
        };
        const readTimer = window.setTimeout(() => {
          readTimedOut = true;
          logStall(
            "arraybuffer-timeout",
            "Blob read (blob.arrayBuffer) did not finish within 2 s; retrying capture.",
          );
          finish(null);
        }, 2_000);
        blob.arrayBuffer().then(
          (value) => finish(value),
          () => finish(null),
        );
      });
      if (!activeRef.current) return;
      if (readTimedOut) {
        // Nothing was sent for this attempt (in-flight is only set after this
        // read step), so the loop state is already clean — just retry.
        inFlightRef.current = false;
        scheduleNext(120);
        return;
      }
      if (!buffer) {
        // blob.arrayBuffer() rejected (non-timeout path). Preserve the
        // original semantics: let this throw propagate to the outer catch,
        // which logs capture-error and schedules the retry.
        throw new Error("blob.arrayBuffer() rejected; cannot read encoded frame.");
      }
      if (wsRef.current !== socket || socket.readyState !== WebSocket.OPEN) {
        scheduleNext(250);
        return;
      }
      inFlightRef.current = true;
      try {
        socket.send(buffer);
        lastSendAtRef.current = Date.now();
        // Diagnostic: poll the in-flight state while waiting for the reply so
        // the existing awaiting-reply check (10 s) can actually run. The
        // in-flight branch never sends a second frame; a real reply's own
        // scheduleNext replaces this poller first.
        scheduleNext(120);
      } catch (err) {
        // E.g. InvalidStateError while the socket is closing. The reply that
        // would have reset inFlight will never arrive, so reset it here.
        inFlightRef.current = false;
        logStall(
          "send-error",
          `Frame could not be sent: ${err instanceof Error ? err.message : String(err)}`,
        );
        scheduleNext(250);
      }
    } catch (err) {
      logStall(
        "capture-error",
        `Frame capture failed: ${err instanceof Error ? err.message : String(err)}`,
      );
      scheduleNext(200);
    }
  }, [logStall, scheduleNext, videoRef]);

  // Open / close the session. Enhancement is sent as a live config command so
  // toggling it does not reset the recognition buffer.
  useEffect(() => {
    if (!active) {
      clearTimer();
      if (wsRef.current) {
        const old = wsRef.current;
        wsRef.current = null;
        old.close();
      }
      setConnected(false);
      inFlightRef.current = false;
      resetStallLog();
      return;
    }
    setError(null);
    setReady(null);
    // Diagnostic: fresh per-session reply counters (log-only, no behavior).
    msgStatsRef.current = { count: 0, lastType: "", parseFailures: 0, staleGuard: 0 };
    const url = recognitionSocketUrl({
      mode,
      enhance: configRef.current.enhance,
      denoise: configRef.current.denoise,
      signer,
    });
    const ws = new WebSocket(url);
    ws.binaryType = "arraybuffer";
    wsRef.current = ws;

    ws.onopen = () => {
      if (wsRef.current !== ws) return;
      setConnected(true);
      setError(null);
      resetStallLog();
      scheduleNext(10);
    };

    ws.onmessage = (event) => {
      // Diagnostic: this counter is the FIRST thing that runs on message
      // receipt. If it does not move during a freeze, the browser never
      // dispatched onmessage (transport/renderer drop); if parseFailures
      // moves, the silent catch below was swallowing the reply.
      const stats = msgStatsRef.current;
      stats.count += 1;
      const dataType =
        event.data === null
          ? "null"
          : event.data instanceof ArrayBuffer
            ? "arraybuffer"
            : typeof event.data;
      if (wsRef.current !== ws) {
        stats.staleGuard += 1;
        if (activeRef.current) {
          logStall(
            "stale-socket-guard",
            `Message ignored by the stale-socket guard — count=${stats.staleGuard} dataType=${dataType}`,
          );
        }
        return;
      }
      let message: WsMessage;
      try {
        message = JSON.parse(event.data as string) as WsMessage;
      } catch (parseError) {
        stats.parseFailures += 1;
        const preview =
          typeof event.data === "string"
            ? event.data
            : event.data
              ? String(event.data)
              : "";
        const errMsg =
          parseError instanceof Error ? parseError.message : String(parseError);
        // Chrome embeds the failing offset for most SyntaxErrors (e.g.
        // "Unexpected token N in JSON at position 35432" for a bare NaN
        // literal, "Unexpected end of JSON input" for truncation). Show a
        // bounded snippet around that position when it exists.
        const posMatch = /position\s+(\d+)/i.exec(errMsg);
        let context = "";
        if (posMatch) {
          const pos = Number(posMatch[1]);
          context = ` context="${preview
            .slice(Math.max(0, pos - 40), pos + 40)
            .replace(/\s+/g, " ")}"`;
        }
        logStall(
          "message-parse-failed",
          `WebSocket reply dropped: JSON.parse failed — count=${stats.parseFailures} dataType=${dataType} error="${errMsg}" len=${preview.length} head="${preview
            .slice(0, 80)
            .replace(/\s+/g, " ")}" tail="${preview
            .slice(-60)
            .replace(/\s+/g, " ")}"${context}`,
        );
        return;
      }
      stats.lastType = message.type ?? "(none)";
      inFlightRef.current = false;
      if (message.type === "ready") {
        const vocabulary = message.vocabulary;
        if (vocabulary) {
          setReady(
            "recognizer" in vocabulary
              ? {
                  labels: vocabulary.recognizer.labels,
                  samples: vocabulary.samples,
                  enabled: vocabulary.recognizer.enabled,
                }
              : vocabulary,
          );
        }
        scheduleNext(10);
        return;
      }
      if (message.type === "error") {
        setError(message.message ?? "Live session error");
        scheduleNext(200);
        return;
      }
      if (message.type === "config") {
        return;
      }
      if (message.type === "enrollment_result" && message.result) {
        setLastEnrollment(message.result);
        setEnrollmentFrames(0);
        onEnrollmentRef.current?.(message.result);
        scheduleNext(10);
        return;
      }
      if (message.type === "enroll_cleared") {
        setEnrollmentFrames(0);
        scheduleNext(10);
        return;
      }
      if (message.type === "cleared" && message.recognition) {
        setRecognition(message.recognition);
        scheduleNext(10);
        return;
      }
      if (message.type === "finalized" && message.recognition) {
        setRecognition(message.recognition);
        scheduleNext(10);
        return;
      }
      if (message.type === "frame") {
        if (message.frame) setFrame(`data:image/jpeg;base64,${message.frame}`);
        if (message.lighting) setLighting(message.lighting);
        if (message.landmarks) setLandmarks(message.landmarks);
        if (message.recognition) setRecognition(message.recognition);
        if (message.enrollment) {
          setEnrollmentFrames(message.enrollment.frames);
          if (message.enrollment.last_result) setLastEnrollment(message.enrollment.last_result);
        }
        if (message.timing) setTiming(message.timing);
        scheduleNext(6);
      }
    };

    ws.onerror = () => {
      if (wsRef.current !== ws) return;
      setError(
        "The live recognition connection failed. Check that the backend is running on port 8000.",
      );
    };

    ws.onclose = (event) => {
      if (wsRef.current !== ws) return; // intentional stop: socket already detached in cleanup
      const stillActive = activeRef.current;
      // Diagnostic: surface every close code so a silent transport drop
      // (e.g. 1006, unclean) is visible in the browser console.
      const closeDetail = `[live-session] WebSocket closed — code=${event.code} reason="${event.reason}" clean=${event.wasClean}`;
      if (stillActive) {
        console.warn(closeDetail);
      } else {
        console.info(closeDetail);
      }
      setConnected(false);
      inFlightRef.current = false;
      resetStallLog();
      clearTimer();
      if (stillActive) {
        // Unexpected closure while the session is running: show it in the UI
        // instead of leaving a frozen-looking inset with no explanation.
        setError(
          "Live recognition connection was interrupted. Press Stop, then start the session again.",
        );
      }
    };

    return () => {
      clearTimer();
      if (wsRef.current === ws) wsRef.current = null;
      ws.close();
    };
  }, [active, mode, signer, scheduleNext]);

  // Send enhancement changes without reconnecting.
  useEffect(() => {
    const ws = wsRef.current;
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ type: "config", enhance, denoise }));
    }
  }, [enhance, denoise, connected]);

  const sendCommand = useCallback((command: Record<string, unknown>) => {
    const ws = wsRef.current;
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify(command));
      return true;
    }
    return false;
  }, []);

  const clearRecognition = useCallback(() => {
    sendCommand({ type: "clear" });
    setRecognition(EMPTY_RECOGNITION);
  }, [sendCommand]);

  const commitSentence = useCallback(() => {
    sendCommand({ type: "finalize" });
  }, [sendCommand]);

  const clearEnrollment = useCallback(() => {
    sendCommand({ type: "enroll_clear" });
    setEnrollmentFrames(0);
    setLastEnrollment(null);
  }, [sendCommand]);

  useEffect(() => () => clearTimer(), []);

  return {
    connected,
    ready,
    frame,
    lighting,
    landmarks,
    recognition,
    enrollmentFrames,
    lastEnrollment,
    timing,
    error,
    setRecognition,
    sendCommand,
    clearRecognition,
    commitSentence,
    clearEnrollment,
  };
}
