#!/usr/bin/env python3
"""Module 08A - baseline audit of the accepted Module 07 animation system.
Re-measures the Module 07 defects on the UNCHANGED probe clips with the Module 08 ground contact system (outline of the accepted boot
textures, 4 subframes) next to the numbers Module 07 reported (tests/animation/results/batch/*.godot_validation.json, bone-point
method), classifies each defect by cause, lists validation coverage, and renders the worst frames with Godot.
Writes review/module08/{module07_baseline_audit,ground_contact_baseline,animation_validation_coverage}.json + images/baseline_defects.png"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import anim_core as A  # noqa: E402
import contacts as C  # noqa: E402
import render08 as R  # noqa: E402

OUT = ROOT / "review/module08"
PROBES = ["kick_probe", "blend_transition_probe", "run_cycle_probe", "ik_target_probe"]
CAUSES = ["animation_authoring", "ik_solver", "interpolation", "blending", "base_rig_deformation", "texture_coverage", "ground_contact_measurement",
          "runtime_player"]


def main():
    rig = A.Rig()
    ground = {}
    m07 = {}
    worst = {}
    for p in PROBES:
        c = A.load(ROOT / f"assets/animations/probes/{p}.json")
        g = C.measure(c, rig, 4, 0.0, contacts=[])           # probes declare no Module 08 contact intervals: penetration / states only
        ground[p] = {k: v for k, v in g.items() if k != "timeline"}
        worst[p] = g["worst_penetration"]
        mv = ROOT / f"tests/animation/results/batch/{p}.godot_validation.json"
        if mv.exists():
            d = json.loads(mv.read_text())
            gc = d.get("ground_contact", {})
            m07[p] = {"status": d["status"], "warnings": sorted({w["code"] for w in d["warnings"]}),
                      "ground_contact": {k: gc[k] for k in gc if k not in ("samples", "timeline", "per_sample")} if isinstance(gc, dict) else gc,
                      "geometry": {k: d["geometry"][k] for k in d.get("geometry", {}) if k in ("inverted", "degenerate", "min_area_ratio", "max_stretch", "worst")}}
    kick = A.load(ROOT / "assets/animations/probes/kick_probe.json")
    gb = kick["metadata"].get("ground_bake", {})
    defects = [
        {"id": "D1", "probe": "kick_probe", "issue": "support-foot IK lock hits production joint limits", "m07": {"ik_lock_clamped_frames": gb.get("ik_lock_clamped_frames"),
         "ik_lock_max_error_px": gb.get("ik_lock_max_error_px")}, "remeasured": {"note": "the probe clip is unchanged; the residual is baked into it"},
         "causes": ["animation_authoring", "ik_solver"], "reason": "the authored kick asks the far ankle to stay at its rest spot while the pelvis rotates and drops; the "
         "two-bone solver clamps to the production range and Module 07 had no pelvis / visual-root compensation nor foot roll (flat-foot lock only)",
         "module08_fix": "08C contact-aware foot lock: foot roll about heel / toe pivot, visual root compensation inside the translation policy, residual + LIMIT_REACHED reporting"},
        {"id": "D2", "probe": "kick_probe", "issue": "toe below the pitch between authoring frames", "m07": {"subframe_penetration_px": 3.83, "t": 0.5222},
         "remeasured": worst["kick_probe"], "causes": ["interpolation", "ground_contact_measurement"],
         "reason": "Module 07 baked ground correction on authoring frames only; smooth interpolation between keys lets the swinging foot dip. "
         "Module 07 measured bone points (ankle/foot/toe bone ends), Module 08 measures the boot outline -> the two numbers differ by method",
         "module08_fix": "solver on a 120-240 Hz grid + adaptive refinement at 1/4, 1/2, 3/4 of every key interval (no dip > 0.25 px between keys)"},
        {"id": "D3", "probe": "blend_transition_probe", "issue": "ground penetration during the linear crossfade", "m07": {"max_penetration_px": 21.2},
         "remeasured": worst["blend_transition_probe"], "causes": ["blending"],
         "reason": "linear interpolation of two local rotation sets is not linear in foot position: hip/knee/foot rotations blended independently "
         "shorten or lengthen the leg and the blended sole can end below the ground line although both source poses touch it",
         "module08_fix": "08D ground-aware crossfade (runtime visual-root correction only while blending, contact priority) - see F13-F20"},
        {"id": "D4", "probe": "run_cycle_probe", "issue": "stance foot slides in the world (in-place cycle measured without virtual speed)", "m07": m07.get("run_cycle_probe", {}).get("ground_contact"),
         "remeasured": ground["run_cycle_probe"]["sides"], "causes": ["animation_authoring", "ground_contact_measurement"],
         "reason": "Module 07 measured slide in character-local space; an in-place run must slide locally at the virtual speed. Module 08 measures world-space "
         "slide with virtual_speed = stride / stance time and locks the stance foot to x0 - v*t", "module08_fix": "08B world-space foot lock + metric"},
        {"id": "D5", "probe": "ik_target_probe", "issue": "none beyond rig limitations (validated)", "m07": m07.get("ik_target_probe", {}).get("status"),
         "remeasured": worst["ik_target_probe"], "causes": [], "reason": "kept as regression reference", "module08_fix": "-"},
        {"id": "D6", "probe": "elbow_bend_probe", "issue": "strongly compressed triangles at full elbow flexion (min area ratio 0.032)", "m07": {"min_area_ratio": 0.032},
         "causes": ["base_rig_deformation"], "reason": "LBS at the accepted 06.2 mesh / weights; no inverted or degenerate triangle (threshold 0.01 kept)",
         "module08_fix": "not fixed (accepted rig is read-only); tracked by the visual validator and TD-22"},
        {"id": "D7", "probe": "knee / elbow seams", "issue": "sock / sleeve seams opening at large flexion", "causes": ["base_rig_deformation", "texture_coverage"],
         "reason": "accepted 06.2 limitation (TD-16 / TD-22)", "module08_fix": "visual validator classifies frames against the 06.2 per-joint envelope"},
        {"id": "D8", "probe": "runtime player", "issue": "no runtime defect reproduced (events, seek, loop, speed tests of Module 07 re-run in F30-F35)",
         "causes": ["runtime_player"], "reason": "-", "module08_fix": "gameplay events emitted once per play instance (anti-duplicate contract)"},
    ]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "ground_contact_baseline.json").write_text(json.dumps({"method": "Module 08 outline contact (contacts.measure, 4 subframes) on the unchanged Module 07 probes",
                                                                   "probes": ground, "module07_reported": m07}, indent=1) + "\n")
    (OUT / "module07_baseline_audit.json").write_text(json.dumps({"module": "08A", "audited": PROBES, "cause_classes": CAUSES, "defects": defects,
        "note": "Module 07 numbers come from the Module 07 result files; remeasured numbers use the Module 08 method. Different methods are labelled, "
                "never mixed"}, indent=1) + "\n")
    cov = [
        ("schema / version / rig signature", "M07", "M08"), ("joint limits on keys", "M07", "M08"), ("joint limits on samples (continuous)", "M07", "M08"),
        ("forbidden scale / translation", "M07", "M08"), ("loop continuity + seam velocity", "M07", "M08"), ("events (time, order, loop end, duplicates)", "M07", "M08"),
        ("triangle inversion", "M07 (Godot geometry)", "M08"), ("degenerate triangles", "M07", "M08"), ("minimum triangle area ratio", "M07", "M08"),
        ("maximum edge stretch", "M07", "M08"), ("minimum edge stretch / area compression", "partial (min area ratio)", "M08 (min area ratio, reported per clip)"),
        ("ground penetration", "M07 (bone points)", "M08 (boot outline, 4 subframes)"), ("planted foot displacement / world slide", "no", "M08"),
        ("foot-lock residual + IK limit saturation", "authoring log only", "M08 (solver log + measure)"), ("contact states PLANTED/TOE/HEEL/SWING/AIRBORNE", "no", "M08"),
        ("transparent joint gaps (06 metric)", "no", "M08 visual validator"), ("largest connected gap component", "no", "M08 visual validator"),
        ("outline discontinuity", "no", "M08 visual validator (dark-stroke components vs rest)"), ("silhouette distortion", "no", "M08 (opaque ratio vs rest)"),
        ("head-neck / shoulder / waist / hip / sock-boot seams", "no", "M08 (joint ROIs neck, shoulders, waist, hips, ankles)"),
        ("hidden reconstruction visibility", "no", "NOT_INTEGRATED (needs per-part tinted passes)"), ("texture exposure", "no", "NOT_INTEGRATED (same reason)"),
        ("runtime export parity", "M07", "M08"), ("crossfade ground contact", "no", "M08 F13-F20")]
    (OUT / "animation_validation_coverage.json").write_text(json.dumps({"coverage": [{"metric": a, "module07": b, "module08": c} for a, b, c in cov]}, indent=1) + "\n")
    # worst frames rendered by Godot
    views, items = [], []
    for p in PROBES:
        w = worst[p]
        t = w.get("t", 0.0)
        views.append({"name": f"b_{p}", "w": 420, "h": 520, "bg": R.DARK, "chars": [{"x": 210, "y": 480, "scale": 0.36, "clip": R.res(f"assets/animations/probes/{p}.json"), "t0": t}]})
        items.append((p, t, w))
    meta = R.run(views, Path("/tmp/m8/baseline"), Path("/tmp/m8/baseline/log.txt"))
    cells = []
    for p, t, w in items:
        im = Image.open(f"/tmp/m8/baseline/b_{p}.png").convert("RGB")
        c = A.load(ROOT / f"assets/animations/probes/{p}.json")
        R.overlay(im, meta["views"][f"b_{p}"]["chars"][0]["xf"], c, t, rig)
        R.label(im, p, (6, 6))
        R.label(im, f"t={t:.4f}s  worst penetration {w.get('px', 0):.2f} px ({w.get('side', '-')})", (6, 26), size=11)
        R.label(im, "Module 08 outline metric (4 subframes)", (6, 44), size=11)
        cells.append(im)
    img = R.stack([R.header(sum(c.width for c in cells) + 4 * len(cells), "Module 08A baseline defects - unchanged Module 07 probes, worst ground frame",
                            "Godot renders; overlay = per-side ground line + lowest boot point (red = below the pitch)"), R.row(cells)])
    (OUT / "images").mkdir(parents=True, exist_ok=True)
    img.save(OUT / "images/baseline_defects.png", optimize=True)
    print(json.dumps({p: worst[p] for p in PROBES}))


if __name__ == "__main__":
    main()
