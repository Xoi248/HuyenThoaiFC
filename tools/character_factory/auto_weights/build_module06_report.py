#!/usr/bin/env python3
"""Module 06 - assemble metadata/module06_validation_report.json (W00-W29) from what the runner actually produced.
A test is PASS only if its producing step ran (exit 0) and its evidence file exists, otherwise NOT_TESTED.
Statuses: PASS | FAIL | NEEDS_REVIEW | NOT_TESTED | STRESS_WARNING (production ok, stress range has issues)."""
from __future__ import annotations

import datetime
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BASE = ROOT / "assets/characters/base"
MD = BASE / "metadata"
RES = ROOT / "tests/auto_weights/results"

JOINT_GROUPS = {  # W id -> (name, sweep joint prefixes, meshes that belong to the joint, render seam keys)
    "W11": ("Elbow deformation", ["elbow_near", "elbow_far"], ["arm_near", "arm_far"], ["elbow_near", "elbow_far"]),
    "W12": ("Knee deformation", ["knee_near", "knee_far"], ["leg_near", "leg_far"], ["knee_near", "knee_far"]),
    "W13": ("Shoulder deformation", ["shoulder_near", "shoulder_far", "clavicle_near", "clavicle_far"], ["arm_near", "arm_far", "torso"], ["shoulder_near", "shoulder_far"]),
    "W14": ("Hip deformation", ["hip_near", "hip_far"], ["pelvis", "leg_near", "leg_far"], ["hip_near", "hip_far"]),
    "W16": ("Neck deformation", ["neck", "head"], ["neck", "torso"], ["neck", "head"]),
    "W17": ("Waist/spine deformation", ["waist", "spine", "chest"], ["torso", "pelvis"], ["waist", "spine", "chest"]),
    "W18": ("Wrist/ankle deformation", ["wrist_near", "wrist_far", "ankle_near", "ankle_far"], ["arm_near", "arm_far", "leg_near", "leg_far"], []),
}


def load(p: Path):
    try:
        return json.loads(Path(p).read_text())
    except Exception:
        return None


