"""Module 05.1 — TEMPORARY hip-coordinated smoke weights (test group B). NOT production weights (Module 06).

ONE spatial field w_thigh(p) (character space, rest pose) is used for BOTH pelvis and leg_near, so a point shared by
the shorts and the hidden thigh moves identically (no seam between the two meshes):
  s   = (p - hip_near) . axis(hip->knee),  lat = distance toward the crotch side of that axis
  w_a = smoothstep(-ra, +ra, s),  ra = 0.75 x hip width            (axial blend across the anatomical hip)
  f   = 1 - smoothstep(0, 1.6 x lat(crotch), lat)                  (crotch / far leg stay with the pelvis)
  g   = smoothstep(0.5 ra, 1.5 ra, s)                                    (far below the hip the lateral falloff is off)
  w_thigh = w_a * (g + (1 - g) * f)
leg_near additionally splits its thigh share with shin_near by the existing knee blend.
A first version (pelvis tag-based near_shorts_leg weights, +-0.5 width) tore the crotch (10 inverted triangles,
edge stretch 9.5 at 60 deg) and was replaced by this continuous field; g/f ranges chosen by a CPU sweep over
+-30/45/60 deg (fewest inverted triangles in leg_near + pelvis; see module05_1 report).
Augments metadata/mesh_smoke_test_weights_v1_1.json with a "hip_coordinated" section (other sections untouched)."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from smoke_weights import smoothstep, TWO_BONE


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", type=Path, default=Path("assets/characters/base"))
    ap.add_argument("--mesh", default="mesh_definition_v1_1.json")
    ap.add_argument("--smoke-in", default="mesh_smoke_test_weights_v1_1.json")
    ap.add_argument("--smoke-out", default="mesh_smoke_test_weights_v1_1.json")
    a = ap.parse_args()
    md = a.base / "metadata"
    assert a.smoke_out not in ("mesh_smoke_test_weights.json",), "never overwrite the accepted Module 05 smoke weights"
    mdef = json.loads((md / a.mesh).read_text())["meshes"]
    lms = json.loads((md / "anatomical_landmarks.json").read_text())["landmarks"]
    smoke = json.loads((md / a.smoke_in).read_text())
    sp = md / a.smoke_out
    hip = np.array(lms["hip_near"]["character"], float)
    knee = np.array(lms["knee_near"]["character"], float)
    ank = np.array(lms["ankle_near"]["character"], float)
    d = (knee - hip) / np.linalg.norm(knee - hip)
    # hip width: the v1.1 leg_near hip region (109 px). The same constant is used for the v1 comparison run, whose
    # leg_near does not reach the hip (its hip region is outside the texture), so both runs share one weight field.
    rh = 0.75 * 109.0
    nrm = np.array([-d[1], d[0]])
    crotch = np.array(lms["crotch"]["character"], float)
    side = -np.sign((crotch - hip) @ nrm)
    lc = abs((crotch - hip) @ nrm)

    def field(P: np.ndarray) -> np.ndarray:
        s_ = (P - hip) @ d
        lat = -side * ((P - hip) @ nrm)          # >0 toward the crotch
        g = smoothstep(0.5 * rh, 1.5 * rh, s_)
        f = 1 - smoothstep(0.0, 1.6 * lc, lat)
        return smoothstep(-rh, rh, s_) * (g + (1 - g) * f)
    out = {}
    # leg_near
    V = np.array(mdef["leg_near"]["vertices_character_local"], float)
    wt = field(V)
    kreg = [r for r in mdef["leg_near"]["joint_regions"] if r["landmark_id"] == "knee_near"][0]
    rk = 0.5 * kreg["joint_width_px"]
    dk = (ank - hip) / np.linalg.norm(ank - hip)
    wk = smoothstep(-rk, rk, (V - knee) @ dk)
    w = {"pelvis": 1 - wt, "thigh_near": wt * (1 - wk), "shin_near": wt * wk}
    out["leg_near"] = {"joint": "hip_near", "blend_half_width_px": rh, "crotch_lateral_px": lc, "bones": {b: x.tolist() for b, x in w.items()}}
    # pelvis
    P = np.array(mdef["pelvis"]["vertices_character_local"], float)
    wtp = field(P)
    near = wtp > 1e-6
    out["pelvis"] = {"joint": "hip_near", "blend_half_width_px": rh, "crotch_lateral_px": lc, "influenced_vertex_count": int(near.sum()),
                     "bones": {"pelvis": (1 - wtp).tolist(), "thigh_near": wtp.tolist()}}
    for pid, e in out.items():
        s = sum(np.array(v) for v in e["bones"].values())
        assert np.allclose(s, 1, atol=1e-6), pid
    smoke["hip_coordinated"] = out
    smoke["hip_coordinated_mesh_definition"] = a.mesh
    smoke["WARNING_05_1"] = "hip_coordinated = TEMPORARY Module 05.1 test group B weights (pelvis/leg_near around hip_near). NOT production weights."
    sp.write_text(json.dumps(smoke, indent=1))
    print({p: {b: [round(float(min(v)), 3), round(float(max(v)), 3)] for b, v in e["bones"].items()} for p, e in out.items()}, "rh", rh, "near pelvis verts", int(near.sum()))


if __name__ == "__main__":
    main()
