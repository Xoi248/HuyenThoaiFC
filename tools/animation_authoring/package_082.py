#!/usr/bin/env python3
"""Module 08.2 light review package: /tmp/m82/zip/module08_2_review_light.zip (target < 50 MB).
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
OUTZ = Path("/tmp/m82/zip/module08_2_review_light.zip")
PATS = ["PROJECT_CONTEXT.md", "PROJECT_STATUS.json", "REVIEW_INDEX.json", "README.md", "review/module06_2/USER_ACCEPTANCE.md", "review/module07/USER_ACCEPTANCE.md",
        "review/module08_2/*.json", "review/module08_2/*.md", "review/module08_2/images/*.png", "review/module08_2/plots/*.png", "review/module08_2/gifs/*.gif",
        "review/module08_1/module08_1_report.md", "review/module08_1/acceptance_report.json", "review/module08_1/golden_six_validation.json",
        "review/module08/acceptance_report.json",
        "docs/animation/*.md", "assets/animations/football_v3/**/*.json", "assets/animations/football/locomotion/idle.json",
        "assets/animations/football_v2/motion_specifications_v2.json", "assets/animations/football_v2/locomotion/*.json",
        "assets/animations/football_v2/passing/short_pass.json", "assets/animations/football_v2/shooting/normal_shot.json",
        "assets/animations/registry/*.json", "assets/animations/rig/*.json",
        "assets/animations/runtime/football_v3/*.tres", "assets/animations/runtime/football/idle.tres",
        "scripts/animation/**/*.gd", "scripts/characters/character_depth_sorter.gd",
        "tools/animation_authoring/*.py", "tools/animation_authoring/godot/*.gd", "tools/repo/review_protocol.py", "tools/repo/project_state.json",
        "tests/animation/*.gd", "tests/animation/*.py", "tests/animation/baseline/*.json", "run_module08_2_verification.*",
        "assets/characters/base/metadata/technical_debt.json", "tests/animation/results/m082/*.json", "tests/animation/results/football_v3/*.json",
        "tests/animation/results/regression_isolation_082.json", "tests/animation/results/rig_integrity.json",
        "tests/animation/results/visual_v3/visual_validation_v3.json", "tests/animation/results/visual_v3/s0/test_assets/*.png",
        "tests/animation/results/visual_v3/lossless/*.png"]


def git(*a):
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def main():
    files, seen = [], set()
    for p in PATS:
        for f in sorted(ROOT.glob(p)):
            r = str(f.relative_to(ROOT))
            if f.is_file() and r not in seen and not f.name.endswith((".uid", ".import")) and ".git/" not in r and ".godot/" not in r:
                seen.add(r)
                files.append(f)
    st = json.loads((ROOT / "tools/repo/project_state.json").read_text())
    gi = {"repository": "https://github.com/Xoi248/HuyenThoaiFC (private)", "branch": "module/08.2", "head_commit": git("rev-parse", "HEAD"),
          "module08_1_baseline_head": "3428c822a42a67105adfb07fa1ec6bfba4693c32", "module08_1_tested_commit": "64e26f6f35855a7548f07bada8254ccbdfc7dbee",
          "tested_commit": st.get("m082_tested"), "pull_request": st.get("m082_pr"),
          "remote_head": (git("ls-remote", "origin", "refs/heads/module/08.2").split() or [None])[0], "module07_accepted_commit": st.get("m07_accepted"),
          "module07_tag_local_only": st.get("m07_tag"), "blockers": (st.get("blockers") or "").split("|"),
          "commits_since_module08_1": git("log", "--oneline", "3428c822a42a67105adfb07fa1ec6bfba4693c32..HEAD").splitlines(),
          "created": datetime.datetime.now().astimezone().isoformat(timespec="seconds")}
    man = [{"path": str(f.relative_to(ROOT)), "bytes": f.stat().st_size, "sha256": hashlib.sha256(f.read_bytes()).hexdigest()} for f in files]
    lm = {"purpose": "Module 08.2 light review package (Golden Six); the complete project is on GitHub branch module/08.2", "files": len(man),
          "re_encoded": "GIFs: 96-128 colour palette by the Godot-render pipeline (review_08.save_gif), no frame removed or duplicated; images/plots PNG; "
                        "the pixel-exact evidence (rest pose, validator fixtures, test-only textures) is lossless PNG at render resolution",
          "excluded": [".git", ".godot", "caches", "engine binaries", "virtual environments", "intermediate render frames (/tmp/m82, tests/animation/results/visual_v3/*/frames)",
                       "Module 08 v1 / 08.1 v2 frozen clips (unchanged, on GitHub; hashes in review/module08_2/frozen_clip_manifest.json)", "secrets / credentials"],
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
           "zip_sha256": hashlib.sha256(OUTZ.read_bytes()).hexdigest(), "under_50mb": OUTZ.stat().st_size < 50e6,
           "size_note": None if OUTZ.stat().st_size < 50e6 else "target < 50 MB NOT met. Remaining content is mandatory evidence: Golden GIFs (6), 5-cycle GIFs (3), transition / ball GIFs, lossless PNG evidence (pixel-exact). All PNGs were already recompressed losslessly (optipng, pixel-identical) and the 4 supporting GIFs re-encoded with --lossy=100 (review/module08_2/gif_validation.json reencode_round_2). Going lower would require dropping or downscaling Golden / 5-cycle GIFs or lossy lossless-evidence, which the spec forbids."}
    (ROOT / "review/module08_2/package_check.json").write_text(json.dumps(dict(rep, status="PASS" if crc is None and ok else "FAIL"), indent=1) + "\n")
    print(json.dumps(rep))
    return 0 if crc is None and ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
