#!/usr/bin/env python3
"""Module 06.2I - hard local-bone caps on FINAL Godot weight arrays.
The optimiser treats `local_bone_constraints[*].cap` (e.g. torso may follow upper_arm_* by at most 0.35) as a penalty, so a few
vertices ended slightly above it (Module 06: 0.373, Module 06.1 v2: 0.3554). This pass makes the cap HARD in unorm16 integer space:
  k_cap = floor(cap * 65535); excess units go to the vertex's other influences proportionally (largest remainder),
  never to a new bone, never to another capped bone; sum k == 65535 is preserved; dense weights re-encoded with the
  Godot-exact encoder (weight_exporter.encode_for_godot) so Godot reproduces k exactly."""
from __future__ import annotations

import numpy as np

from weight_exporter import encode_for_godot

Q = 65535


def enforce(part: dict) -> dict:
    caps = {b: float(c["cap"]) for b, c in (part.get("local_bone_constraints") or {}).items() if c.get("cap") is not None and float(c["cap"]) < 1.0}
    rep = {"caps": caps, "vertices_changed": 0, "max_weight_before": {}, "max_weight_after": {}, "max_abs_change": 0.0, "changed_vertex_ids": []}
    if not caps:
        return rep
    bones = list(part["dense_weights"].keys())
    n = part["vertex_count"]
    K = np.zeros((n, len(bones)), np.int64)
    for i, pv in enumerate(part["per_vertex"]):
        for b, x in pv:
            K[i, bones.index(b)] = int(round(x * Q))
    assert (K.sum(1) == Q).all(), "per_vertex weights are not unorm16 (sum k != 65535)"
    K0 = K.copy()
    for b, cap in caps.items():
        if b not in bones:
            continue
        j = bones.index(b)
        kc = int(np.floor(cap * Q))
        rep["max_weight_before"][b] = float(K[:, j].max() / Q)
        for i in np.nonzero(K[:, j] > kc)[0]:
            ex = int(K[i, j] - kc)
            K[i, j] = kc
            recv = [t for t in np.nonzero(K[i] > 0)[0] if t != j and bones[t] not in caps]
            assert recv, f"vertex {i}: no uncapped influence to receive {ex} units of {b}"
            share = K[i, recv] / K[i, recv].sum() * ex
            add = np.floor(share).astype(np.int64)
            for t in np.array(recv)[np.argsort(-(share - add))][: ex - int(add.sum())]:
                add[recv.index(t)] += 1
            K[i, recv] += add
        rep["max_weight_after"][b] = float(K[:, j].max() / Q)
    assert (K.sum(1) == Q).all() and ((K > 0).sum(1) <= 4).all() and ((K0 > 0) | (K == 0)).all()   # no new influences
    ch = np.nonzero((K != K0).any(1))[0]
    rep["vertices_changed"] = int(len(ch))
    rep["changed_vertex_ids"] = ch.tolist()
    rep["max_abs_change"] = float(np.abs(K - K0).max() / Q)
    if len(ch):
        W = K / Q
        Wg, _ = encode_for_godot(W)
        part["dense_weights"] = {b: Wg[:, j].tolist() for j, b in enumerate(bones)}
        part["per_vertex"] = [[[bones[j], float(W[i, j])] for j in np.nonzero(W[i] > 0)[0]] for i in range(n)]
        part.setdefault("validity", {})
        if isinstance(part["validity"], dict):
            part["validity"]["hard_caps_06_2I"] = {k: v for k, v in rep.items() if k != "changed_vertex_ids"}
    return rep
