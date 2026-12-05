import { useCallback, useEffect, useRef, useState } from "react";

/**
 * Browser speech synthesis. This runs entirely on the device using the voices
 * installed in the browser/operating system. It is offered alongside the
 * backend's pyttsx3/SAPI5 engine so the UI keeps working when one is missing.
 */
export function useTTS() {
  const [supported, setSupported] = useState(false);
  const [voices, setVoices] = useState<SpeechSynthesisVoice[]>([]);
  const [voiceURI, setVoiceURI] = useState("");
  const [rate, setRate] = useState(1);
  const [speaking, setSpeaking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const utteranceRef = useRef<SpeechSynthesisUtterance | null>(null);

  useEffect(() => {
    if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
    setSupported(true);

    const load = () => {
      const list = window.speechSynthesis.getVoices();
      if (!list.length) return;
      setVoices(list);
      setVoiceURI((current) => {
        if (current && list.some((voice) => voice.voiceURI === current)) return current;
        const preferred =
          list.find((voice) => voice.lang.toLowerCase() === "en-in") ??
          list.find((voice) => voice.lang.toLowerCase().startsWith("en")) ??
          list[0];
        return preferred?.voiceURI ?? "";
      });
    };

    load();
    window.speechSynthesis.addEventListener("voiceschanged", load);
    return () => {
      window.speechSynthesis.removeEventListener("voiceschanged", load);
      window.speechSynthesis.cancel();
    };
  }, []);

  const stop = useCallback(() => {
    if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
    window.speechSynthesis.cancel();
    setSpeaking(false);
  }, []);

  const speak = useCallback(
    (text: string, override?: { voiceURI?: string; rate?: number; lang?: string }) => {
      const clean = text.trim();
      if (!clean) return;
      if (typeof window === "undefined" || !("speechSynthesis" in window)) {
        setError("This browser does not support on-device speech synthesis.");
        return;
      }
      setError(null);
      window.speechSynthesis.cancel();

      const utterance = new SpeechSynthesisUtterance(clean);
      const wanted = override?.voiceURI ?? voiceURI;
      const voice = voices.find((item) => item.voiceURI === wanted);
      if (voice) utterance.voice = voice;
      utterance.lang = override?.lang ?? voice?.lang ?? "en-IN";
      utterance.rate = Math.min(2, Math.max(0.5, override?.rate ?? rate));
      utterance.pitch = 1;
      utterance.volume = 1;

      utterance.onstart = () => setSpeaking(true);
      utterance.onend = () => {
        setSpeaking(false);
        utteranceRef.current = null;
      };
      utterance.onerror = (event) => {
        setSpeaking(false);
        if (event.error === "interrupted" || event.error === "canceled") return;
        setError(`Speech synthesis failed (${event.error}). Use the server voice instead.`);
      };

      utteranceRef.current = utterance;
      window.speechSynthesis.speak(utterance);
    },
    [rate, voiceURI, voices],
  );

  return {
    supported,
    voices,
    voiceURI,
    setVoiceURI,
    rate,
    setRate,
    speaking,
    error,
    speak,
    stop,
  };
}
