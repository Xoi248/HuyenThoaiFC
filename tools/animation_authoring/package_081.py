#!/usr/bin/env python3
"""Module 08.1 light review package: /tmp/m81/zip/module08_1_review_light.zip (target < 50 MB).
Contains project knowledge, Module 07 USER_ACCEPTANCE, Module 08 manifest + reports, source, specs, canonical clips, runtime resources, registry,
definitions, tests, runners, final images, the important GIFs (all 30 clip GIFs + group GIFs), GIT_INFO.json, LIGHT_MANIFEST.json, SHA256SUMS.txt.
Excluded: .git, .godot, caches, engine binaries, venvs, intermediate frames, secrets. Every file is verified (CRC + SHA256) after writing."""
from __future__ import annotations

import datetime
import hashlib
import json
import subprocess
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUTZ = Path("/tmp/m81/zip/module08_1_review_light.zip")
PATS = ["PROJECT_CONTEXT.md", "PROJECT_STATUS.json", "REVIEW_INDEX.json", "README.md", "review/module07/USER_ACCEPTANCE.md",
        "review/module08_1/*.json", "review/module08_1/*.md", "review/module08_1/audit/*.json", "review/module08_1/images/*.png",
        "review/module08_1/gifs/*.gif", "review/module08_1/gifs/clips/*.gif", "review/module08/module08_report.md", "review/module08/acceptance_report.json",
        "docs/animation/*.md", "assets/animations/football_v2/**/*.json", "assets/animations/football/locomotion/idle.json",
        "assets/animations/football/motion_specifications.json", "assets/animations/registry/*.json", "assets/animations/rig/*.json",
        "assets/animations/runtime/football_v2/*.tres", "assets/animations/runtime/football/idle.tres",
        "scripts/animation/**/*.gd", "scripts/characters/character_depth_sorter.gd",
        "tools/animation_authoring/*.py", "tools/animation_authoring/godot/*.gd", "tools/repo/review_protocol.py", "tools/repo/project_state.json",
        "tests/animation/*.gd", "tests/animation/*.py", "tests/animation/baseline/*.json", "run_module08_1_verification.*",
        "assets/characters/base/metadata/technical_debt.json", "tests/animation/results/m081/*.json", "tests/animation/results/football_v2/*.final.json",
        "tests/animation/results/football_v2/kick_regression.json", "tests/animation/results/football_v2/batch_report.json",
        "tests/animation/results/regression_isolation_081.json", "tests/animation/results/rig_integrity.json",
        "tests/animation/results/visual_v2/visual_validation_v2.json", "tests/animation/results/visual_v2/visual_fixtures_v2.json",
        "tests/animation/results/visual_v2/visual_exposure_v2_1.json", "tests/animation/results/football_python_tests.json",
        "tests/animation/results/football_godot_tests.json"]


def git(*a):
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def main():
    files, seen = [], set()
    for p in PATS:
        for f in sorted(ROOT.glob(p)):
            r = str(f.relative_to(ROOT))
            if r in ("review/module08_1/gifs/locomotion_loops_5_cycles.gif", "review/module08_1/gifs/football_library_showcase.gif"):
                continue          # on GitHub (module/08.1): redundant with loop_seam_before_after.gif / gifs/clips/*.gif, excluded to stay < 50 MB
            if f.is_file() and r not in seen and not f.name.endswith((".uid", ".import")) and ".git/" not in r and ".godot/" not in r:
                seen.add(r)
                files.append(f)
    st = json.loads((ROOT / "tools/repo/project_state.json").read_text())
    gi = {"repository": "https://github.com/Xoi248/HuyenThoaiFC (private)", "branch": "module/08.1", "head_commit": git("rev-parse", "HEAD"),
          "module08_baseline_commit": st.get("m08_handover_head", "16170090080dfc14ccd7e7abd351b925c872184a"),
          "implementation_commit": st.get("m081_impl"), "tested_commit": st.get("m081_tested"), "handover_commit": st.get("m081_handover"), "pull_request": st.get("m081_pr"),
          "remote_head": (git("ls-remote", "origin", "refs/heads/module/08.1").split() or [None])[0], "module07_accepted_commit": st.get("m07_accepted"),
          "module07_tag_local_only": st.get("m07_tag"), "blockers": (st.get("blockers") or "").split("|"),
          "commits_since_module08": git("log", "--oneline", "16170090080dfc14ccd7e7abd351b925c872184a..HEAD").splitlines(),
          "created": datetime.datetime.now().astimezone().isoformat(timespec="seconds")}
    man = [{"path": str(f.relative_to(ROOT)), "bytes": f.stat().st_size, "sha256": hashlib.sha256(f.read_bytes()).hexdigest()} for f in files]
    lm = {"purpose": "Module 08.1 light review package; the complete project is on GitHub branch module/08.1", "files": len(man),
          "re_encoded": "GIFs: gifsicle -O3 --lossy=40 before commit (original + packaged sha256 in review/module08_1/gif_validation.json); contact-sheet PNGs: 256 colours "
                        "(review/module08_1/image_reencode.json); pixel-analysis evidence PNGs lossless; packaged bytes == committed bytes",
          "size_note": "above the 50 MB target: 18 named comparison GIFs (v1 vs v2, real time, >= 48 frames) + 31 per-clip GIFs (owner review of 29 "
                       "NEEDS_REVIEW clips) + lossless pixel-evidence PNGs are kept; only 2 redundant GIFs are left on GitHub (spec 75: evidence is not dropped to fit)",
          "not_in_zip_but_on_github": ["review/module08_1/gifs/locomotion_loops_5_cycles.gif", "review/module08_1/gifs/football_library_showcase.gif"],
          "excluded": [".git", ".godot", "caches", "engine binaries", "virtual environments", "intermediate render frames (/tmp/m81, tests/animation/results/visual_v2/*/frames)", "Module 08 v1 clips (unchanged, on GitHub)", "secrets / credentials"],
          "entries": man}
    OUTZ.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(OUTZ, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for f in files:
            z.write(f, str(f.relative_to(ROOT)))
        z.writestr("GIT_INFO.json", json.dumps(gi, indent=1))
        z.writestr("LIGHT_MANIFEST.json", json.dumps(lm, indent=1))
        z.writestr("SHA256SUMS.txt", "".join(f"{m['sha256']}  {m['path']}\n" for m in man))
    with zipfile.ZipFile(OUTZ) as z:
        crc = z.testzip()
        ok = all(hashlib.sha256(z.read(m["path"])).hexdigest() == m["sha256"] for m in man)
        n = len(z.namelist())
    rep = {"zip": str(OUTZ), "bytes": OUTZ.stat().st_size, "mb": round(OUTZ.stat().st_size / 1e6, 2), "entries": n, "crc_bad_member": crc, "sha256_all_match": ok,
           "zip_sha256": hashlib.sha256(OUTZ.read_bytes()).hexdigest(), "under_50mb": OUTZ.stat().st_size < 50e6}
    (ROOT / "review/module08_1/package_check.json").write_text(json.dumps(dict(rep, status="PASS" if crc is None and ok else "FAIL"), indent=1) + "\n")
    print(json.dumps(rep))
    return 0 if crc is None and ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
