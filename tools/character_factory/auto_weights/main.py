#!/usr/bin/env python3
"""Module 06 - Auto Weight Painting & Deformation Optimization (Huyen Thoai FC Character Factory).

  python tools/character_factory/auto_weights/main.py --base assets/characters/base

Inputs (read-only, accepted Module 05.1 baseline): character_definition_v3.json, skeleton_definition.json,
anatomical_landmarks.json, mesh_definition_v1_1.json, mesh_smoke_test_weights_v1_1.json (comparison only).
Outputs (new, versioned): metadata/skin_weights_definition_v1.json (production), skin_weights_initial_v1.json
(initial field, comparison only), weights_python_validation.json, tests/auto_weights/pose_sets.json.
Pipeline: candidates -> anatomical joint fields (+ pelvis inseam gate) -> constrained Laplacian smoothing ->
pose-aware L-BFGS optimisation (training poses only) -> prune / normalise -> validation on separate production,
holdout and motion poses. No per-vertex hand-set weights."""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import baselines  # noqa: E402
from anatomical_region_analyzer import JointField, MeshGeom, joint_widths  # noqa: E402
from bone_candidate_resolver import candidates, forbidden_report  # noqa: E402
from initial_weight_generator import generate  # noqa: E402
from kinematics import Skeleton  # noqa: E402
from pelvis_weight_solver import InseamGate, region_forbid  # noqa: E402
from pose_constraint_optimizer import Problem  # noqa: E402
from pose_library import Poses  # noqa: E402
from seam_weight_coordinator import build_pairs, build_rigid_pairs, rigid_mismatch  # noqa: E402
from weight_constraint_solver import laplacian_smooth, prune  # noqa: E402
from weight_exporter import encode_for_godot, quantize_u16  # noqa: E402
from weight_validator import joint_width_change, pose_report, validity  # noqa: E402

SCHEMA = "1.0.0"


