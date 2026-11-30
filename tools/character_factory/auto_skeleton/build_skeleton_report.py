#!/usr/bin/env python3
"""Module 04 — skeleton_validation_report.json from what was ACTUALLY executed (run_manifest_module04.json).
Godot runtime results and Python data-level results are separate fields. PASS only when the runner produced the result."""
from __future__ import annotations

import datetime as dt
import json
import math
import platform
from pathlib import Path

ROOT = Path(".").resolve()
BASE = ROOT / "assets/characters/base"
RES = ROOT / "tests/auto_skeleton/results"
NAMES = {
    "S00": "Module 04 scenes load and build", "S01": "Skeleton definition validation", "S02": "Unique bone IDs",
    "S03": "Valid parent hierarchy", "S04": "No circular references", "S05": "Skeleton2D bone count", "S06": "Bone Registry lookup",
    "S07": "Coordinate conversion", "S08": "Local/global rest transform consistency", "S09": "Anatomical landmark consistency",
    "S10": "Bone orientation", "S11": "Bone length validity", "S12": "Forward kinematics root", "S13": "Forward kinematics pelvis",
    "S14": "Forward kinematics chest", "S15": "Forward kinematics arms", "S16": "Forward kinematics elbows",
    "S17": "Forward kinematics hips", "S18": "Forward kinematics knees", "S19": "Forward kinematics ankles",
    "S20": "Rest Pose reset", "S21": "Repeated pose application without drift", "S22": "Rigid attachment bind transform",
    "S23": "Actual Godot Rest Pose rendering", "S24": "Rebuild skeleton without duplicate nodes",
    "S25": "22-instance pose independence", "S26": "CharacterDepthSorter regression", "S27": "GIF validation",
    "S28": "Module 03.1 regression",
}
PY_MAP = {"S01": "PY-S01", "S02": "PY-S02", "S03": "PY-S03", "S04": "PY-S04", "S08": "PY-S08", "S09": "PY-S09", "S10": "PY-S10", "S11": "PY-S11"}


