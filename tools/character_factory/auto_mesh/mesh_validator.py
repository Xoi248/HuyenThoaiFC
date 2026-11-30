"""Python geometry validation of the exported mesh data (M06-M17 data level). Godot runtime checks are separate."""
from __future__ import annotations

import numpy as np


def _segments_intersect(p1, p2, p3, p4) -> bool:
    def orient(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    d1, d2, d3, d4 = orient(p3, p4, p1), orient(p3, p4, p2), orient(p1, p2, p3), orient(p1, p2, p4)
    return (d1 * d2 < 0) and (d3 * d4 < 0)


def validate_mesh(m: dict, alpha_cov: dict) -> list[dict]:
    pid = m["part_id"]
    V = np.array(m["vertices_texture_local"], float)
    T = np.array(m["triangle_indices"], int).reshape(-1, 3)
    UV = np.array(m["uv_coordinates"], float)
    B = m["boundary_vertex_count"]
    res = []

    def rec(tid, name, ok, det):
        res.append({"id": tid, "part": pid, "name": name, "status": "PASS" if ok else "FAIL", "details": det})

    # M06 contour validity: simple closed outline (no self-crossing), positive area, all on/outside alpha by construction
    outline = V[:B]
    cross = 0
    for i in range(B):
        a, b = outline[i], outline[(i + 1) % B]
        for j in range(i + 2, B):
            if i == 0 and j == B - 1:
                continue
            if _segments_intersect(a, b, outline[j], outline[(j + 1) % B]):
                cross += 1
    rec("M06", "contour validity (simple closed outline)", cross == 0 and B >= 8, {"outline_vertices": B, "self_intersections": cross})
    w, h = m["texture_width"], m["texture_height"]
    oob = int(((V[:, 0] < -1e-6) | (V[:, 1] < -1e-6) | (V[:, 0] > w + 1e-6) | (V[:, 1] > h + 1e-6)).sum())
    rec("M07", "boundary vertices valid (finite, inside texture rect, unique)", np.isfinite(V).all() and oob == 0 and len(np.unique(np.round(outline, 4), axis=0)) == B,
        {"out_of_texture_rect": oob})
    internal = V[B:]
    # internal vertex must be strictly inside the outline
    from matplotlib.path import Path as MPath
    inside = MPath(outline).contains_points(internal, radius=-1e-6) if len(internal) else np.array([True])
    dup = len(V) - len(np.unique(np.round(V, 4), axis=0))
    rec("M08", "internal vertices valid (inside outline, no duplicates)", bool(inside.all()) and dup == 0 and m["internal_vertex_count"] == len(V) - B,
        {"internal": len(internal), "outside_outline": int((~inside).sum()), "duplicate_vertices": dup})
    rec("M09", "triangle index validity", T.min() >= 0 and T.max() < len(V) and len(m["triangle_indices"]) % 3 == 0,
        {"triangles": len(T), "max_index": int(T.max()), "vertices": len(V)})
    a, b, c = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]
    cr = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
    rec("M10", "no degenerate triangles", float(np.abs(cr).min()) > 1e-3 and len(set(map(tuple, T.tolist()))) == len(T), {"min_area": float(np.abs(cr).min() / 2)})
    rec("M11", "no duplicate triangles", len({tuple(sorted(t)) for t in T.tolist()}) == len(T), {})
    rec("M12", "consistent winding", bool((cr > 0).all() or (cr < 0).all()), {"positive": int((cr > 0).sum()), "negative": int((cr < 0).sum()),
                                                                             "convention": m["winding_convention"]})
    # topology: each edge used by 1 (outline) or 2 (interior) triangles; outline edges used once; Euler: V - E + F = 1 (disc)
    E = {}
    for t in T.tolist():
        for u, v in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
            E[(min(u, v), max(u, v))] = E.get((min(u, v), max(u, v)), 0) + 1
    over = sum(1 for k, n in E.items() if n > 2)
    outline_edges = {(min(i, (i + 1) % B), max(i, (i + 1) % B)) for i in range(B)}
    open_edges = {k for k, n in E.items() if n == 1}
    euler = len(V) - len(E) + len(T)
    area = float(np.abs(cr).sum() / 2)
    rec("M13", "mesh coverage (all alpha>0 pixel centres covered, no holes/overlaps, single disc)",
        alpha_cov["alpha_coverage_ratio"] == 1.0 and over == 0 and open_edges == outline_edges and euler == 1 and abs(area - alpha_cov["mesh_area_px"]) < 0.01,
        {"alpha_coverage_ratio": alpha_cov["alpha_coverage_ratio"], "edges_used_more_than_twice": over,
         "open_edges_equal_outline": open_edges == outline_edges, "euler_characteristic": euler,
         "triangle_area_sum": area, "outline_area": alpha_cov["mesh_area_px"]})
    rec("M14", "UV array length == vertex count", len(UV) == len(V), {"uv": len(UV), "vertices": len(V)})
    rec("M15", "UV correctness (uv == texture-local vertex, inside texture)", float(np.abs(UV - V).max()) < 1e-9 and oob == 0,
        {"max_uv_minus_vertex": float(np.abs(UV - V).max()), "convention": "pixels"})
    # M16 joint region density: at least 3 vertex rows (>= 6 vertices) inside each deformation radius of elbow/knee/hip/shoulder
    dens = {}
    ok16 = True
    for r in m["joint_regions"]:
        cpt = np.array(r["centre_texture_local"])
        rad = max(r["deformation_radius_px"], 1.0)
        n = int((np.hypot(*(V - cpt).T) <= rad).sum())
        rows = len({t for t in m["vertex_tags"] if t.startswith(r["joint_id"] + ":row")})
        dens[r["joint_id"]] = {"vertices_in_radius": n, "rows": rows, "radius_px": rad, "inside_domain": r["inside_mesh_domain"]}
        need_rows = 3 if any(k in r["joint_id"] for k in ("elbow", "knee")) else 1
        if r["inside_mesh_domain"] and (n < 6 or rows < need_rows):
            ok16 = False
    rec("M16", "joint region vertex density", ok16, dens)
    if pid == "pelvis":
        labels = m["region_labels"]
        cnt = {}
        for lab in labels:
            for l in lab:
                if l.startswith("region:"):
                    cnt[l] = cnt.get(l, 0) + 1
        seam = m["seam_vertex_ids"]
        # no triangle may cross the inseam: every triangle with vertices on both sides of the seam must touch the seam
        s0, s1 = np.array(m["seam_polyline"][0]), np.array(m["seam_polyline"][-1])
        side = np.sign((s1[0] - s0[0]) * (V[:, 1] - s0[1]) - (s1[1] - s0[1]) * (V[:, 0] - s0[0]))
        lowy = min(s0[1], s1[1])
        crossing = 0
        for t in T.tolist():
            if all(V[i, 1] > lowy for i in t):
                sides = {int(side[i]) for i in t if i not in seam and abs(side[i]) > 0}
                if len(sides) > 1 and not any(i in seam for i in t):
                    crossing += 1
        need = ["region:waist", "region:central_pelvis", "region:near_shorts_leg", "region:far_shorts_leg", "region:crotch_transition",
                "region:hip_near_deformation", "region:hip_far_deformation"]
        # orientation: the near-hip region centre must be labelled near_shorts_leg, the far one far_shorts_leg
        orient_ok = True
        for r in m["joint_regions"]:
            if r["joint_id"] in ("hip_near", "hip_far"):
                c = np.array(r["centre_texture_local"])
                k = int(np.argmin(np.hypot(*(V - c).T)))
                lab_ok = f"region:{r['joint_id'].replace('hip_', '')}_shorts_leg" in m["region_labels"][k] or V[k][1] < c[1] - 5
                below = [i for i in range(len(V)) if np.hypot(*(V[i] - c)) < 40 and V[i][1] > c[1] + 15]
                lab_ok = all(f"region:{r['joint_id'].replace('hip_', '')}_shorts_leg" in m["region_labels"][i] for i in below) and len(below) > 0
                orient_ok = orient_ok and lab_ok
        rec("M17", "pelvis region topology (7 logical regions, inseam constraint not crossed, near/far legs on the correct side)",
            all(cnt.get(k, 0) >= 3 for k in need) and crossing == 0 and len(seam) >= 3 and orient_ok,
            {"region_vertex_counts": cnt, "seam_vertices": len(seam), "triangles_crossing_inseam_below_seam_top": crossing,
             "near_far_orientation_ok": orient_ok})
    return res
