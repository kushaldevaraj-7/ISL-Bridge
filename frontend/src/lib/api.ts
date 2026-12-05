import type {
  EnrollmentResult,
  EvaluationResponse,
  HealthResponse,
  HistoryItem,
  HistoryResponse,
  LibraryResponse,
  MatchResponse,
  Phrase,
  TTSResult,
  VideoAnalysis,
  VocabularyInfo,
  Voice,
} from "./types";

export const API_BASE = (import.meta.env.VITE_API_BASE as string | undefined) ?? "";

export class ApiError extends Error {
  status: number;
  detail?: string | null;

  constructor(message: string, status: number, detail?: string | null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    headers: init?.body instanceof FormData ? undefined : { "Content-Type": "application/json" },
    ...init,
  });
  const text = await response.text();
  let data: unknown = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = text;
  }
  if (!response.ok) {
    const payload = data as { message?: string; detail?: string } | null;
    throw new ApiError(
      payload?.message ?? `Request failed (${response.status})`,
      response.status,
      payload?.detail ?? null,
    );
  }
  return data as T;
}

export const api = {
  health: () => request<HealthResponse>("/api/health"),
  config: () => request<Record<string, unknown>>("/api/config"),
  systemStatus: () => request<Record<string, unknown>>("/api/system/status"),
  vocabulary: () => request<VocabularyInfo>("/api/enrollment/vocabulary"),

  history: (limit = 100, offset = 0) =>
    request<HistoryResponse>(`/api/history?limit=${limit}&offset=${offset}`),
  addHistory: (payload: {
    text: string;
    glosses?: string[];
    status?: string;
    confidence?: number | null;
    source?: string;
  }) =>
    request<HistoryItem>("/api/history", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deleteHistory: (id: number) =>
    request<{ deleted: boolean }>(`/api/history/${id}`, { method: "DELETE" }),
  clearHistory: () =>
    request<{ deleted: number }>("/api/history", { method: "DELETE" }),

  library: () => request<LibraryResponse>("/api/library"),
  matchPhrase: (text: string) =>
    request<MatchResponse>("/api/library/match", {
      method: "POST",
      body: JSON.stringify({ text }),
    }),
  uploadLibraryVideo: (id: string, file: File, verified: boolean, source: string) => {
    const form = new FormData();
    form.append("file", file);
    form.append("verified", String(verified));
    form.append("source", source);
    return request<{ phrase: Phrase }>(`/api/library/${id}/video`, {
      method: "POST",
      body: form,
    });
  },
  deleteLibraryVideo: (id: string) =>
    request<{ phrase: Phrase }>(`/api/library/${id}/video`, { method: "DELETE" }),
  saveYoutubeClip: (id: string, url: string, source: string) =>
    request<{ phrase: Phrase }>(`/api/library/${id}/youtube`, {
      method: "POST",
      body: JSON.stringify({ url, source: source || null }),
    }),
  updatePhrase: (
    id: string,
    payload: { description?: string; source?: string; isl_gloss?: string; verified?: boolean },
  ) =>
    request<{ phrase: Phrase }>(`/api/library/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  ttsVoices: () =>
    request<{ voices: Voice[]; count: number; note: string }>("/api/tts/voices"),
  synthesize: (text: string, voiceId?: string | null, rate?: number) =>
    request<TTSResult>("/api/tts", {
      method: "POST",
      body: JSON.stringify({ text, voice_id: voiceId ?? null, rate: rate ?? null }),
    }),

  analyzeVideo: (file: File, stride = 2) => {
    const form = new FormData();
    form.append("file", file);
    form.append("frame_stride", String(stride));
    form.append("write_annotated", "false");
    return request<VideoAnalysis>("/api/recognition/analyze-video", {
      method: "POST",
      body: form,
    });
  },

  enrollVideo: (file: File, label: string, signer: string) => {
    const form = new FormData();
    form.append("file", file);
    form.append("label", label);
    form.append("signer", signer);
    return request<{ result: EnrollmentResult; extraction: Record<string, number> }>(
      "/api/enrollment/video",
      { method: "POST", body: form },
    );
  },

  deleteLabel: (label: string) =>
    request<{ label: string; samples_removed: number }>(
      `/api/enrollment/label/${encodeURIComponent(label)}`,
      { method: "DELETE" },
    ),

  evaluation: () => request<EvaluationResponse>("/api/evaluation"),
  experimentLog: () => request<Record<string, unknown>>("/api/evaluation/experiment-log"),
};

export function recognitionSocketUrl(options: {
  mode: "recognize" | "enroll";
  enhance: string;
  denoise: string;
  signer: string;
}): string {
  const base = API_BASE
    ? API_BASE.replace(/^http/, "ws")
    : `${window.location.protocol === "https:" ? "wss" : "ws"}://${window.location.host}`;
  const params = new URLSearchParams({
    mode: options.mode,
    enhance: options.enhance,
    denoise: options.denoise,
    signer: options.signer,
  });
  return `${base}/ws/recognize?${params.toString()}`;
}

export function mediaUrl(path: string | null | undefined): string {
  if (!path) return "";
  if (/^https?:\/\//.test(path)) return path;
  return `${API_BASE}${path}`;
}

export function formatTime(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString(undefined, {
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function humaniseLabel(label: string): string {
  return label.replace(/_/g, " ").toLowerCase().replace(/^\w/, (c) => c.toUpperCase());
}

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    return error.detail ? `${error.message} (${error.detail})` : error.message;
  }
  if (error instanceof Error) return error.message;
  return String(error);
}
