"""Pytest configuration.

All paths are redirected to a temporary directory *before* the application is
imported so the test-suite never writes to the real history database, phrase
library, TTS cache or experiments folder. The real MediaPipe model file is
reused because it is a read-only 13.7 MB asset.
"""

from __future__ import annotations

import atexit
import os
import shutil
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TMP = Path(tempfile.mkdtemp(prefix="isl-bridge-tests-"))
LIBRARY = TMP / "library"
EXPERIMENTS = TMP / "experiments"
DATA = TMP / "data"
ENROLLMENT = TMP / "enrollment"

LIBRARY.mkdir(parents=True, exist_ok=True)
shutil.copytree(ROOT / "isl_library", LIBRARY, dirs_exist_ok=True)
for folder in (EXPERIMENTS, DATA, ENROLLMENT, TMP / "uploads"):
    folder.mkdir(parents=True, exist_ok=True)

os.environ["ISL_DATA_DIR"] = str(DATA)
os.environ["ISL_MODELS_DIR"] = str(ROOT / "models" / "checkpoints")
os.environ["ISL_ENROLLMENT_DIR"] = str(ENROLLMENT)
os.environ["ISL_LIBRARY_DIR"] = str(LIBRARY)
os.environ["ISL_EXPERIMENTS_DIR"] = str(EXPERIMENTS)
os.environ["ISL_FRONTEND_DIST"] = str(ROOT / "frontend" / "dist")
os.environ["ISL_DEBUG"] = "false"

atexit.register(shutil.rmtree, TMP, True)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from backend.main import app  # noqa: E402

PHRASES_BACKUP = (LIBRARY / "metadata" / "phrases.json").read_bytes()


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def services(client):
    return client.app.state.services


@pytest.fixture(autouse=True)
def clean_state(client):
    """Reset every mutable store before each test for isolation."""

    svc = client.app.state.services
    svc.repository.clear_history()
    for sample in svc.repository.list_samples():
        svc.repository.delete_sample(sample["id"])
    svc.vocabulary.invalidate()

    metadata = svc.library.metadata_path
    metadata.write_bytes(PHRASES_BACKUP)
    for video in svc.library.videos_dir.glob("*"):
        try:
            video.unlink()
        except OSError:
            pass

    for result in svc.settings.experiments_dir.glob("*.json"):
        try:
            result.unlink()
        except OSError:
            pass
    for upload in svc.settings.upload_dir.glob("*"):
        try:
            upload.unlink()
        except OSError:
            pass
    svc.tts.clear_cache()
    yield


@pytest.fixture()
def tmp_path(tmp_path: Path) -> Path:
    return tmp_path
