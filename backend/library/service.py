"""Speech-to-sign phrase library.

The library is deliberately metadata-first: a phrase is only shown as a video
when a clip exists and has been marked verified by the project team. No ASL
clip, generated gesture or unverified animation is substituted for ISL.
"""

from __future__ import annotations

import json
import re
import tempfile
import urllib.parse
from datetime import datetime, timezone
from difflib import SequenceMatcher
from pathlib import Path

from backend.config import Settings
from backend.core.errors import MediaError, NotFoundError, ValidationError

ALLOWED_VIDEO_SUFFIXES = {".mp4", ".webm", ".mov", ".m4v"}


def _normalise(text: str) -> str:
    text = text.lower().strip()
    text = re.sub(r"[^\w\s.]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _tokens(text: str) -> set[str]:
    return {t for t in _normalise(text).replace(".", " ").split() if t}


# ----------------------------------------------------------------------------
# YouTube embed support
#
# Only recognised YouTube URL forms on YouTube-owned hosts are accepted. Any
# other host or an arbitrary URL is rejected. The stored identifier is the raw
# 11-character video ID; playback always goes through the youtube-nocookie
# embed player, never a direct download or non-YouTube URL.
# ----------------------------------------------------------------------------

YOUTUBE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")

_YOUTUBE_HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "music.youtube.com",
    "youtu.be",
    "www.youtu.be",
}

# Path prefixes that can carry a raw video ID as their single segment.
_YOUTUBE_ID_PATH_PREFIXES = ("shorts/", "embed/", "live/")


def youtube_embed_url(video_id: str) -> str:
    """Embed player URL for a validated 11-character YouTube video ID."""
    if not YOUTUBE_ID_RE.fullmatch(video_id or ""):
        raise ValidationError("Invalid YouTube video ID.")
    return f"https://www.youtube-nocookie.com/embed/{video_id}"


def parse_youtube_video_id(url: str) -> str:
    """Extract and validate the 11-character video ID from a YouTube URL.

    Accepted forms (https or http only, YouTube-owned hosts only):
      youtube.com/watch?v=ID (+ optional extra query params)
      youtu.be/ID
      youtube.com/shorts/ID | /embed/ID | /live/ID

    Everything else — arbitrary hosts, bare video IDs, malformed links — is
    rejected with ValidationError.
    """
    candidate = (url or "").strip()
    if not candidate:
        raise ValidationError("Enter a YouTube clip URL.")
    if len(candidate) > 500:
        raise ValidationError("YouTube clip URL is too long (maximum 500 characters).")
    parts = urllib.parse.urlsplit(candidate)
    if parts.scheme not in ("http", "https"):
        raise ValidationError("Only http(s) YouTube URLs are accepted.")
    if parts.netloc not in _YOUTUBE_HOSTS:
        raise ValidationError("Only YouTube URLs (youtube.com / youtu.be) are accepted.")
    path = parts.path.lstrip("/")
    segments = [s for s in path.split("/") if s]
    if parts.netloc in ("youtu.be", "www.youtu.be"):
        if len(segments) != 1 or not YOUTUBE_ID_RE.fullmatch(segments[0]):
            raise ValidationError("Could not find a valid YouTube video ID in that URL.")
        return segments[0]
    query = urllib.parse.parse_qs(parts.query)
    raw_ids = query.get("v", [])
    if raw_ids and YOUTUBE_ID_RE.fullmatch(raw_ids[0]):
        non_watch = [s for s in segments if s not in ("watch", "")]
        if raw_ids[0] not in non_watch:
            return raw_ids[0]
    if len(segments) == 2 and any(path.startswith(p) for p in _YOUTUBE_ID_PATH_PREFIXES):
        if YOUTUBE_ID_RE.fullmatch(segments[1]):
            return segments[1]
    raise ValidationError("Could not find a valid YouTube video ID in that URL.")


