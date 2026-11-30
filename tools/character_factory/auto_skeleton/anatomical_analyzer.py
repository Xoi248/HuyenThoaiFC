"""Module 04 — anatomical landmark detection for base_idle_34.

Strategy (per joint group):
  * measure what is VISIBLE: clothing edges (shirt hem, shorts hems, sleeve cuffs, sock tops, boot collars),
    skin bands, limb centrelines + width profiles (cross-sections), contour turning, boot sole/heel/toe extents;
  * place hidden joints (hips in shorts, shoulders in sleeves, ankles in boots, ball of foot) with the ratios
    of anatomical_config.json applied BETWEEN those measured landmarks, and mark them inferred;
  * never use the Module 02.1 test pivots as input — they are only compared afterwards.
"""
from __future__ import annotations

import numpy as np
from scipy import ndimage

from landmark_detector import (Scene, boundary_points, colour_masks, cross_sections, largest_component,
                               polyline_length, row_run, turning_angle_deg)


class LM:
    def __init__(self):
        self.items: dict[str, dict] = {}

    def add(self, lid, p, conf, vis, method, parts, evidence, bone=None):
        self.items[lid] = {"id": lid, "source": [float(p[0]), float(p[1])], "confidence": float(round(conf, 2)),
                           "confidence_label": "high" if conf >= 0.8 else ("medium" if conf >= 0.55 else "low"),
                           "visibility": vis, "detection_method": method, "related_parts": parts,
                           "evidence": evidence, "related_bone": bone}

    def p(self, lid) -> np.ndarray:
        return np.array(self.items[lid]["source"], float)


def _centre_cols(m: np.ndarray) -> float:
    ys, xs = np.nonzero(m)
    return float(np.median(xs)) + 0.5


def _top_bottom_at(m: np.ndarray, cx: float, half: int = 8) -> tuple[float, float]:
    cols = m[:, int(cx) - half:int(cx) + half + 1]
    rows = np.nonzero(cols.any(axis=1))[0]
    return float(rows.min()), float(rows.max()) + 1.0


