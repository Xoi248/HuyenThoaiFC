"""Builds one deformable part mesh: alpha -> contour -> joint regions -> interior -> conforming CDT -> UV."""
from __future__ import annotations

import cv2
import numpy as np

import contour_extractor as ce
import interior_vertex_generator as ivg
import joint_region_analyzer as jra
import triangulation_engine as te
import uv_generator as uvg
from alpha_analyzer import analyse_part


def _seg_dist(p: np.ndarray, a: np.ndarray, b: np.ndarray) -> float:
    ab = b - a
    t = float(np.clip(np.dot(p - a, ab) / max(np.dot(ab, ab), 1e-9), 0, 1))
    return float(np.linalg.norm(a + t * ab - p))


def build_part(base, part: dict, pcfg: dict, lms: dict, bones: dict, origin: np.ndarray, margin: float) -> dict:
    pid = part["id"]
    offset = np.array(part["source_offset"], float)
    al = analyse_part(base, part, pcfg["pad"])
    domain, visible = al["domain"], al["visible"]
    regions = jra.joint_regions(pid, pcfg, lms, offset, domain)
    zones = [(np.array(r["centre_texture_local"]), max(r["deformation_radius_px"], pcfg["spacing_joint"]) * 1.3) for r in regions]

    def near_joint(p) -> bool:
        return any(np.linalg.norm(p - c) <= rad for c, rad in zones)

    def eps_of(p):
        return pcfg["eps_joint"] if near_joint(p) else pcfg["eps_body"]

    def edge_of(p):
        return pcfg["edge_joint"] if near_joint(p) else pcfg["edge_body"]

    dense = ce.dense_contour(domain)
    forced = []
    seam_start = None
    if "seam" in pcfg:
        crotch = np.array(lms[pcfg["seam"]["from_landmark"]]["source"], float) - offset
        seam_start = int(np.argmin(np.hypot(*(dense - crotch).T)))
        forced.append(seam_start)
    keep = ce.simplify(dense, eps_of, forced)
    simplified_count = len(keep)
    keep, added1, left1 = ce.refine_coverage(dense, keep, visible, margin)
    keep = ce.densify(dense, keep, edge_of)
    keep, added2, left2 = ce.refine_coverage(dense, keep, visible, margin)
    # merge boundary clusters (consecutive vertices < 0.4 x local edge) when coverage allows it
    keep, decimated = ce.decimate_clusters(dense, keep, visible, margin, lambda p: 0.4 * edge_of(p), set(forced))
    left2 = len(ce.coverage_violations(dense[keep], visible, margin))
    boundary = dense[keep]
    # seam (pelvis inseam): boundary vertex at the crotch -> pelvis centre
    seam_pts = np.zeros((0, 2))
    seam_poly = None
    if seam_start is not None:
        s0 = dense[seam_start]
        s1 = np.array(lms[pcfg["seam"]["to_landmark"]]["source"], float) - offset
        L = np.linalg.norm(s1 - s0)
        m = max(1, int(round(L / pcfg["spacing_joint"])))
        seam_pts = np.array([s0 + (s1 - s0) * k / m for k in range(1, m + 1)])
        seam_poly = np.vstack([s0[None], seam_pts])
    interior, kinds, tags = ivg.generate(boundary, domain, regions, pcfg, seam_poly)
    B = len(boundary)
    pts = np.vstack([boundary, seam_pts, interior])
    vkind = ["boundary"] * B + ["seam"] * len(seam_pts) + kinds
    vtag = [""] * B + ["seam"] * len(seam_pts) + tags
    loop = list(range(B))
    cons = [(i, (i + 1) % B) for i in range(B)]
    if len(seam_pts):
        chain = [keep.index(seam_start)] + list(range(B, B + len(seam_pts)))
        cons += list(zip(chain[:-1], chain[1:]))
    P, T, loop2, cons2, rec = te.triangulate(pts, cons, loop)
    # final order: boundary loop first (Godot outline), then every other vertex (internal_vertex_count at the end)
    rest = [i for i in range(len(P)) if i not in set(loop2)]
    order = loop2 + rest
    remap = {old: new for new, old in enumerate(order)}
    V = P[order]
    T = np.vectorize(remap.get)(T)
    kinds_all = vkind + ["boundary_recovered" if i in set(loop2) else "seam_recovered" for i in range(len(vkind), len(P))]
    tags_all = vtag + [""] * (len(P) - len(vtag))
    kinds_final = [kinds_all[o] for o in order]
    tags_final = [tags_all[o] for o in order]
    boundary_count = len(loop2)
    cons_final = [(remap[a], remap[b]) for a, b in cons2]
    q = te.quality(V, T)
    uv = uvg.make_uv(V, part["texture_size"][0], part["texture_size"][1])
    # labels: nearest candidate bone segment (character space) + joint regions + pelvis logical regions
    Vc = uvg.to_character(V, part["source_offset"], origin)
    labels = []
    for i, v in enumerate(Vc):
        lab = []
        dists = {b: _seg_dist(v, np.array(bones[b]["character_start"]), np.array(bones[b]["character_end"])) for b in pcfg["candidates"]}
        lab.append("bone:" + min(dists, key=dists.get))
        for r in regions:
            if np.linalg.norm(V[i] - np.array(r["centre_texture_local"])) <= r["deformation_radius_px"]:
                lab.append("joint:" + r["joint_id"])
        labels.append(lab)
    if pid == "pelvis":
        labels = pelvis_labels(V, labels, lms, offset, seam_poly, regions)
    recon = al["reconstruction"]
    recon_ids = [i for i, v in enumerate(V) if 0 <= int(v[1]) < recon.shape[0] and 0 <= int(v[0]) < recon.shape[1] and recon[int(min(v[1], recon.shape[0] - 1)), int(min(v[0], recon.shape[1] - 1))]]
    # coverage
    cnt = V[:boundary_count].astype(np.float32).reshape(-1, 1, 2)
    ys, xs = np.nonzero(visible)
    ins = np.array([cv2.pointPolygonTest(cnt, (float(x) + 0.5, float(y) + 0.5), False) > 0 for x, y in zip(xs, ys)])
    ry, rx = np.nonzero(recon)
    rins = np.array([cv2.pointPolygonTest(cnt, (float(x) + 0.5, float(y) + 0.5), False) > 0 for x, y in zip(rx, ry)]) if len(rx) else np.array([True])
    poly_area = te.polygon_area(V[:boundary_count])
    return {
        "part": part, "alpha": al, "regions": regions, "V": V, "T": T, "boundary_count": boundary_count,
        "kinds": kinds_final, "tags": tags_final, "labels": labels, "constraints": cons_final, "uv": uv, "quality": q,
        "recon_ids": recon_ids, "seam_vertex_ids": [i for i, k in enumerate(kinds_final) if k.startswith("seam")],
        "simplification": {"dense_contour_points": int(len(dense)), "after_adaptive_rdp": simplified_count,
                           "coverage_refinement_added": added1 + added2, "cluster_vertices_removed": decimated, "coverage_violations_left": left2,
                           "boundary_after_densify": len(keep), **rec},
        "coverage": {"alpha_pixels": int(len(xs)), "alpha_pixels_covered": int(ins.sum()), "alpha_coverage_ratio": float(ins.mean()),
                     "reconstruction_pixels": int(len(rx)), "reconstruction_coverage_ratio": float(rins.mean()),
                     "mesh_area_px": poly_area, "triangle_area_sum_px": q["area_total"],
                     "area_mismatch_px": abs(poly_area - q["area_total"]), "alpha_bbox_area_px": int(visible.shape[0] * visible.shape[1]),
                     "mesh_area_vs_texture_rect": poly_area / float(visible.shape[0] * visible.shape[1])},
    }


