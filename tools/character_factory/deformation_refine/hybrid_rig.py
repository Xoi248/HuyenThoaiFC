#!/usr/bin/env python3
"""Module 06.2D - per-part variant assembly. Every deformable part takes its mesh entry AND its weight entry from one verified
source pair (never weights transferred by vertex index across topologies: the mesh and weights of a part always come from the
same mesh generation; the vertex count / texture hash are asserted). Mesh-level and weight-level hashes are recomputed, every
part records its provenance (source files + sha256). Rigid parts (head, boots) and the skeleton are untouched.
  python3 hybrid_rig.py spec.json           spec: {"name": "v1_3_h1", "cdef": "character_definition_v4.json",
                                                    "parts": {"arm_near": {"mesh": "mesh_definition_v1_1.json", "weights": "skin_weights_definition_v1.json"}, ...},
                                                    "default": {"mesh": "...", "weights": "..."}}
Outputs metadata/mesh_definition_<name>.json, mesh_smoke_test_weights_<name>.json, skin_weights_definition_<name>.json"""
from __future__ import annotations

import copy
import datetime
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
MD = ROOT / "assets/characters/base/metadata"
RES = "res://assets/characters/base/metadata/"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def smoke_for(mesh_file: str) -> str:
    return mesh_file.replace("mesh_definition", "mesh_smoke_test_weights")


def geom_hash(m: dict) -> str:
    return hashlib.sha256(json.dumps({k: m[k] for k in ("vertices_texture_local", "triangle_indices", "uv_coordinates", "source_offset")}, sort_keys=True).encode()).hexdigest()


