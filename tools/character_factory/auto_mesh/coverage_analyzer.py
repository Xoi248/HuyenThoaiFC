"""Anatomical joint coverage (Module 05, spec 21). Source space, official V2 textures (read-only).

For each joint: is the anatomical joint inside the CHILD texture's alpha? how far away is the child texture? how much
parent/child overlap exists within the joint radius? If the child texture does not reach the joint, the missing
strip (from the joint - radius to the child's first pixel along the bone axis, child width) is estimated: that is a
TEXTURE COVERAGE issue (C), never solved by stretching the mesh. Topology (A) is judged from the mesh rows."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

JOINTS = [  # id, landmark, parent part, child part, axis from -> to (landmarks)
    ("head_neck", "head_pivot", "head", "neck", "neck_base", "head_centre"),   # rigid head turns about its own lower edge: the NECK must reach the pivot
    ("neck_torso", "neck_base", "torso", "neck", "spine_base", "neck_base"),
    ("shoulder_near", "shoulder_near", "torso", "arm_near", "shoulder_near", "elbow_near"),
    ("shoulder_far", "shoulder_far", "torso", "arm_far", "shoulder_far", "elbow_far"),
    ("waist", "spine_base", "pelvis", "torso", "pelvis_centre", "spine_base"),
    ("hip_near", "hip_near", "pelvis", "leg_near", "hip_near", "knee_near"),
    ("hip_far", "hip_far", "pelvis", "leg_far", "hip_far", "knee_far"),
    ("ankle_near", "ankle_near", "leg_near", "boot_near", "knee_near", "ankle_near"),
    ("ankle_far", "ankle_far", "leg_far", "boot_far", "knee_far", "ankle_far"),
]


def canvas_alpha(base: Path, part: dict, size) -> np.ndarray:
    a = np.asarray(Image.open(base / part["texture_path"].split("assets/characters/base/", 1)[1]).convert("RGBA"))[..., 3]
    out = np.zeros((size[1], size[0]), np.uint8)
    x, y = int(part["source_offset"][0]), int(part["source_offset"][1])
    out[y:y + a.shape[0], x:x + a.shape[1]] = a
    return out > 0


def run(base: Path, meshes: dict, out_png: Path, cdef_name: str = "character_definition.json") -> dict:
    cdef = json.loads((base / "metadata" / cdef_name).read_text())
    lms = json.loads((base / "metadata/anatomical_landmarks.json").read_text())["landmarks"]
    size = tuple(cdef["source_image_size"])
    parts = {p["id"]: p for p in cdef["parts"]}
    A = {pid: canvas_alpha(base, p, size) for pid, p in parts.items()}
    rigid = {}
    cov_p = base / "debug/auto_skeleton/joint_coverage_analysis.json"
    if cov_p.is_file():
        rigid = json.loads(cov_p.read_text())["joints"]
    yy, xx = np.mgrid[0:size[1], 0:size[0]]
    report = {"method": __doc__.strip(), "joints": {}}
    src = Image.open(base / "source/base_idle_34.png").convert("RGBA")
    arr = np.asarray(src).astype(float)
    arr[..., 3] *= 0.45
    bg = Image.new("RGBA", src.size, (245, 245, 245, 255))
    bg.alpha_composite(Image.fromarray(arr.astype(np.uint8)))
    im = bg.convert("RGB")
    dr = ImageDraw.Draw(im, "RGBA")
    for jid, lid, parent, child, af, at in JOINTS:
        j = np.array(lms[lid]["source"], float)
        d = np.array(lms[at]["source"], float) - np.array(lms[af]["source"], float)
        d /= np.linalg.norm(d)
        n = np.array([-d[1], d[0]])
        ca, pa = A[child], A[parent]
        # child width across the bone at the closest in-texture point along the axis
        def inside(m, p):
            return 0 <= int(p[1]) < size[1] and 0 <= int(p[0]) < size[0] and m[int(p[1]), int(p[0])]
        dist_child = 0.0
        probe = j.copy()
        if not inside(ca, j):
            for t in np.arange(0.5, 300, 0.5):
                hit = None
                for s in (1, -1):
                    if inside(ca, j + s * t * d):
                        hit = j + s * t * d
                        break
                if hit is not None:
                    probe, dist_child = hit, t
                    break
        steps = np.arange(-200, 200.5, 0.5)
        line = probe[None] + steps[:, None] * n[None]
        on = np.array([inside(ca, p) for p in line])
        width = float(on.sum() * 0.5)
        R = 0.5 * width
        disk = (xx + 0.5 - j[0]) ** 2 + (yy + 0.5 - j[1]) ** 2 <= R ** 2
        overlap = int((disk & ca & pa).sum())
        child_in_disk = int((disk & ca).sum())
        union_in_disk = int((disk & (ca | pa)).sum())
        mesh = meshes.get(child) or meshes.get(parent)
        rows = 0
        if mesh:
            rows = len({t for t in mesh["vertex_tags"] if t.startswith(jid + ":row")})
        deficit = None
        cls = []
        if dist_child > 3.0:
            need_len = dist_child + R * 0.5
            deficit = {"distance_joint_to_child_texture_px": round(dist_child, 1), "missing_strip_length_px": round(need_len, 1),
                       "child_width_px": round(width, 1), "estimated_missing_area_px": int(need_len * width),
                       "region_needed_source": [(probe - n * width / 2).tolist(), (probe + n * width / 2).tolist(),
                                                (j - d * R * 0.5 + n * width / 2).tolist(), (j - d * R * 0.5 - n * width / 2).tolist()],
                       "proposal": f"extend the hidden part of {child} (inside {parent}) toward the anatomical joint as a NEW versioned "
                                   f"reconstruction (keep V2 baseline), or let {parent}'s mesh cover the seam with {child}'s bone influence (Module 06)"}
            cls.append("C_texture_coverage")
        if child_in_disk < 0.35 * max(union_in_disk, 1) and dist_child <= 3.0:
            cls.append("C_partial_texture_coverage")
        if mesh and rows == 0 and jid not in ("head_neck", "ankle_near", "ankle_far"):
            cls.append("A_topology_no_joint_rows")
        st = "OK" if not cls else ("TEXTURE_COVERAGE_DEFICIT" if any(c.startswith("C") for c in cls) else "TOPOLOGY")
        report["joints"][jid] = {
            "anatomical_joint_source": j.tolist(), "parent_part": parent, "child_part": child,
            "joint_inside_child_alpha": dist_child == 0.0, "joint_inside_parent_alpha": bool(inside(pa, j)),
            "child_width_px": round(width, 1), "joint_radius_px": round(R, 1), "parent_child_overlap_px_in_radius": overlap,
            "child_coverage_in_radius": round(child_in_disk / max(union_in_disk, 1), 3), "mesh_joint_rows": rows,
            "rigid_sweep_module04": {k: rigid.get(lid if lid in rigid else jid, {}).get(k, {}).get("max_gap_px") for k in ("anatomical", "test_pivot")} if rigid else None,
            "issue_classes": cls, "status": st, "deficit": deficit,
        }
        col = (40, 170, 60, 255) if st == "OK" else (230, 30, 30, 255)
        dr.ellipse([j[0] - R, j[1] - R, j[0] + R, j[1] + R], outline=col, width=3)
        dr.ellipse([j[0] - 5, j[1] - 5, j[0] + 5, j[1] + 5], fill=col)
        if deficit:
            dr.polygon([tuple(p) for p in deficit["region_needed_source"]], fill=(255, 0, 0, 90), outline=(200, 0, 0, 255))
        dr.text((j[0] + R * 0.7 + 4, j[1] - 8), f"{jid}: {st}" + (f" ({deficit['estimated_missing_area_px']} px missing)" if deficit else ""), fill=(0, 0, 0, 255))
    dr.text((10, 10), "Anatomical joint coverage (Module 05): green = child texture reaches the joint, red = texture coverage deficit (red area = missing texture estimate)", fill=(0, 0, 0, 255))
    im.crop((150, 0, 1104, 1254)).save(out_png)
    return report
