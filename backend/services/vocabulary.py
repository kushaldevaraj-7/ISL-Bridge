"""Vocabulary management and recogniser cache."""

from __future__ import annotations

import threading

from backend.config import Settings
from backend.recognition.template_engine import TemplateRecognizer, TemplateSample
from backend.storage.repository import Repository


class VocabularyService:
    def __init__(self, settings: Settings, repository: Repository) -> None:
        self.settings = settings
        self.repository = repository
        self._lock = threading.RLock()
        self._recognizer: TemplateRecognizer | None = None
        self._version = 0

    def invalidate(self) -> None:
        with self._lock:
            self._recognizer = None
            self._version += 1

    def get_recognizer(self) -> TemplateRecognizer:
        with self._lock:
            if self._recognizer is not None:
                return self._recognizer
            rows = self.repository.load_samples()
            samples = [
                TemplateSample(
                    sample_id=row["id"],
                    label=row["label"],
                    features=row["features"],
                    signer=row.get("signer"),
                    source=row.get("source", "enrolled"),
                    created_at=row.get("created_at"),
                )
                for row in rows
            ]
            self._recognizer = TemplateRecognizer(
                samples,
                max_distance=self.settings.template_max_distance,
                min_margin=self.settings.template_min_margin,
                temperature=self.settings.template_temperature,
                max_frames=self.settings.template_max_frames,
            )
            return self._recognizer

    def info(self) -> dict:
        rec = self.get_recognizer()
        stats = self.repository.stats()
        return {
            **stats,
            "version": self._version,
            "recognizer": rec.info(),
            "labels": self.repository.vocabulary(),
        }
