#!/usr/bin/env python3
"""Module 08B - Ground Contact System (Python side; mirrored by scripts/animation/contacts/foot_contacts.gd).

Foot contact points are derived from the ACCEPTED boot textures (alpha >= 128, the same threshold that defined the ground line
in Module 03), placed with the accepted character_definition_v4 transforms and expressed in the local space of the bone each
boot is rigidly bound to (boot_near -> foot_near, boot_far -> foot_far, skeleton_definition.attachments). Nothing in the rig,
textures or skeleton is modified; the definition is regenerated (and its source hashes checked) from the accepted files.

Coordinates: character local space (+X right, +Y down, origin = Character Origin). Each side has its own ground line = the rest
bottom edge of its boot outline (near 0.0, far -10.0: the far foot stands further back in the 3/4 view). Ground metrics are in
source px and in normalized character height (1170 px).

  python3 contacts.py build      -> assets/animations/rig/foot_contact_definition.json + ball_contact_definition.json"""
from __future__ import annotations

import hashlib
import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import anim_core as A  # noqa: E402

MD = ROOT / "assets/characters/base/metadata"
FOOT_DEF = ROOT / "assets/animations/rig/foot_contact_definition.json"
BALL_DEF = ROOT / "assets/animations/rig/ball_contact_definition.json"
CHAR_H = 1170.0
SIDES = {"near": ("boot_near", "foot_near"), "far": ("boot_far", "foot_far")}
ALPHA = 128
BAND_PX = 12.0          # bottom band (rest) that defines heel / toe contact zones
OUTLINE_STEP = 3        # one outline sample every 3 texture columns
CONTACT_TOL = 4.0       # foot within 4 px of its ground line = touching (Module 07 profile value, unchanged)
PEN_TOL = 2.0           # penetration tolerance (Module 07 profile value, unchanged)


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def build() -> dict:
    rig = A.Rig()
    cd = json.loads((MD / "character_definition_v4.json").read_text())
    parts = {p["id"]: p for p in cd["parts"]}
    rest = rig.globals({})
    out = {"schema": "huyen_thoai_fc.foot_contact_definition", "schema_version": 1, "rig_family_id": "base_body_v2", "rig_signature": rig.signature,
           "character_definition": "assets/characters/base/metadata/character_definition_v4.json",
           "character_definition_sha256": sha(MD / "character_definition_v4.json"), "character_height_px": CHAR_H,
           "alpha_threshold": ALPHA, "bottom_band_px": BAND_PX, "contact_tolerance_px": CONTACT_TOL, "penetration_tolerance_px": PEN_TOL,
           "method": "per texture column: bottom edge of the lowest pixel with alpha >= 128 (ground-facing outline), sampled every 3 columns; "
                     "points stored in the local space of the bone the boot is rigidly bound to; ground line per side = rest lowest outline point",
           "sides": {}}
    for side, (pid, bone) in SIDES.items():
        p = parts[pid]
        tex = ROOT / p["texture_path"].replace("res://", "")
        a = np.asarray(Image.open(tex).convert("RGBA"))[..., 3] >= ALPHA
        ys, xs = np.nonzero(a)
        ox, oy = p["transform"]["position"]
        cols = list(range(int(xs.min()), int(xs.max()) + 1))
        pts = []
        for x in cols:
            col = ys[xs == x]
            if col.size:
                pts.append((x + 0.5 + ox, float(col.max() + 1) + oy))
        ground = max(q[1] for q in pts)
        band = [q for q in pts if q[1] >= ground - BAND_PX]
        g = rest[bone]
        loc = lambda q: [round(v, 4) for v in A.inv_apply(g, q)]
        sample = pts[::OUTLINE_STEP]
        if sample[-1] != pts[-1]:
            sample.append(pts[-1])
        heel = min(band, key=lambda q: q[0])
        toe = max(band, key=lambda q: q[0])
        lowest = [q for q in pts if q[1] >= ground - 1e-6]
        sole = lowest[len(lowest) // 2]
        jp = rig.joint_positions({})
        named = {"heel": heel, "sole": sole, "toe": toe, "toe_tip": pts[-1], "foot_pivot": jp[bone]["start"], "ball_of_foot": jp[bone]["end"]}
        hz = [q for q in band if q[0] <= heel[0] + 0.35 * (toe[0] - heel[0])]
        tz = [q for q in band if q[0] >= toe[0] - 0.35 * (toe[0] - heel[0])]
        out["sides"][side] = {"part": pid, "bone": bone, "texture": p["texture_path"].replace("res://", ""), "texture_sha256": sha(tex),
                              "ground_y": round(ground, 4), "rest_heel_y": round(max(q[1] for q in hz), 4), "rest_toe_y": round(max(q[1] for q in tz), 4), "rest_contact_x_range": [round(heel[0], 3), round(toe[0], 3)],
                              "points": {k: {"local": loc(v), "rest_character": [round(v[0], 3), round(v[1], 3)]} for k, v in named.items()},
                              "outline_local": [loc(q) for q in sample], "outline_count": len(sample),
                              "heel_zone_local": [loc(q) for q in hz], "toe_zone_local": [loc(q) for q in tz]}
    FOOT_DEF.write_text(json.dumps(out, indent=1) + "\n")
    # ---- ball contact sockets (preview / metadata only: the ball is never part of the character)
    sockets = {}
    for side, (pid, bone) in SIDES.items():
        s = out["sides"][side]
        sockets[f"instep_{side}"] = {"bone": bone, "local": s["points"]["ball_of_foot"]["local"], "use": "pass / shot / volley contact (instep)"}
        sockets[f"toe_{side}"] = {"bone": bone, "local": s["points"]["toe_tip"]["local"], "use": "toe poke / tackle contact"}
        sockets[f"sole_{side}"] = {"bone": bone, "local": s["points"]["sole"]["local"], "use": "trap under the sole"}
    gh = rest["head"]
    head_part = parts["head"]
    hx, hy = head_part["transform"]["position"]
    hw, hh = head_part["texture_size"]
    forehead = (hx + 0.80 * hw, hy + 0.30 * hh)
    sockets["forehead"] = {"bone": "head", "local": [round(v, 4) for v in A.inv_apply(gh, forehead)], "use": "header contact (front of the head sprite)"}
    for side in ("near", "far"):
        sockets[f"hand_{side}"] = {"bone": f"hand_{side}", "local": [round(v, 4) for v in A.inv_apply(rest[f"hand_{side}"], rig.joint_positions({})[f"hand_{side}"]["end"])],
                                   "use": "goalkeeper catch / save"}
    sockets["chest"] = {"bone": "chest", "local": [round(v, 4) for v in A.inv_apply(rest["chest"], rig.joint_positions({})["chest"]["end"])], "use": "chest control"}
    ball = {"schema": "huyen_thoai_fc.ball_contact_definition", "schema_version": 1, "rig_family_id": "base_body_v2", "rig_signature": rig.signature,
            "ball_preview_radius_px": 40.0, "ball_note": "preview proxy only (debug); never rendered into the character, never gameplay physics",
            "sockets": sockets,
            "contact_types": ["pass", "long_pass", "through_pass", "shot", "power_shot", "volley", "receive", "trap", "dribble_touch", "turn_touch",
                              "tackle", "block", "interception", "header", "catch", "save"],
            "event_contract": "ball_contact is the ONLY gameplay-equivalent ball event of a clip; ball_pass / ball_shot / ball_receive / ball_trap are "
                              "presentation aliases carried in ball_contact.payload.contact_type, never emitted as separate events"}
    BALL_DEF.write_text(json.dumps(ball, indent=1) + "\n")
    return out


_DEF = None


def definition() -> dict:
    global _DEF
    if _DEF is None:
        _DEF = json.loads(FOOT_DEF.read_text())
    return _DEF


def foot_points(rig: A.Rig, rot: dict, pos: dict | None = None, g: dict | None = None) -> dict:
    """world (character-space) contact points per side for a pose (raw deltas)."""
    d = definition()
    g = g or rig.globals(rot, pos)
    out = {}
    for side, s in d["sides"].items():
        m = g[s["bone"]]
        outline = [A.apply(m, q) for q in s["outline_local"]]
        named = {k: A.apply(m, v["local"]) for k, v in s["points"].items()}
        heel = max(A.apply(m, q)[1] for q in s["heel_zone_local"])
        toe = max(A.apply(m, q)[1] for q in s["toe_zone_local"])
        low = max(outline, key=lambda q: q[1])
        out[side] = {"ground_y": s["ground_y"], "lowest": low, "heel_y": heel, "toe_y": toe, "named": named, "outline": outline,
                     "penetration_px": max(0.0, low[1] - s["ground_y"]), "clearance_px": max(0.0, s["ground_y"] - low[1]),
                     "heel_gap": s["rest_heel_y"] - heel, "toe_gap": s["rest_toe_y"] - toe}      # lift of the heel / toe zone vs its rest height
    return out


def contact_state(fp: dict, tol: float = CONTACT_TOL) -> dict:
    """PLANTED (heel and toe zones within tol of their rest height = sole flat on the ground) / TOE_CONTACT / HEEL_CONTACT /
    SWING (off the ground while the other foot is down) / AIRBORNE (no foot down)"""
    st = {}
    for side, f in fp.items():
        h, t = f["heel_gap"] <= tol, f["toe_gap"] <= tol
        st[side] = "PLANTED" if h and t else "TOE_CONTACT" if t else "HEEL_CONTACT" if h else "OFF"
    any_down = any(v != "OFF" for v in st.values())
    return {s: (v if v != "OFF" else ("SWING" if any_down else "AIRBORNE")) for s, v in st.items()}


def measure(clip: dict, rig: A.Rig | None = None, subframes: int = 4, virtual_speed: float = 0.0, contacts: list | None = None,
            virtual_accel: float = 0.0) -> dict:
    """Ground metrics of a clip (authoring frames + `subframes` samples per frame interval).
    virtual_speed (px/s, +x = facing direction) turns the in-place clip into a world-space preview: world_x = local_x + v*t.
    contacts = declared contact intervals [{"side", "from", "to", "type": PLANTED|TOE_CONTACT|HEEL_CONTACT, "lock": bool}]
    (default: clip.metadata.contacts). Planted-foot displacement / sliding / lock error are measured on the declared PLANTED
    intervals only (a declared interval may not be shortened to pass)."""
    rig = rig or A.Rig()
    contacts = contacts if contacts is not None else (clip.get("metadata") or {}).get("contacts", [])
    fps = clip["authoring_fps"]
    d = clip["duration_seconds"]
    n = int(math.floor(d * fps + 1e-9))
    ts = sorted({round(i / (fps * (subframes + 1)), 9) for i in range(n * (subframes + 1) + 1)} | {round(d, 9)})
    ts = [t for t in ts if t <= d + 1e-9]
    rows = []
    for t in ts:
        ev = A.evaluate(clip, t)
        pos = {k: tuple(v) for k, v in ev["position_delta_px"].items()}
        fp = foot_points(rig, ev["rotation_delta_degrees"], pos)
        rows.append({"t": t, "on_frame": abs(t * fps - round(t * fps)) < 1e-6, "fp": fp, "state": contact_state(fp)})
    res = {"samples": len(rows), "subframes": subframes, "virtual_speed_px_s": virtual_speed, "virtual_accel_px_s2": virtual_accel, "sides": {}}
    worst_pen = {"px": 0.0}
    for r in rows:
        for side, f in r["fp"].items():
            if f["penetration_px"] > worst_pen["px"]:
                worst_pen = {"px": round(f["penetration_px"], 3), "t": r["t"], "side": side, "on_frame": r["on_frame"]}
    res["max_penetration_px"] = worst_pen["px"]
    res["max_penetration_norm"] = round(worst_pen["px"] / CHAR_H, 6)
    res["worst_penetration"] = worst_pen
    res["max_penetration_frames_only_px"] = round(max((f["penetration_px"] for r in rows if r["on_frame"] for f in r["fp"].values()), default=0.0), 3)
    for side in ("near", "far"):
        decl = [c for c in contacts if c["side"] == side and c.get("type", "PLANTED") == "PLANTED"]
        disp, slide_world, slide_local, lock_err, dur = 0.0, 0.0, 0.0, 0.0, 0.0
        for c in decl:
            seg = [r for r in rows if c["from"] - 1e-9 <= r["t"] <= c["to"] + 1e-9]
            if not seg:
                continue
            dur += c["to"] - c["from"]
            # a planted foot may roll (heel off / toes up / rocker sole): the contact is the lowest outline point.
            # lock error = |lowest point - ground line| on the declared planted samples (touching, not floating, not sinking);
            # slide (no-slip test) = for EVERY outline point, the world-x range over the samples where that point touches the ground
            # (world x = local x + virtual_speed * t): a rolling foot moves its contact along the sole, a sliding foot moves a touching point
            lock_err = max(lock_err, max(abs(r["fp"][side]["lowest"][1] - r["fp"][side]["ground_y"]) for r in seg))
            npts = len(seg[0]["fp"][side]["outline"])
            for i in range(npts):
                down = [(r["fp"][side]["outline"][i][0], r["t"], r["fp"][side]["outline"][i][1]) for r in seg
                        if r["fp"][side]["ground_y"] - r["fp"][side]["outline"][i][1] <= CONTACT_TOL * 0.5]
                if len(down) < 2:
                    continue
                lx = [q[0] for q in down]
                wx = [q[0] + virtual_speed * q[1] + 0.5 * virtual_accel * q[1] * q[1] for q in down]     # 08.1: accelerating body (run_start)
                slide_local = max(slide_local, max(lx) - min(lx))
                slide_world = max(slide_world, max(wx) - min(wx))
                disp = max(disp, max(math.hypot(wx[j] - wx[0], down[j][2] - down[0][2]) for j in range(len(down))))
        states = [r["state"][side] for r in rows]
        trans = sum(1 for i in range(1, len(states)) if states[i] != states[i - 1])
        # contact transition discontinuity: largest per-sample jump of the lowest point (px / sample) around state changes
        jumps = [abs(rows[i]["fp"][side]["lowest"][1] - rows[i - 1]["fp"][side]["lowest"][1]) for i in range(1, len(rows)) if states[i] != states[i - 1]]
        res["sides"][side] = {
            "ground_y": definition()["sides"][side]["ground_y"],
            "max_penetration_px": round(max(r["fp"][side]["penetration_px"] for r in rows), 3),
            "max_clearance_px": round(max(r["fp"][side]["clearance_px"] for r in rows), 3),
            "declared_planted_intervals": len(decl), "declared_planted_seconds": round(dur, 4),
            "planted_displacement_world_px": round(disp, 3), "foot_slide_world_px": round(slide_world, 3), "foot_slide_local_px": round(slide_local, 3),
            "foot_lock_error_px": round(lock_err, 3),
            "detected_states": {k: states.count(k) for k in ("PLANTED", "TOE_CONTACT", "HEEL_CONTACT", "SWING", "AIRBORNE")},
            "state_changes": trans, "max_transition_jump_px": round(max(jumps, default=0.0), 3)}
    res["timeline"] = [{"t": r["t"], "near": r["state"]["near"], "far": r["state"]["far"],
                        "pen": [round(r["fp"]["near"]["penetration_px"], 2), round(r["fp"]["far"]["penetration_px"], 2)]} for r in rows if r["on_frame"]]
    return res


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "build":
        d = build()
        print(json.dumps({s: {"ground_y": v["ground_y"], "outline": v["outline_count"], "heel": v["points"]["heel"]["rest_character"],
                              "toe": v["points"]["toe"]["rest_character"]} for s, v in d["sides"].items()}))
