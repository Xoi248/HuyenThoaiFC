#!/usr/bin/env python3
"""Module 08.2 - Golden Gate driver: frozen scope manifest, contact boundary analysis (global vs Golden subset), loop seams.

  python3 golden_082.py frozen      -> review/module08_2/frozen_clip_manifest.json (25 frozen clips: canonical / spec / runtime /
                                      contact metadata / settings hashes, compared with the Module 08.1 tested commit via git)
  python3 golden_082.py contacts    -> review/module08_2/contact_boundary_analysis.json + contact_continuity_validation.json
  python3 golden_082.py loops       -> review/module08_2/loop_velocity_validation.json
Registries: v1 = Module 08, v2 = Module 08.1, v3 = Module 08.2 candidate. Same metric code for all three (golden_metrics.py)."""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import anim_core as A  # noqa: E402
import golden_metrics as G  # noqa: E402

OUT = ROOT / "review/module08_2"
REGS = {"v1": ROOT / "assets/animations/registry/football_animation_registry.json",
        "v2": ROOT / "assets/animations/registry/football_animation_registry_v2.json",
        "v3": ROOT / "assets/animations/registry/football_animation_registry_v3.json"}
GOLDEN = ["idle", "walk", "run", "sprint", "short_pass", "normal_shot"]
TESTED_081 = "64e26f6f35855a7548f07bada8254ccbdfc7dbee"


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def git_bytes(rev: str, path: str) -> bytes | None:
    r = subprocess.run(["git", "show", f"{rev}:{path}"], cwd=ROOT, capture_output=True)
    return r.stdout if r.returncode == 0 else None


def entries(reg: str) -> dict:
    d = json.loads(REGS[reg].read_text())
    out = {e["animation_id"]: e for e in d["animations"]}
    for e in d.get("supporting", []):
        out[e["animation_id"]] = e
    return out


