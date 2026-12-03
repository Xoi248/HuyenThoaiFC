#!/usr/bin/env python3
"""Module 08.3 - Golden driver (reuses the Module 08.2 measurement code unchanged; output in review/module08_3).

  python3 golden_083.py sprint_reports   python report (validation + ground) of the locally refined sprint (football_v3_3)
  python3 golden_083.py registry         registry v3: sprint -> refined clip / resource (version 4); every other entry unchanged
  python3 golden_083.py frozen           frozen 25-clip manifest vs the Module 08.2 handover + Golden unchanged-clip check
  python3 golden_083.py contacts|loops|gate|all
"""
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
import contacts as C  # noqa: E402
import golden_082 as G2  # noqa: E402

OUT = ROOT / "review/module08_3"
RES = ROOT / "tests/animation/results"
REG3 = ROOT / "assets/animations/registry/football_animation_registry_v3.json"
SPRINT = "assets/animations/football_v3_3/locomotion/sprint.json"
SPRINT_RT = "assets/animations/runtime/football_v3_3/sprint.tres"
HANDOVER_082 = "4db95fa52e1cf084baf37eecb5e9b90143b8e59f"
TESTED_082 = "07fa0eaea0d78570656b7eee0dda1b26bcaec635"
GOLDEN_UNCHANGED = ["idle", "walk", "run", "short_pass", "normal_shot"]


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def git_bytes(rev, path):
    r = subprocess.run(["git", "show", f"{rev}:{path}"], cwd=ROOT, capture_output=True)
    return r.stdout if r.returncode == 0 else None


def sprint_reports() -> dict:
    rig = A.Rig()
    p = ROOT / SPRINT
    clip = A.load(p)
    v = A.validate(clip, rig, 4)
    vs = (clip["metadata"].get("locomotion") or {}).get("virtual_speed_px_s", 0.0)
    g = C.measure(clip, rig, 4, vs, None, float(clip["metadata"].get("virtual_accel_px_s2", 0.0) or 0.0))
    rep = {"animation_id": "sprint", "clip": SPRINT, "sha256": sha(p.read_bytes()),
           "python_validation": {"status": v["status"], "errors": v["errors"], "warnings": v["warnings"], "samples": v["samples"]},
           "ground": {k: g[k] for k in g if k != "timeline"}, "ground_timeline": g["timeline"], "solver": clip["metadata"].get("solver")}
    od = RES / "football_v3_3"
    od.mkdir(parents=True, exist_ok=True)
    (od / "sprint.python.json").write_text(json.dumps(rep, indent=1) + "\n")
    print("sprint v4 python", v["status"], "pen", g["max_penetration_px"])
    return rep


def registry() -> dict:
    reg = json.loads(REG3.read_text())
    reg["transition_bridges"] = "assets/animations/registry/transition_bridges_v1.json"
    reg["transition_bridges_rule"] = ("Module 08.3: the 15 required Golden transitions use the baked contact-aware bridge (FootballAnimLibrary.transition); "
                                      "any other pair, and an interrupted transition, keeps animation_transition_profiles_v3.json")
    for e in reg["animations"]:
        if e["animation_id"] != "sprint":
            continue
        if e["source_clip"] != SPRINT:
            e["baseline_v3_entry"] = {"source_clip": e["source_clip"], "runtime_resource": e["runtime_resource"], "content_hash": e["content_hash"], "version": e["version"]}
        c = A.load(ROOT / SPRINT)
        gv = json.loads((RES / "football_v3_3/sprint.godot_validation.json").read_text())
        py = json.loads((RES / "football_v3_3/sprint.python.json").read_text())
        e.update({"source_clip": SPRINT, "runtime_resource": SPRINT_RT, "version": 4, "content_hash": sha((ROOT / SPRINT).read_bytes()),
                  "godot_validation": gv.get("status"), "python_validation": py["python_validation"]["status"],
                  "local_refinement": "Module 08.3: shin_far keys > 94 deg remapped (smooth saturation, peak 100 -> 97.35 deg) - "
                                      "leg_far triangle 221 area ratio 0.019 -> 0.042 (review/module08_3/sprint_local_refinement.json)",
                  "events": [{"event_id": x["event_id"], "time_seconds": x["time_seconds"]} for x in c["events"]],
                  "contact_intervals": c["metadata"].get("contacts", [])})
    REG3.write_text(json.dumps(reg, indent=1) + "\n")
    return reg


