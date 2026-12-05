"""Application service container and FastAPI dependencies."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from fastapi import Request

from backend.config import Settings, get_settings
from backend.library.service import PhraseLibrary
from backend.services.enrollment import EnrollmentService
from backend.services.vocabulary import VocabularyService
from backend.speech.tts import TextToSpeechService
from backend.storage.repository import Repository


@dataclass
class Services:
    settings: Settings
    repository: Repository
    vocabulary: VocabularyService
    enrollment: EnrollmentService
    tts: TextToSpeechService
    library: PhraseLibrary
    started_at: datetime

    @classmethod
    def create(cls) -> "Services":
        settings = get_settings()
        repository = Repository(settings)
        vocabulary = VocabularyService(settings, repository)
        enrollment = EnrollmentService(settings, repository, vocabulary)
        tts = TextToSpeechService(settings)
        library = PhraseLibrary(settings)
        return cls(
            settings=settings,
            repository=repository,
            vocabulary=vocabulary,
            enrollment=enrollment,
            tts=tts,
            library=library,
            started_at=datetime.now(timezone.utc),
        )


def get_services(request: Request) -> Services:
    return request.app.state.services
