"""Module 02.1 — grouped motion probe (simple transform hierarchy), v1 vs v2 with the SAME gap metric,
motion GIFs, pivot preview, gameplay-scale preview and v1/v2 comparison sheet.

Hierarchy (no Bone2D): a group probe moves every part of the group with one transform (leg + boot at the
hip, the whole upper body for the bounce); the ankle probe moves only the boot. One debug probe rotates a
part alone on purpose. Each joint is measured three ways so pivot and reconstruction effects are separable:
v1 textures @ v1 pivot, v1 textures @ v2 pivot, v2 textures @ v2 pivot.
"""
from __future__ import annotations

from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw

from assembly_preview import _font, checker
from gap_metrics import JointGapEvaluator

V1_PIVOTS = {"head_neck": (631.0, 449.8), "shoulder_near_torso": (544.3, 539.1), "shoulder_far_torso": (721.0, 539.2),
             "pelvis_leg_near": (554.5, 841.9), "pelvis_leg_far": (715.3, 840.8),
             "leg_near_boot_near": (494.0, 1107.5), "leg_far_boot_far": (715.4, 1098.4)}


def _warp(img: np.ndarray, M) -> np.ndarray:
    if M is None:
        return img
    h, w = img.shape[:2]
    if img.ndim == 2:
        return cv2.warpAffine(img, M, (w, h), flags=cv2.INTER_LINEAR, borderValue=0)
    a = img[..., 3:4].astype(np.float32) / 255
    pm = np.concatenate([img[..., :3].astype(np.float32) * a, a * 255], 2)
    out = cv2.warpAffine(pm, M, (w, h), flags=cv2.INTER_LINEAR, borderValue=0)
    al = out[..., 3:4] / 255
    rgb = np.where(al > 1e-4, out[..., :3] / np.maximum(al, 1e-4), 0)
    return np.clip(np.concatenate([rgb, out[..., 3:4]], 2), 0, 255).round().astype(np.uint8)


def composite(layers: dict[str, np.ndarray], order: list[str], T: dict[str, Any], box=None) -> np.ndarray:
    x0, y0, x1, y1 = box if box else (0, 0, layers[order[0]].shape[1], layers[order[0]].shape[0])
    canvas = Image.new("RGBA", (x1 - x0, y1 - y0), (0, 0, 0, 0))
    for n in order:
        img = _warp(layers[n], T.get(n))[y0:y1, x0:x1]
        canvas = Image.alpha_composite(canvas, Image.fromarray(img))
    return np.array(canvas)


def _transforms(group: dict[str, Any], pivot, val, H: float) -> dict[str, Any]:
    if "translate_ratio_of_height" in group:
        M = np.float32([[1, 0, 0], [0, 1, val * H]])
    else:
        M = cv2.getRotationMatrix2D((float(pivot[0]), float(pivot[1])), -float(val), 1.0)
    return {n: M for n in group["move"]}


