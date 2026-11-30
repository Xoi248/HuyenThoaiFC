#!/usr/bin/env python3
"""Merge every Module 03 test source into metadata/assembly_validation_report.json.

Sources (each optional; a missing source -> its tests are NOT_TESTED, never PASS):
  tests/character_assembly/python_definition_report.json      (validate_definition.py)
  assets/.../debug/reconstruction_v2/gifs/gif_validation_report.json (validate_gifs.py)  -> Test 13
  tests/character_assembly/results/godot_test_results.json     (run_assembly_tests.gd)   -> Godot 01–11
  assets/.../debug/character_assembly/render_validation.json   (validate_render.py)      -> Test 12
  tests/character_assembly/results/godot_render_info.json      (render_validation.gd)
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path

NAMES = {
    "T01": "Definition validation", "T02": "Texture existence", "T03": "Texture dimensions",
    "T04": "Coordinate conversion", "T05": "Assembly position", "T06": "Layer order", "T07": "Rest pose reset",
    "T08": "Rebuild character", "T09": "Group transform", "T10": "Instance independence",
    "T11": "Gameplay scaling", "T12": "Actual Godot rendering validation", "T13": "GIF validation",
}
GODOT_ONLY = {"T07", "T08", "T09", "T10"}


def load(p: Path):
    return json.loads(p.read_text()) if p.is_file() else None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", type=Path, default=Path("."))
    a = ap.parse_args()
    r = a.root
    base = r / "assets/characters/base"
    py = load(r / "tests/character_assembly/python_definition_report.json")
    gif = load(base / "debug/reconstruction_v2/gifs/gif_validation_report.json")
    gd = load(r / "tests/character_assembly/results/godot_test_results.json")
    rv = load(base / "debug/character_assembly/render_validation.json")
    ri = load(r / "tests/character_assembly/results/godot_render_info.json")

    py_by = {t["id"]: t for t in (py or {}).get("results", [])}
    gd_by = {t["id"]: t for t in (gd or {}).get("tests", [])}
    tests = []
    for tid, name in NAMES.items():
        entry = {"id": tid, "name": name}
        if tid == "T13":
            entry["status"] = ("PASS" if gif.get("passed") else "FAIL") if gif else "NOT_TESTED"
            entry["source"] = "validate_gifs.py (Pillow reopen + ffprobe)"
        elif tid == "T12":
            entry["status"] = rv["status"] if rv else "NOT_TESTED"
            entry["source"] = "render_validation.gd + validate_render.py"
            if not rv or rv.get("status") == "NOT_TESTED":
                entry["reason"] = "Godot binary not executed in this environment; no godot_idle_render.png exists"
        else:
            g = gd_by.get(tid)
            p = py_by.get(tid)
            entry["godot"] = g["status"] if g else "NOT_TESTED"
            entry["python_data_level"] = p["status"] if p else ("N/A (needs scene tree)" if tid in GODOT_ONLY else "NOT_TESTED")
            if g:
                entry["status"] = g["status"]
            elif tid in GODOT_ONLY:
                entry["status"] = "NOT_TESTED"
            else:
                entry["status"] = "PARTIAL_PYTHON_ONLY" if p and p["status"] == "PASS" else "NOT_TESTED"
        tests.append(entry)

    report = {
        "module": "03 Character Assembly",
        "generated": dt.datetime.now().isoformat(timespec="seconds"),
        "godot_executed": gd is not None,
        "godot_version": (gd or {}).get("godot_version"),
        "render_info": ri,
        "status_legend": {
            "PASS/FAIL": "measured",
            "PARTIAL_PYTHON_ONLY": "same check verified on the definition data with Python; the Godot run is still NOT_TESTED",
            "NOT_TESTED": "not executed; no result claimed",
        },
        "tests": tests,
        "python_definition_report": py,
        "gif_validation": gif,
        "render_validation": rv,
        "static_gdscript_check": load(r / "tests/character_assembly/results/gdscript_static_check.json"),
    }
    out = base / "metadata/assembly_validation_report.json"
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False))
    for t in tests:
        print(f"{t['id']:4} {t['status']:20} {t['name']}")
    print("wrote", out)


if __name__ == "__main__":
    main()
