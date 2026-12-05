"""SQLite persistence for recognition history and enrolment metadata.

Only metadata and landmark sequences are stored. Camera frames and audio are
never persisted by default; generated TTS files live in a cache directory the
user can clear.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

from backend.config import Settings


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Repository:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.db_path = settings.db_path
        self._lock = threading.RLock()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    def _init_db(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    text TEXT NOT NULL,
                    glosses TEXT NOT NULL DEFAULT '[]',
                    status TEXT NOT NULL DEFAULT 'recognized',
                    confidence REAL,
                    source TEXT NOT NULL DEFAULT 'live',
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS samples (
                    id TEXT PRIMARY KEY,
                    label TEXT NOT NULL,
                    signer TEXT,
                    source TEXT NOT NULL DEFAULT 'enrolled',
                    path TEXT NOT NULL,
                    frames INTEGER NOT NULL,
                    feature_dim INTEGER NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_samples_label ON samples(label);
                CREATE INDEX IF NOT EXISTS idx_history_created ON history(created_at DESC);
                """
            )

    # ------------------------------------------------------------- history
    def add_history(
        self,
        text: str,
        *,
        glosses: list[str] | None = None,
        status: str = "recognized",
        confidence: float | None = None,
        source: str = "live",
    ) -> dict:
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO history (text, glosses, status, confidence, source, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    text,
                    json.dumps(glosses or []),
                    status,
                    confidence,
                    source,
                    utc_now(),
                ),
            )
            row = conn.execute("SELECT * FROM history WHERE id = ?", (cur.lastrowid,)).fetchone()
        return self._row_to_history(row)

    def list_history(self, limit: int = 50, offset: int = 0) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM history ORDER BY id DESC LIMIT ? OFFSET ?",
                (int(limit), int(offset)),
            ).fetchall()
        return [self._row_to_history(r) for r in rows]

    def delete_history(self, item_id: int) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute("DELETE FROM history WHERE id = ?", (int(item_id),))
        return cur.rowcount > 0

    def clear_history(self) -> int:
        with self._lock, self._connect() as conn:
            cur = conn.execute("DELETE FROM history")
        return int(cur.rowcount)

    def history_count(self) -> int:
        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS c FROM history").fetchone()
        return int(row["c"])

    @staticmethod
    def _row_to_history(row: sqlite3.Row) -> dict:
        try:
            glosses = json.loads(row["glosses"] or "[]")
        except json.JSONDecodeError:
            glosses = []
        return {
            "id": row["id"],
            "text": row["text"],
            "glosses": glosses,
            "status": row["status"],
            "confidence": row["confidence"],
            "source": row["source"],
            "created_at": row["created_at"],
        }

    # ------------------------------------------------------------- samples
    def add_sample(
        self,
        label: str,
        features: np.ndarray,
        *,
        signer: str | None,
        source: str = "enrolled",
    ) -> dict:
        sample_id = uuid.uuid4().hex
        slug = _safe_slug(label)
        folder = self.settings.enrollment_dir / slug
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{sample_id}.npz"
        np.savez_compressed(
            path,
            features=features.astype(np.float32),
            label=np.array([label]),
            signer=np.array([signer or ""]),
            created_at=np.array([utc_now()]),
        )
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO samples (id, label, signer, source, path, frames, feature_dim, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    sample_id,
                    label,
                    signer,
                    source,
                    str(path),
                    int(features.shape[0]),
                    int(features.shape[1]),
                    utc_now(),
                ),
            )
        return {
            "id": sample_id,
            "label": label,
            "signer": signer,
            "source": source,
            "frames": int(features.shape[0]),
            "feature_dim": int(features.shape[1]),
        }

    def list_samples(self) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, label, signer, source, path, frames, feature_dim, created_at "
                "FROM samples ORDER BY label, created_at"
            ).fetchall()
        return [dict(r) for r in rows]

    def load_samples(self) -> list[dict]:
        out: list[dict] = []
        for row in self.list_samples():
            path = Path(row["path"])
            if not path.exists():
                continue
            try:
                with np.load(path) as data:
                    features = data["features"].astype(np.float32)
            except Exception:
                continue
            row = dict(row)
            row["features"] = features
            out.append(row)
        return out

    def vocabulary(self) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT label, COUNT(*) AS samples, COUNT(DISTINCT signer) AS signers, "
                "MIN(created_at) AS first_seen FROM samples GROUP BY label ORDER BY label"
            ).fetchall()
        return [dict(r) for r in rows]

    def delete_label(self, label: str) -> int:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT path FROM samples WHERE label = ?", (label,)).fetchall()
            for row in rows:
                try:
                    Path(row["path"]).unlink(missing_ok=True)
                except OSError:
                    pass
            cur = conn.execute("DELETE FROM samples WHERE label = ?", (label,))
        return int(cur.rowcount)

    def delete_sample(self, sample_id: str) -> bool:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT path FROM samples WHERE id = ?", (sample_id,)).fetchone()
            if row is None:
                return False
            try:
                Path(row["path"]).unlink(missing_ok=True)
            except OSError:
                pass
            conn.execute("DELETE FROM samples WHERE id = ?", (sample_id,))
        return True

    def stats(self) -> dict[str, Any]:
        with self._connect() as conn:
            samples = conn.execute("SELECT COUNT(*) AS c FROM samples").fetchone()["c"]
            labels = conn.execute("SELECT COUNT(DISTINCT label) AS c FROM samples").fetchone()["c"]
            signers = conn.execute(
                "SELECT COUNT(DISTINCT signer) AS c FROM samples WHERE signer IS NOT NULL AND signer != ''"
            ).fetchone()["c"]
            history = conn.execute("SELECT COUNT(*) AS c FROM history").fetchone()["c"]
        return {
            "samples": int(samples),
            "labels": int(labels),
            "signers": int(signers),
            "history": int(history),
        }


def _safe_slug(value: str) -> str:
    cleaned = "".join(c if c.isalnum() or c in "-_" else "_" for c in value.strip())
    return cleaned[:48] or "sign"
