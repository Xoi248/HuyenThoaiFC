"""Texture-space previews drawn from mesh_definition.json (the exact arrays Godot loads into Polygon2D).
Runtime/deformed views are rendered by Godot (tests/auto_mesh/*)."""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ORDER = ["neck", "torso", "arm_near", "arm_far", "pelvis", "leg_near", "leg_far"]
KCOL = {"boundary": (230, 30, 30), "boundary_recovered": (230, 30, 30), "joint_row": (20, 170, 40), "fill_joint": (140, 60, 200),
        "fill_body": (90, 90, 200), "seam": (255, 140, 0), "seam_recovered": (255, 140, 0)}


def font(sz):
    for f in ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",):
        if Path(f).is_file():
            return ImageFont.truetype(f, sz)
    return ImageFont.load_default()


def _tile(base: Path, m: dict, scale: float, bg=(205, 205, 205)) -> Image.Image:
    tex = Image.open(base / m["texture_path"].split("assets/characters/base/", 1)[1]).convert("RGBA")
    b = Image.new("RGBA", tex.size, bg + (255,))
    b.alpha_composite(tex)
    return b.resize((int(tex.width * scale), int(tex.height * scale)), Image.NEAREST).convert("RGB")


def _sheet(tiles: list[tuple[str, Image.Image]], title: str, out: Path):
    pad, head = 14, 46
    W = sum(t.width for _, t in tiles) + pad * (len(tiles) + 1)
    H = max(t.height for _, t in tiles) + head + 40
    sh = Image.new("RGB", (W, H), (255, 255, 255))
    d = ImageDraw.Draw(sh)
    d.text((pad, 10), title, fill=(0, 0, 0), font=font(22))
    x = pad
    for lab, t in tiles:
        sh.paste(t, (x, head + 30))
        d.text((x, head + 4), lab, fill=(0, 0, 0), font=font(16))
        x += t.width + pad
    sh.save(out)


