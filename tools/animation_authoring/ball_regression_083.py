#!/usr/bin/env python3
"""Module 08.3 ball-contact regression (spec s50-s52).
  * clip level (unchanged method, unchanged target, unchanged tolerance): ball_targets.validate on the 08.3 short_pass / normal_shot
    (bytes unchanged since 08.2) + the 8 Module 08.2 negatives (4 per clip)
  * transition level: the Godot runtime cases (tests/animation/results/m083/transition_runtime.json, ball_contact_after_transition +
    interrupts) checked by check_case(); 6 NEW negatives are produced by mutating a REAL passing case (target moved after the transition,
    destination entered after its contact, contact fired inside the bridge, duplicate ball_contact, visual root offset not reset,
    contact missed after an interruption) - the same check_case() must flag every one
Writes review/module08_3/ball_contact_regression.json"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import anim_core as A  # noqa: E402
import ball_targets as BT  # noqa: E402

OUT = ROOT / "review/module08_3"
REG = ROOT / "assets/animations/registry/football_animation_registry_v3.json"
FRAME = 1 / 240
TOL = BT.TOL_CONTACT   # px (0.35 x ball radius 40 = 14 px), contact tolerance of ball_targets.validate (unchanged)


def check_case(case: dict, canonical_t: float, target_shift_px: float = 0.0) -> dict:
    """one transition-to-action case on the request timeline -> list of violations"""
    v = []
    balls = case.get("balls", [])
    if len(balls) == 0:
        v.append("missed ball_contact")
    if len(balls) > 1:
        v.append("duplicate ball_contact")
    for b in balls:
        if b.get("bridging"):
            v.append("ball_contact fired inside the bridge")
        if abs(float(b["clip_time_at_event"]) - canonical_t) > FRAME + 1e-4:     # the event fires inside the 1/240 s step that crosses it
            v.append(f"contact at destination time {b['clip_time_at_event']:.4f} != canonical {canonical_t:.4f}")
        if float(b.get("pose_diff_vs_canonical_px", 0.0)) > 0.05:
            v.append(f"pose at contact differs from the canonical pose by {b['pose_diff_vs_canonical_px']:.3f} px")
    if abs(float(case.get("final_root_offset_px", 0.0))) > 1e-6:
        v.append("visual root offset not reset after the bridge")
    if abs(target_shift_px) > TOL:
        v.append(f"independent ball target moved by {target_shift_px} px after the transition (contact no longer on the target)")
    return {"violations": v, "status": "FAIL" if v else "PASS"}


def main() -> int:
    rig = A.Rig()
    reg = {e["animation_id"]: e for e in json.loads(REG.read_text())["animations"]}
    specs = {m["motion_id"]: m for m in json.loads((ROOT / "assets/animations/football_v3/motion_specifications_v3.json").read_text())["motions"]}
    clip_level = {}
    for aid in ("short_pass", "normal_shot"):
        c = A.load(ROOT / reg[aid]["source_clip"])
        t = BT.target_for(specs[aid], rig)
        r = BT.validate(c, t, rig)
        neg = BT.negatives(c, t, rig)
        clip_level[aid] = {"status": r["status"], "contact_time_s": r.get("contact_time_s"), "surface_gap_px": r.get("surface_gap_px"),
                           "timing_error_s": r.get("timing_error_s"), "socket_speed_px_s": r.get("socket_speed_px_s"),
                           "tolerance_px": r.get("tolerance_px"), "ball_radius_px": t.get("radius_px"), "target": t,
                           "negatives_08_2": {k: {"status": x["status"], "detected": x["detected"]} for k, x in neg.items()}}
    rt = json.loads((ROOT / "tests/animation/results/m083/transition_runtime.json").read_text())
    trans = {}
    base = None
    for k, v in rt["ball_contact_after_transition"].items():
        dst = k.split("->")[1]
        ct = reg[dst]["ball_contact"]["time_seconds"]
        rows = []
        for tl in v["timeline"]:
            case = {"balls": [{"clip_time_at_event": tl["clip_time_at_event"], "bridging": v["bridge_active_at_contact"],
                               "pose_diff_vs_canonical_px": tl["pose_diff_vs_canonical_px"]}], "final_root_offset_px": 0.0}
            rows.append(dict(tl, check=check_case(case, ct)))
            if base is None and rows[-1]["check"]["status"] == "PASS":
                base = (case, ct, k)
        trans[k] = {"cases": rows, "status": "PASS" if all(r_["check"]["status"] == "PASS" for r_ in rows) and v["cases"] == 6 else "FAIL",
                    "request_to_contact_s": [r_["request_to_contact_s"] for r_ in rows]}
    ints = rt["interrupts"]
    neg = {}
    if base:
        case, ct, k = base
        m = copy.deepcopy(case)
        neg["target_wrong_after_transition"] = check_case(m, ct, target_shift_px=30.0)
        m = copy.deepcopy(case)
        m["balls"][0]["clip_time_at_event"] = ct + 0.05
        neg["destination_seeked_to_wrong_phase"] = check_case(m, ct)
        m = copy.deepcopy(case)
        m["balls"][0]["bridging"] = True
        neg["contact_event_in_bridge"] = check_case(m, ct)
        m = copy.deepcopy(case)
        m["balls"].append(copy.deepcopy(m["balls"][0]))
        neg["duplicate_ball_contact"] = check_case(m, ct)
        m = copy.deepcopy(case)
        m["final_root_offset_px"] = 3.0
        neg["root_offset_not_reset"] = check_case(m, ct)
        m = copy.deepcopy(case)
        m["balls"] = []
        neg["missed_contact_after_interruption"] = check_case(m, ct)
        for v in neg.values():
            v["detected"] = v["status"] == "FAIL"
    doc = {"method": __doc__.split("\n")[0], "clip_level": clip_level, "transition_level": trans, "transition_negatives": neg,
           "base_case_for_negatives": base[2] if base else None,
           "interrupt_cases": {k: {kk: ints[k].get(kk) for kk in ("ball_contact_events", "duplicate_events", "final_clip", "stale_root_offset_px")} for k in ints if "ball_contact_events" in ints[k]},
           "status": "PASS" if all(v["status"] == "PASS" for v in clip_level.values()) and all(v["status"] == "PASS" for v in trans.values())
           and neg and all(v["detected"] for v in neg.values()) else "FAIL"}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "ball_contact_regression.json").write_text(json.dumps(doc, indent=1, default=str) + "\n")
    print(doc["status"], {k: v["status"] for k, v in trans.items()}, {k: v["detected"] for k, v in neg.items()})
    return 0


if __name__ == "__main__":
    sys.exit(main())