class PhraseLibrary:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.metadata_path = settings.library_metadata
        self.videos_dir = settings.library_videos
        self.videos_dir.mkdir(parents=True, exist_ok=True)
        if not self.metadata_path.exists():
            raise FileNotFoundError(
                f"Phrase library metadata not found at {self.metadata_path}"
            )

    # ------------------------------------------------------------- metadata
    def _load(self) -> dict:
        with self.metadata_path.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
        if "phrases" not in data:
            raise ValidationError("Library metadata is missing the 'phrases' key.")
        return data

    def _save(self, data: dict) -> None:
        data["updated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        self.metadata_path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(
            dir=str(self.metadata_path.parent), suffix=".tmp", prefix="phrases_"
        )
        try:
            with open(fd, "w", encoding="utf-8") as fh:
                json.dump(data, fh, indent=2, ensure_ascii=False)
                fh.write("\n")
            Path(tmp).replace(self.metadata_path)
        finally:
            Path(tmp).unlink(missing_ok=True)

    def _decorate(self, phrase: dict) -> dict:
        phrase = dict(phrase)
        video_name = phrase.get("video")
        video_path = self.videos_dir / video_name if video_name else None
        exists = bool(video_path and video_path.exists())
        youtube_id = phrase.get("youtube_id")
        has_youtube = bool(
            youtube_id and YOUTUBE_ID_RE.fullmatch(str(youtube_id))
        )
        phrase["video_exists"] = exists
        phrase["youtube_id"] = str(youtube_id) if has_youtube else None
        phrase["embed_url"] = (
            youtube_embed_url(str(youtube_id)) if has_youtube else None
        )
        # Local file takes precedence for playback; the YouTube embed is used
        # only when no local clip is stored.
        phrase["video_kind"] = (
            "local" if exists else ("youtube" if has_youtube else None)
        )
        phrase["available"] = bool(phrase.get("verified") and (exists or has_youtube))
        phrase["video_url"] = (
            f"/api/library/{phrase['id']}/video" if exists else None
        )
        return phrase

    def list_phrases(self) -> list[dict]:
        return [self._decorate(p) for p in self._load()["phrases"]]

    def get_phrase(self, phrase_id: str) -> dict:
        for phrase in self._load()["phrases"]:
            if phrase["id"] == phrase_id:
                return self._decorate(phrase)
        raise NotFoundError(f"Phrase '{phrase_id}' does not exist.")

    # -------------------------------------------------------------- matching
    def match(self, text: str) -> dict:
        text = (text or "").strip()
        if not text:
            raise ValidationError("Enter or speak a phrase to match.")
        if len(text) > 500:
            raise ValidationError("Phrase is too long (maximum 500 characters).")
        norm = _normalise(text)
        phrases = self.list_phrases()

        best: tuple[float, dict, bool] | None = None
        for phrase in phrases:
            candidates = [phrase.get("text", "")] + list(phrase.get("aliases", []))
            phrase_score = 0.0
            partial = False
            for candidate in candidates:
                cand_norm = _normalise(candidate)
                if not cand_norm:
                    continue
                if norm == cand_norm:
                    phrase_score = 1.0
                    break
                # Template phrases such as "My name is ..." match a prefix.
                if "..." in candidate:
                    prefix = _normalise(candidate.replace("...", ""))
                    if prefix and norm.startswith(prefix):
                        phrase_score = max(phrase_score, 0.92)
                        partial = True
                        continue
                seq = SequenceMatcher(None, norm, cand_norm).ratio()
                a, b = _tokens(norm), _tokens(cand_norm)
                jac = len(a & b) / max(len(a | b), 1)
                phrase_score = max(phrase_score, 0.62 * seq + 0.38 * jac)
            if best is None or phrase_score > best[0]:
                best = (phrase_score, phrase, partial)

        if best is None:
            return {
                "matched": False,
                "reason": "The library is empty.",
                "query": text,
                "suggestions": [],
            }
        score, phrase, partial = best
        threshold = self.settings.library_match_threshold
        if score < threshold:
            suggestions = sorted(
                (
                    {
                        "id": p["id"],
                        "text": p["text"],
                        "available": p["available"],
                    }
                    for p in phrases
                ),
                key=lambda p: -SequenceMatcher(
                    None, norm, _normalise(p["text"])
                ).ratio(),
            )[:3]
            return {
                "matched": False,
                "reason": "No sufficiently close phrase in the verified library.",
                "query": text,
                "score": round(score, 3),
                "threshold": threshold,
                "suggestions": suggestions,
            }

        decorated = self._decorate(phrase)
        return {
            "matched": True,
            "query": text,
            "score": round(score, 3),
            "partial": partial,
            "phrase": decorated,
            "supported": decorated["available"],
            "reason": (
                "Verified ISL clip available."
                if decorated["available"]
                else "Phrase exists in the library, but no verified ISL clip has been added yet."
            ),
        }

    # --------------------------------------------------------------- videos
    def save_video(
        self,
        phrase_id: str,
        data: bytes,
        filename: str,
        *,
        verified: bool,
        source: str | None = None,
    ) -> dict:
        if not data:
            raise ValidationError("Uploaded video is empty.")
        suffix = Path(filename or "").suffix.lower()
        if suffix not in ALLOWED_VIDEO_SUFFIXES:
            raise MediaError(
                "Unsupported video format. Use MP4, WebM, MOV or M4V."
            )
        if len(data) > 120 * 1024 * 1024:
            raise ValidationError("Video exceeds the 120 MB limit.")
        data_json = self._load()
        target = None
        for phrase in data_json["phrases"]:
            if phrase["id"] == phrase_id:
                target = phrase
                break
        if target is None:
            raise NotFoundError(f"Phrase '{phrase_id}' does not exist.")

        # Remove the previous clip if the format changed.
        for old in self.videos_dir.glob(f"{phrase_id}.*"):
            if old.suffix.lower() != suffix:
                old.unlink(missing_ok=True)
        out_path = self.videos_dir / f"{phrase_id}{suffix}"
        out_path.write_bytes(data)

        target["video"] = out_path.name
        target["verified"] = bool(verified)
        target["source"] = (source or target.get("source") or "").strip()
        target["updated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        self._save(data_json)
        return self._decorate(target)

    # ------------------------------------------------------------- YouTube
    def save_youtube(
        self,
        phrase_id: str,
        url: str,
        *,
        source: str | None = None,
    ) -> dict:
        """Attach a validated YouTube embed to a phrase.

        This never touches the `verified` flag — verification is a human
        decision. The clip's provenance (original URL, uploader/channel) is
        recorded through the existing `source` field when supplied.
        """
        video_id = parse_youtube_video_id(url)
        data_json = self._load()
        target = None
        for phrase in data_json["phrases"]:
            if phrase["id"] == phrase_id:
                target = phrase
                break
        if target is None:
            raise NotFoundError(f"Phrase '{phrase_id}' does not exist.")
        target["youtube_id"] = video_id
        if source is not None and source.strip():
            target["source"] = source.strip()[:500]
        target["updated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        self._save(data_json)
        return self._decorate(target)

    def delete_video(self, phrase_id: str) -> dict:
        data_json = self._load()
        target = None
        for phrase in data_json["phrases"]:
            if phrase["id"] == phrase_id:
                target = phrase
                break
        if target is None:
            raise NotFoundError(f"Phrase '{phrase_id}' does not exist.")
        for old in self.videos_dir.glob(f"{phrase_id}.*"):
            old.unlink(missing_ok=True)
        target["video"] = None
        target["youtube_id"] = None
        target["available"] = False
        target["verified"] = False
        self._save(data_json)
        return self._decorate(target)

    def video_path(self, phrase_id: str) -> tuple[Path, str]:
        phrase = self.get_phrase(phrase_id)
        if not phrase.get("video"):
            raise NotFoundError("This phrase has no video yet.")
        path = self.videos_dir / phrase["video"]
        if not path.exists():
            raise NotFoundError("The video file is missing from the library.")
        return path, phrase["video"]

    def update_metadata(
        self,
        phrase_id: str,
        *,
        description: str | None = None,
        source: str | None = None,
        verified: bool | None = None,
        isl_gloss: str | None = None,
    ) -> dict:
        data_json = self._load()
        target = None
        for phrase in data_json["phrases"]:
            if phrase["id"] == phrase_id:
                target = phrase
                break
        if target is None:
            raise NotFoundError(f"Phrase '{phrase_id}' does not exist.")
        if description is not None:
            target["description"] = description.strip()[:500]
        if source is not None:
            target["source"] = source.strip()[:500]
        if isl_gloss is not None:
            target["isl_gloss"] = isl_gloss.strip()[:120]
        if verified is not None:
            target["verified"] = bool(verified)
        self._save(data_json)
        return self._decorate(target)