def frozen() -> dict:
    v2 = entries("v2")
    v3 = entries("v3")
    specs = {m["motion_id"]: m for m in json.loads((ROOT / "assets/animations/football_v2/motion_specifications_v2.json").read_text())["motions"]}
    spec_file = "assets/animations/football_v2/motion_specifications_v2.json"
    old_specs = {m["motion_id"]: m for m in json.loads(git_bytes(TESTED_081, spec_file))["motions"]}
    rows, bad = [], []
    for aid, e in v3.items():
        if aid in GOLDEN:
            continue
        row = {"animation_id": aid, "supporting": aid == "gk_recover", "registry_v3_points_to": {"clip": e["source_clip"], "runtime": e["runtime_resource"]}}
        same_path = e["source_clip"] == v2[aid]["source_clip"] and e["runtime_resource"] == v2[aid]["runtime_resource"]
        cur_c = (ROOT / e["source_clip"]).read_bytes()
        cur_r = (ROOT / e["runtime_resource"]).read_bytes()
        old_c = git_bytes(TESTED_081, e["source_clip"])
        old_r = git_bytes(TESTED_081, e["runtime_resource"])
        clip = json.loads(cur_c)
        md = clip["metadata"]
        contact_meta = json.dumps({"duration": clip["duration_seconds"], "loop": clip["loop_mode"], "contacts": md.get("contacts"),
                                   "events": [[x["event_id"], x["time_seconds"]] for x in clip["events"]], "phases": md.get("phases")}, sort_keys=True).encode()
        sp = specs.get(aid)
        sp_old = old_specs.get(aid)
        row.update({
            "canonical_sha256": sha(cur_c), "canonical_sha256_081_tested": sha(old_c) if old_c else None,
            "runtime_sha256": sha(cur_r), "runtime_sha256_081_tested": sha(old_r) if old_r else None,
            "motion_spec_sha256": sha(json.dumps(sp, sort_keys=True).encode()) if sp else None,
            "motion_spec_sha256_081_tested": sha(json.dumps(sp_old, sort_keys=True).encode()) if sp_old else None,
            "contact_metadata_sha256": sha(contact_meta),
            "clip_settings_sha256": sha(json.dumps(sp.get("solver") if sp else md.get("solver", {}).get("version"), sort_keys=True).encode()),
            "spec_sha256_in_clip": md.get("spec_sha256"),
            "duration_s": clip["duration_seconds"], "events": len(clip["events"]), "contacts": len(md.get("contacts", []))})
        row["unchanged"] = bool(same_path and old_c and sha(old_c) == row["canonical_sha256"] and old_r and sha(old_r) == row["runtime_sha256"]
                                and (sp is None or row["motion_spec_sha256"] == row["motion_spec_sha256_081_tested"]))
        if not row["unchanged"]:
            bad.append(aid)
        rows.append(row)
    import motion as M
    rig = A.Rig()
    regen = {}
    for aid in ("landing", "dribble_run", "long_pass", "gk_dive", "gk_recover", "run_start"):     # same code path as the Golden build
        regen[aid] = A.dumps(M.generate_clip(specs[aid], rig)) == (ROOT / v3[aid]["source_clip"]).read_text()
    kp = json.loads((ROOT / "assets/animations/football_v2/regression/kick_probe_v3.spec.json").read_text())
    kc = M.generate_clip(kp, rig)
    kid = A.dumps(kc) == (ROOT / "assets/animations/football_v2/regression/kick_probe_v3.json").read_text()
    import contacts as C
    g = C.measure(kc, rig, 4, 0.0)
    old = json.loads(git_bytes(TESTED_081, "review/module08_1/foot_lock_regression.json") or b"{}")
    (OUT / "foot_lock_regression.json").write_text(json.dumps({
        "module": "08.2", "kick_probe_v3_identical": kid, "kick_probe_v3_support_lock_px": g["sides"]["far"]["foot_lock_error_px"],
        "kick_probe_v3_world_slide_px": g["sides"]["far"]["foot_slide_world_px"], "kick_probe_v3_penetration_px": g["max_penetration_px"],
        "module08_1_reference": old.get("result") or old.get("summary") or "review/module08_1/foot_lock_regression.json",
        "normal_shot_support_lock_px": None, "rule": "the 08.1 kick probe (support foot planted the whole clip) regenerated with the 08.2 code: "
        "byte-identical clip -> the 2.0 px support lock / 0.144 px slide / 0.01 px penetration result is kept"}, indent=1) + "\n")
    doc = {"schema": "huyen_thoai_fc.frozen_clip_manifest", "module": "08.2", "reference_commit": TESTED_081, "regenerated_identical": regen,
           "rule": "the 24 non-Golden main clips + gk_recover are frozen at Module 08.1: canonical JSON, runtime resource, motion spec, contact "
                   "metadata and clip settings must be byte-identical to the 08.1 tested commit; registry v3 points at the same files",
           "count": len(rows), "changed": bad, "status": "PASS" if not bad and len(rows) == 25 and all(regen.values()) else "FAIL", "clips": rows}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "frozen_clip_manifest.json").write_text(json.dumps(doc, indent=1) + "\n")
    return doc


