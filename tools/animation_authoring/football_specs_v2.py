#!/usr/bin/env python3
"""Module 08.1 - motion specifications v2 (versioned; the Module 08 file assets/animations/football/motion_specifications.json is kept as is).

  python3 football_specs_v2.py   -> assets/animations/football_v2/motion_specifications_v2.json

v2 = the Module 08 specs (football_specs.py, unchanged) + per-clip changes listed in CHANGES with their reason:
  * every clip: solver.version = 2  -> motion.authored_clip_v2 (periodic / monotone cubic authoring interpolation instead of per-key
    smoothstep) + contact_v2.foot_lock_v2 (continuous root envelope, roll continuation, first-order contact ramps)
  * loop gaits: contact ramp = min(0.08 s, 13.5 % of the cycle) - bounded ankle acceleration at acquisition / release
  * CARRY_OVER: clips kept byte-identical from Module 08 (not regenerated only because the generator version changed)
Every changed parameter is recorded in the spec (spec["v2_changes"]) and therefore in the clip's spec_sha256."""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import football_specs as FS  # noqa: E402

OUT = ROOT / "assets/animations/football_v2/motion_specifications_v2.json"

CARRY_OVER = {
    "idle": "Module 08 VALIDATED clip, no defect found by the 08.1 audit (no contact boundary, loop seam 6 deg/s): kept byte-identical "
            "(spec 25: do not regenerate idle only because the generator version changed)",
}

# motion_id -> (dict of top-level / solver changes, reason). Filled by the golden-six / library refinement rounds (module08_1_report.md).
CHANGES: dict = {
    "walk": ({"replace_keys": ("regait", {"swing_peak": 0.69})},
             "double-support gait template: the knee-flexion swing key sat 45 ms after toe-off (0.645 of the cycle; formula made for "
             "flight gaits) -> 36 deg of shin flexion in 45 ms = toe-off jerk; moved to the middle of toe-off (0.6) .. drive (0.78)"),
    "dribble_walk": ({"replace_keys": ("regait", {"swing_peak": 0.69})}, "same double-support swing key timing fix as walk"),
    "run_start": ({"virtual_accel_px_s2": "auto"},
                  "run start = the body ACCELERATES from standing: the planted feet drift backwards in local space with constant acceleration "
                  "(x = x0 - a t^2 / 2, a from the authored push-off pose), instead of staying at the rest x (235 px from the authored push-off)"),
}


def _regait(mid: str, **kw) -> list:
    """re-run the Module 08 gait template for one clip with changed template parameters -> its keys (everything else identical)"""
    import inspect
    src = inspect.getsource(FS.specs) + inspect.getsource(FS.p1_specs)
    i = src.index(f'gait("{mid}"')
    j = i
    depth = 0
    while True:                      # the call expression gait("mid", ...)
        ch = src[j]
        depth += ch == "("
        depth -= ch == ")"
        j += 1
        if depth == 0 and ch == ")":
            break
    call = src[i:j]
    extra = ", ".join(f"{k}={v!r}" for k, v in kw.items())
    return eval(call[:-1] + ", " + extra + ")", {**vars(FS), "gait": FS.gait})["keys"]


def _apply(spec: dict, ch: dict) -> None:
    for k, v in ch.items():
        if k == "solver":
            spec["solver"].update(v)
        elif k == "replace_keys":
            spec["keys"] = _regait(spec["motion_id"], **v[1]) if isinstance(v, tuple) and v[0] == "regait" else v
        else:
            spec[k] = v