def sheets(base: Path, meshes: dict, outdir: Path, scale: float = 1.6):
    def V(m):
        return np.array(m["vertices_texture_local"], float) * scale

    def T(m):
        return np.array(m["triangle_indices"], int).reshape(-1, 3)
    # A wireframe
    tiles = []
    for pid in ORDER:
        m = meshes[pid]
        im = _tile(base, m, scale)
        d = ImageDraw.Draw(im)
        v = V(m)
        for t in T(m):
            d.polygon([tuple(v[i]) for i in t], outline=(0, 80, 255))
        tiles.append((f"{pid}  V={len(v)} T={len(T(m))}", im))
    _sheet(tiles, "Mesh wireframe on the official V2 textures (texture-local, = Polygon2D.polygon/polygons)", outdir / "mesh_wireframe_sheet.png")
    # B vertices
    tiles = []
    for pid in ORDER:
        m = meshes[pid]
        im = _tile(base, m, scale)
        d = ImageDraw.Draw(im)
        v = V(m)
        for t in T(m):
            d.polygon([tuple(v[i]) for i in t], outline=(170, 170, 190))
        for i, p in enumerate(v):
            c = KCOL.get(m["vertex_kinds"][i], (0, 0, 0))
            d.ellipse([p[0] - 3, p[1] - 3, p[0] + 3, p[1] + 3], fill=c)
        tiles.append((f"{pid}  B={m['boundary_vertex_count']} I={m['internal_vertex_count']}", im))
    _sheet(tiles, "Vertices - red: boundary | green: joint cross-section rows | purple: joint-zone fill | blue: body fill | orange: pelvis inseam", outdir / "mesh_vertices_sheet.png")
    # C joint regions
    tiles = []
    for pid in ORDER:
        m = meshes[pid]
        im = _tile(base, m, scale)
        d = ImageDraw.Draw(im, "RGBA")
        v = V(m)
        for t in T(m):
            d.polygon([tuple(v[i]) for i in t], outline=(190, 190, 200, 255))
        for k, r in enumerate(m["joint_regions"]):
            c = np.array(r["centre_texture_local"]) * scale
            rad = r["deformation_radius_px"] * scale
            col = [(255, 0, 200), (0, 160, 255), (255, 120, 0), (0, 170, 80), (180, 0, 0), (120, 0, 255)][k % 6]
            d.ellipse([c[0] - rad, c[1] - rad, c[0] + rad, c[1] + rad], outline=col + (255,), width=3)
            for i, tag in enumerate(m["vertex_tags"]):
                if tag.startswith(r["joint_id"] + ":row"):
                    d.ellipse([v[i][0] - 4, v[i][1] - 4, v[i][0] + 4, v[i][1] + 4], fill=col + (255,))
            d.ellipse([c[0] - 6, c[1] - 6, c[0] + 6, c[1] + 6], fill=(0, 0, 0, 255))
            note = "" if r["inside_mesh_domain"] else f" OUTSIDE texture ({r['distance_to_texture_px']:.0f}px)"
            d.text((c[0] + 8, c[1] - 8), r["joint_id"] + note, fill=(0, 0, 0, 255), font=font(13))
        tiles.append((pid, im))
    _sheet(tiles, "Joint deformation regions (anatomical joints from Module 04) - circle = deformation radius, dots = cross-section vertex rows", outdir / "mesh_joint_regions.png")
    # D pelvis regions (zoom)
    m = meshes["pelvis"]
    s2 = 3.0
    im = _tile(base, m, s2)
    d = ImageDraw.Draw(im, "RGBA")
    v = np.array(m["vertices_texture_local"]) * s2
    rcol = {"region:waist": (255, 200, 0), "region:central_pelvis": (160, 160, 160), "region:near_shorts_leg": (230, 60, 60),
            "region:far_shorts_leg": (60, 110, 240)}
    for t in T(m):
        labs = [next((l for l in m["region_labels"][i] if l in rcol), "region:central_pelvis") for i in t]
        main = max(set(labs), key=labs.count)
        hip = any(any(l.endswith("_deformation") for l in m["region_labels"][i]) for i in t)
        crotch = all("region:crotch_transition" in m["region_labels"][i] for i in t)
        fill = rcol[main] + (110,)
        if crotch:
            fill = (255, 0, 255, 140)
        d.polygon([tuple(v[i]) for i in t], fill=fill, outline=(40, 40, 40, 255) if not hip else (0, 0, 0, 255))
    sp = np.array(m["seam_polyline"]) * s2
    d.line([tuple(p) for p in sp], fill=(255, 120, 0, 255), width=6)
    for r in m["joint_regions"]:
        c = np.array(r["centre_texture_local"]) * s2
        rad = r["deformation_radius_px"] * s2
        if r["joint_id"].startswith("hip"):
            d.ellipse([c[0] - rad, c[1] - rad, c[0] + rad, c[1] + rad], outline=(0, 0, 0, 255), width=4)
        d.ellipse([c[0] - 9, c[1] - 9, c[0] + 9, c[1] + 9], fill=(0, 0, 0, 255))
        d.text((c[0] + 12, c[1] - 12), r["joint_id"], fill=(0, 0, 0, 255), font=font(22))
    leg = Image.new("RGB", (im.width, 70), (255, 255, 255))
    ld = ImageDraw.Draw(leg)
    ld.text((10, 6), "Pelvis mesh regions: yellow waist | grey central pelvis | red near shorts leg | blue far shorts leg | magenta crotch transition | orange line = inseam constraint | black circles = hip deformation regions", fill=(0, 0, 0), font=font(15))
    ld.text((10, 34), f"V={len(v)} T={len(T(m))} seam vertices={len(m['seam_vertex_ids'])} - no triangle crosses the inseam (constraint edges)", fill=(0, 0, 0), font=font(15))
    out = Image.new("RGB", (im.width, im.height + 70), (255, 255, 255))
    out.paste(leg, (0, 0))
    out.paste(im, (0, 70))
    out.save(outdir / "pelvis_mesh_regions.png")
    # E triangle quality
    tiles = []
    for pid in ORDER:
        m = meshes[pid]
        im = _tile(base, m, scale)
        d = ImageDraw.Draw(im, "RGBA")
        v = V(m)
        mn = m["triangle_min_angles"]
        for t, a in zip(T(m), mn):
            col = (220, 0, 0, 170) if a < 15 else (255, 150, 0, 150) if a < 20 else (255, 230, 0, 110) if a < 30 else (0, 190, 80, 90)
            d.polygon([tuple(v[i]) for i in t], fill=col, outline=(60, 60, 60, 255))
        q = m["mesh_quality_metrics"]
        tiles.append((f"{pid} min {q['min_angle_deg']:.1f}° p05 {q['min_angle_p05']:.1f}°", im))
    _sheet(tiles, "Triangle quality (min angle): red < 15° | orange 15-20° | yellow 20-30° | green >= 30°", outdir / "triangle_quality_sheet.png")


def texture_coverage(base: Path, meshes: dict, analyses: dict, outdir: Path, scale: float = 1.6):
    tiles = []
    for pid in ORDER:
        m = meshes[pid]
        al = analyses[pid]
        h, w = al["alpha"].shape
        poly = np.array(m["vertices_texture_local"][:m["boundary_vertex_count"]], np.float32)
        yy, xx = np.mgrid[0:h, 0:w]
        # rasterise by pixel centres (same rule as GPU rasterisation)
        from matplotlib.path import Path as MPath
        inside = MPath(poly).contains_points(np.stack([xx.ravel() + 0.5, yy.ravel() + 0.5], 1)).reshape(h, w)
        vis = al["visible"]
        img = np.full((h, w, 3), 235, np.uint8)
        img[inside & ~vis] = (170, 200, 255)          # mesh padding over transparent pixels
        img[vis & inside] = (90, 200, 110)            # covered texture pixels
        img[vis & ~inside] = (255, 0, 0)              # NOT covered (must be none)
        rec = al["reconstruction"]
        img[rec & vis & inside] = (40, 140, 70)
        im = Image.fromarray(img).resize((int(w * scale), int(h * scale)), Image.NEAREST)
        d = ImageDraw.Draw(im)
        d.polygon([tuple(p * scale) for p in poly], outline=(0, 0, 0))
        tiles.append((f"{pid} covered {int((vis & inside).sum())}/{int(vis.sum())}", im))
    _sheet(tiles, "Texture coverage - green: alpha>0 pixels inside mesh | dark green: reconstruction pixels | light blue: geometric padding | red: uncovered", outdir / "mesh_texture_coverage.png")
