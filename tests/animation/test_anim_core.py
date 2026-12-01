#!/usr/bin/env python3
"""Module 07 - Python-side tests (CLI / AI workflow + cross-language parity). Writes tests/animation/results/python_tests.json.
  P01 CLI create from a spec (no GUI) -> canonical clip, VALIDATED      P02 CLI exit codes (valid 0 / invalid 1 / missing file 2)
  P03 negative cases: Python validator codes == Godot validator codes    P04 Python evaluator == Godot evaluator (all probes, every frame)
  P05 deterministic canonical JSON (dumps(load(dumps(x))) == dumps(x))   P06 IK (Python) reachable / unreachable / lengths
  P07 helpers: retime / reverse / resample / offset / duplicate / blend  E42 batch processing through the CLI (all probes)
  P08 profile + poses consistent with the accepted rig signature"""
from __future__ import annotations

import copy
import json
import math
import random
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/animation_authoring"))
import anim_core as A  # noqa: E402

RES = ROOT / "tests/animation/results"
TOOL = [sys.executable, str(ROOT / "tools/animation_authoring/animation_tool.py")]
results = []


def rec(tid, name, ok, detail=None):
    st = ok if isinstance(ok, str) else ("PASS" if ok else "FAIL")
    results.append({"id": tid, "name": name, "status": st, "detail": detail})
    print(f"[{tid}] {st} {name}")


def run(args):
    p = subprocess.run(TOOL + args, capture_output=True, text=True, cwd=ROOT)
    last = [ln for ln in p.stdout.splitlines() if ln.startswith("{")]
    return p.returncode, (json.loads(last[-1]) if last else {}), p.stderr[-500:]