def supporting_specs() -> list:
    """supporting clips: complete a transition of a main clip, NOT part of the 30-clip main library"""
    dive = next(x for x in FS.specs() + FS.p1_specs() if x["motion_id"] == "gk_dive")
    ready = next(x for x in FS.specs() + FS.p1_specs() if x["motion_id"] == "gk_ready")
    end = sorted(dive["keys"], key=lambda k: k["t"])[-1]
    start = sorted(ready["keys"], key=lambda k: k["t"])[0]
    end_pose, end_root = dict(end["pose"]), list(end["root"])
    baked = ROOT / "assets/animations/football_v2/goalkeeper/gk_dive.json"
    if baked.exists():          # the BAKED gk_dive end pose (solver v2 may raise the root / move the legs): no step at dive -> recover
        import anim_core as A
        rig = A.Rig()
        c = A.load(baked)
        ev = A.evaluate(c, c["duration_seconds"])
        end_pose = {b: round(rig.raw_to_anat(b, v) if b != "root" else v, 4) for b, v in ev["rotation_delta_degrees"].items()}
        end_root = [round(x, 4) for x in ev["position_delta_px"].get("root", end_root)]
    keys = [
        {"t": 0.0, "pose": end_pose, "root": end_root},                                                     # exactly the (baked) gk_dive end pose
        {"t": 0.3, "pose": {"thigh_near": 28, "shin_near": 90, "foot_near": 6, "thigh_far": 30, "shin_far": 96, "foot_far": 6, "pelvis": 10,
                            "spine": 14, "chest": 8, "head": 2, "upper_arm_near": 30, "upper_arm_far": 12, "forearm_near": 58, "forearm_far": 80,
                            "root": 52}, "root": [30, 70]},                                                # roll onto the knees, near arm pushes
        {"t": 0.55, "pose": {"thigh_near": 26, "shin_near": 80, "foot_near": 8, "thigh_far": 28, "shin_far": 84, "foot_far": 8, "pelvis": 12,
                             "spine": 13, "chest": 7, "neck": -2, "head": -4, "upper_arm_near": 20, "upper_arm_far": 18, "forearm_near": 52,
                             "forearm_far": 56, "root": 20}, "root": [12, 58]},                            # rise from the knees
        {"t": 0.8, "pose": {"thigh_near": 18, "shin_near": 46, "foot_near": 8, "thigh_far": 18, "shin_far": 46, "foot_far": 8, "pelvis": 12,
                            "spine": 10, "chest": 6, "neck": -4, "head": -8, "upper_arm_near": 15, "upper_arm_far": 18, "forearm_near": 46,
                            "forearm_far": 50, "root": 4}, "root": [3, 32]},                               # crouch, weight over the feet
        {"t": 1.0, "pose": dict(start["pose"], root=0), "root": list(start["root"])}]                       # exactly the gk_ready start pose
    s = FS.action("gk_recover", 0.9, "goalkeeper", keys, FS.both_planted(0.82, 1.0),
                  [{"name": "get_up", "from": 0.0, "to": 0.55}, {"name": "rise", "from": 0.55, "to": 0.8}, {"name": "ready", "from": 0.8, "to": 1.0}],
                  [{"id": "recovery_complete", "t": 0.98, "payload": {"note": "presentation only: the goalkeeper is back in the ready pose"}}],
                  priority="P1", transition="goalkeeper_recovery",
                  solver={"lock_fps": 120, "ramp_s": 0.04, "airborne_body_ground": True, "version": 2, "edge_key_fit": True},
                  interrupt={"get_up": "on_force", "rise": "interruptible", "ready": "interruptible"})
    for c in s["contacts"]:
        c["anchor"] = "rest"
    s["supporting"] = "gk_dive -> gk_recover -> gk_ready (TD-33): starts at the exact gk_dive end pose, ends at the exact gk_ready start pose"
    s["v2_changes"] = ["new supporting clip (Module 08.1, TD-33)"]
    return [s]


def specs_v2() -> list:
    out = []
    for s in FS.specs():
        s = copy.deepcopy(s)
        if s["motion_id"] in CARRY_OVER:
            continue
        s["solver"] = dict(s.get("solver", {}), version=2)
        notes = ["solver v2 + authoring interpolation v2 (Module 08.1)"]
        if not s.get("loop"):
            s["solver"]["edge_key_fit"] = True
            notes.append("edge key fit: authored leg pose at every contact edge = stance solution (contact target preparation)")
        if s.get("loop") and s.get("motion_type") == "locomotion_cycle":
            s["solver"]["ramp_s"] = round(min(0.08, s["duration_seconds"] * 0.135), 4)
            notes.append(f"contact ramp {s['solver']['ramp_s']} s (bounded acquisition / release acceleration)")
        if s["motion_id"] in CHANGES:
            ch, why = CHANGES[s["motion_id"]]
            _apply(s, copy.deepcopy(ch))
            notes.append(why)
        s["v2_changes"] = notes
        out.append(s)
    return out + supporting_specs()


def build() -> dict:
    doc = {"schema": "huyen_thoai_fc.motion_specifications", "schema_version": 2, "rig_family_id": "base_body_v2",
           "angles": "anatomical degrees (positive = positive_anatomical_motion of skeleton_definition.joint_limits); 'root' = whole-body rotation",
           "times": "normalized 0..1", "generator": "tools/animation_authoring/football_specs_v2.py (on football_specs.py)",
           "baseline": "assets/animations/football/motion_specifications.json (Module 08, unchanged)",
           "carry_over": CARRY_OVER, "motions": specs_v2()}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(doc, indent=1) + "\n")
    return doc


if __name__ == "__main__":
    d = build()
    print(len(d["motions"]), "v2 motion specifications (+", len(d["carry_over"]), "carried over) ->", OUT.relative_to(ROOT))
