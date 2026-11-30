"""Build skeleton_definition.json, anatomical_landmarks.json, anatomical_profile.json, part_bone_mapping.json and
joint_limits.json from the detected landmarks (Module 04)."""
from __future__ import annotations

import hashlib
import math
from pathlib import Path

import numpy as np

import transform_calculator as tc

SCHEMA = "1.0.0"

# id, parent, start landmark, end landmark, role, deform, related parts
BONES = [
    ("root", None, "ground_origin", "pelvis_centre", "root_control", False, []),
    ("pelvis", "root", "pelvis_centre", "spine_base", "pelvis", True, ["pelvis", "torso"]),
    ("spine", "pelvis", "spine_base", "chest_centre", "spine", True, ["torso", "pelvis"]),
    ("chest", "spine", "chest_centre", "neck_base", "chest", True, ["torso"]),
    ("neck", "chest", "neck_base", "head_pivot", "neck", True, ["neck"]),
    ("head", "neck", "head_pivot", "head_centre", "head", True, ["head"]),
    ("shoulder_near", "chest", "clavicle_root", "shoulder_near", "shoulder_control (clavicle)", True, ["torso", "arm_near"]),
    ("upper_arm_near", "shoulder_near", "shoulder_near", "elbow_near", "upper_arm", True, ["arm_near"]),
    ("forearm_near", "upper_arm_near", "elbow_near", "wrist_near", "forearm", True, ["arm_near"]),
    ("hand_near", "forearm_near", "wrist_near", "hand_near_end", "hand", True, ["arm_near"]),
    ("shoulder_far", "chest", "clavicle_root", "shoulder_far", "shoulder_control (clavicle)", True, ["torso", "arm_far"]),
    ("upper_arm_far", "shoulder_far", "shoulder_far", "elbow_far", "upper_arm", True, ["arm_far"]),
    ("forearm_far", "upper_arm_far", "elbow_far", "wrist_far", "forearm", True, ["arm_far"]),
    ("hand_far", "forearm_far", "wrist_far", "hand_far_end", "hand", True, ["arm_far"]),
    ("thigh_near", "pelvis", "hip_near", "knee_near", "thigh", True, ["pelvis", "leg_near"]),
    ("shin_near", "thigh_near", "knee_near", "ankle_near", "shin", True, ["leg_near"]),
    ("foot_near", "shin_near", "ankle_near", "ball_of_foot_near", "foot", True, ["boot_near"]),
    ("toe_near", "foot_near", "ball_of_foot_near", "toe_near_end", "toe", True, ["boot_near"]),
    ("thigh_far", "pelvis", "hip_far", "knee_far", "thigh", True, ["pelvis", "leg_far"]),
    ("shin_far", "thigh_far", "knee_far", "ankle_far", "shin", True, ["leg_far"]),
    ("foot_far", "shin_far", "ankle_far", "ball_of_foot_far", "foot", True, ["boot_far"]),
    ("toe_far", "foot_far", "ball_of_foot_far", "toe_far_end", "toe", True, ["boot_far"]),
]

# rigid attachment for Module 04 (one bone per texture) + candidate influences for Module 05 (no weights)
RIGID = {"head": "head", "neck": "neck", "torso": "chest", "arm_near": "upper_arm_near", "arm_far": "upper_arm_far",
         "pelvis": "pelvis", "leg_near": "thigh_near", "leg_far": "thigh_far", "boot_near": "foot_near", "boot_far": "foot_far"}
CANDIDATES = {
    "head": ["head"], "neck": ["neck", "chest", "head"],
    "torso": ["pelvis", "spine", "chest", "shoulder_near", "shoulder_far", "upper_arm_near", "upper_arm_far"],
    "arm_near": ["shoulder_near", "upper_arm_near", "forearm_near", "hand_near"],
    "arm_far": ["shoulder_far", "upper_arm_far", "forearm_far", "hand_far"],
    "pelvis": ["pelvis", "spine", "thigh_near", "thigh_far"],
    "leg_near": ["thigh_near", "shin_near", "foot_near"], "leg_far": ["thigh_far", "shin_far", "foot_far"],
    "boot_near": ["foot_near", "toe_near"], "boot_far": ["foot_far", "toe_far"],
}
FUTURE_ONLY = {("boot_near", "toe_near"), ("boot_far", "toe_far")}

# extra landmarks -> bone they ride on (for get_joint_world_position)
EXTRA_ATTACH = {"heel_near": "foot_near", "heel_far": "foot_far", "sole_contact_near": "foot_near", "sole_contact_far": "foot_far",
                "crotch": "pelvis", "head_top": "head", "abdomen": "spine", "sleeve_cuff_near": "upper_arm_near",
                "sleeve_cuff_far": "upper_arm_far", "ground_origin": "root"}

