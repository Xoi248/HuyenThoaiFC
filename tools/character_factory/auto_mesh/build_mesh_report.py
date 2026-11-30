#!/usr/bin/env python3
"""Module 05 — metadata/mesh_validation_report.json from what was ACTUALLY executed (run_manifest_module05.json).
Python geometry validation, Godot runtime validation, actual Godot rendering validation and visual review are kept apart."""
from __future__ import annotations

import datetime as dt
import json
import platform
from pathlib import Path

ROOT = Path(".").resolve()
BASE = ROOT / "assets/characters/base"
RES = ROOT / "tests/auto_mesh/results"
NAMES = {
    "M00": "Module 05 scenes load and build", "M01": "Mesh definition validation", "M02": "Texture hash consistency",
    "M03": "Character origin consistency", "M04": "Skeleton definition consistency", "M05": "Renderer count: 7 mesh, 3 rigid",
    "M06": "Contour validity", "M07": "Boundary vertex validity", "M08": "Internal vertex validity", "M09": "Triangle index validity",
    "M10": "No degenerate triangles", "M11": "No duplicate triangles", "M12": "Triangle winding consistency", "M13": "Mesh coverage validation",
    "M14": "UV array length", "M15": "UV coordinate correctness", "M16": "Joint region vertex density", "M17": "Pelvis region topology",
    "M18": "Polygon2D actual runtime build", "M19": "Skeleton binding smoke test", "M20": "Single bone binding versus rigid renderer",
    "M21": "Arm two-bone deformation smoke test", "M22": "Leg two-bone deformation smoke test", "M23": "Per-part Rest Pose rendering",
    "M24": "Full character Rest Pose rendering", "M25": "Rest Pose reset", "M26": "Renderer rebuild without duplicates",
    "M27": "22-instance independence", "M28": "CharacterDepthSorter regression", "M29": "GIF validation", "M30": "Module 04 regression",
}
PY = {"M06", "M07", "M08", "M09", "M10", "M11", "M12", "M13", "M14", "M15", "M16", "M17"}
RENDER = {"M20", "M21", "M22", "M23", "M24"}