def run(m01, cfg, cls_map, sets: dict[str, dict[str, np.ndarray]], order: list[str], ctxs, best) -> dict[str, Any]:
    """sets: {"v1": name->full RGBA, "v2": ...}; returns rows + per-case images for previews."""
    mp = cfg["motion_probe_v2"]
    H = float(np.ptp(np.nonzero((m01.alpha > 0) & ~m01.stray)[0]))
    alphas = {k: {n: v[..., 3].astype(np.float32) / 255 for n, v in s.items()} for k, s in sets.items()}
    rows, cases = [], {}
    groups = dict(mp["groups"])
    for dname, d in mp.get("debug_single_part", {}).items():
        groups[dname] = {**d, "probe": dname, "debug": True}
    for gname, g in groups.items():
        if "joint_v2" in g:
            ctx = ctxs[g["joint_v2"]]
            jc = cfg["joints_v2"][g["joint_v2"]]
            values = g.get("angles") or (list(jc["angles"]) + list(jc.get("stress_angles", [])))
            stress = set(jc.get("stress_angles", [])) if not g.get("debug") else set()
            ev = ctx.ev
            piv = {"v1": V1_PIVOTS[g["joint_v2"]], "v2": tuple(best[g["joint_v2"]]["best"]["pivot"])}
        else:
            ev = JointGapEvaluator.build(m01, cls_map, g["joint"], _joint_center(m01, g["joint"]), g["limb_width_px"], cfg["gap_metric_v2"])
            values = g["translate_ratio_of_height"]
            stress = set()
            piv = {"v1": None, "v2": None}
        row = {"probe": g["probe"], "group": gname, "moving_parts": g["move"], "debug": bool(g.get("debug")),
               "pivot_v1": list(piv["v1"]) if piv["v1"] else None, "pivot_v2": list(piv["v2"]) if piv["v2"] else None,
               "values": values, "stress_values": sorted(stress), "cases": []}
        for v in values:
            case = {"value": v, "stress": v in stress}
            for label, tex, pk in (("v1_at_v1_pivot", "v1", "v1"), ("v1_at_v2_pivot", "v1", "v2"), ("v2_at_v2_pivot", "v2", "v2")):
                T = _transforms(g, piv[pk], v, H)
                r = ev.evaluate(alphas[tex], {n: T.get(n) for n in alphas[tex]})
                case[label] = {"gap": r["gap_pixels"], "aa": r["aa_pixels"]}
                if label != "v1_at_v2_pivot":
                    cases[(gname, v, label)] = (T, r["gap_mask"], r["window"])
            row["cases"].append(case)
        reg = [c for c in row["cases"] if not c["stress"]]
        for label in ("v1_at_v1_pivot", "v1_at_v2_pivot", "v2_at_v2_pivot"):
            row[f"max_gap_{label}"] = max(c[label]["gap"] for c in reg) if reg else 0
            row[f"sum_gap_{label}"] = sum(c[label]["gap"] for c in reg)
        st = [c for c in row["cases"] if c["stress"]]
        row["max_stress_gap_v1"] = max((c["v1_at_v1_pivot"]["gap"] for c in st), default=None)
        row["max_stress_gap_v2"] = max((c["v2_at_v2_pivot"]["gap"] for c in st), default=None)
        g2 = row["max_gap_v2_at_v2_pivot"]
        row["status"] = "INFO" if row["debug"] else ("PASS" if g2 <= mp["pass_gap_px"] else ("NEEDS_REVIEW" if g2 <= mp["review_gap_px"] else "FAIL"))
        # legacy keys used by the v1 validator
        row["max_completed_gap_pixels"], row["max_raw_gap_pixels"] = g2, row["max_gap_v1_at_v1_pivot"]
        rows.append(row)
    return {"rows": rows, "cases": cases, "groups": groups, "H": H}


def _joint_center(m01, name):
    from common import joint
    return joint(m01, name)["boundary_centroid"]


# ------------------------------------------------------------------ images
def _tile(comp: np.ndarray, gap: np.ndarray | None, size: int, title: str, dark=False) -> Image.Image:
    bg = checker(comp.shape[1], comp.shape[0], 8)
    bg.alpha_composite(Image.fromarray(comp))
    arr = np.array(bg)
    if gap is not None and gap.shape == arr.shape[:2]:
        arr[gap] = (255, 0, 0, 255)
    im = Image.fromarray(arr).resize((size, size), Image.LANCZOS)
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, size - 1, 15], fill=(120, 0, 0) if dark else (0, 0, 0))
    d.text((3, 2), title, font=_font(12), fill=(255, 255, 255))
    return im


def _box(center, half, W, H):
    return (int(max(0, center[0] - half)), int(max(0, center[1] - half)), int(min(W, center[0] + half)), int(min(H, center[1] + half)))


