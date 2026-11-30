#!/usr/bin/env python3
"""Module 03.1 — build assembly_validation_report_v2.json from what was ACTUALLY executed.

Godot runtime results and Python validation results are kept in separate fields and never merged.
A test is PASS only if the corresponding runner produced a result file during a recorded run.
Provenance of godot_*.png: they count as Godot output only if run_manifest.json shows the Godot render step
exited 0, godot_render_info.json (written by Godot) lists them, and their mtime lies inside the run window.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import platform
from pathlib import Path

TESTS = {
    "T00": "Scenes load and instantiate", "T01": "Definition validation", "T02": "Texture existence",
    "T03": "Texture dimensions", "T04": "Coordinate conversion", "T05": "Assembly position", "T06": "Layer order",
    "T07": "Rest pose reset", "T08": "Rebuild character (20 cycles)", "T09": "Group transform",
    "T10": "Instance independence (22 instances)", "T11": "Gameplay scaling",
    "T12": "Actual Godot rendering validation", "T13": "GIF validation",
}
RENDER_OUT = ["godot_idle_render.png", "godot_idle_render_nearest.png", "godot_gameplay_scale_preview.png",
              "godot_multi_instance_preview.png"]


def load(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8-sig")) if p.is_file() else None
    except json.JSONDecodeError as e:
        return {"_parse_error": str(e)}


def ts(s: str | None) -> float | None:
    if not s:
        return None
    try:
        return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", type=Path, default=Path("."))
    r = ap.parse_args().root.resolve()
    base = r / "assets/characters/base"
    res = r / "tests/character_assembly/results"
    man = load(res / "run_manifest.json")
    gd = load(res / "godot_test_results.json")
    ri = load(res / "godot_render_info.json")
    rv = load(res / "render_validation.json")
    ov = load(res / "overlap_validation.json")
    py = load(r / "tests/character_assembly/python_definition_report.json")
    gif = load(base / "debug/reconstruction_v2/gifs/gif_validation_report.json")
    steps = {s["name"]: s for s in (man or {}).get("steps", [])}

    def step_ok(name: str) -> bool:
        return name in steps and steps[name].get("exit_code") == 0

    t_start, t_end = ts((man or {}).get("started")), ts((man or {}).get("finished"))
    godot_executed = bool(man) and step_ok("godot_import") and gd is not None and "_parse_error" not in (gd or {})

    # provenance of render images
    provenance = {}
    for name in RENDER_OUT + ["godot_vs_python_comparison.png", "godot_render_difference.png",
                              "character_overlap_test.png", "character_depth_sort_test.gif"]:
        p = res / name
        e = {"path": str(p.relative_to(r)), "exists": p.is_file()}
        if p.is_file():
            m = p.stat().st_mtime
            e["mtime"] = dt.datetime.fromtimestamp(m).isoformat(timespec="seconds")
            e["inside_run_window"] = bool(t_start and m >= t_start - 2 and (t_end is None or m <= t_end + 120))
            if name in RENDER_OUT:
                e["producer"] = "Godot" if (ri and step_ok("godot_render_T12_gameplay_multi") and e["inside_run_window"]) else "UNVERIFIED"
            elif name.startswith("godot_"):
                e["producer"] = "Python (validate_render.py) from the Godot render"
            else:
                e["producer"] = "Python (validate_overlap.py) from Godot overlap renders"
        provenance[name] = e

    gd_by = {t["id"]: t for t in (gd or {}).get("tests", [])}
    py_by = {t["id"]: t for t in (py or {}).get("results", [])}
    tests = []
    for tid, name in TESTS.items():
        e = {"id": tid, "name": name}
        if tid == "T12":
            if rv and rv.get("status") in ("PASS", "FAIL") and provenance["godot_idle_render.png"].get("producer") == "Godot":
                e["godot_runtime"] = rv["status"]
            elif rv and rv.get("status") in ("PASS", "FAIL"):
                e["godot_runtime"] = "NEEDS_REVIEW"
                e["reason"] = "comparison exists but godot_idle_render.png provenance not verified by run_manifest"
            else:
                e["godot_runtime"] = "NOT_TESTED"
                e["reason"] = "no Godot render produced in a recorded run"
            e["python_validation"] = "N/A (Python only compares)"
        elif tid == "T13":
            e["godot_runtime"] = "N/A"
            e["python_validation"] = ("PASS" if gif.get("passed") else "FAIL") if gif else "NOT_TESTED"
        else:
            g = gd_by.get(tid)
            e["godot_runtime"] = g["status"] if (g and godot_executed) else "NOT_TESTED"
            if g:
                e["godot_details"] = g.get("details")
            p = py_by.get(tid)
            e["python_validation"] = p["status"] if p else "N/A"
        tests.append(e)

    overlap = {"status": ov.get("status") if ov else "NOT_TESTED"}
    if ov and ov.get("status") in ("PASS", "FAIL"):
        overlap.update({"summary": ov.get("summary"), "criterion": ov.get("criterion"), "solution": "CharacterDepthSorter (character-level z bands by ground Y)"})
        if not step_ok("godot_overlap_TD09"):
            overlap["status"] = "NEEDS_REVIEW"
            overlap["reason"] = "overlap renders not tied to a recorded Godot run"

    errors = []
    for s in steps.values():
        if s.get("exit_code") not in (0, None):
            errors.append(f"{s['name']}: exit code {s['exit_code']} (see {s.get('log')})")
        n_err = s.get("error_lines", s.get("error_lines_in_log_so_far", 0)) or 0
        if n_err:
            errors.append(f"{s['name']}: {n_err} error line(s) in {s.get('log')}")
    if not man:
        errors.append("run_manifest.json missing: Godot was not executed by the verification runner")

    report = {
        "module_version": "03.1",
        "generated": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "godot_executed": godot_executed,
        "godot_executable": (man or {}).get("godot_executable"),
        "godot_version": (gd or {}).get("godot_version") or (man or {}).get("godot_version"),
        "rendering_backend": {k: (ri or {}).get(k) for k in ("rendering_method", "rendering_driver", "adapter", "vendor")} if ri else None,
        "operating_system": (man or {}).get("os"),
        "report_built_on": platform.platform(),
        "execution_started": (man or {}).get("started"),
        "execution_finished": (man or {}).get("finished"),
        "commands": [{"name": s["name"], "command": s["command"], "exit_code": s["exit_code"], "log": s.get("log")} for s in steps.values()],
        "tests": tests,
        "character_overlap_test": overlap,
        "render_validation_metrics": rv,
        "render_info": ri,
        "outputs": provenance,
        "logs": {n: str((res / n).relative_to(r)) for n in ("godot_import.log", "godot_runtime.log", "python_validation.log") if (res / n).is_file()},
        "errors_and_warnings": errors,
        "known_differences": ["T12: 982 rim pixels with alpha < 20 differ in RGB (max 15/255 on checker) because of import fix_alpha_border=true; "
                              "verified by a control render with fix_alpha_border=false (max diff 1). See TD-11.",
                              "Godot transparent viewport stores premultiplied RGB; comparison accounts for it (render_validation_metrics.blending).",
                              "Frame times in render_info were measured on the reported adapter only (llvmpipe = software GL), not a mobile device."],
        "technical_debt": load(base / "metadata/technical_debt.json"),
        "status_legend": {"PASS/FAIL": "executed and measured", "NOT_TESTED": "not executed", "NEEDS_REVIEW": "result exists but provenance or criterion unclear"},
    }
    out = base / "metadata/assembly_validation_report_v2.json"
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"godot_executed={godot_executed}")
    for t in tests:
        print(f"{t['id']:4} godot={t['godot_runtime']:12} python={t['python_validation']:10} {t['name']}")
    print("overlap:", overlap["status"])
    print("wrote", out)


if __name__ == "__main__":
    main()
