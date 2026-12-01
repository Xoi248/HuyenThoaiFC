#!/usr/bin/env python3
"""Module 08C kick regression: the Module 07 kick_probe stays untouched (assets/animations/probes/kick_probe.json); kick_probe_v2 is
generated from the SAME authored keys (assets/animations/specs/kick_probe.spec.json, anatomical units) and the SAME contact contract
(far = support foot planted for the whole clip, near planted at start / end) through the Module 08 foot-lock solver.
Writes assets/animations/football/regression/{kick_probe_v2.spec.json,kick_probe_v2.json} and
tests/animation/results/football/kick_regression.json"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import anim_core as A  # noqa: E402
import contacts as C  # noqa: E402
import motion as M  # noqa: E402

DIR = ROOT / "assets/animations/football/regression"


def spec_from_m07() -> dict:
    s = json.loads((ROOT / "assets/animations/specs/kick_probe.spec.json").read_text())
    d = float(s["duration_seconds"])
    keys = [{"t": round(k["time_seconds"] / d, 6), "pose": k.get("pose", {}), **({"interp": k["interpolation"]} if "interpolation" in k else {})}
            for k in s["keys"]]
    return {"motion_id": "kick_probe_v2", "display_name": "kick probe v2 (Module 08 foot lock, Module 07 keys)", "motion_type": "regression",
            "category": "action", "priority": "regression", "duration_seconds": d, "loop": False, "fps": 30, "interpolation": s.get("interpolation", "smooth"),
            "keys": keys,
            "contacts": [{"side": "far", "from": 0.0, "to": 1.0, "type": "PLANTED", "anchor": "rest"},
                         {"side": "near", "from": 0.0, "to": 0.06, "type": "PLANTED", "anchor": "rest"},
                         {"side": "near", "from": 0.94, "to": 1.0, "type": "PLANTED", "anchor": "rest"}],
            "phases": [{"name": "anticipation", "from": 0.0, "to": 0.25}, {"name": "backswing", "from": 0.25, "to": 0.32},
                       {"name": "acceleration", "from": 0.32, "to": 0.392857}, {"name": "contact", "from": 0.392857, "to": 0.41},
                       {"name": "follow_through", "from": 0.41, "to": 0.75}, {"name": "recovery", "from": 0.75, "to": 1.0}],
            "events": [{"id": "ball_contact", "t": 0.392857, "bone": "foot_near", "socket": "instep_near", "payload": {"contact_type": "shot", "contact_side": "near"}},
                       {"id": "animation_peak", "t": 0.571429}, {"id": "animation_finished", "t": 1.0}],
            "ball": {"t": 0.392857, "socket": "instep_near", "contact_type": "shot", "suggested_direction": [1.0, -0.1]},
            "transition_profile": "action", "solver": {"lock_fps": 120, "ramp_s": 0.04, "root_x_comp": True}}


def lock_saturation(clip, rig):
    """IK limit saturation on the support leg: samples where a support-leg bone sits on its production limit (+-0.05 deg)"""
    sat, n = 0, 0
    for i in range(int(clip["duration_seconds"] * 120) + 1):
        r = A.evaluate(clip, i / 120)["rotation_delta_degrees"]
        n += 1
        if any(abs(r.get(b, 0.0) - lim) < 0.05 for b in ("thigh_far", "shin_far", "foot_far") for lim in rig.limits[b]["soft_deg"]):
            sat += 1
    return {"samples": n, "saturated": sat}


def main():
    rig = A.Rig()
    spec = spec_from_m07()
    DIR.mkdir(parents=True, exist_ok=True)
    (DIR / "kick_probe_v2.spec.json").write_text(json.dumps(spec, indent=1) + "\n")
    clip = M.generate_clip(spec, rig)
    A.save(clip, DIR / "kick_probe_v2.json")
    old = A.load(ROOT / "assets/animations/probes/kick_probe.json")
    decl = spec["contacts"]
    dsec = [dict(c, **{"from": c["from"] * spec["duration_seconds"], "to": c["to"] * spec["duration_seconds"]}) for c in decl]
    g_old = C.measure(old, rig, 4, 0.0, contacts=dsec)
    g_new = C.measure(clip, rig, 4, 0.0, contacts=dsec)
    v_new = A.validate(clip, rig, 4)
    rep = {"contract": "far support foot PLANTED for the whole clip (not shortened), near planted at start and end; same authored keys",
           "module07_kick_probe": {"max_penetration_px": g_old["max_penetration_px"], "worst": g_old["worst_penetration"],
                                   "support_far": g_old["sides"]["far"], "m07_reported": {"subframe_toe_penetration_px": 3.83, "ik_lock_max_error_px": 32.39,
                                                                                          "ik_lock_clamped_frames": 9, "method": "Module 07 bone points"},
                                   "support_saturation": lock_saturation(old, rig)},
           "module08_kick_probe_v2": {"max_penetration_px": g_new["max_penetration_px"], "worst": g_new["worst_penetration"],
                                      "support_far": g_new["sides"]["far"], "solver": clip["metadata"]["solver"], "validation": v_new["status"],
                                      "validation_warnings": sorted({w["code"] for w in v_new["warnings"]}), "support_saturation": lock_saturation(clip, rig)},
           "targets": {"penetration_px": 2.0, "planted_error_px": 5.0}}
    nf = rep["module08_kick_probe_v2"]
    rep["result"] = {"penetration_ok": nf["max_penetration_px"] <= 2.0, "planted_error_ok": nf["support_far"]["foot_lock_error_px"] <= 5.0,
                     "world_slide_px": nf["support_far"]["foot_slide_world_px"], "limit_reached_samples": nf["solver"]["status"].get("LIMIT_REACHED", 0),
                     "unreachable_samples": nf["solver"]["status"].get("UNREACHABLE", 0), "root_compensation_px": nf["solver"]["root_comp_px"]}
    out = ROOT / "tests/animation/results/football/kick_regression.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rep, indent=1) + "\n")
    print(json.dumps({"old": {"pen": g_old["max_penetration_px"], "lock_err": g_old["sides"]["far"]["foot_lock_error_px"], "slide": g_old["sides"]["far"]["foot_slide_world_px"]},
                      "new": {"pen": g_new["max_penetration_px"], "lock_err": g_new["sides"]["far"]["foot_lock_error_px"], "slide": g_new["sides"]["far"]["foot_slide_world_px"],
                              "status": nf["solver"]["status"], "root_comp": nf["solver"]["root_comp_px"], "valid": v_new["status"]}}))


if __name__ == "__main__":
    main()
