"""Module 06 - candidate bones per mesh from the anatomical joint tree of the part (weight_config.parts), checked
against the skeleton and the near/far isolation rules. A bone outside this list can never receive weight."""
from __future__ import annotations


def part_tree(pcfg: dict, joints: dict) -> tuple[str, dict]:
    children: dict = {}
    for jid in pcfg["joints"]:
        j = joints[jid]
        children.setdefault(j.parent, []).append(jid)
    return pcfg["root"], children


def candidates(pid: str, pcfg: dict, joints: dict, skeleton_bones: list, iso: dict) -> list:
    bones = [pcfg["root"]] + [joints[j].child for j in pcfg["joints"]]
    out = []
    for b in bones:
        if b not in skeleton_bones:
            raise ValueError(f"{pid}: bone {b} not in skeleton_definition")
        if b not in out:
            out.append(b)
    for part, bad_suffix in iso["forbidden_pairs"]:
        if part == pid:
            bad = [b for b in out if b.endswith(bad_suffix)]
            if bad:
                raise ValueError(f"{pid}: forbidden cross-side bones {bad}")
    return out


def forbidden_report(pid: str, bones: list) -> dict:
    side = "near" if pid.endswith("_near") else ("far" if pid.endswith("_far") else None)
    if side is None:
        return {"rule": "central part", "cross_side_bones": [b for b in bones if b.endswith("_near") or b.endswith("_far")]}
    other = "_far" if side == "near" else "_near"
    return {"rule": f"{pid} must not use *{other} bones", "violations": [b for b in bones if b.endswith(other)]}
