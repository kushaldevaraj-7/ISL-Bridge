export type ComponentStatus = {
  ok: boolean;
  [key: string]: unknown;
};

export type HealthResponse = {
  status: string;
  app: string;
  version: string;
  uptime_s: number;
  components: {
    api: ComponentStatus;
    mediapipe_model: ComponentStatus & { path?: string; version?: string };
    recognizer: ComponentStatus & { labels?: number; samples?: number; kind?: string };
    speech_synthesis: ComponentStatus & { voices?: number; backend?: string };
    database: { samples: number; labels: number; signers: number; history: number };
    library: { phrases: number; available: number };
  };
};

export type LightingStats = {
  mean_luma: number;
  median_luma: number;
  p10_luma: number;
  p90_luma: number;
  std_luma: number;
  noise_sigma: number;
  condition: "normal" | "dim" | "very_dark";
  needs_enhancement: boolean;
};

export type Lighting = {
  applied: boolean;
  mode: string;
  gamma: number;
  clahe: boolean;
  denoise: string;
  before: LightingStats;
  after: LightingStats;
  processing_ms: number;
  stages_ms: Record<string, number>;
};

export type LandmarkStatus = {
  pose: boolean;
  left_hand: boolean;
  right_hand: boolean;
  face: boolean;
  hands_visible: number;
};

export type Candidate = {
  label: string | null;
  accepted: boolean;
  score: number;
  distance: number | null;
  runner_up: string | null;
  runner_up_distance: number | null;
  margin: number | null;
  reason: string;
  candidates: { label: string; distance: number; score: number }[];
};

export type RecognitionEvent = {
  kind: "sign" | "rejected" | "window" | "finalized";
  timestamp_ms: number;
  label: string | null;
  score: number | null;
  distance: number | null;
  reason: string;
  source: string;
};

export type Recognition = {
  glosses: string[];
  text: string;
  confidence: number | null;
  confidence_meaning: string;
  active: boolean;
  energy: number;
  buffered_frames: number;
  finalized: boolean;
  candidate: Candidate | null;
  events: RecognitionEvent[];
  segments_completed: number;
  signs_accepted: number;
  signs_rejected: number;
};

export type EnrollmentState = {
  frames: number;
  max_frames?: number;
  last_result?: EnrollmentResult | null;
};

export type EnrollmentResult = {
  label: string;
  saved: { id: string; label: string; frames: number; signer: string | null }[];
  warnings: string[];
  saved_count: number;
};

export type WsMessage = {
  type: "ready" | "frame" | "error" | "config" | "cleared" | "finalized" | "enrollment_result" | "enroll_cleared";
  mode?: string;
  frame?: string;
  lighting?: Lighting;
  landmarks?: LandmarkStatus;
  recognition?: Recognition;
  enrollment?: EnrollmentState;
  timing?: {
    total_ms: number;
    enhance_ms: number;
    landmark_ms: number;
    encode_ms: number;
    fps_ema: number;
  };
  vocabulary?: VocabularyInfo | LiveVocabulary;
  message?: string;
  detail?: string | null;
  result?: EnrollmentResult;
  enhance?: string;
  denoise?: string;
};

export type VocabularyLabel = {
  label: string;
  samples: number;
  signers: number;
  first_seen: string;
};

export type VocabularyInfo = {
  samples: number;
  signers: number;
  history: number;
  version: number;
  recognizer: {
    kind: string;
    enabled: boolean;
    labels: string[];
    samples: number;
    max_distance: number;
    min_margin: number;
    calibrated: boolean;
    note: string;
  };
  labels: VocabularyLabel[];
};

/** Compact vocabulary payload sent in the live WebSocket "ready" message. */
export type LiveVocabulary = {
  labels: string[];
  samples: number;
  enabled: boolean;
};

export type HistoryItem = {
  id: number;
  text: string;
  glosses: string[];
  status: string;
  confidence: number | null;
  source: string;
  created_at: string;
};

export type HistoryResponse = {
  items: HistoryItem[];
  limit: number;
  offset: number;
  total: number;
};

export type Voice = {
  id: string;
  name: string;
  languages: string[];
  gender: string | null;
  backend: string;
  selected?: boolean;
};

export type TTSResult = {
  text: string;
  filename: string;
  audio_url: string;
  duration_s: number;
  sample_rate: number;
  voice: string | null;
  rate: number;
  cached: boolean;
};

export type Phrase = {
  id: string;
  text: string;
  aliases: string[];
  isl_gloss: string;
  video: string | null;
  video_exists: boolean;
  video_url: string | null;
  /** Raw 11-character YouTube video ID, or null. Playback uses embed_url. */
  youtube_id: string | null;
  /** youtube-nocookie embed URL for the attached YouTube clip, or null. */
  embed_url: string | null;
  /** Which clip would be played: local file, YouTube embed, or none. */
  video_kind: "local" | "youtube" | null;
  description: string;
  source: string;
  reference_url?: string;
  verified: boolean;
  available: boolean;
  language: string;
  updated_at?: string;
};

export type LibraryResponse = {
  phrases: Phrase[];
  count: number;
  available: number;
  note: string;
};

export type MatchResponse = {
  matched: boolean;
  query: string;
  score?: number;
  threshold?: number;
  partial?: boolean;
  supported?: boolean;
  reason: string;
  phrase?: Phrase;
  suggestions?: { id: string; text: string; available: boolean }[];
};

export type VideoAnalysis = {
  mode: string;
  filename: string;
  video: {
    fps: number;
    width: number;
    height: number;
    frames_available: number;
    frames_processed: number;
    duration_s: number | null;
  };
  execution: { processing_s: number; processing_fps: number; frame_stride: number };
  detection: { pose_frame_ratio: number; hand_frame_ratio: number };
  result: Recognition;
  events: RecognitionEvent[];
  annotated_video_url: string | null;
  warnings: string[];
};

export type EvaluationResponse = {
  results: Record<string, { description: string; data?: unknown; error?: string }>;
  not_run: string[];
  note: string;
  results_dir: string;
};