def pelvis_labels(V, labels, lms, offset, seam_poly, regions):
    waist_y = lms["spine_base"]["source"][1] - offset[1]
    hip_y = (lms["hip_near"]["source"][1] + lms["hip_far"]["source"][1]) / 2.0 - offset[1]
    s0, s1 = seam_poly[0], seam_poly[-1]
    out = []
    for v, lab in zip(V, labels):
        lab = list(lab)
        side = np.sign((s1[0] - s0[0]) * (v[1] - s0[1]) - (s1[1] - s0[1]) * (v[0] - s0[0]))
        # near leg is on the -X side of the inseam (character faces +X, near side drawn on the left)
        if v[1] < waist_y + 0.35 * (hip_y - waist_y):
            lab.append("region:waist")
        elif v[1] < hip_y - 10:
            lab.append("region:central_pelvis")
        else:
            # seam runs crotch (bottom) -> pelvis centre (top): cross > 0 = +X side = FAR leg (character faces +X)
            lab.append("region:near_shorts_leg" if side < 0 else "region:far_shorts_leg")
        if _seg_dist(v, s0, s1) < 30 and v[1] > hip_y - 10:
            lab.append("region:crotch_transition")
        for r in regions:
            if r["joint_id"] in ("hip_near", "hip_far") and np.linalg.norm(v - np.array(r["centre_texture_local"])) <= r["deformation_radius_px"]:
                lab.append(f"region:{r['joint_id']}_deformation")
        out.append(lab)
    return out
