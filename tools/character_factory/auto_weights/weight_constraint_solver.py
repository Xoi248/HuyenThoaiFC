"""Module 06 - constraint-preserving weight post-processing: constrained Laplacian smoothing (free vertices only,
allowed bones only, mesh edges only -> never across the pelvis inseam, which is a mesh boundary), pruning of tiny
weights, max-influence enforcement and normalisation after every step."""
from __future__ import annotations

import numpy as np


def normalize(W: np.ndarray, allowed: np.ndarray) -> np.ndarray:
    W = np.where(allowed, np.clip(W, 0.0, None), 0.0)
    s = W.sum(1, keepdims=True)
    return W / np.where(s > 0, s, 1.0)


def laplacian_smooth(W: np.ndarray, geom, allowed: np.ndarray, anchors: np.ndarray, iterations: int, alpha: float) -> np.ndarray:
    W = W.copy()
    free = ~anchors
    for _ in range(iterations):
        avg = np.zeros_like(W)
        cnt = np.zeros(len(W))
        np.add.at(avg, geom.E[:, 0], W[geom.E[:, 1]])
        np.add.at(avg, geom.E[:, 1], W[geom.E[:, 0]])
        np.add.at(cnt, geom.E[:, 0], 1)
        np.add.at(cnt, geom.E[:, 1], 1)
        avg /= np.maximum(cnt, 1)[:, None]
        Wn = (1 - alpha) * W + alpha * avg
        W[free] = Wn[free]
        W = normalize(W, allowed)
    return W


def prune(W: np.ndarray, allowed: np.ndarray, threshold: float, kmax: int) -> tuple[np.ndarray, np.ndarray]:
    W = np.where(W < threshold, 0.0, W)
    for i in np.nonzero((W > 0).sum(1) > kmax)[0]:
        keep = np.argsort(-W[i])[:kmax]
        m = np.zeros(W.shape[1], bool)
        m[keep] = True
        W[i, ~m] = 0.0
    al = allowed & (W > 0)
    return normalize(W, al), al