def load(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8-sig")) if p.is_file() else None
    except json.JSONDecodeError as e:
        return {"_parse_error": str(e)}


def main() -> None:
    man = load(RES / "run_manifest_module04.json") or {}
    steps = {s["name"]: s for s in man.get("steps", [])}
    ok = lambda n: n in steps and steps[n].get("exit_code") == 0  # noqa: E731
    gd = load(RES / "godot_skeleton_test_results.json")
    rv = load(RES / "skeleton_render_validation.json")
    ri = load(RES / "skeleton_render_info.json")
    ov = load(RES / "overlap_validation.json")
    gif = load(RES / "skeleton_gif_validation.json")
    reg = load(ROOT / "tests/character_assembly/results/run_manifest.json")
    reg_rep = load(BASE / "metadata/assembly_validation_report_v2.json")
    skel = load(BASE / "metadata/skeleton_definition.json") or {}
    lms = (load(BASE / "metadata/anatomical_landmarks.json") or {}).get("landmarks", {})
    cov = load(BASE / "debug/auto_skeleton/joint_coverage_analysis.json")
    godot_ran = ok("godot_skeleton_tests") and gd is not None
    gd_by = {t["id"]: t for t in (gd or {}).get("tests", [])}
    py_by = {t["id"]: t for t in skel.get("python_validation", [])}
    tests = []
    for sid, name in NAMES.items():
        e = {"id": sid, "name": name}
        if sid in gd_by and "status" in gd_by[sid] and gd_by[sid]["status"] in ("PASS", "FAIL"):
            e["godot_runtime"] = gd_by[sid]["status"] if godot_ran else "NOT_TESTED"
            e["details"] = gd_by[sid].get("details")
        elif sid == "S23":
            e["godot_runtime"] = rv["status"] if (rv and ok("godot_render") and rv.get("status") in ("PASS", "FAIL")) else "NOT_TESTED"
            e["details"] = {k: rv.get(k) for k in ("pixel_identical", "changed_pixels_any_channel", "position", "bounding_box", "ground_contact")} if rv else None
            if rv:
                e["details"]["silhouette_iou"] = rv["silhouette"]["iou"]
        elif sid == "S26":
            e["godot_runtime"] = ov["status"] if (ov and ok("godot_overlap_rigged") and ov.get("status") in ("PASS", "FAIL")) else "NOT_TESTED"
            e["details"] = ov.get("summary") if ov else None
        elif sid == "S27":
            e["godot_runtime"] = gif["status"] if (gif and ok("godot_pose_probe") and gif.get("status") in ("PASS", "FAIL")) else "NOT_TESTED"
            e["details"] = gif.get("files") if gif else None
        elif sid == "S28":
            reg_ok = ok("module03_regression") and reg_rep and reg_rep.get("godot_executed") and all(
                t["godot_runtime"] in ("PASS", "N/A") for t in reg_rep["tests"]) and reg_rep["character_overlap_test"]["status"] == "PASS"
            e["godot_runtime"] = "PASS" if reg_ok else ("FAIL" if ok("module03_regression") is False and "module03_regression" in steps else "NOT_TESTED")
            e["details"] = {t["id"]: t["godot_runtime"] for t in (reg_rep or {}).get("tests", [])}
        else:
            e["godot_runtime"] = "NOT_TESTED"
        e["python_validation"] = py_by[PY_MAP[sid]]["status"] if sid in PY_MAP and PY_MAP[sid] in py_by else "N/A"
        tests.append(e)
    lm_table = [{"id": k, "source": [round(v["source"][0], 2), round(v["source"][1], 2)],
                 "character": [round(v["character"][0], 2), round(v["character"][1], 2)],
                 "related_bone": v.get("attached_bone"), "confidence": v["confidence"], "confidence_label": v["confidence_label"],
                 "visibility": v["visibility"], "method": v["detection_method"],
                 "test_pivot_difference_px": round(v["test_pivot_difference"]["distance_px"], 1) if v.get("test_pivot_difference") else None}
                for k, v in lms.items()]
    bones = [{"id": b["id"], "parent": b["parent_id"], "start": b["start_landmark_id"], "end": b["end_landmark_id"],
              "length_px": round(b["length"], 2), "global_rest_angle_deg": round(math.degrees(b["global_rest_angle_rad"]), 2),
              "confidence": b["confidence"]} for b in skel.get("bones", [])]
    errors = [f"{s['name']}: exit {s['exit_code']}" for s in steps.values() if s.get("exit_code") != 0]
    for s in steps.values():
        if s.get("error_lines_in_log_so_far"):
            errors.append(f"{s['name']}: {s['error_lines_in_log_so_far']} ERROR line(s) in {s.get('log')} so far")
    if not man:
        errors.append("run_manifest_module04.json missing: not produced by run_module04_verification")
    outputs = {}
    for rel in ["tests/auto_skeleton/results/" + n for n in (
            "skeleton_idle_render.png", "skeleton_vs_module03_comparison.png", "skeleton_idle_difference.png", "skeleton_overlay.png",
            "skeleton_only.png", "skeleton_bone_ids.png", "bone_local_axes.png", "skeleton_joint_limits.png", "skeleton_landmarks_runtime.png",
            "skeleton_multi_instance_preview.png", "skeleton_pose_probe_sheet.png", "skeleton_overlay_pose_sheet.png", "rigid_attachment_probe_sheet.png",
            "skeleton_head_tilt.gif", "skeleton_arm_bend.gif", "skeleton_leg_bend.gif", "skeleton_full_pose_transition.gif",
            "character_overlap_test.png", "character_depth_sort_test.gif", "godot_skeleton_runtime.log", "godot_skeleton_import.log", "skeleton_regression.log")] + [
            "assets/characters/base/debug/auto_skeleton/" + n for n in (
            "anatomical_landmarks_preview.png", "anatomical_vs_test_pivots.png", "bone_hierarchy_preview.png", "bone_influence_regions_preview.png",
            "joint_coverage_analysis.json")]:
        p = ROOT / rel
        producer = "Godot" if any(k in rel for k in ("skeleton_idle_render", "skeleton_overlay.png", "skeleton_only", "skeleton_bone_ids", "bone_local_axes",
                                                    "skeleton_joint_limits", "skeleton_landmarks_runtime", "skeleton_multi_instance")) else (
            "Python layout of Godot renders" if any(k in rel for k in ("sheet", ".gif", "overlap_test", "comparison", "difference")) else
            "log" if rel.endswith(".log") else "Python (metadata visualisation on the source image)")
        outputs[rel] = {"exists": p.is_file(), "producer": producer,
                        "mtime": dt.datetime.fromtimestamp(p.stat().st_mtime).isoformat(timespec="seconds") if p.is_file() else None}
    report = {
        "module_version": "04", "generated": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "godot_executed": godot_ran, "godot_executable": man.get("godot_executable"),
        "godot_version": (gd or {}).get("godot_version") or man.get("godot_version"),
        "rendering_backend": {k: (ri or {}).get(k) for k in ("rendering_method", "rendering_driver", "adapter")} if ri else None,
        "operating_system": man.get("os") or platform.platform(),
        "execution_started": man.get("started"), "execution_finished": man.get("finished"),
        "commands": [{"name": s["name"], "command": s["command"], "exit_code": s["exit_code"], "log": s.get("log")} for s in steps.values()],
        "bone_count": skel.get("bone_count"), "bones": bones, "bone_axis_convention": skel.get("bone_axis_convention"),
        "tests": tests, "summary": {"godot_pass": sum(t["godot_runtime"] == "PASS" for t in tests),
                                    "godot_fail": sum(t["godot_runtime"] == "FAIL" for t in tests),
                                    "not_tested": sum(t["godot_runtime"] == "NOT_TESTED" for t in tests)},
        "anatomical_landmarks_quality": lm_table, "test_pivot_comparison": skel.get("test_pivot_comparison"),
        "joint_coverage_rigid": {k: {"anatomical_max_gap_px": v["anatomical"]["max_gap_px"], "test_pivot_max_gap_px": v["test_pivot"]["max_gap_px"],
                                     "distance_px": round(v["distance_px"], 1)} for k, v in (cov or {}).get("joints", {}).items()},
        "render_validation": rv, "render_info": ri, "overlap_regression": ov.get("summary") if ov else None,
        "gif_validation": gif, "module03_regression_manifest": reg,
        "limitations": ["Textures are rigid (Sprite2D per bone): forearm/shin/foot rotation does not bend the one-piece arm/leg texture (TD-14).",
                        "Hidden joints are inferred with confidence 0.5-0.6 (TD-13).",
                        "Frame times measured on llvmpipe (software GL) are not mobile numbers.",
                        "run_module04_verification.ps1/.bat not executed on Windows (TD-10)."],
        "outputs": outputs, "errors_and_warnings": errors,
        "status_legend": {"PASS/FAIL": "executed and measured", "NOT_TESTED": "not executed", "NEEDS_REVIEW": "result exists, criterion unclear"},
    }
    out = BASE / "metadata/skeleton_validation_report.json"
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    for t in tests:
        print(f"{t['id']} godot={t['godot_runtime']:10s} python={t['python_validation']:4s} {t['name']}")
    print("summary", report["summary"], "errors", errors)
    print("wrote", out)


if __name__ == "__main__":
    main()
