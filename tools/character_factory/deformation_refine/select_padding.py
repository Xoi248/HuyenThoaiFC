#!/usr/bin/env python3
"""Module 06.1B - automatic choice of the inner crease padding from REAL Godot renders.
Candidates (mesh_definition_v1_2_p{N}.json, each skinned with the unchanged Module 06 weight method) are rendered next to
the Module 06 baseline on every sweep + combo job, measured by deformation_audit.py and scored:
  disqualified : Python mesh tests not 78/78 (e.g. alpha pixels cut), any production inversion, hip visible gap worse than Module 06
  score        : sum over PRODUCTION elbow / knee / neck jobs of max(0, visible deformation gap px)   (lower = better)
  tie-break    : vertex count
Writes tests/deformation_refine/results/padding_selection.json and promotes the winner to mesh_definition_v1_2.json."""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools/character_factory/auto_weights"))
from jobs_06_1 import META, measure_jobs, write  # noqa: E402
from kinematics import Skeleton  # noqa: E402

MD = ROOT / "assets/characters/base/metadata"
RES = ROOT / "tests/deformation_refine/results"
import os
GODOT = os.environ.get("GODOT_BIN", "/opt/godot/Godot_v4.7.2-stable_linux.x86_64")
FOCUS = ("elbow_near", "elbow_far", "knee_near", "knee_far", "neck", "head")


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def cand_variant(p):
    return {"cdef": META + "character_definition_v3.json", "mdef": META + f"mesh_definition_v1_2_p{p}.json",
            "weights": META + f"skin_weights_definition_v1_2_p{p}_method_v1.json", "smoke": META + f"mesh_smoke_test_weights_v1_2_p{p}.json",
            "mode": "mesh_bound_production"}


def main() -> int:
    godot = sys.argv[1] if len(sys.argv) > 1 else GODOT
    prof = json.loads((HERE / "deformation_profile.json").read_text())["adaptive_padding"]
    cands = []
    for p in prof["candidates_inner_pad_px"]:
        mp = MD / f"mesh_definition_v1_2_p{p}.json"
        val = json.loads((MD / f"mesh_python_validation_v1_2_p{p}.json").read_text())
        fails = [f"{t['id']}/{t['part']}" for t in val["tests"] if t["status"] != "PASS"]
        m = json.loads(mp.read_text())
        cands.append({"pad": p, "python_tests": f"{len(val['tests']) - len(fails)}/{len(val['tests'])}", "python_fails": fails,
                      "vertices": m["totals"]["vertex_count"], "triangles": m["totals"]["triangle_count"],
                      "weights_exist": (MD / f"skin_weights_definition_v1_2_p{p}_method_v1.json").exists()})
    ok = [c for c in cands if not c["python_fails"] and c["weights_exist"]]
    sk = Skeleton(MD / "skeleton_definition.json")
    names = ["m06"] + [f"p{c['pad']}_w1" for c in ok]
    extra = {f"p{c['pad']}_w1": cand_variant(c["pad"]) for c in ok}
    jobs = measure_jobs(sk, names, tint=True)
    jp = ROOT / "tests/deformation_refine/jobs/padding_jobs.json"
    write(jp, ["m06"], jobs, extra_variants=extra)
    rdir = RES / "padding_render"
    r = subprocess.run((["xvfb-run", "-a", "-s", "-screen 0 1920x1400x24"] if (os.name != "nt" and not os.environ.get("DISPLAY") and __import__("shutil").which("xvfb-run")) else []) + [godot, "--audio-driver", "Dummy", "--path", str(ROOT), "--rendering-driver", "opengl3",
                        "-s", "res://tests/deformation_refine/refine_render.gd", "--", f"--jobs=res://{jp.relative_to(ROOT)}", f"--out=res://{rdir.relative_to(ROOT)}/"],
                       capture_output=True, text=True, timeout=3000)
    (RES / "godot_padding_render.log").write_text(r.stdout + r.stderr)
    if r.returncode != 0:
        print(r.stdout[-2000:], r.stderr[-2000:])
        return r.returncode
    subprocess.run([sys.executable, str(HERE / "deformation_audit.py"), "--jobs", str(jp), "--render", str(rdir), "--out", str(RES / "padding_audit")], check=True)
    audit = json.loads((RES / "padding_audit/audit.json").read_text())["jobs"]
    table = {}
    for v in names:
        rows = [m for m in audit.values() if m["variant"] == v]
        prod = [m for m in rows if m["class"] == "PRODUCTION"]
        table[v] = {"score_focus_visible_deformation_gap_px": int(sum(max(0, m.get("visible_deformation_gap_px", 0)) for m in prod if m["joint"] in FOCUS)),
                    "focus_m06_excess_px": int(sum(max(0, m.get("m06_excess_px", 0)) for m in prod if m["joint"] in FOCUS)),
                    "production_inverted": int(sum(m["cpu"]["inverted"] for m in prod)), "stress_inverted": int(sum(m["cpu"]["inverted"] for m in rows if m["class"] == "STRESS")),
                    "hip_visible_deformation_gap_px": int(sum(max(0, m.get("visible_deformation_gap_px", 0)) for m in prod if m["joint"].startswith("hip"))),
                    "recon_visible_max": max([m.get("recon_visible_px", 0) for m in rows] or [0]),
                    "all_joints_visible_deformation_gap_px": int(sum(max(0, m.get("visible_deformation_gap_px", 0)) for m in prod))}
    base = table["m06"]
    for c in cands:
        v = f"p{c['pad']}_w1"
        if c["python_fails"]:
            c["status"] = "DISQUALIFIED: mesh tests " + ", ".join(c["python_fails"]) + " (alpha pixels not covered)"
            continue
        t = table[v]
        c.update(t)
        if t["production_inverted"] > 0:
            c["status"] = "DISQUALIFIED: production inversions"
        elif t["hip_visible_deformation_gap_px"] > base["hip_visible_deformation_gap_px"] + 5 or t["recon_visible_max"] > base["recon_visible_max"]:
            c["status"] = "DISQUALIFIED: hip regression"
        else:
            c["status"] = "OK"
    good = [c for c in cands if c.get("status") == "OK"]
    best = min(good, key=lambda c: (c["score_focus_visible_deformation_gap_px"], c["vertices"])) if good else None
    out = {"candidates": cands, "module06_baseline": base, "chosen_inner_pad_px": best["pad"] if best else None,
           "rule": "lowest focus score (elbow/knee/neck visible deformation gap, production) among non-disqualified; tie-break vertex count"}
    (RES / "padding_selection.json").write_text(json.dumps(out, indent=1))
    print(json.dumps({c["pad"]: (c.get("status"), c.get("score_focus_visible_deformation_gap_px"), c.get("vertices")) for c in cands}), "baseline", base)
    if best is None:
        return 2
    # promote: regenerate as mesh_definition_v1_2.json (byte-identical to the candidate, see mesh_v1_2.py)
    subprocess.run([sys.executable, str(HERE / "mesh_v1_2.py"), "--pad", str(best["pad"]), "--suffix", "_v1_2"], check=True, cwd=ROOT)
    same = sha(MD / "mesh_definition_v1_2.json") == sha(MD / f"mesh_definition_v1_2_p{best['pad']}.json")
    out["promoted"] = {"file": "mesh_definition_v1_2.json", "byte_identical_to_candidate": same, "sha256": sha(MD / "mesh_definition_v1_2.json")}
    (RES / "padding_selection.json").write_text(json.dumps(out, indent=1))
    print("promoted, identical to candidate:", same)
    return 0


if __name__ == "__main__":
    sys.exit(main())
