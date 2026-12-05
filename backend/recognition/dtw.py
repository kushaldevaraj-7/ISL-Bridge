"""Banded Dynamic Time Warping for landmark sequences.

DTW is used as the Phase-1 continuous recogniser because it requires only a
handful of enrolled examples, tolerates different signing speeds, and is fully
explainable. It is not presented as a trained neural model.
"""

from __future__ import annotations

import numpy as np


def _frame_distances(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    # Root-mean-square difference per frame keeps distances comparable across
    # feature dimensions and roughly in [0, 3] for normalised landmarks.
    diff = a[:, None, :] - b[None, :, :]
    return np.sqrt(np.mean(diff * diff, axis=2)).astype(np.float32)


def dtw_distance(
    a: np.ndarray,
    b: np.ndarray,
    *,
    band_ratio: float = 0.2,
    return_path: bool = False,
):
    """Return the normalised DTW distance between two (T, D) sequences."""

    a = np.asarray(a, dtype=np.float32)
    b = np.asarray(b, dtype=np.float32)
    if a.ndim != 2 or b.ndim != 2:
        raise ValueError("sequences must be 2-D")
    if a.shape[1] != b.shape[1]:
        raise ValueError(f"feature dims differ: {a.shape[1]} vs {b.shape[1]}")
    if len(a) == 0 or len(b) == 0:
        raise ValueError("sequences must be non-empty")

    n, m = len(a), len(b)
    cost = _frame_distances(a, b)
    radius = max(6, int(round(band_ratio * max(n, m))), int(abs(n - m)))
    inf = np.inf
    dp = np.full((n + 1, m + 1), inf, dtype=np.float64)
    dp[0, 0] = 0.0
    parent = np.full((n, m), -1, dtype=np.int8) if return_path else None

    for i in range(1, n + 1):
        lo = max(1, i - radius)
        hi = min(m, i + radius)
        for j in range(lo, hi + 1):
            diag = dp[i - 1, j - 1]
            up = dp[i - 1, j]
            left = dp[i, j - 1]
            best = diag
            move = 0
            if up < best:
                best, move = up, 1
            if left < best:
                best, move = left, 2
            dp[i, j] = cost[i - 1, j - 1] + best
            if return_path:
                parent[i - 1, j - 1] = move

    distance = float(dp[n, m] / (n + m))
    if not return_path:
        return distance

    path: list[tuple[int, int]] = []
    i, j = n - 1, m - 1
    while i >= 0 and j >= 0:
        path.append((i, j))
        move = parent[i, j]
        if move == 0:
            i, j = i - 1, j - 1
        elif move == 1:
            i -= 1
        elif move == 2:
            j -= 1
        else:
            break
    path.reverse()
    return distance, path
