"""Module 06 - export helpers: weights that survive Godot's GPU weight path EXACTLY.

Godot path (verified against renders): Polygon2D keeps <= 4 weights per vertex sorted descending (float32), divides
them by their float32 sum, and the canvas renderer converts each to uint16 by TRUNCATION (w * 65535 -> uint16).
Float weights that sum to 1 in float64 can therefore lose 1/65535 (sum 65534) - every such vertex moves by ~1e-5 px
and the rest render changed (4841 px / max 4 on the first export, 74 px / max 2 for a single vertex later).
quantize_u16(): integer counts k_i with sum 65535 (largest remainder, zero stays zero); then encode_for_godot()
chooses float values whose simulated Godot conversion gives exactly k_i (k/65535, else float32 neighbours of k_i/65535
within +-6 ulp per weight: the truncation remainders sum to 0, so every product must round exactly to k_i). The CPU side uses the same k/65535 values."""
from __future__ import annotations

import numpy as np

Q = 65535


def quantize_u16(W: np.ndarray) -> np.ndarray:
    K = np.floor(W * Q).astype(np.int64)
    rem = W * Q - K
    short = Q - K.sum(1)
    for i in np.nonzero(short)[0]:
        nz = np.nonzero(W[i] > 0)[0]
        order = nz[np.argsort(-rem[i, nz])]
        for j in np.resize(order, int(short[i])):
            K[i, j] += 1
    assert (K.sum(1) == Q).all()
    return K / Q


def godot_u16(values: np.ndarray) -> np.ndarray:
    """simulate Polygon2D normalisation + truncating uint16 conversion for one vertex's non-zero weights"""
    w = np.array(sorted([np.float32(x) for x in values], reverse=True), dtype=np.float32)
    tw = np.float32(0.0)
    for x in w:
        tw = np.float32(tw + x)
    n = (w / tw).astype(np.float32)
    return np.floor((n * np.float32(Q)).astype(np.float32)).astype(np.int64)


def encode_for_godot(Wq: np.ndarray) -> tuple[np.ndarray, int]:
    """Wq = k/65535 per vertex (rows). Returns float weights to export + number of vertices that needed an offset."""
    out = Wq.copy()
    fixed = 0
    for i in range(len(Wq)):
        nz = np.nonzero(Wq[i] > 0)[0]
        if len(nz) <= 1:
            continue
        K = np.rint(Wq[i, nz] * Q).astype(np.int64)
        order = np.argsort(-Wq[i, nz], kind="stable")
        if (godot_u16(Wq[i, nz]) == K[order]).all():
            continue
        import itertools
        base = (K / Q).astype(np.float32)
        cands = [[np.float32(b)] for b in base]
        for j, b in enumerate(base):                          # float32 neighbours (ulp steps) of k/65535
            up, dn = np.float32(b), np.float32(b)
            for _ in range(6):
                up = np.nextafter(up, np.float32(2), dtype=np.float32)
                dn = np.nextafter(dn, np.float32(0), dtype=np.float32)
                cands[j] += [up, dn]
        for combo in itertools.product(*cands):
            cand = np.array(combo, dtype=np.float32)
            o = np.argsort(-cand, kind="stable")
            if (godot_u16(cand) == K[o]).all():
                out[i, nz] = cand.astype(np.float64)
                fixed += 1
                break
        else:
            raise RuntimeError(f"vertex {i}: no float encoding reproduces {K} in Godot's uint16 path")
    return out, fixed
