#!/usr/bin/env python3
"""Module 08 light review package: /tmp/m8/zip/module08_review_light.zip (target < 50 MB).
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
OUTZ = Path("/tmp/m8/zip/module08_review_light.zip")
PATS = ["PROJECT_CONTEXT.md", "PROJECT_STATUS.json", "REVIEW_INDEX.json", "README.md", "review/module07/USER_ACCEPTANCE.md", "review/module08/*.json", "review/module08/*.md",
        "review/module08/images/*.png", "review/module08/gifs/*.gif", "review/module08/gifs/clips/*.gif", "docs/animation/*.md",
        "assets/animations/football/**/*.json", "assets/animations/registry/*.json", "assets/animations/rig/*.json", "assets/animations/runtime/football/*.tres",
        "assets/animations/specs/kick_probe.spec.json", "assets/animations/probes/kick_probe.json", "assets/animations/probes/blend_transition_probe.json",
        "scripts/animation/**/*.gd", "scenes/tools/football_animation_showcase/*", "scenes/tools/animation_editor/*.tscn", "scripts/characters/character_depth_sorter.gd",
        "tools/animation_authoring/*.py", "tools/animation_authoring/godot/*.gd", "tools/repo/review_protocol.py", "tools/repo/project_state.json",
        "tests/animation/*.gd", "tests/animation/*.py", "tests/animation/baseline/*.json", "run_module08_verification.*",
        "assets/characters/base/metadata/technical_debt.json", "tests/animation/results/football_*.json", "tests/animation/results/football/*.final.json",
        "tests/animation/results/football/kick_regression.json", "tests/animation/results/football/batch_report.json", "tests/animation/results/regression_isolation_08.json",
        "tests/animation/results/benchmark_08.json", "tests/animation/results/benchmark_07_rerun.json", "tests/animation/results/rig_integrity.json",
        "tests/animation/results/godot_animation_tests.json", "tests/animation/results/python_tests.json", "tests/animation/results/visual/*.json"]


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
    gi = {"repository": "https://github.com/Xoi248/HuyenThoaiFC (private)", "branch": "module/08", "head_commit": git("rev-parse", "HEAD"),
          "implementation_commit": st.get("m08_impl"), "handover_commit": st.get("m08_handover"), "pull_request": st.get("m08_pr"),
          "remote_head": (git("ls-remote", "origin", "refs/heads/module/08").split() or [None])[0], "module07_accepted_commit": st.get("m07_accepted"),
          "module07_tag_local_only": st.get("m07_tag"), "blockers": (st.get("blockers") or "").split("|"),
          "commits_since_module07": git("log", "--oneline", f"{st.get('m07_accepted', 'HEAD')}..HEAD").splitlines(),
          "created": datetime.datetime.now().astimezone().isoformat(timespec="seconds")}
    man = [{"path": str(f.relative_to(ROOT)), "bytes": f.stat().st_size, "sha256": hashlib.sha256(f.read_bytes()).hexdigest()} for f in files]
    lm = {"purpose": "Module 08 light review package; the complete project is on GitHub branch module/08", "files": len(man),
          "re_encoded": "none - GIFs / PNGs are the committed review files (original hash == packaged hash)",
          "excluded": [".git", ".godot", "caches", "engine binaries", "virtual environments", "intermediate render frames (/tmp/m8)", "secrets / credentials"],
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
    (ROOT / "tests/animation/results/package_08.json").write_text(json.dumps(rep, indent=1) + "\n")
    print(json.dumps(rep))
    return 0 if crc is None and ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