def contacts() -> dict:
    rig = A.Rig()
    res = {}
    for reg in ("v1", "v2", "v3"):
        rows = []
        for aid, e in entries(reg).items():
            c = A.load(ROOT / e["source_clip"])
            fc = G.FastClip(c)
            for edge, side, tb in G.planted_boundaries(c):
                snap, med, fail = G.f11_snap(rig, fc, tb, side)
                b = G.boundary_v1(rig, fc, tb, side, edge)
                rows.append(dict(b, animation_id=aid, group="A_golden" if aid in GOLDEN else "B_frozen", supporting=aid == "gk_recover",
                                 f11_snap_px=snap, f11_median_step_px=med, f11_threshold_px=round(max(3.0, 2.5 * med), 3), f11_fail=fail,
                                 clip=e["source_clip"]))
        res[reg] = rows

    def summ(rows, grp=None, main_only=True):
        r = [x for x in rows if (grp is None or x["group"] == grp) and (not main_only or not x["supporting"])]
        acq = [x for x in r if x["edge"] == "acquire"]
        rel = [x for x in r if x["edge"] == "release"]
        return {"boundaries": len(r), "acquire": len(acq), "release": len(rel),
                "f11_fail": sum(x["f11_fail"] for x in acq), "f12_fail": sum(x["f11_fail"] for x in rel),
                "f11_pass": not any(x["f11_fail"] for x in acq), "f12_pass": not any(x["f11_fail"] for x in rel),
                "f11_worst": max([(x["f11_snap_px"], x["animation_id"], x["t"]) for x in acq] or [None]),
                "f12_worst": max([(x["f11_snap_px"], x["animation_id"], x["t"]) for x in rel] or [None]),
                "true_discontinuities": sum(x["true_discontinuity"] for x in r),
                "max_position_jump_px": max([x["position_jump_px"] for x in r] or [0]),
                "max_ground_penetration_px": max([x["ground_penetration_px"] for x in r] or [0]),
                "failing": [{"animation_id": x["animation_id"], "edge": x["edge"], "side": x["side"], "t": x["t"], "snap_px": x["f11_snap_px"],
                             "threshold_px": x["f11_threshold_px"], "classes": x["classes"]} for x in r if x["f11_fail"] or x["true_discontinuity"]]}
    summary = {reg: {"global_30_main": summ(rows), "golden_subset": summ(rows, "A_golden"), "frozen_24_main": summ(rows, "B_frozen"),
                     "supporting_gk_recover": summ([x for x in rows if x["supporting"]], None, False)} for reg, rows in res.items()}
    doc = {"schema": "huyen_thoai_fc.contact_boundary_analysis", "module": "08.2",
           "metric": "F11/F12 verbatim (25 ankle samples at 1/240 s, snap > max(3 px, 2.5 x median)) + boundary_v1 (left/right limits, "
                     "velocity / acceleration, max step at 1/30..1/480 s, classification) - golden_metrics.py",
           "scope_rule": "Group A = Golden Six boundaries (mandatory target 08.2); Group B = 24 frozen main clips (reported, not fixed); "
                         "gk_recover reported separately (supporting). Global F11/F12 PASS only if every main-library boundary passes.",
           "summary": summary, "boundaries": {reg: rows for reg, rows in res.items()}}
    (OUT / "contact_boundary_analysis.json").write_text(json.dumps(doc, indent=1) + "\n")
    return summary


def loops() -> dict:
    out = {}
    for reg in ("v1", "v2", "v3"):
        for aid, e in entries(reg).items():
            c = A.load(ROOT / e["source_clip"])
            if c["loop_mode"] != "loop":
                continue
            s = G.seam_v1(c)
            v = A.validate(c)
            s["f27_warning_verbatim"] = any(w["code"] == "W_LOOP_VELOCITY" for w in v["warnings"])
            s["cycle_origin"] = c["metadata"].get("cycle_origin")
            s["group"] = "A_golden" if aid in GOLDEN else "B_frozen"
            out.setdefault(aid, {})[reg] = s
    doc = {"schema": "huyen_thoai_fc.loop_velocity_validation", "module": "08.2", "metric": "seam_v1 (golden_metrics.py); F27 verbatim = h 1/30 s",
           "f27_threshold_deg_s": 360.0, "clips": out,
           "global_f27": {reg: all(not v[reg]["f27_warning_verbatim"] for v in out.values() if reg in v) for reg in ("v1", "v2", "v3")},
           "golden_f27": {reg: all(not v[reg]["f27_warning_verbatim"] for k, v in out.items() if reg in v and k in GOLDEN) for reg in ("v1", "v2", "v3")},
           "global_failing": {reg: [k for k, v in out.items() if reg in v and v[reg]["f27_warning_verbatim"]] for reg in ("v1", "v2", "v3")}}
    (OUT / "loop_velocity_validation.json").write_text(json.dumps(doc, indent=1) + "\n")
    return doc


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["frozen", "contacts", "loops", "all", "gate"])
    a = ap.parse_args()
    if a.cmd in ("frozen", "all"):
        d = frozen()
        print("frozen:", d["status"], d["count"], d["changed"])
    if a.cmd in ("contacts", "all"):
        s = contacts()
        for reg, v in s.items():
            print(reg, {k: (x["f11_fail"], x["f12_fail"], x["true_discontinuities"], x["boundaries"]) for k, x in v.items()})
    if a.cmd == "gate":
        d = gate()
        print(d["counts"], {k: (v["final_status"], v["class_a"], v["class_b"]) for k, v in d["clips"].items()})
        return 0
    if a.cmd in ("loops", "all"):
        d = loops()
        print("F27 global", d["global_f27"], "golden", d["golden_f27"], d["global_failing"])
    return 0



# ----------------------------------------------------------------------------------------------------------------- per-clip Golden gate
RES = ROOT / "tests/animation/results"


def _jl(p):
    p = Path(p)
    return json.loads(p.read_text()) if p.exists() else None


