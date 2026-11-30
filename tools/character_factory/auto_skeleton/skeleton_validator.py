"""Python-side (data level) validation of the generated skeleton definition. Godot runtime tests are separate."""
from __future__ import annotations

import math

import numpy as np

import transform_calculator as tc


def _m(t: dict) -> np.ndarray:
    return np.array([[t["x"][0], t["y"][0], t["origin"][0]], [t["x"][1], t["y"][1], t["origin"][1]], [0, 0, 1.0]])


def validate(skel: dict, masks: dict) -> list[dict]:
    res = []

    def rec(tid, name, ok, details):
        res.append({"id": tid, "name": name, "status": "PASS" if ok else "FAIL", "details": details})

    bones = skel["bones"]
    ids = [b["id"] for b in bones]
    rec("PY-S01", "definition fields", all(k in skel for k in ("schema_version", "skeleton_id", "bones", "anatomical_landmarks",
                                                               "joint_limits", "character_origin", "bone_axis_convention")), {})
    rec("PY-S02", "unique bone ids", len(ids) == len(set(ids)), {"count": len(ids)})
    parents_ok = all(b["parent_id"] is None or b["parent_id"] in ids for b in bones) and sum(b["parent_id"] is None for b in bones) == 1
    rec("PY-S03", "valid parents (single root)", parents_ok, {})
    byid = {b["id"]: b for b in bones}
    cyc = []
    for b in bones:
        seen, cur = set(), b["id"]
        while cur is not None:
            if cur in seen:
                cyc.append(b["id"])
                break
            seen.add(cur)
            cur = byid[cur]["parent_id"]
    rec("PY-S04", "no cycles", not cyc, {"cycles": cyc})
    # local/global consistency
    err = 0.0
    for b in bones:
        g = _m(b["global_rest_transform"])
        l = _m(b["rest_transform"])
        pg = np.eye(3) if b["parent_id"] is None else _m(byid[b["parent_id"]]["global_rest_transform"])
        err = max(err, float(np.abs(pg @ l - g).max()))
    rec("PY-S08", "parent_global * local == global", err < 1e-9, {"max_abs_err": err})
    finite = all(np.isfinite(np.array(b["character_start"] + b["character_end"] + [b["length"], b["local_rotation_rad"]])).all() for b in bones)
    lens = {b["id"]: b["length"] for b in bones}
    rec("PY-S11", "bone lengths finite and > 4 px; uniform unit scale", finite and min(lens.values()) > 4.0 and
        all(abs(s - 1) < 1e-9 for b in bones for s in b["local_scale"]), {"min": min(lens.items(), key=lambda kv: kv[1])})
    # orientation: end = start + length * (cos, sin)
    oe = max(float(np.linalg.norm(np.array(b["character_start"]) + b["length"] * np.array([math.cos(b["global_rest_angle_rad"]), math.sin(b["global_rest_angle_rad"])]) - np.array(b["character_end"]))) for b in bones)
    rec("PY-S10", "bone +X axis points start->end", oe < 1e-6, {"max_err_px": oe})
    # anatomy sanity
    L = skel["anatomical_landmarks"]

    def P(k):
        return np.array(L[k]["source"])
    pel = masks["pelvis"]
    checks = {}
    for side in ("near", "far"):
        h = P(f"hip_{side}")
        checks[f"hip_{side}_inside_pelvis_texture_region"] = bool(pel[int(h[1]), int(h[0])])
        checks[f"hip_{side}_above_shorts_hem"] = bool(h[1] < L["crotch"]["source"][1])
        checks[f"knee_{side}_between_hip_and_ankle"] = bool(P(f"hip_{side}")[1] < P(f"knee_{side}")[1] < P(f"ankle_{side}")[1])
        checks[f"elbow_{side}_between_shoulder_and_wrist"] = bool(
            np.linalg.norm(P(f"elbow_{side}") - P(f"shoulder_{side}")) > 20 and np.linalg.norm(P(f"elbow_{side}") - P(f"wrist_{side}")) > 20)
        checks[f"ankle_{side}_above_sole"] = bool(P(f"ankle_{side}")[1] < P(f"ball_of_foot_{side}")[1] + 1)
    checks["hips_distinct"] = bool(np.linalg.norm(P("hip_near") - P("hip_far")) > 30)
    checks["head_pivot_below_head_centre"] = bool(P("head_pivot")[1] > P("head_centre")[1] + 100)
    checks["pelvis_centre_between_waist_and_crotch"] = bool(P("spine_base")[1] < P("pelvis_centre")[1] < P("crotch")[1])
    rec("PY-S09", "anatomical landmark consistency", all(checks.values()), checks)
    return res
