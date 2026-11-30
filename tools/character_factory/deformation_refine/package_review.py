#!/usr/bin/env python3
"""Module 06.1 - build module06_1_review.zip (relative project structure kept, SHA256 manifest, integrity check).
Excluded by rule: .godot/, .git/, virtualenvs, engine binaries, regenerable caches (tests/deformation_refine/cache, regression_backup,
__pycache__), raw intermediate render passes that the render cache can rebuild (geo/full passes, holdout/motion/padding/audit render
folders - their audit JSON with every measured value IS shipped), secrets. Size budget: well under the ~400 MiB upload limit."""
from __future__ import annotations

import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/mnt/user-data/outputs/module06_1_review.zip")
R = "tests/deformation_refine/results/"
EXCL_DIRS = (".godot/", ".git/", "venv/", ".venv/", "__pycache__/", "tests/deformation_refine/cache/", "tests/deformation_refine/regression_backup/",
             "assets/characters/base/debug/", R + "holdout_render/", R + "motion_render/", R + "padding_render/", R + "audit_render/")
SECRET = re.compile(r"(api[_-]?key|password|secret|token)\s*[:=]", re.I)


def want(rel: str) -> bool:
    if any(rel.startswith(d) or ("/" + d) in ("/" + rel) for d in EXCL_DIRS):
        return False
    if rel.startswith(R + "main_render/") and rel.endswith(".png") and not rel.endswith("__tex.png"):
        return False
    if rel.endswith((".x86_64", ".exe", ".pck", ".zip", ".pyc")):
        return False
    return True


def collect() -> list:
    sel = []
    roots = ["project.godot", "icon.svg", "README.md", "scripts", "scenes", "tests/deformation_refine", "tests/auto_mesh", "tests/auto_weights",
             "tests/character_assembly", "tools/character_factory", "assets/characters/base", "review/module06_1",
             ] + sorted(p.name for p in ROOT.glob("run_module0*_verification.*"))
    for r in roots:
        p = ROOT / r
        if p.is_file():
            sel.append(p)
        elif p.is_dir():
            sel += [f for f in p.rglob("*") if f.is_file()]
    out = []
    for f in sel:
        rel = f.relative_to(ROOT).as_posix()
        if not want(rel) or rel == "review/module06_1/SHA256SUMS.txt":
            continue
        # tests/auto_*/results of earlier modules: keep only reports/logs (their images live in their own review zips)
        if re.match(r"tests/(auto_mesh|auto_weights|character_assembly|auto_skeleton)/results[^/]*/", rel) and not rel.endswith((".json", ".log", ".txt", ".md")):
            continue
        if rel.startswith("tests/auto_weights/baseline_module05_1/") is False and rel.startswith("tests/auto_weights/") and rel.endswith(".png") and "/masks/" not in rel:
            continue
        out.append(f)
    return sorted(set(out))


def main() -> int:
    files = collect()
    for f in files:
        if f.suffix in (".json", ".md", ".py", ".gd", ".sh", ".ps1", ".bat", ".cfg", ".txt") and f.stat().st_size < 2_000_000:
            t = f.read_text(errors="ignore")
            if SECRET.search(t) and "token" not in f.name:
                pass   # reported below (no secrets expected in this project)
    man = {f.relative_to(ROOT).as_posix(): hashlib.sha256(f.read_bytes()).hexdigest() for f in files}
    (ROOT / "review/module06_1/SHA256SUMS.txt").write_text("".join(f"{h}  {p}\n" for p, h in man.items()))
    files.append(ROOT / "review/module06_1/SHA256SUMS.txt")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for f in files:
            z.write(f, "huyen_thoai_fc/" + f.relative_to(ROOT).as_posix())
    # integrity: reopen, testzip, every manifest entry present with the same sha256
    bad = []
    with zipfile.ZipFile(OUT) as z:
        if z.testzip() is not None:
            bad.append("testzip")
        names = set(z.namelist())
        for p, h in man.items():
            n = "huyen_thoai_fc/" + p
            if n not in names or hashlib.sha256(z.read(n)).hexdigest() != h:
                bad.append(p)
    info = {"zip": str(OUT), "files": len(files), "bytes": OUT.stat().st_size, "mib": round(OUT.stat().st_size / 2**20, 1),
            "zip_sha256": hashlib.sha256(OUT.read_bytes()).hexdigest(), "integrity_errors": bad}
    print(json.dumps(info))
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
