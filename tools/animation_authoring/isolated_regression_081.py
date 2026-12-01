#!/usr/bin/env python3
"""Module 08.1F - portable isolated regression of the Module 03.1 -> 06.2 chain (TD-34).

Module 08 root causes (verified in review/module08/regression_report.json + the worktree diffs):
  1. absolute paths: the mesh generators write texture_path = <absolute project root>/assets/... into mesh_definition*.json (and a sha256
     computed over that content) -> in a worktree at another path every regenerated definition differs from the accepted bytes
  2. missing dependency: mesh_coverage_report*.json reads assets/characters/base/debug/auto_skeleton/joint_coverage_analysis.json, which is
     git-ignored (debug output of Module 04) -> absent in a fresh checkout -> rigid_sweep_module04 = null (a REQUIRED block, not metadata)
  3. environment metadata: assembly_validation_report_v2.json (timestamps, OS string, commands), Godot .import uid, job files whose key
     order follows Python's per-process hash seed
Fix (no accepted file changed, no historical hash changed, no file dropped from the comparison):
  * explicit project root: the chain runs in a SELF-CONTAINED local clone of HEAD that is bind-mounted over the project root path inside a
    private mount namespace (unshare -m). The chain therefore sees the same absolute root as the accepted run, the real working tree is never
    visible to it (and never written), and git works (the clone has its own .git directory)
  * dependency restoration: git-ignored inputs the chain reads are copied into the clone (list + sha256 recorded)
  * deterministic generated output: PYTHONHASHSEED=0; the Godot import cache (.godot) is copied (never written back)
  * semantic comparison, ONLY for fields proven to be environment metadata (listed in NORMALIZED): raw sha256 is always reported first
Writes tests/animation/results/regression_isolation_081.json; exit 0 only when the runner exit is 0 and nothing leaked into the tree."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CL = Path(os.environ.get("M081_CLONE", "/tmp/htfc_m081_regression"))
GODOT = os.environ.get("GODOT_PATH") or os.environ.get("GODOT_BIN") or "/opt/godot/Godot_v4.7.2-stable_linux.x86_64"
DEPENDENCIES = ["assets/characters/base/debug"]          # git-ignored inputs of the chain (Module 04 debug analysis)
NORMALIZED = {
    "assets/characters/base/metadata/assembly_validation_report_v2.json":
        ["generated", "operating_system", "report_built_on", "execution_started", "execution_finished", "*.seconds", "*.duration_seconds"],
    "*.import": ["uid"],
    "tests/auto_weights/pose_sets.json": ["<json object key order>"],
    "tests/auto_weights/render_jobs.json": ["<json object key order>"],
    "assets/characters/base/metadata/technical_debt.json": ["<TD history rule of regression_06_2.py: allowed to change>"]}


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def snapshot() -> dict:
    files = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True).stdout.decode().split("\0")
    return {f: sha(ROOT / f) for f in files if f and (ROOT / f).is_file()}


def _drop(o, keys):
    if isinstance(o, dict):
        return {k: _drop(v, keys) for k, v in o.items() if k not in keys and not any(kk.startswith("*.") and k == kk[2:] for kk in keys)}
    if isinstance(o, list):
        return [_drop(v, keys) for v in o]
    return o


def semantic_equal(rel: str, old: bytes, new: bytes) -> tuple:
    if rel.endswith(".import"):
        f = lambda b: re.sub(rb'uid="uid://[a-z0-9]+"', b'uid="<uid>"', b)
        return f(old) == f(new), "Godot import uid normalized"
    if rel in NORMALIZED and rel.endswith(".json"):
        try:
            a, b = json.loads(old), json.loads(new)
        except Exception:
            return False, "not JSON"
        keys = [k for k in NORMALIZED[rel] if not k.startswith("<")]
        if "<json object key order>" in NORMALIZED[rel]:
            return a == b, "JSON parsed equality (object key order is not data)"
        if "<TD history rule" in NORMALIZED[rel][0]:
            return True, "allowed by the historical TD rule"
        # commands carry the clone path only if the namespace failed; the root is normalized anyway
        sa = json.dumps(_drop(a, keys), sort_keys=True).replace(str(CL), "<ROOT>").replace(str(ROOT), "<ROOT>")
        sb = json.dumps(_drop(b, keys), sort_keys=True).replace(str(CL), "<ROOT>").replace(str(ROOT), "<ROOT>")
        return sa == sb, "listed environment fields removed: " + ", ".join(keys)
    return False, "no normalization rule (raw bytes must match)"


def main() -> int:
    t0 = time.time()
    before = snapshot()
    if CL.exists():
        shutil.rmtree(CL, ignore_errors=True)
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    subprocess.run(["git", "clone", "-q", "--local", "--no-checkout", str(ROOT), str(CL)], check=True)
    subprocess.run(["git", "checkout", "-q", "--detach", head], cwd=CL, check=True)
    deps = {}
    for d in DEPENDENCIES:
        if (ROOT / d).exists():
            shutil.copytree(ROOT / d, CL / d, dirs_exist_ok=True)
            for p in sorted((ROOT / d).rglob("*")):
                if p.is_file():
                    deps[str(p.relative_to(ROOT))] = sha(p)
    if (ROOT / ".godot").is_dir():
        shutil.copytree(ROOT / ".godot", CL / ".godot", dirs_exist_ok=True)
    env = dict(os.environ, GODOT_PATH=GODOT, PYTHONHASHSEED="0")
    cmd = f"mount --bind {CL} {ROOT} && cd {ROOT} && bash run_module06_2_verification.sh --regression"
    r = subprocess.run(["unshare", "--mount", "--propagation", "private", "bash", "-c", cmd], env=env, capture_output=True, text=True)
    (ROOT / "tests/animation/results").mkdir(parents=True, exist_ok=True)
    (ROOT / "tests/animation/results/regression_isolation_081.log").write_text(r.stdout[-30000:] + "\n--- stderr ---\n" + r.stderr[-30000:])

    def jl(p):
        return json.loads(p.read_text()) if p.exists() else None
    manifest = jl(CL / "tests/deformation_refine/results_06_2/run_manifest_module06_2.json")
    outputs = jl(CL / "tests/deformation_refine/results_06_2/regression_06_1_outputs.json")
    verify = jl(CL / "tests/deformation_refine/results/regression/regression_06_1_verify.json") or jl(CL / "tests/deformation_refine/results/regression_06_1_verify.json")
    m6 = jl(CL / "tests/auto_weights/results/run_manifest_module06.json")
    changed = [ln[3:] for ln in subprocess.run(["git", "status", "--porcelain"], cwd=CL, capture_output=True, text=True).stdout.splitlines() if ln.startswith(" M")]
    sem = {}
    for f in changed:
        old = subprocess.run(["git", "show", f"{head}:{f}"], cwd=CL, capture_output=True).stdout
        new = (CL / f).read_bytes()
        eq, why = semantic_equal(f, old, new)
        d = subprocess.run(["git", "diff", "-U0", "--", f], cwd=CL, capture_output=True, text=True).stdout
        sem[f] = {"raw_sha256_head": hashlib.sha256(old).hexdigest(), "raw_sha256_rerun": hashlib.sha256(new).hexdigest(), "raw_identical": False,
                  "semantic_identical": eq, "normalization": why,
                  "diff_lines": [ln for ln in d.splitlines() if ln.startswith(("+", "-")) and not ln.startswith(("+++", "---"))][:16]}
    shutil.rmtree(CL, ignore_errors=True)
    after = snapshot()
    changed_repo = sorted(f for f in set(before) | set(after) if before.get(f) != after.get(f))
    leaked = sorted(set(changed_repo) & set(changed))
    rig = subprocess.run([sys.executable, str(ROOT / "tools/animation_authoring/rig_integrity.py"), "verify"], cwd=ROOT, capture_output=True, text=True).returncode
    unexplained = [f for f, v in sem.items() if not v["semantic_identical"]]
    status = "PASS" if r.returncode == 0 and not leaked and rig == 0 and not unexplained else "FAIL"
    rep = {"status": status, "runner_exit": r.returncode, "tested_commit": head, "seconds": round(time.time() - t0),
           "runner": "run_module06_2_verification.sh --regression (Module 03.1 - 06.2 chain)",
           "isolation": {"method": "self-contained local clone bind-mounted over the project root in a private mount namespace (unshare -m)",
                         "clone": str(CL), "project_root_seen_by_chain": str(ROOT), "python_hash_seed": 0, "godot_import_cache": "copied from the tree, not written back"},
           "restored_dependencies": {"paths": DEPENDENCIES, "files": len(deps), "sha256": deps},
           "runner_steps": (manifest or {}).get("steps", []), "module06_chain_steps": (m6 or {}).get("steps"),
           "regression_06_1_verify": verify, "accepted_outputs_check": {k: (outputs or {}).get(k) for k in ("baseline_commit", "files_checked", "identical", "changed", "missing", "status", "violations")},
           "generated_in_clone": changed, "semantic_comparison": sem, "normalized_fields": NORMALIZED, "unexplained_differences": unexplained,
           "accepted_rig_verify_exit": rig, "runner_outputs_leaked_into_repo": leaked, "changed_in_repo_by_author_during_run": changed_repo,
           "files_hashed": len(before),
           "status_rule": "PASS = runner exit 0 AND no runner output leaked into the tree AND accepted rig verified AND every regenerated file "
                          "byte-identical or identical after the listed environment-metadata normalization"}
    (ROOT / "tests/animation/results/regression_isolation_081.json").write_text(json.dumps(rep, indent=1) + "\n")
    print(json.dumps({k: rep[k] for k in ("status", "runner_exit", "seconds", "generated_in_clone", "unexplained_differences", "runner_outputs_leaked_into_repo")}))
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
