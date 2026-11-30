#!/usr/bin/env python3
"""Joint coverage check (Module 04, spec 8.7/21): rotate the CHILD texture rigidly about a pivot and count pixels that
were opaque in the rest composite, lie within R px of the joint, and become transparent (= a gap the texture cannot
cover). Both pivots are scored on the SAME region: pixels within BAND px of the Module 01 parent/child boundary
polyline (joint_boundaries.json), so the comparison is fair. Run for the Module 04 anatomical joint and the Module 02.1 test pivot. Indicative only: Module 05 mesh
skinning will deform instead of rotating rigidly. Python composite of the official V2 textures (no Godot needed)."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

JOINTS = {  # landmark -> (test pivot joint id, child part, extra parts moving with it)
    "head_pivot": ("head_neck", "head", []),
    "hip_near": ("pelvis_leg_near", "leg_near", ["boot_near"]),
    "hip_far": ("pelvis_leg_far", "leg_far", ["boot_far"]),
    "shoulder_near": ("shoulder_near_torso", "arm_near", []),
    "shoulder_far": ("shoulder_far_torso", "arm_far", []),
    "ankle_near": ("leg_near_boot_near", "boot_near", []),
    "ankle_far": ("leg_far_boot_far", "boot_far", []),
}
ANGLES = [-30, -15, 15, 30]   # head uses the same sweep (its soft limit is +-15, +-30 is a stress value)
BAND = 60


def full_canvas(base: Path, part: dict, size) -> Image.Image:
    tex = Image.open(base / part["texture_path"].split("assets/characters/base/")[-1]).convert("RGBA")
    c = Image.new("RGBA", size, (0, 0, 0, 0))
    c.paste(tex, (int(part["source_offset"][0]), int(part["source_offset"][1])))
    return c


def composite(layers) -> np.ndarray:
    out = Image.new("RGBA", layers[0].size, (0, 0, 0, 0))
    for l in layers:
        out.alpha_composite(l)
    return np.asarray(out)[..., 3]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", type=Path, default=Path("assets/characters/base"))
    ap.add_argument("--character-definition", default="character_definition.json")
    ap.add_argument("--out", default="debug/auto_skeleton/joint_coverage_analysis.json")
    ap.add_argument("--only", nargs="*", default=None)
    a = ap.parse_args()
    base = a.base
    cdef = json.loads((base / "metadata" / a.character_definition).read_text())
    lms = json.loads((base / "metadata/anatomical_landmarks.json").read_text())["landmarks"]
    size = tuple(cdef["source_image_size"])
    parts = sorted(cdef["parts"], key=lambda p: p["z_index"])
    canv = {p["id"]: full_canvas(base, p, size) for p in parts}
    rest = composite([canv[p["id"]] for p in parts])
    tp = {j["id"]: j["test_pivot_source"] for j in cdef["joint_hints"]}
    from scipy import ndimage
    jb = {j["name"]: j for j in json.loads((base / "metadata/joint_boundaries.json").read_text())["joints"]}
    report = {"method": __doc__.strip(), "band_px": BAND, "angles_deg": ANGLES, "joints": {}}
    report["character_definition"] = a.character_definition
    for lid, (jid, child, extra) in JOINTS.items():
        if a.only and lid not in a.only:
            continue
        moving = [child] + extra
        res = {}
        line = np.zeros(rest.shape, bool)
        for x, y in jb[jid]["boundary_polyline"]:
            line[int(y), int(x)] = True
        near = ndimage.distance_transform_edt(~line) <= BAND
        res["region_px"] = int((near & (rest >= 128)).sum())
        for label, piv in (("anatomical", lms[lid]["source"]), ("test_pivot", tp[jid])):
            gaps = {}
            for ang in ANGLES:
                layers = []
                for p in parts:
                    im = canv[p["id"]]
                    if p["id"] in moving:
                        im = im.rotate(-ang, resample=Image.BILINEAR, center=(piv[0], piv[1]))   # PIL: +ang = CCW on screen
                    layers.append(im)
                al = composite(layers)
                gaps[str(ang)] = int(((rest >= 128) & (al < 128) & near).sum())
            res[label] = {"pivot": [float(piv[0]), float(piv[1])], "gap_px": gaps, "max_gap_px": max(gaps.values())}
        res["distance_px"] = float(np.hypot(res["anatomical"]["pivot"][0] - res["test_pivot"]["pivot"][0],
                                            res["anatomical"]["pivot"][1] - res["test_pivot"]["pivot"][1]))
        res["anatomical_minus_test_max_gap"] = res["anatomical"]["max_gap_px"] - res["test_pivot"]["max_gap_px"]
        report["joints"][lid] = res
        print(f"{lid:14s} anatomical max gap {res['anatomical']['max_gap_px']:5d} | test pivot {res['test_pivot']['max_gap_px']:5d} | d={res['distance_px']:.1f}px")
    out = base / a.out
    out.write_text(json.dumps(report, indent=2))
    print("wrote", out)


if __name__ == "__main__":
    main()