def sheet(m01, probe, sets, order, ctxs, size=200) -> tuple[Image.Image, Image.Image]:
    """motion_probe_sheet_v2 (v2 only, all values) and motion_comparison_v1_v2 (v1 | v2 per value)."""
    W, Hh = m01.w, m01.h
    rows_v2, rows_cmp = [], []
    for row in probe["rows"]:
        g = probe["groups"][row["group"]]
        ctx = ctxs.get(g.get("joint_v2")) if "joint_v2" in g else None
        cen = ctx.prior if ctx is not None else np.array(_joint_center(m01, g["joint"]))
        half = int((ctx.W if ctx is not None else 120) * 1.3)
        box = _box(cen, half, W, Hh)
        cells_v2, cells_c = [], []
        for c in row["cases"]:
            v = c["value"]
            unit = "px" if "translate_ratio_of_height" in g else "deg"
            vv = round(v * probe["H"], 1) if unit == "px" else v
            for label, store in (("v2_at_v2_pivot", "v2"), ("v1_at_v1_pivot", "v1")):
                T, gap, win = probe["cases"][(row["group"], v, label)]
                comp = composite(sets[store], order, T, box)
                gm = np.zeros(comp.shape[:2], bool)
                x0, y0, x1, y1 = win
                bx0, by0 = box[0], box[1]
                sx0, sy0 = max(x0, bx0), max(y0, by0)
                sx1, sy1 = min(x1, box[2]), min(y1, box[3])
                if sx1 > sx0 and sy1 > sy0:
                    gm[sy0 - by0:sy1 - by0, sx0 - bx0:sx1 - bx0] = gap[sy0 - y0:sy1 - y0, sx0 - x0:sx1 - x0]
                title = f"{'v2' if store == 'v2' else 'v1'} {vv:+g}{unit} gap={c[label]['gap']}{' STRESS' if c['stress'] else ''}"
                t = _tile(comp, gm, size, title, dark=(store == "v1"))
                if store == "v2":
                    cells_v2.append(t)
                cells_c.append(t)
        for cells, out in ((cells_v2, rows_v2), (cells_c, rows_cmp)):
            r = Image.new("RGB", (6 + len(cells) * (size + 4), size + 24), (255, 255, 255))
            ImageDraw.Draw(r).text((6, 4), f"{row['probe']}  [{row['status']}]  moving: {', '.join(row['moving_parts'])}", font=_font(14), fill=(0, 0, 0))
            for i, cimg in enumerate(cells):
                r.paste(cimg, (6 + i * (size + 4), 22))
            out.append(r)
    def stack(rs):
        Wd = max(r.width for r in rs)
        s = Image.new("RGB", (Wd, sum(r.height for r in rs)), (255, 255, 255))
        y = 0
        for r in rs:
            s.paste(r, (0, y)); y += r.height
        return s
    return stack(rows_v2), stack(rows_cmp)


def _sweep(lo: float, hi: float, n: int) -> list[float]:
    """One smooth cycle 0 -> hi -> 0 -> lo -> 0 sampled at n phases (sinusoid). n=60 gives 31 distinct poses."""
    out = []
    for i in range(n):
        s_ = np.sin(2 * np.pi * i / n)
        out.append(float(s_ * (hi if s_ >= 0 else lo)))   # s_ < 0 already gives the negative side
    return out


