"""MediaPipe extractor lifecycle and resolution-change handling."""

from __future__ import annotations

import numpy as np
import pytest

from backend.vision.landmarks import LandmarkExtractor


def test_extractor_survives_a_resolution_change(services):
    extractor = LandmarkExtractor(
        services.settings.mediapipe_model,
        min_pose_confidence=0.3,
        min_hand_confidence=0.3,
        running_mode="VIDEO",
    )
    try:
        small = np.full((240, 320, 3), 90, dtype=np.uint8)
        large = np.full((480, 640, 3), 120, dtype=np.uint8)
        first = extractor.process(small, 0)
        second = extractor.process(large, 33)
        third = extractor.process(small, 66)
        assert first.timestamp_ms == 0
        assert second.timestamp_ms == 33
        assert third.timestamp_ms == 66
        assert first.pose is None or first.pose.ndim == 2
    finally:
        extractor.close()


def test_extractor_rejects_use_after_close(services):
    extractor = LandmarkExtractor(
        services.settings.mediapipe_model, running_mode="IMAGE"
    )
    extractor.close()
    with pytest.raises(RuntimeError):
        extractor.process(np.zeros((10, 10, 3), dtype=np.uint8))