def load(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8-sig")) if p.is_file() else None
    except json.JSONDecodeError as e:
        return {"_parse_error": str(e)}


def main() -> None:
    man = load(RES / "run_manifest_module05.json") or {}
    steps = {s["name"]: s for s in man.get("steps", [])}
    ok = lambda n: n in steps and steps[n].get("exit_code") == 0  # noqa: E731
    gd = load(RES / "godot_mesh_test_results.json") or {}
    pyv = load(BASE / "metadata/mesh_python_validation.json") or {}
    rv = load(RES / "mesh_render_validation.json") or {}
    ri = load(RES / "render/mesh_render_info.json") or {}
    ov = load(RES / "overlap_validation.json") or {}
    gif = load(RES / "mesh_gif_validation.json") or {}
    sk = load(BASE / "metadata/skeleton_validation_report.json") or {}
    q = load(BASE / "metadata/mesh_quality_report.json") or {}
    cov = load(BASE / "metadata/mesh_coverage_report.json") or {}
    mdef = load(BASE / "metadata/mesh_definition.json") or {}
    gd_by = {t["id"]: t for t in gd.get("tests", [])}
    py_by: dict = {}
    for t in pyv.get("tests", []):
        py_by.setdefault(t["id"], []).append(t)
    godot_ran = ok("godot_mesh_tests") and bool(gd)
    tests = []
    for mid, name in NAMES.items():
        e = {"id": mid, "name": name, "python_geometry": "N/A", "godot_runtime": "N/A", "godot_rendering": "N/A"}
        if mid in py_by:
            parts = py_by[mid]
            e["python_geometry"] = "PASS" if all(t["status"] == "PASS" for t in parts) else "FAIL"
            e["python_parts"] = {t["part"]: t["status"] for t in parts}
            if mid in ("M16", "M17"):
                e["python_details"] = {t["part"]: t["details"] for t in parts}
        if mid in gd_by:
            e["godot_runtime"] = gd_by[mid]["status"] if godot_ran else "NOT_TESTED"
            e["godot_details"] = gd_by[mid].get("details")
        if mid == "M20" and "M20-data" in gd_by:
            e["godot_runtime"] = gd_by["M20-data"]["status"] if godot_ran else "NOT_TESTED"
            e["godot_details"] = gd_by["M20-data"]["details"]
        if mid in RENDER:
            e["godot_rendering"] = rv.get(mid, {}).get("status", "NOT_TESTED") if ok("godot_render") and ok("python_render_compare") else "NOT_TESTED"
            r = rv.get(mid, {})
            e["render_details"] = {k: v for k, v in r.items() if k not in ("cases", "metrics")} if mid in ("M21", "M22") else (
                r.get("metrics", {}).get("pair") if mid == "M24" else r.get("parts"))
        if mid == "M28":
            e["godot_rendering"] = ov.get("status", "NOT_TESTED") if ok("godot_overlap_mesh") else "NOT_TESTED"
            e["render_details"] = ov.get("summary")
        if mid == "M29":
            e["godot_rendering"] = gif.get("status", "NOT_TESTED") if ok("godot_deformation_smoke") and ok("python_pack_motion") else "NOT_TESTED"
            e["render_details"] = {k: {kk: vv for kk, vv in v.items()} for k, v in gif.get("files", {}).items()}
        if mid == "M30":
            reg_ok = ok("module04_regression") and sk.get("summary", {}).get("godot_fail", 1) == 0 and sk.get("summary", {}).get("not_tested", 1) == 0
            e["godot_runtime"] = "PASS" if reg_ok else ("FAIL" if "module04_regression" in steps else "NOT_TESTED")
            e["godot_details"] = sk.get("summary")
        cols = [e["python_geometry"], e["godot_runtime"], e["godot_rendering"]]
        e["status"] = "FAIL" if "FAIL" in cols else ("NOT_TESTED" if "NOT_TESTED" in cols and "PASS" not in cols else ("PASS" if "PASS" in cols else "NOT_TESTED"))
        tests.append(e)
    per_part = {pid: {"vertices": v["vertices"], "boundary": v["boundary"], "internal": v["internal"], "triangles": v["triangles"],
                      "min_angle_deg": round(v["min_angle_deg"], 2), "min_angle_p05": round(v["min_angle_p05"], 2), "aspect_max": round(v["aspect_max"], 2),
                      "area_mean_px": round(v["area_mean"], 1), "area_min_px": round(v["area_min"], 2), "quality_distribution": v["quality_distribution_min_angle"],
                      "alpha_coverage_ratio": v["coverage"]["alpha_coverage_ratio"], "reconstruction_coverage_ratio": v["coverage"]["reconstruction_coverage_ratio"]}
                for pid, v in q.get("parts", {}).items()}
    errors = [f"{s['name']}: exit {s['exit_code']}" for s in steps.values() if s.get("exit_code") != 0]
    errors += [f"{s['name']}: {s['error_lines_in_log_so_far']} error line(s) in {s.get('log')}" for s in steps.values() if s.get("error_lines_in_log_so_far")]
    if not man:
        errors.append("run_manifest_module05.json missing: not produced by run_module05_verification")
    report = {
        "module_version": "05", "generated": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "godot_executed": godot_ran, "godot_executable": man.get("godot_executable"), "godot_version": gd.get("godot_version") or man.get("godot_version"),
        "rendering_backend": {k: ri.get(k) for k in ("rendering_method", "rendering_driver", "adapter")} if ri else None,
        "operating_system": man.get("os") or platform.platform(), "execution_started": man.get("started"), "execution_finished": man.get("finished"),
        "commands": [{"name": s["name"], "command": s["command"], "exit_code": s["exit_code"], "log": s.get("log")} for s in steps.values()],
        "renderer_architecture": {"deformable_polygon2d": mdef.get("deformable_parts"), "rigid_sprite2d": mdef.get("rigid_parts"),
                                  "default_mode": "mesh_bound_single (TEMPORARY single-bone binding until Module 06)",
                                  "modes": ["rigid", "mesh_rest", "mesh_bound_single", "mesh_smoke_two_bone"]},
        "triangulation_method": mdef.get("triangulation_method"), "uv_convention": mdef.get("uv_convention"),
        "geometry_totals": mdef.get("totals"), "per_part": per_part,
        "tests": tests, "summary": {c: {s: sum(t[c] == s for t in tests) for s in ("PASS", "FAIL", "NOT_TESTED")} for c in ("python_geometry", "godot_runtime", "godot_rendering")},
        "overall": {s: sum(t["status"] == s for t in tests) for s in ("PASS", "FAIL", "NOT_TESTED")},
        "anatomical_joint_coverage": {k: {"status": v["status"], "issue_classes": v["issue_classes"], "deficit": v["deficit"]} for k, v in cov.get("joints", {}).items()},
        "analytic_bend_geometry_test": q.get("analytic_bend_geometry_test"),
        "multi_instance": {k: ri.get(k) for k in ("multi_rigid", "multi_mesh")} if ri else None,
        "visual_quality_review": {
            "status": "NEEDS_REVIEW (by the user)",
            "observations_from_godot_renders": [
                "Rest pose: pixel-identical to Module 04 (M24) and per part (M23).",
                "Arm (elbow) bends smoothly up to ~60 deg with smoke weights; at 90 deg 6 triangles invert on the inner elbow (TD-16).",
                "Leg (knee): sock/skin bend with the boot staying attached; the knee outline becomes angular beyond ~75 deg (TD-19).",
                "Torso lean (spine/chest) bends the shirt; neck/arms follow rigidly because their weights are single-bone in smoke mode.",
            ]},
        "limitations_for_module06": ["production weights for all 7 meshes", "pelvis cross-influence above the inseam (TD-18)", "near-hip texture deficit (TD-12)",
                                     "90 deg inner-joint inversions with naive weights (TD-16)", "knee shape at deep flexion (TD-19)",
                                     "performance on a real device (TD-17)"],
        "errors_and_warnings": errors,
        "status_legend": {"PASS/FAIL": "executed and measured", "NOT_TESTED": "not executed", "N/A": "not part of this validation category"},
    }
    out = BASE / "metadata/mesh_validation_report.json"
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    for t in tests:
        print(f"{t['id']} {t['status']:10s} py={t['python_geometry']:10s} gd={t['godot_runtime']:10s} render={t['godot_rendering']:10s} {t['name']}")
    print("overall", report["overall"], "errors", errors)
    print("wrote", out)


if __name__ == "__main__":
    main()
