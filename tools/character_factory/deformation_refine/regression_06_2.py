#!/usr/bin/env python3
"""Module 06.2O - accepted outputs unchanged. Every file under assets/ in the 06.2 baseline commit (Modules 01 -> 06.1 state)
must be byte-identical in the working tree; only metadata/technical_debt.json may change (TD history rule). New 06.2 files are
listed separately (versioned additions: neck_v3, character_definition_v4, mesh v1_3, skin v3, ...).
  python3 regression_06_2.py [--baseline <commit>]  -> results_06_2/regression_06_1_outputs.json"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "tests/deformation_refine/results_06_2/regression_06_1_outputs.json"
ALLOWED_CHANGE = {"assets/characters/base/metadata/technical_debt.json"}


def git(*a) -> bytes:
    return subprocess.run(["git", "-C", str(ROOT), *a], check=True, capture_output=True).stdout


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--baseline", default=None, help="default: tag/branch point recorded in PROJECT_STATUS.json, else merge-base with main")
    a = ap.parse_args()
    base = a.baseline
    if not base:
        st = ROOT / "PROJECT_STATUS.json"
        base = json.loads(st.read_text()).get("baseline_commit_06_2") if st.exists() else None
    base = base or git("merge-base", "HEAD", "main").decode().strip()
    files = [f for f in git("ls-tree", "-r", "--name-only", base, "assets/").decode().splitlines() if f]
    changed, missing, same = [], [], 0
    for f in files:
        p = ROOT / f
        if not p.exists():
            missing.append(f)
            continue
        old = git("show", f"{base}:{f}")
        if hashlib.sha256(old).digest() == hashlib.sha256(p.read_bytes()).digest():
            same += 1
        else:
            changed.append(f)
    bad = [f for f in changed if f not in ALLOWED_CHANGE] + missing
    tracked_now = set(git("ls-files", "assets/").decode().splitlines()) | set(git("ls-files", "--others", "--exclude-standard", "assets/").decode().splitlines())
    added = sorted(tracked_now - set(files))
    out = {"baseline_commit": base, "files_checked": len(files), "identical": same, "changed": changed, "missing": missing,
           "allowed_changes": sorted(ALLOWED_CHANGE), "new_06_2_files": added, "status": "PASS" if not bad else "FAIL", "violations": bad}
    OUT.write_text(json.dumps(out, indent=1))
    print(out["status"], f"{same}/{len(files)} identical; changed {changed}; new {len(added)}")
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
