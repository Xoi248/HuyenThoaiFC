#!/usr/bin/env python3
"""§30 AI Review Protocol - root PROJECT_STATUS.json + REVIEW_INDEX.json.
Every path written into REVIEW_INDEX.json must exist in the repository (checked; the script fails otherwise).
No module is ever marked APPROVED by this script: approval is the owner's decision (set_approved requires --owner-decision).
  python3 tools/repo/review_protocol.py [--impl-sha SHA] [--release-url URL] [--pr-url URL]"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MD = "assets/characters/base/metadata/"
BASELINE_TAG = "baseline-modules-01-06-accepted"
BASELINE_SHA = "850783e"          # first commit: accepted outputs of Modules 01-06 (+ unaccepted 06.1 work)
BASE_06_2 = "b4fa70d"             # main at the start of Module 06.2 (branch point of module/06.2)

MODULES = [
    {"id": "01", "name": "Body splitting (body_splitter)", "status": "ACCEPTED", "deps": [], "reports": [MD + "body_parts.json"],
     "runner": None},
    {"id": "02", "name": "Joint texture reconstruction", "status": "ACCEPTED", "deps": ["01"], "reports": [MD + "reconstruction_report.json", MD + "body_parts_completed.json"],
     "runner": None},
    {"id": "02.1", "name": "Joint texture reconstruction v2", "status": "ACCEPTED", "deps": ["02"], "reports": [MD + "reconstruction_report_v2.json", MD + "body_parts_completed_v2.json"],
     "runner": None},
    {"id": "03", "name": "Character assembly / depth sorting / overlap", "status": "ACCEPTED", "deps": ["02.1"], "reports": [MD + "assembly_validation_report.json"],
     "runner": None},
    {"id": "03.1", "name": "Godot runtime verification of the assembly", "status": "ACCEPTED", "deps": ["03"], "reports": [MD + "assembly_validation_report_v2.json"],
     "runner": "run_module03_verification.sh"},
    {"id": "04", "name": "Auto skeleton (landmarks, joint limits)", "status": "ACCEPTED", "deps": ["03.1"], "reports": [MD + "skeleton_validation_report.json"],
     "runner": "run_module04_verification.sh"},
    {"id": "05", "name": "Auto mesh", "status": "ACCEPTED", "deps": ["04"], "reports": [MD + "mesh_validation_report.json"], "runner": "run_module05_verification.sh"},
    {"id": "05.1", "name": "Targeted joint coverage repair (hip_near)", "status": "ACCEPTED", "deps": ["05"], "reports": [MD + "module05_1_validation_report.json"],
     "runner": "run_module05_1_verification.sh"},
    {"id": "06", "name": "Auto weight painting & deformation optimisation", "status": "ACCEPTED", "deps": ["05.1"], "reports": [MD + "module06_validation_report.json"],
     "runner": "run_module06_verification.sh"},
    {"id": "06.1", "name": "Deformation refinement, corrective skinning & optimisation", "status": "FAILED_NEEDS_MODULE_06_2", "deps": ["06"],
     "reports": ["docs/modules/06.1/module06_1_report.md", "docs/modules/06.1/acceptance_report.json"], "runner": "run_module06_1_verification.sh",
     "acceptance": "docs/modules/06.1/acceptance_report.json"},
    {"id": "06.2", "name": "Targeted texture repair & final rig validation", "status": "IMPLEMENTED_AWAITING_REVIEW", "deps": ["06.1"],
     "reports": ["review/module06_2/module06_2_report.md", "review/module06_2/acceptance_report.json"], "runner": "run_module06_2_verification.sh",
     "acceptance": "review/module06_2/acceptance_report.json", "review_dir": "review/module06_2", "manifest": "review/module06_2/review_manifest.json",
     "branch": "module/06.2", "baseline": BASE_06_2},
    {"id": "07", "name": "Animation editor", "status": "NOT_STARTED", "deps": ["06.2"], "reports": [], "runner": None,
     "note": "must not start before the owner accepts Module 06.2"},
]


def exists(p: str | None) -> bool:
    return p is None or (ROOT / p).exists()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--impl-sha", default=None)
    ap.add_argument("--release-url", default=None)
    ap.add_argument("--pr-url", default=None)
    a = ap.parse_args()
    td = json.loads((ROOT / MD / "technical_debt.json").read_text())
    acc = ROOT / "review/module06_2/acceptance_report.json"
    acc = json.loads(acc.read_text()) if acc.exists() else {}
    index = {"schema": "huyen_thoai_fc.review_index.v1", "repository": "https://github.com/Xoi248/HuyenThoaiFC",
             "rule": "status APPROVED is only ever set from the owner's explicit acceptance; paths are repository-relative and must exist",
             "modules": []}
    missing = []
    for m in MODULES:
        accepted = m["status"] == "ACCEPTED"
        e = {"module_id": m["id"], "name": m["name"], "status": m["status"], "dependencies": m["deps"],
             "branch": m.get("branch", "main"),
             "implementation_commit": (a.impl_sha if m["id"] == "06.2" else (BASELINE_SHA if m["id"] != "07" else None)),
             "approved_commit": BASELINE_SHA if accepted else None,
             "approved_tag": BASELINE_TAG if accepted else None,
             "baseline_commit": m.get("baseline", BASELINE_SHA if m["id"] not in ("07",) else None),
             "review_dir": m.get("review_dir"), "review_manifest": m.get("manifest"),
             "acceptance_criteria": m.get("acceptance"), "reports": m["reports"], "runner": m["runner"],
             "release_url": a.release_url if m["id"] == "06.2" else None,
             "pr_url": a.pr_url if m["id"] == "06.2" else None,
             "technical_debt_refs": sorted({t["id"] for t in td if any(h.get("module") == m["id"] for h in t.get("history", []))}),
             "note": m.get("note") or ("pre-Git review package (images/GIFs) not in the repository; reproduce with the runner" if accepted else None)}
        for p in [e["review_dir"], e["review_manifest"], e["acceptance_criteria"], e["runner"], *e["reports"]]:
            if not exists(p):
                missing.append(f"{m['id']}: {p}")
        index["modules"].append(e)
    status = {"schema": "huyen_thoai_fc.project_status.v1", "repository": "https://github.com/Xoi248/HuyenThoaiFC",
              "current_module": "06.2", "current_module_status": "IMPLEMENTED_AWAITING_REVIEW",
              "recommendation_06_2": acc.get("recommendation"),
              "latest_implementation_commit": a.impl_sha, "latest_implementation_branch": "module/06.2",
              "latest_approved_commit": BASELINE_SHA, "latest_approved_tag": BASELINE_TAG + " (local tag; push pending, see docs/VERSIONING.md)",
              "approved_baseline": {"modules": "01-06", "commit": BASELINE_SHA},
              "baseline_commit_06_2": BASE_06_2,
              "modules": {m["id"]: m["status"] for m in MODULES},
              "pending_issues": acc.get("remaining_issues", []),
              "technical_debt_open": [t["id"] for t in td if t["status"] in ("OPEN", "PARTIALLY_RESOLVED")],
              "next_module": "07 (blocked until the owner accepts 06.2)",
              "release_06_2": a.release_url, "pr_06_2": a.pr_url,
              "approval_rule": "no module is APPROVED without the owner's explicit decision"}
    if missing:
        print("MISSING PATHS:", missing)
        return 1
    (ROOT / "REVIEW_INDEX.json").write_text(json.dumps(index, indent=1, ensure_ascii=False) + "\n")
    (ROOT / "PROJECT_STATUS.json").write_text(json.dumps(status, indent=1, ensure_ascii=False) + "\n")
    print("REVIEW_INDEX.json + PROJECT_STATUS.json written;", len(index["modules"]), "modules")
    return 0


if __name__ == "__main__":
    sys.exit(main())
