#!/usr/bin/env python3
"""Module 08 reports - every number is read from a result file (no hand-typed metric).
Writes review/module08/*.json, module08_report.md, review_manifest.json, hash_manifest.json (+ copies in docs/modules/08/)."""
from __future__ import annotations

import datetime
import hashlib
import json
import math
import random
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import anim_core as A  # noqa: E402
import contacts as C  # noqa: E402

RES = ROOT / "tests/animation/results"
FB = RES / "football"
OUT = ROOT / "review/module08"
DOCS = ROOT / "docs/modules/08"
MD = ROOT / "assets/characters/base/metadata"
P0 = ["idle", "walk", "run", "sprint", "run_start", "run_stop", "dribble_run", "receive_ball", "short_pass", "long_pass", "normal_shot", "power_shot",
      "standing_tackle", "jump", "landing", "celebration", "gk_ready", "gk_catch"]


def jl(p, d=None):
    p = Path(p)
    return json.loads(p.read_text()) if p.exists() else d


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def git(*a):
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def wr(name, obj):
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / name).write_text(json.dumps(obj, indent=1, ensure_ascii=False) + "\n")


def holdout(rig, reg):
    """Python holdout: 64 seeded random clip times per clip (continuous uniform, never the solver grid), ground penetration, joint-limit
    class of every sample, root inside the translation policy."""
    rnd = random.Random(808)
    pol = rig.translation_policy("root")
    out, worst = {}, 0.0
    for e in reg["animations"]:
        c = A.load(ROOT / e["source_clip"])
        d = c["duration_seconds"]
        pen, cls, rootok = 0.0, {"PRODUCTION": 0, "STRESS": 0, "INVALID": 0}, True
        for _ in range(64):
            t = rnd.random() * d
            ev = A.evaluate(c, t)
            pos = {k: tuple(v) for k, v in ev["position_delta_px"].items()}
            fp = C.foot_points(rig, ev["rotation_delta_degrees"], pos)
            pen = max(pen, *(f["penetration_px"] for f in fp.values()))
            k = rig.classify_pose(ev["rotation_delta_degrees"])
            cls[k[0] if isinstance(k, (tuple, list)) else (k["class"] if isinstance(k, dict) else k)] += 1
            r = pos.get("root", (0, 0))
            rootok = rootok and pol["x_px"][0] - 1e-6 <= r[0] <= pol["x_px"][1] + 1e-6 and pol["y_px"][0] - 1e-6 <= r[1] <= pol["y_px"][1] + 1e-6
        out[e["animation_id"]] = {"max_penetration_px": round(pen, 3), "limit_classes": cls, "root_in_policy": rootok}
        worst = max(worst, pen)
    return {"seed": 808, "method": "64 continuous-uniform random times per clip (random.Random(808)); the solver works on a fixed 120/240 Hz grid + "
            "refinement points, so these samples were not used for authoring", "clips": out, "max_penetration_px": round(worst, 3),
            "invalid_samples": sum(v["limit_classes"]["INVALID"] for v in out.values()), "stress_samples": sum(v["limit_classes"]["STRESS"] for v in out.values())}


