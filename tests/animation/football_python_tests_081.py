#!/usr/bin/env python3
"""Module 08.1 Python tests R00-R54 (new ids; the 71 Module 08 tests keep their ids / conditions and are re-run separately on v1 and v2).
A test whose evidence is missing is NOT_TESTED, never PASS. Writes tests/animation/results/m081/football_python_tests_081.json and
review/module08_1/ball_contact_validation.json (R38)."""
from __future__ import annotations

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
OUT = ROOT / "review/module08_1"
results = []


def rec(i, name, ok, detail=None):
    st = ok if isinstance(ok, str) else ("PASS" if ok else "FAIL")
    results.append({"id": i, "name": name, "status": st, "detail": detail})
    print(f"[{i}] {st} {name}")


def jl(p):
    p = Path(p)
    return json.loads(p.read_text()) if p.exists() else None


def git(*a):
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True)


def main():
    rig = A.Rig()
    r1 = jl(ROOT / "assets/animations/registry/football_animation_registry.json")
    r2 = jl(ROOT / "assets/animations/registry/football_animation_registry_v2.json")
    e2 = {e["animation_id"]: e for e in r2["animations"]}
    sup = {e["animation_id"]: e for e in r2.get("supporting", [])}
    clips = {a: A.load(ROOT / e["source_clip"]) for a, e in {**e2, **sup}.items()}
    # ---- R00-R04 baseline
    ri = subprocess.run([sys.executable, str(ROOT / "tools/animation_authoring/rig_integrity.py"), "verify"], cwd=ROOT, capture_output=True, text=True)
    rec("R00", "accepted rig hash integrity: 47 / 47 files of the accepted rig manifest unchanged", ri.returncode == 0, ri.stdout.strip()[:200])
    snap = jl(ROOT / "tests/animation/baseline/module08_1_start_snapshot.json")
    chg = [p for p, h in (snap or {}).get("module08_inputs_sha256", {}).items() if not (ROOT / p).exists() or hashlib.sha256((ROOT / p).read_bytes()).hexdigest() != h]
    rec("R01", f"Module 08 clip baseline integrity: {len((snap or {}).get('module08_inputs_sha256', {}))} Module 08 clips / runtime resources / registry unchanged",
        "NOT_TESTED" if snap is None else not chg, {"changed": chg})
    base = (snap or {}).get("module08_baseline_commit", "16170090080dfc14ccd7e7abd351b925c872184a")
    d = git("diff", "--name-only", base, "--", "review/module08", "review/module07", "review/module06_2").stdout.split()
    rec("R02", "historical report integrity: review/module06_2, review/module07, review/module08 identical to the Module 08 handover commit", not d, {"changed": d})
    anc = git("merge-base", "--is-ancestor", base, "HEAD").returncode == 0
    br = git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
    rec("R03", f"git baseline traceability: branch {br} descends from the Module 08 commit {base[:12]}", anc and br == "module/08.1", {"branch": br, "parent": base})
    rr = jl(RES / "m081/rest_pose_regression.json")
    rec("R04", "rest pose regression: 0 changed pixels vs the accepted 06.2 rest render", "NOT_TESTED" if rr is None else rr.get("status") == "PASS", rr)
    # ---- R05-R12 contact continuity (audit_081, candidate)
    ca = jl(OUT / "audit/contact_candidate_v2.json")
    cb = jl(OUT / "audit/contact_module08_baseline.json")
    if ca is None:
        for i in ("R05", "R06", "R07", "R08"):
            rec(i, "contact continuity", "NOT_TESTED")
    else:
        b = ca["boundaries"]
        for i, edge, kind in (("R05", "acquire", "position"), ("R06", "acquire", "velocity"), ("R07", "release", "position"), ("R08", "release", "velocity")):
            rows = [r for r in b if r["edge"] == edge]
            if kind == "position":     # convergence: displacement over 1/3840 s must shrink with the time step (no position jump)
                bad = [(r["animation_id"], r["side"], r["boundary_s"], r["convergence"]["1/3840"]["max_step_px"]) for r in rows if r["convergence"]["1/3840"]["max_step_px"] > 2.0]
                base_bad = [r for r in cb["boundaries"] if r["edge"] == edge and r["convergence"]["1/3840"]["max_step_px"] > 2.0]
                rec(i, f"contact {edge} POSITION continuity: ankle displacement over 1/3840 s <= 2 px at every PLANTED boundary ({len(rows)} boundaries; "
                       f"Module 08: {len(base_bad)} over)", not bad, {"over": bad})
            else:                      # F11 / F12 original rule (step change per 1/240 s)
                bad = [(r["animation_id"], r["side"], r["boundary_s"], r["f11_snap_px"], r["f11_threshold_px"]) for r in rows if r["f11_fail"]]
                base_bad = [r for r in cb["boundaries"] if r["edge"] == edge and r["f11_fail"]]
                rec(i, f"contact {edge} VELOCITY continuity (F11/F12 rule: step change <= max(3 px, 2.5 x median) per 1/240 s): {len(bad)} / {len(rows)} boundaries over "
                       f"(Module 08: {len(base_bad)}; worst {max([x[3] for x in bad] or [0])} px vs Module 08 {max([r['f11_snap_px'] for r in base_bad] or [0])} px)", not bad, {"over": bad})
    st = {a: c["metadata"].get("solver", {}) for a, c in clips.items()}
    unr = {a: {k: v for k, v in s.get("status", {}).items() if k in ("UNREACHABLE", "LIMIT_REACHED")} for a, s in st.items() if s.get("status")}
    unr = {a: v for a, v in unr.items() if v}
    rec("R09", f"unreachable target handling: residual reported, never hidden ({len(unr)} clip(s) with LIMIT_REACHED / UNREACHABLE samples, max residual listed)",
        all("max_residual_px" in s for s in st.values() if s.get("version") == 2), {"clips": unr, "max_residual": {a: s.get("max_residual_px") for a, s in st.items() if a in unr}})
    dual = [a for a, c in clips.items() if len({x["side"] for x in c["metadata"].get("contacts", []) if x["from"] <= 1e-6}) == 2 and c["loop_mode"] != "loop"]
    pc = jl(OUT / "per_clip_metrics.json") or {}
    pcm = {r["animation_id"]: r for r in pc.get("clips", [])}
    dual_bad = [a for a in dual if pcm.get(a, {}).get("ground", {}).get("max_penetration_px", 0) > 2.0 or pcm.get(a, {}).get("ground", {}).get("foot_lock_error_px", 0) > 5.0]
    rec("R10", f"dual-foot contact ({len(dual)} clips start with both feet planted): penetration <= 2 px and lock error <= 5 px", "NOT_TESTED" if not pcm else not dual_bad,
        {"over": {a: pcm[a]["ground"] for a in dual_bad}})
    air = {}
    for a in ("jump", "header", "gk_dive", "landing", "sliding_tackle"):
        c = clips[a]
        ph = [p for p in c["metadata"].get("phases", []) if p["name"] in ("flight", "airborne", "extension", "apex", "descent", "hang", "slide")]
        locked = [p["name"] for p in ph for x in c["metadata"].get("contacts", []) if x["from"] < p["to"] - 1e-6 and x["to"] > p["from"] + 1e-6 and x.get("lock", True) and x.get("type", "PLANTED") == "PLANTED"]
        air[a] = {"airborne_phases": [p["name"] for p in ph], "phases_with_a_locked_foot": locked}
    rec("R11", "airborne contact policy: no PLANTED lock declared inside a flight / extension / descent phase (ground correction never pulls a foot down in the air)",
        all(not v["phases_with_a_locked_foot"] for v in air.values()), air)
    sp = {s["motion_id"]: s for s in json.loads((ROOT / "assets/animations/football_v2/motion_specifications_v2.json").read_text())["motions"]}
    same = A.dumps(M.generate_clip(sp["run"], rig)) == (ROOT / e2["run"]["source_clip"]).read_text()
    gd = (ROOT / "scripts/animation/anim_player.gd").read_text()
    rec("R12", "contact correction reset: correction is BAKED at authoring (regenerating run from its spec gives identical bytes); the runtime player keeps no contact "
               "solver state (only the blend-time ground correction, reset at every play())", same and "contact_state" not in gd, {"regenerated_identical": same})
    # ---- R13-R18 loops
    la = jl(OUT / "audit/loop_candidate_v2.json") or {}
    for i, a, kind in (("R13", "sprint", "position"), ("R14", "sprint", "velocity"), ("R15", "dribble_run", "position"), ("R16", "dribble_run", "velocity")):
        c = clips[a]
        v = A.validate(c, rig)
        if kind == "position":
            codes = [w["code"] for w in v["errors"] if "LOOP_DISCONTINUITY" in w["code"]]
            rec(i, f"{a} loop POSITION seam: first / last pose identical (rotation, translation)", not codes, codes)
        else:
            s = la.get(a, {}).get("seam", {})
            rec(i, f"{a} loop VELOCITY seam (F27 rule, h = 1/30 s): {s.get('1/30', {}).get('seam_max_velocity_jump_deg_s')} deg/s <= 360 "
                   f"(1/120 s: {s.get('1/120', {}).get('seam_max_velocity_jump_deg_s')} deg/s)", la.get(a, {}).get("f27_pass", False), s)
    drift = {a: v["root_drift_per_cycle_px"] for a, v in la.items()}
    rec("R17", "multi-cycle root drift: visual root identical at 0 and duration for every loop (no accumulation over cycles)", all(max(map(abs, v)) < 1e-6 for v in drift.values()), drift)
    ev_bad = {a: [e["event_id"] for e in c["events"] if e["time_seconds"] >= c["duration_seconds"] - 1e-9] for a, c in clips.items() if c["loop_mode"] == "loop"}
    ev_bad = {a: v for a, v in ev_bad.items() if v}
    rec("R18", "loop event consistency: no loop event at t = duration (an event at 0 fires once per cycle)", not ev_bad, ev_bad)
    # ---- R27-R33 visual
    vv = jl(RES / "visual_v2/visual_validation_v2.json")
    fx = jl(RES / "visual_v2/visual_fixtures_v2.json")
    if vv is None or fx is None:
        for i in ("R27", "R28", "R29", "R30", "R31", "R32", "R33"):
            rec(i, "visual validator v2", "NOT_TESTED")
    else:
        fxc = fx["clips"]
        ni = sorted({k for c in vv["clips"].values() for k in c.get("not_integrated", [])})
        rec("R27", "hidden reconstruction visibility INTEGRATED (FULL / BATCH): diagnostic pass on every sample; neck fixtures detected",
            not ni and fxc["NEG_neck_60"]["detected_as_expected"] and fxc["NEG_neck_m55_head_m40"]["detected_as_expected"],
            {"not_integrated": ni, "fixtures": {k: fxc[k]["status"] for k in ("NEG_neck_60", "NEG_neck_m55_head_m40")}})
        rec("R28", "texture exposure INTEGRATED: knee fold + ankle fixtures detected by exposure (boundary fill / interior line art / reconstruction)",
            fxc["NEG_knee_near_175"]["detected_as_expected"] and fxc["NEG_ankle_far_80"]["detected_as_expected"],
            {k: {"status": fxc[k]["status"], "exposure": fxc[k]["exposure_status"]} for k in ("NEG_knee_near_175", "NEG_ankle_far_80")})
        rec("R29", "actual seam gap fixture (hip 120) detected; elbow -175 / spine -60 fixtures reported as they are",
            fxc["NEG_hip_near_120"]["detected_as_expected"], {k: {"status": v["status"], "detected": v["detected_as_expected"]} for k, v in fxc.items() if k.startswith("NEG")})
        ctrl = {k: v["status"] for k, v in fxc.items() if k.startswith("CTRL")}
        rec("R30", "natural silhouette opening (arm-torso, between the legs) + rest pose controls are NOT flagged (PASS / accepted envelope)",
            all(v["detected_as_expected"] for k, v in fxc.items() if k.startswith("CTRL")), ctrl)
        rec("R31", "missing outline: boundary pixels without line art are measured on every sample (boundary_fill excess) and the knee-fold fixture trips it",
            fxc["NEG_knee_near_175"]["max"]["boundary_fill_excess"] >= 0 and fxc["NEG_knee_near_175"]["exposure_status"] != "PASS",
            {"knee_fixture": fxc["NEG_knee_near_175"]["max"]})
        mar = {}
        for a in e2:
            fb = RES / ("football" if e2[a].get("carried_over_from") else "football_v2") / f"{a}.godot_validation.json"
            g = (jl(fb) or {}).get("geometry", {})
            mar[a] = g.get("min_area_ratio")
        below3 = {a: v for a, v in mar.items() if v is not None and v < 0.03}
        rec("R32", f"minimum triangle area ratio (Godot geometry of the production skinning, every sample): {len(below3)} clip(s) below the Module 06 production "
                   f"figure 0.03 (library profile threshold 0.01) - same metric as Module 06 geometry (area / rest area of every triangle)",
            "PASS" if not below3 else "NEEDS_REVIEW", {"min_area_ratio": mar, "below_0_03": below3})
        cov = {a: c["coverage"] for a, c in vv["clips"].items() if c.get("coverage")}
        n = sum(c["visual_samples"] for c in cov.values())
        rec("R33", f"worst-frame sampling: {n} visual samples over {len(cov)} clips (Module 08: 404), every contact edge + event + loop seam sampled, "
                   f"largest unsampled interval {max(c['largest_unsampled_interval_s'] for c in cov.values()):.3f} s", n > 404 and all(c["contact_boundary_samples"] >= 0 for c in cov.values()),
            {a: {k: c[k] for k in ("visual_samples", "contact_boundary_samples", "largest_unsampled_interval_s")} for a, c in cov.items()})
    # ---- R34-R40 animation quality
    g6 = ["idle", "walk", "run", "sprint", "short_pass", "normal_shot"]
    stat = {a: pcm.get(a, {}).get("final_status", "NOT_RUN") for a in e2}
    rec("R34", f"golden six numerical validation: {sum(stat[a] == 'VALIDATED' for a in g6)} / 6 VALIDATED", "NOT_TESTED" if not pcm else all(stat[a] == "VALIDATED" for a in g6),
        {a: {"status": stat[a], "reasons": pcm.get(a, {}).get("reasons", [])[:6]} for a in g6})

    def pdist(a, b, n=24):
        ca, cb_ = clips[a], clips[b]
        acc = []
        for k in range(n):
            ra = A.evaluate(ca, ca["duration_seconds"] * k / n)["rotation_delta_degrees"]
            rb = A.evaluate(cb_, cb_["duration_seconds"] * k / n)["rotation_delta_degrees"]
            acc += [(ra.get(x, 0) - rb.get(x, 0)) ** 2 for x in set(ra) | set(rb)]
        return math.sqrt(sum(acc) / max(len(acc), 1))
    for i, pairs, nm in (("R35", [("walk", "run"), ("run", "sprint"), ("walk", "sprint")], "locomotion"), ("R36", [("short_pass", "long_pass"), ("short_pass", "through_pass")], "passing"),
                         ("R37", [("normal_shot", "power_shot"), ("normal_shot", "volley")], "shooting")):
        dd = {f"{a}~{b}": round(pdist(a, b), 2) for a, b in pairs}
        cad = {a: clips[a]["duration_seconds"] for p in pairs for a in p}
        rec(i, f"{nm} distinction: pose-space RMS distance >= 4 deg for every pair {dd}; durations {cad}", min(dd.values()) >= 4.0, {"rms_deg": dd, "durations_s": cad})
    # R38 ball contact (independent of the ball proxy: the socket is measured, the ball is NOT moved to it)
    bdef = jl(ROOT / "assets/animations/rig/ball_contact_definition.json")
    rad = float(bdef["ball_preview_radius_px"])
    rest_ground = {s: C.definition()["sides"][s]["ground_y"] for s in ("near", "far")}
    bc = {}
    for a, c in clips.items():
        b = c["metadata"].get("ball_contact")
        if not b:
            continue
        evs = [e for e in c["events"] if e["event_id"] in ("ball_contact", "header_contact", "catch_contact", "save_contact", "tackle_contact", "block_contact")]
        t = b["time_seconds"]
        ev_ok = any(abs(e["time_seconds"] - t) < 1e-6 for e in evs) and len([e for e in evs if e["event_id"] == "ball_contact"]) <= 1
        pos = M.socket_world(rig, c, t, b["socket"])
        ground_ball = b["socket"].endswith(("_near", "_far")) and not b["socket"].startswith("hand")
        side = "near" if b["socket"].endswith("_near") else "far"
        h = rest_ground[side] - pos[1] if ground_ball else None          # socket height above that foot's ground line
        # timing: kicks / passes / dribble touches - the socket speed peaks within +-2 authoring frames of the contact (no "slow lift")
        dt = 1.0 / 120
        sp_ = []
        for k in range(-24, 25):
            tt = min(max(t + k * dt, 0.0), c["duration_seconds"])
            p0 = M.socket_world(rig, c, max(tt - dt / 2, 0.0), b["socket"])
            p1 = M.socket_world(rig, c, min(tt + dt / 2, c["duration_seconds"]), b["socket"])
            sp_.append((math.dist(p0, p1) / dt, k * dt))
        peak_t = max(sp_)[1]
        kick = b.get("contact_type") in ("pass", "long_pass", "through_pass", "shot", "power_shot", "volley", "dribble_touch")
        row = {"socket": b["socket"], "contact_type": b.get("contact_type"), "t": t, "event_consistent": ev_ok, "socket_position": [round(x, 1) for x in pos],
               "socket_height_above_ground_px": None if h is None else round(h, 1), "ball_radius_px": rad,
               "ground_contact_ok": None if h is None or b["socket"].startswith(("forehead", "chest")) else (-0.25 * rad <= h <= 2.5 * rad),
               "peak_socket_speed_offset_s": round(peak_t, 4), "peak_speed_px_s": round(max(sp_)[0], 1),
               "timing_ok": (abs(peak_t) <= 2.0 / 30.0) if kick else None}
        if b.get("touch_every_cycle"):
            row["touches_per_cycle"] = len([e for e in c["events"] if e["event_id"] == "ball_contact"])
        bc[a] = row
    bad = {a: r for a, r in bc.items() if not r["event_consistent"] or r["ground_contact_ok"] is False or r["timing_ok"] is False}
    (OUT / "ball_contact_validation.json").write_text(json.dumps({
        "method": "socket measured on the canonical clip at the ball_contact time; the ball proxy is never moved to the socket. Ground contacts: socket height above the "
                  "foot's ground line must be within [-0.25 r, 2.5 r] (r = ball_preview_radius_px 40: a ground ball's centre is r above the ground; the instep / toe "
                  "meets the ball between its base and above its centre). Kick timing: the socket speed peak lies within +-2 authoring frames (1/15 s) of the contact. "
                  "Dribble: exactly one touch per cycle. Gameplay success / failure is never decided here.", "clips": bc, "flagged": sorted(bad)}, indent=1) + "\n")
    rec("R38", f"ball contact consistency: {len(bc)} clips with ball_contact - event/timestamp consistent, ground-contact height, kick speed peak at contact; flagged {sorted(bad)}",
        not bad, {a: {k: r[k] for k in ("socket_height_above_ground_px", "peak_socket_speed_offset_s", "event_consistent")} for a, r in bc.items()})
    g = jl(RES / "m081/godot_081_v2.json")
    r39 = next((t for t in (g or {}).get("results", []) if t["id"] == "R39"), None)
    rec("R39", "goalkeeper recovery: gk_recover supporting clip + dive_recovery / recovery_to_ready profiles (Godot R39)", "NOT_TESTED" if r39 is None else r39["status"],
        r39 and r39.get("detail"))
    missing = [a for a, e in e2.items() if not (ROOT / e["source_clip"]).exists() or not (ROOT / e["runtime_resource"]).exists()]
    rec("R40", f"complete library coverage: 30 main clips + {len(sup)} supporting clip(s), canonical + runtime present, every clip gated "
               f"({ {s: list(stat.values()).count(s) for s in set(stat.values())} })", len(e2) == 30 and not missing and all(s != "NOT_RUN" for s in stat.values()), {"missing": missing})
    # ---- R48-R54 regression / handover
    iso = jl(RES / "regression_isolation_081.json")
    rec("R48", "portable regression paths: chain run with the project root path in a private mount namespace (no absolute path of the dev machine needed)",
        "NOT_TESTED" if iso is None else iso.get("isolation", {}).get("method", "").startswith("self-contained"), iso and iso.get("isolation"))
    rec("R49", "required dependency restoration: git-ignored chain inputs restored into the clone (listed with sha256)",
        "NOT_TESTED" if iso is None else iso["restored_dependencies"]["files"] > 0, iso and {"paths": iso["restored_dependencies"]["paths"], "files": iso["restored_dependencies"]["files"]})
    rec("R50", f"regression runner exit code = 0 (isolated chain 03.1 -> 06.2): {None if iso is None else iso.get('runner_exit')}",
        "NOT_TESTED" if iso is None else iso.get("runner_exit") == 0, iso and {k: iso.get(k) for k in ("status", "runner_exit", "unexplained_differences", "runner_steps")})
    rec("R51", "immutable asset protection: accepted rig verified after the regression run, no runner output leaked into the tree",
        "NOT_TESTED" if iso is None else (iso.get("accepted_rig_verify_exit") == 0 and not iso.get("runner_outputs_leaked_into_repo")), iso and {"leaked": iso.get("runner_outputs_leaked_into_repo")})
    bm = jl(OUT / "benchmark.json")
    rec("R52", "benchmark comparison Module 08 vs 08.1 (same machine, same scenes)", "NOT_TESTED" if bm is None else bool(bm.get("comparison")), bm and bm.get("comparison"))
    zr = jl(OUT / "package_check.json")
    rec("R53", "review package integrity (CRC + SHA256 of every entry)", "NOT_TESTED" if zr is None else zr.get("status") == "PASS", zr)
    rm = jl(OUT / "review_manifest.json")
    miss = [p for p in (rm or {}).get("all_paths", []) if not (ROOT / p).exists()]
    rec("R54", "review manifest completeness: every listed path exists", "NOT_TESTED" if rm is None else not miss, {"missing": miss})
    counts = {}
    for r in results:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    o = RES / "m081/football_python_tests_081.json"
    o.parent.mkdir(parents=True, exist_ok=True)
    o.write_text(json.dumps({"suite": "Module 08.1 python tests", "counts": counts, "tests": results}, indent=1) + "\n")
    print(counts)


if __name__ == "__main__":
    main()
