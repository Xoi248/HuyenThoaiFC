#!/usr/bin/env python3
"""Module 06 - writes tests/auto_weights/render_jobs.json: the exact list of poses / variants / visible parts that
tests/auto_weights/weighted_render.gd renders in Godot. Python decides WHAT to render (so crops and metrics use the
same poses as the CPU validation); Godot does all rendering."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from kinematics import Skeleton  # noqa: E402
from pose_library import Poses  # noqa: E402

ROOT = HERE.parents[2]
MD = ROOT / "assets/characters/base/metadata"
OUT = ROOT / "tests/auto_weights"

VIEW = {"size": [900, 1300], "origin_at": [450, 1250], "scale": 1.0}
SMALL = {"size": [380, 520], "origin_at": [190, 505], "scale": 0.42}
SEAM_PAIRS = {  # joint group -> parts rendered alone for the seam measurement (the two meshes that must stay joined)
    "hip_near": ["pelvis", "leg_near"], "hip_far": ["pelvis", "leg_far"], "knee_near": ["leg_near", "boot_near"], "knee_far": ["leg_far", "boot_far"],
    "elbow_near": ["arm_near"], "elbow_far": ["arm_far"], "shoulder_near": ["torso", "arm_near"], "shoulder_far": ["torso", "arm_far"],
    "waist": ["torso", "pelvis"], "neck": ["torso", "neck", "head"], "head": ["neck", "head"], "spine": ["torso", "pelvis"], "chest": ["torso", "pelvis", "neck"],
    "wrist_near": ["arm_near"], "wrist_far": ["arm_far"], "ankle_near": ["leg_near", "boot_near"], "ankle_far": ["leg_far", "boot_far"],
}
JOINT_LANDMARK_BONE = {  # where to centre crops: the joint = start of this bone
    "hip_near": "thigh_near", "hip_far": "thigh_far", "knee_near": "shin_near", "knee_far": "shin_far", "elbow_near": "forearm_near",
    "elbow_far": "forearm_far", "shoulder_near": "upper_arm_near", "shoulder_far": "upper_arm_far", "waist": "spine", "spine": "spine",
    "chest": "chest", "neck": "neck", "head": "head", "wrist_near": "hand_near", "wrist_far": "hand_far", "ankle_near": "foot_near", "ankle_far": "foot_far",
}
COMPARE_JOINTS = {
    "elbow": ["elbow_near", "elbow_far"], "knee": ["knee_near", "knee_far"], "hip": ["hip_near", "hip_far"],
    "shoulder": ["shoulder_near", "shoulder_far"], "torso": ["waist", "spine", "chest", "neck", "head"],
}


def joint_pos(sk: Skeleton, raw: dict, bone: str) -> list:
    g = sk.globals(raw)[bone]
    return [float(g[0, 2]), float(g[1, 2])]


def main() -> int:
    sk = Skeleton(MD / "skeleton_definition.json")
    P = Poses(sk)
    ps = json.loads((OUT / "pose_sets.json").read_text())
    val = json.loads((MD / "weights_python_validation.json").read_text())
    mdef = json.loads((MD / "mesh_definition_v1_1.json").read_text())
    JW = {"hip_near": ("leg_near", "hip_near"), "hip_far": ("leg_far", "hip_far"), "knee_near": ("leg_near", "knee_near"), "knee_far": ("leg_far", "knee_far"),
          "elbow_near": ("arm_near", "elbow_near"), "elbow_far": ("arm_far", "elbow_far"), "shoulder_near": ("arm_near", "shoulder_near"), "shoulder_far": ("arm_far", "shoulder_far"),
          "waist": ("pelvis", "waist"), "spine": ("torso", "abdomen"), "chest": ("torso", "chest"), "neck": ("neck", "neck_torso"), "head": ("neck", "head_neck"),
          "wrist_near": ("arm_near", "wrist_near"), "wrist_far": ("arm_far", "wrist_far"), "ankle_near": ("leg_near", "ankle_near"), "ankle_far": ("leg_far", "ankle_far")}
    jw = {k: [r["joint_width_px"] for r in mdef["meshes"][m]["joint_regions"] if r["joint_id"] == j][0] for k, (m, j) in JW.items()}
    def radius(jn):
        return round(0.6 * jw[jn], 1)
    jobs = []

    def add(name, group, variant, raw, parts=None, view="full", tint=None, extra=None):
        jobs.append({"name": name, "group": group, "variant": variant, "raw": {k: float(v) for k, v in raw.items()}, "parts": parts,
                     "view": view, "tint": tint, **(extra or {})})

    sweeps = ps["sweeps"]
    # comparisons + seams for every sweep pose of the compared joints
    for grp, jl in COMPARE_JOINTS.items():
        for jn in jl:
            for k, p in sweeps.items():
                if p["joint"] != jn:
                    continue
                cj = JOINT_LANDMARK_BONE[jn]
                extra = {"joint": jn, "class": p["class"], "anat_deg": p["anat_deg"], "joint_char": joint_pos(sk, p["raw"], cj), "seam_radius": radius(jn)}
                for v in ("temporary", "initial", "optimized"):
                    add(f"cmp__{k}__{v}", f"cmp_{grp}", v, p["raw"], extra=extra)
                for v in ("single", "temporary", "optimized"):
                    add(f"seam__{k}__{v}", f"seam_{grp}", v, p["raw"], SEAM_PAIRS[jn], extra=extra)
                if jn in ("hip_near",):
                    for t in ("rawn", "recon", "td21"):
                        add(f"tint__{k}__{t}", "tint_hip", "optimized", p["raw"], tint=t, extra=extra)
    # production poses
    for k, p in ps["production"].items():
        extra = {"class": p["class"], "anat_deg": p["anat_deg"]}
        for v in ("temporary", "initial", "optimized"):
            add(f"prod__{k}__{v}", "production", v, p["raw"], extra=extra)
        for jn in ("hip_near", "hip_far", "shoulder_near", "shoulder_far", "waist", "neck", "knee_near", "knee_far", "elbow_near", "elbow_far"):
            for v in ("temporary", "optimized"):
                add(f"pseam__{k}__{jn}__{v}", "production_seam", v, p["raw"], SEAM_PAIRS[jn],
                    extra={**extra, "joint": jn, "joint_char": joint_pos(sk, p["raw"], JOINT_LANDMARK_BONE[jn]), "seam_radius": radius(jn)})
        for t in ("rawn", "recon", "td21"):
            add(f"ptint__{k}__{t}", "tint_production", "optimized", p["raw"], tint=t, extra=extra)
    # holdout worst cases (by optimized min area ratio, then edge stretch)
    hm = val["metrics"]["module06_optimized"]["holdout"]
    worst = sorted(hm.items(), key=lambda kv: (kv[1]["total"]["min_area_ratio"], -kv[1]["total"]["edge_stretch_max"]))[:8]
    for k, m in worst:
        raw = ps["holdout"][k]["raw"]
        for v in ("temporary", "optimized"):
            add(f"hold__{k}__{v}", "holdout_worst", v, raw, extra={"class": ps["holdout"][k]["class"], "metric_min_area": m["total"]["min_area_ratio"]})
    # GPU vs CPU geometry (flat shader) at three poses
    for k in ("running_stride_a", "shooting_backswing", "celebration_pose"):
        add(f"geo__{k}", "geo", "optimized", ps["production"][k]["raw"], view="full", tint="geo")
    # motions (GIF frames)
    for mo in ("elbow_bend_near", "knee_bend_near", "hip_swing_near", "shoulder_swing", "spine_lean", "run", "shoot"):
        for i, raw in enumerate(ps["motions48"][mo]):
            for v in ("temporary", "optimized"):
                add(f"mot__{mo}__{i:02d}__{v}", "motion", v, raw, view="small", extra={"frame": i, "motion": mo})
    # TD-21 mask: hidden (not original-visible) dark outline pixels of leg_near_v3 (the old V2 cap outline)
    from PIL import Image
    B = ROOT / "assets/characters/base"
    tex = np.asarray(Image.open(B / "parts_completed_v3/leg_near_v3.png").convert("RGBA")).astype(int)
    ov = np.asarray(Image.open(B / "reconstruction_masks_v3/leg_near/original_visible_mask.png")) > 127
    lum = tex[..., :3] @ np.array([0.299, 0.587, 0.114])
    td21 = (~ov) & (tex[..., 3] > 0) & (lum < 90)
    td21[160:] = False                      # only the old V2 cap (V2 top = row 73 in V3, hip ~ row 52); lower hidden outlines are Module 02.1 data
    mdir = OUT / "masks"
    mdir.mkdir(parents=True, exist_ok=True)
    (mdir / ".gdignore").write_text("")
    Image.fromarray((td21 * 255).astype(np.uint8)).save(mdir / "leg_near_v3_td21_mask.png")
    print("td21 hidden dark-outline px", int(td21.sum()))
    doc = {"views": {"full": VIEW, "small": SMALL}, "variants": {
        "single": {"mode": "mesh_bound_single"}, "temporary": {"mode": "mesh_smoke_hip_coordinated"},
        "initial": {"mode": "mesh_bound_production", "weights": "res://assets/characters/base/metadata/skin_weights_initial_v1.json"},
        "optimized": {"mode": "mesh_bound_production", "weights": "res://assets/characters/base/metadata/skin_weights_definition_v1.json"}},
        "masks": {"recon": "res://assets/characters/base/reconstruction_masks_v3/leg_near/hip_extension_mask.png",
                  "td21": "res://tests/auto_weights/masks/leg_near_v3_td21_mask.png", "texture": "res://assets/characters/base/parts_completed_v3/leg_near_v3.png"},
        "w21_poses": {k: ps["production"][k]["raw"] for k in ps["production"]} | {k: ps["holdout"][k]["raw"] for k in list(ps["holdout"])[:30]},
        "jobs": jobs}
    (OUT / "render_jobs.json").write_text(json.dumps(doc))
    from collections import Counter
    print(len(jobs), Counter(j["group"] for j in jobs))
    return 0


if __name__ == "__main__":
    sys.exit(main())
