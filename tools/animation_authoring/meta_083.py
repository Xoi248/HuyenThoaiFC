#!/usr/bin/env python3
"""Module 08.3 project metadata (PROJECT_STATUS.json, REVIEW_INDEX.json, PROJECT_CONTEXT.md, README.md, tools/repo/project_state.json).
  python3 meta_083.py --tested <sha> --recommendation <STATUS> [--pr <url>]"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def rw(p, f):
    d = json.loads((ROOT / p).read_text())
    f(d)
    (ROOT / p).write_text(json.dumps(d, indent=1, ensure_ascii=False) + "\n")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tested", required=True)
    ap.add_argument("--recommendation", required=True)
    ap.add_argument("--pr", default=None)
    a = ap.parse_args()
    acc = json.loads((ROOT / "review/module08_3/acceptance_report.json").read_text())

    def ps(d):
        d["current_module"] = "08.3"
        d["current_module_status"] = "IMPLEMENTED_AWAITING_REVIEW"
        d["current_branch"] = "module/08.3"
        if "module_08_2" in d:
            d["module_08_2"]["status"] = "GOLDEN_GATE_NEEDS_REFINEMENT"
        d["module_08_3"] = {"status": "IMPLEMENTED_AWAITING_REVIEW", "scope": "Golden Six + 15 Golden transitions only (24 clips + gk_recover frozen)",
                            "branch": "module/08.3", "parent_commit": "4db95fa52e1cf084baf37eecb5e9b90143b8e59f", "module08_2_tested_commit": "07fa0eaea0d78570656b7eee0dda1b26bcaec635",
                            "tested_commit": a.tested, "report": "review/module08_3/module08_3_report.md", "acceptance": "review/module08_3/acceptance_report.json",
                            "visual_acceptance": "review/module08_3/GOLDEN_VISUAL_ACCEPTANCE.md", "technical_gate": acc["golden_gates"]["technical_gate"],
                            "visual_gate": acc["golden_gates"]["visual_gate"], "approved": False, "recommendation": a.recommendation, "pr": a.pr, "release": "not created"}
        d["module_status_summary"] = {"06.2": "ACCEPTED_WITH_CONDITIONS", "07": "ACCEPTED_WITH_CONDITIONS", "08": "NEEDS_ANIMATION_REFINEMENT",
                                      "08.1": "NEEDS_ANIMATION_REFINEMENT", "08.2": "GOLDEN_GATE_NEEDS_REFINEMENT", "08.3": "IMPLEMENTED_AWAITING_REVIEW (" + a.recommendation + ")"}
        d["next_module"] = "09 (blocked until the owner accepts Module 08 / 08.1 / 08.2 / 08.3)"
    rw("PROJECT_STATUS.json", ps)

    def ri(d):
        mods = d["modules"]
        for m in mods:
            if m["module_id"] == "08.2":
                m["status"] = "GOLDEN_GATE_NEEDS_REFINEMENT"
            if m["module_id"] in ("08", "08.1"):
                m["status"] = "NEEDS_ANIMATION_REFINEMENT"
        entry = {"module_id": "08.3", "name": "Transition Finalization & Visual Acceptance (Golden scope)", "status": "IMPLEMENTED_AWAITING_REVIEW",
                 "dependencies": ["08", "08.1", "08.2"], "branch": "module/08.3", "implementation_commit": a.tested, "review_head_commit": None, "approved_commit": None,
                 "approved_tag": None, "user_acceptance": None, "baseline_commit": "4db95fa52e1cf084baf37eecb5e9b90143b8e59f", "review_dir": "review/module08_3",
                 "review_manifest": "review/module08_3/review_manifest.json", "acceptance_criteria": "review/module08_3/acceptance_report.json",
                 "reports": ["review/module08_3/module08_3_report.md", "review/module08_3/GOLDEN_VISUAL_ACCEPTANCE.md"], "runner": "run_module08_3_verification.sh",
                 "release_url": None, "pr_url": a.pr, "technical_debt_refs": ["TD-28", "TD-32", "TD-35", "TD-36", "TD-37", "TD-38"],
                 "recommendation": a.recommendation, "note": "Golden scope only - not a full-library acceptance; not APPROVED"}
        d["modules"] = [m for m in mods if m["module_id"] != "08.3"]
        idx = next((i for i, m in enumerate(d["modules"]) if m["module_id"] == "09"), len(d["modules"]))
        d["modules"].insert(idx, entry)
        for m in d["modules"]:
            if m["module_id"] == "09":
                m["dependencies"] = ["08", "08.1", "08.2", "08.3"]
                m["note"] = "must not start before the owner accepts Module 08 / 08.1 / 08.2 / 08.3"
    rw("REVIEW_INDEX.json", ri)
    rw("tools/repo/project_state.json", lambda d: d.update({"m083_branch": "module/08.3", "m083_tested": a.tested, "m083_status": "IMPLEMENTED_AWAITING_REVIEW",
                                                             "m083_recommendation": a.recommendation, "m083_pr": a.pr}))
    c = (ROOT / "PROJECT_CONTEXT.md").read_text()
    row = ("| 08.3 | Transition Finalization & Visual Acceptance (branch `module/08.3`, cha = 08.2 `4db95fa`): 15 Golden transitions qua contact-aware bridge "
           "(bảng bake `transition_bridges_v1.json`), sprint geometry sửa cục bộ (v4), validator lineart_v1, dossier nghiệm thu visual Golden Six — "
           f"**ứng viên, chờ nghiệm thu** (`review/module08_3/module08_3_report.md`, khuyến nghị {a.recommendation}) |")
    if "| 08.3 |" in c:
        lines = [ln if not ln.startswith("| 08.3 |") else row for ln in c.splitlines()]
        c = "\n".join(lines) + "\n"
    else:
        c = c.replace("| 09 | Character variants", row + "\n| 09 | Character variants", 1)
    c = c.replace("chỉ khi 08 / 08.1 / 08.2 được nghiệm thu", "chỉ khi 08 / 08.1 / 08.2 / 08.3 được nghiệm thu")
    (ROOT / "PROJECT_CONTEXT.md").write_text(c)
    rd = (ROOT / "README.md").read_text()
    sec = ("\n## Module 08.3 - Transition Finalization & Visual Acceptance (candidate, chua nghiem thu)\n\n"
           "* 15 Golden transitions: contact-aware bridge (`assets/animations/registry/transition_bridges_v1.json`, runtime `TransitionBridge`, "
           "`FootballAnimLibrary.transition`); moi cap khac giu profile 08.2.\n"
           "* Sprint v4 (`assets/animations/football_v3_3/locomotion/sprint.json`), lineart_v1, dossier `review/module08_3/GOLDEN_VISUAL_ACCEPTANCE.md`.\n"
           "* Chay: `./run_module08_3_verification.sh --all` (hoac `--transition run->normal_shot`). Bao cao: `review/module08_3/module08_3_report.md`.\n")
    if "## Module 08.3" not in rd:
        rd += sec
    (ROOT / "README.md").write_text(rd)
    print("metadata updated", a.tested, a.recommendation, a.pr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