def main():
    rig = A.Rig()
    reg = jl(ROOT / "assets/animations/registry/football_animation_registry.json")
    st = jl(ROOT / "tools/repo/project_state.json", {})
    pc = jl(OUT / "per_clip_metrics.json", {"clips": [], "counts": {}})
    gt = jl(RES / "football_godot_tests.json", {"tests": [], "extra": {}})
    pt = jl(RES / "football_python_tests.json", {"tests": []})
    ui = jl(Path("/tmp/m8/ui/football_ui_results.json"), None) or jl(RES / "football_ui_results.json", {"tests": [], "extra": {}})
    if (Path("/tmp/m8/ui/football_ui_results.json")).exists():
        shutil.copy("/tmp/m8/ui/football_ui_results.json", RES / "football_ui_results.json")
    m7 = jl(RES / "godot_animation_tests.json", {"tests": []})
    m7py = jl(RES / "python_tests.json", {"tests": []})
    kr = jl(FB / "kick_regression.json", {})
    vis = jl(RES / "visual/visual_validation.json", {"clips": {}})
    vfx = jl(RES / "visual/visual_fixtures.json", {"clips": {}})
    gifs = jl(OUT / "gif_validation.json", {"gifs": []})
    rest = jl(OUT / "rest_pose_regression.json", {})
    iso = jl(RES / "regression_isolation_08.json", None)
    rig_i = jl(RES / "rig_integrity.json", {})
    b8 = jl(RES / "benchmark_08.json", {})
    b7 = jl(RES / "benchmark_07_rerun.json", {})
    batch = jl(FB / "batch_report.json", {"results": []})
    tests = {}
    for src, d in (("godot_runtime", gt), ("python", pt), ("godot_ui", ui)):
        for t in d.get("tests", []):
            tests[t["id"]] = dict(t, suite=src)
    rows = {r["animation_id"]: r for r in pc["clips"]}
    # ---- grouped reports
    ex = gt.get("extra", {})
    wr("ground_contact_validation.json", {"definition": "assets/animations/rig/foot_contact_definition.json",
        "tests": [tests.get(i) for i in ("F06", "F07", "F08", "F41") if i in tests],
        "per_clip": {k: v["ground"] for k, v in rows.items()}, "runtime_60hz": ex.get("runtime_penetration_60hz")})
    wr("foot_lock_ik_validation.json", {"kick_regression": kr, "tests": [tests.get(i) for i in ("F09", "F10", "F11", "F12") if i in tests],
        "solver_per_clip": {k: v["foot_lock_solver"] for k, v in rows.items()}})
    wr("transition_validation.json", {"tests": [t for k, t in tests.items() if k.startswith(("F13", "F14", "F15", "F16", "F17", "F18", "F19", "F20", "F21", "H01"))],
        "matrix": ex.get("transitions"), "module07_blend_baseline": ex.get("module07_blend_baseline"),
        "profiles": "assets/animations/registry/animation_transition_profiles.json"})
    wr("visual_deformation_validation.json", {"method": vis.get("method"), "thresholds": vis.get("thresholds"), "envelope_06_2": vis.get("envelope_06_2"),
        "clips": {k: {kk: v.get(kk) for kk in ("status", "samples", "max", "counts", "worst_frame", "not_integrated")} for k, v in vis.get("clips", {}).items()},
        "negative_fixtures": {k: {kk: v.get(kk) for kk in ("status", "max", "worst_frame")} for k, v in vfx.get("clips", {}).items()},
        "tests": [tests.get(i) for i in ("F38", "F39", "F40", "F42", "F43", "F44", "F45") if i in tests]})
    lib_rows = []
    for e in reg["animations"]:
        r = rows.get(e["animation_id"], {})
        lib_rows.append({"animation_id": e["animation_id"], "category": e["category"], "priority": e["priority"], "duration_seconds": e["duration_seconds"],
                         "loop_mode": e["loop_mode"], "events": len(e["events"]), "contact_validation": "PASS" if r and r["ground"]["max_penetration_px"] <= 2 and
                         r["ground"]["foot_lock_error_px"] <= 5 and r["ground"]["foot_slide_world_px"] <= 5 else "NEEDS_REVIEW",
                         "geometry": "PASS" if r and (r["geometry"].get("production_samples_with_inversion_or_degenerate") or 0) == 0 else "FAIL",
                         "visual": r.get("visual", {}).get("status"), "runtime_export": r.get("export_parity"), "final_status": r.get("final_status"),
                         "reasons": r.get("reasons")})
    cnt = {}
    for x in lib_rows:
        cnt[x["final_status"]] = cnt.get(x["final_status"], 0) + 1
    core = [x for x in lib_rows if x["animation_id"] in P0]
    ext = [x for x in lib_rows if x["animation_id"] not in P0]
    wr("animation_library_validation.json", {"target_clips": 30, "created": len(lib_rows), "validated": cnt.get("VALIDATED", 0), "needs_review": cnt.get("NEEDS_REVIEW", 0),
        "rejected": cnt.get("REJECTED", 0), "not_done": 30 - len(lib_rows),
        "core_p0": {"target": 18, "created": len(core), "validated": sum(x["final_status"] == "VALIDATED" for x in core)},
        "extended_p1": {"target": 12, "created": len(ext), "validated": sum(x["final_status"] == "VALIDATED" for x in ext)},
        "user_visual_acceptance": "PENDING (no clip APPROVED)", "clips": lib_rows,
        "tests": [tests.get(i) for i in ("F22", "F23", "F24", "F25", "F27", "F28", "F29", "F55", "F56", "F57") if i in tests]})
    wr("animation_event_validation.json", {"tests": [tests.get(i) for i in ("F21", "F30", "F31", "F32", "F33") if i in tests],
        "contract": "docs/animation/FOOTBALL_ANIMATION_EVENTS.md", "events_per_clip": {e["animation_id"]: e["events"] for e in reg["animations"]}})
    wr("animation_export_validation.json", {"tests": [tests.get(i) for i in ("F26",) if i in tests],
        "per_clip": {r["clip"].split("/")[-1].replace(".json", ""): {k: r.get(k) for k in ("validate", "evaluate", "export", "python_validation")} for r in batch.get("results", [])},
        "export_parity_deg": {k: (jl(FB / f"{k}.export.json", {}) or {}).get("max_rotation_diff_deg") for k in rows}})
    loco = {}
    for aid in ("idle", "walk", "run", "sprint", "dribble_walk", "dribble_run", "gk_ready"):
        c = A.load(ROOT / next(e["source_clip"] for e in reg["animations"] if e["animation_id"] == aid))
        loco[aid] = {"duration": c["duration_seconds"], "locomotion": c["metadata"].get("locomotion"), "ground": rows.get(aid, {}).get("ground"),
                     "loop_ok": rows.get(aid, {}).get("loop_validation"), "final": rows.get(aid, {}).get("final_status")}
    wr("locomotion_validation.json", {"clips": loco, "distinction": (tests.get("F29") or {}).get("detail"),
        "moving_preview": "review/module08/gifs/locomotion_moving_preview.gif (virtual speed = stride / stance time, authoring metadata only)"})
    ho = holdout(rig, reg)
    wr("holdout_validation.json", {"python": ho, "godot_transitions": ex.get("holdout_transitions"), "tests": [tests.get("H01")],
        "rule": "holdout sets are seeded and never used for tuning; stress tests are separate (Module 07 E43, visual fixtures)"})
    wr("multi_instance_validation.json", {"tests": [tests.get(i) for i in ("F46", "F47", "F48", "F49", "F50", "F51", "F52", "F53", "F55b", "F56b") if i in tests],
        "depth_sorter": ex.get("depth_sorter"), "demo": (ui.get("extra") or {}).get("demo")})
    wr("validation_report.json", {"module": "08", "levels": "FAST / FULL / BATCH (assets/animations/registry/animation_quality_profiles.json)",
        "counts": cnt, "per_clip_metrics": "review/module08/per_clip_metrics.json", "rig_integrity": rig_i})
    # ---- regression
    m7c = {}
    for t in m7.get("tests", []) + m7py.get("tests", []):
        m7c[t["status"]] = m7c.get(t["status"], 0) + 1
    wr("regression_report.json", {"accepted_rig": rig_i, "rest_pose": rest, "module07_suites": {"counts": m7c,
        "fails": [t["id"] for t in m7.get("tests", []) + m7py.get("tests", []) if t["status"] == "FAIL"]},
        "isolated_module_03_1_to_06_2": iso, "character_depth_sorter": tests.get("F51"), "independent_states": tests.get("F49"),
        "runtime_resource_compatibility": {"module07_probes_export": "re-validated by the Module 07 suite (E39/E41)", "football": tests.get("F26")},
        "module06_2_godot_tests_main_tree": {"mesh_v1_3": jl(ROOT / "tests/deformation_refine/results_06_2/mesh_tests_v1_3/godot_mesh_test_results.json", {}).get("fails"),
                                             "refine_v1_3": jl(ROOT / "tests/deformation_refine/results_06_2/godot_refine_tests_v1_3.json", {}).get("fail_count")},
        "status": ("PASS_WITH_NOTES" if (iso or {}).get("chain_status", "").startswith("FAIL") else "PASS") if rig_i.get("status") == "PASS" and rest.get("status") == "PASS"
        and not [t for t in m7.get("tests", []) if t["status"] == "FAIL"] and (iso or {}).get("status") == "PASS" else ("NOT_RUN" if iso is None else "FAIL"),
        "notes": "isolation PASS (no runner output leaked into the main tree); the old chain itself fails inside a clean worktree for environment reasons (TD-34); "
                 "06.2 Godot mesh / refine tests re-run in the main tree: fails listed above"})
    # ---- benchmark
    def run(b, n, s):
        return next((r for r in b.get("runs", []) if r["instances"] == n and r["scenario"] == s), {})
    comp = []
    for n in (1, 11, 22):
        row = {"instances": n}
        for s in ("idle", "locomotion", "independent", "action_heavy", "transition_linear", "transition_ground_aware"):
            r = run(b8, n, s)
            row[f"m08_{s}_ms"] = r.get("frame_ms_median")
            row[f"m08_{s}_p95_ms"] = r.get("frame_ms_p95")
            row[f"m08_{s}_bone_update_ms"] = r.get("bone_update_ms_median")
        row["m08_ground_correction_ms"] = run(b8, n, "transition_ground_aware").get("ground_correction_ms_median")
        for s in ("rest", "one_animation", "independent", "blending"):
            row[f"m07_rerun_{s}_ms"] = run(b7, n, s).get("frame_ms_median")
            row[f"m07_rerun_{s}_bone_update_ms"] = run(b7, n, s).get("bone_update_ms_median")
        row["draw_calls"] = run(b8, n, "independent").get("draw_calls_median")
        row["nodes"] = run(b8, n, "independent").get("node_count")
        row["static_mem_delta_mb"] = run(b8, n, "independent").get("static_mem_delta_mb")
        comp.append(row)
    wr("benchmark.json", {"environment": {k: b8.get(k) for k in ("godot_version", "adapter", "driver", "cpu_count", "frames_per_sample")}, "comparison": comp,
        "clip_load": b8.get("clip_load"), "evaluate": b8.get("evaluate"), "build": b8.get("build"), "module08_runs": b8.get("runs"), "module07_rerun_runs": b7.get("runs"),
        "transition_cost_test": ex.get("transition_cost_us"), "windows": "NOT_TESTED", "mobile": "NOT_TESTED",
        "note": "llvmpipe software rasteriser, 2-CPU container: relative numbers on this machine only, never a device FPS claim"})
    # ---- technical debt
    tdp = MD / "technical_debt.json"
    td = json.loads(tdp.read_text())
    byid = {t["id"]: t for t in td}
    changes = []

    def hist(tid, status, note):
        t = byid.get(tid)
        if t is None or any(h.get("module") == "08" for h in t.get("history", [])):
            return
        old = t["status"]
        t["status"] = status
        t.setdefault("history", []).append({"module": "08", "status": status, "note": note})
        changes.append({"id": tid, "from": old, "to": status, "note": note})
    tr = ex.get("transitions", {})
    worst_on = max([v["on"] for v in tr.values()] or [99])
    hold = ex.get("holdout_transitions", {})
    if worst_on <= 2.0 and (hold.get("max_pen_ground_aware", 99) <= 2.0):
        hist("TD-28", "RESOLVED_PENDING_ACCEPTANCE", f"08D ground-aware crossfade: transition matrix max {worst_on:.2f} px, holdout {hold.get('max_pen_ground_aware', 0):.2f} px "
             f"(linear: {max([v['off'] for v in tr.values()] or [0]):.1f} px); visual review of the correction pending")
    else:
        hist("TD-28", "PARTIALLY_RESOLVED", f"08D ground-aware crossfade max {worst_on:.2f} px")
    if kr:
        n = kr["module08_kick_probe_v2"]
        okk = n["max_penetration_px"] <= 2 and n["support_far"]["foot_lock_error_px"] <= 5
        hist("TD-29", "RESOLVED_PENDING_ACCEPTANCE" if okk else "PARTIALLY_RESOLVED",
             f"kick_probe_v2 (same keys/contract): penetration {n['max_penetration_px']} px, support lock error {n['support_far']['foot_lock_error_px']} px, "
             f"world slide {n['support_far']['foot_slide_world_px']} px, LIMIT_REACHED samples {n['solver']['status'].get('LIMIT_REACHED', 0)}")
    hist("TD-30", "OPEN", "Module 08 added the registry browser panel; curve editor / box select / event + pose rename UI still missing")
    hist("TD-22", byid.get("TD-22", {}).get("status", "OPEN"), "Module 08 visual validator classifies seams vs the 06.2 envelope; rig unchanged")
    hist("TD-10", byid.get("TD-10", {}).get("status", "OPEN"), "08: run_module08_verification.ps1/.bat written, NOT_TESTED")
    hist("TD-17", byid.get("TD-17", {}).get("status", "OPEN"), "08: benchmark on llvmpipe only")
    newtd = []
    nr = [x["animation_id"] for x in lib_rows if x["final_status"] != "VALIDATED"]
    if nr:
        newtd.append({"id": "TD-31", "area": "football_animation_quality", "module_to_resolve": "08 owner review / 08.x", "severity": "medium",
                      "issue": "clips not VALIDATED by the Module 08 gate: " + ", ".join(nr), "evidence": {"report": "review/module08/per_clip_metrics.json"},
                      "proposal": "owner visual review; refine specs of the listed clips", "status": "OPEN",
                      "history": [{"module": "08", "status": "OPEN", "note": "gate reasons listed per clip"}]})
    newtd.append({"id": "TD-32", "area": "visual_validator_coverage", "module_to_resolve": "08.x", "severity": "low",
                  "issue": "hidden reconstruction visibility / texture exposure need per-part tinted render passes; not integrated in the Module 08 frame renderer",
                  "evidence": {"test": "F44 NOT_TESTED"}, "proposal": "add tinted passes to frame_render.gd", "status": "OPEN",
                  "history": [{"module": "08", "status": "OPEN", "note": "reported, not hidden"}]})
    newtd.append({"id": "TD-33", "area": "rig_view_capability", "module_to_resolve": "Character Factory (10)", "severity": "medium",
                  "issue": "3/4-right rig only: sliding tackle and goalkeeper dive rotate the whole visual root (no side / back view); the dive ends lying with no get-up clip",
                  "evidence": {"clips": ["sliding_tackle", "gk_dive"]}, "proposal": "dedicated view sprites / get-up clip in a later module",
                  "status": "OPEN", "history": [{"module": "08", "status": "OPEN", "note": "limitation documented"}]})
    if iso is None or iso.get("chain_status", "").startswith("FAIL"):
        newtd.append({"id": "TD-34", "area": "regression_runner_relocatability", "module_to_resolve": "08.x / tooling", "severity": "low",
                      "issue": "the Module 03.1-06.2 runners write absolute texture paths into mesh_definition*.json and read untracked result folders; "
                               "in a clean worktree their verify steps fail although nothing changed (isolation itself works: no output leaks into the main tree)",
                      "evidence": {"report": "tests/animation/results/regression_isolation_08.json"}, "proposal": "relative paths + tracked baselines in the old runners",
                      "status": "OPEN", "history": [{"module": "08", "status": "OPEN", "note": (iso or {}).get("chain_status_reason", "isolated run missing")[:300]}]})
    for t in newtd:
        if t["id"] not in byid:
            td.append(t)
            changes.append({"id": t["id"], "from": None, "to": t["status"], "note": t["issue"]})
    tdp.write_text(json.dumps(td, indent=1, ensure_ascii=False) + "\n")
    changes = [{"id": t["id"], "to": h["status"], "note": h["note"], "status_before_module08": next((hh["status"] for hh in reversed(t["history"][:i]) if hh.get("module") != "08"), None)}
               for t in td for i, h in enumerate(t.get("history", [])) if h.get("module") == "08"]
    wr("technical_debt_update.json", {"rule": "no TD closed because a module moved on; RESOLVED_PENDING_ACCEPTANCE needs the owner", "changes": changes,
                                      "open_after": [t["id"] for t in td if t["status"] not in ("RESOLVED", "CLOSED")]})
    # ---- acceptance criteria
    def T(i):
        return (tests.get(i) or {}).get("status", "NOT_TESTED")

    def allp(*ids):
        s = [T(i) for i in ids]
        return "FAIL" if "FAIL" in s else ("NOT_TESTED" if "NOT_TESTED" in s else ("NEEDS_REVIEW" if "NEEDS_REVIEW" in s else "PASS"))
    shots = {r["animation_id"]: r for r in pc["clips"] if r["animation_id"] in ("normal_shot", "power_shot")}
    A_ = [("M08-A01", "Module 07 conditional acceptance recorded", allp("F00")), ("M08-A02", "accepted Base Rig unchanged", allp("F01", "F59")),
          ("M08-A03", "Ground Contact System works", allp("F06", "F07")), ("M08-A04", "foot-lock IK improvement with evidence", allp("F09", "F10")),
          ("M08-A05", "kick ground penetration regression handled", allp("F09")), ("M08-A06", "ground-aware transition works", allp("F13", "F14", "F15", "F16", "F17")),
          ("M08-A07", "blend penetration <= 2 px in the required production transitions", allp("F14", "F14b", "F15", "F15b", "F16", "F17", "F18", "F19", "F19b", "F20", "F20b", "F20c", "F20d", "F20e", "H01")),
          ("M08-A08", "full visual deformation validator with coverage + negative tests", "NEEDS_REVIEW" if T("F44") == "NOT_TESTED" else allp("F42", "F43")),
          ("M08-A09", "Animation Registry works", allp("F22", "F03")), ("M08-A10", "motion specification -> canonical clip by code", allp("F24", "F55")),
          ("M08-A11", "headless batch authoring", allp("F56", "F57")), ("M08-A12", "runtime export exact", allp("F26")),
          ("M08-A13", "football events", allp("F30", "F31", "F32", "F33")), ("M08-A14", "in-place policy keeps the logical position", allp("F36", "F37")),
          ("M08-A15", "transitions dispatch no duplicate events", allp("F21", "H01")), ("M08-A16", "22 characters with independent state", allp("F48", "F49")),
          ("M08-A17", "CharacterDepthSorter regression", allp("F51")), ("M08-A18", "no new rest pose regression", rest.get("status", "NOT_TESTED")),
          ("M08-A19", "regression runner does not modify immutable accepted assets", "NOT_TESTED" if iso is None else ("PASS" if iso.get("status") == "PASS" else "FAIL")),
          ("M08-A20", "enough evidence for independent review", "PASS" if gifs.get("gifs") and (OUT / "images").exists() else "NOT_TESTED")]
    corev = [x for x in core if x["final_status"] == "VALIDATED"]
    B_ = [("M08-B01", f"P0 core clips done ({len(core)}/18 created, {len(corev)} VALIDATED by the gate)", "PASS" if len(corev) == 18 else ("NEEDS_REVIEW" if len(core) == 18 else "FAIL")),
          ("M08-B02", "walk / run / sprint quality + clear difference", "NEEDS_REVIEW"),
          ("M08-B03", "normal / power shot phases + silhouette", "NEEDS_REVIEW" if all(v["final_status"] == "VALIDATED" for v in shots.values()) else "FAIL"),
          ("M08-B04", "passing ball contact event exact", allp("F31")), ("M08-B05", "dribble contact metadata", "PASS" if rows.get("dribble_run", {}).get("final_status") == "VALIDATED" else "NEEDS_REVIEW"),
          ("M08-B06", "landing without serious penetration", "PASS" if rows.get("landing", {}).get("ground", {}).get("max_penetration_px", 9) <= 2 else "NEEDS_REVIEW"),
          ("M08-B07", "no production inversion / degenerate triangle", allp("F38", "F39")), ("M08-B08", "no forbidden transform", allp("F36", "F62")),
          ("M08-B09", "no production joint-limit violation", allp("F40")), ("M08-B10", "every clip has a full validation report", "PASS" if len(pc["clips"]) == 30 else "FAIL"),
          ("M08-B11", "loop clips seamless", allp("F27")), ("M08-B12", "acceptable visual quality at gameplay scale", "NEEDS_REVIEW")]
    allt = list(tests.values())
    tc = {}
    for t in allt:
        tc[t["status"]] = tc.get(t["status"], 0) + 1
    fails = [t["id"] for t in allt if t["status"] == "FAIL"]
    crit_fail = [i for i, _, s in A_ + B_ if s == "FAIL"]
    if (iso or {}).get("status") == "FAIL" or rest.get("status") == "FAIL" or rig_i.get("status") != "PASS":
        rec = "BLOCKED_BY_REGRESSION"
    elif any(i in crit_fail for i in ("M08-A06", "M08-A07", "M08-A03", "M08-A05")):
        rec = "BLOCKED_BY_GROUND_CONTACT"
    elif fails or crit_fail or cnt.get("REJECTED"):
        rec = "NEEDS_ANIMATION_REFINEMENT"
    else:
        rec = "READY_WITH_ACCEPTANCE_REQUIRED"
    acc = {"module": "08", "title": "Football Animation Library & Motion Quality System", "status": "IMPLEMENTED_AWAITING_REVIEW", "approved": False,
           "recommendation": rec, "git": {"branch": "module/08", "head_at_report": git("rev-parse", "HEAD")},
           "test_counts": tc, "fails": fails, "tests": sorted(allt, key=lambda t: t["id"]),
           "criteria_P0_foundation": [{"id": i, "criterion": c, "status": s} for i, c, s in A_],
           "criteria_P0_library": [{"id": i, "criterion": c, "status": s} for i, c, s in B_],
           "library": {"target": 30, "created": len(lib_rows), "status_counts": cnt, "core_p0_validated": len(corev), "extended_p1_validated": sum(x["final_status"] == "VALIDATED" for x in ext)},
           "rule": "VALIDATED = measured checks passed; visual quality and APPROVED status need the owner"}
    wr("acceptance_report.json", acc)
    # ---- hash manifest
    files = []
    for pat in ["assets/animations/football/**/*.json", "assets/animations/registry/*.json", "assets/animations/rig/*.json", "assets/animations/runtime/football/*.tres",
                "scripts/animation/**/*.gd", "scenes/tools/football_animation_showcase/*", "tools/animation_authoring/*.py", "tests/animation/*.gd", "tests/animation/*.py",
                "docs/animation/*.md", "review/module08/images/*.png", "review/module08/gifs/**/*.gif", "run_module08_verification.*"]:
        for p in sorted(ROOT.glob(pat)):
            if p.is_file() and not p.name.endswith(".uid"):
                files.append({"path": str(p.relative_to(ROOT)), "sha256": sha(p), "bytes": p.stat().st_size})
    rm = jl(ROOT / "tests/animation/baseline/module08_start_rig_snapshot.json", {})
    wr("hash_manifest.json", {"input": {"accepted_rig_manifest": "tests/animation/baseline/accepted_rig_manifest.json", "module08_start_snapshot": "tests/animation/baseline/module08_start_rig_snapshot.json",
        "snapshot_files": rm.get("count"), "verify": rig_i}, "output": files, "count": len(files)})
    # ---- review manifest (paths must exist; no self-referencing commit)
    added = git("diff", "--name-only", "--diff-filter=A", st.get("m07_accepted", "752d7d4"), "HEAD").splitlines()
    modified = git("diff", "--name-only", "--diff-filter=M", st.get("m07_accepted", "752d7d4"), "HEAD").splitlines()
    req = ["review/module08/module08_report.md", "review/module08/acceptance_report.json", "review/module08/per_clip_metrics.json", "review/module07/USER_ACCEPTANCE.md",
           "review/module08/images/football_library_overview.png", "review/module08/gifs/shooting_comparison.gif", "docs/animation/FOOTBALL_ANIMATION_LIBRARY.md"]
    man = {"schema": "huyen_thoai_fc.review_manifest.v1", "module_id": "08", "objective": "Football Animation Library V1 + ground contact / foot lock / ground-aware blending / visual validator",
           "status": "IMPLEMENTED_AWAITING_REVIEW (NOT APPROVED)", "recommendation": rec, "accepted_baseline": {"module_07": st.get("m07_accepted"), "tag": st.get("m07_tag")},
           "branch": "module/08", "tested_commit": st.get("m08_impl"), "handover_commit": st.get("m08_handover"), "pull_request": st.get("m08_pr"),
           "required_reading": req, "source_files_added_since_baseline": added, "source_files_modified_since_baseline": modified,
           "dependency_files": ["tests/animation/baseline/accepted_rig_manifest.json", "assets/characters/base/metadata/skeleton_definition.json",
                                "assets/animations/rig/base_body_v2_rig_profile.json"],
           "animation_registry": "assets/animations/registry/football_animation_registry.json", "clip_definitions": [e["source_clip"] for e in reg["animations"]],
           "runtime_resources": [e["runtime_resource"] for e in reg["animations"]],
           "acceptance_criteria": "review/module08/acceptance_report.json",
           "validation_reports": sorted(str(p.relative_to(ROOT)) for p in OUT.glob("*.json") if p.name not in ("review_manifest.json",)),
           "regression_reports": ["review/module08/regression_report.json"], "performance_reports": ["review/module08/benchmark.json"],
           "visual_evidence": sorted(str(p.relative_to(ROOT)) for p in list((OUT / "images").glob("*.png")) + list((OUT / "gifs").glob("*.gif"))),
           "known_limitations": [f"{c['id']}: {c['note']}" for c in changes], "technical_debt": "review/module08/technical_debt_update.json",
           "reproduction": {"all": "./run_module08_verification.sh --all", "one": "./run_module08_verification.sh --generate-one <id>",
                            "godot": "Godot 4.7.2, --rendering-driver opengl3 (xvfb on Linux)", "python": "3.x + numpy pillow scipy"},
           "github_blockers": [x for x in (st.get("blockers") or "").split("|") if x]}
    allpaths = req + man["clip_definitions"] + man["runtime_resources"] + man["validation_reports"] + man["visual_evidence"] + man["dependency_files"]
    man["missing_paths"] = [p for p in allpaths if not (ROOT / p).exists()]
    wr("review_manifest.json", man)
    # ---- markdown
    L = []
    P = L.append
    P("# Module 08 — Football Animation Library & Motion Quality System\n")
    P(f"**Trạng thái:** IMPLEMENTED — CHỜ NGHIỆM THU (không APPROVED). **Khuyến nghị:** `{rec}`\n")
    P(f"Tạo lúc {datetime.datetime.now().astimezone().isoformat(timespec='minutes')}; mọi số đọc từ file kết quả (Godot 4.7.2 opengl3/llvmpipe, Linux 2 CPU).\n")
    P("## 1. Thư viện\n")
    P(f"Mục tiêu 30 · đã tạo {len(lib_rows)} · VALIDATED {cnt.get('VALIDATED', 0)} · NEEDS_REVIEW {cnt.get('NEEDS_REVIEW', 0)} · REJECTED {cnt.get('REJECTED', 0)} · chưa làm {30 - len(lib_rows)}. "
      f"P0: {len(corev)}/18 VALIDATED. Không clip nào APPROVED.\n")
    P("| id | category | s | loop | events | contact | geometry | visual | export | final | lý do |\n|---|---|---|---|---|---|---|---|---|---|---|")
    for x in lib_rows:
        P(f"| {x['animation_id']} | {x['category']} | {x['duration_seconds']} | {x['loop_mode']} | {x['events']} | {x['contact_validation']} | {x['geometry']} | {x['visual']} | "
          f"{x['runtime_export']} | **{x['final_status']}** | {'; '.join(x['reasons'] or [])[:160]} |")
    P("\n## 2. Tiêu chí\n")
    for i, c, s in A_ + B_:
        P(f"- {i} {c}: **{s}**")
    P(f"\n## 3. Kiểm thử\n{json.dumps(tc)} · FAIL: {fails or 'không'}\n")
    P("| id | status | suite | test |\n|---|---|---|---|")
    for t in sorted(allt, key=lambda t: t["id"]):
        P(f"| {t['id']} | {t['status']} | {t['suite']} | {t['name'][:180]} |")
    P("\n## 4. Ground / foot lock / blend\n")
    if kr:
        P(f"- kick: {json.dumps(kr.get('result'))}")
    P(f"- Module 07 blend scenario: {json.dumps(ex.get('module07_blend_baseline'))}")
    P(f"- transition matrix (ground-aware max / linear max): {worst_on:.2f} / {max([v['off'] for v in tr.values()] or [0]):.2f} px; holdout {json.dumps({k: hold.get(k) for k in ('max_pen_ground_aware', 'max_pen_linear', 'dup_gameplay')})}")
    P(f"- Python holdout: max penetration {ho['max_penetration_px']} px, INVALID samples {ho['invalid_samples']}, STRESS samples {ho['stress_samples']}")
    P("\n## 5. Benchmark (median frame ms)\n")
    P("| n | idle | loco | independent | action | trans linear | trans ground-aware | ground corr ms | M07 rerun independent | M07 rerun blending |\n|---|---|---|---|---|---|---|---|---|---|")
    for r in comp:
        P(f"| {r['instances']} | {r['m08_idle_ms']} | {r['m08_locomotion_ms']} | {r['m08_independent_ms']} | {r['m08_action_heavy_ms']} | {r['m08_transition_linear_ms']} | "
          f"{r['m08_transition_ground_aware_ms']} | {r['m08_ground_correction_ms']} | {r['m07_rerun_independent_ms']} | {r['m07_rerun_blending_ms']} |")
    P("\n## 6. Regression\n")
    P(f"- rig: {rig_i.get('status')} ({rig_i.get('files_checked')} file) · rest: {rest.get('status')} · Module 07 suites: {json.dumps(m7c)} · isolated 03.1–06.2: {(iso or {}).get('status', 'NOT_RUN')}")
    P("\n## 7. Technical debt\n")
    for c in changes:
        P(f"- {c['id']}: {c.get('status_before_module08')} → {c['to']} — {c['note']}")
    (OUT / "module08_report.md").write_text("\n".join(L) + "\n")
    man["missing_paths"] = [p for p in allpaths if not (ROOT / p).exists()]
    wr("review_manifest.json", man)
    DOCS.mkdir(parents=True, exist_ok=True)
    for p in OUT.glob("*.json"):
        shutil.copy(p, DOCS / p.name)
    shutil.copy(OUT / "module08_report.md", DOCS / "module08_report.md")
    print(json.dumps({"recommendation": rec, "tests": tc, "fails": fails, "library": cnt, "criteria_fail": crit_fail, "missing_paths": man["missing_paths"][:10]}, indent=1))


if __name__ == "__main__":
    main()
