"""Module 06 - pose-aware weight optimisation. Variables: per-vertex softmax logits over the vertex's allowed bones
(anchors fixed). Objective over the TRAINING poses (production weight 1, stress weight stress_pose_weight):
  w_inversion * relu(tau - det F)^2          triangle inversion / collapse   (F = deformation gradient)
  w_area      * relu(a_min - det F)^2 + relu(det F - a_max)^2               area compression / stretch
  w_edge      * relu(r - e_max)^2 + relu(e_min - r)^2                       edge stretch / compression
  w_seam      * |x_A - x_B|^2   on the seam-coordination samples           seam mismatch between meshes
  w_smooth    * sum_edges |W_i - W_j|^2                                     weight smoothness
  w_prior     * |W - W_initial|^2                                           stay close to the anatomical field
  w_cap       * relu(W - cap)^2                                             local bones (e.g. upper_arm in torso) capped
  w_rigid     * |x - M_bone x_rest|^2   mesh vertices under a rigid sprite (head, boots) follow that sprite's bone
  w_curv      * relu(|d turn_i| - curv_tol)^2   Module 06.1: boundary turning-angle change vs rest (silhouette kinks,
                sleeve-edge folds, pointed armpit / crease outlines), boundary vertices near joints only
  w_volume    * relu(v_min - w/w0)^2 + relu(w/w0 - v_max)^2   Module 06.1: joint cross-section width (row end points)
  w_contact   * act(pose) * relu(|x_a - x_b| - tol)^2          Module 06.1: inner-crease contact - the two facing sides of
                                                                the rest-texture crease notch (parent side / child side) must
                                                                close when the joint flexes (skin tucks, no slit)
(triangle terms weighted by rest area / mean area). Analytic gradient, scipy L-BFGS-B. Forbidden bones are
structurally impossible (not in the vertex's allowed set)."""
from __future__ import annotations

import time

import numpy as np
from scipy.optimize import minimize

from kinematics import bone_points


def softmax_masked(Z: np.ndarray, allowed: np.ndarray) -> np.ndarray:
    Zm = np.where(allowed, Z, -np.inf)
    Zm = Zm - Zm.max(1, keepdims=True)
    E = np.where(allowed, np.exp(Zm), 0.0)
    return E / E.sum(1, keepdims=True)