def sha(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main() -> None:
    man = load(RES / "run_manifest_module06.json") or {}
    steps = {s["name"]: s for s in man.get("steps", [])}
    ok = lambda n: n in steps and steps[n].get("exit_code") == 0  # noqa: E731
    cfg = load(ROOT / "tools/character_factory/auto_weights/weight_config.json")
    thr = cfg["quality_thresholds"]["production"]
    pv = load(MD / "weights_python_validation.json") or {}
    sw = load(MD / "skin_weights_definition_v1.json") or {}
    gd = load(RES / "godot_weight_test_results.json") or {}
    rm = load(RES / "render_metrics.json") or {}
    ov = load(RES / "overlap_validation.json") or {}
    bench = load(RES / "benchmark.json") or {}
    gif = load(RES / "module06_gif_validation.json") or {}
    reg = load(RES / "regression_check.json") or {}
    gby = {t["id"]: t for t in gd.get("tests", [])}
    met = pv.get("metrics", {})
    O = met.get("module06_optimized", {})
    T = met.get("module05_1_temporary", {})
    I = met.get("module06_initial", {})
    py_ok = ok("python_weights")
    godot_ok = ok("godot_weight_tests")
    render_ok = ok("godot_render") and ok("python_render_metrics")
    W = {}

    def g(wid, name):
        t = gby.get(wid)
        if not godot_ok or t is None:
            return {"id": wid, "name": name, "status": "NOT_TESTED"}
        return {"id": wid, "name": name, "status": t["status"], "evidence": t["details"]}
    for wid, name in (("W00", "Baseline integrity"), ("W01", "Weight schema validation"), ("W02", "Mesh hash consistency"), ("W03", "Skeleton hash consistency"),
                      ("W04", "Weight array length"), ("W05", "Weight normalization"), ("W06", "Non-negative finite weights"), ("W07", "Maximum influence count"),
                      ("W08", "Candidate bone restrictions"), ("W09", "Near/far isolation")):
        W[wid] = g(wid, name)
    # python side of W05-W10 must agree
    val = pv.get("validity", {})
    if py_ok and val:
        pyv = {p: {k: v[k] for k in ("normalized", "sum_max_abs_err", "finite", "non_negative", "max_influences", "cross_side_bones_used", "bones_not_in_candidates", "anchor_count", "anchor_max_deviation")} for p, v in val.items()}
        for wid in ("W05", "W06", "W07", "W08", "W09"):
            W[wid].setdefault("evidence", {})
            if isinstance(W[wid].get("evidence"), dict):
                W[wid]["evidence"]["python_validity"] = pyv
        anchors_ok = all(v["anchor_max_deviation"] == 0.0 for v in val.values())
        W["W10"] = {"id": "W10", "name": "Hard anchor preservation", "status": "PASS" if anchors_ok else "FAIL",
                    "evidence": {p: {"anchors": v["anchor_count"], "max_deviation": v["anchor_max_deviation"]} for p, v in val.items()},
                    "rule": "vertices outside every widened joint field have one allowed bone -> fixed 100 % through optimisation, pruning and quantisation"}
    else:
        W["W10"] = {"id": "W10", "name": "Hard anchor preservation", "status": "NOT_TESTED"}

    # per-joint W11-W18
    def joint_test(wid):
        name, prefixes, meshes, seam_keys = JOINT_GROUPS[wid]
        if not (py_ok and O):
            return {"id": wid, "name": name, "status": "NOT_TESTED"}
        rows, worst = {}, {"inverted": 0, "min_area_ratio": 9.0, "edge_stretch_max": 0.0, "edge_compress_min": 9.0}
        stress_inv, issues = 0, []
        for k, e in O["sweeps"].items():
            if k.split("@")[0] not in prefixes:
                continue
            ms = {m: e["meshes"][m] for m in meshes}
            inv = sum(v["inverted"] for v in ms.values())
            r = {"class": e["class"], "inverted": inv, "min_area_ratio": min(v["min_area_ratio"] for v in ms.values()),
                 "edge_stretch_max": max(v["edge_stretch_max"] for v in ms.values()), "edge_stretch_p95": max(v["edge_stretch_p95"] for v in ms.values()),
                 "edge_compress_min": min(v["edge_compress_min"] for v in ms.values()),
                 "joint_width_ratio": [min(v.get("joint_width_ratio_min") or 1 for v in ms.values()), max(v.get("joint_width_ratio_max") or 1 for v in ms.values())],
                 "temporary_inverted": sum(T["sweeps"][k]["meshes"][m]["inverted"] for m in meshes),
                 "initial_inverted": sum(I["sweeps"][k]["meshes"][m]["inverted"] for m in meshes)}
            rows[k] = r
            if e["class"] == "PRODUCTION":
                worst["inverted"] += inv
                worst["min_area_ratio"] = min(worst["min_area_ratio"], r["min_area_ratio"])
                worst["edge_stretch_max"] = max(worst["edge_stretch_max"], r["edge_stretch_max"])
                worst["edge_compress_min"] = min(worst["edge_compress_min"], r["edge_compress_min"])
            else:
                stress_inv += inv
        seam = {}
        for sk in seam_keys:
            for var in ("single", "temporary", "optimized"):
                d = rm.get("seam", {}).get(f"{sk}|{var}")
                if d:
                    prod = [m for m in d.values() if m["class"] == "PRODUCTION"]
                    seam[f"{sk}|{var}"] = {"production_max_excess_px": max(m["excess_over_rest_px"] for m in prod), "production_max_largest_px": max(m["largest_gap_px"] for m in prod),
                                           "stress_max_excess_px": max([m["excess_over_rest_px"] for m in d.values() if m["class"] == "STRESS"] or [0])}
        status = "PASS"
        if worst["inverted"] > 0:
            status = "FAIL"
            issues.append(f"{worst['inverted']} inverted triangles in production poses")
        else:
            if worst["min_area_ratio"] < thr["min_area_ratio"]:
                issues.append(f"min area ratio {worst['min_area_ratio']} < {thr['min_area_ratio']}")
            if worst["edge_stretch_max"] > thr["edge_stretch_max"]:
                issues.append(f"edge stretch {worst['edge_stretch_max']} > {thr['edge_stretch_max']}")
            if worst["edge_compress_min"] < thr["edge_compress_min"]:
                issues.append(f"edge compression {worst['edge_compress_min']} < {thr['edge_compress_min']}")
            for k, s in seam.items():
                if k.endswith("|optimized") and render_ok:
                    lim = thr["crease_pocket_largest_px"] if wid in ("W11", "W12") else thr["seam_excess_px"]
                    val_ = s["production_max_largest_px"] if wid in ("W11", "W12") else s["production_max_excess_px"]
                    if val_ > lim:
                        issues.append(f"{k}: {'crease pocket largest' if wid in ('W11', 'W12') else 'seam gap excess'} {val_} px > {lim}")
            if issues:
                status = "NEEDS_REVIEW"
            elif stress_inv:
                status = "STRESS_WARNING"
        if seam_keys and not render_ok and status == "PASS":
            status = "NOT_TESTED"
        return {"id": wid, "name": name, "status": status, "issues": issues, "production_worst": worst, "stress_inverted_total": stress_inv,
                "thresholds": thr, "per_pose": rows, "godot_seam": seam}
    for wid in JOINT_GROUPS:
        W[wid] = joint_test(wid)

    # W15 pelvis independence
    if py_ok:
        ind = pv["pelvis_independence"]["module06_optimized"]
        lk = pv["leakage"]["module06_optimized"]
        other = max(v["other_shorts_leg_max_disp_px"] for v in ind.values())
        oleg = max(v["other_leg_mesh_max_disp_px"] for v in ind.values())
        st = "PASS" if lk["pelvis_near_shorts_max_thigh_far_weight"] == 0 and lk["pelvis_far_shorts_max_thigh_near_weight"] == 0 and oleg == 0 and other <= 3.0 else "NEEDS_REVIEW"
        W["W15"] = {"id": "W15", "name": "Pelvis independent leg movement", "status": st,
                    "criterion": "moving one thigh +-30: other leg mesh 0 px, other shorts leg <= 3 px, no cross weights on the shorts legs",
                    "optimized": ind, "leakage": lk, "temporary": pv["pelvis_independence"]["module05_1_temporary"], "initial": pv["pelvis_independence"]["module06_initial"]}
    else:
        W["W15"] = {"id": "W15", "name": "Pelvis independent leg movement", "status": "NOT_TESTED"}
    # W19 seam coordination
    if py_ok and render_ok:
        cpu = {}
        for k, e in O["production"].items():
            for n, s in e["seam"].items():
                cpu[n] = max(cpu.get(n, 0.0), s["max_px"])
        cpu_t = {}
        for k, e in T["production"].items():
            for n, s in e["seam"].items():
                cpu_t[n] = max(cpu_t.get(n, 0.0), s["max_px"])
        ps = rm.get("production_seam", {})
        godot = {k: max(m["excess_over_rest_px"] for m in d.values()) for k, d in ps.items()}
        pairs = [k for k in godot if k.split("|")[0] in ("hip_near", "hip_far", "waist", "shoulder_near", "shoulder_far", "neck") and k.endswith("|optimized")]
        bad = {k: godot[k] for k in pairs if godot[k] > thr["seam_excess_px"]}
        rig = {}
        for sname, S_ in (("optimized", O), ("temporary", T)):
            rr = {}
            for k, e in S_["production"].items():
                for n, s_ in e.get("rigid_attachment", {}).items():
                    rr[n] = max(rr.get(n, 0.0), s_["max_px"])
            rig[sname] = rr
        W["W19"] = {"id": "W19", "name": "Seam coordination", "status": "PASS" if not bad else "NEEDS_REVIEW",
                    "rigid_sprite_attachment_max_px_production": rig,
                    "cpu_seam_mismatch_max_px_production": {"optimized": cpu, "temporary": cpu_t},
                    "godot_seam_gap_excess_production_px": godot, "over_threshold": bad, "threshold_px": thr["seam_excess_px"],
                    "note": "CPU mismatch = distance between the same anatomical point skinned in both meshes inside the shared joint zone; Godot = transparent cracks/holes between the two parts over the rest value"}
    else:
        W["W19"] = {"id": "W19", "name": "Seam coordination", "status": "NOT_TESTED"}
    W["W20"] = g("W20", "Godot production binding")
    # W21
    if godot_ok and render_ok and rm.get("w21"):
        geo = rm.get("geo", {})
        e = rm["w21"]["max_vertex_error_px"]
        iou = min(v["iou"] for v in geo.values()) if geo else 0
        W["W21"] = {"id": "W21", "name": "CPU/Godot deformation consistency", "status": "PASS" if e < 0.01 and iou >= 0.99 else "FAIL",
                    "max_vertex_error_px": e, "poses": rm["w21"]["poses"], "gpu_vs_cpu_silhouette": geo,
                    "criterion": "Godot bone transforms x bound weights vs Python FK+LBS < 0.01 px; GPU silhouette (flat shader) vs Python raster of CPU-skinned triangles IoU >= 0.99"}
    else:
        W["W21"] = {"id": "W21", "name": "CPU/Godot deformation consistency", "status": "NOT_TESTED"}
    # W22 rest
    import numpy as np
    from PIL import Image
    bp = ROOT / "tests/auto_weights/baseline_module05_1/mesh_rest_render.png"
    rp = RES / "render/rest_optimized_1254.png"
    if render_ok and bp.exists() and rp.exists():
        a = np.asarray(Image.open(bp).convert("RGBA")).astype(int)
        b = np.asarray(Image.open(rp).convert("RGBA")).astype(int)
        d = np.abs(a - b).max(axis=2)
        def bbox(x):
            ys, xs = np.nonzero(x[..., 3] > 0)
            return [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]
        W["W22"] = {"id": "W22", "name": "Rest Pose rendering", "status": "PASS" if (d == 0).all() else "NEEDS_REVIEW",
                    "pixel_identical": bool((d == 0).all()), "changed_px": int((d > 0).sum()), "max_channel_diff": int(d.max()),
                    "silhouette_identical": bool(((a[..., 3] > 0) == (b[..., 3] > 0)).all()), "bbox_baseline": bbox(a), "bbox_weighted": bbox(b),
                    "missing_px": int(((a[..., 3] > 0) & (b[..., 3] == 0)).sum()), "extra_px": int(((a[..., 3] == 0) & (b[..., 3] > 0)).sum()),
                    "baseline": "tests/auto_weights/baseline_module05_1/mesh_rest_render.png (copy of the accepted Module 05.1 rest render, SHA256SUMS)", "baseline_sha256": sha(bp), "weighted_sha256": sha(rp),
                    "note": "same backend (gl_compatibility/opengl3), 1254x1254 viewport, origin at its source pixel, scale 1, project filtering; weights exported as Godot-exact unorm16 (plain floats: 4841 px / max 4; k/65535 without the per-vertex truncation check: 74 px / max 2 from ONE vertex - see weight_exporter.py)"}
    else:
        W["W22"] = {"id": "W22", "name": "Rest Pose rendering", "status": "NOT_TESTED"}
    # W23 production poses
    if py_ok:
        prod = O["production"]
        inv = {k: e["total"]["inverted"] for k, e in prod.items()}
        q = {k: {"min_area_ratio": e["total"]["min_area_ratio"], "edge_stretch_max": e["total"]["edge_stretch_max"], "edge_compress_min": e["total"]["edge_compress_min"],
                 "degenerate": e["total"]["degenerate"]} for k, e in prod.items()}
        notes = [k for k, v in q.items() if v["min_area_ratio"] < thr["min_area_ratio"] or v["edge_stretch_max"] > thr["edge_stretch_max"] or v["edge_compress_min"] < thr["edge_compress_min"]]
        tint = {k.split("|")[1]: v for k, v in rm.get("tint", {}).items() if k.startswith("tint_production|")}
        rest_td = tint.get("rest", {}).get("td21_visible_px", 0)
        recon_bad = {k: v["recon_visible_px"] for k, v in tint.items() if v["recon_visible_px"] > thr["recon_visible_px"]}
        td_bad = {k: v["td21_visible_px"] - rest_td for k, v in tint.items() if v["td21_visible_px"] - rest_td > thr["td21_visible_excess_px"]}
        st = "FAIL" if sum(inv.values()) else ("NEEDS_REVIEW" if notes or recon_bad or td_bad else "PASS")
        if not render_ok and st == "PASS":
            st = "NOT_TESTED"
        W["W23"] = {"id": "W23", "name": "Combined production poses", "status": st, "poses": len(prod), "all_production_class": all(e["class"] == "PRODUCTION" for e in prod.values()),
                    "inverted_per_pose": inv, "quality": q, "quality_outside_thresholds": notes,
                    "temporary_inverted_per_pose": {k: e["total"]["inverted"] for k, e in T["production"].items()},
                    "initial_inverted_per_pose": {k: e["total"]["inverted"] for k, e in I["production"].items()},
                    "reconstructed_skin_visible_px": {k: v["recon_visible_px"] for k, v in tint.items()}, "td21_visible_px": {k: v["td21_visible_px"] for k, v in tint.items()},
                    "td21_rest_px": rest_td, "recon_over_threshold": recon_bad, "td21_over_threshold": td_bad}
        # W24 holdout
        h = O["holdout"]
        fails = {k: e["total"]["inverted"] for k, e in h.items() if e["total"]["inverted"] > 0}
        worst = sorted(h.items(), key=lambda kv: kv[1]["total"]["min_area_ratio"])[:8]
        def blame(e):
            out = []
            for mname, v in e["meshes"].items():
                if v["inverted"]:
                    out.append({"mesh": mname, "triangles": v["inverted_triangle_ids"]})
            return out
        ps_ = load(ROOT / "tests/auto_weights/pose_sets.json") or {}
        W["W24"] = {"id": "W24", "name": "Holdout pose validation", "status": "PASS" if not fails else "FAIL", "seed": cfg["holdout"]["seed"], "poses": len(h),
                    "pass": len(h) - len(fails), "fail": len(fails), "failures": {k: blame(h[k]) for k in fails},
                    "worst_by_min_area": [{"pose": k, "bones_deg": {b: round(float(np.degrees(v)), 2) for b, v in ps_.get("holdout", {}).get(k, {}).get("raw", {}).items()},
                                           **e["total"]} for k, e in worst],
                    "temporary_failures": sum(1 for e in T["holdout"].values() if e["total"]["inverted"]), "initial_failures": sum(1 for e in I["holdout"].values() if e["total"]["inverted"]),
                    "note": "holdout poses never enter the optimiser (different seed, disjoint names asserted in main.py)"}
        # W25 motions
        mo = {}
        for mname, frames in O["motions"].items():
            invs = [e["total"]["inverted"] for e in frames.values()]
            wf = min(frames.items(), key=lambda kv: kv[1]["total"]["min_area_ratio"])
            mo[mname] = {"frames": len(frames), "frames_with_inversion": sum(1 for x in invs if x), "worst_frame": wf[0], "worst_min_area": wf[1]["total"]["min_area_ratio"],
                         "worst_edge_stretch": max(e["total"]["edge_stretch_max"] for e in frames.values()),
                         "temporary_frames_with_inversion": sum(1 for e in T["motions"][mname].values() if e["total"]["inverted"])}
        W["W25"] = {"id": "W25", "name": "Continuous motion validation", "status": "PASS" if all(v["frames_with_inversion"] == 0 for v in mo.values()) else "FAIL",
                    "motions": mo, "gif": gif.get("status"), "note": "96 CPU frames per motion; GIFs (48 Godot frames) are previews, not the evidence"}
    else:
        for wid, n in (("W23", "Combined production poses"), ("W24", "Holdout pose validation"), ("W25", "Continuous motion validation")):
            W[wid] = {"id": wid, "name": n, "status": "NOT_TESTED"}
    W["W26"] = g("W26", "22-instance independence")
    W["W27"] = {"id": "W27", "name": "CharacterDepthSorter regression", "status": ov.get("status", "NOT_TESTED") if ok("godot_overlap") and ok("python_overlap") else "NOT_TESTED",
                "evidence": ov.get("summary"), "config": "--mesh-set=v1_1_weighted (mesh_bound_production)"}
    W["W28"] = g("W28", "Renderer rebuild consistency")
    if reg:
        W["W29"] = {"id": "W29", "name": "Module 04, 05 and 05.1 regression", "status": reg.get("status", "NOT_TESTED"), "evidence": reg}
    else:
        W["W29"] = {"id": "W29", "name": "Module 04, 05 and 05.1 regression", "status": "NOT_TESTED"}
    W = {k: W[k] for k in sorted(W)}
    summ = {s: [k for k, v in W.items() if v["status"] == s] for s in ("PASS", "FAIL", "NEEDS_REVIEW", "NOT_TESTED", "STRESS_WARNING")}

    # TD
    td_path = MD / "technical_debt.json"
    td = load(td_path) or []
    tdb = {t["id"]: t for t in td}
    t21 = rm.get("tint", {})
    td21_max = max([v["td21_visible_px"] for v in t21.values()] or [0])
    recon_max = max([v["recon_visible_px"] for v in t21.values()] or [0])
    stress_total = sum(e["total"]["inverted"] for e in O.get("sweeps", {}).values() if e["class"] == "STRESS")
    knee = W.get("W12", {})
    elbow = W.get("W11", {})
    td_status = {
        "TD-08": {"status": "OPEN", "note": "pelvis alpha 253/254 unchanged (not touched in Module 06)"},
        "TD-12": {"status": "RESOLVED", "note": "closed by the user's acceptance of Module 05.1 (C07 ACCEPTED_WITH_TOLERANCE: 7865 px, max 2/255, all under the pelvis, TD-08)"},
        "TD-16": {"status": "RESOLVED" if elbow.get("production_worst", {}).get("inverted", 1) == 0 and knee.get("production_worst", {}).get("inverted", 1) == 0 else "OPEN",
                  "note": f"production elbow (<=90) / knee (<=100): 0 inverted triangles with production weights (05.1 temporary: elbow/knee inversions). Stress 105/120 deg: {stress_total} inverted triangles over all stress sweeps (STRESS_WARNING). Remaining: a crease pocket at 90 deg (see W11/W12)."},
        "TD-17": {"status": "OPEN", "note": "needs a real-device benchmark; llvmpipe numbers in module06 report are relative only"},
        "TD-18": {"status": "RESOLVED" if W["W15"]["status"] == "PASS" else "OPEN", "note": "pelvis cross-influence: inseam-gated thigh fields; W15 independence numbers"},
        "TD-19": {"status": "RESOLVED" if knee.get("production_worst", {}).get("inverted", 1) == 0 else "OPEN", "note": "deep knee flexion up to the production limit 100 deg without inversion; 105-120 deg is stress range (joint_limits)"},
        "TD-20": {"status": "RESOLVED" if W["W14"].get("production_worst", {}).get("inverted", 1) == 0 and not W["W14"].get("issues") else "OPEN", "note": "hip inversions / crotch notch with production weights: see W14"},
        "TD-21": {"status": "RESOLVED" if td21_max - (t21.get("tint_production|rest", {}).get("td21_visible_px", 0)) <= thr["td21_visible_excess_px"] else "OPEN",
                  "note": f"old V2 cap outline inside leg_near_v3: max {td21_max} px visible in the tested hip sweeps / production poses ({t21.get('tint_production|rest', {}).get('td21_visible_px', 0)} already at rest), all on the shorts hem where it merges with the hem outline; reconstructed hip skin visible max {recon_max} px"},
    }
    for tid, v in td_status.items():
        if tid in tdb:
            tdb[tid]["status"] = v["status"] if isinstance(v, dict) else v
            tdb[tid]["module06_notes"] = v["note"]
    extra_td = [("TD-23", {"area": "definition_generators", "module_to_resolve": "Character Factory maintenance (needs approval: changes accepted definition files)", "severity": "medium",
                            "issue": "auto_skeleton/main.py and auto_mesh/main.py embed the mutable technical_debt.json into skeleton_definition.json / mesh_definition*.json: re-running the old generators after any TD update changes the accepted definition hashes (breaks skin weight / mesh hash links)",
                            "status": "OPEN", "proposal": "store only a TD reference (path + sha) in definitions in the next versioned definitions; until then the Module 06 regression pins technical_debt.json to the embedded snapshot while the old runners run",
                            "evidence": "tools/character_factory/auto_weights/regression_check.py pin-td"})]
    for nid, item in extra_td:
        if nid not in tdb:
            td.append({"id": nid, **item})
    for nid, item in (("TD-22", {"area": "elbow_knee_crease_pocket", "module_to_resolve": "after user review (mesh padding at creases)", "severity": "low",
                                  "issue": "at 75-90 deg elbow / knee flexion a small transparent pocket stays at the inner crease: the 4 px transparent mesh padding (Module 05 pad) cannot collapse without inverting triangles", "status": "OPEN",
                                  "proposal": "versioned mesh v1_2 with crease-aware padding (pad 1 px on the inner elbow/knee boundary) or allow inversion only of fully transparent pad triangles - both need approval",
                                  "evidence": "review/module06/elbow_deformation_comparison.png, knee_deformation_comparison.png"}),):
        if nid not in tdb and (W["W11"]["status"] == "NEEDS_REVIEW" or W["W12"]["status"] == "NEEDS_REVIEW"):
            td.append({"id": nid, **item})
    td_path.write_text(json.dumps(td, indent=1, ensure_ascii=False))

    opt = (sw.get("optimization") or {})
    infl = {p: v.get("influence_histogram") for p, v in val.items()}
    rep = {
        "module": "06 Auto Weight Painting & Deformation Optimization", "generated": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "module05_1_acceptance": {"C07": "ACCEPTED_WITH_TOLERANCE (7865 px, max 2/255, 0 px > 2, silhouette identical, all under pelvis, TD-08) - NOT pixel-identical", "TD-12": "RESOLVED"},
        "godot_version": man.get("godot_version"), "godot_executable": man.get("godot_executable"), "os": man.get("os"), "execution_steps": man.get("steps"),
        "input_hashes": pv.get("inputs"), "generator_version": sw.get("generator_version"), "production_weight_set_id": sw.get("weight_set_id"),
        "bone_count": sw.get("bone_count"), "mesh_count": sw.get("mesh_count"), "vertex_count": sw.get("vertex_count"), "triangle_count": sw.get("triangle_count"),
        "rigid_sprites": sw.get("rigid_parts"),
        "influence_statistics": {p: {"max": v["max_influences"], "mean": round(v["mean_influences"], 3), "histogram": v["influence_histogram"], "bones_used": v["bones_used"]} for p, v in val.items()},
        "weight_normalization": {p: {"normalized": v["normalized"], "max_abs_sum_error": v["sum_max_abs_err"]} for p, v in val.items()},
        "optimization_method": opt.get("method"), "objective_configuration": opt.get("objective"), "optimization_result": opt.get("result"),
        "training_poses": {"count": opt.get("training_pose_count"), "production": opt.get("training_production"), "stress": opt.get("training_stress")},
        "initial_vs_optimized": {s: {"production_inverted": sum(e["total"]["inverted"] for e in met[s]["production"].values()),
                                     "sweep_production_inverted": sum(e["total"]["inverted"] for e in met[s]["sweeps"].values() if e["class"] == "PRODUCTION"),
                                     "sweep_stress_inverted": sum(e["total"]["inverted"] for e in met[s]["sweeps"].values() if e["class"] == "STRESS"),
                                     "holdout_inverted": sum(e["total"]["inverted"] for e in met[s]["holdout"].values()),
                                     "holdout_failing_poses": sum(1 for e in met[s]["holdout"].values() if e["total"]["inverted"]),
                                     "motion_inverted": sum(e["total"]["inverted"] for m in met[s]["motions"].values() for e in m.values()),
                                     "production_min_area_ratio": min(e["total"]["min_area_ratio"] for e in met[s]["production"].values()),
                                     "production_edge_stretch_max": max(e["total"]["edge_stretch_max"] for e in met[s]["production"].values())} for s in met},
        "per_joint_results": {k: {kk: W[k].get(kk) for kk in ("name", "status", "issues", "production_worst", "stress_inverted_total", "godot_seam")} for k in JOINT_GROUPS},
        "per_pose_results": W["W23"], "holdout_results": W["W24"], "continuous_motion": W["W25"], "rest_pose_comparison": W["W22"],
        "seam_gap_analysis": {"production": rm.get("production_seam"), "sweeps": rm.get("seam"), "method": rm.get("method")}, "pelvis_independence": W["W15"],
        "tests": W, "summary": summ, "regression": reg, "performance_benchmark": bench, "gif_validation": gif,
        "technical_debt": td_status,
        "files_created": ["tools/character_factory/auto_weights/* (kinematics, weight_config.json, bone_candidate_resolver, anatomical_region_analyzer, pelvis_weight_solver, initial_weight_generator, weight_constraint_solver, seam_weight_coordinator, pose_library, pose_constraint_optimizer, weight_validator, weight_exporter, baselines, main, render_jobs, analyze_weighted_renders, module06_previews, build_module06_report, regression_check, README)",
                          "assets/characters/base/metadata/skin_weights_definition_v1.json", "assets/characters/base/metadata/skin_weights_initial_v1.json (comparison only)",
                          "assets/characters/base/metadata/weights_python_validation.json", "assets/characters/base/metadata/module06_validation_report.json",
                          "scripts/characters/mesh/skin_weights_definition.gd", "scenes/characters/MeshBaseCharacterWeighted.tscn",
                          "tests/auto_weights/{run_weight_tests.gd, weighted_render.gd, benchmark.gd, pose_sets.json, render_jobs.json, masks/, results/}",
                          "run_module06_verification.sh/.ps1/.bat"],
        "files_modified": ["scripts/characters/mesh/mesh_renderer_builder.gd (+ mode mesh_bound_production, load_skin_weights)",
                           "scripts/characters/mesh/mesh_character.gd (+ export skin_weights_path, validated load)",
                           "tests/auto_mesh/mesh_test_config.gd (+ --mesh-set=v1_1_weighted for the overlap test)",
                           "assets/characters/base/metadata/technical_debt.json (TD-08/12/16-21 status, TD-22 added)"],
        "unchanged": {"skeleton_definition.json": sha(MD / "skeleton_definition.json"), "mesh_definition_v1_1.json": sha(MD / "mesh_definition_v1_1.json"),
                      "character_definition_v3.json": sha(MD / "character_definition_v3.json"), "leg_near_v3.png": sha(BASE / "parts_completed_v3/leg_near_v3.png"),
                      "pelvis.png": sha(BASE / "parts_completed_v2/pelvis.png")},
        "blockers": [], "module07_started": False, "module08_started": False,
    }
    import sys as _s
    _s.path.insert(0, str(Path(__file__).resolve().parent))
    from findings import FINDINGS
    rep["findings"] = FINDINGS
    if summ["FAIL"]:
        rep["blockers"].append({"tests": summ["FAIL"], "class": "see each test"})
    if W["W11"]["status"] == "NEEDS_REVIEW" or W["W12"]["status"] == "NEEDS_REVIEW":
        rep["blockers"].append({"tests": [t for t in ("W11", "W12") if W[t]["status"] == "NEEDS_REVIEW"], "class": "Mesh topology problem (4 px transparent padding at the inner crease) + linear blend skinning limitation",
                                "detail": "no inversions in production, but a small pocket remains visible at 75-90 deg; fixing it needs a versioned mesh (crease-aware padding) -> needs approval (TD-22)"})
    (MD / "module06_validation_report.json").write_text(json.dumps(rep, indent=1, ensure_ascii=False, default=lambda o: o.item() if hasattr(o, "item") else str(o)))
    print("W", {k: v["status"] for k, v in W.items()})
    print("summary", {k: len(v) for k, v in summ.items()})


if __name__ == "__main__":
    main()