def analyse(sc: Scene, origin: np.ndarray) -> tuple[dict, dict]:
    cfg = sc.cfg
    cm = colour_masks(sc)
    skin, cloth = cm["skin"], cm["cloth"]
    lm = LM()
    meas: dict = {}

    # ------------------------------------------------------------------ knees (skin band between shorts hem and sock top)
    for side in ("near", "far"):
        leg = sc.part(f"leg_{side}")
        sk = largest_component(leg & skin)
        cx = _centre_cols(sk)
        hem_y, sock_top_y = _top_bottom_at(sk, cx, half=10)
        meas[f"leg_{side}"] = {"skin_hem_y": hem_y, "sock_top_y": sock_top_y, "skin_centre_x": cx}
        ky = sock_top_y - cfg["knees"]["knee_ratio_above_sock_top_in_skin_band"] * (sock_top_y - hem_y)
        run = row_run(leg, int(ky), cx)
        kx = (run[0] + run[1]) / 2.0
        widths = []
        for y in range(int(hem_y) + 2, int(sock_top_y) - 1):
            r = row_run(leg, y, cx)
            if r:
                widths.append((y, r[1] - r[0]))
        lm.add(f"knee_{side}", (kx, ky), 0.65, "visible",
               f"leg centre (row run) at {cfg['knees']['knee_ratio_above_sock_top_in_skin_band']} of the visible skin band above the sock top",
               [f"leg_{side}"], {"shorts_hem_y": hem_y, "sock_top_y": sock_top_y,
                                 "leg_width_range_in_skin_band": [float(min(w for _, w in widths)), float(max(w for _, w in widths))]},
               bone=f"shin_{side}")

    # ------------------------------------------------------------------ ankles + feet
    for side in ("near", "far"):
        boot = sc.part(f"boot_{side}")
        leg = sc.part(f"leg_{side}")
        ys, xs = np.nonzero(boot)
        top, lowest = float(ys.min()), float(ys.max()) + 1.0
        # sole line = lowest row where the boot is still one wide run (below it only the cleats remain)
        maxw = max((row_run(boot, y, xs.mean()) or (0, 0))[1] - (row_run(boot, y, xs.mean()) or (0, 0))[0] for y in range(int(top), int(lowest)))
        sole = lowest
        for y in range(int(lowest) - 1, int(top), -1):
            r = row_run(boot, y, xs.mean())
            if r and (r[1] - r[0]) >= 0.6 * maxw and np.count_nonzero(np.diff(np.nonzero(boot[y])[0]) > 1) == 0:
                sole = float(y + 1)
                break
        sock = leg & cloth
        sock_rows = np.nonzero(sock.any(axis=1))[0]
        cx_low = _centre_cols(sock & (np.arange(sock.shape[0])[:, None] >= sock_rows.max() - 40))
        collar_y, _ = _top_bottom_at(boot, cx_low, half=6)
        # sock centre just above the collar (median of row runs), then the short way down along the shin direction
        cents = []
        for y in range(int(collar_y) - 40, int(collar_y) - 4):
            r = row_run(sock, y, cx_low)
            if r:
                cents.append(((r[0] + r[1]) / 2.0, y + 0.5))
        cents = np.array(cents)
        sc_pt = np.array([np.median(cents[:, 0]), np.median(cents[:, 1])])
        knee = lm.p(f"knee_{side}")
        shin_dir = (sc_pt - knee) / np.linalg.norm(sc_pt - knee)
        ank_y = collar_y + cfg["ankles"]["ankle_ratio_collar_to_sole"] * (sole - collar_y)
        ank = sc_pt + shin_dir * (ank_y - sc_pt[1]) / shin_dir[1]
        meas[f"boot_{side}"] = {"top": top, "sole_line": sole, "lowest_row_incl_cleats": lowest, "collar_y": collar_y}
        lm.add(f"ankle_{side}", ank, 0.6, "inferred",
               "sock centre just above the boot collar, continued along the knee->sock shin direction to "
               f"collar + {cfg['ankles']['ankle_ratio_collar_to_sole']} x (collar->sole line)",
               [f"leg_{side}", f"boot_{side}"], {"boot_collar_y": collar_y, "sole_line_y": sole, "sock_centre_above_collar": sc_pt.tolist()},
               bone=f"foot_{side}")
        band = cfg["feet"]["sole_band_ratio"]
        lower = boot & (np.arange(boot.shape[0])[:, None] >= sole - band * (sole - collar_y)) & (np.arange(boot.shape[0])[:, None] < sole)
        lys, lxs = np.nonzero(lower)
        heel_x, toe_x = float(lxs.min()), float(lxs.max()) + 1.0
        heel_y = float(np.mean(lys[lxs <= lxs.min() + 3])) + 0.5
        toe_y = float(np.mean(lys[lxs >= lxs.max() - 3])) + 0.5
        lm.add(f"heel_{side}", (heel_x + 0.5, heel_y), 0.85, "visible", "rearmost boot pixel in the band above the sole line",
               [f"boot_{side}"], {"sole_band_ratio": band})
        lm.add(f"toe_{side}_end", (toe_x - 0.5, toe_y), 0.85, "visible", "foremost (+X, facing right) boot pixel in the band above the sole line",
               [f"boot_{side}"], {"sole_band_ratio": band}, bone=f"toe_{side}")
        ball_x = heel_x + cfg["feet"]["ball_ratio_heel_to_toe"] * (toe_x - heel_x)
        ball_y = sole - cfg["feet"]["ball_height_ratio_above_sole"] * (sole - collar_y)
        lm.add(f"ball_of_foot_{side}", (ball_x, ball_y), 0.5, "inferred",
               f"heel->toe {cfg['feet']['ball_ratio_heel_to_toe']} along the boot, {cfg['feet']['ball_height_ratio_above_sole']} of collar->sole line above the sole line",
               [f"boot_{side}"], {"heel_x": heel_x, "toe_x": toe_x}, bone=f"toe_{side}")
        low = int(lowest) - 1
        cxs = np.nonzero(boot[low - 3:low + 1].any(axis=0))[0]
        lm.add(f"sole_contact_{side}", (cxs.mean() + 0.5, lowest), 0.9, "visible", "centre of the lowest 4-row opaque band of the boot (cleats)",
               [f"boot_{side}"], {"lowest_row": low})

    # ------------------------------------------------------------------ waist, crotch, hips, pelvis
    torso, pelvis = sc.part("torso"), sc.part("pelvis")
    pcx = _centre_cols(pelvis)
    waist_rows = []
    for x in range(int(pcx) - 40, int(pcx) + 41):
        col = np.nonzero(torso[:, x])[0]
        if col.size:
            waist_rows.append(col.max() + 1)
    waist_y = float(np.median(waist_rows))
    # crotch apex: highest point of the gap between the two shorts tubes (between the two knees)
    kn, kf = lm.p("knee_near"), lm.p("knee_far")
    shorts = pelvis | sc.part("leg_near") & cloth | sc.part("leg_far") & cloth
    best = None
    for x in range(int(kn[0]) + 10, int(kf[0]) - 10):
        col = shorts[:, x]
        rows = np.nonzero(col[int(waist_y):])[0]
        if rows.size == 0:
            continue
        bottom = int(waist_y) + rows.max() + 1
        if best is None or bottom < best[1]:
            best = (x, bottom)
    crotch = np.array([best[0] + 0.5, float(best[1])])
    meas["pelvis"] = {"waist_y": waist_y, "crotch": crotch.tolist(), "pelvis_centre_col": pcx}
    lm.add("crotch", crotch, 0.75, "visible", "highest bottom edge of the shorts between the two legs (column scan)",
           ["pelvis"], {"waist_y": waist_y})

    hips = {}
    for side in ("near", "far"):
        leg = sc.part(f"leg_{side}")
        m = meas[f"leg_{side}"]
        hem_y = m["skin_hem_y"]
        hy = waist_y + cfg["hips"]["hip_height_ratio_waist_to_hem"] * (hem_y - waist_y)
        # thigh axis through the knee and the skin-band centre, extrapolated up to hip height
        sk_mid_y = (m["skin_hem_y"] + m["sock_top_y"]) / 2.0
        r = row_run(leg, int(sk_mid_y), m["skin_centre_x"])
        sk_mid = np.array([(r[0] + r[1]) / 2.0, sk_mid_y])
        knee = lm.p(f"knee_{side}")
        d = sk_mid - knee
        ax = float(knee[0] + d[0] * (hy - knee[1]) / d[1]) if abs(d[1]) > 1e-6 else float(knee[0])
        # shorts tube centre at hip height: from the outer silhouette edge of the shorts to the crotch line
        row = np.nonzero(shorts[int(hy)])[0]
        outer = float(row.min()) if side == "near" else float(row.max()) + 1.0
        tube_c = (outer + crotch[0]) / 2.0
        w = cfg["hips"]["hip_x_weight_thigh_axis"]
        hx = w * ax + (1 - w) * tube_c
        hips[side] = np.array([hx, hy])
        lm.add(f"hip_{side}", (hx, hy), 0.55, "inferred",
               f"y = waist + {cfg['hips']['hip_height_ratio_waist_to_hem']} x (shorts hem - waist); x = {w} x thigh axis + {1 - w:.1f} x shorts-tube centre",
               ["pelvis", f"leg_{side}"], {"waist_y": waist_y, "shorts_hem_y": hem_y, "thigh_axis_x": ax, "shorts_tube_centre_x": tube_c,
                                           "outer_shorts_edge_x": outer, "crotch_x": float(crotch[0])}, bone=f"thigh_{side}")
    pc = (hips["near"] + hips["far"]) / 2.0
    lm.add("pelvis_centre", pc, 0.6, "inferred", "midpoint of the two anatomical hips (inside the shorts)", ["pelvis"],
           {"hip_near": hips["near"].tolist(), "hip_far": hips["far"].tolist()}, bone="pelvis")

    # ------------------------------------------------------------------ torso axis, neck, head
    neck = sc.part("neck")
    nk_sk = neck & skin
    ncx = _centre_cols(nk_sk)
    # collar: top edge of the torso (shirt) across the visible neck columns
    xs_n = np.nonzero(nk_sk.any(axis=0))[0]
    collar = []
    for x in range(xs_n.min(), xs_n.max() + 1):
        col = np.nonzero(torso[:, x])[0]
        if col.size:
            collar.append((x + 0.5, float(col.min())))
    collar = np.array(collar)
    neck_base = np.array([collar[:, 0].mean(), float(np.median(collar[:, 1]))])
    jaw = boundary_points(nk_sk, sc.part("head"), 2)
    jaw_c = jaw.mean(axis=0)
    hp_r = cfg["torso"]["head_pivot_ratio_in_visible_neck"]
    head_pivot = jaw_c + hp_r * (neck_base - jaw_c)
    hm = sc.part("head")
    hys, hxs = np.nonzero(hm)
    head_centre = np.array([hxs.mean() + 0.5, hys.mean() + 0.5])
    head_top = np.array([float(np.median(hxs[hys == hys.min()])) + 0.5, float(hys.min())])
    lm.add("neck_base", neck_base, 0.8, "visible", "mean of the shirt collar (top edge of torso) across the visible neck columns",
           ["neck", "torso"], {"collar_points": int(len(collar))}, bone="neck")
    lm.add("head_pivot", head_pivot, 0.7, "visible",
           f"jaw/neck contact centroid moved {hp_r} of the way to the neck base (top of the cervical spine, NOT the head centre)",
           ["head", "neck"], {"jaw_contact_centroid": jaw_c.tolist(), "jaw_contact_px": int(len(jaw))}, bone="head")
    lm.add("head_centre", head_centre, 0.9, "visible", "area centroid of the visible head", ["head"], {}, bone="head")
    lm.add("head_top", head_top, 0.9, "visible", "topmost head pixel", ["head"], {})

    spine_base = np.array([pc[0] + 0.0, waist_y])
    # torso centreline at waist: middle of the torso mask row just above the hem
    r = row_run(torso, int(waist_y) - 4, pc[0])
    spine_base[0] = (r[0] + r[1]) / 2.0
    lm.add("spine_base", spine_base, 0.7, "visible", "torso centre at the shirt hem (waist line)", ["torso", "pelvis"],
           {"waist_y": waist_y}, bone="spine")
    ax_v = neck_base - spine_base
    ch = spine_base + (1 - cfg["torso"]["chest_centre_ratio"]) * ax_v
    ab = spine_base + (1 - cfg["torso"]["abdomen_ratio"]) * ax_v
    cr = neck_base - cfg["torso"]["clavicle_root_ratio"] * ax_v
    lm.add("chest_centre", ch, 0.6, "inferred", f"waist->collar axis, {cfg['torso']['chest_centre_ratio']} below the collar", ["torso"], {}, bone="chest")
    lm.add("abdomen", ab, 0.6, "inferred", f"waist->collar axis, {cfg['torso']['abdomen_ratio']} below the collar", ["torso"], {})
    lm.add("clavicle_root", cr, 0.55, "inferred", "sternal notch: just below the collar on the torso axis (start of both shoulder-control bones)",
           ["torso"], {}, bone="shoulder_near/shoulder_far")

    # ------------------------------------------------------------------ arms
    for side in ("near", "far"):
        arm = sc.part(f"arm_{side}")
        a_sk = largest_component(arm & skin)
        sleeve = largest_component(arm & cloth)
        cuff_pts = boundary_points(a_sk, sleeve, 12)   # skin and sleeve are separated by ~8 px of line art
        cuff = cuff_pts.mean(axis=0)
        ys, xs = np.nonzero(a_sk)
        pts = np.stack([xs + 0.5, ys + 0.5], axis=1)
        tip = pts[np.argmax(np.linalg.norm(pts - cuff, axis=1))]
        ts, cents, widths = cross_sections(a_sk, cuff, tip, n=140)
        okm = ~np.isnan(widths)
        lo_t, hi_t = cfg["arms"]["wrist_search_range_cuff_to_tip"]
        # wrist = narrowest section BEFORE the hand's widest section (beyond it the fingers are split by line art)
        cand = np.nonzero(okm & (ts >= lo_t) & (ts <= hi_t))[0]
        peak = cand[np.argmax(widths[cand])]
        cand = cand[cand < peak]
        wi = cand[np.argmin(widths[cand])]
        wrist = cents[wi]
        hand_t = ts[wi] + cfg["arms"]["hand_end_ratio_wrist_to_tip"] * (1 - ts[wi])
        hi_idx = int(np.argmin(np.abs(ts - hand_t)))
        hand_end = cents[hi_idx] if okm[hi_idx] else wrist + (tip - wrist) * cfg["arms"]["hand_end_ratio_wrist_to_tip"]
        # shoulder joint: cuff centre -> sleeve centroid, extended (sleeve centroid ~ middle of the hidden upper arm)
        sy, sx = np.nonzero(sleeve)
        sc_c = np.array([sx.mean() + 0.5, sy.mean() + 0.5])
        ext = cfg["arms"]["shoulder_extension_from_cuff_through_sleeve_centroid"]
        shoulder = cuff + ext * (sc_c - cuff)
        # elbow: centreline (shoulder -> cuff -> forearm cross-sections) ; arc ratio, refined by max turning
        fore = cents[okm & (ts <= ts[wi])]
        chain = np.vstack([shoulder[None, :], cuff[None, :], fore])
        s = polyline_length(chain)
        target = cfg["arms"]["elbow_arc_ratio_shoulder_to_wrist"] * s[-1]
        ei = int(np.argmin(np.abs(s - target)))
        win = int(cfg["arms"]["elbow_curvature_window"] * len(chain))
        # the shoulder->cuff->forearm chain has an artificial kink at the cuff: only score forearm samples
        first_ok = 2 + int(cfg["arms"]["elbow_exclude_near_cuff_ratio"] * len(fore))
        last_ok = len(chain) - 1 - int(cfg["arms"]["elbow_exclude_near_wrist_ratio"] * len(fore))
        turns = [(turning_angle_deg(chain, i, 6), i) for i in range(max(first_ok, ei - win), min(last_ok, ei + win))]
        tmax = max(turns) if turns else (0.0, ei)
        method = "arc-length ratio along shoulder->cuff->forearm centreline"
        if tmax[0] >= cfg["arms"]["elbow_curvature_min_deg"]:
            ei = tmax[1]
            method = "max centreline turning angle within the arc-ratio window"
        elbow = chain[ei]
        meas[f"arm_{side}"] = {"cuff_centre": cuff.tolist(), "tip": tip.tolist(), "sleeve_centroid": sc_c.tolist(),
                               "wrist_width": float(widths[wi]), "width_profile_min_max": [float(np.nanmin(widths)), float(np.nanmax(widths))],
                               "elbow_turn_deg": float(tmax[0])}
        lm.add(f"shoulder_{side}", shoulder, 0.5 if side == "far" else 0.55, "inferred",
               f"inside the sleeve: cuff centre -> sleeve centroid extended x{ext}" + (" (partly hidden behind the torso)" if side == "far" else ""),
               ["torso", f"arm_{side}"], {"cuff_centre": cuff.tolist(), "sleeve_centroid": sc_c.tolist()}, bone=f"upper_arm_{side}")
        elbow_vis = "visible" if a_sk[int(elbow[1]), int(elbow[0])] else "inferred"
        lm.add(f"elbow_{side}", elbow, 0.55, elbow_vis, method, [f"arm_{side}"],
               {"arc_ratio": float(s[ei] / s[-1]), "max_turn_deg_in_window": float(tmax[0])}, bone=f"forearm_{side}")
        lm.add(f"wrist_{side}", wrist, 0.75, "visible", "narrowest skin cross-section between forearm and hand",
               [f"arm_{side}"], {"width_px": float(widths[wi]), "t_cuff_to_tip": float(ts[wi])}, bone=f"hand_{side}")
        lm.add(f"hand_{side}_end", hand_end, 0.7, "visible",
               f"hand centreline at {cfg['arms']['hand_end_ratio_wrist_to_tip']} of wrist->farthest fingertip", [f"arm_{side}"],
               {"fingertip": tip.tolist()})
        lm.add(f"sleeve_cuff_{side}", cuff, 0.85, "visible", "centroid of the skin/sleeve contact", [f"arm_{side}"], {"points": int(len(cuff_pts))})

    lm.add("ground_origin", origin, 1.0, "visible", "Character Origin from character_definition.json (unchanged)", ["boot_near", "boot_far"], {}, bone="root")
    for v in lm.items.values():
        v["character"] = [v["source"][0] - float(origin[0]), v["source"][1] - float(origin[1])]
    return lm.items, meas
