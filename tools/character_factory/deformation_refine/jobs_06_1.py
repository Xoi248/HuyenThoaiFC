#!/usr/bin/env python3
"""Module 06.1 - render job lists for tests/deformation_refine/refine_render.gd.
Joint-centred views use the SAME joints, sweep angles, visible parts and ROI radius (0.6 x joint width from
mesh_definition_v1_1) as the Module 06 seam measurement, so Module 06 numbers can be reproduced (06.1A) and compared."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "tools/character_factory/auto_weights"))
from kinematics import Skeleton  # noqa: E402
from pose_library import PRODUCTION_POSES, Poses  # noqa: E402

MD = ROOT / "assets/characters/base/metadata"
META = "res://assets/characters/base/metadata/"

JOINTS = {  # joint -> (bone whose start is the joint, parts measured, view size, (mesh, joint_id) for the width)
    "elbow_near": ("forearm_near", ["arm_near"], 260, ("arm_near", "elbow_near")),
    "elbow_far": ("forearm_far", ["arm_far"], 260, ("arm_far", "elbow_far")),
    "knee_near": ("shin_near", ["leg_near", "boot_near"], 300, ("leg_near", "knee_near")),
    "knee_far": ("shin_far", ["leg_far", "boot_far"], 300, ("leg_far", "knee_far")),
    "hip_near": ("thigh_near", ["pelvis", "leg_near"], 320, ("leg_near", "hip_near")),
    "hip_far": ("thigh_far", ["pelvis", "leg_far"], 320, ("leg_far", "hip_far")),
    "shoulder_near": ("upper_arm_near", ["torso", "arm_near"], 300, ("arm_near", "shoulder_near")),
    "shoulder_far": ("upper_arm_far", ["torso", "arm_far"], 300, ("arm_far", "shoulder_far")),
    "neck": ("neck", ["torso", "neck", "head"], 260, ("neck", "neck_torso")),
    "head": ("head", ["neck", "head"], 260, ("neck", "head_neck")),
    "waist": ("spine", ["torso", "pelvis"], 340, ("pelvis", "waist")),
    "spine": ("spine", ["torso", "pelvis"], 340, ("torso", "abdomen")),
    "chest": ("chest", ["torso", "pelvis", "neck"], 340, ("torso", "chest")),
    "wrist_near": ("hand_near", ["arm_near"], 220, ("arm_near", "wrist_near")),
    "wrist_far": ("hand_far", ["arm_far"], 220, ("arm_far", "wrist_far")),
    "ankle_near": ("foot_near", ["leg_near", "boot_near"], 240, ("leg_near", "ankle_near")),
    "ankle_far": ("foot_far", ["leg_far", "boot_far"], 240, ("leg_far", "ankle_far")),
}
COMBOS = {  # anatomical degrees; measured at the listed joints
    "head_neck_spine_back": ({"head": -15, "neck": -10, "spine": 10}, ["neck", "head"]),
    "head_neck_spine_fwd": ({"head": 15, "neck": 10, "spine": -10}, ["neck", "head"]),
    "neck_shoulder_swing": ({"neck": -10, "upper_arm_near": 30, "upper_arm_far": -30}, ["neck", "shoulder_near", "shoulder_far"]),
    "shoulder_elbow_near": ({"upper_arm_near": 30, "forearm_near": 90}, ["shoulder_near", "elbow_near"]),
    "shoulder_elbow_far": ({"upper_arm_far": 30, "forearm_far": 90}, ["shoulder_far", "elbow_far"]),
    "shoulder_elbow_far_back": ({"upper_arm_far": -30, "forearm_far": 75}, ["shoulder_far", "elbow_far"]),
    "shoulder_spine_fwd": ({"upper_arm_near": 30, "spine": 15}, ["shoulder_near", "waist"]),
    "shoulder_spine_back": ({"upper_arm_far": -30, "spine": -15}, ["shoulder_far", "waist"]),
    "spine_waist_a": ({"spine": 15, "pelvis": -15}, ["waist"]),
    "spine_waist_b": ({"spine": -15, "pelvis": 15}, ["waist"]),
    "spine_hip_near": ({"spine": 15, "thigh_near": 30}, ["waist", "hip_near"]),
    "spine_hip_far": ({"spine": -10, "thigh_far": -30}, ["waist", "hip_far"]),
    "hip_knee_ankle_near": ({"thigh_near": 30, "shin_near": 100, "foot_near": 20}, ["hip_near", "knee_near", "ankle_near"]),
    "hip_knee_ankle_far": ({"thigh_far": -30, "shin_far": 90, "foot_far": -20}, ["hip_far", "knee_far", "ankle_far"]),
}


def widths() -> dict:
    mdef = json.loads((MD / "mesh_definition_v1_1.json").read_text())
    out = {}
    for jn, (_, _, _, (m, j)) in JOINTS.items():
        out[jn] = [r["joint_width_px"] for r in mdef["meshes"][m]["joint_regions"] if r["joint_id"] == j][0]
    return out


def joint_char(sk: Skeleton, raw: dict, jn: str) -> list:
    g = sk.globals(raw)[JOINTS[jn][0]]
    return [float(g[0, 2]), float(g[1, 2])]


def measure_jobs(sk, variants: list, joints: list | None = None, with_combos: bool = True, tint: bool = True) -> list:
    P = Poses(sk)
    W = widths()
    jobs = []
    for k, p in P.sweeps().items():
        jn = p["joint"]
        if jn not in JOINTS or (joints and jn not in joints):
            continue
        ang = list(p["anat_deg"].values())[0]
        for v in variants:
            passes = ["tex", "geo", "full"] + (["rawn", "recon", "td21"] if tint and jn == "hip_near" else [])
            jobs.append({"name": f"sw__{jn}@{ang:+d}__{v}", "group": "sweep", "joint": jn, "angle": ang, "class": p["class"], "variant": v,
                         "raw": {b: float(r) for b, r in p["raw"].items()}, "parts": JOINTS[jn][1], "size": [JOINTS[jn][2]] * 2, "scale": 1.0,
                         "center_char": joint_char(sk, p["raw"], jn), "roi_radius": round(0.6 * W[jn], 1), "passes": passes})
    if with_combos:
        for cn, (anat, mj) in COMBOS.items():
            raw = sk.anat(anat)
            cls = P.classify(raw)
            for jn in mj:
                if joints and jn not in joints:
                    continue
                for v in variants:
                    jobs.append({"name": f"co__{cn}__{jn}__{v}", "group": "combo", "combo": cn, "joint": jn, "class": cls, "variant": v,
                                 "anat_deg": anat, "raw": {b: float(r) for b, r in raw.items()}, "parts": JOINTS[jn][1], "size": [JOINTS[jn][2]] * 2,
                                 "scale": 1.0, "center_char": joint_char(sk, raw, jn), "roi_radius": round(0.6 * W[jn], 1), "passes": ["tex", "geo", "full"]})
    # rest references for the combo joints = the sweep @0 of that joint (same parts / view size)
    return jobs


JOINT_BONE_DRIVERS = {"elbow_near": ["forearm_near"], "elbow_far": ["forearm_far"], "knee_near": ["shin_near"], "knee_far": ["shin_far"],
                      "neck": ["neck"], "head": ["head"], "shoulder_near": ["upper_arm_near", "shoulder_near"], "shoulder_far": ["upper_arm_far", "shoulder_far"],
                      "hip_near": ["thigh_near", "pelvis"], "hip_far": ["thigh_far", "pelvis"], "waist": ["spine", "pelvis"]}


def pose_jobs(sk, variants: list, poses: dict, group_tag: str, joints: list, min_rad: float = 0.05) -> list:
    """Module 06.1 holdout / production / near-limit / stress poses measured at the joints they actually move
    (a joint is measured when one of its driving bones rotates by >= min_rad). Same format as combo jobs (rest ref = sweep @0)."""
    W = widths()
    jobs = []
    for pn, p in poses.items():
        raw = {b: float(r) for b, r in p["raw"].items()}
        for jn in joints:
            if max((abs(raw.get(b, 0.0)) for b in JOINT_BONE_DRIVERS[jn]), default=0.0) < min_rad:
                continue
            for v in variants:
                jobs.append({"name": f"{group_tag}__{pn}__{jn}__{v}", "group": "combo", "combo": f"{group_tag}:{pn}", "joint": jn, "class": p["class"],
                             "variant": v, "raw": raw, "parts": JOINTS[jn][1], "size": [JOINTS[jn][2]] * 2, "scale": 1.0,
                             "center_char": joint_char(sk, raw, jn), "roi_radius": round(0.6 * W[jn], 1), "passes": ["tex", "geo", "full"]})
    return jobs


def body_jobs(sk, variants, poses: dict, group: str, scale=0.5, size=(460, 660)) -> list:
    jobs = []
    for k, raw in poses.items():
        for v in variants:
            jobs.append({"name": f"{group}__{k}__{v}", "group": group, "pose": k, "variant": v, "raw": {b: float(r) for b, r in raw.items()},
                         "parts": None, "size": list(size), "scale": scale, "center_char": [0.0, -470.0], "passes": ["tex"]})
    return jobs


def variant_defs(names: list) -> dict:
    lib = {
        "m06": {"cdef": META + "character_definition_v3.json", "mdef": META + "mesh_definition_v1_1.json", "weights": META + "skin_weights_definition_v1.json", "mode": "mesh_bound_production"},
        "m05_1_temp": {"cdef": META + "character_definition_v3.json", "mdef": META + "mesh_definition_v1_1.json", "weights": "", "mode": "mesh_smoke_hip_coordinated"},
        "v12_w1": {"cdef": META + "character_definition_v3.json", "mdef": META + "mesh_definition_v1_2.json", "weights": META + "skin_weights_definition_v1_2_method_v1.json", "mode": "mesh_bound_production"},
        "v12_w2": {"cdef": META + "character_definition_v3.json", "mdef": META + "mesh_definition_v1_2.json", "weights": META + "skin_weights_definition_v2.json", "mode": "mesh_bound_production"},
    }
    return {n: lib[n] for n in names}


def masks() -> dict:
    return {"recon": "res://assets/characters/base/reconstruction_masks_v3/leg_near/hip_extension_mask.png",
            "td21": "res://tests/auto_weights/masks/leg_near_v3_td21_mask.png", "texture": "res://assets/characters/base/parts_completed_v3/leg_near_v3.png"}


def write(path: Path, variants: list, jobs: list, crowd: list | None = None, extra_variants: dict | None = None) -> None:
    vd = variant_defs(variants)
    vd.update(extra_variants or {})
    doc = {"variants": vd, "masks": masks(), "jobs": jobs, "crowd": crowd or []}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc))


if __name__ == "__main__":
    sk = Skeleton(MD / "skeleton_definition.json")
    out = ROOT / "tests/deformation_refine/jobs/audit_jobs.json"
    jobs = measure_jobs(sk, ["m06"])
    jobs.append({"name": "rest__m06", "type": "rest1254", "variant": "m06"})
    write(out, ["m06"], jobs)
    print(len(jobs), "jobs")