# limits (degrees, relative to rest). kind: symmetric (+-soft) or flex (0..soft in the anatomical flex direction)
LIMITS = {
    "root": None, "pelvis": ("sym", 20, 30, "pelvis tilt"),
    "spine": ("sym", 15, 25, "spine bend"), "chest": ("sym", 20, 30, "chest tilt"),
    "neck": ("sym", 10, 15, "neck tilt"), "head": ("sym", 15, 25, "head tilt"),
    "shoulder_near": ("sym", 15, 20, "shoulder control"), "shoulder_far": ("sym", 15, 20, "shoulder control"),
    "upper_arm_near": ("sym", 30, 45, "upper arm swing"), "upper_arm_far": ("sym", 30, 45, "upper arm swing"),
    "forearm_near": ("flex", 90, 120, "elbow flexion"), "forearm_far": ("flex", 90, 120, "elbow flexion"),
    "hand_near": ("sym", 20, 30, "wrist"), "hand_far": ("sym", 20, 30, "wrist"),
    "thigh_near": ("sym", 30, 60, "hip swing"), "thigh_far": ("sym", 30, 60, "hip swing"),
    "shin_near": ("flex", 100, 130, "knee flexion"), "shin_far": ("flex", 100, 130, "knee flexion"),
    "foot_near": ("sym", 20, 30, "ankle"), "foot_far": ("sym", 20, 30, "ankle"),
    "toe_near": ("sym", 15, 25, "toe"), "toe_far": ("sym", 15, 25, "toe"),
}
# what a POSITIVE anatomical motion means, as a screen-space displacement of the bone end (facing +X, +Y down)
FLEX_SCORE = {
    "forearm": lambda d: d[0] - d[1],      # elbow flexion: hand forward (+X) and up (-Y)
    "shin": lambda d: -d[0] - d[1],        # knee flexion: foot backward (-X) and up
    "thigh": lambda d: d[0] - d[1],        # hip flexion (thigh lift): knee forward and up
    "upper_arm": lambda d: d[0] - d[1],    # arm raise forward
    "foot": lambda d: -d[1],               # dorsiflexion: toe up
    "toe": lambda d: -d[1],
    "spine": lambda d: d[0], "chest": lambda d: d[0], "neck": lambda d: d[0], "head": lambda d: d[0], "pelvis": lambda d: d[0],
    "hand": lambda d: -d[1], "shoulder_control (clavicle)": lambda d: -d[1],
}
FLEX_TEXT = {"forearm": "elbow flexion (hand forward/up)", "shin": "knee flexion (foot backward/up)",
             "thigh": "thigh lift / hip flexion (knee forward/up)", "upper_arm": "arm raise forward",
             "foot": "dorsiflexion (toes up)", "toe": "toe up", "spine": "lean forward", "chest": "lean forward",
             "neck": "nod forward", "head": "tilt forward (toward facing direction)", "pelvis": "tilt forward",
             "hand": "wrist up", "shoulder_control (clavicle)": "shrug up"}


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def build(lms: dict, cdef: dict, cdef_path: Path, cfg: dict, meas: dict, res_cdef: str) -> dict:
    origin = np.array(cdef["character_origin"]["source"], float)
    P = {k: np.array(v["character"], float) for k, v in lms.items()}
    gl, bones = {}, []
    for bid, parent, s, e, role, deform, parts in BONES:
        start, end = P[s], P[e]
        d = end - start
        length = float(np.linalg.norm(d))
        ang = math.atan2(d[1], d[0])
        g = tc.make(ang, start)
        gl[bid] = g
        local = g if parent is None else tc.inverse(gl[parent]) @ g
        bones.append({
            "id": bid, "parent_id": parent, "role": role, "start_landmark_id": s, "end_landmark_id": e,
            "source_start": lms[s]["source"], "source_end": lms[e]["source"],
            "character_start": start.tolist(), "character_end": end.tolist(),
            "local_position": tc.origin_of(local), "local_rotation_rad": tc.angle_of(local), "local_scale": tc.scale_of(local),
            "rest_transform": tc.to_godot(local), "global_rest_transform": tc.to_godot(g),
            "global_rest_angle_rad": ang, "length": length,
            "confidence": round(min(lms[s]["confidence"], lms[e]["confidence"]), 2),
            "detection_method": f"start = {s} ({lms[s]['visibility']}), end = {e} ({lms[e]['visibility']})",
            "is_deform_bone": deform, "related_parts": parts,
            "expected_children": [b[0] for b in BONES if b[1] == bid],
        })
    # landmark -> bone attachment for get_joint_world_position
    starts = {b["start_landmark_id"]: b["id"] for b in reversed(bones)}
    ends = {b["end_landmark_id"]: b["id"] for b in bones}
    for lid, v in lms.items():
        bone = EXTRA_ATTACH.get(lid) or starts.get(lid) or ends.get(lid)
        v["attached_bone"] = bone
        v["bone_local"] = tc.apply(tc.inverse(gl[bone]), P[lid]).tolist() if bone else None

    # joint limits with flex sign measured on the rest geometry
    limits = {}
    for b in bones:
        lim = LIMITS.get(b["id"])
        if lim is None:
            limits[b["id"]] = {"type": "unlimited", "note": "root carries translation/placement only"}
            continue
        kind, soft, stress, label = lim
        g = gl[b["id"]]
        end0 = tc.apply(g, [b["length"], 0])
        rotated = gl[b["id"]] @ tc.make(math.radians(5), [0, 0])
        d = tc.apply(rotated, [b["length"], 0]) - end0
        score = FLEX_SCORE[b["role"]](d)
        sign = 1 if score > 0 else -1
        if kind == "sym":
            soft_rng, stress_rng = [-soft, soft], [-stress, stress]
        else:
            ext = 5
            soft_rng = sorted([sign * soft, -sign * ext])
            stress_rng = sorted([sign * stress, -sign * ext])
        limits[b["id"]] = {"type": kind, "label": label, "soft_deg": soft_rng, "stress_deg": stress_rng,
                           "positive_anatomical_motion": FLEX_TEXT[b["role"]],
                           "anatomical_motion_sign": sign,
                           "meaning": f"rotation delta {'+' if sign > 0 else '-'}x deg = {FLEX_TEXT[b['role']]} for this bone in the 3/4 right-facing view"}
    limits_doc = {"schema_version": SCHEMA, "units": "degrees, delta relative to rest pose (Bone2D local rotation)",
                  "soft_limits": "preview/editor clamp (optional API clamp_to_soft_limits); NOT applied automatically at runtime",
                  "stress_limits": "upper bound used by stress tests only; hard limits will be decided with the Animation Library",
                  "rotation_sign": "Godot 2D: +Y down, positive rotation = clockwise on screen",
                  "bones": limits}

    mapping = {"schema_version": SCHEMA, "note": "candidate influences for Module 05; NOT vertex weights. rigid_bone = Module 04 temporary attachment",
               "parts": {p: {"rigid_bone": RIGID[p], "candidate_influences": [
                   {"bone": b, "status": "future_optional" if (p, b) in FUTURE_ONLY else "candidate"} for b in CANDIDATES[p]]}
                   for p in RIGID}}

    tp = {j["id"]: j for j in cdef["joint_hints"]}
    tp_map = {"head_pivot": "head_neck", "shoulder_near": "shoulder_near_torso", "shoulder_far": "shoulder_far_torso",
              "hip_near": "pelvis_leg_near", "hip_far": "pelvis_leg_far", "ankle_near": "leg_near_boot_near", "ankle_far": "leg_far_boot_far"}
    comparisons = []
    for lid, jid in tp_map.items():
        t = np.array(tp[jid]["test_pivot_source"], float)
        a = np.array(lms[lid]["source"], float)
        comparisons.append({"landmark": lid, "test_pivot_joint": jid, "anatomical_source": a.tolist(), "test_pivot_source": t.tolist(),
                            "delta_source": (a - t).tolist(), "distance_px": float(np.linalg.norm(a - t))})
        lms[lid]["test_pivot_difference"] = {"joint": jid, "distance_px": float(np.linalg.norm(a - t)), "delta": (a - t).tolist()}

    conf = [v["confidence"] for v in lms.values()]
    summary = {"landmarks": len(lms), "visible": sum(v["visibility"] == "visible" for v in lms.values()),
               "inferred": sum(v["visibility"] == "inferred" for v in lms.values()),
               "high": sum(c >= 0.8 for c in conf), "medium": sum(0.55 <= c < 0.8 for c in conf), "low": sum(c < 0.55 for c in conf),
               "lowest": sorted(((v["confidence"], k) for k, v in lms.items()))[:6]}
    attachments = [{"part_id": p, "bone_id": b, "mode": "rigid_bind",
                    "bind": "bind_offset = bone_rest_global^-1 * sprite_rest_global (computed at runtime from the built nodes)"} for p, b in RIGID.items()]
    skel = {
        "schema_version": SCHEMA, "skeleton_id": "base_body_v2_skeleton", "body_base_id": cdef["body_base_id"],
        "character_id": cdef["character_id"],
        "character_definition_path": res_cdef, "character_definition_hash": sha256(cdef_path),
        "source_image_size": cdef["source_image_size"], "character_origin": cdef["character_origin"]["source"],
        "coordinate_system": {"bones_in": "character_local (= source - character_origin), +X right, +Y down",
                              "skeleton2d_transform": "identity inside VisualRoot"},
        "bone_axis_convention": {"axis": "+X from start joint to end joint", "bone_angle": 0.0, "length": "explicit (autocalculate off)",
                                 "scale": [1, 1], "note": "Node2D rotation carries the bone direction; Bone2D.bone_angle stays 0 so nothing is rotated twice"},
        "rest_pose_id": "idle_34_rest", "bone_count": len(bones), "bones": bones,
        "anatomical_landmarks": {k: {kk: v[kk] for kk in ("source", "character", "attached_bone", "bone_local", "confidence", "visibility")}
                                 for k, v in lms.items()},
        "attachments": attachments, "joint_limits": limits_doc, "test_pivot_comparison": comparisons,
        "confidence_summary": summary, "technical_debt": [],
    }
    profile = {"schema_version": SCHEMA, "profile_id": cfg["profile_id"], "body_base_id": cdef["body_base_id"],
               "config": cfg, "measurements": meas,
               "note": "Visible clothing/skin landmarks are measured; hidden joints use the ratios in config between those measurements."}
    return {"skeleton": skel, "limits": limits_doc, "mapping": mapping, "profile": profile, "global": gl}
