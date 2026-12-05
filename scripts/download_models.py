"""Download the official MediaPipe Holistic Landmarker task file.

The model is the only model asset the Phase-1 prototype needs. It is fetched
from Google's public MediaPipe model storage and is not a custom or fabricated
checkpoint. The downloaded file's size and SHA-256 are recorded next to it so
the exact asset can be verified later.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/holistic_landmarker/"
    "holistic_landmarker/float16/1/holistic_landmarker.task"
)
EXPECTED_MIN_BYTES = 5 * 1024 * 1024


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download(destination: Path, *, force: bool = False) -> None:
    if destination.exists() and destination.stat().st_size >= EXPECTED_MIN_BYTES and not force:
        print(f"Model already present: {destination} ({destination.stat().st_size} bytes)")
        return

    destination.parent.mkdir(parents=True, exist_ok=True)
    tmp = destination.with_suffix(destination.suffix + ".part")
    print(f"Downloading {MODEL_URL}")
    print(f" -> {destination}")
    try:
        with urllib.request.urlopen(MODEL_URL, timeout=60) as response:
            total = int(response.headers.get("Content-Length") or 0)
            written = 0
            with tmp.open("wb") as out:
                while True:
                    chunk = response.read(1024 * 256)
                    if not chunk:
                        break
                    out.write(chunk)
                    written += len(chunk)
                    if total:
                        print(
                            f"\r  {written / 1e6:6.2f} / {total / 1e6:.2f} MB "
                            f"({written * 100 / total:5.1f}%)",
                            end="",
                            flush=True,
                        )
                    else:
                        print(f"\r  {written / 1e6:6.2f} MB", end="", flush=True)
        print()
        if tmp.stat().st_size < EXPECTED_MIN_BYTES:
            raise RuntimeError(
                f"Downloaded file is unexpectedly small ({tmp.stat().st_size} bytes)."
            )
        tmp.replace(destination)
    finally:
        tmp.unlink(missing_ok=True)

    metadata = {
        "asset": destination.name,
        "source": MODEL_URL,
        "size_bytes": destination.stat().st_size,
        "sha256": sha256(destination),
        "downloaded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    meta_path = destination.with_suffix(".json")
    meta_path.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    print(f"Model ready: {destination} ({metadata['size_bytes']} bytes)")
    print(f"SHA-256: {metadata['sha256']}")
    print(f"Metadata: {meta_path}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--destination",
        type=Path,
        default=ROOT / "models" / "checkpoints" / "mediapipe" / "holistic_landmarker.task",
        help="Where to store the MediaPipe task file.",
    )
    parser.add_argument("--force", action="store_true", help="Re-download even if present.")
    args = parser.parse_args()
    try:
        download(args.destination, force=args.force)
    except Exception as exc:  # pragma: no cover - network dependent
        print(f"Model download failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