class Problem:
    def __init__(self, geoms: dict, bones: dict, init: dict, poses: list, sk, pairs: list, oc: dict, rigid: list | None = None,
                 curv: dict | None = None, volume: dict | None = None, contact: dict | None = None):
        self.geoms, self.bones, self.oc, self.pairs = geoms, bones, oc, pairs
        self.rigid = rigid or []
        self.curv = curv or {}            # pid -> (idx_prev, idx, idx_next, rest_turn) for selected boundary vertices
        self.volume = volume or {}        # pid -> (ia, ib) row end-point pairs
        self.contact = contact or {}      # pid -> (ia, ib, act (P, m)) crease contact pairs and per-pose activation
        self.pids = list(geoms)
        self.omega = np.array([1.0 if p["class"] == "PRODUCTION" else oc["stress_pose_weight"] for p in poses])
        mats = [sk.skin_mats(p["raw"]) for p in poses]
        self.Q = {pid: np.stack([bone_points(geoms[pid].V, bones[pid], m) for m in mats]) for pid in self.pids}   # (P,n,k,2)
        self.allowed = {pid: init[pid]["allowed"] for pid in self.pids}
        self.free = {pid: init[pid]["allowed"] & ~init[pid]["anchors"][:, None] for pid in self.pids}
        self.W0 = {pid: init[pid]["W0"] for pid in self.pids}
        self.cap = {pid: init[pid].get("cap", np.ones_like(init[pid]["W0"])) for pid in self.pids}
        self.Zfix = {pid: np.log(np.maximum(init[pid]["W0"], 1e-3)) for pid in self.pids}
        self.sizes = [int(self.free[pid].sum()) for pid in self.pids]
        self.nev = 0

    def x0(self, Wstart: dict | None = None) -> np.ndarray:
        parts = []
        for pid in self.pids:
            W = self.W0[pid] if Wstart is None else Wstart[pid]
            Z = np.log(np.maximum(W, 1e-3))
            self.Zfix[pid] = np.where(self.allowed[pid], Z, 0.0)
            parts.append(Z[self.free[pid]])
        return np.concatenate(parts)

    def unpack(self, z: np.ndarray) -> dict:
        out, o = {}, 0
        for pid, s in zip(self.pids, self.sizes):
            Z = self.Zfix[pid].copy()
            Z[self.free[pid]] = z[o:o + s]
            o += s
            out[pid] = softmax_masked(Z, self.allowed[pid])
        return out

    def energy(self, z: np.ndarray):
        oc = self.oc
        Ws = self.unpack(z)
        E = 0.0
        gX = {}
        X = {}
        for pid in self.pids:
            g = self.geoms[pid]
            Xp = np.einsum("nk,pnkd->pnd", Ws[pid], self.Q[pid])
            X[pid] = Xp
            gx = np.zeros_like(Xp)
            # triangles
            a, b, c = g.T[:, 0], g.T[:, 1], g.T[:, 2]
            D = np.stack([Xp[:, b] - Xp[:, a], Xp[:, c] - Xp[:, a]], axis=-1)           # (P,T,2,2)
            F = np.einsum("ptij,tjk->ptik", D, g.Dinv0)
            J = F[..., 0, 0] * F[..., 1, 1] - F[..., 0, 1] * F[..., 1, 0]
            aw = (g.A0 / g.A0.mean())[None] * self.omega[:, None]
            e1 = np.clip(oc["collapse_tau"] - J, 0, None)
            e2 = np.clip(oc["area_min"] - J, 0, None)
            e3 = np.clip(J - oc["area_max"], 0, None)
            E += float((aw * (oc["w_inversion"] * e1 ** 2 + oc["w_area"] * (e2 ** 2 + e3 ** 2))).sum())
            dJ = aw * (-2 * oc["w_inversion"] * e1 - 2 * oc["w_area"] * e2 + 2 * oc["w_area"] * e3)
            cof = np.stack([np.stack([F[..., 1, 1], -F[..., 1, 0]], -1), np.stack([-F[..., 0, 1], F[..., 0, 0]], -1)], -2)
            dF = dJ[..., None, None] * cof
            dD = np.einsum("ptik,tjk->ptij", dF, g.Dinv0)
            c0, c1 = dD[..., 0], dD[..., 1]
            for idx, val in ((b, c0), (c, c1), (a, -(c0 + c1))):
                np.add.at(gx, (slice(None), idx), val)
            # edges
            i, j = g.E[:, 0], g.E[:, 1]
            d = Xp[:, i] - Xp[:, j]
            ln = np.linalg.norm(d, axis=-1) + 1e-9
            r = ln / g.L0[None]
            es = np.clip(r - oc["edge_max"], 0, None)
            ec = np.clip(oc["edge_min"] - r, 0, None)
            om = self.omega[:, None]
            E += float((om * oc["w_edge"] * (es ** 2 + ec ** 2)).sum())
            dr = om * oc["w_edge"] * 2 * (es - ec)
            gd = (dr / (ln * g.L0[None]))[..., None] * d
            np.add.at(gx, (slice(None), i), gd)
            np.add.at(gx, (slice(None), j), -gd)
            if pid in self.curv and oc.get("w_curv", 0.0) > 0:
                ip, ic, inx, t0 = self.curv[pid]
                A = Xp[:, ip] - Xp[:, ic]
                Bv = Xp[:, inx] - Xp[:, ic]
                y = A[..., 0] * Bv[..., 1] - A[..., 1] * Bv[..., 0]
                x = (A * Bv).sum(-1)
                th = np.arctan2(y, x)
                d = (th - t0[None] + np.pi) % (2 * np.pi) - np.pi
                ex = np.clip(np.abs(d) - oc["curv_tol"], 0, None)
                om = self.omega[:, None]
                E += float((oc["w_curv"] * om * ex ** 2).sum())
                g = oc["w_curv"] * om * 2 * ex * np.sign(d)
                den = x ** 2 + y ** 2 + 1e-12
                gy, gxx = g * x / den, -g * y / den
                dA = gy[..., None] * np.stack([Bv[..., 1], -Bv[..., 0]], -1) + gxx[..., None] * Bv
                dB = gy[..., None] * np.stack([-A[..., 1], A[..., 0]], -1) + gxx[..., None] * A
                np.add.at(gx, (slice(None), ip), dA)
                np.add.at(gx, (slice(None), inx), dB)
                np.add.at(gx, (slice(None), ic), -(dA + dB))
            if pid in self.volume and oc.get("w_volume", 0.0) > 0:
                ia, ib, w0 = self.volume[pid]
                dv = Xp[:, ia] - Xp[:, ib]
                ln = np.linalg.norm(dv, axis=-1) + 1e-9
                r = ln / w0[None]
                lo = np.clip(oc["volume_min"] - r, 0, None)
                hi = np.clip(r - oc["volume_max"], 0, None)
                om = self.omega[:, None]
                E += float((oc["w_volume"] * om * (lo ** 2 + hi ** 2)).sum())
                g = (oc["w_volume"] * om * 2 * (hi - lo) / (ln * w0[None]))[..., None] * dv
                np.add.at(gx, (slice(None), ia), g)
                np.add.at(gx, (slice(None), ib), -g)
            if pid in self.contact and oc.get("w_contact", 0.0) > 0:
                ia, ib, act = self.contact[pid]
                dv = Xp[:, ia] - Xp[:, ib]
                ln = np.linalg.norm(dv, axis=-1) + 1e-9
                ex = np.clip(ln - oc["contact_tol_px"], 0, None)
                E += float((oc["w_contact"] * act * ex ** 2).sum())
                g = (oc["w_contact"] * act * 2 * ex / ln)[..., None] * dv
                np.add.at(gx, (slice(None), ia), g)
                np.add.at(gx, (slice(None), ib), -g)
            gX[pid] = gx
        for pr in self.pairs:
            ya = X[pr["a"]][:, pr["ia"]]
            yb = np.einsum("mk,pmkd->pmd", pr["bary"], X[pr["b"]][:, pr["tri"]])
            y = ya - yb
            om = self.omega[:, None, None]
            E += float((oc["w_seam"] * om * y ** 2).sum())
            gy = 2 * oc["w_seam"] * om * y
            np.add.at(gX[pr["a"]], (slice(None), pr["ia"]), gy)
            for kk in range(3):
                np.add.at(gX[pr["b"]], (slice(None), pr["tri"][:, kk]), -gy * pr["bary"][None, :, kk, None])
        for rp in self.rigid:
            pid = rp["mesh"]
            tgt = self.Q[pid][:, rp["ia"], rp["k"]]                         # (P,m,2) rigid motion with the sprite's bone
            y = X[pid][:, rp["ia"]] - tgt
            om = self.omega[:, None, None]
            wr = oc.get("w_rigid", 0.0) * rp.get("w", 1.0)          # Module 06.1: optional per-pair multiplier (absent -> 1, v1 unchanged)
            E += float((wr * om * y ** 2).sum())
            np.add.at(gX[pid], (slice(None), rp["ia"]), 2 * wr * om * y)
        grads = []
        for pid in self.pids:
            g = self.geoms[pid]
            W = Ws[pid]
            G = np.einsum("pnd,pnkd->nk", gX[pid], self.Q[pid])
            # smoothness + prior
            dW = W[g.E[:, 0]] - W[g.E[:, 1]]
            E += oc["w_smooth"] * float((dW ** 2).sum())
            gs = np.zeros_like(W)
            np.add.at(gs, g.E[:, 0], 2 * oc["w_smooth"] * dW)
            np.add.at(gs, g.E[:, 1], -2 * oc["w_smooth"] * dW)
            E += oc["w_prior"] * float(((W - self.W0[pid]) ** 2).sum())
            ex = np.clip(W - self.cap[pid], 0, None)
            E += oc.get("w_cap", 0.0) * float((ex ** 2).sum())
            G = G + gs + 2 * oc["w_prior"] * (W - self.W0[pid]) + 2 * oc.get("w_cap", 0.0) * ex
            gZ = W * (G - (W * G).sum(1, keepdims=True))
            grads.append(gZ[self.free[pid]])
        self.nev += 1
        return E, np.concatenate(grads)

    def solve(self, Wstart: dict | None = None, max_iter: int | None = None) -> dict:
        z0 = self.x0(Wstart)
        t0 = time.time()
        e0, _ = self.energy(z0)
        res = minimize(self.energy, z0, jac=True, method="L-BFGS-B", options={"maxiter": max_iter or self.oc["max_iter"], "maxcor": 20})
        return {"W": self.unpack(res.x), "energy_initial": float(e0), "energy_final": float(res.fun), "iterations": int(res.nit),
                "evaluations": self.nev, "converged": bool(res.success), "message": str(res.message), "seconds": round(time.time() - t0, 1),
                "variables": int(len(z0))}
