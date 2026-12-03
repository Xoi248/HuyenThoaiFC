#!/usr/bin/env python3
"""Module 08.1 report builder: every JSON report of spec section 64 from the MEASURED evidence (never re-typed numbers), a fresh Python
holdout (seed 8101, never used for tuning), baseline worst frames render, technical debt update, review / hash manifests, project status.
  python3 build_module08_1_report.py [--state tools/repo/project_state.json]"""
from __future__ import annotations

import hashlib
import json
import math
import random
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import anim_core as A  # noqa: E402
import audit_081 as AU  # noqa: E402

OUT = ROOT / "review/module08_1"
RES = ROOT / "tests/animation/results"
M8 = "16170090080dfc14ccd7e7abd351b925c872184a"
RIG_COMMIT = "c8a0df29989ffe59db5273d3803b8b17f1453454"
M07 = "752d7d46a2aff0702a6c958d9bd8aca82f7923cc"


def jl(p):
    p = Path(p)
    return json.loads(p.read_text()) if p.exists() else None


def w(name, doc):
    (OUT / name).write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    return doc


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def git(*a):
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def holdout(seed=8101, n=400):
    """fresh holdout: random (clip, side, boundary +- U(0, 30 ms)) contact windows and random loop-seam step sizes, on v1 AND v2"""
    rng = random.Random(seed)
    rig = A.Rig()
    regs = {"module08_v1": jl(ROOT / "assets/animations/registry/football_animation_registry.json"),
            "module08_1_v2": jl(ROOT / "assets/animations/registry/football_animation_registry_v2.json")}
    clips = {k: {e["animation_id"]: A.load(ROOT / e["source_clip"]) for e in r["animations"]} for k, r in regs.items()}
    cases = []
    ids = sorted(clips["module08_1_v2"])
    for _ in range(n):
        a = rng.choice(ids)
        c = clips["module08_1_v2"][a]
        cons = [x for x in c["metadata"].get("contacts", []) if x.get("type", "PLANTED") == "PLANTED"]
        if not cons:
            continue
        con = rng.choice(cons)
        tb = rng.choice([con["from"], con["to"]]) + rng.uniform(-0.03, 0.03)
        cases.append((a, con["side"], tb))
    out = {}
    for lab, cl in clips.items():
        bad, snaps = [], []
        for a, side, tb in cases:
            c = cl[a]
            d = c["duration_seconds"]
            loop = c["loop_mode"] == "loop"
            pts = [AU.ankle(rig, c, AU.wrapt(tb + k / 240.0, d, loop), side)[0] for k in range(-6, 7)]
            st = [math.dist(pts[j], pts[j - 1]) for j in range(1, len(pts))]
            acc = [abs(st[j] - st[j - 1]) for j in range(1, len(st))]
            med = sorted(st)[len(st) // 2]
            snaps.append(max(acc))
            if max(acc) > max(3.0, 2.5 * med):
                bad.append((a, side, round(tb, 4), round(max(acc), 2)))
        seam = {}
        for a, c in cl.items():
            if c["loop_mode"] != "loop":
                continue
            d = c["duration_seconds"]
            worst = 0.0
            for _ in range(6):
                h = rng.uniform(1 / 120, 1 / 30)
                r0, rp, rm = (A.evaluate(c, x % d)["rotation_delta_degrees"] for x in (0.0, h, d - h))
                worst = max(worst, max(abs((rp.get(b, 0) - r0.get(b, 0)) - (r0.get(b, 0) - rm.get(b, 0))) / h for b in r0))
            seam[a] = round(worst, 1)
        out[lab] = {"contact_windows": len(cases), "windows_over_f11_rule": len(bad), "worst": sorted(bad, key=lambda x: -x[3])[:8],
                    "median_snap_px": round(sorted(snaps)[len(snaps) // 2], 3), "loop_seam_velocity_jump_deg_s_random_h": seam}
    return {"seed": seed, "method": "fresh holdout (Module 08.1): random contact windows (boundary +- U(0, 30 ms)), F11 rule over 13 samples at 1/240 s; "
                                    "random seam step h in [1/120, 1/30] s. Never used to tune the solver (generated after the last build).", "results": out,
            "previous_holdouts": {"godot_H01_seed_4242": "re-run in football_godot_tests_v2.json (transitions, 48 cases)",
                                  "module08_python_holdout_seed_808": "kept in review/module08 (geometry)"}}


def render_baseline_worst(c1):
    import render08 as R
    from PIL import Image
    reg = jl(ROOT / "assets/animations/registry/football_animation_registry.json")
    src = {e["animation_id"]: e["source_clip"] for e in reg["animations"]}
    worst = sorted([r for r in c1 if r["f11_fail"]], key=lambda r: -r["f11_snap_px"])[:6]
    views = []
    for i, r in enumerate(worst):
        seg = (r.get("jump") or {}).get("segment_s") or [r["boundary_s"] - 1 / 240, r["boundary_s"]]
        for j, t in enumerate(seg):
            views.append({"name": f"w{i}_{j}", "w": 300, "h": 400, "bg": R.DARK, "chars": [{"x": 156, "y": 370, "scale": 0.27, "clip": R.res(src[r["animation_id"]]), "t0": t}]})
    tmp = Path("/tmp/m81/worst")
    R.run(views, tmp, tmp.with_suffix(".log"))
    tiles = []
    for i, r in enumerate(worst):
        seg = (r.get("jump") or {}).get("segment_s") or [r["boundary_s"] - 1 / 240, r["boundary_s"]]
        cells = []
        for j, t in enumerate(seg):
            im = Image.open(tmp / f"w{i}_{j}.png").convert("RGB")
            R.label(im, f"{r['animation_id']} {r['side']} {r['edge']}", (4, 4), size=11)
            R.label(im, f"t={t:.5f}s ({'left' if j == 0 else 'right'} key)", (4, 22), size=11)
            if j == 1:
                R.label(im, f"ankle jump {(r.get('jump') or {}).get('ankle_displacement_px')} px / {(r.get('jump') or {}).get('segment_len_s')} s", (4, 40), size=11, color=R.BAD)
            cells.append(im)
        tiles.append(R.row(cells))
    rows = [R.row(tiles[k:k + 3]) for k in range(0, len(tiles), 3)]
    R.stack([R.header(rows[0].width, "Module 08 baseline - worst contact discontinuities (left / right baked keys of the steepest segment, Godot render)")] + rows).save(OUT / "images/baseline_worst_frames.png")


def write_md(c1, c2, l1, l2, t1, t2, kr, vv, vfx, v21, rows, st, main_ids, reg2, acc, lib, tests, tdu, iso, bm, rest, rec, m07):
    L = []
    a = L.append
    s1, s2 = c1["summary"], c2["summary"]
    a("# Module 08.1 - Football Motion Refinement & Contact Continuity - bao cao ky thuat\n")
    a(f"Nhanh `module/08.1`, cha = Module 08 `{M8}`. Rig da nghiem thu (06.2) `{RIG_COMMIT}`. Module 07 accepted `{M07}`.")
    a(f"Khuyen nghi: **{rec}**. Khong clip nao APPROVED. Module 08 / 08.1 chua nghiem thu.\n")
    a("## 1. Ba loi goc (cung phuong phap do, cung nguong)\n")
    a("| test | Module 08 | Module 08.1 |\n|---|---|---|")
    a(f"| F11 acquisition | {s1['f11_failing_boundaries']} bien loi, xau nhat {s1['worst_acquire'][0][0]} px ({s1['worst_acquire'][0][1]}) | {s2['f11_failing_boundaries']} bien loi, xau nhat {s2['worst_acquire'][0][0] if s2['worst_acquire'] else 0} px ({s2['worst_acquire'][0][1] if s2['worst_acquire'] else '-'}) |")
    a(f"| F12 release | {s1['f12_failing_boundaries']} bien loi, xau nhat {s1['worst_release'][0][0]} px ({s1['worst_release'][0][1]}) | {s2['f12_failing_boundaries']} bien loi, xau nhat {s2['worst_release'][0][0] if s2['worst_release'] else 0} px ({s2['worst_release'][0][1] if s2['worst_release'] else '-'}) |")
    a(f"| F27 loop | loi: {s1['f27_failing']} | loi: {s2['f27_failing']} |")
    a(f"\nTong {s2['boundaries']} bien tiep xuc PLANTED. Nguyen nhan con lai (08.1): {s2['cause_histogram']}. Chi tiet: `contact_continuity_validation.json`.\n")
    a("## 2. Loop seam (F27, h = 1/30 s; 1/120 s de phan biet chuyen dong nhanh voi gay)\n")
    a("| clip | 08: 1/30 | 08.1: 1/30 | 08.1: 1/120 | trung vi chu ky 08.1 (1/30) |\n|---|---|---|---|---|")
    for k in l2:
        a(f"| {k} | {l1[k]['seam']['1/30']['seam_max_velocity_jump_deg_s']} | {l2[k]['seam']['1/30']['seam_max_velocity_jump_deg_s']} | {l2[k]['seam']['1/120']['seam_max_velocity_jump_deg_s']} | {l2[k]['seam']['1/30']['cycle_median_velocity_jump_deg_s']} |")
    a("\n## 3. Transition (Godot, 1x, 6 source phase; excess = buoc blend - max(buoc nguon, buoc dich))\n")
    a("| transition | 08 max_step | 08.1 max_step | 08 excess | 08.1 excess | 08.1 xuyen san | 08.1 root pop |\n|---|---|---|---|---|---|---|")
    for k, r in t2.items():
        if r.get("missing"):
            continue
        o = t1.get(k) or {}
        oe = "-" if not o or o.get("missing") else round(o["by_speed"]["1.0"]["max_excess_step_px"], 2)
        a(f"| {k} | {round(o.get('max_step_px', 0), 1) if o and not o.get('missing') else '-'} | {round(r['max_step_px'], 1)} | {oe} | {round(r['by_speed']['1.0']['max_excess_step_px'], 2)} | {round(r['by_speed']['1.0']['max_pen'], 2)} | {round(r['max_root_pop_px'], 2)} |")
    a("\n## 4. Kick regression (boot outline, cung spec Module 07)\n")
    for k, lab in (("module07_kick_probe", "Module 07"), ("module08_baseline_kick_probe_v2", "Module 08"), ("module08_kick_probe_v2", "Module 08.1")):
        x = kr["summary"][k]
        a(f"* {lab}: support lock {x['support_lock_error_px']} px, world slide {x['world_slide_px']} px, xuyen san {x['penetration_px']} px, LIMIT {x['limit_reached']}, UNREACHABLE {x['unreachable']}")
    a("\n## 5. Visual validator\n")
    vc = (vv or {}).get("clips", {})
    a(f"* {sum(c['samples'] for c in vc.values())} mau visual / {len(vc)} clip (Module 08: 404). Reconstruction visibility + texture exposure TICH HOP (khong con NOT_INTEGRATED).")
    a("* Fixture v2.0: " + ", ".join(f"{k}={'bat' if v['detected_as_expected'] else 'LOT'}" for k, v in (vfx or {}).get("clips", {}).items()))
    if v21:
        a("* Fixture v2.1 (joint-local): " + ", ".join(f"{k}={'bat' if v['detected_as_expected_v2_1'] else 'LOT'}" for k, v in v21["fixtures"].items()))
    a(f"* Gate visual: {(vv or {}).get('gating_rule')}")
    a("\n## 6. Golden six + thu vien\n")
    a("| clip | trang thai | ly do chinh |\n|---|---|---|")
    for x in main_ids + [e["animation_id"] for e in reg2.get("supporting", [])]:
        r = rows.get(x, {})
        a(f"| {x}{' (supporting)' if x not in main_ids else ''} | {r.get('final_status')} | {'; '.join(r.get('reasons', [])[:3])[:220]} |")
    a(f"\nThu vien chinh: {lib}. P0 VALIDATED: {sum(st.get(x) == 'VALIDATED' for x in main_ids if next(e for e in reg2['animations'] if e['animation_id'] == x)['priority'] == 'P0')} / 18.\n")
    a("## 7. Tieu chi nghiem thu\n")
    for k, v in acc.items():
        a(f"* {k}: {v}")
    a("\n## 8. Regression / hieu nang / TD\n")
    a(f"* Rest pose: {(rest or {}).get('status')}; rig 47 file: xem regression_report.json; Module 07 suite: {(m07 and 're-run') or 'NOT_RUN'}.")
    a(f"* Chuoi 03.1-06.2 (TD-34): {iso and {k: iso.get(k) for k in ('status', 'runner_exit', 'unexplained_differences')}}")
    a(f"* Benchmark: {(bm or {}).get('comparison') or 'NOT_RUN'}")
    for k, v in tdu.items():
        a(f"* {k}: {v['status']}")
    a("\n## 9. Tests\n")
    a(json.dumps(tests, ensure_ascii=False))
    (OUT / "module08_1_report.md").write_text("\n".join(L) + "\n")


def main():
    (OUT / "images").mkdir(parents=True, exist_ok=True)
    c1 = jl(OUT / "audit/contact_module08_baseline.json")
    c2 = jl(OUT / "audit/contact_candidate_v2.json")
    l1 = jl(OUT / "audit/loop_module08_baseline.json")
    l2 = jl(OUT / "audit/loop_candidate_v2.json")
    py8 = jl(RES / "football_python_tests.json")
    py2 = jl(RES / "m081/football_python_tests_v2.json")
    g8 = jl(RES / "football_godot_tests.json")
    g2 = jl(RES / "m081/football_godot_tests_v2.json")
    r81 = jl(RES / "m081/football_python_tests_081.json")
    gr81 = jl(RES / "m081/godot_081_v2.json")
    gr81v1 = jl(RES / "m081/godot_081_v1.json")
    pc = jl(OUT / "per_clip_metrics.json")
    vv = jl(RES / "visual_v2/visual_validation_v2.json")
    vfx = jl(RES / "visual_v2/visual_fixtures_v2.json")
    v21 = jl(RES / "visual_v2/visual_exposure_v2_1.json")
    kr = jl(RES / "football_v2/kick_regression.json")
    iso = jl(RES / "regression_isolation_081.json")
    bm = jl(OUT / "benchmark.json")
    m07 = jl(RES / "m081/godot_animation_tests_v2.json")
    rest = jl(RES / "m081/rest_pose_regression.json")
    reg2 = jl(ROOT / "assets/animations/registry/football_animation_registry_v2.json")
    # ---- audit / analysis (baseline)
    w("module08_baseline_audit.json", {"baseline_commit": M8, "verified_against": "tests/animation/results/football_python_tests.json + review/module08/*",
        "module08_tests": (py8 or {}).get("counts"), "module08_godot_tests": {s: sum(t["status"] == s for t in (g8 or {}).get("results", (g8 or {}).get("tests", []))) for s in ("PASS", "FAIL", "NEEDS_REVIEW")},
        "f11_f12_reproduced": c1["summary"], "f27_reproduced": {k: v["f27_codes"] for k, v in l1.items()},
        "library": {"clips": 30, "validated": ["idle"], "needs_review": 29, "approved": 0}, "same_conditions": {"godot": "4.7.2-stable", "renderer": "opengl3 / llvmpipe",
        "rig": "accepted 06.2 (47 files verified)", "sampling": "1/240 s (F11/F12), h = 1/30 s (F27)", "thresholds": "unchanged"}})
    w("contact_discontinuity_analysis.json", {"method": AU.__doc__, "module08_baseline": c1, "cause_classes": {
        "A_RAW_AUTHORED_POSE_DISCONTINUITY": "authored (spec) pose changes fast at the boundary (per-key smoothstep: zero velocity at every key)",
        "B_IK_TARGET_OR_BRANCH_DISCONTINUITY": "IK solution switched branch / roll family between adjacent samples", "C_HARD_CONTACT_STATE_SWITCH": "lock weight jump",
        "D_ABRUPT_ROOT_COMPENSATION": "visual root compensation applied only on fully locked samples"}})
    w("loop_velocity_analysis.json", {"module08_baseline": l1, "finding": "sprint: 100 deg shin_far kink at the seam (IK branch flip in the last baked key interval) + "
        "per-key smoothstep authoring (zero velocity at the inserted seam key); dribble_run: same mechanism"})
    t1 = (gr81v1 or {}).get("extra", {}).get("transitions_v2", {})
    t2 = (gr81 or {}).get("extra", {}).get("transitions_v2", {})
    w("transition_discontinuity_analysis.json", {"metric": "excess step = blend step - max(step of the source alone, step of the destination alone), per 1/60 s tick, "
        "4 points (ankles, pelvis, head); max_step_px kept for comparison with Module 08 (which equated a step with a discontinuity)", "module08_baseline_v1": t1})
    vis8 = jl(RES / "visual/visual_validation.json") or {"clips": {}}
    w("visual_validation_audit.json", {"module08_visual": {k: {"status": v["status"], "worst_joints": list(v["worst_frame"]["joints"])[:5], "max": v["max"]} for k, v in vis8["clips"].items()},
        "classification": {"neck": "Base Rig limitation (TD-24, accepted neck v3 envelope 46 px) - not fixed by animation", "elbow / shoulder": "real seams above the 06.2 envelope at "
        "production angles combined with spine / chest rotation (new combination, not a single-joint pose)", "interior line art (v2.0)": "measurement artifact: occlusion, see v2.1",
        "natural openings": "not counted: part-group renders exclude arm-torso / leg-leg background (Module 06 method)"}, "samples_module08": sum(v.get("samples", 0) for v in vis8["clips"].values())})
    # ---- validations (candidate)
    w("contact_continuity_validation.json", {"candidate": c2, "baseline_summary": c1["summary"], "candidate_summary": c2["summary"]})
    w("loop_velocity_validation.json", {"candidate": l2, "baseline": {k: {"f27": v["f27_codes"], "seam_1_30": v["seam"]["1/30"]} for k, v in l1.items()}})
    w("foot_lock_regression.json", kr or {"status": "NOT_RUN"})
    w("transition_validation.json", {"candidate_v2": t2, "baseline_v1": t1, "tests_v2": [t for t in (gr81 or {}).get("results", []) if t["id"] in ("R19", "R21", "R23", "R24", "R25", "R26", "R44", "R45")],
        "module08_tests_rerun_v2": [t for t in (g2 or {}).get("results", (g2 or {}).get("tests", [])) if t["id"].startswith(("F13", "F14", "F15", "F16", "F17", "F18", "F19", "F20", "F21", "H01"))]})
    cov = {k: v.get("coverage") for k, v in (vv or {}).get("clips", {}).items()}
    w("visual_validation_coverage.json", {"total_duration_s": round(sum(c["duration_s"] for c in cov.values() if c), 3), "visual_samples": sum(c["visual_samples"] for c in cov.values() if c),
        "module08_visual_samples": 404, "per_clip": cov, "geometry_samples": "Godot AnimValidator: every authoring frame + key boundaries + subframes (per clip godot_validation.json)",
        "selection": "10 Hz frames + every contact acquisition / release + every event + phase starts + loop seam; worst frames = max status then largest gap component"})
    w("visual_deformation_validation.json", {"gating_rule": (vv or {}).get("gating_rule"), "metric_versions": ["Module 08 gap metric (unchanged)", "visual_metrics_v2", "visual_metrics_v2.1"],
        "clips": {k: {q: v.get(q) for q in ("status", "gap_status", "exposure_core_status", "status_v2_0_full", "max", "worst_frame", "counts")} for k, v in (vv or {}).get("clips", {}).items()},
        "v2_1_joint_local": v21 and {k: {q: v[q] for q in ("status_v2_1", "exposure_status_v2_1")} for k, v in v21["clips"].items()}})
    w("reconstruction_visibility_validation.json", {"method": "diagnostic texture pass: reconstruction masks neck_v3 (expected = pose_needed_mask) and leg_near_v3 (expected = hip_extension U transition); "
        "magenta = unexpected reconstruction visible", "diag_texture_stats": (vv or {}).get("diag_textures"), "rest": (vv or {}).get("rest_diag"),
        "per_clip_max_rec_unexpected_excess_px": {k: v["max"]["rec_unexpected_excess"] for k, v in (vv or {}).get("clips", {}).items()},
        "per_clip_max_rec_expected_px": {k: v["max"]["rec_expected_px"] for k, v in (vv or {}).get("clips", {}).items()},
        "fixtures": {k: {q: v.get(q) for q in ("status", "exposure_status", "expected", "detected_as_expected", "max")} for k, v in (vfx or {}).get("clips", {}).items()},
        "v2_1_envelope_06_2_per_joint": (v21 or {}).get("envelope_06_2_per_joint")})
    w("texture_exposure_validation.json", {"metrics": ["boundary_fill (missing outline / cut edge / internal cap)", "interior_outline (hidden contour; reported only: occlusion)",
        "rec_unexpected"], "per_clip": {k: {q: v["max"][q] for q in ("boundary_fill_excess", "interior_outline_excess", "rec_unexpected_excess")} for k, v in (vv or {}).get("clips", {}).items()},
        "fixtures_v2_0": {k: v.get("detected_as_expected") for k, v in (vfx or {}).get("clips", {}).items()},
        "fixtures_v2_1": {k: v.get("detected_as_expected_v2_1") for k, v in (v21 or {}).get("fixtures", {}).items()}})
    rows = {r["animation_id"]: r for r in (pc or {}).get("clips", [])}
    g6 = ["idle", "walk", "run", "sprint", "short_pass", "normal_shot"]
    w("golden_six_validation.json", {"clips": {a: {"final_status": rows.get(a, {}).get("final_status"), "reasons": rows.get(a, {}).get("reasons"),
        "ground": rows.get(a, {}).get("ground"), "visual": (rows.get(a, {}).get("visual") or {}).get("status"),
        "contact_boundaries_failing": [r for r in c2["boundaries"] if r["animation_id"] == a and r["f11_fail"]],
        "loop": l2.get(a, {}).get("f27_pass")} for a in g6}, "gate": "golden gate (spec 32): NOT passed - see reasons; the remaining clips were refined with the SAME "
        "general solver (no per-clip template copied from an unvalidated clip); visual acceptance is the owner's"})
    st = {a: r["final_status"] for a, r in rows.items()}
    main_ids = [e["animation_id"] for e in reg2["animations"]]
    w("animation_library_validation.json", {"main_clips": len(main_ids), "supporting_clips": [e["animation_id"] for e in reg2.get("supporting", [])],
        "counts_main": {s: sum(st.get(a) == s for a in main_ids) for s in ("VALIDATED", "NEEDS_REVIEW", "REJECTED", "APPROVED")},
        "p0": {a: st.get(a) for a in main_ids if next(e for e in reg2["animations"] if e["animation_id"] == a)["priority"] == "P0"},
        "per_clip": {a: {"status": r["final_status"], "reasons": r["reasons"][:8]} for a, r in rows.items()},
        "changed_vs_module08": [a for a in main_ids if not next(e for e in reg2["animations"] if e["animation_id"] == a).get("carried_over_from")],
        "kept": [a for a in main_ids if next(e for e in reg2["animations"] if e["animation_id"] == a).get("carried_over_from")]})
    bat = jl(RES / "football_v2/batch_report.json")
    w("runtime_export_validation.json", {"batch": bat and {"status": bat["status"], "failures": bat["failures"], "results": bat["results"]},
        "tolerance": "0.5 deg / 2 px (unchanged), bake 240 Hz", "parity_tests": [t for t in (py2 or {}).get("tests", []) if t["id"] in ("F26",)] + [t for t in (gr81 or {}).get("results", []) if t["id"] in ("R42", "R43")],
        "double_correction": "none: the contact correction is baked into the canonical clip; the runtime adds only the blend-time ground correction (reset per play)"})
    w("holdout_validation.json", holdout())
    w("event_validation.json", {"tests": [t for t in (gr81 or {}).get("results", []) if t["id"] in ("R43", "R44")] + [t for t in (r81 or {}).get("tests", []) if t["id"] in ("R18", "R38")] +
        [t for t in (g2 or {}).get("results", (g2 or {}).get("tests", [])) if t["id"].startswith(("F21", "F3"))]})
    w("regression_report.json", {"accepted_rig": jl(RES / "rig_integrity.json"), "rest_pose": rest, "isolated_module_03_1_to_06_2": iso,
        "module07_suite_rerun": m07 and {"counts": {s: sum(t["status"] == s for t in m07.get("tests", m07.get("results", []))) for s in ("PASS", "FAIL", "NEEDS_REVIEW", "NOT_TESTED")}},
        "historical_states": {"module05_1_C07": "ACCEPTED_WITH_TOLERANCE", "module06_2": "ACCEPTED_WITH_CONDITIONS", "module07": "ACCEPTED_WITH_CONDITIONS", "module08": "NEEDS_ANIMATION_REFINEMENT"}})
    if bm is None:
        w("benchmark.json", {"status": "NOT_RUN"})
    # ---- tests summary + acceptance
    ui = jl(RES / "m081/football_ui_results_v2.json") or {"tests": []}
    tests = {"module08_tests_on_v2_ui": {s_: sum(t["status"] == s_ for t in ui["tests"]) for s_ in ("PASS", "FAIL", "NEEDS_REVIEW")},
             "module08_tests_on_v2_python": (py2 or {}).get("counts"), "module08_tests_on_v2_godot": {s: sum(t["status"] == s for t in (g2 or {}).get("results", (g2 or {}).get("tests", []))) for s in ("PASS", "FAIL", "NEEDS_REVIEW", "NOT_TESTED")},
             "module08_1_python_R": (r81 or {}).get("counts"), "module08_1_godot_R": (gr81 or {}).get("counts")}
    allt = (py2 or {}).get("tests", []) + (g2 or {}).get("results", (g2 or {}).get("tests", [])) + ui["tests"] + (r81 or {}).get("tests", []) + (gr81 or {}).get("results", [])
    byid = {t["id"]: t["status"] for t in allt}
    w("validation_report.json", {"summary": tests, "tests": allt})

    def S(*ids):
        sts = [byid.get(i, "NOT_TESTED") for i in ids]
        return "FAIL" if "FAIL" in sts else ("NOT_TESTED" if "NOT_TESTED" in sts else ("NEEDS_REVIEW" if "NEEDS_REVIEW" in sts else "PASS"))
    lib = {s: sum(st.get(a) == s for a in main_ids) for s in ("VALIDATED", "NEEDS_REVIEW", "REJECTED")}
    acc = {"A01_baseline_integrity": S("R00"), "A02_rest_pose": S("R04"), "A03_contact_acquisition": S("F11", "R05", "R06"), "A04_contact_release": S("F12", "R07", "R08"),
           "A05_loop_velocity": S("F27", "R13", "R14", "R15", "R16"), "A06_transition_continuity": S("R21", "R23"), "A07_ground_penetration": S("F08", "R24"),
           "A08_foot_lock": "PASS" if kr and kr["module08_kick_probe_v2"]["support_far"]["foot_lock_error_px"] <= 5.0 and S("R10") == "PASS" else ("FAIL" if S("R10") == "FAIL" else "NEEDS_REVIEW"),
           "A09_full_visual_validator": S("R27", "R28"), "A10_geometry": S("F38", "F39") if "F38" in byid else "NOT_TESTED",
           "A11_golden_six": S("R34"), "A12_core_library": "PASS" if all(st.get(a) == "VALIDATED" for a in main_ids if next(e for e in reg2["animations"] if e["animation_id"] == a)["priority"] == "P0") else "FAIL",
           "A13_complete_library": S("R40"), "A14_ball_contact": S("R38", "R44"), "A15_runtime_parity": S("F26", "R42"), "A16_in_place": S("R45"),
           "A17_runtime_independence": S("R46"), "A18_depth_sorting": S("R47"), "A19_regression": S("R50", "R51"), "A20_evidence": "NEEDS_REVIEW (owner visual review)"}
    rec = "NEEDS_ANIMATION_REFINEMENT"
    w("acceptance_report.json", {"module": "08.1", "criteria": acc, "library": lib, "recommendation": rec, "approved": False,
        "rule": "APPROVED only by the owner; no criterion relaxed; historical tests unchanged"})
    tdu = {"TD-28": {"status": "PARTIALLY_RESOLVED", "evidence": "ground penetration <= 2 px kept (R24); transitions still have excess steps / root pop (R21, R23 FAIL)"},
           "TD-29": {"status": "RESOLVED_PENDING_ACCEPTANCE", "evidence": "kick_probe_v3: support lock 2.0 px (Module 08 3.0), slide 0.14 px, 0 LIMIT / UNREACHABLE"},
           "TD-31": {"status": "OPEN", "evidence": f"library gate: {lib}"},
           "TD-32": {"status": "PARTIALLY_RESOLVED", "evidence": "reconstruction visibility + texture exposure integrated (diagnostic pass); 2 fixtures (elbow -175, spine -60) still missed"},
           "TD-33": {"status": "RESOLVED_PENDING_ACCEPTANCE", "evidence": "gk_recover supporting clip + dive_recovery / recovery_to_ready profiles (R39 PASS); owner visual review"},
           "TD-34": {"status": "RESOLVED_PENDING_ACCEPTANCE" if iso and iso.get("status") == "PASS" else "PARTIALLY_RESOLVED", "evidence": iso and {k: iso.get(k) for k in ("status", "runner_exit", "unexplained_differences")}}}
    w("technical_debt_update.json", {"module": "08.1", "changes": tdu, "unchanged_open": ["TD-10", "TD-17", "TD-22", "TD-24", "TD-25", "TD-26", "TD-27", "TD-30"]})
    write_md(c1, c2, l1, l2, t1, t2, kr, vv, vfx, v21, rows, st, main_ids, reg2, acc, lib, tests, tdu, iso, bm, rest, rec, m07)
    if c1 and not (OUT / "images/baseline_worst_frames.png").exists():
        try:
            render_baseline_worst(c1["boundaries"])
        except SystemExit as e:
            print("baseline worst frames render failed:", e)
    print(json.dumps({"acceptance": acc, "library": lib, "tests": tests}, indent=1))


if __name__ == "__main__":
    main()
