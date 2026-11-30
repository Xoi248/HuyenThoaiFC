"""Module 06.1 - pinned Module 06 baseline tracked in Git (tests/deformation_refine/baseline_module06/).
Test results folders are not in Git, so every reference to accepted Module 06 evidence resolves here first
(the original location is used when it exists, e.g. right after a Module 06 runner run; content hashes are identical)."""
from __future__ import annotations

import gzip
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BASE = ROOT / "tests/deformation_refine/baseline_module06"
MD = ROOT / "assets/characters/base/metadata"


def evidence(rel: str) -> Path:
    """rel like 'tests/auto_weights/results/render/rest_optimized_1254.png'"""
    p = ROOT / rel
    return p if p.exists() else BASE / "evidence" / Path(rel).name


def module06_pyval() -> dict:
    p = MD / "weights_python_validation.json"
    if p.exists():
        return json.loads(p.read_text())
    return json.loads(gzip.decompress((BASE / "weights_python_validation_module06.json.gz").read_bytes()))


def module06_pyval_bytes() -> bytes:
    p = MD / "weights_python_validation.json"
    return p.read_bytes() if p.exists() else gzip.decompress((BASE / "weights_python_validation_module06.json.gz").read_bytes())
