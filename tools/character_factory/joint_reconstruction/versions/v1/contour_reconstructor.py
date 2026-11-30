"""8.1 Contour / shape extrapolation.

Two reconstruction engines:

1. `tube_extrapolate` — for limb-like ends hidden under a front part (neck, thigh, sock bottom,
   waistband, torso shoulder under the near sleeve).
   * Sheared frame: t along the extension direction d, s along the boundary chord e
     (slices are parallel to the cut, so a slanted cut still has intact reference slices).
   * The two side contours are measured on intact slices and extended with a robust linear
     fit (local tangent extrapolation, slope-clamped) -> smooth, unbroken silhouette.
   * Colour: every new pixel maps back onto several intact reference slices
     (edge zones keep absolute distance to the edge, the middle maps proportionally) and takes the
     per-channel median. Outline thickness/colour/AA and cel bands therefore continue naturally,
     and no horizontal line is ever drawn across the end of the tube.
   * A side whose real outline belongs to another part can be given a synthesised outline by
     mirroring the opposite edge profile ("synth").

2. `far_arm_hidden` — for the far arm hidden behind the torso. Cross-sections perpendicular to
   the arm axis: the visible width is measured, the full width comes from the near-arm reference
   (scaled for perspective), and the hidden strip is filled by mirroring the far arm's OWN
   cross-section about the tube centre (inner contour = mirrored outer contour profile).
   Rows too thin to give a reliable profile (shoulder top) copy the nearest valid row down the axis.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np

from color_reconstructor import Sampler, median_premult, premult_to_u8
from common import LOG, ReconError, unit


@dataclass
class TubeResult:
    rgba: np.ndarray            # H x W x 4 uint8, only new pixels non-zero
    mask: np.ndarray            # new pixels
    info: dict[str, Any] = field(default_factory=dict)


def frame_from_points(xs: np.ndarray, ys: np.ndarray, d) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    d = unit(d)
    pts = np.stack([xs, ys], 1).astype(np.float64)
    o = pts.mean(0)
    _, _, vt = np.linalg.svd(pts - o, full_matrices=False)
    e = vt[0]
    if abs(float(e @ d)) > 0.85:            # chord almost parallel to d: use the perpendicular
        e = np.array([-d[1], d[0]])
    if e[0] < -1e-9 or (abs(e[0]) <= 1e-9 and e[1] < 0):
        e = -e
    return o, d, unit(e)


class Frame:
    def __init__(self, o, d, e):
        self.o, self.d, self.e = o, d, e
        self.inv = np.linalg.inv(np.array([[d[0], e[0]], [d[1], e[1]]]))

    def to_ts(self, x, y):
        dx, dy = x - self.o[0], y - self.o[1]
        return self.inv[0, 0] * dx + self.inv[0, 1] * dy, self.inv[1, 0] * dx + self.inv[1, 1] * dy

    def to_xy(self, t, s):
        return self.o[0] + t * self.d[0] + s * self.e[0], self.o[1] + t * self.d[1] + s * self.e[1]


def _measure_slices(fr: Frame, sampler: Sampler, ts: np.ndarray, s_lo: float, s_hi: float,
                    s_center: float, a_min: float = 0.02):
    """For each slice t: contiguous run of the part around s_center -> (lo, hi, open_lo, open_hi, ok)."""
    sg = np.arange(s_lo, s_hi + 0.25, 0.5)
    T, S = np.meshgrid(ts, sg, indexing="ij")
    x, y = fr.to_xy(T, S)
    a = sampler.sample(x, y)[..., 3]
    res = []
    ic = int(np.argmin(np.abs(sg - s_center)))
    for row in a:
        present = row > a_min
        c = ic
        if row[c] < 0.5:                       # centre not solid: nearest solid sample within 8 px
            solid = np.nonzero(row > 0.5)[0]
            if not len(solid) or np.min(np.abs(solid - ic)) > 16:
                res.append((np.nan, np.nan, False, False, False))
                continue
            c = int(solid[np.argmin(np.abs(solid - ic))])
        lo = c
        while lo > 0 and present[lo - 1]:
            lo -= 1
        hi = c
        while hi < len(row) - 1 and present[hi + 1]:
            hi += 1
        res.append((sg[lo], sg[hi], lo == 0, hi == len(row) - 1, True))
    return res


def _robust_line(t: np.ndarray, v: np.ndarray, max_slope: float, mode: str) -> tuple[float, float]:
    if len(t) == 0:
        raise ReconError("no valid slices to fit a contour")
    if mode == "constant" or len(t) < 4:
        return 0.0, float(np.median(v))
    b, a = np.polyfit(t, v, 1)
    r = np.abs(v - (a + b * t))
    keep = r <= max(1.0, 2.5 * np.median(r))
    if keep.sum() >= 4:
        b, a = np.polyfit(t[keep], v[keep], 1)
    b = float(np.clip(b, -max_slope, max_slope))
    a = float(np.median(v - b * t))
    return b, a


def tube_extrapolate(part_rgba: np.ndarray, part_mask: np.ndarray, boundary_xy: tuple[np.ndarray, np.ndarray],
                     allowed: np.ndarray, d, p: dict[str, Any], px) -> TubeResult:
    """p: config params (lengths in px at 1254, scaled by `px`)."""
    h, w = part_mask.shape
    bx, by = boundary_xy
    o, d, e = frame_from_points(bx, by, d)
    fr = Frame(o, d, e)
    bt, bs = fr.to_ts(bx.astype(np.float64), by.astype(np.float64))
    tb_lo, tb_hi = np.percentile(bt, 1), np.percentile(bt, 99)
    sb_lo, sb_hi = np.percentile(bs, 1), np.percentile(bs, 99)
    s_pad = px(p.get("s_pad_px", 40))
    win_lo, win_hi = sb_lo - s_pad, sb_hi + s_pad
    s_center = (sb_lo + sb_hi) / 2 + px(p.get("s_center_offset_px", 0))

    sampler = Sampler(part_rgba)
    gap = px(p.get("reference_gap_px", 3))
    fit_w = px(p.get("fit_window_px", 30))
    # Scan from inside the part through the whole boundary band: a slanted or L-shaped contact can
    # span many t values, and intact slices may lie inside that band. A slice is "intact" when it
    # is at least min_width_ratio of the widest slice.
    fit_ts = np.arange(tb_lo - gap - fit_w, tb_hi + 1e-6, 1.0)
    meas = _measure_slices(fr, sampler, fit_ts, win_lo, win_hi, s_center)
    lo = np.array([m[0] for m in meas]); hi = np.array([m[1] for m in meas])
    open_lo = np.array([m[2] for m in meas]); open_hi = np.array([m[3] for m in meas])
    ok = np.array([m[4] for m in meas])
    widths = np.where(ok, hi - lo, 0.0)
    if ok.any():
        ok &= widths >= p.get("min_width_ratio", 0.8) * widths[ok].max()
    if ok.sum() < 3:
        raise ReconError(f"tube '{p.get('name')}': fewer than 3 intact reference slices")

    sides = p.get("sides", {"low": "auto", "high": "auto"})
    max_slope = p.get("max_edge_slope", 0.6)
    fit_mode = p.get("edge_fit", "linear")
    edge = {}
    modes = {}
    for side, vals, opn in (("low", lo, open_lo), ("high", hi, open_hi)):
        mode = sides.get(side, "auto")
        is_open = opn[ok].mean() > 0.5
        if mode == "auto":
            mode = "open" if is_open else "exterior"
        if mode == "open":
            lim = win_lo if side == "low" else win_hi
            edge[side] = (0.0, float(lim))
        else:
            sel = ok & ~opn
            edge[side] = _robust_line(fit_ts[sel], vals[sel], max_slope, fit_mode)
        modes[side] = mode

    # reference slices nearest the cut (intact)
    k = int(p.get("reference_slices", 7))
    ref_idx = np.nonzero(ok)[0][-k:]
    ref_t, ref_lo, ref_hi = fit_ts[ref_idx], lo[ref_idx], hi[ref_idx]
    for side in ("low", "high"):
        if modes[side] == "open":
            (ref_lo if side == "low" else ref_hi)[:] = edge[side][1]
    width = float(np.median(ref_hi - ref_lo))

    # overlap length (8.5): ratio of the joint width, clamped; all values come from config
    L = float(np.clip(p["overlap_ratio"] * width, px(p["overlap_min_px"]), px(p["overlap_max_px"])))
    t_end = tb_hi + L
    E = px(p.get("edge_zone_px", 12))

    # candidate pixels in an ROI around the boundary
    reach = L + width + s_pad + 10
    x0, x1 = int(max(0, bx.min() - reach)), int(min(w, bx.max() + reach + 1))
    y0, y1 = int(max(0, by.min() - reach)), int(min(h, by.max() + reach + 1))
    yy, xx = np.mgrid[y0:y1, x0:x1]
    T, S = fr.to_ts(xx.astype(np.float64), yy.astype(np.float64))
    Lt = edge["low"][1] + edge["low"][0] * T
    Rt = edge["high"][1] + edge["high"][0] * T
    cand = ((T >= ref_t.min()) & (T <= t_end) & (S >= Lt - 1) & (S <= Rt + 1) & (Rt - Lt > 2)
            & allowed[y0:y1, x0:x1] & ~part_mask[y0:y1, x0:x1])
    cy, cx = np.nonzero(cand)
    t_c, s_c, L_c, R_c = T[cy, cx], S[cy, cx], Lt[cy, cx], Rt[cy, cx]
    dl, dr = s_c - L_c, R_c - s_c

    # Edge profiles may be taken deeper inside the part when the slices next to the cut lost their
    # outline to the front part in Module 01 (e.g. torso shoulder line at the near seam).
    eoff = px(p.get("edge_reference_offset_px", 0))
    if eoff > 0:
        e_ts = ref_t - eoff
        e_meas = _measure_slices(fr, sampler, e_ts, win_lo, win_hi, s_center)
        e_lo = np.array([m[0] if m[4] else np.nan for m in e_meas])
        e_hi = np.array([m[1] if m[4] else np.nan for m in e_meas])
        e_lo = np.where(np.isnan(e_lo), ref_lo, e_lo); e_hi = np.where(np.isnan(e_hi), ref_hi, e_hi)
    else:
        e_ts, e_lo, e_hi = ref_t, ref_lo, ref_hi
    samples = []
    for tk, lk, hk, etk, elk, ehk in zip(ref_t, ref_lo, ref_hi, e_ts, e_lo, e_hi):
        wk = hk - lk
        src = lk + (s_c - L_c) * (wk / np.maximum(R_c - L_c, 1e-3))      # proportional middle
        t_src = np.full_like(src, tk)
        if modes["low"] == "exterior":
            src = np.where(dl < E, elk + dl, src); t_src = np.where(dl < E, etk, t_src)
        if modes["high"] == "exterior":
            src = np.where(dr < E, ehk - dr, src); t_src = np.where(dr < E, etk, t_src)
        if modes["low"] == "synth":                                       # mirror the opposite edge profile
            src = np.where(dl < E, hk - dl, src)
        if modes["high"] == "synth":
            src = np.where(dr < E, lk + dr, src)
        sx, sy = fr.to_xy(t_src, src)
        samples.append(sampler.sample(sx, sy))
    pm = median_premult(np.stack(samples))
    rgba_new = premult_to_u8(pm)
    keep = rgba_new[:, 3] > 0
    out = np.zeros((h, w, 4), np.uint8)
    mask = np.zeros((h, w), bool)
    gy, gx = cy[keep] + y0, cx[keep] + x0
    out[gy, gx] = rgba_new[keep]
    mask[gy, gx] = True

    info = {
        "frame": {"origin": [round(float(o[0]), 1), round(float(o[1]), 1)],
                  "extension_dir": [round(float(d[0]), 4), round(float(d[1]), 4)],
                  "slice_dir": [round(float(e[0]), 4), round(float(e[1]), 4)]},
        "boundary_t_range": [round(float(tb_lo), 1), round(float(tb_hi), 1)],
        "side_modes": modes,
        "side_edges": {k2: {"slope": round(v[0], 4), "offset": round(v[1], 2)} for k2, v in edge.items()},
        "intact_reference_slices": int(len(ref_idx)),
        "joint_width_px": round(width, 1),
        "overlap_length_px": round(L, 1),
        "new_pixels": int(mask.sum()),
    }
    LOG.debug("tube %s: width %.1f L %.1f modes %s new %d", p.get("name"), width, L, modes, mask.sum())
    return TubeResult(out, mask, info)


def _reflect_into(v: np.ndarray, lo: np.ndarray, hi: np.ndarray) -> np.ndarray:
    """Mirror-pad v into [lo, hi] (triangle wave) so deep pixels continue the texture instead of
    repeating one column (no streaks)."""
    span = np.maximum(hi - lo, 1e-3)
    r = np.mod(v - lo, 2 * span)
    return lo + np.where(r > span, 2 * span - r, r)


def _smooth(v: np.ndarray, k_med: int, k_avg: int) -> np.ndarray:
    from scipy.ndimage import median_filter, uniform_filter1d
    return uniform_filter1d(median_filter(v, size=k_med, mode="nearest"), size=k_avg, mode="nearest")


def far_arm_hidden(arm_rgba: np.ndarray, arm_mask: np.ndarray, allowed: np.ndarray, contact_rows: tuple[int, int],
                   p: dict[str, Any], px) -> TubeResult:
    """Row-wise (along the arm axis) cross-section reconstruction of the far arm behind the torso.

    For every axis row: visible inner edge c_in (against the torso), outer contour c_out, visible
    width; full width from the near-arm reference x perspective factor -> new inner contour
    c_new = c_out - W, clamped and smoothed along the axis (no jitter, cel-style clean contour).
    Pixels between c_new and c_in are sampled from the same row mirrored about the tube centre:
    the band next to c_new reproduces the outer outline profile (thickness, colour, AA);
    deeper pixels mirror-pad the arm's own body texture."""
    h, w = arm_mask.shape
    sel = arm_mask.copy()
    sel[:contact_rows[0]] = False
    sel[contact_rows[1] + 1:] = False
    yy, xx = np.nonzero(sel)
    pts = np.stack([xx, yy], 1).astype(np.float64)
    o = pts.mean(0)
    _, _, vt = np.linalg.svd(pts - o, full_matrices=False)
    axis = unit(vt[0] if vt[0][1] > 0 else -vt[0])
    u = np.array([-axis[1], axis[0]])
    if u[0] < 0:
        u = -u

    sampler = Sampler(arm_rgba)
    E = px(p["edge_zone_px"])
    m_in = px(p["body_margin_px"])
    W = {"sleeve": px(p["sleeve_full_width_px"]), "skin": px(p["arm_full_width_px"])}
    HMAX = {"sleeve": px(p["max_hidden_sleeve_px"]), "skin": px(p["max_hidden_arm_px"])}
    min_vis = 2 * E + m_in

    # --- per-row measurements of the visible far arm -------------------------------------
    ay, ax = np.nonzero(arm_mask)
    A_all = (ax - o[0]) * axis[0] + (ay - o[1]) * axis[1]
    C_all = (ax - o[0]) * u[0] + (ay - o[1]) * u[1]
    A_c = (xx - o[0]) * axis[0] + (yy - o[1]) * axis[1]
    a0, a1 = int(np.floor(A_c.min())), int(np.ceil(A_c.max()))
    rows = np.arange(a0, a1 + 1)
    c_in = np.full(len(rows), np.nan); c_out = np.full(len(rows), np.nan)
    skin_frac = np.zeros(len(rows))
    rgb = arm_rgba[..., :3].astype(int)
    is_skin = (rgb[..., 0] - rgb[..., 2] > 45) & (arm_rgba[..., 3] >= 200)
    is_solid = (arm_rgba[..., 3] >= 200) & (0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2] >= 110)
    bins = np.round(A_all).astype(int)
    for i, r in enumerate(rows):
        m = bins == r
        if not m.any():
            continue
        c_in[i], c_out[i] = C_all[m].min(), C_all[m].max()
        solid = is_solid[ay[m], ax[m]]
        if solid.any():
            skin_frac[i] = is_skin[ay[m], ax[m]][solid].mean()
    # one clean sleeve->skin transition: the sleeve is above the hem, skin below
    from scipy.ndimage import median_filter
    sf = median_filter(skin_frac, size=int(p.get("zone_smooth_rows", 15)) | 1, mode="nearest")
    measured = ~np.isnan(c_in)
    skin_rows = np.nonzero(measured & (sf > 0.5))[0]
    hem_i = int(skin_rows.min()) if len(skin_rows) else len(rows)
    zone = np.where(np.arange(len(rows)) >= hem_i, "skin", "sleeve")
    wv = c_out - c_in
    valid = ~np.isnan(wv) & (wv >= min_vis)
    if valid.sum() < 5:
        raise ReconError("far arm: not enough measurable cross-sections")
    # rows too thin (shoulder top) borrow the nearest valid row further down the axis
    vidx = np.nonzero(valid)[0]
    src_row = np.array([vidx[np.argmin(np.abs(vidx - i))] for i in range(len(rows))])
    Wz = np.where(zone == "skin", W["skin"], W["sleeve"])[src_row]
    Hz = np.where(zone == "skin", HMAX["skin"], HMAX["sleeve"])[src_row]
    cin_s, cout_s = c_in[src_row], c_out[src_row]
    hidden = np.clip(Wz - (cout_s - cin_s), 0, Hz)
    c_new = cin_s - hidden
    # smooth the new inner contour separately for each zone run (keeps the sleeve-hem step)
    zr = zone[src_row]
    c_new_s = c_new.copy()
    start = 0
    for i in range(1, len(rows) + 1):
        if i == len(rows) or zr[i] != zr[start]:
            seg = slice(start, i)
            n_seg = i - start
            if n_seg >= 8:      # low-order polynomial: clean, unbroken cel-style contour
                tt = np.arange(n_seg, dtype=np.float64)
                coef = np.polyfit(tt, c_new[seg], int(p.get("contour_poly_degree", 2)))
                c_new_s[seg] = np.polyval(coef, tt)
            elif n_seg >= 3:
                c_new_s[seg] = _smooth(c_new[seg], min(9, n_seg | 1), min(7, n_seg))
            start = i
    # visible rows: the measured c_in of the row itself bounds the new region
    c_in_row = np.where(np.isnan(c_in), cin_s, c_in)

    # --- candidate pixels -------------------------------------------------------------------
    cand = allowed & ~arm_mask
    cand[:max(0, contact_rows[0] - int(px(p.get("rows_above_contact_px", 0))))] = False
    cand[contact_rows[1] + 1:] = False
    cy, cx = np.nonzero(cand)
    A = (cx - o[0]) * axis[0] + (cy - o[1]) * axis[1]
    C = (cx - o[0]) * u[0] + (cy - o[1]) * u[1]
    ri = np.clip(np.round(A).astype(int) - a0, 0, len(rows) - 1)
    inside = (C >= c_new_s[ri] - 1.5) & (C <= c_in_row[ri] + 1.0)
    cy, cx, A, C, ri = cy[inside], cx[inside], A[inside], C[inside], ri[inside]
    sr_ = src_row[ri]
    delta = C - c_new_s[ri]                                                  # distance to the new contour
    zone_px = zr[ri]

    # Zone profiles (median over all measurable rows of the zone) instead of per-row mirroring:
    #  * edge profile: RGBA as a function of distance from the outer contour (0..E) -> one clean,
    #    evenly thick, anti-aliased inner outline;
    #  * body profile: RGBA as a function of relative position across the visible width -> cel
    #    bands continue along the arm without streaks or mirrored hem fragments.
    zone_prof = {}
    d_grid = np.arange(0, E + 1e-6, 0.25)
    u_grid = np.linspace(0, 1, 41)
    for zname in ("sleeve", "skin"):
        rows_z = np.nonzero(valid & (zone == zname))[0]
        if not len(rows_z):
            continue
        # exclude rows right at the hem so the hem outline does not pollute the body profile
        if zname == "sleeve":
            rows_z = rows_z[rows_z < hem_i - int(E)]
        else:
            rows_z = rows_z[rows_z > hem_i + int(E)]
        if not len(rows_z):
            continue
        Rz = rows[rows_z].astype(np.float64)
        DD = co_grid = c_out[rows_z][:, None] - d_grid[None, :]
        ex = o[0] + Rz[:, None] * axis[0] + DD * u[0]
        ey = o[1] + Rz[:, None] * axis[1] + DD * u[1]
        edge_prof = np.median(sampler.sample(ex, ey), axis=0)                 # len(d_grid) x 4 (premult)
        lo_b = c_in[rows_z][:, None] + m_in
        hi_b = c_out[rows_z][:, None] - E
        UU = lo_b + u_grid[None, :] * (hi_b - lo_b)
        bx = o[0] + Rz[:, None] * axis[0] + UU * u[0]
        by = o[1] + Rz[:, None] * axis[1] + UU * u[1]
        body_prof = np.median(sampler.sample(bx, by), axis=0)                 # len(u_grid) x 4
        zone_prof[zname] = (edge_prof, body_prof)
    if set(zone_prof) != {"sleeve", "skin"}:
        raise ReconError("far arm: could not build sleeve/skin profiles")

    pm = np.zeros((len(C), 4), np.float32)
    hidden_w = np.maximum(c_in_row[ri] - c_new_s[ri], 1e-3)
    for zname, (edge_prof, body_prof) in zone_prof.items():
        sel = zone_px == zname
        dz = delta[sel]
        # body: mirrored relative position inside the hidden strip -> body profile
        rel = np.clip(1.0 - (dz - E) / np.maximum(hidden_w[sel] - E, 1.0), 0, 1)
        body = np.stack([np.interp(rel, u_grid, body_prof[:, c]) for c in range(4)], -1)
        edge = np.stack([np.interp(np.clip(E - dz, 0, E), d_grid, edge_prof[:, c][::-1]) for c in range(4)], -1)
        # for dz < 0 (just outside the contour) the outer AA ramp of the edge profile is used
        outer = np.stack([np.interp(np.clip(-dz, 0, E), d_grid, edge_prof[:, c]) for c in range(4)], -1)
        val = np.where((dz < E)[:, None], edge, body)
        val = np.where((dz < 0)[:, None], outer, val)
        pm[sel] = val
    # sleeve hem continued across the hidden sleeve: sleeve rows within E above the hem, where the
    # sleeve overhangs the (narrower) arm, use the edge profile by axial distance to the hem
    hem_A = rows[min(hem_i, len(rows) - 1)]
    dist_hem = hem_A - A
    hem_band = (zone_px == "sleeve") & (dist_hem >= 0) & (dist_hem < E) & (C < c_in_row[ri] - m_in)
    ep = zone_prof["sleeve"][0]
    hem_val = np.stack([np.interp(E - dist_hem[hem_band], d_grid, ep[:, c][::-1]) for c in range(4)], -1)
    pm[hem_band] = hem_val                   # hem line across the whole hidden sleeve width
    rgba_new = premult_to_u8(pm)
    keep = rgba_new[:, 3] > 0
    out = np.zeros((h, w, 4), np.uint8)
    mask = np.zeros((h, w), bool)
    out[cy[keep], cx[keep]] = rgba_new[keep]
    mask[cy[keep], cx[keep]] = True
    info = {
        "arm_axis": [round(float(axis[0]), 4), round(float(axis[1]), 4)],
        "cross_section_dir": [round(float(u[0]), 4), round(float(u[1]), 4)],
        "contact_rows_y": list(contact_rows),
        "full_width_px": {k2: round(float(v), 1) for k2, v in W.items()},
        "max_hidden_px": {k2: round(float(v), 1) for k2, v in HMAX.items()},
        "hidden_width_px_range": [round(float(np.nanmin(hidden)), 1), round(float(np.nanmax(hidden)), 1)],
        "rows_total": int(len(rows)), "rows_measured_valid": int(valid.sum()),
        "rows_borrowing_profile": int((src_row != np.arange(len(rows))).sum()),
        "sleeve_hem_row_y": round(float(o[1] + rows[min(hem_i, len(rows) - 1)] * axis[1]), 1),
        "coloring": "zone median edge profile (inner outline) + zone median body profile (cel bands); hem outline continued across the hidden sleeve",
        "new_pixels": int(mask.sum()),
    }
    return TubeResult(out, mask, info)
