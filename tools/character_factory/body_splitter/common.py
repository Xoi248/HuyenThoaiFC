"""Shared helpers: config loading, scale conversion, logging, errors."""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

LOG = logging.getLogger("body_splitter")

REFERENCE_SIZE = 1254  # pixel values in config named *_at_1254 are scaled from this size


class SplitterError(RuntimeError):
    """Raised for any condition that must stop the pipeline with a clear message."""


@dataclass
class Profile:
    raw: dict[str, Any]
    width: int
    height: int

    @property
    def parts(self) -> list[dict[str, Any]]:
        return self.raw["parts"]

    @property
    def part_names(self) -> list[str]:
        return [p["name"] for p in self.parts]

    def part(self, name: str) -> dict[str, Any]:
        for p in self.parts:
            if p["name"] == name:
                return p
        raise SplitterError(f"Unknown part '{name}' in config")

    def label_of(self, name: str) -> int:
        return int(self.part(name)["id"])

    def z_of(self, name: str) -> int:
        return int(self.part(name)["suggested_z_index"])

    def px(self, value_at_1254: float) -> float:
        """Scale a pixel distance defined for a 1254px-wide source to the actual source."""
        return value_at_1254 * min(self.width, self.height) / REFERENCE_SIZE

    def to_px(self, nx: float, ny: float) -> tuple[int, int]:
        """Normalized (x / width, y / height — same convention as normalized_bounding_box) -> pixel."""
        return (min(self.width - 1, int(round(nx * self.width))), min(self.height - 1, int(round(ny * self.height))))


def load_config(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise SplitterError(f"Config not found: {path}")
    try:
        cfg = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SplitterError(f"Config is not valid JSON ({path}): {exc}") from exc
    names = [p["name"] for p in cfg["parts"]]
    ids = [p["id"] for p in cfg["parts"]]
    if len(names) != 10 or len(set(names)) != 10 or len(set(ids)) != 10:
        raise SplitterError("Config must define exactly 10 uniquely named/numbered parts")
    if 0 in ids:
        raise SplitterError("Part id 0 is reserved for 'unowned'")
    return cfg


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def setup_logging(verbose: bool) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s | %(levelname)-7s | %(message)s",
        datefmt="%H:%M:%S",
    )
