#!/usr/bin/env python3
"""Module 08.1 kick regression (spec 17): the Module 07 kick_probe, the Module 08 kick_probe_v2 (solver v1) and the 08.1 candidate
kick_probe_v3 = the SAME spec (same keys, same contact intervals, same phase, same lock targets) through solver v2. One measurement method
for all three: contacts.measure (boot-outline contact points, world slide with the clip's virtual speed) - never mixed with ankle metrics.
Writes assets/animations/football_v2/regression/kick_probe_v3.json and tests/animation/results/football_v2/kick_regression.json
(key module08_kick_probe_v2 = the candidate under test, so the historical F09 condition applies unchanged; the Module 08 result is kept
under module08_baseline_kick_probe_v2)."""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import anim_core as A  # noqa: E402
import contacts as C  # noqa: E402
import kick_regression_08 as K8  # noqa: E402
import motion as M  # noqa: E402
import audit_081 as AU  # noqa: E402


def entry(clip, spec, rig):
    d = spec["duration_seconds"]
    dsec = [dict(c, **{"from": c["from"] * d, "to": c["to"] * d}) for c in spec["contacts"]]
    g = C.measure(clip, rig, 4, 0.0, dsec)
    v = A.validate(clip, rig, 4)
    rows = AU.contact_audit(rig, {"k": clip}, {})
    return {"max_penetration_px": g["max_penetration_px"], "support_far": g["sides"]["far"], "solver": clip["metadata"].get("solver", {}),
            "validation": v["status"], "contact_boundaries_f11_fail": [(r["edge"], r["side"], r["f11_snap_px"], r["f11_threshold_px"]) for r in rows if r["f11_fail"]]}


def main():
    rig = A.Rig()
    spec = K8.spec_from_m07()
    old = A.load(ROOT / "assets/animations/probes/kick_probe.json")
    m08 = A.load(ROOT / "assets/animations/football/regression/kick_probe_v2.json")
    s3 = copy.deepcopy(spec)
    s3["motion_id"] = "kick_probe_v3"
    s3["display_name"] = "kick probe v3 (Module 08.1 solver v2, Module 07 keys, same contacts)"
    s3["solver"] = dict(s3["solver"], version=2)
    c3 = M.generate_clip(s3, rig)
    out = ROOT / "assets/animations/football_v2/regression"
    out.mkdir(parents=True, exist_ok=True)
    (out / "kick_probe_v3.spec.json").write_text(json.dumps(s3, indent=1) + "\n")
    A.save(c3, out / "kick_probe_v3.json")
    rep = {"method": __doc__, "module07_kick_probe": entry(old, spec, rig), "module08_baseline_kick_probe_v2": entry(m08, spec, rig),
           "module08_kick_probe_v2": entry(c3, spec, rig), "candidate_is": "kick_probe_v3 (stored under the historical key module08_kick_probe_v2 for F09)"}
    n = rep["module08_kick_probe_v2"]
    rep["summary"] = rep["result"] = {k: {"penetration_px": rep[k]["max_penetration_px"], "support_lock_error_px": rep[k]["support_far"]["foot_lock_error_px"],
                          "world_slide_px": rep[k]["support_far"]["foot_slide_world_px"], "unreachable": rep[k]["solver"].get("status", {}).get("UNREACHABLE", 0),
                          "limit_reached": rep[k]["solver"].get("status", {}).get("LIMIT_REACHED", 0), "f11_f12_failing_boundaries": len(rep[k]["contact_boundaries_f11_fail"])}
                      for k in ("module07_kick_probe", "module08_baseline_kick_probe_v2", "module08_kick_probe_v2")}
    o = ROOT / "tests/animation/results/football_v2/kick_regression.json"
    o.parent.mkdir(parents=True, exist_ok=True)
    o.write_text(json.dumps(rep, indent=1) + "\n")
    print(json.dumps(rep["summary"], indent=1))


if __name__ == "__main__":
    main()
