#!/usr/bin/env python3
"""Module 08.3 - Sprint LOCAL geometry refinement (spec s36).

Localization (tests/animation/sprint_geometry_083.gd, Godot skinning): the only triangle below the production quality threshold 0.03 is
leg_far #221 (back of the far knee, vertices 108 / 14 / 13 weighted ~50 % thigh_far / 50 % shin_far, mixed-alpha texture: 54 UV px,
mean alpha 34, 6 dark outline px) between t = 0.454 and 0.508 s, where shin_far reaches its production soft limit (100 deg) in the
recovery swing (heel to buttock). The ratio is steep in the knee angle (100 deg: 0.019, 97 deg: 0.046).

Change: ONLY the shin_far rotation keys whose value exceeds V0 are remapped by a smooth saturation
    v' = V0 + (C - V0) * tanh((v - V0) / (C - V0))        (v > V0; identity below V0, C1 at V0, monotone)
so the peak knee flexion of the swing goes from 100.0 to ~97.3 deg. Key times, every other bone, contacts, events and duration are
unchanged; the same function is applied on both sides of the loop seam (values at t = 0 and t = duration stay equal), so the seam
continuity is preserved. The far leg is in its swing phase in the whole affected interval (no contact interval touched).

  python3 sprint_refine_083.py            -> assets/animations/football_v3_3/locomotion/sprint.json (version 4) + refinement report
"""
from __future__ import annotations

import hashlib
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import anim_core as A  # noqa: E402

SRC = ROOT / "assets/animations/football_v3/locomotion/sprint.json"
DST = ROOT / "assets/animations/football_v3_3/locomotion/sprint.json"
REPORT = ROOT / "review/module08_3/sprint_local_refinement.json"
BONE = "shin_far"
V0, C = 94.0, 97.6


def remap(v: float) -> float:
    if v <= V0:
        return v
    return V0 + (C - V0) * math.tanh((v - V0) / (C - V0))


def main() -> int:
    clip = json.loads(SRC.read_text())
    keys = clip["tracks"][BONE]["rotation_delta_degrees"]
    changed = []
    for k in keys:
        nv = remap(float(k["value"]))
        if abs(nv - float(k["value"])) > 1e-9:
            changed.append({"time_seconds": k["time_seconds"], "before_deg": round(float(k["value"]), 4), "after_deg": round(nv, 4)})
            k["value"] = nv
    md = clip.setdefault("metadata", {})
    md["local_refinement_083"] = {"bone": BONE, "function": f"v' = {V0} + ({C} - {V0}) * tanh((v - {V0}) / ({C} - {V0})) for v > {V0}",
                                  "keys_changed": len(changed), "reason": "leg_far triangle 221 area ratio 0.019 < production quality threshold 0.03",
                                  "source_clip": str(SRC.relative_to(ROOT)), "source_sha256": hashlib.sha256(SRC.read_bytes()).hexdigest()}
    DST.parent.mkdir(parents=True, exist_ok=True)
    A.save(clip, DST)
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps({"source": str(SRC.relative_to(ROOT)), "output": str(DST.relative_to(ROOT)),
                                  "output_sha256": hashlib.sha256(DST.read_bytes()).hexdigest(), "bone": BONE, "V0": V0, "C": C,
                                  "keys_total": len(keys), "keys_changed": changed,
                                  "interval_changed_s": [[min(c["time_seconds"] for c in changed if c["time_seconds"] < 0.26),
                                                          max(c["time_seconds"] for c in changed if c["time_seconds"] < 0.26)],
                                                         [min(c["time_seconds"] for c in changed if c["time_seconds"] > 0.26),
                                                          max(c["time_seconds"] for c in changed if c["time_seconds"] > 0.26)]],
                                  "max_change_deg": round(max(c["before_deg"] - c["after_deg"] for c in changed), 4)}, indent=1))
    print(len(changed), "keys changed, peak", max(c["after_deg"] for c in changed))
    return 0


if __name__ == "__main__":
    sys.exit(main())