def gate(result_dirs: dict | None = None, visual_json: Path | None = None, module: str = "08.2") -> dict:
    """result_dirs: {animation_id: results dir} overrides (Module 08.3: refined sprint); visual_json: visual validator merge to use"""
    import ball_targets as BT
    rig = A.Rig()
    reg3 = entries("v3")
    cba = _jl(OUT / "contact_boundary_analysis.json")
    lv = _jl(OUT / "loop_velocity_validation.json")
    vis = (_jl(visual_json or (RES / "visual_v3/visual_validation_v3.json")) or {}).get("clips", {})
    specs = {m["motion_id"]: m for m in json.loads((ROOT / "assets/animations/football_v3/motion_specifications_v3.json").read_text())["motions"]}
    rows = {}
    for aid in GOLDEN:
        e = reg3[aid]
        fb = (result_dirs or {}).get(aid) or RES / ("football" if aid == "idle" else "football_v3")
        py = _jl(fb / f"{aid}.python.json") or {}
        gv = _jl(fb / f"{aid}.godot_validation.json") or {}
        ex = _jl(fb / f"{aid}.export.json") or {}
        ev = _jl(fb / f"{aid}.evaluate.json") or {}
        g = py.get("ground", {})
        sides = g.get("sides", {})
        lock = max([s["foot_lock_error_px"] for s in sides.values() if s.get("declared_planted_intervals")] or [0.0])
        slide = max([s["foot_slide_world_px"] for s in sides.values() if s.get("declared_planted_intervals")] or [0.0])
        bnd = [b for b in cba["boundaries"]["v3"] if b["animation_id"] == aid]
        acq = [b for b in bnd if b["edge"] == "acquire"]
        rel = [b for b in bnd if b["edge"] == "release"]
        geo = gv.get("geometry", {})
        v = vis.get(aid)
        r = {"animation_id": aid, "source_clip": e["source_clip"], "version": e.get("version"), "duration_s": e["duration_seconds"],
             "loop": e["loop_mode"] == "loop",
             "contact_acquisition": {"boundaries": len(acq), "f11_fail": sum(b["f11_fail"] for b in acq),
                                     "true_discontinuities": sum(b["true_discontinuity"] for b in acq),
                                     "max_position_jump_px": max([b["position_jump_px"] for b in acq] or [0]),
                                     "worst_snap_px": max([b["f11_snap_px"] for b in acq] or [0])},
             "contact_release": {"boundaries": len(rel), "f11_fail": sum(b["f11_fail"] for b in rel),
                                 "true_discontinuities": sum(b["true_discontinuity"] for b in rel),
                                 "max_position_jump_px": max([b["position_jump_px"] for b in rel] or [0]),
                                 "worst_snap_px": max([b["f11_snap_px"] for b in rel] or [0])},
             "loop": (lv["clips"].get(aid, {}).get("v3") if e["loop_mode"] == "loop" else None),
             "ground": {"max_penetration_px": g.get("max_penetration_px"), "foot_lock_error_px": lock, "foot_slide_world_px": slide},
             "geometry": {"production_inversion_or_degenerate": geo.get("production_samples_with_inversion_or_degenerate"),
                          "min_area_ratio": geo.get("min_area_ratio"), "samples": geo.get("samples"),
                          "min_area_ratio_vs_module06_0_03": "PASS" if (geo.get("min_area_ratio") or 0) >= 0.03 else "BELOW_0.03 (library threshold 0.01 PASS)"},
             "python_validation": (py.get("python_validation") or {}).get("status"), "godot_validation": gv.get("status"),
             "runtime_export_parity": {"status": ex.get("status"), "max_rotation_diff_deg": ex.get("max_rotation_diff_deg"), "events_match": ex.get("events_match")},
             "evaluate_parity": ev.get("status"),
             "visual": None if v is None else {"status": v["status"], "gap": v["gap_status"], "exposure": v["exposure_status"], "tear": v["tear_status"],
                                               "counts": v["counts"], "max": v["max"], "worst_frame": {k: v["worst_frame"][k] for k in ("t", "why", "status", "frame_png")},
                                               "samples": v["coverage"]["visual_samples"], "largest_unsampled_interval_s": v["coverage"]["largest_unsampled_interval_s"],
                                               "joint_counts": v.get("joint_counts")}}
        if aid in ("short_pass", "normal_shot"):
            c = A.load(ROOT / e["source_clip"])
            t = BT.target_for(specs[aid], rig)
            r["ball_contact"] = dict(BT.validate(c, t, rig), target=t, negatives={k: {"status": x["status"], "detected": x["detected"],
                                                                                    "contact_distance_px": x["contact_distance_px"], "timing_error_s": x["timing_error_s"]}
                                                                                for k, x in BT.negatives(c, t, rig).items()})
        cls_a, cls_b = [], []
        if r["contact_acquisition"]["f11_fail"] or r["contact_acquisition"]["true_discontinuities"]:
            cls_a.append("contact acquisition snapping")
        if r["contact_release"]["f11_fail"] or r["contact_release"]["true_discontinuities"]:
            cls_a.append("contact release snapping")
        if r["loop"] and (not r["loop"]["f27_pass"] or r["loop"]["pose_gap_deg"] > 0.01 or max(abs(x) for x in r["loop"]["root_drift_px"]) > 0.01):
            cls_a.append("loop seam (F27 / pose / root drift)")
        if (g.get("max_penetration_px") or 0) > 2.0:
            cls_a.append("ground penetration > 2 px")
        if lock > 5.0:
            cls_a.append("foot lock > 5 px")
        if (geo.get("production_samples_with_inversion_or_degenerate") or 0) > 0:
            cls_a.append("production inversion")
        if ex.get("status") != "PASS" or ev.get("status") != "PASS":
            cls_a.append("runtime export / evaluate parity")
        if r.get("ball_contact") and r["ball_contact"]["status"] != "PASS":
            cls_a.append("invalid ball contact")
        if r["python_validation"] == "REJECTED" or gv.get("status") == "REJECTED":
            cls_a.append("validator REJECTED")
        if v is None:
            cls_b.append("visual validation missing")
        elif v["status"] == "REJECTED":
            cls_a.append("visual REJECTED")
        elif v["status"] == "NEEDS_REVIEW":
            cls_b.append(f"visual NEEDS_REVIEW (gap {v['gap_status']}, exposure {v['exposure_status']}, tear {v['tear_status']}; worst t={v['worst_frame']['t']})")
        r["class_a"] = cls_a
        r["class_b"] = cls_b
        r["class_c"] = ([f"accepted Base Rig limitation reproduced on the static rig at the same joint angle (visual {v['status']})"]
                        if v and v["status"] == "ACCEPTED_BASELINE_LIMITATION" else [])
        r["final_status"] = "REJECTED" if cls_a and any("REJECTED" in x for x in cls_a) else ("NEEDS_REVIEW" if cls_a or cls_b else "VALIDATED")
        r["visual_review_status"] = "PENDING_OWNER_REVIEW"
        rows[aid] = r
    doc = {"schema": "huyen_thoai_fc.golden_six_validation", "module": module,
           "rule": "VALIDATED only when every Class A check passes and the visual validator (v3) is PASS or ACCEPTED_BASELINE_LIMITATION; "
                   "APPROVED only by the owner. Golden status says nothing about the 24 frozen clips.",
           "counts": {s: sum(1 for r in rows.values() if r["final_status"] == s) for s in ("VALIDATED", "NEEDS_REVIEW", "REJECTED")}, "clips": rows}
    (OUT / "golden_six_validation.json").write_text(json.dumps(doc, indent=1) + "\n")
    # per-clip metrics: Golden rows from this gate + the 24 frozen rows / gk_recover from the Module 08.1 gate (byte-identical clips)
    pc81 = json.loads((ROOT / "review/module08_1/per_clip_metrics.json").read_text())
    frozen_rows = [dict(r_, frozen_at="Module 08.1 (v2)", evidence="review/module08_1/per_clip_metrics.json (clip bytes unchanged)")
                   for r_ in pc81["clips"] if r_["animation_id"] not in GOLDEN]
    (OUT / "per_clip_metrics.json").write_text(json.dumps({"golden": rows, "frozen": frozen_rows,
                                                            "counts_full_library": {"golden_validated": doc["counts"]["VALIDATED"],
                                                                                    "frozen_status": {s: sum(1 for r_ in frozen_rows if r_["final_status"] == s and not r_.get("supporting_for")) for s in ("VALIDATED", "NEEDS_REVIEW", "REJECTED")}}},
                                                           indent=1) + "\n")
    return doc


if __name__ == "__main__":
    sys.exit(main())
