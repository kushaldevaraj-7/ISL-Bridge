import { useCallback, useEffect, useRef, useState } from "react";

/**
 * Minimal Web Speech API typings. The DOM lib shipped with TypeScript does not
 * include the SpeechRecognition interfaces in all versions, so the hook keeps
 * a small, explicit surface instead of `any`.
 */
type SpeechAlternative = { transcript: string; confidence: number };
type SpeechResult = {
  isFinal: boolean;
  length: number;
  [index: number]: SpeechAlternative;
};
type SpeechResultList = {
  length: number;
  [index: number]: SpeechResult;
};
type SpeechEvent = {
  resultIndex: number;
  results: SpeechResultList;
};
type SpeechErrorEvent = {
  error: string;
  message?: string;
};
type Recognition = {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  maxAlternatives: number;
  start: () => void;
  stop: () => void;
  abort: () => void;
  onstart: (() => void) | null;
  onresult: ((event: SpeechEvent) => void) | null;
  onerror: ((event: SpeechErrorEvent) => void) | null;
  onend: (() => void) | null;
};
type RecognitionConstructor = new () => Recognition;

type WindowWithSpeech = Window & {
  SpeechRecognition?: RecognitionConstructor;
  webkitSpeechRecognition?: RecognitionConstructor;
};

export type SpeechRecognitionOptions = {
  lang?: string;
  /** Called once per finalised phrase/chunk. */
  onFinal?: (text: string) => void;
};

const ERROR_MESSAGES: Record<string, string> = {
  "not-allowed":
    "Microphone permission was denied. Allow microphone access in the browser and try again.",
  "service-not-allowed":
    "The browser blocked its speech service. Use the text input below instead.",
  "no-speech": "No speech was detected. Try speaking a little closer to the microphone.",
  "audio-capture": "No microphone was found. Connect a microphone or use the text input.",
  network:
    "Browser speech recognition needs a network connection in this browser. Use the text input if you are offline.",
  "language-not-supported":
    "This browser does not support the selected recognition language. Try English (India) or English (US).",
  aborted: "",
};

function getConstructor(): RecognitionConstructor | null {
  if (typeof window === "undefined") return null;
  const w = window as WindowWithSpeech;
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null;
}

export function useSpeechRecognition(options: SpeechRecognitionOptions = {}) {
  const { lang = "en-IN", onFinal } = options;
  const [supported] = useState(() => Boolean(getConstructor()));
  const [listening, setListening] = useState(false);
  const [transcript, setTranscript] = useState("");
  const [interim, setInterim] = useState("");
  const [error, setError] = useState<string | null>(null);

  const recognitionRef = useRef<Recognition | null>(null);
  const wantListeningRef = useRef(false);
  const restartTimerRef = useRef<number | null>(null);
  const langRef = useRef(lang);
  const onFinalRef = useRef(onFinal);

  langRef.current = lang;
  onFinalRef.current = onFinal;

  const clearRestart = () => {
    if (restartTimerRef.current !== null) {
      window.clearTimeout(restartTimerRef.current);
      restartTimerRef.current = null;
    }
  };

  const stop = useCallback(() => {
    wantListeningRef.current = false;
    clearRestart();
    const recognition = recognitionRef.current;
    if (recognition) {
      try {
        recognition.stop();
      } catch {
        /* already stopped */
      }
    }
    setListening(false);
    setInterim("");
  }, []);

  const start = useCallback(() => {
    const Constructor = getConstructor();
    if (!Constructor) {
      setError(
        "Speech recognition is not available in this browser. Chrome and Edge support it on localhost; the text input below always works.",
      );
      return;
    }
    setError(null);
    wantListeningRef.current = true;
    setListening(true);

    let recognition = recognitionRef.current;
    if (!recognition) {
      recognition = new Constructor();
      recognition.continuous = true;
      recognition.interimResults = true;
      recognition.maxAlternatives = 1;

      recognition.onstart = () => {
        setListening(true);
        setError(null);
      };

      recognition.onresult = (event) => {
        let finalText = "";
        let interimText = "";
        for (let i = event.resultIndex; i < event.results.length; i += 1) {
          const result = event.results[i];
          const chunk = result[0]?.transcript ?? "";
          if (result.isFinal) finalText += chunk;
          else interimText += chunk;
        }
        if (interimText) setInterim(interimText.trim());
        if (finalText.trim()) {
          const clean = finalText.trim();
          setTranscript((previous) => (previous ? `${previous} ${clean}` : clean));
          setInterim("");
          onFinalRef.current?.(clean);
        }
      };

      recognition.onerror = (event) => {
        if (event.error === "aborted") return;
        const message =
          ERROR_MESSAGES[event.error] ??
          `Speech recognition error: ${event.error}. Use the text input below if this persists.`;
        setError(message);
        wantListeningRef.current = false;
        setListening(false);
      };

      recognition.onend = () => {
        setListening(false);
        setInterim("");
        if (wantListeningRef.current) {
          clearRestart();
          restartTimerRef.current = window.setTimeout(() => {
            try {
              recognition?.start();
            } catch {
              /* the browser may refuse an immediate restart */
            }
          }, 320);
        }
      };

      recognitionRef.current = recognition;
    }

    recognition.lang = langRef.current;
    try {
      recognition.start();
    } catch {
      // Calling start() twice throws InvalidStateError; the existing session
      // is already running, which is the desired state.
    }
  }, []);

  const reset = useCallback(() => {
    setTranscript("");
    setInterim("");
    setError(null);
  }, []);

  useEffect(
    () => () => {
      wantListeningRef.current = false;
      clearRestart();
      recognitionRef.current?.abort();
      recognitionRef.current = null;
    },
    [],
  );

  return {
    supported,
    listening,
    transcript,
    interim,
    error,
    start,
    stop,
    reset,
  };
}
