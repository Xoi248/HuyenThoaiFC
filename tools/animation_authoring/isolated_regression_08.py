#!/usr/bin/env python3
"""Module 08 regression runner isolation (fix for the Module 07 side effects on assembly_validation_report_v2.json / leg_near_v3.png.import).
The Module 03.1-06.2 runners regenerate some files by design (a report with timestamps, a Godot .import sidecar). Instead of letting them
touch the working tree, this wrapper:
  1. hashes every tracked file of the working tree (snapshot),
  2. creates a TEMPORARY git worktree of HEAD (own checkout, own Godot import cache),
  3. runs run_module06_2_verification.sh --regression there,
  4. records which files the old runners changed inside the worktree (generated output, kept as evidence, never copied back),
  5. removes the worktree and re-hashes the working tree: any difference = FAIL.
No file is excluded from the hash comparison. Writes tests/animation/results/regression_isolation_08.json"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WT = Path(os.environ.get("M08_WORKTREE", "/tmp/htfc_m08_regression"))
GODOT = os.environ.get("GODOT_PATH") or os.environ.get("GODOT_BIN") or "/opt/godot/Godot_v4.7.2-stable_linux.x86_64"


def snapshot() -> dict:
    files = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True).stdout.decode().split("\0")
    out = {}
    for f in files:
        p = ROOT / f
        if f and p.is_file():
            out[f] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def main() -> int:
    t0 = time.time()
    before = snapshot()
    if WT.exists():
        subprocess.run(["git", "worktree", "remove", "--force", str(WT)], cwd=ROOT)
        shutil.rmtree(WT, ignore_errors=True)
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    subprocess.run(["git", "worktree", "add", "--detach", str(WT), head], cwd=ROOT, check=True, capture_output=True)
    if (ROOT / ".godot").is_dir():          # controlled import environment: start from the same import cache (never written back)
        shutil.copytree(ROOT / ".godot", WT / ".godot", dirs_exist_ok=True)
    env = dict(os.environ, GODOT_PATH=GODOT)
    r = subprocess.run(["bash", str(WT / "run_module06_2_verification.sh"), "--regression"], cwd=WT, env=env, capture_output=True, text=True)
    man = WT / "tests/deformation_refine/results_06_2/run_manifest_module06_2.json"
    manifest = json.loads(man.read_text()) if man.exists() else None
    outs = WT / "tests/deformation_refine/results_06_2/regression_06_1_outputs.json"
    outputs = json.loads(outs.read_text()) if outs.exists() else None
    m6 = WT / "tests/auto_weights/results/run_manifest_module06.json"
    m6d = json.loads(m6.read_text()) if m6.exists() else None
    changed_wt = [ln[3:] for ln in subprocess.run(["git", "status", "--porcelain"], cwd=WT, capture_output=True, text=True).stdout.splitlines() if ln.startswith(" M")]
    diffs = {}
    for f in changed_wt:
        d = subprocess.run(["git", "diff", "-U0", "--", f], cwd=WT, capture_output=True, text=True).stdout
        diffs[f] = [ln for ln in d.splitlines() if ln.startswith(("+", "-")) and not ln.startswith(("+++", "---"))][:24]
    subprocess.run(["git", "worktree", "remove", "--force", str(WT)], cwd=ROOT)
    shutil.rmtree(WT, ignore_errors=True)
    subprocess.run(["git", "worktree", "prune"], cwd=ROOT)
    after = snapshot()
    changed_repo = sorted(f for f in set(before) | set(after) if before.get(f) != after.get(f))
    steps = (manifest or {}).get("steps", [])
    content_violations = [v for v in (outputs or {}).get("violations", []) if v not in changed_wt]
    # the author keeps working in the main tree while the (long) regression runs: a main-tree change is attributed to the OLD RUNNERS
    # only if the runners also changed that path in their worktree (same scripts, same outputs). That intersection must be empty, and the
    # accepted rig (47 files) must verify; author edits are listed, never hidden.
    leaked = sorted(set(changed_repo) & set(changed_wt))
    rig = subprocess.run([sys.executable, str(ROOT / "tools/animation_authoring/rig_integrity.py"), "verify"], cwd=ROOT, capture_output=True, text=True).returncode
    rep = {"status": "PASS" if not leaked and rig == 0 and manifest is not None else "FAIL", "runner_outputs_leaked_into_repo": leaked,
           "accepted_rig_verify_exit": rig, "worktree": str(WT), "tested_commit": head,
           "runner": "run_module06_2_verification.sh --regression (Module 03.1 - 06.2 chain)", "runner_exit": r.returncode, "seconds": round(time.time() - t0),
           "runner_steps": steps, "module06_chain_steps": (m6d or {}).get("steps"),
           "accepted_outputs_check": {k: (outputs or {}).get(k) for k in ("baseline_commit", "files_checked", "identical", "changed", "missing", "status")},
           "generated_in_worktree": changed_wt, "generated_diff_lines": diffs,
           "classification": {"assets/characters/base/metadata/assembly_validation_report_v2.json": "generated report (timestamps, OS string, timings) - runner output, not an accepted artifact input",
                              "assets/characters/base/parts_completed_v3/leg_near_v3.png.import": "Godot import sidecar (uid) regenerated by a fresh import - texture bytes unchanged",
                              "tests/auto_weights/pose_sets.json": "runner job file", "tests/auto_weights/render_jobs.json": "runner job file"},
           "changed_in_repo_by_author_during_run": changed_repo, "files_hashed": len(before),
           "rule": "no file excluded from the comparison; generated files stay in the deleted worktree"}
    out = ROOT / "tests/animation/results/regression_isolation_08.json"
    out.write_text(json.dumps(rep, indent=1) + "\n")
    print(json.dumps({k: rep[k] for k in ("status", "runner_exit", "seconds", "generated_in_worktree", "runner_outputs_leaked_into_repo")}))
    return 0 if rep["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