def build(spec: dict) -> dict:
    name = spec["name"]
    cdef_p = MD / spec["cdef"]
    cdef = {p["id"]: p for p in json.loads(cdef_p.read_text())["parts"]}
    parts = {}
    for pid in ("neck", "torso", "arm_near", "arm_far", "pelvis", "leg_near", "leg_far"):
        parts[pid] = spec["parts"].get(pid, spec["default"])
    first = json.loads((MD / spec["default"]["mesh"]).read_text())
    mesh = copy.deepcopy(first)
    mesh["meshes"] = {}
    prov = {}
    wtemp = json.loads((MD / spec["default"]["weights"]).read_text())
    wout = copy.deepcopy(wtemp)
    wout["meshes"] = {}
    smoke_out = {"schema_version": "1.0.0", "WARNING": "smoke-test weights (comparison only), assembled per part", "single_bone": {}, "two_bone": {}}
    for pid in first["meshes"]:
        src = parts[pid]
        md = json.loads((MD / src["mesh"]).read_text())
        wd = json.loads((MD / src["weights"]).read_text())
        assert wd["mesh_definition_hash"] == sha(MD / src["mesh"]), f"{pid}: {src['weights']} was not generated for {src['mesh']}"
        me = md["meshes"][pid]
        we = wd["meshes"][pid]
        assert me["vertex_count"] == we["vertex_count"], pid
        assert me["texture_hash"] == we["texture_hash"], pid
        # the texture of the part must be the one of the target character definition
        assert me["texture_path"] == cdef[pid]["texture_path"], f"{pid}: mesh texture {me['texture_path']} != cdef {cdef[pid]['texture_path']}"
        mesh["meshes"][pid] = me
        sm = json.loads((MD / smoke_for(src["mesh"])).read_text())
        for k in ("single_bone", "two_bone"):
            if pid in sm.get(k, {}):
                smoke_out[k][pid] = sm[k][pid]
        prov[pid] = {"mesh_file": src["mesh"], "mesh_sha256": sha(MD / src["mesh"]), "weights_file": src["weights"], "weights_sha256": sha(MD / src["weights"]),
                     "mesh_set_id": md["mesh_set_id"], "weight_set_id": wd["weight_set_id"], "geometry_hash": geom_hash(me)}
        wout["meshes"][pid] = we
    mesh["mesh_set_id"] = f"base_body_v2_hybrid_mesh_{name}"
    mesh["generator_version"] = "06.2.0"
    mesh["character_definition_path"] = RES + spec["cdef"]
    mesh["character_definition_hash"] = sha(cdef_p)
    mesh["parent_mesh_set"] = {"type": "per-part hybrid", "parts": {p: v["mesh_set_id"] for p, v in prov.items()}}
    mesh["totals"] = dict(mesh["totals"])
    mesh["totals"]["vertex_count"] = sum(m["vertex_count"] for m in mesh["meshes"].values())
    mesh["totals"]["triangle_count"] = sum(m["triangle_count"] for m in mesh["meshes"].values())
    mesh["totals"]["boundary_vertex_count"] = sum(m["boundary_vertex_count"] for m in mesh["meshes"].values())
    mesh["totals"]["internal_vertex_count"] = sum(m["internal_vertex_count"] for m in mesh["meshes"].values())
    mesh["geometry_hashes"] = {p: v["geometry_hash"] for p, v in prov.items()}
    mesh["geometry_hash"] = hashlib.sha256(json.dumps(mesh["geometry_hashes"], sort_keys=True).encode()).hexdigest()
    mesh.pop("technical_debt", None)
    mesh["technical_debt_ref"] = first.get("technical_debt_ref", {"path": RES + "technical_debt.json", "embedded": False})
    mesh["provenance"] = {"module": "06.2D", "parts": prov}   # no timestamp: assembly is deterministic (same inputs -> same bytes)
    mp = MD / spec.get("mesh_out", f"mesh_definition_{name}.json")
    mp.write_text(json.dumps(mesh, indent=1, ensure_ascii=False))
    smoke_name = spec.get("mesh_out", f"mesh_definition_{name}.json").replace("mesh_definition", "mesh_smoke_test_weights")
    (MD / smoke_name).write_text(json.dumps(smoke_out, indent=1))
    # side files the weight generator reads (joint regions / quality report), assembled per part from the same mesh source
    for side in ("mesh_joint_regions", "mesh_quality_report", "mesh_coverage_report"):
        doc = None
        for pid in first["meshes"]:
            sf = MD / parts[pid]["mesh"].replace("mesh_definition", side)
            sd = json.loads(sf.read_text())
            if doc is None:
                doc = copy.deepcopy(sd)
                doc["parts"] = {}
                doc["source"] = f"06.2D per-part hybrid {name}"
            if "parts" in sd and pid in sd["parts"]:
                doc["parts"][pid] = sd["parts"][pid]
            elif side == "mesh_coverage_report":
                doc = copy.deepcopy(json.loads((MD / spec["default"]["mesh"].replace("mesh_definition", side)).read_text()))
                doc["note_06_2"] = f"coverage report of the default mesh; part meshes of {name} keep their own coverage (per-part sources in mesh provenance)"
                break
        (MD / spec.get("mesh_out", f"mesh_definition_{name}.json").replace("mesh_definition", side)).write_text(json.dumps(doc, indent=1))
    wout["weight_set_id"] = f"base_body_v2_hybrid_mesh_{name}_skin"
    wout["generator_version"] = "06.2.0"
    wout["generated"] = "06.2D deterministic assembly (see provenance)"
    wout["mesh_set_id"] = mesh["mesh_set_id"]
    wout["mesh_definition_path"] = RES + mp.name
    wout["mesh_definition_hash"] = sha(mp)
    wout["character_definition_path"] = RES + spec["cdef"]
    wout["character_definition_hash"] = sha(cdef_p)
    wout["vertex_count"] = mesh["totals"]["vertex_count"]
    wout["triangle_count"] = mesh["totals"]["triangle_count"]
    for pid, we in wout["meshes"].items():
        we["mesh_definition_hash"] = wout["mesh_definition_hash"]
    wout["optimization"] = {"assembled_from": {p: {"weights_file": v["weights_file"], "weight_set_id": v["weight_set_id"]} for p, v in prov.items()},
                            "sources": {v["weights_file"]: json.loads((MD / v["weights_file"]).read_text()).get("optimization", {}).get("local_optimisation") for v in prov.values()}}
    wout["provenance"] = mesh["provenance"]
    if spec.get("enforce_hard_caps"):
        # 06.2I: local-bone caps (torso <- upper_arm_* <= 0.35) are HARD on the final Godot arrays
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "auto_weights"))
        from hard_caps import enforce
        wout["hard_caps_06_2I"] = {pid: enforce(we) for pid, we in wout["meshes"].items()}
    wout["WARNING"] = f"per-part hybrid production weights candidate ({name}); head/boots stay rigid Sprite2D"
    wp = MD / spec.get("weights_out", f"skin_weights_definition_{name}.json")
    wp.write_text(json.dumps(wout, ensure_ascii=False))
    return {"mesh": mp.name, "weights": wp.name, "smoke": smoke_name, "vertices": mesh["totals"]["vertex_count"],
            "triangles": mesh["totals"]["triangle_count"], "parts": {p: (v["mesh_file"], v["weights_file"]) for p, v in prov.items()}}


def variant_entry(name: str, cdef: str, mesh: str | None = None, weights: str | None = None) -> dict:
    mesh = mesh or f"mesh_definition_{name}.json"
    return {"cdef": RES + cdef, "mdef": RES + mesh, "weights": RES + (weights or f"skin_weights_definition_{name}.json"),
            "smoke": RES + mesh.replace("mesh_definition", "mesh_smoke_test_weights"), "mode": "mesh_bound_production"}


if __name__ == "__main__":
    spec = json.loads(Path(sys.argv[1]).read_text())
    print(json.dumps(build(spec), indent=1))
