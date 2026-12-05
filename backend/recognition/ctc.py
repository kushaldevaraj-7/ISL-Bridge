"""Greedy CTC decoding used by the optional BiLSTM-CTC recogniser."""

from __future__ import annotations

import numpy as np


def greedy_decode(logits: np.ndarray, blank: int = 0) -> list[int]:
    """Decode (T, C) logits or (T,) class ids into a collapsed label sequence."""

    arr = np.asarray(logits)
    if arr.ndim == 2:
        ids = np.argmax(arr, axis=1)
    elif arr.ndim == 1:
        ids = arr.astype(int)
    else:
        raise ValueError("expected logits of shape (T, C) or ids of shape (T,)")

    out: list[int] = []
    prev = None
    for idx in ids:
        idx = int(idx)
        if idx == blank:
            prev = None
            continue
        if idx != prev:
            out.append(idx)
        prev = idx
    return out


def decode_with_scores(logits: np.ndarray, blank: int = 0) -> tuple[list[int], list[float]]:
    """Greedy decode plus a per-emitted-token max-softmax score (not calibrated)."""

    arr = np.asarray(logits, dtype=np.float64)
    if arr.ndim != 2:
        return greedy_decode(arr, blank=blank), []
    shifted = arr - arr.max(axis=1, keepdims=True)
    probs = np.exp(shifted)
    probs /= probs.sum(axis=1, keepdims=True)
    ids = np.argmax(probs, axis=1)
    out: list[int] = []
    scores: list[float] = []
    prev = None
    for idx, prob_row in zip(ids, probs):
        idx = int(idx)
        if idx == blank:
            prev = None
            continue
        if idx != prev:
            out.append(idx)
            scores.append(float(prob_row[idx]))
        prev = idx
    return out, scores
