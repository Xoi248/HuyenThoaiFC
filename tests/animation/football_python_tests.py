#!/usr/bin/env python3
"""Module 08 Python tests (F00-F02, F04, F09-F12, F22-F29, F38-F45, F55-F59 + negative fixtures N01-N12).
Reads the Godot results written before it (football_godot_tests.json, football_ui_results.json, godot_animation_tests.json, batch reports,
visual validation, kick regression). A test whose evidence is missing is NOT_TESTED, never PASS.
Writes tests/animation/results/football_python_tests.json"""
from __future__ import annotations

import copy
import hashlib
import json
import math
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/animation_authoring"))
import anim_core as A  # noqa: E402
import contacts as C  # noqa: E402
import motion as M  # noqa: E402

RES = ROOT / "tests/animation/results"
FB = RES / "football"
REG = ROOT / "assets/animations/registry/football_animation_registry.json"
# Module 08.1: the SAME tests (ids, conditions, thresholds unchanged) re-run on the versioned candidate library (FOOTBALL_LIB_VERSION=2):
# only the evidence paths change (v2 registry / specs / per-clip reports / Godot results / visual v2 / isolated regression 08.1)
import os as _os  # noqa: E402
V2 = _os.environ.get("FOOTBALL_LIB_VERSION") == "2"
P = {"godot": RES / "football_godot_tests.json", "specs": ROOT / "assets/animations/football/motion_specifications.json",
     "per_clip": ROOT / "review/module08/per_clip_metrics.json", "visual": RES / "visual/visual_validation.json", "visual_fx": RES / "visual/visual_fixtures.json",
     "iso": RES / "regression_isolation_08.json", "out": RES / "football_python_tests.json", "suite": "Module 08 python tests"}
if V2:
    FB = RES / "football_v2"
    REG = ROOT / "assets/animations/registry/football_animation_registry_v2.json"
    P.update({"godot": RES / "m081/football_godot_tests_v2.json", "specs": ROOT / "assets/animations/football_v2/motion_specifications_v2.json",
              "per_clip": ROOT / "review/module08_1/per_clip_metrics.json", "visual": RES / "visual_v2/visual_validation_v2.json",
              "visual_fx": RES / "visual_v2/visual_fixtures_v2.json", "iso": RES / "regression_isolation_081.json",
              "out": RES / "m081/football_python_tests_v2.json", "suite": "Module 08 python tests re-run on the Module 08.1 candidate (v2)"})
V3 = _os.environ.get("FOOTBALL_LIB_VERSION") == "3"
if V3:      # Module 08.2: the SAME tests on the v3 registry; per-clip evidence comes from the directory of the clip's version
    V2 = True
    FB = RES / "football_v2"          # kick probe (byte-identical in 08.2, review/module08_2/foot_lock_regression.json), frozen exports
    REG = ROOT / "assets/animations/registry/football_animation_registry_v3.json"
    P.update({"godot": RES / "m082/football_godot_tests_v3.json", "specs": ROOT / "assets/animations/football_v3/motion_specifications_v3.json",
              "per_clip": ROOT / "review/module08_2/per_clip_metrics_gate.json", "visual": RES / "visual_v3/visual_validation_v3_library.json",
              "visual_fx": RES / "visual_v2/visual_fixtures_v2.json", "iso": RES / "regression_isolation_082.json",
              "batch": RES / "football_v3/batch_report_library.json",
              "out": RES / "m082/football_python_tests_v3.json", "suite": "Module 08 python tests re-run on the Module 08.2 candidate (v3 registry)"})
results = []


def rec(tid, name, ok, detail=None):
    st = ok if isinstance(ok, str) else ("PASS" if ok else "FAIL")
    results.append({"id": tid, "name": name, "status": st, "detail": detail})
    print(f"[{tid}] {st} {name}")


def jl(p):
    p = Path(p)
    return json.loads(p.read_text()) if p.exists() else None