def frozen() -> dict:
    """25 frozen clips (+ the 5 unchanged Golden clips): canonical / runtime / spec / registry entry bytes vs the Module 08.2 handover"""
    cur = {e["animation_id"]: e for e in json.loads(REG3.read_text())["animations"]}
    old_reg = json.loads(git_bytes(HANDOVER_082, "assets/animations/registry/football_animation_registry_v3.json"))
    old = {e["animation_id"]: e for e in old_reg["animations"] + old_reg.get("supporting", [])}
    for e in json.loads(REG3.read_text()).get("supporting", []):
        cur[e["animation_id"]] = e
    rows, bad = [], []
    for aid, e in sorted(cur.items()):
        if aid == "sprint":
            continue
        o = old[aid]
        files = {}
        for k in ("source_clip", "runtime_resource"):
            b0 = git_bytes(HANDOVER_082, o[k])
            b1 = (ROOT / e[k]).read_bytes() if (ROOT / e[k]).exists() else None
            files[k] = {"path": e[k], "same_path": e[k] == o[k], "sha256_082": sha(b0) if b0 else None, "sha256_now": sha(b1) if b1 else None,
                        "identical": b0 is not None and b1 is not None and b0 == b1}
        ent_same = {k: e.get(k) == o.get(k) for k in ("duration_seconds", "events", "contact_intervals", "loop_mode", "transition_profile", "interrupt_policy", "ball_contact")}
        ok = all(f["identical"] and f["same_path"] for f in files.values()) and all(ent_same.values())
        row = {"animation_id": aid, "scope": "golden_unchanged" if aid in GOLDEN_UNCHANGED else "frozen", "files": files, "registry_fields_identical": ent_same,
               "status": "UNCHANGED" if ok else "CHANGED"}
        rows.append(row)
        if not ok:
            bad.append(aid)
    doc = {"baseline": f"Module 08.2 handover {HANDOVER_082}", "rule": "byte comparison of canonical clip + runtime resource + registry contract fields",
           "frozen_count": sum(r["scope"] == "frozen" for r in rows), "golden_unchanged_count": sum(r["scope"] == "golden_unchanged" for r in rows),
           "changed": bad, "status": "PASS" if not bad else "FAIL", "clips": rows,
           "sprint": {"status": "LOCALLY_REFINED (version 4)", "report": "review/module08_3/sprint_local_refinement.json"}}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "frozen_library_regression.json").write_text(json.dumps(doc, indent=1) + "\n")
    print("frozen", doc["status"], doc["frozen_count"], "golden unchanged", doc["golden_unchanged_count"], "changed", bad)
    return doc


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["sprint_reports", "registry", "frozen", "contacts", "loops", "gate", "all", "sprint_geometry"])
    a = ap.parse_args()
    G2.OUT = OUT
    OUT.mkdir(parents=True, exist_ok=True)
    if a.cmd == "sprint_reports":
        sprint_reports()
    if a.cmd == "registry":
        registry()
    if a.cmd == "sprint_geometry":
        sprint_geometry()
    if a.cmd in ("frozen", "all"):
        frozen()
    if a.cmd in ("contacts", "all"):
        s = G2.contacts()
        for reg, v in s.items():
            print(reg, {k: (x["f11_fail"], x["f12_fail"], x["true_discontinuities"], x["boundaries"]) for k, x in v.items()})
    if a.cmd in ("loops", "all"):
        d = G2.loops()
        print("F27 global", d["global_f27"], "golden", d["golden_f27"], d["global_failing"])
    if a.cmd in ("gate", "all"):
        vj = RES / "visual_v3_3/visual_validation_v3.json"
        d = G2.gate(result_dirs={"sprint": RES / "football_v3_3"}, visual_json=vj if vj.exists() else None, module="08.3")
        print(d["counts"], {k: (v["final_status"], v["class_a"]) for k, v in d["clips"].items()})
    return 0