def save_animation(frames: list[Image.Image], gif_path, ms: int, webp: bool = True) -> dict[str, Any]:
    """Robust GIF export + reopen verification.
    * one shared 255-colour palette for all frames (no per-frame palette jumps);
    * optimize=False and disposal=2: every frame is stored whole, no frame-difference cropping that some
      decoders/viewers mishandle;
    * explicit per-frame duration list, loop=0;
    * optional lossless animated WebP keeps full RGBA quality.
    The file is reopened with Pillow after writing and n_frames / distinct frames are measured on disk."""
    from pathlib import Path
    gif_path = Path(gif_path)
    rgb = [f.convert("RGB") for f in frames]
    W = max(f.width for f in rgb); H = max(f.height for f in rgb)
    rgb = [f if f.size == (W, H) else f.resize((W, H)) for f in rgb]
    strip = Image.new("RGB", (W, H * min(len(rgb), 12)))
    step = max(1, len(rgb) // 12)
    for k, f in enumerate(rgb[::step][:12]):
        strip.paste(f, (0, k * H))
    pal = strip.quantize(colors=255, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    q = [f.quantize(palette=pal, dither=Image.Dither.NONE) for f in rgb]
    q[0].save(gif_path, save_all=True, append_images=q[1:], duration=[ms] * len(q), loop=0,
              optimize=False, disposal=2)
    info: dict[str, Any] = {"frames_written": len(q)}
    with Image.open(gif_path) as im:
        n = im.n_frames
        hashes = set()
        for i in range(n):
            im.seek(i)
            hashes.add(hash(im.convert("RGB").tobytes()))
    info.update({"gif": gif_path.name, "n_frames_on_disk": n, "distinct_frames_on_disk": len(hashes)})
    if webp:
        wp = gif_path.with_suffix(".webp")
        rgb[0].save(wp, save_all=True, append_images=rgb[1:], duration=ms, loop=0, lossless=True, quality=80, method=4)
        with Image.open(wp) as im:
            info.update({"webp": wp.name, "webp_n_frames_on_disk": im.n_frames})
    return info


def gifs(m01, cfg, probe, sets, order, ctxs, best, out_dir) -> dict[str, Any]:
    mp = cfg["motion_probe_v2"]
    n_frames, ms, scale = mp.get("gif_frames", 60), mp["gif_frame_ms"], mp["gif_scale"]
    W, Hh = m01.w, m01.h
    paths: dict[str, list] = {}
    font = _font(13)
    for gname, g in mp["groups"].items():
        if "joint_v2" in g:
            ctx = ctxs[g["joint_v2"]]
            lo, hi = g["gif_angles"]
            seq = _sweep(abs(lo), hi, n_frames)
            pivots = {"v1": V1_PIVOTS[g["joint_v2"]], "v2": tuple(best[g["joint_v2"]]["best"]["pivot"])}
            box = _box(ctx.prior, int(ctx.W * 1.5), W, Hh)
            unit = "deg"
        else:
            amp = max(abs(v) for v in g["translate_ratio_of_height"])
            seq = _sweep(amp, amp, n_frames)
            pivots = {"v1": None, "v2": None}
            c = _joint_center(m01, g["joint"])
            box = _box((c[0], c[1] - 120), 260, W, Hh)
            unit = "px"
        frames = []
        for v in seq:
            panes = []
            for store in ("v1", "v2"):
                T = _transforms(g, pivots[store], v, probe["H"])
                comp = composite(sets[store], order, T, box)
                bg = Image.new("RGBA", (comp.shape[1], comp.shape[0]), (128, 128, 128, 255))
                bg.alpha_composite(Image.fromarray(comp))
                im = bg.convert("RGB").resize((int(comp.shape[1] * scale / 2), int(comp.shape[0] * scale / 2)), Image.LANCZOS)
                d = ImageDraw.Draw(im)
                vv = v * probe["H"] if unit == "px" else v
                d.text((4, 3), f"{store.upper()}  {vv:+.1f}{unit}", font=font, fill=(255, 255, 0))
                panes.append(im)
            f = Image.new("RGB", (panes[0].width * 2 + 6, panes[0].height), (40, 40, 40))
            f.paste(panes[0], (0, 0)); f.paste(panes[1], (panes[0].width + 6, 0))
            frames.append(f)
        paths.setdefault(g["gif"], []).append(frames)
    written = {}
    for name, seqs in paths.items():
        if len(seqs) == 1:
            frames = seqs[0]
        else:                                   # ankle_test.gif: near + far stacked
            n = min(len(s_) for s_ in seqs)
            frames = []
            for i in range(n):
                parts = [s_[i] for s_ in seqs]
                Wd = max(p.width for p in parts)
                f = Image.new("RGB", (Wd, sum(p.height for p in parts) + 4 * (len(parts) - 1)), (40, 40, 40))
                y = 0
                for p in parts:
                    f.paste(p, (0, y)); y += p.height + 4
                frames.append(f)
        written[name] = save_animation(frames, out_dir / name, ms)
    return written


def pivot_preview(m01, ctxs, best) -> Image.Image:
    img = Image.new("RGBA", (m01.w, m01.h), (255, 255, 255, 255))
    img.alpha_composite(Image.fromarray(m01.source))
    d = ImageDraw.Draw(img)
    f = _font(16)
    for name, ctx in ctxs.items():
        R = ctx.ev.roi_radius()
        p0, p1, p2 = V1_PIVOTS[name], ctx.prior, best[name]["best"]["pivot"]
        d.ellipse([p1[0] - R, p1[1] - R, p1[0] + R, p1[1] + R], outline=(0, 120, 255, 255), width=1)
        d.line([p0[0] - 7, p0[1] - 7, p0[0] + 7, p0[1] + 7], fill=(230, 0, 0, 255), width=3)
        d.line([p0[0] - 7, p0[1] + 7, p0[0] + 7, p0[1] - 7], fill=(230, 0, 0, 255), width=3)
        d.ellipse([p2[0] - 6, p2[1] - 6, p2[0] + 6, p2[1] + 6], fill=(0, 190, 0, 255), outline=(0, 0, 0, 255))
        d.ellipse([p1[0] - 3, p1[1] - 3, p1[0] + 3, p1[1] + 3], fill=(0, 120, 255, 255))
        right = p2[0] > m01.w / 2
        tx = p2[0] + (16 if right else -16 - 9 * len(name))
        d.rectangle([tx - 2, p2[1] - 10, tx + 9 * len(name), p2[1] + 8], fill=(0, 0, 0, 200))
        d.text((tx, p2[1] - 9), name, font=f, fill=(255, 255, 255, 255))
    d.rectangle([10, 10, 470, 92], fill=(255, 255, 255, 230), outline=(0, 0, 0, 255))
    d.text((20, 16), "red X = Module 02 v1 test pivot", font=f, fill=(200, 0, 0, 255))
    d.text((20, 40), "green = Module 02.1 optimised test pivot", font=f, fill=(0, 140, 0, 255))
    d.text((20, 64), "blue dot/circle = anatomical prior + gap ROI", font=f, fill=(0, 90, 220, 255))
    return img.convert("RGB")


def gameplay_scale(m01, cfg, sets, order, ctxs, best, H) -> Image.Image:
    poses = [("idle", None, None, 0)]
    for gname, ang in (("arm_far", -30), ("arm_near", 30), ("leg_near", 30), ("head_group", 15), ("ankle_far", -20)):
        g = cfg["motion_probe_v2"]["groups"][gname]
        poses.append((f"{gname} {ang:+d}", g, g["joint_v2"], ang))
    rows = []
    font = _font(13)
    ys, xs = np.nonzero((m01.alpha > 0) & ~m01.stray)
    crop = (int(xs.min()) - 60, int(ys.min()) - 20, int(xs.max()) + 60, int(ys.max()) + 20)
    for target in (256, 128):
        for store in ("v1", "v2"):
            cells = []
            for label, g, jn, ang in poses:
                if g is None:
                    T = {}
                else:
                    piv = V1_PIVOTS[jn] if store == "v1" else tuple(best[jn]["best"]["pivot"])
                    T = _transforms(g, piv, ang, H)
                comp = composite(sets[store], order, T, crop)
                bg = Image.new("RGBA", (comp.shape[1], comp.shape[0]), (110, 150, 95, 255))   # pitch-like background
                bg.alpha_composite(Image.fromarray(comp))
                sc = target / comp.shape[0]
                im = bg.convert("RGB").resize((max(1, int(comp.shape[1] * sc)), target), Image.LANCZOS)
                cells.append((label, im))
            wsum = sum(im.width for _, im in cells) + 8 * len(cells)
            r = Image.new("RGB", (wsum + 110, target + 22), (255, 255, 255))
            ImageDraw.Draw(r).text((4, target // 2), f"{store.upper()} {target}px", font=font, fill=(0, 0, 0))
            x = 110
            for i, (label, im) in enumerate(cells):
                r.paste(im, (x, 18))
                ImageDraw.Draw(r).text((x, 2), label if target >= 200 else str(i), font=font, fill=(0, 0, 0))
                x += im.width + 8
            rows.append(r)
    Wd = max(r.width for r in rows)
    out = Image.new("RGB", (Wd, sum(r.height for r in rows)), (255, 255, 255))
    y = 0
    for r in rows:
        out.paste(r, (0, y)); y += r.height
    return out