def git(*a):
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True).stdout


def pose_dist(a, b, n=24):
    """RMS over normalized time of the per-bone rotation difference (deg) + root offset (px / 10)"""
    s, k = 0.0, 0
    for i in range(n):
        u = i / n
        ea, eb = A.evaluate(a, u * a["duration_seconds"]), A.evaluate(b, u * b["duration_seconds"])
        ra, rb = ea["rotation_delta_degrees"], eb["rotation_delta_degrees"]
        for bn in set(ra) | set(rb):
            s += (ra.get(bn, 0.0) - rb.get(bn, 0.0)) ** 2
            k += 1
        pa, pb = ea["position_delta_px"].get("root", [0, 0]), eb["position_delta_px"].get("root", [0, 0])
        s += ((pa[0] - pb[0]) ** 2 + (pa[1] - pb[1]) ** 2) / 100.0
        k += 1
    return math.sqrt(s / max(k, 1))


def main():
    rig = A.Rig()
    reg = jl(REG)
    ents = {e["animation_id"]: e for e in reg["animations"]}
    clips = {i: A.load(ROOT / e["source_clip"]) for i, e in ents.items()}
    gt = jl(P["godot"]) or {"tests": []}
    gmap = {t["id"]: t for t in gt["tests"]}
    # ---- F00 Module 07 acceptance record
    ua = (ROOT / "review/module07/USER_ACCEPTANCE.md").read_text() if (ROOT / "review/module07/USER_ACCEPTANCE.md").exists() else ""
    orig = git("show", "eb9d37123e2002a10bf2e7bff12dd358e99ccc9d:review/module07/acceptance_report.json")
    now = (ROOT / "review/module07/acceptance_report.json").read_text()
    acc = json.loads(now)
    rec("F00", "Module 07 acceptance record: USER_ACCEPTANCE.md = ACCEPTED_WITH_CONDITIONS, original acceptance_report.json byte-identical to the reviewed "
        "handover (counts %s)" % acc["counts"], "ACCEPTED_WITH_CONDITIONS" in ua and orig == now and acc["counts"] == {"PASS": 70, "NEEDS_REVIEW": 2,
        "ACCEPTED_BASELINE_LIMITATION": 1, "NOT_TESTED": 1})
    # ---- F01 rig integrity
    p = subprocess.run([sys.executable, str(ROOT / "tools/animation_authoring/rig_integrity.py"), "verify"], cwd=ROOT, capture_output=True, text=True)
    ri = jl(RES / "rig_integrity.json") or {}
    rec("F01", f"accepted rig integrity: {ri.get('files_checked')} accepted files hash-identical to the Module 06.2 manifest", p.returncode == 0 and ri.get("status") == "PASS",
        {k: ri.get(k) for k in ("status", "files_checked", "changed", "missing")})
    # ---- F02 skeleton compatibility
    sig_ok = reg["rig_signature"] == rig.signature and all(c["rig_signature"] == rig.signature and c["rig_family_id"] == "base_body_v2" for c in clips.values())
    rec("F02", "skeleton compatibility: registry + 30 clips carry the accepted rig signature / family", sig_ok)
    # ---- F04 existing clip regression
    m7 = jl(RES / "godot_animation_tests.json")
    probes_diff = git("diff", "--stat", "752d7d46a2aff0702a6c958d9bd8aca82f7923cc", "--", "assets/animations/probes", "assets/animations/specs").strip()
    if m7 is None:
        rec("F04", "existing clip regression (Module 07 suite)", "NOT_TESTED")
    else:
        bad = [t["id"] for t in m7["tests"] if t["status"] == "FAIL"]
        rec("F04", f"existing clip regression: Module 07 Godot suite re-run ({sum(t['status'] == 'PASS' for t in m7['tests'])} PASS, FAIL {bad}); "
            "11 probe clips + specs unchanged vs the accepted Module 07 commit", not bad and probes_diff == "", {"probe_diff": probes_diff})
    # ---- F09 foot-lock IK (kick regression)
    kr = jl(FB / "kick_regression.json")
    if kr is None:
        rec("F09", "foot-lock IK kick regression", "NOT_TESTED")
    else:
        n = kr["module08_kick_probe_v2"]
        o = kr["module07_kick_probe"]
        ok = n["max_penetration_px"] <= 2.0 and n["support_far"]["foot_lock_error_px"] <= 5.0 and n["solver"]["status"].get("UNREACHABLE", 0) == 0
        rec("F09", f"foot-lock IK (kick, support foot planted the whole clip): penetration {o['max_penetration_px']} -> {n['max_penetration_px']} px, support lock error "
            f"{o['support_far']['foot_lock_error_px']} -> {n['support_far']['foot_lock_error_px']} px, world slide {o['support_far']['foot_slide_world_px']} -> "
            f"{n['support_far']['foot_slide_world_px']} px, limit samples {n['solver']['status'].get('LIMIT_REACHED', 0)}", ok, kr["result"])
    # ---- F10 unreachable target: residual + status, no stretching
    run = clips["idle"]
    rot, pos = M._eval(run, 0.0)
    far_t = (rig.joint_positions(rot, pos)["foot_near"]["start"][0] + 900.0, 0.0)
    upd, err, st = M._solve_side(rig, "near", rot, pos, far_t)
    jp = rig.joint_positions(dict(rot, **upd), pos)
    jr = rig.joint_positions({}, {})
    lerr = max(abs(math.dist(jp[a]["start"], jp[b]["start"]) - math.dist(jr[a]["start"], jr[b]["start"])) for a, b in (("thigh_near", "shin_near"), ("shin_near", "foot_near")))
    inr = all(rig.limits[b]["soft_deg"][0] - 1e-6 <= dict(rot, **upd).get(b, 0.0) <= rig.limits[b]["soft_deg"][1] + 1e-6 for b in ("thigh_near", "shin_near", "foot_near"))
    rec("F10", f"unreachable foot target (900 px away): status {st}, residual {err:.1f} px reported, bone length error {lerr:.2e} px, joints inside production range",
        st in ("UNREACHABLE", "LIMIT_REACHED") and err > 100 and lerr < 1e-6 and inr)
    # ---- F11 / F12 contact acquisition / release without snapping (ankle path continuity around every contact boundary)
    worst = {}
    okc = True
    for i, c in clips.items():
        d = c["duration_seconds"]
        for con in c["metadata"].get("contacts", []):
            if con.get("type", "PLANTED") != "PLANTED" or not con.get("lock", True):
                continue
            for edge, tb in (("acquire", con["from"]), ("release", con["to"])):
                if (tb <= 1e-6 or tb >= d - 1e-6) and c["loop_mode"] != "loop":
                    continue
                bone = {"near": "foot_near", "far": "foot_far"}[con["side"]]
                pts = []
                for k in range(-12, 13):
                    t = (tb + k / 240.0) % d if c["loop_mode"] == "loop" else min(max(tb + k / 240.0, 0.0), d)
                    ev = A.evaluate(c, t)
                    pts.append(rig.joint_positions(ev["rotation_delta_degrees"], {kk: tuple(v) for kk, v in ev["position_delta_px"].items()})[bone]["start"])
                steps = [math.dist(pts[j], pts[j - 1]) for j in range(1, len(pts))]
                acc = [abs(steps[j] - steps[j - 1]) for j in range(1, len(steps))]
                med = sorted(steps)[len(steps) // 2]
                snap = max(acc)
                worst.setdefault(edge, []).append((round(snap, 3), i, round(tb, 3)))
                if snap > max(3.0, 2.5 * med):
                    okc = False
    for e in worst:
        worst[e] = sorted(worst[e], reverse=True)[:5]
    rec("F11", "contact acquisition: ankle path continuous around every PLANTED start (no step change > max(3 px, 2.5 x local median) per 1/240 s)", okc, worst.get("acquire"))
    rec("F12", "contact release: same continuity test around every PLANTED end", okc, worst.get("release"))
    # ---- F22 registry
    reg_ok = reg["count"] == 30 and len(ents) == 30 and all((ROOT / e["source_clip"]).exists() and e["content_hash"] == hashlib.sha256((ROOT / e["source_clip"]).read_bytes()).hexdigest()
                                                         for e in ents.values())
    rt_ok = all((ROOT / e["runtime_resource"]).exists() for e in ents.values())
    am = jl(ROOT / "assets/animations/registry/football_action_mapping.json")
    rec("F22", f"registry validation: schema v{reg['schema_version']}, 30 entries, source paths + content hashes match, runtime resources present={rt_ok}, "
        f"{len(am['mapping'])} action ids all resolve", reg_ok and rt_ok and all(v in ents for v in am["mapping"].values()))
    # ---- F23 clip compatibility
    bad = {i: A.validate(c, rig)["status"] for i, c in clips.items()}
    rec("F23", "clip compatibility: 30 clips pass the Python validator on the accepted rig (not REJECTED)", all(v != "REJECTED" for v in bad.values()), bad)
    # ---- F24 / F25 motion spec generation determinism + canonical serialization
    specs = {s["motion_id"]: s for s in json.loads(P["specs"].read_text())["motions"]}
    if V2:      # carried-over clips (idle) keep their Module 08 spec
        specs = {**{s["motion_id"]: s for s in json.loads((ROOT / "assets/animations/football/motion_specifications.json").read_text())["motions"]}, **specs}
    if V3:      # frozen clips keep their Module 08.1 spec, Golden clips use v3
        specs = {**{s["motion_id"]: s for s in json.loads((ROOT / "assets/animations/football/motion_specifications.json").read_text())["motions"]},
                 **{s["motion_id"]: s for s in json.loads((ROOT / "assets/animations/football_v2/motion_specifications_v2.json").read_text())["motions"]},
                 **{s["motion_id"]: s for s in json.loads(P["specs"].read_text())["motions"]}}
    regen = {}
    for i in ("short_pass", "landing"):
        g = M.generate_clip(specs[i], rig)
        regen[i] = A.dumps(g) == (ROOT / ents[i]["source_clip"]).read_text()
    spec_link = all(clips[i]["metadata"].get("spec_sha256") == M.spec_hash(specs[i]) for i in clips)
    rec("F24", "motion specification -> canonical clip by code: regenerating short_pass + landing from their specs reproduces the stored bytes; every clip's "
        "spec_sha256 matches its current spec", all(regen.values()) and spec_link, {"regenerated_identical": regen, "spec_links_ok": spec_link})
    rec("F25", "canonical serialization: dumps(load(file)) == file for all 30 clips", all(A.dumps(c) == (ROOT / ents[i]["source_clip"]).read_text() for i, c in clips.items()))
    # ---- F26 runtime export
    def _ex(i):
        if V3 and ents[i].get("version") == 3:
            return jl(RES / "football_v3" / f"{i}.export.json")
        return jl(FB / f"{i}.export.json") or jl(RES / "football" / f"{i}.export.json")
    ex = {i: (_ex(i) or {}).get("status", "MISSING") for i in clips}
    exd = {i: (_ex(i) or {}).get("max_rotation_diff_deg") for i in clips}
    rec("F26", f"runtime export: 30 Godot Animation resources, AnimationPlayer vs AnimPlayer parity (max {max([v for v in exd.values() if v is not None] or [0]):.3f} deg), events match",
        all(v == "PASS" for v in ex.values()), ex)
    # ---- F27 loops
    loops = {i: [w["code"] for w in A.validate(c, rig)["warnings"] + A.validate(c, rig)["errors"] if "LOOP" in w["code"]] for i, c in clips.items() if c["loop_mode"] == "loop"}
    rec("F27", f"locomotion loops: {len(loops)} loop clips seamless (pose + velocity seam, root drift)", all(not v for v in loops.values()), loops)
    # ---- F28 action phases
    ph = {}
    for i, c in clips.items():
        if c["loop_mode"] == "loop":
            continue
        names = [p["name"] for p in c["metadata"].get("phases", [])]
        gev = [e for e in c["events"] if e["event_id"] in ("ball_contact", "tackle_contact", "block_contact", "header_contact", "catch_contact", "save_contact")]
        inphase = all(any(p["from"] - 1e-6 <= e["time_seconds"] <= p["to"] + 1e-6 and p["name"] in ("contact", "save", "catch", "impact", "slide", "header",
                          "block", "tackle", "touch", "reach", "trap", "receive", "extension", "volley_contact") for p in c["metadata"]["phases"]) for e in gev)
        ph[i] = {"phases": names, "gameplay_events": [e["event_id"] for e in gev], "event_in_contact_phase": inphase}
    rec("F28", "action phases: every action clip has >= 3 phases (anticipation .. recovery) and its gameplay-equivalent event lies in a contact phase",
        all(len(v["phases"]) >= 3 and v["event_in_contact_phase"] for v in ph.values()), ph)
    # ---- F29 distinct content
    pairs = [("walk", "run"), ("run", "sprint"), ("run", "dribble_run"), ("short_pass", "long_pass"), ("short_pass", "through_pass"), ("normal_shot", "power_shot"),
             ("standing_tackle", "interception"), ("jump", "header"), ("celebration", "hit_reaction"), ("gk_catch", "gk_dive"), ("receive_ball", "trap_ball"),
             ("block", "interception")]
    dist = {f"{a}~{b}": round(pose_dist(clips[a], clips[b]), 2) for a, b in pairs}
    allp = sorted((round(pose_dist(clips[a], clips[b]), 2), a, b) for a in clips for b in clips if a < b)
    rec("F29", f"distinct clip content: pose-space RMS distance of the required pairs >= 4 deg (min pair {min(dist.values())}); closest pair overall {allp[0]}",
        min(dist.values()) >= 4.0 and allp[0][0] > 0.5, {"pairs": dist, "closest_5": allp[:5]})
    # ---- F38-F45 deformation (from the quality gate)
    pc = jl(P["per_clip"])
    vis = jl(P["visual"])
    vfx = jl(P["visual_fx"])
    if V2 and vfx and "CTRL_rest" in vfx["clips"]:          # v2 fixture set names its rest control CTRL_rest
        vfx["clips"]["NEG_rest_control"] = vfx["clips"]["CTRL_rest"]
    if pc is None:
        for k in ("F38", "F39", "F40", "F41", "F42", "F43", "F44", "F45"):
            rec(k, "deformation quality (gate report missing)", "NOT_TESTED")
    else:
        rows = pc["clips"]
        inv = {r["animation_id"]: r["geometry"].get("production_samples_with_inversion_or_degenerate") for r in rows}
        rec("F38", "triangle inversion: 0 production samples with inverted triangles in all 30 clips (Godot geometry on the accepted skinning)",
            all(v == 0 for v in inv.values()), inv)
        mar = {r["animation_id"]: r["geometry"].get("min_area_ratio") for r in rows}
        rec("F39", f"degenerate triangles: min area ratio over all clips {min(v for v in mar.values() if v is not None):.3f} (threshold 0.01 kept)",
            all(v is not None and v >= 0.01 for v in mar.values()), mar)
        jl_ = {r["animation_id"]: r["joint_limit"] for r in rows if r["joint_limit"]["errors"] or r["joint_limit"]["stress_warnings"]}
        rec("F40", "joint limits: no INVALID key / sample; STRESS samples reported per clip", all(not v["errors"] for v in jl_.values()) and not any(v["stress_warnings"] for v in jl_.values())
            or ("NEEDS_REVIEW" if all(not v["errors"] for v in jl_.values()) else False), jl_)
        gpen = {r["animation_id"]: max(r["ground"]["max_penetration_px"], r["ground"]["runtime_60hz_penetration_px"] or 0) for r in rows}
        over = {k: v for k, v in gpen.items() if v > 2.0}
        rec("F41", f"ground checks: authoring (4 subframes) + runtime (60 Hz) penetration <= 2 px; over: {over}", "PASS" if not over else "NEEDS_REVIEW", gpen)
        if vis and vfx:
            fx = vfx["clips"]
            det = fx["NEG_hip_near_120"]["status"] in ("NEEDS_REVIEW", "REJECTED") and fx["NEG_rest_control"]["status"] == "PASS"
            missed = [k for k, v in fx.items() if k.startswith("NEG") and k != "NEG_rest_control" and v["status"] == "PASS"]
            vs = {k: v["status"] for k, v in vis["clips"].items()}
            bad = {k: v for k, v in vs.items() if v in ("NEEDS_REVIEW", "REJECTED")}
            rec("F42", f"visual seam gap (part-group renders, 06 method): hip fixture {fx['NEG_hip_near_120']['status']}, rest control PASS; fixtures NOT caught "
                f"(texture tearing without transparent holes - outside the gap metric): {missed}; clips above the 06.2 envelope: {bad}",
                "NEEDS_REVIEW" if det else False, {"clips": vs, "fixtures": {k: v["status"] for k, v in fx.items()}, "not_detected": missed})
            ob = {k: v["max"]["outline_breaks"] for k, v in vis["clips"].items()}
            rec("F43", f"outline validation: dark-stroke components vs rest per joint ROI measured on {sum(v['samples'] for v in vis['clips'].values())} Godot frames (max new breaks {max(ob.values())})",
                "PASS" if max(ob.values()) <= 5 else "NEEDS_REVIEW", ob)
        else:
            rec("F42", "visual seam gap", "NOT_TESTED")
            rec("F43", "outline validation", "NOT_TESTED")
        if V2 and vis and all(not c.get("not_integrated") for c in vis["clips"].values()):
            ex = {k: c.get("exposure_core_status", c.get("exposure_status")) for k, c in vis["clips"].items()}
            fxd = {k: v.get("detected_as_expected") for k, v in (vfx or {}).get("clips", {}).items() if k != "NEG_rest_control"}
            rec("F44", f"hidden reconstruction visibility / texture exposure (Module 08.1: diagnostic texture pass integrated in FULL / BATCH): "
                f"{sum(v == 'PASS' for v in ex.values())} / {len(ex)} clips PASS, fixtures detected as expected {sum(bool(v) for v in fxd.values())} / {len(fxd)}",
                "PASS" if all(v == "PASS" for v in ex.values()) and all(fxd.values()) else "NEEDS_REVIEW", {"clips": ex, "fixtures": fxd})
        else:
            rec("F44", "hidden reconstruction visibility / texture exposure: requires per-part tinted render passes (06.2 refine renderer) - NOT integrated in the "
                "Module 08 frame renderer", "NOT_TESTED")
        samp = {r["animation_id"]: r["evaluated_samples"] for r in rows}
        rec("F45", "continuous motion validation: every clip evaluated on authoring frames + key boundaries + subframes (Python 4 subframes, Godot runtime samples)",
            all(isinstance(v["ground"], int) and v["ground"] >= 40 for v in samp.values()), samp)
    # ---- F55 AI authoring API, F56 headless generation (new clip from a spec never seen by the library), F57 batch validation
    spec = {"motion_id": "test_wave_ai", "display_name": "test wave", "motion_type": "test", "category": "reaction", "duration_seconds": 1.0, "loop": False, "fps": 30,
            "interpolation": "smooth", "keys": [{"t": 0.0, "pose": {}}, {"t": 0.5, "pose": {"upper_arm_near": 28, "forearm_near": 60, "chest": -4}}, {"t": 1.0, "pose": {}}],
            "contacts": [{"side": "near", "from": 0.0, "to": 1.0, "type": "PLANTED", "anchor": "rest"}, {"side": "far", "from": 0.0, "to": 1.0, "type": "PLANTED", "anchor": "rest"}],
            "phases": [{"name": "raise", "from": 0.0, "to": 0.5}, {"name": "recovery", "from": 0.5, "to": 1.0}], "events": [{"id": "animation_peak", "t": 0.5}],
            "solver": {"lock_fps": 60, "ramp_s": 0.04}}
    g = M.generate_clip(spec, rig)
    v = A.validate(g, rig)
    gm = C.measure(g, rig, 4, 0.0)
    rec("F55", f"AI authoring API: a new motion spec (not in the library) -> canonical clip by code, validator {v['status']}, penetration {gm['max_penetration_px']} px",
        v["status"] in ("VALIDATED", "NEEDS_REVIEW") and gm["max_penetration_px"] <= 2.0, {"validation": v["status"], "warnings": [w["code"] for w in v["warnings"]]})
    bl = jl(P["batch"]) if "batch" in P else jl(FB / "batch_report.json")
    rec("F56", "headless generation: the whole library is built by football_library.py build (no GUI, no manual key) and exported by the Godot batch",
        bl is not None and len(bl.get("results", [])) == 30, {"batch_status": (bl or {}).get("status")})
    rec("F57", f"batch validation: Godot batch over 30 clips (validate + evaluate + export) status {(bl or {}).get('status')}",
        bl is not None and all(r.get("export") == "PASS" and r.get("evaluate") == "PASS" and r.get("validate") != "REJECTED" for r in bl["results"]),
        {r["clip"].split("/")[-1]: {k: r.get(k) for k in ("validate", "evaluate", "export")} for r in (bl or {}).get("results", [])})
    iso = jl(P["iso"])
    rec("F58", "regression runner isolation: old runners (03.1-06.2 chain) executed in a temporary git worktree; none of the files they regenerate "
        "appears changed in the working tree; accepted rig verifies",
        "NOT_TESTED" if iso is None else iso.get("status") == "PASS",
        iso and {k: iso.get(k) for k in ("status", "worktree", "runner_outputs_leaked_into_repo", "generated_in_worktree", "changed_in_repo_by_author_during_run", "runner_steps")})
    snap = jl(ROOT / "tests/animation/baseline/module08_start_rig_snapshot.json")
    ok59 = snap is not None and all(hashlib.sha256((ROOT / f["path"]).read_bytes()).hexdigest() == f["sha256"] for f in snap.get("files", []))
    rec("F59", f"accepted assets integrity: {len((snap or {}).get('files', []))} files of the Module 08 start snapshot unchanged", ok59)
    # ---- negative fixtures (never production)
    base = copy.deepcopy(clips["short_pass"])
    neg = {}

    def nv(name, mut, expect):
        d = copy.deepcopy(base)
        mut(d)
        r = A.validate(d, rig)
        codes = [e["code"] for e in r["errors"] + r["warnings"]]
        neg[name] = {"expected": expect, "codes": sorted(set(codes)), "detected": expect in codes}
    nv("N01 invalid JSON field type", lambda d: d.update({"duration_seconds": "long"}), "E_DURATION")
    nv("N02 invalid bone", lambda d: d["tracks"].update({"tail": {"rotation_delta_degrees": [{"time_seconds": 0.0, "value": 1.0}]}}), "E_UNKNOWN_BONE")
    nv("N03 invalid event timestamp", lambda d: d["events"].append({"event_id": "ball_contact", "time_seconds": 9.0, "payload": {}}), "E_EVENT_TIME")
    nv("N04 forbidden scale", lambda d: d["tracks"]["forearm_near"].update({"scale": [{"time_seconds": 0.0, "value": [1.4, 1.4]}]}), "E_SCALE_NOT_ALLOWED")
    nv("N04b forbidden translation", lambda d: d["tracks"]["thigh_near"].update({"position_delta_px": [{"time_seconds": 0.0, "value": [9.0, 0.0]}]}), "E_TRANSLATION_NOT_ALLOWED")
    nv("N05 production limit violation", lambda d: d["tracks"]["shin_near"]["rotation_delta_degrees"].__setitem__(0, dict(d["tracks"]["shin_near"]["rotation_delta_degrees"][0], value=170.0)), "E_LIMIT_INVALID")
    nv("N10 incompatible rig signature", lambda d: d.update({"rig_signature": "0" * 64}), "E_RIG_SIGNATURE")
    pen_fx = copy.deepcopy(base)
    pen_fx["tracks"]["root"]["position_delta_px"] = [{"time_seconds": 0.0, "value": [0.0, 12.0], "interpolation": "linear"}]
    gpf = C.measure(pen_fx, rig, 1, 0.0)
    neg["N06 ground penetration (root +12 px)"] = {"expected": "max_penetration_px >= 12", "measured": gpf["max_penetration_px"], "detected": gpf["max_penetration_px"] >= 11.9}
    upd, err, st = M._solve_side(rig, "far", *M._eval(base, 0.0), (5000.0, 0.0))
    neg["N07 unreachable IK target"] = {"expected": "UNREACHABLE / LIMIT_REACHED + residual", "status": st, "residual_px": round(err, 1), "detected": st != "OK" and err > 100}
    wrong = copy.deepcopy(clips["jump"])
    air = [c for c in wrong["metadata"]["contacts"]]
    wrong_c = air + [{"side": "near", "from": 0.25 * wrong["duration_seconds"], "to": 0.55 * wrong["duration_seconds"], "type": "PLANTED", "lock": True}]
    gw = C.measure(wrong, rig, 2, 0.0, contacts=wrong_c)
    neg["N08 incorrect contact metadata (PLANTED declared during the jump flight)"] = {"expected": "foot_lock_error_px > 5", "measured": gw["sides"]["near"]["foot_lock_error_px"],
                                                                                         "detected": gw["sides"]["near"]["foot_lock_error_px"] > 5.0}
    neg["N09 duplicate event dispatch"] = {"expected": "Godot F21/F33: gameplay event once per play instance, loop events once per cycle",
                                           "detected": gmap.get("F33", {}).get("status") == "PASS" and gmap.get("F21", {}).get("status") == "PASS"}
    neg["N11 geometry inversion"] = {"expected": "Godot geometry flags the stress fixture", "source": "Module 07 E43 (run_animation_tests.gd) re-run in F04",
                                     "detected": bool(m7) and any(t["id"] == "E43" and t["status"] == "PASS" for t in m7["tests"])}
    neg["N12 visual deformation regression (transparent gap)"] = {"expected": "visual validator flags the hip 120 deg fixture", "detected": bool(vfx) and vfx["clips"]["NEG_hip_near_120"]["status"] != "PASS",
                                                                   "limitation": "knee 175 / elbow -175 / neck 60 fixtures tear the texture without opening a transparent hole and are NOT detected"}
    ndet = all(v["detected"] for v in neg.values())
    rec("F62", f"negative fixtures: {sum(v['detected'] for v in neg.values())}/{len(neg)} injected defects detected (fixtures are never registered as production clips)",
        ndet, neg)
    counts = {}
    for r in results:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    P["out"].parent.mkdir(parents=True, exist_ok=True)
    P["out"].write_text(json.dumps({"suite": P["suite"], "counts": counts, "tests": results}, indent=1) + "\n")
    print(counts)
    return 1 if counts.get("FAIL") else 0


if __name__ == "__main__":
    sys.exit(main())