# ------------------------------------------------------------------------------------------------ Sprint geometry (spec s34-s37)
def sprint_geometry() -> dict:
    import numpy as np
    from PIL import Image
    before = json.loads((RES / "m083/sprint_geometry_v082.json").read_text())
    after = json.loads((RES / "m083/sprint_geometry_v083.json").read_text())
    cfg = json.loads((ROOT / "tools/character_factory/auto_weights/weight_config_v2.json").read_text())["quality_thresholds"]
    w = before["worst"]
    img = np.asarray(Image.open(ROOT / w["texture"].replace("res://", "")).convert("RGBA"))
    uv = np.array([v["uv"] for v in w["vertices"]])
    cr = lambda u, v: u[0] * v[1] - u[1] * v[0]
    px = []
    for y in range(int(uv[:, 1].min()) - 1, int(uv[:, 1].max()) + 2):
        for x in range(int(uv[:, 0].min()) - 1, int(uv[:, 0].max()) + 2):
            p = np.array([x + 0.5, y + 0.5])
            a, b, c = uv
            den = cr(b - a, c - a)
            s, t = cr(p - a, c - a) / den, cr(b - a, p - a) / den
            if s >= 0 and t >= 0 and s + t <= 1:
                px.append(img[y, x])
    px = np.array(px)
    alpha = px[:, 3]
    tex_class = ("FULLY_TRANSPARENT_PADDING" if alpha.max() == 0 else "VISIBLE_TEXTURE" if alpha.min() > 200 else "MIXED_ALPHA")
    rec = {"metric": {"runtime (AnimValidator.geometry, library gate)": "signed area ratio deformed / rest of EVERY triangle of the 7 skinned parts "
                                                                       "(visible and transparent-padding triangles alike), worst over the samples",
                      "module06 (deformation_audit.cpu_metrics)": "same signed area ratio, triangles whose centroid lies within 1.6 x joint radius of the "
                                                                    "audited joint, production poses",
                      "formula_identical": True, "scope_difference": "runtime = whole mesh, Module 06 = joint neighbourhood (the sprint triangle is at the far knee: inside both scopes)"},
           "thresholds_source": "tools/character_factory/auto_weights/weight_config_v2.json quality_thresholds.production",
           "degenerate_area_ratio": cfg["production"]["degenerate_area_ratio"], "min_area_ratio_quality": cfg["production"]["min_area_ratio"],
           "meaning": {"0.01": "DEGENERACY threshold (a triangle collapsing to < 1 % area; AnimValidator counts it as 'degenerate', production FAIL level)",
                       "0.03": "production DEFORMATION QUALITY threshold (Module 06: 'Elbow/knee creases are allowed to compress to 3 % area (inner fold) "
                               "but never invert'; below it = NEEDS_REVIEW)"},
           "conclusion": "0.01 and 0.03 are NOT the same criterion: 0.01 = degeneracy, 0.03 = production quality. The Module 08.2 label "
                         "'library threshold 0.01 PASS' only proves non-degeneracy; the applicable production quality threshold is 0.03 and the "
                         "08.2 sprint (0.0192) did not meet it (NEEDS_REVIEW, not PASS).",
           "applied_in_08_3": "min_area_ratio >= 0.03 required for the Golden sprint (no threshold lowered)"}
    (OUT / "sprint_geometry_threshold_reconciliation.json").write_text(json.dumps(rec, indent=1) + "\n")
    loc = {"clip_08_2": before["clip"], "hz": before["hz"], "worst_08_2": {k: w[k] for k in w if k != "rotation"},
           "triangle_texture": {"uv_pixels": int(len(px)), "alpha_min": int(alpha.min()), "alpha_mean": round(float(alpha.mean()), 1), "alpha_max": int(alpha.max()),
                                "dark_outline_px": int(((px[:, :3].mean(1) < 70) & (alpha > 200)).sum()), "class": tex_class},
           "triangles_below_0_03_08_2": before["triangles_below_0_03"], "interval_below_0_03_s": [min(v["first"] for v in before["triangles_below_0_03"].values()),
                                                                                                  max(v["last"] for v in before["triangles_below_0_03"].values())],
           "phase": "far-leg recovery swing (far foot released at 0.342 s, next far contact at 0.207 s of the next cycle): heel toward the buttock, "
                    "shin_far at its production soft limit (100 deg)",
           "classification": "MIXED_ALPHA triangle compression at the back of the far knee caused by the animation pose (knee flexion at the soft "
                             "limit); geometry limitation of the accepted mesh at that angle, not an inversion",
           "sensitivity_shin_far_deg_to_ratio": {"100": 0.0191, "97": 0.0456, "95": 0.0638, "92": 0.092, "90": 0.1113},
           "after_08_3": {"clip": after["clip"], "worst": {k: after["worst"][k] for k in after["worst"] if k not in ("rotation", "vertices")},
                          "triangles_below_0_03": after["triangles_below_0_03"]}}
    (OUT / "sprint_geometry_analysis.json").write_text(json.dumps(loc, indent=1) + "\n")
    print("sprint geometry", w["area_ratio"], "->", after["worst"]["area_ratio"], tex_class)
    return loc


if __name__ == "__main__":
    sys.exit(main())
