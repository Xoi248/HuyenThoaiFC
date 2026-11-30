#!/usr/bin/env python3
"""Module 05 — Auto Mesh Generator (data side).

  python3 tools/character_factory/auto_mesh/main.py --base assets/characters/base

Reads (read-only): V2 textures, Module 02.1 masks, character_definition.json, skeleton_definition.json,
anatomical_landmarks.json, joint_limits.json. Writes metadata/mesh_definition.json, mesh_joint_regions.json,
mesh_coverage_report.json, mesh_quality_report.json, mesh_smoke_test_weights.json, mesh_python_validation.json
and previews in debug/auto_mesh/. Never modifies a PNG, the origin, the skeleton or the character definition.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import coverage_analyzer as cov  # noqa: E402
import mesh_builder as mb  # noqa: E402
import mesh_preview_generator as prev  # noqa: E402
import mesh_validator as mv  # noqa: E402
import smoke_weights as sw  # noqa: E402
import uv_generator as uvg  # noqa: E402

SCHEMA = "1.0.0"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def r4(a) -> list:
    return np.round(np.asarray(a, float), 4).tolist()


def dump(p: Path, o) -> None:
    p.write_text(json.dumps(o, indent=1, ensure_ascii=False, default=lambda x: x.item() if hasattr(x, "item") else str(x)), encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", type=Path, default=Path("assets/characters/base"))
    ap.add_argument("--project", type=Path, default=Path("."))
    ap.add_argument("--character-definition", default="character_definition.json", help="file in <base>/metadata")
    ap.add_argument("--only", nargs="*", default=None, help="regenerate only these parts; the others are copied from --parent-mesh")
    ap.add_argument("--parent-mesh", default="mesh_definition.json")
    ap.add_argument("--config-override", type=Path, default=None, help="json merged into mesh_config parts")
    ap.add_argument("--suffix", default="", help="output suffix, e.g. _v1_1 (never overwrites the accepted v1 files)")
    ap.add_argument("--mesh-set-id", default="base_body_v2_hybrid_mesh_v1")
    ap.add_argument("--td-reference", action="store_true",
                    help="Module 06.1 (TD-23): do NOT embed technical_debt.json; store a reference + geometry-only content hashes")
    a = ap.parse_args()
    base, project = a.base.resolve(), a.project.resolve()
    cfg = json.loads((HERE / "mesh_config.json").read_text())
    if a.config_override:
        ov = json.loads(a.config_override.read_text())
        for pid, upd in ov.get("parts", {}).items():
            cfg["parts"][pid].update(upd)
        cfg["generator_version"] = ov.get("generator_version", cfg["generator_version"])
    md = base / "metadata"
    cdef_p, sdef_p = md / a.character_definition, md / "skeleton_definition.json"
    parent = json.loads((md / a.parent_mesh).read_text()) if a.only else None
    cdef, sdef = json.loads(cdef_p.read_text()), json.loads(sdef_p.read_text())
    lms = json.loads((md / "anatomical_landmarks.json").read_text())["landmarks"]
    limits = json.loads((md / "joint_limits.json").read_text())["bones"]
    protected = [p for p in (md / "mesh_definition.json", md / "character_definition.json", md / "mesh_definition_v1_1.json",
                             md / "skin_weights_definition_v1.json") if p.exists() and md / f"mesh_definition{a.suffix}.json" != p] if a.suffix else []
    guard = {p: sha(p) for p in [cdef_p, sdef_p] + protected + sorted((base / "parts_completed_v2").glob("*.png")) + [base / "source/base_idle_34.png"]}
    origin = np.array(cdef["character_origin"]["source"], float)
    bones = {b["id"]: b for b in sdef["bones"]}
    parts = {p["id"]: p for p in cdef["parts"]}
    res = lambda p: "res://" + p.resolve().relative_to(project).as_posix()  # noqa: E731

    meshes, analyses, regions_doc, quality_doc = {}, {}, {}, {}
    for pid, pcfg in cfg["parts"].items():
        if a.only and pid not in a.only:
            meshes[pid] = parent["meshes"][pid]                       # unchanged part: copied verbatim
            quality_doc[pid] = {"copied_from": a.parent_mesh}
            regions_doc[pid] = parent["meshes"][pid]["joint_regions"]
            from alpha_analyzer import analyse_part
            analyses[pid] = analyse_part(base, parts[pid], pcfg["pad"])
            continue
        r = mb.build_part(base, parts[pid], pcfg, lms, bones, origin, cfg["coverage_margin_px"])
        p = parts[pid]
        V, T = r["V"], r["T"]
        q = dict(r["quality"])
        mins = q.pop("per_triangle_min_angle")
        from alpha_analyzer import _res_to_file
        tex = _res_to_file(base, p["texture_path"])
        m = {
            "part_id": pid, "renderer_type": "Polygon2D", "texture_path": p["texture_path"], "texture_hash": sha(tex),
            "texture_width": p["texture_size"][0], "texture_height": p["texture_size"][1], "source_offset": p["source_offset"],
            "polygon_position_character": r4(np.array(p["source_offset"]) - origin),
            "z_index": p["z_index"], "rigid_bone": pcfg["rigid_bone"],
            "vertices_texture_local": r4(V), "vertices_character_local": r4(uvg.to_character(V, p["source_offset"], origin)),
            "uv_coordinates": r4(r["uv"]["uv_pixels"]), "uv_outside_texture_bounds": r["uv"]["outside_texture_bounds"],
            "boundary_vertex_count": r["boundary_count"], "internal_vertex_count": int(len(V) - r["boundary_count"]),
            "vertex_count": int(len(V)), "triangle_count": int(len(T)), "triangle_indices": T.reshape(-1).astype(int).tolist(),
            "winding_convention": "all triangles counter-clockwise in a y-down frame (positive (b-a)x(c-a))",
            "contour_constraints": [list(map(int, c)) for c in r["constraints"]],
            "vertex_kinds": r["kinds"], "vertex_tags": r["tags"], "region_labels": r["labels"],
            "joint_regions": r["regions"], "candidate_bone_ids": pcfg["candidates"],
            "reconstructed_region_vertex_ids": r["recon_ids"], "seam_vertex_ids": r["seam_vertex_ids"],
            "mesh_quality_metrics": q, "triangle_min_angles": r4(mins), "coverage_metrics": r["coverage"],
            "simplification": r["simplification"], "alpha_analysis": r["alpha"]["stats"], "geometry_padding_px": pcfg["pad"],
            "known_limitations": [],
        }
        if pid == "pelvis":
            s0 = V[r["seam_vertex_ids"]].tolist() if r["seam_vertex_ids"] else []
            crotch = np.array(lms["crotch"]["source"]) - np.array(p["source_offset"])
            m["seam_polyline"] = r4([V[min(range(m["boundary_vertex_count"]), key=lambda i: np.linalg.norm(V[i] - crotch))]] + s0)
            m["known_limitations"].append("one-piece shorts: the two legs share the waist/central region; the inseam constraint keeps triangles from bridging the legs below the pelvis centre, cross-influence above it is left to Module 06 weights")
        if pid.startswith("arm_far"):
            m["known_limitations"].append("TD-06: inner-edge lineart missing on the far arm (Module 01 fringe transfer); the mesh covers the existing pixels only, it does not restore lineart")
        for rg in r["regions"]:
            if not rg["inside_mesh_domain"]:
                m["known_limitations"].append(f"{rg['joint_id']}: anatomical joint is {rg['distance_to_texture_px']:.1f} px outside this texture (texture coverage, see mesh_coverage_report.json)")
        meshes[pid] = m
        analyses[pid] = r["alpha"]
        regions_doc[pid] = r["regions"]
        quality_doc[pid] = {"vertices": m["vertex_count"], "boundary": m["boundary_vertex_count"], "internal": m["internal_vertex_count"],
                            "triangles": m["triangle_count"], **q, "simplification": r["simplification"], "coverage": r["coverage"]}
        print(f"{pid:9s} V={m['vertex_count']:4d} (B {m['boundary_vertex_count']}, I {m['internal_vertex_count']}) T={m['triangle_count']:4d} "
              f"minangle={q['min_angle_deg']:.1f} cover={r['coverage']['alpha_coverage_ratio']:.4f}")
    # validation (python geometry)
    pyval = []
    for pid, m in meshes.items():
        pyval += mv.validate_mesh(m, m["coverage_metrics"])
    # smoke weights (temporary) + analytic bend geometry test
    smoke = {"schema_version": SCHEMA, "WARNING": "TEMPORARY smoke-test weights for Module 05 technical checks. NOT production weights (Module 06).",
             "single_bone": {pid: {"bone": m["rigid_bone"]} for pid, m in meshes.items()}, "two_bone": {}}
    analytic = {}
    for pid in sw.TWO_BONE:
        tb = sw.two_bone(meshes[pid], lms)
        smoke["two_bone"][pid] = {"joint": tb["joint"], "blend_half_width_px": tb["blend_half_width_px"],
                                  "bones": {b: r4(w) for b, w in tb["bones"].items()}}
        child = list(tb["bones"].keys())[1]
        sign = int(limits.get(child, {}).get("anatomical_motion_sign", 1))
        analytic[pid] = {str(ang): sw.analytic_bend(meshes[pid], lms, sign * ang) for ang in (0, 15, 30, 45, 60, 90)}
    # coverage
    dbg = base / ("debug/auto_mesh" + a.suffix)
    dbg.mkdir(parents=True, exist_ok=True)
    covrep = cov.run(base, meshes, dbg / ("anatomical_joint_coverage" + (a.suffix.replace("_v1_1", "_v3") if a.suffix else "") + ".png"), a.character_definition)
    covrep["per_part_texture_coverage"] = {pid: m["coverage_metrics"] for pid, m in meshes.items()}
    covrep["character_definition"] = a.character_definition
    totals = {k: int(sum(m[k] for m in meshes.values())) for k in ("vertex_count", "triangle_count", "boundary_vertex_count", "internal_vertex_count")}
    mesh_def = {
        "schema_version": SCHEMA, "mesh_set_id": a.mesh_set_id, "generator_version": cfg["generator_version"],
        **({"parent_mesh_set": {"path": res(md / a.parent_mesh), "sha256": sha(md / a.parent_mesh), "regenerated_parts": a.only}} if a.only else {}),
        "character_definition_path": res(cdef_p), "character_definition_hash": sha(cdef_p),
        "skeleton_definition_path": res(sdef_p), "skeleton_definition_hash": sha(sdef_p),
        "body_base_id": cdef["body_base_id"], "character_id": cdef["character_id"], "source_image_size": cdef["source_image_size"],
        "character_origin": cdef["character_origin"]["source"],
        "coordinate_system": {"vertices_texture_local": "pixels from the texture top-left, +Y down",
                              "vertices_character_local": "texture_local + source_offset - character_origin",
                              "polygon2d": "Polygon2D.position = source_offset - character_origin (inside DeformableRenderRoot, identity in VisualRoot = Skeleton2D space); Polygon2D.polygon = vertices_texture_local -> source_offset applied once"},
        "uv_convention": {"space": "texture pixels", "uv_equals_vertex": True, "polygon2d_texture_offset": [0, 0], "polygon2d_texture_scale": [1, 1],
                          "note": "Godot 4.7.2 Polygon2D.uv is in texture pixels (divided by texture size internally); verified by per-part render (M15/M23)"},
        "vertex_order": "boundary outline first (closed loop, Polygon2D outline), internal vertices last (internal_vertex_count)",
        "triangulation_method": "conforming constrained Delaunay: scipy.spatial.Delaunay + constraint segment recovery by midpoint insertion; triangles classified after all outline edges exist",
        "deformable_parts": list(meshes.keys()), "rigid_parts": cfg["rigid_parts"], "totals": totals,
        "meshes": meshes,
    }
    if a.td_reference:
        # TD-23: geometry hash depends only on geometry; the (mutable) technical debt log is referenced, never embedded
        def ghash(m):
            return hashlib.sha256(json.dumps([m["texture_hash"], m["vertices_texture_local"], m["triangle_indices"], m["uv_coordinates"],
                                              m["internal_vertex_count"], m["polygon_position_character"]]).encode()).hexdigest()
        per = {pid: ghash(m) for pid, m in meshes.items()}
        mesh_def["geometry_hashes"] = per
        mesh_def["geometry_hash"] = hashlib.sha256(json.dumps(per, sort_keys=True).encode()).hexdigest()
        mesh_def["technical_debt_ref"] = {"path": res(md / "technical_debt.json"), "embedded": False,
                                          "note": "TD-23: technical debt is tracked separately; changing it never changes this definition"}
    else:
        mesh_def["technical_debt"] = json.loads((md / "technical_debt.json").read_text())
    dump(md / f"mesh_definition{a.suffix}.json", mesh_def)
    dump(md / f"mesh_joint_regions{a.suffix}.json", {"schema_version": SCHEMA, "source": "Module 04 anatomical landmarks (test pivots not used)", "parts": regions_doc})
    dump(md / f"mesh_quality_report{a.suffix}.json", {"schema_version": SCHEMA, "totals": totals, "parts": quality_doc, "analytic_bend_geometry_test": analytic})
    dump(md / f"mesh_coverage_report{a.suffix}.json", covrep)
    dump(md / f"mesh_smoke_test_weights{a.suffix}.json", smoke)
    dump(md / f"mesh_python_validation{a.suffix}.json", {"tests": pyval, "passed": all(t["status"] == "PASS" for t in pyval)})
    prev.sheets(base, meshes, dbg)
    prev.texture_coverage(base, meshes, analyses, dbg)
    for p, h in guard.items():
        assert sha(p) == h, f"{p} was modified"
    fails = [t for t in pyval if t["status"] != "PASS"]
    for t in fails:
        print("[FAIL]", t["id"], t["part"], t["name"], json.dumps(t["details"])[:300])
    print(f"totals {totals} python tests {len(pyval) - len(fails)}/{len(pyval)} PASS")
    for j, v in covrep["joints"].items():
        print(f"  coverage {j:13s} {v['status']:25s} {v['deficit']['estimated_missing_area_px'] if v['deficit'] else ''}")
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
