import { useCallback, useEffect, useRef, useState } from "react";

export type CameraStatus = "idle" | "starting" | "active" | "error";

export function useCamera() {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const [status, setStatus] = useState<CameraStatus>("idle");
  const [error, setError] = useState<string | null>(null);
  const [devices, setDevices] = useState<MediaDeviceInfo[]>([]);
  const [micAvailable, setMicAvailable] = useState<boolean | null>(null);
  const [resolution, setResolution] = useState<string | null>(null);

  const refreshDevices = useCallback(async () => {
    if (!navigator.mediaDevices?.enumerateDevices) return;
    try {
      const list = await navigator.mediaDevices.enumerateDevices();
      setDevices(list.filter((d) => d.kind === "videoinput"));
      setMicAvailable(list.some((d) => d.kind === "audioinput"));
    } catch {
      /* device enumeration is best-effort */
    }
  }, []);

  useEffect(() => {
    void refreshDevices();
    navigator.mediaDevices?.addEventListener?.("devicechange", refreshDevices);
    return () =>
      navigator.mediaDevices?.removeEventListener?.("devicechange", refreshDevices);
  }, [refreshDevices]);

  const stop = useCallback(() => {
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
    if (videoRef.current) videoRef.current.srcObject = null;
    setStatus("idle");
    setResolution(null);
  }, []);

  const start = useCallback(async () => {
    if (!navigator.mediaDevices?.getUserMedia) {
      setError(
        "This browser does not expose camera access. Use Chrome or Edge on localhost, or analyse a prerecorded video.",
      );
      setStatus("error");
      return false;
    }
    setStatus("starting");
    setError(null);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: {
          width: { ideal: 1280 },
          height: { ideal: 720 },
          facingMode: "user",
        },
        audio: false,
      });
      streamRef.current?.getTracks().forEach((track) => track.stop());
      streamRef.current = stream;
      const video = videoRef.current;
      if (video) {
        video.srcObject = stream;
        video.muted = true;
        video.playsInline = true;
        await video.play().catch(() => undefined);
      }
      const track = stream.getVideoTracks()[0];
      const settings = track?.getSettings();
      if (settings?.width && settings?.height) {
        setResolution(`${settings.width} × ${settings.height}`);
      }
      setStatus("active");
      await refreshDevices();
      return true;
    } catch (err) {
      const name = err instanceof DOMException ? err.name : "";
      const message =
        name === "NotAllowedError"
          ? "Camera permission was denied. Allow camera access in the browser and try again."
          : name === "NotFoundError"
            ? "No camera was found. Connect a webcam or use the prerecorded-video mode."
            : name === "NotReadableError"
              ? "The camera is already in use by another application."
              : `Could not start the camera: ${err instanceof Error ? err.message : String(err)}`;
      setError(message);
      setStatus("error");
      return false;
    }
  }, [refreshDevices]);

  useEffect(() => () => stop(), [stop]);

  return {
    videoRef,
    status,
    error,
    devices,
    micAvailable,
    resolution,
    start,
    stop,
    refreshDevices,
  };
}