def main() -> int:
    RES.mkdir(parents=True, exist_ok=True)
    rig = A.Rig()
    # P01 create from spec
    spec = {"animation_id": "cli_wave_test", "duration_seconds": 1.0, "loop": True, "units": "anatomical", "interpolation": "smooth",
            "cycles": [{"bone": "upper_arm_near", "center": 10, "amplitude": 20}, {"bone": "forearm_near", "center": 45, "amplitude": 30, "phase_deg": 90}],
            "events": [{"event_id": "animation_peak", "time_seconds": 0.25}]}
    sp = RES / "cli_wave_test.spec.json"
    sp.write_text(json.dumps(spec))
    out = RES / "cli_wave_test.json"
    code, res, _ = run(["create", "--spec", str(sp), "--out", str(out)])
    c = A.load(out)
    rec("P01", "CLI create: JSON spec -> canonical clip with no GUI (python validation %s)" % res.get("python_validation"),
        code == 0 and res.get("python_validation") == "VALIDATED" and c["tracks"]["forearm_near"]["rotation_delta_degrees"][0]["value"] == round(-45 - 30 * math.sin(math.pi / 2), 6),
        res)
    # P02 exit codes
    bad = copy.deepcopy(c)
    bad["tracks"]["nope"] = {"rotation_delta_degrees": [{"time_seconds": 0, "value": 1}]}
    bp = RES / "cli_bad.json"
    A.save(bad, bp)
    c_ok, r_ok, _ = run(["validate", "--clip", str(out), "--out", str(RES / "cli_wave_test.validation.json")])
    c_bad, r_bad, _ = run(["validate", "--clip", str(bp), "--fast"])
    c_miss, r_miss, _ = run(["validate", "--clip", str(RES / "does_not_exist.json"), "--fast"])
    rec("P02", "CLI exit codes: valid clip 0 (Python + Godot validation), invalid clip 1, missing file 2",
        (c_ok, c_bad, c_miss) == (0, 1, 2), {"valid": [c_ok, r_ok.get("status")], "invalid": [c_bad, r_bad.get("errors")], "missing": [c_miss, r_miss]})
    # P03 negative cases parity (same mutations as the Godot suite)
    g = json.loads((RES / "godot_animation_tests.json").read_text()) if (RES / "godot_animation_tests.json").exists() else {}
    gneg = g.get("extra", {}).get("negative_tests", {})
    base = A.new_clip("neg", 1.0, 30, False, rig=rig)
    muts = {
        "E_UNKNOWN_BONE": lambda d: d["tracks"].update({"not_a_bone": {"rotation_delta_degrees": [{"time_seconds": 0.0, "value": 1.0}]}}),
        "E_TRACK_TYPE": lambda d: d["tracks"].update({"spine": {"rotation_euler": [{"time_seconds": 0.0, "value": 1.0}]}}),
        "E_NONFINITE": lambda d: d["tracks"].update({"spine": {"rotation_delta_degrees": [{"time_seconds": 0.0, "value": float("inf")}]}}),
        "E_NONFINITE#nan": lambda d: d["tracks"].update({"spine": {"rotation_delta_degrees": [{"time_seconds": float("nan"), "value": 1.0}]}}),
        "E_NONFINITE#string": lambda d: d["tracks"].update({"spine": {"rotation_delta_degrees": [{"time_seconds": 0.0, "value": "nan"}]}}),
        "E_NEG_TIME": lambda d: d["tracks"].update({"spine": {"rotation_delta_degrees": [{"time_seconds": -0.1, "value": 1.0}]}}),
        "E_TIME_OUT_OF_RANGE": lambda d: d["tracks"].update({"spine": {"rotation_delta_degrees": [{"time_seconds": 1.5, "value": 1.0}]}}),
        "E_DUPLICATE_KEY": lambda d: d["tracks"].update({"spine": {"rotation_delta_degrees": [{"time_seconds": 0.5, "value": 1.0}, {"time_seconds": 0.5, "value": 2.0}]}}),
        "E_BAD_INTERP": lambda d: d["tracks"].update({"spine": {"rotation_delta_degrees": [{"time_seconds": 0.0, "value": 1.0, "interpolation": "bezier"}]}}),
        "E_EVENT": lambda d: d.update({"events": [{"time_seconds": 0.2}]}),
        "E_EVENT_TIME": lambda d: d.update({"events": [{"event_id": "x", "time_seconds": 3.0}]}),
        "E_EVENT_DUPLICATE": lambda d: d.update({"events": [{"event_id": "x", "time_seconds": 0.2}, {"event_id": "x", "time_seconds": 0.2}]}),
        "E_EVENT_BONE": lambda d: d.update({"events": [{"event_id": "x", "time_seconds": 0.2, "bone_id": "nope"}]}),
        "E_EVENT_LOOP_END": lambda d: d.update({"loop_mode": "loop", "events": [{"event_id": "x", "time_seconds": 1.0}]}),
        "E_TRANSLATION_NOT_ALLOWED": lambda d: d["tracks"].update({"thigh_near": {"position_delta_px": [{"time_seconds": 0.0, "value": [5.0, 0.0]}]}}),
        "E_TRANSLATION_RANGE": lambda d: d["tracks"].update({"root": {"position_delta_px": [{"time_seconds": 0.0, "value": [500.0, 0.0]}]}}),
        "E_SCALE_NOT_ALLOWED": lambda d: d["tracks"].update({"forearm_near": {"scale": [{"time_seconds": 0.0, "value": [1.5, 1.5]}]}}),
        "E_SCHEMA_VERSION": lambda d: d.update({"schema_version": 2}),
        "E_RIG_FAMILY": lambda d: d.update({"rig_family_id": "other_rig"}),
        "E_DURATION": lambda d: d.update({"duration_seconds": 0.0}),
        "E_FPS": lambda d: d.update({"authoring_fps": 25}),
        "E_LOOP_MODE": lambda d: d.update({"loop_mode": "pingpong"}),
        "E_ROOT_MODE": lambda d: d.update({"root_motion_mode": "root_motion"}),
        "E_LIMIT_INVALID": lambda d: d["tracks"].update({"forearm_near": {"rotation_delta_degrees": [{"time_seconds": 0.0, "value": -150.0}]}}),
        "E_APPROVED_WITHOUT_RECORD": lambda d: d.update({"quality_status": "APPROVED"}),
        "E_MISSING_FIELD": lambda d: d.pop("tracks"),
        "E_LOOP_DISCONTINUITY": lambda d: d.update({"loop_mode": "loop", "tracks": {"spine": {"rotation_delta_degrees": [{"time_seconds": 0.0, "value": 0.0}, {"time_seconds": 1.0, "value": 10.0}]}}}),
        "E_ROOT_DRIFT": lambda d: d.update({"loop_mode": "loop", "tracks": {"root": {"position_delta_px": [{"time_seconds": 0.0, "value": [0.0, 0.0]}, {"time_seconds": 1.0, "value": [10.0, 0.0]}]}}}),
    }
    par, all_det, same = {}, True, True
    for code, m in muts.items():
        d = copy.deepcopy(base)
        m(d)
        r = A.validate(d, rig)
        codes = [e["code"] for e in r["errors"]]
        det = r["status"] == "REJECTED" and code.split("#")[0] in codes
        gc = gneg.get(code, {}).get("codes")
        par[code] = {"python": codes, "godot": gc, "detected": det}
        all_det = all_det and det
        same = same and gc is not None and sorted(set(codes)) == sorted(set(gc))
    rec("P03", f"negative tests: {len(muts)} mutations rejected by the Python validator with the same codes as the Godot validator", all_det and same, par)
    # P04 + P05 evaluator parity / determinism through the CLI evaluate (Godot runtime)
    ev = {}
    ok4 = True
    for p in sorted((ROOT / "assets/animations/probes").glob("*.json")):
        code, r, _ = run(["evaluate", "--clip", str(p), "--out", str(RES / f"{p.stem}.evaluate.json")])
        ev[p.stem] = r
        ok4 = ok4 and code == 0 and r.get("python_vs_godot_deg", 1) < 1e-4 and r.get("runtime_vs_fk_px", 1) < 1e-3
    rec("P04", "evaluator parity: Python canonical == Godot canonical == runtime Bone2D (FK) for every authoring frame of all 11 probes", ok4, ev)
    ok5 = True
    for p in sorted((ROOT / "assets/animations/probes").glob("*.json")):
        s1 = A.dumps(A.load(p))
        ok5 = ok5 and s1 == p.read_text() and A.dumps(json.loads(s1)) == s1
    rec("P05", "deterministic canonical JSON: every probe file is byte-identical to dumps(load(file)) and idempotent", ok5)
    # P06 IK
    random.seed(7)
    worst, lerr = 0.0, 0.0
    for ch in A.IK_CHAINS:
        up, lo, en = A.IK_CHAINS[ch]
        for _ in range(300):
            pose = {up: random.uniform(*rig.limits[up]["soft_deg"]), lo: random.uniform(*rig.limits[lo]["soft_deg"])}
            tgt = rig.joint_positions(pose)[en]["start"]
            r = A.solve_two_bone(rig, ch, tgt, {})
            worst = max(worst, r["error_px"])
            jp = rig.joint_positions(r["rotation_delta_degrees"])
            jr = rig.joint_positions({})
            for b, cb in ((up, lo), (lo, en)):
                lerr = max(lerr, abs(math.dist(jp[b]["start"], jp[cb]["start"]) - math.dist(jr[b]["start"], jr[cb]["start"])))
    ru = A.solve_two_bone(rig, "leg_far", (3000.0, 0.0), {}, clamp_limits=False)
    rec("P06", f"Python IK: 1200 production targets max error {worst:.2e} px, bone length error {lerr:.2e} px, unreachable flagged",
        worst < 1e-6 and lerr < 1e-6 and not ru["reachable"], {"max_error": worst, "length_error": lerr})
    # P07 helpers
    run_c = A.load(ROOT / "assets/animations/probes/run_cycle_probe.json")
    rt = A.retime(run_c, 1.6)
    rv = A.reverse(run_c)
    rs = A.resample(run_c, 60)
    of = A.offset_keys(run_c, 0.4)
    du = A.duplicate(run_c, "run_copy")
    checks = {
        "retime_half_speed": abs(A.evaluate(rt, 0.8)["rotation_delta_degrees"]["thigh_near"] - A.evaluate(run_c, 0.4)["rotation_delta_degrees"]["thigh_near"]) < 1e-9,
        "reverse": abs(A.evaluate(rv, 0.1)["rotation_delta_degrees"]["thigh_near"] - A.evaluate(run_c, 0.7)["rotation_delta_degrees"]["thigh_near"]) < 1e-6,
        "resample_exact_at_samples": all(abs(A.evaluate(rs, i / 60)["rotation_delta_degrees"]["shin_far"] - A.evaluate(run_c, i / 60)["rotation_delta_degrees"]["shin_far"]) < 1e-6 for i in range(49)),
        "offset_wrap": abs(A.evaluate(of, 0.4)["rotation_delta_degrees"]["thigh_near"] - A.evaluate(run_c, 0.0)["rotation_delta_degrees"]["thigh_near"]) < 1e-6,
        "duplicate_is_draft": du["quality_status"] == "DRAFT" and du["animation_id"] == "run_copy",
        "blend_poses": A.blend_poses({"a": 0.0, "r": [0.0, 0.0]}, {"a": 10.0, "r": [2.0, 4.0]}, 0.25) == {"a": 2.5, "r": [0.5, 1.0]},
        "speed_x2": A.adjust_speed(run_c, 2.0)["duration_seconds"] == 0.4,
        "validated_after_helpers": all(A.validate(x)["status"] != "REJECTED" for x in (rt, rv, rs, du)),
    }
    rec("P07", "authoring helpers: retime, reverse, resample, offset (wrap), duplicate, speed, pose blend", all(checks.values()), checks)
    # E42 batch
    code, res, err = run(["batch", "--manifest", str(ROOT / "assets/animations/specs/probes_batch.json"), "--out", str(RES / "batch/batch_report.json")])
    rep = json.loads((RES / "batch/batch_report.json").read_text())
    rec("E42", f"batch processing: 10 specs + 1 clip -> create, Python + Godot validation, evaluate parity, runtime export in one CLI call ({rep.get('seconds')} s)",
        code == 0 and rep["status"] == "PASS" and len(rep["results"]) == 11, {r["clip"]: {k: v for k, v in r.items() if k != "clip"} for r in rep["results"]})
    # P08
    prof = json.loads(A.PROFILE_PATH.read_text())
    poses_ok = all(not A.validate_pose(json.loads(p.read_text()), rig) for p in (ROOT / "assets/animations/poses").glob("*.json"))
    rec("P08", "rig profile signature == accepted skeleton signature; 6 technical poses valid", prof["rig_signature"] == rig.signature and poses_ok)
    fails = sum(r["status"] == "FAIL" for r in results)
    (RES / "python_tests.json").write_text(json.dumps({"suite": "Module 07 python tests", "tests": results, "fail_count": fails}, indent=1) + "\n")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