def sha(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def res_path(p: Path, project: Path) -> str:
    return "res://" + str(Path(p).resolve().relative_to(project.resolve())).replace("\\", "/")


def dump(p: Path, obj) -> None:
    def default(o):
        if isinstance(o, (np.floating,)):
            return float(o)
        if isinstance(o, (np.integer,)):
            return int(o)
        if isinstance(o, np.bool_):
            return bool(o)
        if isinstance(o, np.ndarray):
            return o.tolist()
        raise TypeError(type(o))
    p.write_text(json.dumps(obj, indent=1, default=default))


def mesh_hash(m: dict) -> str:
    h = hashlib.sha256()
    h.update(json.dumps([m["vertices_texture_local"], m["triangle_indices"], m["uv_coordinates"], m["internal_vertex_count"]]).encode())
    return h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", type=Path, default=Path("assets/characters/base"))
    ap.add_argument("--project", type=Path, default=Path("."))
    ap.add_argument("--config", type=Path, default=HERE / "weight_config.json")
    # Module 06.1: versioned runs (defaults = Module 06 behaviour)
    ap.add_argument("--mesh", default="mesh_definition_v1_1.json")
    ap.add_argument("--mesh-set-id", default="base_body_v2_hybrid_mesh_v1_1")
    ap.add_argument("--out", default="skin_weights_definition_v1.json")
    ap.add_argument("--initial-out", default="skin_weights_initial_v1.json")
    ap.add_argument("--pyval-out", default="weights_python_validation.json")
    ap.add_argument("--pose-sets-out", default="tests/auto_weights/pose_sets.json")
    ap.add_argument("--weight-set-id", default=None, help="override weight_set_id (e.g. Module 06 method applied to mesh v1_2)")
    ap.add_argument("--character-definition", default="character_definition_v3.json")
    ap.add_argument("--optimize-parts", default=None, help="Module 06.2 local optimisation: comma list of parts to optimise; every other part is FROZEN")
    ap.add_argument("--freeze-from", default=None, help="weights file (metadata/) giving the frozen parts' weights")
    ap.add_argument("--freeze-map", default="", help="per-part override of --freeze-from, e.g. arm_near=skin_weights_definition_v1.json")
    ap.add_argument("--no-cache", action="store_true", help="Module 06.1J: ignore the weight optimisation cache (independent verification)")
    a = ap.parse_args()
    msuf = a.mesh[len("mesh_definition"):-len(".json")]
    base, project = a.base, a.project
    md = base / "metadata"
    t_start = time.time()
    cfg = json.loads(a.config.read_text())
    if a.weight_set_id:
        cfg["weight_set_id"] = a.weight_set_id
    inputs = {k: md / v for k, v in {"character_definition": a.character_definition, "skeleton_definition": "skeleton_definition.json",
                                      "anatomical_landmarks": "anatomical_landmarks.json", "mesh_definition": a.mesh,
                                      "mesh_joint_regions": f"mesh_joint_regions{msuf}.json", "mesh_quality_report": f"mesh_quality_report{msuf}.json",
                                      "mesh_coverage_report": f"mesh_coverage_report{msuf}.json", "module05_1_report": "module05_1_validation_report.json",
                                      "smoke_weights_v1_1": "mesh_smoke_test_weights_v1_1.json", "technical_debt": "technical_debt.json"}.items()}
    hashes = {k: sha(p) for k, p in inputs.items()}
    accepted_w = [md / f for f in ("skin_weights_definition_v1.json", "skin_weights_initial_v1.json", "mesh_definition_v1_1.json") if (md / f).exists() and f not in (a.out, a.initial_out)]
    guard = {p: sha(p) for p in [inputs["character_definition"], inputs["skeleton_definition"], inputs["mesh_definition"]] + accepted_w +
             sorted((base / "parts_completed_v2").glob("*.png")) + sorted((base / "parts_completed_v3").glob("*.png"))}
    sk = Skeleton(inputs["skeleton_definition"])
    mdef = json.loads(inputs["mesh_definition"].read_text())
    cdef = json.loads(inputs["character_definition"].read_text())
    lms = json.loads(inputs["anatomical_landmarks"].read_text())["landmarks"]
    smoke = json.loads(inputs["smoke_weights_v1_1"].read_text())
    assert mdef["mesh_set_id"] == a.mesh_set_id, mdef["mesh_set_id"]
    widths = joint_widths(mdef)
    joints = {j: JointField(j, c, sk, lms, widths) for j, c in cfg["joints"].items()}
    geoms = {p: MeshGeom(p, m) for p, m in mdef["meshes"].items()}
    gate = InseamGate(mdef["meshes"]["pelvis"], cfg["pelvis"], lms)

    # 1-3 candidates, initial fields, smoothing
    init, cand_doc = {}, {}
    for pid, pc in cfg["parts"].items():
        bones = candidates(pid, pc, joints, sk.bones, cfg["isolation"])
        gates, forbid = None, None
        if pc.get("inseam_gate"):
            gn, gf, _ = gate.gates(geoms[pid].V)
            gates = {"hip_near": gn, "hip_far": gf}
            forbid = region_forbid(geoms[pid], bones, cfg["pelvis"].get("region_isolation", {}))
        r = generate(geoms[pid], pc, joints, bones, cfg, gates, lms, widths, forbid)
        r["bones"] = bones
        r["W_field"] = r["W0"]
        r["W0"] = laplacian_smooth(r["W0"], geoms[pid], r["allowed"], r["anchors"], cfg["smoothing"]["iterations"], cfg["smoothing"]["alpha"])
        init[pid] = r
        cand_doc[pid] = {"candidate_bone_ids": bones, "module05_candidate_bone_ids": mdef["meshes"][pid]["candidate_bone_ids"],
                         "isolation": forbidden_report(pid, bones), "local_bones": pc.get("local_bones", {})}

    # Module 06.2: local optimisation - frozen parts keep their selected weights EXACTLY (all vertices anchored, support = W > 0)
    frozen_src = {}
    if a.optimize_parts:
        opt_parts = set(a.optimize_parts.split(","))
        fmap = dict(kv.split("=") for kv in a.freeze_map.split(",") if kv)
        for pid in init:
            if pid in opt_parts:
                continue
            fpath = base / "metadata" / fmap.get(pid, a.freeze_from)
            dense = json.loads(fpath.read_text())["meshes"][pid]["dense_weights"]
            n = geoms[pid].V.shape[0]
            assert all(len(v) == n for v in dense.values()), f"frozen weights of {pid} do not match the mesh vertex count"
            bl = list(init[pid]["bones"]) + [b for b in dense if b not in init[pid]["bones"]]
            Wf = np.zeros((n, len(bl)))
            for b, v in dense.items():
                Wf[:, bl.index(b)] = np.array(v, float)
            Wf /= Wf.sum(1, keepdims=True)
            init[pid].update(bones=bl, W0=Wf, W_field=Wf, allowed=Wf > 0, anchors=np.ones(n, bool), cap=np.ones_like(Wf))
            cand_doc[pid]["frozen_from"] = fpath.name
            frozen_src[pid] = {"file": fpath.name, "sha256": sha(fpath)}
        print("local optimisation: optimise", sorted(opt_parts), "frozen", {p: v["file"] for p, v in frozen_src.items()})
    pairs = build_pairs(geoms, joints, cfg["seam_coordination"])
    # Module 06.1 optional terms: boundary curvature near joints, joint cross-section volume
    curv, volume = {}, {}
    if cfg.get("curvature"):
        cc = cfg["curvature"]
        for pid, g in geoms.items():
            nb = mdef["meshes"][pid]["boundary_vertex_count"]
            sel = np.zeros(nb, bool)
            for jid in cc["joints"]:
                J = joints[jid]
                if J.width:
                    sel |= np.linalg.norm(g.V[:nb] - J.J, axis=1) <= cc["radius_k"] * J.width
            ic = np.nonzero(sel)[0]
            if len(ic):
                ip, inx = (ic - 1) % nb, (ic + 1) % nb
                A, Bv = g.V[ip] - g.V[ic], g.V[inx] - g.V[ic]
                t0 = np.arctan2(A[:, 0] * Bv[:, 1] - A[:, 1] * Bv[:, 0], (A * Bv).sum(1))
                curv[pid] = (ip, ic, inx, t0)
    if cfg.get("volume"):
        for pid, g in geoms.items():
            nb = mdef["meshes"][pid]["boundary_vertex_count"]
            ia, ib, w0 = [], [], []
            for row, ids in g.rows().items():
                if row.split(":")[0] not in cfg["volume"]["joints"]:
                    continue
                bids = list(ids)                      # row = joint cross-section (interior vertices); end points = width
                if len(bids) >= 2:
                    P = g.V[bids]
                    D = np.linalg.norm(P[:, None] - P[None], axis=2)
                    x, y = np.unravel_index(np.argmax(D), D.shape)
                    ia.append(bids[x]); ib.append(bids[y]); w0.append(D[x, y])
            if ia:
                volume[pid] = (np.array(ia), np.array(ib), np.array(w0))
    rigid_pairs = build_rigid_pairs(geoms, joints, cfg["rigid_attachments"], cdef, base, {p: init[p]["bones"] for p in init})
    P = Poses(sk)
    train = P.training(cfg["holdout"]["seed"], cfg.get("training"))
    prod = P.production()
    contact_pairs, contact_doc = {}, {}
    if cfg.get("contact"):
        cc = cfg["contact"]
        zones = mdef.get("adaptive_padding", {}).get("zones", {})
        for pid, g in geoms.items():
            nb = mdef["meshes"][pid]["boundary_vertex_count"]
            off = np.array(mdef["meshes"][pid]["polygon_position_character"], float)
            for z in zones.get(pid, []):
                jid = z["joint"]
                if jid not in cc["joints"] or z.get("inner") is None:
                    continue
                child = cc["joints"][jid]
                o = sk.rest_global[child][:2, 2]
                kids = [b for b in sk.bones if sk.parent[b] == child]
                cdir = sk.rest_global[kids[0]][:2, 2] - o
                cdir /= np.linalg.norm(cdir)
                W = float(z["joint_width_px"])
                inner = np.array(z["inner"], float)
                B = g.V[:nb]
                rel = B - o
                sel = (np.linalg.norm(rel, axis=1) <= cc["radius_k"] * W) & (rel @ inner > -cc["inner_margin_k"] * W)
                side = rel @ cdir
                ch_ids = np.nonzero(sel & (side > 0))[0]
                pa_ids = np.nonzero(sel & (side <= 0))[0]
                if not len(ch_ids) or not len(pa_ids):
                    continue
                bands = cc.get("bands") or [{"bend_deg": cc["bend_deg"], "act_deg": cc["act_deg"]}]   # 06.2: per-angle-band pair sets
                for band in bands:
                    ang = sk.anat({child: band["bend_deg"]})[child]
                    R = np.array([[np.cos(ang), -np.sin(ang)], [np.sin(ang), np.cos(ang)]])
                    bent = (B[ch_ids] - o) @ R.T + o
                    D = np.linalg.norm(bent[:, None] - B[pa_ids][None], axis=2)
                    pairs_j = {}
                    for k, ci in enumerate(ch_ids):
                        m = int(np.argmin(D[k]))
                        if D[k, m] <= cc["max_pair_k"] * W:
                            pairs_j[(int(ci), int(pa_ids[m]))] = float(D[k, m])
                    if not pairs_j:
                        continue
                    ia = np.array([k[0] for k in pairs_j]); ib = np.array([k[1] for k in pairs_j])
                    contact_doc.setdefault(pid, []).append({"joint": jid, "child_bone": child, "pairs": [[int(x), int(y)] for x, y in zip(ia, ib)],
                                                            "bent_rest_distance_px": [round(pairs_j[k], 2) for k in pairs_j]})
                    sign = sk.sign.get(child, 1)
                    act = []
                    for p in train:
                        flex = np.degrees(float(p["raw"].get(child, 0.0))) * sign
                        if "window" in band:      # rise w0->w1, fall w2->w3 (smoothstep)
                            w0, w1, w2, w3 = band["window"]
                            u = np.clip((flex - w0) / (w1 - w0), 0, 1)
                            d_ = np.clip((w3 - flex) / (w3 - w2), 0, 1)
                            act.append((u * u * (3 - 2 * u)) * (d_ * d_ * (3 - 2 * d_)))
                        else:
                            t = np.clip((flex - band["act_deg"][0]) / (band["act_deg"][1] - band["act_deg"][0]), 0, 1)
                            act.append(t * t * (3 - 2 * t))
                    act = np.repeat(np.array(act)[:, None], len(ia), 1)
                    if pid in contact_pairs:
                        ia0, ib0, act0 = contact_pairs[pid]
                        ia, ib, act = np.r_[ia0, ia], np.r_[ib0, ib], np.c_[act0, act]
                    contact_pairs[pid] = (ia, ib, act)
        print("crease contact pairs", {p: len(v[0]) for p, v in contact_pairs.items()})
    sweeps = P.sweeps()
    hold = P.holdout(cfg["holdout"]["seed"], cfg["holdout"]["count"], cfg["holdout"]["active_bones_min"], cfg["holdout"]["active_bones_max"])
    h2c = cfg.get("holdout_v2")
    hold2 = P.holdout(h2c["seed"], h2c["count"], h2c["active_bones_min"], h2c["active_bones_max"]) if h2c else []
    for h in hold2:
        h["name"] = h["name"].replace("holdout_", "holdout2_")
    near = P.near_limit(h2c["seed"] + 1, h2c["near_limit_count"]) if h2c else []
    strs = P.stress_group(h2c["seed"] + 2, h2c["stress_count"]) if h2c else []
    motions = P.motions(96)
    tnames = {p["name"] for p in train}
    assert not (tnames & set(prod)) and not (tnames & {h["name"] for h in hold + hold2 + near + strs}), "training must not contain validation / holdout poses"

    # 4 optimisation
    bones = {p: init[p]["bones"] for p in init}
    prob = Problem(geoms, bones, {p: {"W0": init[p]["W0"], "allowed": init[p]["allowed"], "anchors": init[p]["anchors"], "cap": init[p]["cap"]} for p in init},
                   train, sk, pairs, cfg["optimizer"], rigid_pairs, curv, volume, contact_pairs)
    import pickle
    code_files = [HERE / f for f in ("pose_constraint_optimizer.py", "initial_weight_generator.py", "anatomical_region_analyzer.py", "pelvis_weight_solver.py",
                                     "seam_weight_coordinator.py", "pose_library.py", "kinematics.py", "weight_constraint_solver.py", "bone_candidate_resolver.py")]
    ckey = hashlib.sha256(json.dumps({"config": sha(a.config) if "inversion_refine" not in cfg else hashlib.sha256(json.dumps({k: v for k, v in json.loads(a.config.read_text()).items() if k != "inversion_refine"}, sort_keys=True).encode()).hexdigest(), "mesh": hashes["mesh_definition"], "skeleton": hashes["skeleton_definition"],
                                      "landmarks": hashes["anatomical_landmarks"], "cdef": hashes["character_definition"], "smoke": hashes["smoke_weights_v1_1"],
                                      "code": [sha(f) for f in code_files],
                                      **({"optimize_parts": a.optimize_parts, "frozen": frozen_src} if a.optimize_parts else {})}, sort_keys=True).encode()).hexdigest()
    cdir = project / "tests/deformation_refine/cache/weight_opt"
    cfile = cdir / f"{ckey}.pkl"
    cache_info = {"key": ckey, "hit": False, "used": not a.no_cache}
    if not a.no_cache and cfile.exists():
        opt = pickle.loads(cfile.read_bytes())
        cache_info["hit"] = True
        print("weight optimisation cache HIT", ckey[:12])
    else:
        opt = prob.solve()
        cdir.mkdir(parents=True, exist_ok=True)
        cfile.write_bytes(pickle.dumps(opt))
        print("weight optimisation cache MISS -> solved and stored", ckey[:12])
    W_opt = opt["W"]
    W_prod, allowed_final = {}, {}
    for pid in W_opt:
        W_prod[pid], allowed_final[pid] = prune(W_opt[pid], init[pid]["allowed"], cfg["prune_below"], cfg["max_influences"])
    # pruning check on training production poses; refine with the pruned support if it re-introduced inversions
    thr = cfg["quality_thresholds"]["production"]
    def train_inversions(Ws):
        n = 0
        for p in train:
            if p["class"] == "PRODUCTION":
                n += pose_report(geoms, bones, Ws, sk.skin_mats(p["raw"]), thr, [])["total"]["inverted"]
        return n
    refine = None
    inv_opt, inv_pruned = train_inversions(W_opt), train_inversions(W_prod)
    rcfg = cfg.get("inversion_refine")      # Module 06.1C: zero production inversions is a hard constraint (absent in the v1 config -> v1 unchanged)
    if inv_pruned > inv_opt or (rcfg and inv_pruned > 0):
        rounds = []
        for rnd in range(rcfg["max_rounds"] if rcfg else 1):
            oc = dict(cfg["optimizer"], **({"w_inversion": cfg["optimizer"]["w_inversion"] * rcfg["inversion_boost"] ** (rnd + 1)} if rcfg else {}))
            prob2 = Problem(geoms, bones, {p: {"W0": init[p]["W0"], "allowed": allowed_final[p],
                                               "anchors": (allowed_final[p].sum(1) == 1) | (p in frozen_src), "cap": init[p]["cap"]} for p in init},
                            train, sk, pairs, oc, rigid_pairs, curv, volume, contact_pairs)
            r2 = prob2.solve(W_prod, max_iter=rcfg["max_iter"] if rcfg else 150)
            for pid in r2["W"]:
                W_prod[pid], allowed_final[pid] = prune(r2["W"][pid], allowed_final[pid], cfg["prune_below"], cfg["max_influences"])
            n_after = train_inversions(W_prod)
            rounds.append({k: v for k, v in r2.items() if k != "W"} | {"w_inversion": oc["w_inversion"], "training_production_inversions_after": n_after})
            print("inversion refine round", rnd, "w_inversion", oc["w_inversion"], "->", n_after)
            if n_after == 0 or not rcfg:
                break
        refine = rounds[0] if not rcfg else {"rounds": rounds}
    # Godot GPU weights are 16-bit: export exactly representable weights (sum == 1 exactly after the conversion)
    for pid in W_prod:
        W_prod[pid] = quantize_u16(W_prod[pid])
        init[pid]["W0"] = quantize_u16(init[pid]["W0"])
    opt_doc = {k: v for k, v in opt.items() if k != "W"}
    opt_doc.update({"local_optimisation": {"optimized": a.optimize_parts, "frozen": frozen_src} if a.optimize_parts else None,
                    "training_production_inversions_before_prune": inv_opt, "after_prune": inv_pruned, "refine_after_prune": refine, "cache": cache_info})

    # 5 validity
    val = {}
    for pid in init:
        val[pid] = validity(pid, W_prod[pid], bones[pid], cand_doc[pid]["candidate_bone_ids"], init[pid]["anchors"], init[pid]["W0"], cfg["max_influences"])

    # 6 metrics: single | temporary | initial | optimized
    tmp_ok = all(len(next(iter((smoke.get("two_bone", {}).get(p) or smoke.get("hip_coordinated", {}).get(p) or {"bones": {"x": [0] * m["vertex_count"]}})["bones"].values()))) == m["vertex_count"]
                 for p, m in mdef["meshes"].items())
    sets = {"module05_single": baselines.single(mdef), **({"module05_1_temporary": baselines.temporary(mdef, smoke)} if tmp_ok else {}),
            "module06_initial": {p: (bones[p], init[p]["W0"]) for p in init}, "module06_optimized": {p: (bones[p], W_prod[p]) for p in init}}
    def run_set(S, poses: dict, widths_too=False):
        bs, Ws = {p: S[p][0] for p in S}, {p: S[p][1] for p in S}
        out = {}
        for k, p in poses.items():
            mats = sk.skin_mats(p["raw"])
            rep = pose_report(geoms, bs, Ws, mats, thr, pairs, with_widths=widths_too)
            rep["rigid_attachment"] = rigid_mismatch(rigid_pairs, rep["X"], mats=mats, geoms=geoms)
            rep.pop("X")
            out[k] = {"class": p["class"], **rep}
        return out
    metrics = {}
    for sname, S in sets.items():
        metrics[sname] = {"production": run_set(S, prod, True), "sweeps": run_set(S, sweeps, True),
                          "holdout": run_set(S, {h["name"]: h for h in hold}),
                          **({"holdout_v2": run_set(S, {h["name"]: h for h in hold2}), "near_limit": run_set(S, {h["name"]: h for h in near}),
                              "stress_group": run_set(S, {h["name"]: h for h in strs})} if h2c else {}),
                          "motions": {m: run_set(S, {f"{m}#{i:02d}": {"raw": r, "class": P.classify(r)} for i, r in enumerate(seq)}) for m, seq in motions.items()}}

    # pelvis independence + left/right leakage
    def pelvis_independence(S):
        bs, Ws = {p: S[p][0] for p in S}, {p: S[p][1] for p in S}
        g = geoms["pelvis"]
        regs = g.regions
        near = np.array(["region:near_shorts_leg" in r for r in regs])
        far = np.array(["region:far_shorts_leg" in r for r in regs])
        waist = np.array(["region:waist" in r for r in regs])
        out = {}
        for bone, other_mask, own_mask in (("thigh_near", far, near), ("thigh_far", near, far)):
            for ang in (-30, 30):
                raw = sk.anat({bone: ang})
                rep = pose_report(geoms, bs, Ws, sk.skin_mats(raw), thr, [])
                d = np.linalg.norm(rep["X"]["pelvis"] - g.V, axis=1)
                other_leg = "leg_far" if bone == "thigh_near" else "leg_near"
                dl = np.linalg.norm(rep["X"][other_leg] - geoms[other_leg].V, axis=1)
                out[f"{bone}@{ang:+d}"] = {"other_shorts_leg_max_disp_px": round(float(d[other_mask].max()), 3),
                                           "other_shorts_leg_mean_disp_px": round(float(d[other_mask].mean()), 3),
                                           "own_shorts_leg_mean_disp_px": round(float(d[own_mask].mean()), 3),
                                           "waist_max_disp_px": round(float(d[waist].max()), 3),
                                           "pelvis_vertices_moving_gt_1px_ratio": round(float((d > 1).mean()), 3),
                                           "other_leg_mesh_max_disp_px": round(float(dl.max()), 3)}
        return out
    def leakage(S):
        out = {}
        g = geoms["pelvis"]
        bs, W = S["pelvis"]
        near = np.array(["region:near_shorts_leg" in r for r in g.regions])
        far = np.array(["region:far_shorts_leg" in r for r in g.regions])
        def wb(b, mask):
            return round(float(W[mask, bs.index(b)].max()), 4) if b in bs else 0.0
        out["pelvis_near_shorts_max_thigh_far_weight"] = wb("thigh_far", near)
        out["pelvis_far_shorts_max_thigh_near_weight"] = wb("thigh_near", far)
        for pid in ("arm_near", "arm_far", "leg_near", "leg_far"):
            other = "_far" if pid.endswith("_near") else "_near"
            bsp, Wp = S[pid]
            out[f"{pid}_cross_side_weight_max"] = round(float(max([Wp[:, j].max() for j, b in enumerate(bsp) if b.endswith(other)] or [0.0])), 4)
        return out
    independence = {s: pelvis_independence(S) for s, S in sets.items()}
    if not tmp_ok:
        print("module05_1_temporary baseline skipped: its smoke weights belong to mesh v1_1 (compared on Godot renders instead)")
    leak = {s: leakage(S) for s, S in sets.items()}

    # 7 export
    for p, h in guard.items():
        assert sha(p) == h, f"input changed during the run: {p}"
    now = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    jr = {jid: j.describe() for jid, j in joints.items()}
    encoded_counts = {}
    def mesh_entry(pid, W, allowed, label):
        m = mdef["meshes"][pid]
        used = [j for j, b in enumerate(bones[pid]) if W[:, j].max() > 0]
        Wg, nfix = encode_for_godot(W)
        encoded_counts[f"{label}/{pid}"] = nfix
        jw_rest = {}
        return {
            "part_id": pid, "mesh_definition_hash": mesh_hash(m), "texture_path": m["texture_path"], "texture_hash": m["texture_hash"],
            "skeleton_definition_hash": hashes["skeleton_definition"], "vertex_count": m["vertex_count"], "internal_vertex_count": m["internal_vertex_count"],
            "vertex_order": "identical to mesh_definition_v1_1.json (boundary first, internal last)",
            "candidate_bone_ids": bones[pid], "bound_bone_ids": [bones[pid][j] for j in used],
            "dense_weights": {bones[pid][j]: Wg[:, j].tolist() for j in used},
            "weight_quantization": "unorm16: intended weight = k/65535 with sum k == 65535 per vertex; dense_weights are float encodings whose Godot path (Polygon2D float32 normalisation + truncating uint16) yields exactly k (weight_exporter.py)",
            "godot_encoding_offset_vertices": nfix,
            "per_vertex": [[[bones[pid][j], float(W[i, j])] for j in np.nonzero(W[i] > 0)[0]] for i in range(m["vertex_count"])],
            "joint_region_constraints": {jid: jr[jid] for jid in cfg["parts"][pid]["joints"]},
            "local_bone_constraints": cfg["parts"][pid].get("local_bones", {}),
            "inseam_gate": gate.describe() if cfg["parts"][pid].get("inseam_gate") else None,
            "anchor_vertex_ids": np.nonzero(init[pid]["anchors"])[0].tolist(),
            "anchor_rule": "vertices whose allowed set has one bone (outside every widened joint field) are fixed at 100 %",
            "allowed_bones_per_vertex_count": np.bincount(allowed.sum(1), minlength=cfg["max_influences"] + 1).tolist(),
            "seam_coordination": [{"pair": pr["name"], "samples": int(len(pr["ia"])), "vertex_ids": pr["ia"].tolist() if pr["a"] == pid else None} for pr in pairs if pid in (pr["a"], pr["b"])],
            "weight_generation": label, "validity": val[pid] if label == "optimized" else None,
        }
    params = {"config": cfg, "config_sha256": sha(a.config)}
    doc = {
        "schema_version": SCHEMA, "weight_set_id": cfg["weight_set_id"], "generator_version": cfg["generator_version"], "generated": now,
        "mesh_set_id": mdef["mesh_set_id"], "mesh_definition_path": res_path(inputs["mesh_definition"], project), "mesh_definition_hash": hashes["mesh_definition"],
        "skeleton_definition_path": res_path(inputs["skeleton_definition"], project), "skeleton_definition_hash": hashes["skeleton_definition"],
        "character_definition_path": res_path(inputs["character_definition"], project), "character_definition_hash": hashes["character_definition"],
        "bone_count": len(sk.bones), "mesh_count": len(init), "vertex_count": int(sum(g.n for g in geoms.values())), "triangle_count": int(sum(len(g.T) for g in geoms.values())),
        "skinning": "Godot Polygon2D linear blend skinning: Polygon2D.skeleton -> Skeleton2D, add_bone(bone path relative to Skeleton2D, dense weights); vertex order = mesh definition",
        "rigid_parts": {"head": "head bone (Sprite2D, not deformed)", "boot_near": "foot_near bone (Sprite2D)", "boot_far": "foot_far bone (Sprite2D)"},
        "optimization": {"method": cfg["optimizer"]["method"], "objective": {k: v for k, v in cfg["optimizer"].items() if k not in ("method",)}, "training_pose_count": len(train),
                         "training_production": sum(p["class"] == "PRODUCTION" for p in train), "training_stress": sum(p["class"] == "STRESS" for p in train),
                         "result": opt_doc},
        "parameters": params,
        "meshes": {pid: mesh_entry(pid, W_prod[pid], allowed_final[pid], "optimized") for pid in init},
        "WARNING": f"production weights (generator {cfg['generator_version']}); head/boots stay rigid Sprite2D",
    }
    dump(md / a.out, doc)
    dinit = dict(doc)
    dinit.update({"weight_set_id": cfg["weight_set_id"] + "_initial", "WARNING": "INITIAL anatomical field (smoothed), comparison only - NOT production",
                  "meshes": {pid: mesh_entry(pid, init[pid]["W0"], init[pid]["allowed"], "initial") for pid in init}})
    dump(md / a.initial_out, dinit)

    # pose sets for Godot (same poses everywhere)
    pose_sets = {"note": "raw Bone2D rotation deltas in radians; generated by tools/character_factory/auto_weights/pose_library.py",
                 "production": {k: {"class": v["class"], "anat_deg": v["anat_deg"], "raw": v["raw"]} for k, v in prod.items()},
                 "sweeps": {k: {"class": v["class"], "joint": v["joint"], "bone": v["bone"], "anat_deg": v["anat_deg"], "raw": v["raw"]} for k, v in sweeps.items()},
                 "holdout": {h["name"]: {"class": h["class"], "raw": h["raw"]} for h in hold},
                 "holdout_v2": {h["name"]: {"class": h["class"], "raw": h["raw"]} for h in hold2},
                 "near_limit": {h["name"]: {"class": h["class"], "raw": h["raw"]} for h in near},
                 "stress_group": {h["name"]: {"class": h["class"], "raw": h["raw"]} for h in strs},
                 "motions48": {m: P.motions(48)[m] for m in motions}}
    (project / a.pose_sets_out).parent.mkdir(parents=True, exist_ok=True)
    dump(project / a.pose_sets_out, pose_sets)

    pyval = {"generated": now, "inputs": {k: {"path": res_path(p, project), "sha256": hashes[k]} for k, p in inputs.items()},
             "candidates": cand_doc, "validity": val, "seam_pairs": {pr["name"]: int(len(pr["ia"])) for pr in pairs},
             "crease_contact_pairs": contact_doc,
             "rigid_attachment_pairs": {rp["name"]: int(len(rp["ia"])) for rp in rigid_pairs},
             "training": {"count": len(train), "names_sample": [p["name"] for p in train[:5]]},
             "holdout_seed": cfg["holdout"]["seed"], "metrics": metrics, "pelvis_independence": independence, "leakage": leak,
             "optimization": opt_doc, "elapsed_s": round(time.time() - t_start, 1)}
    dump(md / a.pyval_out, pyval)
    # console summary
    for s in sets:
        def cnt(group, cls):
            return sum(v["total"]["inverted"] for v in metrics[s][group].values() if v["class"] == cls)
        print(f"{s:22s} production poses inv {cnt('production', 'PRODUCTION'):4d} | sweeps prod {cnt('sweeps', 'PRODUCTION'):4d} stress {cnt('sweeps', 'STRESS'):4d}"
              f" | holdout {cnt('holdout', 'PRODUCTION'):4d} | motions {sum(v['total']['inverted'] for mo in metrics[s]['motions'].values() for v in mo.values()):4d}")
    print("optimizer", {k: v for k, v in opt_doc.items() if k in ("iterations", "energy_initial", "energy_final", "seconds", "variables")})
    print("validity", {p: (v["normalized"], v["max_influences"], v["cross_side_bones_used"]) for p, v in val.items()})
    print("done", round(time.time() - t_start, 1), "s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
