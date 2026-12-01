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
    {"id": "06.2", "name": "Targeted texture repair & final rig validation", "status": "ACCEPTED_WITH_CONDITIONS", "deps": ["06.1"],
     "reports": ["review/module06_2/module06_2_report.md", "review/module06_2/acceptance_report.json", "review/module06_2/USER_ACCEPTANCE.md"],
     "runner": "run_module06_2_verification.sh", "user_acceptance": "review/module06_2/USER_ACCEPTANCE.md",
     "acceptance": "review/module06_2/acceptance_report.json", "review_dir": "review/module06_2", "manifest": "review/module06_2/review_manifest.json",
     "branch": "module/06.2", "baseline": BASE_06_2},
    {"id": "07", "name": "Animation editor & automated animation authoring", "status": "ACCEPTED_WITH_CONDITIONS", "deps": ["06.2"],
     "reports": ["review/module07/module07_report.md", "review/module07/acceptance_report.json", "review/module07/USER_ACCEPTANCE.md"],
     "runner": "run_module07_verification.sh", "user_acceptance": "review/module07/USER_ACCEPTANCE.md", "acceptance": "review/module07/acceptance_report.json",
     "review_dir": "review/module07", "manifest": "review/module07/review_manifest.json", "branch": "module/07"},
    {"id": "08", "name": "Football animation library & motion quality system", "status": "M08_STATUS", "deps": ["07"], "reports": [], "runner": None,
     "branch": "module/08", "note": "candidate; not merged to main and not approved before the owner's acceptance"},
    {"id": "09", "name": "Character variants (face, kits, goalkeeper outfit)", "status": "NOT_STARTED", "deps": ["08"], "reports": [], "runner": None,
     "note": "must not start before the owner accepts Module 08"},
]


def exists(p: str | None) -> bool:
    return p is None or (ROOT / p).exists()


