#!/usr/bin/env python3
"""Module 05.1 - assemble metadata/module05_1_validation_report.json from the files produced by
run_module05_1_verification.* (Godot + Python). Nothing is declared PASS unless the producing step ran (exit 0) and its
result file exists; otherwise NOT_TESTED."""
from __future__ import annotations

import datetime
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[3]
BASE = ROOT / "assets/characters/base"
MD = BASE / "metadata"
R = ROOT / "tests/auto_mesh/results_v1_1"
R0 = ROOT / "tests/auto_mesh/baseline_module05"


def load(p: Path):
    try:
        return json.loads(p.read_text())
    except Exception:
        return None


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> None:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from build_mesh_report import NAMES as MNAMES  # noqa: E402
    man = load(R / "run_manifest_module05_1.json") or {}
    steps = {s["name"]: s for s in man.get("steps", [])}
    ok = lambda n: n in steps and steps[n].get("exit_code") == 0  # noqa: E731
    gd = load(R / "godot_mesh_test_results.json") or {}
    pyv = load(MD / "mesh_python_validation_v1_1.json") or {}
    rv = load(R / "mesh_render_validation.json") or {}
    ov = load(R / "overlap_validation.json") or {}
    gif = load(R / "mesh_gif_validation.json") or {}
    sk = load(MD / "skeleton_validation_report.json") or {}
    tex = load(R / "module05_1_texture_checks.json") or {}
    hip = load(R / "hip_deformation_metrics.json") or {}
    hgif = load(R / "module05_1_gif_validation.json") or {}
    prov = load(MD / "leg_near_v3_provenance.json") or {}
    m1 = load(MD / "mesh_definition.json") or {}
    m11 = load(MD / "mesh_definition_v1_1.json") or {}
    cov1 = load(MD / "mesh_coverage_report_v1_1.json") or {}
    jca2 = load(BASE / "debug/auto_skeleton/joint_coverage_analysis.json") or {}
    jca3 = load(BASE / "debug/auto_mesh_v1_1/joint_coverage_analysis_hip_near_v3.json") or {}

    gd_by = {t["id"]: t for t in gd.get("tests", [])}
    py_by: dict = {}
    for t in pyv.get("tests", []):
        py_by.setdefault(t["id"], []).append(t)
    godot_ran = ok("godot_mesh_tests_v1_1") and gd.get("mesh_set") == "v1_1"
    render_ok = ok("godot_render_v1_1") and ok("python_render_compare_v1_1")
    m_tests = []
    for mid, name in MNAMES.items():
        e = {"id": mid, "name": name, "python_geometry": "N/A", "godot_runtime": "N/A", "godot_rendering": "N/A"}
        if mid in py_by:
            e["python_geometry"] = "PASS" if all(t["status"] == "PASS" for t in py_by[mid]) else "FAIL"
        if mid in gd_by:
            e["godot_runtime"] = gd_by[mid]["status"] if godot_ran else "NOT_TESTED"
        if mid == "M20" and "M20-data" in gd_by:
            e["godot_runtime"] = gd_by["M20-data"]["status"] if godot_ran else "NOT_TESTED"
        if mid in ("M20", "M21", "M22", "M23", "M24"):
            e["godot_rendering"] = rv.get(mid, {}).get("status", "NOT_TESTED") if render_ok else "NOT_TESTED"
            if mid == "M24":
                e["render_details"] = rv.get("M24", {}).get("metrics", {}).get("pair")
                e["note"] = "vs Module 04 skeleton_idle_render.png (V2 rigid). Criteria: no shift, IoU>=0.9999, no missing px, opaque max diff<=3"
            if mid in ("M21", "M22"):
                e["render_details"] = {"inverted_triangles_by_angle": rv.get(mid, {}).get("inverted_triangles_by_angle")}
        if mid == "M28":
            e["godot_rendering"] = ov.get("status", "NOT_TESTED") if ok("godot_overlap_v1_1") and ok("python_overlap_compare_v1_1") else "NOT_TESTED"
        if mid == "M29":
            e["godot_rendering"] = gif.get("status", "NOT_TESTED") if ok("godot_deformation_v1_1") and ok("python_pack_mesh_motion_v1_1") else "NOT_TESTED"
            e["render_details"] = {k: {kk: v[kk] for kk in ("n_frames", "distinct_frames", "passed")} for k, v in gif.get("files", {}).items()}
        if mid == "M30":
            reg = ok("module04_regression") and sk.get("summary", {}).get("godot_fail", 1) == 0 and sk.get("summary", {}).get("not_tested", 1) == 0
            e["godot_runtime"] = "PASS" if reg else ("FAIL" if "module04_regression" in steps else "NOT_TESTED")
            e["godot_details"] = sk.get("summary")
        cols = [e["python_geometry"], e["godot_runtime"], e["godot_rendering"]]
        e["status"] = "FAIL" if "FAIL" in cols else ("NOT_TESTED" if "NOT_TESTED" in cols else ("PASS" if "PASS" in cols else "NOT_TESTED"))
        m_tests.append(e)

    # ---------------- C tests
    C = {}
    tex_ok = ok("python_texture_checks")
    for cid in ("C01", "C02", "C03", "C04", "C05", "C06", "C10"):
        t = tex.get(cid, {})
        C[cid] = {"name": t.get("name"), "status": t.get("status", "NOT_TESTED") if tex_ok else "NOT_TESTED", "evidence": {k: v for k, v in t.items() if k not in ("name", "status")}}
    # C07 rest pose vs Module 05 baseline (Godot renders both)
    sums = (R0 / "SHA256SUMS").read_text().split() if (R0 / "SHA256SUMS").is_file() else []
    base_png = R0 / "mesh_rest_render.png"
    new_png = R / "render/mesh_rest_render.png"
    if render_ok and base_png.is_file() and new_png.is_file():
        a = np.asarray(Image.open(base_png).convert("RGBA")).astype(int)
        b = np.asarray(Image.open(new_png).convert("RGBA")).astype(int)
        d = np.abs(a - b)
        ch = d.max(axis=2) > 0
        ys, xs = np.nonzero(ch)
        # where are the changed pixels relative to the pelvis texture?
        c3 = {p["id"]: p for p in (load(MD / "character_definition_v3.json") or {"parts": []})["parts"]}
        pel = np.asarray(Image.open(BASE / c3["pelvis"]["texture_path"].split("assets/characters/base/", 1)[1]).convert("RGBA"))[..., 3]
        po = np.array(c3["pelvis"]["source_offset"], int)
        px, py = xs - po[0], ys - po[1]
        inside = (px >= 0) & (py >= 0) & (px < pel.shape[1]) & (py < pel.shape[0])
        pav = np.zeros(len(xs), int)
        pav[inside] = pel[py[inside], px[inside]]
        sil_same = bool(((a[..., 3] > 0) == (b[..., 3] > 0)).all())
        ident = bool((d == 0).all())
        C["C07"] = {"name": "Rest pose pixel comparison", "status": "PASS" if ident else "NEEDS_REVIEW",
                    "target": "pixel-identical to Module 05 mesh_rest_render.png",
                    "baseline_sha256": sha(base_png), "baseline_sha_recorded_before_05_1": sums[0] if sums else None, "new_sha256": sha(new_png),
                    "pixel_identical": ident, "changed_px": int(ch.sum()), "changed_px_gt2": int((d.max(axis=2) > 2).sum()), "max_channel_diff": int(d.max()),
                    "per_channel_max_diff_rgba": d.reshape(-1, 4).max(0).tolist(), "alpha_before_on_changed": sorted(set(int(v) for v in np.unique(a[..., 3][ch]))),
                    "alpha_after_on_changed": sorted(set(int(v) for v in np.unique(b[..., 3][ch]))),
                    "changed_bbox_source": [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())] if len(xs) else None,
                    "changed_px_under_pelvis_alpha_ge_250": int((pav >= 250).sum()), "changed_px_elsewhere": int((pav < 250).sum()),
                    "silhouette_identical": sil_same, "m24_criteria_vs_module04": rv.get("M24", {}).get("status"),
                    "root_cause": "TD-08: pelvis interior alpha is 253/254, not 255. The new hidden skin of leg_near_v3 now lies under it, so "
                                  "1/255 of it is composited through: alpha 253/254 -> 254/255 and RGB +-1..2. Silhouette, position and every "
                                  "pixel outside the pelvis are identical. Making it pixel-identical needs either modifying the pelvis texture "
                                  "(forbidden by the spec) or removing the hip extension (defeats TD-12). Not self-fixable within the rules -> needs approval.",
                    "self_fix_attempted": "analysed: no allowed change can hide pixels under alpha 254 (the 05.1 rules forbid pelvis edits; leg_near must cover the hip)"}
    else:
        C["C07"] = {"name": "Rest pose pixel comparison", "status": "NOT_TESTED"}
    # C08 hip deformation
    hip_ok = ok("godot_hip_probe") and ok("python_hip_analysis") and bool(hip)
    if hip_ok:
        pr = hip["probes"]
        rest = {v: pr["0"][v]["seam_gap_px"] for v in ("mesh_v11_A", "mesh_v11_B")}
        soft = [e for e in pr.values() if e["class"] in ("REST", "SOFT")]
        stress = [e for e in pr.values() if e["class"] == "STRESS"]
        soft_ok = all(e[v]["seam_gap_px"] <= rest[v] and e[v]["visible_reconstructed_skin_px"] == 0 and
                      all(m["inverted_triangles"] == 0 for m in e[v]["mesh"].values()) for e in soft for v in ("mesh_v11_A", "mesh_v11_B"))
        warn = []
        for e_k, e in pr.items():
            if e["class"] != "STRESS":
                continue
            for v in ("mesh_v11_A", "mesh_v11_B"):
                if e[v]["visible_reconstructed_skin_px"]:
                    warn.append(f"{e_k} deg {v}: {e[v]['visible_reconstructed_skin_px']} px reconstructed skin visible")
                inv = {p: m["inverted_triangles"] for p, m in e[v]["mesh"].items() if m["inverted_triangles"]}
                if inv:
                    warn.append(f"{e_k} deg {v}: inverted triangles {inv} (TEMPORARY weights)")
        C["C08"] = {"name": "Hip deformation coverage", "status": ("PASS" if soft_ok else "FAIL"), "stress_warnings": warn,
                    "criterion": "REST/SOFT (|thigh|<=30): seam gap <= rest value (art cracks only), 0 visible reconstructed px, 0 inverted triangles, groups A and B. STRESS (30<|a|<=60): measured and reported",
                    "summary": hip["summary"], "per_angle": {k: {"class": e["class"], **{v: {kk: vv for kk, vv in e[v].items() if kk != "mesh"} | ({"mesh": e[v]["mesh"]} if "mesh" in e[v] else {})
                                                                                      for v in ("mesh_v1_A", "mesh_v1_B", "mesh_v11_A", "mesh_v11_B")}} for k, e in pr.items()},
                    "method": hip["method"]}
        cb = hip["combined"]
        cb_vis = {k: {v: e[v]["visible_reconstructed_skin_px"] for v in ("mesh_v11_A", "mesh_v11_B")} for k, e in cb.items()}
        cb_inv = {k: {v: {p: m["inverted_triangles"] for p, m in e[v]["mesh"].items()} for v in ("mesh_v11_A", "mesh_v11_B")} for k, e in cb.items()}
        cb_gap = {k: {v: e[v]["seam_gap_px"] for v in ("rigid_v2", "mesh_v1_A", "mesh_v1_B", "mesh_v11_A", "mesh_v11_B")} for k, e in cb.items()}
        rest_gap = pr["0"]["mesh_v11_A"]["seam_gap_px"]
        c9_ok = all(max(x.values()) <= 1 for x in cb_vis.values()) and all(max(x[v] for v in ("mesh_v11_A", "mesh_v11_B")) <= rest_gap for x in cb_gap.values())
        C["C09"] = {"name": "Combined pose smoke", "status": "PASS" if c9_ok else "FAIL",
                    "criterion": "every pose renders in Godot; visible reconstructed skin <= 1 px; hip seam gap <= rest value; inversions reported (TEMPORARY weights)",
                    "poses_deg": {k: e["pose_deg"] for k, e in cb.items()}, "visible_reconstructed_px": cb_vis, "seam_gap_px": cb_gap, "inverted_triangles": cb_inv,
                    "warnings": [f"{k} {v}: {inv}" for k, x in cb_inv.items() for v, inv in x.items() if any(inv.values())]}
    else:
        C["C08"] = {"name": "Hip deformation coverage", "status": "NOT_TESTED"}
        C["C09"] = {"name": "Combined pose smoke", "status": "NOT_TESTED"}
    C["C11"] = {"name": "22-instance independence", "status": gd_by.get("M27", {}).get("status", "NOT_TESTED") if godot_ran else "NOT_TESTED", "evidence": gd_by.get("M27", {}).get("details")}
    C["C12"] = {"name": "CharacterDepthSorter regression", "status": ov.get("status", "NOT_TESTED") if ok("godot_overlap_v1_1") and ok("python_overlap_compare_v1_1") else "NOT_TESTED",
                "evidence": ov.get("summary")}
    C = {k: C[k] for k in sorted(C)}

    L0, L1 = m1["meshes"]["leg_near"], m11["meshes"]["leg_near"]
    hipv = lambda mm: sum(1 for t in mm["vertex_tags"] if "hip_near:row" in (t if isinstance(t, str) else "|".join(t)))  # noqa: E731
    hip_rows = lambda mm: len({tg.split(":row")[1] for t in mm["vertex_tags"] for tg in (t.split("|") if isinstance(t, str) else t) if tg.startswith("hip_near:row")})  # noqa: E731
    m_fail = [t["id"] for t in m_tests if t["status"] == "FAIL"]
    m_nt = [t["id"] for t in m_tests if t["status"] == "NOT_TESTED"]
    c_fail = [k for k, v in C.items() if v["status"] == "FAIL"]
    c_rev = [k for k, v in C.items() if v["status"] == "NEEDS_REVIEW"]
    c_nt = [k for k, v in C.items() if v["status"] == "NOT_TESTED"]
    td12_met = not c_fail and not c_nt and not m_fail and not m_nt and all(C[k]["status"] == "PASS" for k in ("C04", "C05", "C06", "C08", "C09"))
    rep = {
        "module": "05.1 Targeted Joint Coverage Repair (hip_near)", "generated": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "godot_executed": bool(steps), "godot_version": man.get("godot_version"), "godot_executable": man.get("godot_executable"), "os": man.get("os"),
        "rendering": "gl_compatibility / opengl3 (" + str((load(R / "hip/hip_manifest.json") or {}).get("adapter")) + ")",
        "run_manifest": "tests/auto_mesh/results_v1_1/run_manifest_module05_1.json", "steps": man.get("steps"),
        "texture": {"old": {"path": prov.get("parent_texture_path"), "sha256": prov.get("parent_texture_sha256"), "size": prov.get("old_texture_size"), "source_offset": prov.get("old_source_offset")},
                    "new": {"path": prov.get("new_texture_path"), "sha256": prov.get("new_texture_sha256"), "size": prov.get("new_texture_size"), "source_offset": prov.get("new_source_offset")},
                    "v2_pixel_shift_in_v3": prov.get("v2_pixel_shift_in_new_texture"),
                    "reconstruction_pixel_count": prov.get("added_pixels"), "transition_pixels_replaced": prov.get("transition_pixels_replaced"),
                    "original_pixel_diffs": {k: tex.get("C02", {}).get(k) for k in ("original_visible_changed", "v2_nonzero_alpha_pixels_changed", "v2_nonzero_alpha_changed_outside_transition_mask", "v2_transparent_pixels_filled_by_extension")},
                    "provenance": "metadata/leg_near_v3_provenance.json", "method": "procedural (contour fit + tangent continuation + hip cap, flat skin colour from hidden V2 cap, alpha mask clipped to pelvis interior); no AI generation, no manual edit"},
        "coverage": {"before": tex.get("C04", {}).get("before"), "after": tex.get("C04", {}).get("after"),
                     "module04_rigid_rotation_indicator": {"v2": jca2.get("joints", {}).get("hip_near", {}).get("anatomical"), "v3": jca3.get("joints", {}).get("hip_near", {}).get("anatomical"),
                                                           "note": "Module 04 Python indicator (rigid rotation, opaque->transparent in a 60 px band). Unchanged 3598 -> 3598: it counts the area the moving leg vacates below the shorts hem, not a pelvis/leg seam. The Godot seam measurement (C08) is the relevant one."}},
        "hip_vertices": {"before": {"hip_row_vertices": hipv(L0), "rows": hip_rows(L0), "m16": tex.get("C05", {}).get("before")},
                         "after": {"hip_row_vertices": hipv(L1), "rows": hip_rows(L1), "m16": tex.get("C05", {}).get("after")}},
        "mesh": {"mesh_set_before": m1.get("mesh_set_id"), "mesh_set_after": m11.get("mesh_set_id"), "parent": m11.get("parent_mesh_set"),
                 "leg_near_before": {k: L0[k] for k in ("vertex_count", "triangle_count", "boundary_vertex_count", "internal_vertex_count")},
                 "leg_near_after": {k: L1[k] for k in ("vertex_count", "triangle_count", "boundary_vertex_count", "internal_vertex_count")},
                 "totals_before": m1.get("totals"), "totals_after": m11.get("totals"), "other_meshes_identical": tex.get("C10", {}).get("identical_parts")},
        "rest_comparison": C.get("C07"), "hip_deformation": C.get("C08"), "combined_pose": C.get("C09"),
        "temporary_weights": {"group_A": "mesh_bound_single: pelvis 100% pelvis, leg_near 100% thigh_near (Module 05 binding)",
                              "group_B": "mesh_smoke_hip_coordinated: one continuous spatial field shared by pelvis and leg_near (tools/character_factory/auto_mesh/hip_coordinated_weights.py); TEMPORARY, not production",
                              "file": "metadata/mesh_smoke_test_weights_v1_1.json (section hip_coordinated)",
                              "comparison_file": "metadata/mesh_smoke_test_weights_v1_hip_compare.json (same field on the accepted v1 mesh, for before/after only)",
                              "history": "first field (tag-based pelvis near-leg) tore the crotch: 10 inverted triangles, edge stretch 9.55 at 60 deg -> replaced"},
        "module05_tests": m_tests, "module05_summary": {"pass": sum(t["status"] == "PASS" for t in m_tests), "fail": m_fail, "not_tested": m_nt},
        "c_tests": C, "c_summary": {"pass": [k for k, v in C.items() if v["status"] == "PASS"], "fail": c_fail, "needs_review": c_rev, "not_tested": c_nt},
        "gif_validation": hgif, "module05_gif_regression": {k: {kk: v[kk] for kk in ("n_frames", "distinct_frames", "passed", "sha256")} for k, v in gif.get("files", {}).items()},
        "td_status": {
            "TD-12": {"status": "RESOLVED_PENDING_C07_APPROVAL" if td12_met and c_rev == ["C07"] else ("RESOLVED" if td12_met and not c_rev else "OPEN"),
                      "criteria": {"anatomical hip inside leg_near alpha": C["C04"]["status"], ">=3 hip rows": C["C05"]["status"], "alpha continuity / hidden": C["C06"]["status"],
                                   "hip deformation soft range": C["C08"]["status"], "combined poses": C["C09"]["status"], "rest pose": C["C07"]["status"]},
                      "note": "coverage deficit removed (hip inside texture, 4 hip rows, coverage OK). Rest render differs by <=2/255 under the pelvis only (C07, TD-08) -> needs Đại ca approval before TD-12 is closed as RESOLVED."},
            "TD-08": {"status": "OPEN", "note": "now also the cause of the C07 deviation"},
            "TD-16": "OUT_OF_SCOPE", "TD-17": "OUT_OF_SCOPE", "TD-18": "OUT_OF_SCOPE", "TD-19": "OUT_OF_SCOPE", "production_weights": "OUT_OF_SCOPE (Module 06)",
            "TD-20": {"status": "OPEN (new)", "issue": "Group B TEMPORARY hip weights at STRESS angles (45-60 deg): up to 5 inverted triangles per part and a small crotch notch; seam gap and visible reconstruction stay 0/rest", "module_to_resolve": "06"},
            "TD-21": {"status": "OPEN (new)", "issue": "The V2 hidden cap of leg_near keeps its drawn dark outline (V2 pixels may not be changed); it now sits inside leg_near_v3 under the shorts. Not visible in any 05.1 pose; could show if Module 06 weights open the shorts far beyond 60 deg", "module_to_resolve": "06 (check) / reconstruction v4 only if seen"}},
        "files_created": sorted(set(["assets/characters/base/parts_completed_v3/leg_near_v3.png", "assets/characters/base/parts_completed_v3/leg_near_v3.png.import",
                                     "assets/characters/base/reconstruction_masks_v3/ (.gdignore, leg_near/*.png)", "assets/characters/base/metadata/character_definition_v3.json",
                                     "assets/characters/base/metadata/leg_near_v3_provenance.json", "assets/characters/base/metadata/mesh_definition_v1_1.json",
                                     "assets/characters/base/metadata/mesh_joint_regions_v1_1.json", "assets/characters/base/metadata/mesh_quality_report_v1_1.json",
                                     "assets/characters/base/metadata/mesh_coverage_report_v1_1.json", "assets/characters/base/metadata/mesh_smoke_test_weights_v1_1.json",
                                     "assets/characters/base/metadata/mesh_smoke_test_weights_v1_hip_compare.json", "assets/characters/base/metadata/mesh_python_validation_v1_1.json",
                                     "assets/characters/base/metadata/module05_1_validation_report.json", "assets/characters/base/debug/auto_mesh_v1_1/*",
                                     "tools/character_factory/auto_mesh/hip_reconstruction.py", "tools/character_factory/auto_mesh/mesh_config_v1_1.json",
                                     "tools/character_factory/auto_mesh/hip_coordinated_weights.py", "tools/character_factory/auto_mesh/module05_1_texture_checks.py",
                                     "tools/character_factory/auto_mesh/analyze_hip_probes.py", "tools/character_factory/auto_mesh/module05_1_previews.py",
                                     "tools/character_factory/auto_mesh/pack_hip_motion.py", "tools/character_factory/auto_mesh/build_module05_1_report.py",
                                     "tests/auto_mesh/mesh_test_config.gd", "tests/auto_mesh/hip_deformation_probe.gd", "tests/auto_mesh/baseline_module05/*",
                                     "scenes/characters/MeshBaseCharacter_v1_1.tscn", "run_module05_1_verification.sh/.ps1/.bat"])),
        "files_modified": ["tools/character_factory/auto_mesh/main.py (options --character-definition/--only/--parent-mesh/--config-override/--suffix/--mesh-set-id; defaults = Module 05 behaviour)",
                           "tools/character_factory/auto_mesh/alpha_analyzer.py, coverage_analyzer.py, mesh_preview_generator.py (texture/mask paths read from the part entry instead of hard-coded V2)",
                           "tools/character_factory/auto_skeleton/coverage_analysis.py (options --character-definition/--out/--only; defaults unchanged)",
                           "scripts/characters/mesh/mesh_renderer_builder.gd (+ render mode mesh_smoke_hip_coordinated, TEMPORARY)",
                           "tests/auto_mesh/run_mesh_tests.gd, render_validation.gd, deformation_smoke_test.gd, tests/character_assembly/overlap_test.gd (user arg --mesh-set=v1_1; default = v1)",
                           "assets/characters/base/metadata/technical_debt.json (TD-12, TD-08 notes; TD-20, TD-21 added)"],
        "unchanged_guarantees": {"v2_textures": "sha256 asserted by hip_reconstruction.py and main.py", "character_definition.json": sha(MD / "character_definition.json"),
                                 "mesh_definition.json (accepted v1)": sha(MD / "mesh_definition.json"), "skeleton_definition.json": sha(MD / "skeleton_definition.json"),
                                 "mesh_smoke_test_weights.json (v1)": sha(MD / "mesh_smoke_test_weights.json"), "pelvis texture": sha(BASE / "parts_completed_v2/pelvis.png"),
                                 "hip_near landmark (source)": (load(MD / "anatomical_landmarks.json") or {}).get("landmarks", {}).get("hip_near", {}).get("source")},
        "blockers": ["C07 not pixel-identical (max diff 2/255 under the pelvis, TD-08) -> Đại ca decides: accept the deviation, or allow quantising pelvis interior alpha to 255 in a versioned copy (TD-08 proposal)"] if c_rev else [],
        "module06_started": False,
    }
    # technical_debt.json (idempotent)
    tdp = MD / "technical_debt.json"
    td = load(tdp) or []
    byid = {t["id"]: t for t in td}
    t12 = byid.get("TD-12")
    if t12 is not None:
        t12["status"] = rep["td_status"]["TD-12"]["status"]
        t12["module05_1_notes"] = ["leg_near_v3 (versioned, V2 kept) extends the hidden thigh to cover the anatomical hip: hip inside alpha, coverage OK, 4 hip joint rows (mesh v1.1).",
                                   "Godot hip probes 0..+-60 deg: seam gap stays at the rest value (art cracks), 0 visible reconstructed px in REST/SOFT; group B (TEMPORARY weights) 0 visible.",
                                   "Rest render differs from Module 05 by <=2/255 under the pelvis only (TD-08) -> C07 NEEDS_REVIEW; close as RESOLVED after approval.",
                                   "Note: the Module 04 rigid-rotation indicator stays 3598 px because it counts the area the leg vacates below the hem, not a seam."]
    t08 = byid.get("TD-08")
    if t08 is not None:
        t08["module05_1_notes"] = ["Cause of the 05.1 C07 deviation: new hidden skin under pelvis alpha 253/254 shifts the rest render by <=2/255 (7865 px, silhouette identical)."]
    for nid, item in (("TD-20", {"area": "hip_temporary_weights", "module_to_resolve": "06", "severity": "low", "status": "OPEN",
                                  "issue": rep["td_status"]["TD-20"]["issue"], "proposal": "Module 06 auto weight painting; keep a continuous field shared by pelvis and leg_near.",
                                  "evidence": "tests/auto_mesh/results_v1_1/hip_deformation_metrics.json"}),
                      ("TD-21", {"area": "leg_near_v3_hidden_outline", "module_to_resolve": "06 (check)", "severity": "low", "status": "OPEN",
                                  "issue": rep["td_status"]["TD-21"]["issue"], "proposal": "Check with Module 06 weights; only if visible, a v4 reconstruction (needs approval).",
                                  "evidence": "review/module05_1/hip_near_reconstruction_comparison.png"})):
        if nid not in byid:
            td.append({"id": nid, **item})
    tdp.write_text(json.dumps(td, indent=1, ensure_ascii=False))
    (MD / "module05_1_validation_report.json").write_text(json.dumps(rep, indent=1, ensure_ascii=False, default=lambda x: x.item() if hasattr(x, "item") else str(x)))
    print("M tests", rep["module05_summary"])
    print("C tests", {k: v["status"] for k, v in C.items()})
    print("TD-12", rep["td_status"]["TD-12"]["status"])


if __name__ == "__main__":
    main()
