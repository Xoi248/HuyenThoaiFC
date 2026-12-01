#!/usr/bin/env python3
"""Module 08 quality gate: one final status per clip from ALL measured evidence (never from file counts).
Inputs (tests/animation/results/): football/<id>.python.json (Python validation + ground metrics + solver), football/<id>.godot_validation.json
(Godot validator + geometry on the accepted skinning), football/<id>.export.json / .evaluate.json (runtime parity), visual/visual_validation.json
(Godot-rendered gap / seam / silhouette metrics), football_godot_tests.json (runtime 60 Hz ground penetration).
Rules (animation_quality_profiles.json thresholds, never lowered):
  REJECTED      Python or Godot validator REJECTED, production inverted / degenerate triangles, export / evaluate parity failure,
                visual REJECTED
  NEEDS_REVIEW  any warning, ground penetration > 2 px (authoring 4 subframes or runtime 60 Hz), planted foot lock error > 5 px,
                planted world slide > 5 px, visual NEEDS_REVIEW, missing evidence
  VALIDATED     everything measured and inside the thresholds (ACCEPTED_BASELINE_LIMITATION visual frames allowed, listed)
  APPROVED      never set here (owner only)
Writes football/<id>.final.json and review/module08/per_clip_metrics.json"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RES = ROOT / "tests/animation/results"
FB = RES / "football"
REG = ROOT / "assets/animations/registry/football_animation_registry.json"
V2 = __import__("os").environ.get("FOOTBALL_LIB_VERSION") == "2"      # Module 08.1 candidate: versioned paths + contact / loop continuity gate
VIS_PATH = RES / "visual/visual_validation.json"
RT_PATH = RES / "football_godot_tests.json"
OUT_PATH = ROOT / "review/module08/per_clip_metrics.json"
CONT = {}
if V2:
    FB = RES / "football_v2"
    REG = ROOT / "assets/animations/registry/football_animation_registry_v2.json"
    VIS_PATH = RES / "visual_v2/visual_validation_v2.json"
    RT_PATH = RES / "m081/football_godot_tests_v2.json"
    OUT_PATH = ROOT / "review/module08_1/per_clip_metrics.json"
    _c = ROOT / "review/module08_1/audit/contact_candidate_v2.json"
    _l = ROOT / "review/module08_1/audit/loop_candidate_v2.json"
    if _c.exists():
        for r_ in json.loads(_c.read_text())["boundaries"]:
            CONT.setdefault(r_["animation_id"], []).append(r_)
    LOOPS = json.loads(_l.read_text()) if _l.exists() else {}
V3 = __import__("os").environ.get("FOOTBALL_LIB_VERSION") == "3"      # Module 08.2: same gate on the v3 registry (Golden v3 + frozen v2 + idle v1)
if V3:
    V2 = True
    FB = RES / "football_v3"
    REG = ROOT / "assets/animations/registry/football_animation_registry_v3.json"
    RT_PATH = RES / "m082/football_godot_tests_v3.json"
    OUT_PATH = ROOT / "review/module08_2/per_clip_metrics_gate.json"
    CONT = {}
    for r_ in json.loads((ROOT / "review/module08_2/contact_boundary_analysis.json").read_text())["boundaries"]["v3"]:
        CONT.setdefault(r_["animation_id"], []).append({"edge": r_["edge"], "side": r_["side"], "boundary_s": r_["t"], "f11_snap_px": r_["f11_snap_px"],
                                                        "f11_threshold_px": r_["f11_threshold_px"], "f11_fail": r_["f11_fail"]})
    LOOPS = {k: {"f27_pass": v["v3"]["f27_pass"], "seam": {"1/30": {"seam_max_velocity_jump_deg_s": v["v3"]["f27_deg_s"]}}}
             for k, v in json.loads((ROOT / "review/module08_2/loop_velocity_validation.json").read_text())["clips"].items() if "v3" in v}
TH = {"pen": 2.0, "lock": 5.0, "slide": 5.0}


def jl(p):
    p = Path(p)
    return json.loads(p.read_text()) if p.exists() else None


def gate(aid: str, entry: dict, vis: dict, rt: dict, fb: Path | None = None) -> dict:
    fb = fb or FB          # carried-over clips keep their Module 08 evidence (same bytes)
    py = jl(fb / f"{aid}.python.json") or {}
    gv = jl(fb / f"{aid}.godot_validation.json")
    ex = jl(fb / f"{aid}.export.json")
    ev = jl(fb / f"{aid}.evaluate.json")
    reasons, rej = [], []
    pyv = py.get("python_validation", {})
    if pyv.get("status") == "REJECTED":
        rej.append("python validator REJECTED")
    for w in pyv.get("warnings", []):
        reasons.append(f"python {w['code']}")
    geo = {}
    if gv is None:
        reasons.append("Godot runtime validation missing")
    else:
        if gv["status"] == "REJECTED":
            rej.append("Godot validator REJECTED: " + ",".join(sorted({e["code"] for e in gv["errors"]})))
        for w in gv.get("warnings", []):
            reasons.append(f"godot {w['code']}")
        g = gv.get("geometry", {})
        geo = {"samples": g.get("samples"), "production_samples_with_inversion_or_degenerate": g.get("production_samples_with_inversion_or_degenerate"),
               "stress_samples_with_inversion_or_degenerate": g.get("stress_samples_with_inversion_or_degenerate"),
               "min_area_ratio": g.get("min_area_ratio"), "max_edge_stretch": g.get("max_edge_stretch"), "worst": g.get("worst")}
        if (g.get("production_samples_with_inversion_or_degenerate") or 0) > 0:
            rej.append("production triangle inversion / degenerate")
    exp_ok = ex is not None and ex.get("status") == "PASS"
    evp_ok = ev is not None and ev.get("status", "PASS") == "PASS"
    if ex is None:
        reasons.append("runtime export missing")
    elif not exp_ok:
        rej.append("runtime export parity FAIL")
    if ev is not None and not evp_ok:
        rej.append("evaluate parity FAIL")
    gr = py.get("ground", {})
    sides = gr.get("sides", {})
    pen = gr.get("max_penetration_px", 0.0)
    lock = max([s["foot_lock_error_px"] for s in sides.values() if s.get("declared_planted_intervals")] or [0.0])
    slide = max([s["foot_slide_world_px"] for s in sides.values() if s.get("declared_planted_intervals")] or [0.0])
    rpen = rt.get(aid)
    if pen > TH["pen"]:
        reasons.append(f"ground penetration {pen:.2f} px (authoring, 4 subframes) at t={gr.get('worst_penetration', {}).get('t')}")
    if rpen is not None and rpen > TH["pen"]:
        reasons.append(f"ground penetration {rpen:.2f} px (runtime 60 Hz)")
    if lock > TH["lock"]:
        reasons.append(f"planted foot lock error {lock:.2f} px")
    if slide > TH["slide"]:
        reasons.append(f"planted foot world slide {slide:.2f} px")
    if V2:          # Module 08.1: the F11 / F12 contact-continuity criterion and the F27 loop criterion are part of the per-clip gate
        bad = [r_ for r_ in CONT.get(aid, []) if r_["f11_fail"]]
        if not CONT:
            reasons.append("contact continuity audit missing")
        for r_ in bad:
            reasons.append(f"contact {r_['edge']} {r_['side']} t={r_['boundary_s']}: step change {r_['f11_snap_px']} px > {r_['f11_threshold_px']} px (F11/F12 rule)")
        lp = LOOPS.get(aid)
        if lp and not lp["f27_pass"]:
            reasons.append(f"loop seam velocity {lp['seam']['1/30']['seam_max_velocity_jump_deg_s']} deg/s > 360 (F27 rule)")
    vv = (vis or {}).get(aid)
    vstat = vv["status"] if vv else "NOT_RUN"
    if vv is None:
        reasons.append("visual validation missing")
    elif vstat == "REJECTED":
        rej.append(f"visual REJECTED at t={vv['worst_frame']['t']}")
    elif vstat == "NEEDS_REVIEW":
        reasons.append(f"visual NEEDS_REVIEW at t={vv['worst_frame']['t']} ({', '.join(vv['worst_frame']['joints'])})")
    final = "REJECTED" if rej else ("NEEDS_REVIEW" if reasons else "VALIDATED")
    worst_t, worst_reason = 0.0, ""
    if vv and vstat in ("REJECTED", "NEEDS_REVIEW", "ACCEPTED_BASELINE_LIMITATION"):
        worst_t, worst_reason = vv["worst_frame"]["t"], f"visual {vstat}"
    if pen > TH["pen"] or not worst_reason:
        worst_t, worst_reason = gr.get("worst_penetration", {}).get("t", 0.0) or 0.0, f"ground {pen:.2f} px"
    solver = py.get("solver", {})
    return {"animation_id": aid, "category": entry["category"], "priority": entry.get("priority"), "duration_seconds": entry["duration_seconds"],
            "frame_count": int(round(entry["duration_seconds"] * entry["authoring_fps"])) + (0 if entry["loop_mode"] == "loop" else 1),
            "loop_mode": entry["loop_mode"], "events": len(entry["events"]),
            "evaluated_samples": {"python": pyv.get("samples"), "ground": gr.get("samples"), "godot": (gv or {}).get("samples")},
            "joint_limit": {"errors": [e["code"] for e in pyv.get("errors", []) if "LIMIT" in e["code"]],
                            "stress_warnings": [w["code"] for w in pyv.get("warnings", []) if "STRESS" in w["code"]]},
            "geometry": geo, "ground": {"max_penetration_px": pen, "runtime_60hz_penetration_px": rpen, "foot_lock_error_px": lock,
                                        "foot_slide_world_px": slide, "worst": gr.get("worst_penetration")},
            "foot_lock_solver": {k: solver.get(k) for k in ("status", "max_residual_px", "root_comp_px", "refined_samples")},
            "visual": {"status": vstat, "max": (vv or {}).get("max"), "counts": (vv or {}).get("counts"), "worst_frame": (vv or {}).get("worst_frame"),
                       "not_integrated": (vv or {}).get("not_integrated")},
            "export_parity": "PASS" if exp_ok else ("MISSING" if ex is None else "FAIL"),
            "evaluate_parity": "PASS" if evp_ok and ev is not None else ("MISSING" if ev is None else "FAIL"),
            "loop_validation": "PASS" if entry["loop_mode"] != "loop" or not any("LOOP" in r for r in reasons + rej) else "FAIL",
            "final_status": final, "reasons": rej + reasons, "worst_t": worst_t, "worst_reason": worst_reason,
            "visual_review_status": "PENDING_OWNER_REVIEW", "quality_status_rule": "APPROVED only by the owner"}


def main():
    reg = json.loads(REG.read_text())
    visd = jl(VIS_PATH) or {}
    vis = visd.get("clips", {})
    if V3:                     # frozen clips: Module 08.1 visual evidence (same bytes); Golden Six: visual validator v3
        vis = dict((jl(RES / "visual_v2/visual_validation_v2.json") or {}).get("clips", {}))
        v3 = (jl(RES / "visual_v3/visual_validation_v3.json") or {}).get("clips", {})
        for g_ in ("idle", "walk", "run", "sprint", "short_pass", "normal_shot"):
            if g_ in v3:
                vis[g_] = v3[g_]
    rtd = jl(RT_PATH) or {}
    rt = (rtd.get("extra") or {}).get("runtime_penetration_60hz", {})
    rows = []
    for e in reg["animations"] + reg.get("supporting", []):
        fb = RES / "football" if e.get("carried_over_from") else FB
        if V3:
            fb = RES / ("football" if e["animation_id"] == "idle" else ("football_v3" if e.get("version") == 3 else "football_v2"))
        r = gate(e["animation_id"], e, vis, rt, fb)
        if e.get("supporting_for"):
            r["supporting_for"] = e["supporting_for"]
        if e.get("carried_over_from"):
            r["carried_over_from"] = e["carried_over_from"]
        (FB / f"{e['animation_id']}.final.json").write_text(json.dumps(r, indent=1) + "\n")
        rows.append(r)
    counts = {}
    for r in rows:
        counts[r["final_status"]] = counts.get(r["final_status"], 0) + 1
    out = OUT_PATH
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"thresholds": TH, "counts": counts, "clips": rows}, indent=1) + "\n")
    for r in rows:
        print(f"{r['animation_id']:16s} {r['final_status']:13s} pen={r['ground']['max_penetration_px']:5.2f} lock={r['ground']['foot_lock_error_px']:5.2f} "
              f"slide={r['ground']['foot_slide_world_px']:5.2f} vis={r['visual']['status']:28s} {'; '.join(r['reasons'])[:110]}")
    print(counts)


if __name__ == "__main__":
    main()