STATE = ROOT / "tools/repo/project_state.json"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", action="append", default=[], help="key=value stored in tools/repo/project_state.json (SHAs, URLs, statuses)")
    a = ap.parse_args()
    S = json.loads(STATE.read_text()) if STATE.exists() else {}
    for kv in a.set:
        k, v = kv.split("=", 1)
        S[k] = v or None
    STATE.write_text(json.dumps(S, indent=1, sort_keys=True) + "\n")
    td = json.loads((ROOT / MD / "technical_debt.json").read_text())
    acc = ROOT / "review/module06_2/acceptance_report.json"
    acc = json.loads(acc.read_text()) if acc.exists() else {}
    m7 = "ACCEPTED_WITH_CONDITIONS"
    m8 = S.get("m08_status", "IN_PROGRESS")
    index = {"schema": "huyen_thoai_fc.review_index.v1", "repository": "https://github.com/Xoi248/HuyenThoaiFC",
             "rule": "status APPROVED is only ever set from the owner's explicit acceptance; paths are repository-relative and must exist",
             "modules": []}
    missing = []
    for m in MODULES:
        m = dict(m)
        if m["status"] == "M08_STATUS":
            m["status"] = m8
        if m["id"] == "08" and S.get("m08_review"):
            m.update(review_dir="review/module08", manifest="review/module08/review_manifest.json", acceptance="review/module08/acceptance_report.json",
                     reports=["review/module08/module08_report.md", "review/module08/acceptance_report.json"], runner="run_module08_verification.sh")
        accepted = m["status"] == "ACCEPTED"
        mid = m["id"]
        e = {"module_id": mid, "name": m["name"], "status": m["status"], "dependencies": m["deps"],
             "branch": m.get("branch", "main"),
             "implementation_commit": {"06.2": S.get("m06_2_impl"), "07": S.get("m07_impl"), "08": S.get("m08_impl"), "09": None}.get(mid, BASELINE_SHA),
             "review_head_commit": {"06.2": S.get("m06_2_review_head"), "07": S.get("m07_handover"), "08": S.get("m08_handover")}.get(mid),
             "approved_commit": BASELINE_SHA if accepted else {"06.2": S.get("m06_2_accepted"), "07": S.get("m07_accepted")}.get(mid),
             "approved_tag": BASELINE_TAG if accepted else {"06.2": S.get("m06_2_tag"), "07": S.get("m07_tag")}.get(mid),
             "user_acceptance": m.get("user_acceptance"),
             "baseline_commit": {"06.2": BASE_06_2, "07": S.get("m06_2_accepted"), "08": S.get("m07_accepted"), "09": None}.get(mid, BASELINE_SHA),
             "review_dir": m.get("review_dir"), "review_manifest": m.get("manifest"),
             "acceptance_criteria": m.get("acceptance"), "reports": m["reports"], "runner": m["runner"],
             "release_url": {"06.2": S.get("m06_2_release"), "07": S.get("m07_release"), "08": S.get("m08_release")}.get(mid),
             "pr_url": {"06.2": S.get("m06_2_pr"), "07": S.get("m07_pr"), "08": S.get("m08_pr")}.get(mid),
             "technical_debt_refs": sorted({t["id"] for t in td if any(h.get("module") == mid for h in t.get("history", []))}),
             "note": m.get("note") or ("pre-Git review package (images/GIFs) not in the repository; reproduce with the runner" if accepted else None)}
        for p in [e["review_dir"], e["review_manifest"], e["acceptance_criteria"], e["runner"], e["user_acceptance"], *e["reports"]]:
            if not exists(p):
                missing.append(f"{mid}: {p}")
        index["modules"].append(e)
    status = {"schema": "huyen_thoai_fc.project_status.v1", "repository": "https://github.com/Xoi248/HuyenThoaiFC",
              "current_module": "08", "current_module_status": m8, "current_branch": "module/08",
              "module_06_2": {"status": "ACCEPTED_WITH_CONDITIONS", "user_acceptance": "review/module06_2/USER_ACCEPTANCE.md",
                              "test_result_recommendation": acc.get("recommendation"), "implementation_commit": S.get("m06_2_impl"),
                              "accepted_commit": S.get("m06_2_accepted"), "accepted_tag": S.get("m06_2_tag"), "pr": S.get("m06_2_pr"),
                              "release": S.get("m06_2_release"), "conditions_and_remaining_issues": acc.get("remaining_issues", [])},
              "accepted_rig_baseline": {"commit": S.get("m06_2_accepted"), "tag": S.get("m06_2_tag"),
                                        "manifest": "tests/animation/baseline/accepted_rig_manifest.json"},
              "module_07": {"status": m7, "user_acceptance": "review/module07/USER_ACCEPTANCE.md", "branch": "module/07",
                            "implementation_commit": S.get("m07_impl"), "handover_commit": S.get("m07_handover"), "accepted_commit": S.get("m07_accepted"),
                            "accepted_tag": S.get("m07_tag"), "pr": S.get("m07_pr"), "release": S.get("m07_release"),
                            "test_result_recommendation": S.get("m07_recommendation")},
              "module_08": {"status": m8, "branch": "module/08", "implementation_commit": S.get("m08_impl"), "handover_commit": S.get("m08_handover"),
                            "pr": S.get("m08_pr"), "release": S.get("m08_release"), "recommendation": S.get("m08_recommendation"),
                            "library": S.get("m08_library")},
              "latest_approved_commit": BASELINE_SHA, "latest_approved_tag": BASELINE_TAG,
              "latest_conditionally_accepted": {"module": "07", "commit": S.get("m07_accepted"), "tag": S.get("m07_tag")},
              "modules": {m["id"]: (m8 if m["status"] == "M08_STATUS" else m["status"]) for m in MODULES},
              "technical_debt_open": [t["id"] for t in td if t["status"] in ("OPEN", "PARTIALLY_RESOLVED")],
              "next_module": "09 (blocked until the owner accepts Module 08)",
              "github_blockers": [x for x in (S.get("blockers") or "").split("|") if x],
              "approval_rule": "no module is APPROVED without the owner's explicit decision; ACCEPTED_WITH_CONDITIONS is not PASS"}
    if missing:
        print("MISSING PATHS:", missing)
        return 1
    (ROOT / "REVIEW_INDEX.json").write_text(json.dumps(index, indent=1, ensure_ascii=False) + "\n")
    (ROOT / "PROJECT_STATUS.json").write_text(json.dumps(status, indent=1, ensure_ascii=False) + "\n")
    print("REVIEW_INDEX.json + PROJECT_STATUS.json written;", len(index["modules"]), "modules")
    return 0


if __name__ == "__main__":
    sys.exit(main())
