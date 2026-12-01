#!/usr/bin/env python3
"""Module 08.2 - independent ball targets + spatial ball-contact validator (Golden: short_pass, normal_shot).

The ball target is defined BEFORE any clip is evaluated, from data that does not depend on the clip's own contact socket:
  * the accepted rig at rest (instep_near socket at rest, ground line of the near side),
  * the action's motion specification (support-foot plant x of the PLANTED far contact = where the player stands next to the ball),
  * the ball radius r (ball_contact_definition.json, 40 px).
  target centre = (rest instep_near x + (support plant x - rest far ankle x) + r * reach, ground_near - r), reach = 0
  -> a ground ball beside the support foot (moved with the support step), centred where the kicking instep hangs at rest: the kicking
     leg meets it close to vertical (classic side-foot pass / instep shot contact) - the instep touches its back surface.
Validation (ball_contact_v3), on the canonical clip:
  contact_distance  = |instep(t_event) - centre| - r            (surface gap; > 0 = no touch, < 0 = foot inside the ball)
  PASS: |contact_distance| <= 0.35 r (14 px) at the ball_contact event, overlap <= 0.5 r (20 px),
        timing: the instant of closest surface approach within +-0.1 s lies within 1/30 s of the event,
        direction: instep velocity at the event points along payload.suggested_direction (cos >= 0.7) and is >= 300 px/s
Negative cases (must FAIL): target moved 80 px, event moved +0.1 s, kicking leg frozen at its backswing pose (event fires, no touch),
target moved 30 px toward the foot (excessive overlap)."""
from __future__ import annotations

import copy
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import anim_core as A  # noqa: E402
import contacts as C  # noqa: E402
import golden_metrics as G  # noqa: E402

BALL = json.loads((ROOT / "assets/animations/rig/ball_contact_definition.json").read_text())
R_BALL = float(BALL["ball_preview_radius_px"])
TOL_CONTACT = 0.35 * R_BALL
MAX_OVERLAP = 0.5 * R_BALL
REACH = {"pass": 0.0, "shot": 0.0}      # ball centre straight below the hip line of the kicking leg (leg vertical at contact)


def socket_at(rig, rot, pos, sock="instep_near"):
    s = BALL["sockets"][sock]
    return A.apply(rig.globals(rot, pos)[s["bone"]], s["local"])


def target_for(spec: dict, rig=None) -> dict:
    """independent ground-ball target from rig rest geometry + the spec's support plant (never from the evaluated clip)"""
    rig = rig or A.Rig()
    rest = rig.joint_positions({})
    inst = socket_at(rig, {}, {})
    sup = next(c for c in spec["contacts"] if c["side"] == spec.get("support_leg", "far") and c.get("type", "PLANTED") == "PLANTED"
               and c["to"] >= 1.0 - 1e-9)
    shift = float(sup.get("x", rest["foot_far"]["start"][0])) - rest["foot_far"]["start"][0]
    ground = C.definition()["sides"]["near"]["ground_y"]
    ct = spec.get("ball", {}).get("contact_type", "pass")
    cx = inst[0] + shift + R_BALL * REACH.get(ct, 1.0)
    return {"centre": [round(cx, 3), round(ground - R_BALL, 3)], "radius_px": R_BALL, "support_plant_x": sup.get("x"), "support_shift_px": round(shift, 3),
            "rest_instep_x": round(inst[0], 3), "rule": "ground ball beside the support foot (moved with the support step), centred below the rest instep of the kicking leg",
            "independent_of": "the evaluated clip (rig rest + motion spec only)"}


def validate(clip: dict, target: dict, rig=None, event_shift: float = 0.0) -> dict:
    rig = rig or A.Rig()
    fc = G.FastClip(clip)
    bc = clip["metadata"]["ball_contact"]
    ev = next(e for e in clip["events"] if e["event_id"] == "ball_contact")
    te = ev["time_seconds"] + event_shift
    c = target["centre"]
    r = target["radius_px"]

    def gap(t):
        rot, pos = fc.at(t, wrap=False)
        p = socket_at(rig, rot, pos, bc.get("socket", "instep_near"))
        return math.dist(p, c) - r, p
    g0, p0 = gap(te)
    best = min(((abs(gap(te + k / 240.0)[0]), te + k / 240.0) for k in range(-24, 25)), key=lambda x: x[0])
    rot_a, pos_a = fc.at(te - 1 / 240, wrap=False)
    rot_b, pos_b = fc.at(te + 1 / 240, wrap=False)
    pa = socket_at(rig, rot_a, pos_a, bc.get("socket", "instep_near"))
    pb = socket_at(rig, rot_b, pos_b, bc.get("socket", "instep_near"))
    vel = [(pb[0] - pa[0]) * 120.0, (pb[1] - pa[1]) * 120.0]
    sp = math.hypot(*vel)
    sd = ev.get("payload", {}).get("suggested_direction") or bc.get("suggested_direction") or [1.0, 0.0]
    cosd = (vel[0] * sd[0] + vel[1] * sd[1]) / max(sp * math.hypot(*sd), 1e-9)
    overlap = max(0.0, -g0)
    res = {"event_time_s": round(te, 5), "instep_at_event": [round(x, 2) for x in p0], "target_centre": c, "contact_distance_px": round(g0, 2),
           "overlap_px": round(overlap, 2), "closest_approach_time_s": round(best[1], 5), "timing_error_s": round(best[1] - te, 5),
           "instep_speed_px_s": round(sp, 1), "direction_cos": round(cosd, 3), "suggested_direction": sd,
           "checks": {"touch": abs(g0) <= TOL_CONTACT, "overlap": overlap <= MAX_OVERLAP, "timing": abs(best[1] - te) <= 1 / 30 + 1e-9,
                      "direction": cosd >= 0.7 and sp >= 300.0}}
    res["status"] = "PASS" if all(res["checks"].values()) else "FAIL"
    return res


def negatives(clip: dict, target: dict, rig) -> dict:
    out = {}
    t2 = dict(target, centre=[target["centre"][0] + 80.0, target["centre"][1]])
    out["target_moved_80px"] = validate(clip, t2, rig)
    out["event_moved_+0.1s"] = validate(clip, target, rig, event_shift=0.1)
    frozen = copy.deepcopy(clip)
    te = clip["metadata"]["ball_contact"]["time_seconds"]
    ph = next((p for p in clip["metadata"]["phases"] if p["name"] == "backswing"), None)
    tf = ph["from"] if ph else max(te - 0.08, 0.0)
    fc = G.FastClip(clip)
    rot_f, _ = fc.at(tf, wrap=False)
    for b in ("thigh_near", "shin_near", "foot_near"):
        frozen["tracks"][b]["rotation_delta_degrees"] = [{"time_seconds": k["time_seconds"],
                                                          "value": rot_f[b] if tf <= k["time_seconds"] else k["value"],
                                                          "interpolation": "linear"} for k in clip["tracks"][b]["rotation_delta_degrees"]]
    out["kick_leg_frozen_event_still_fires"] = validate(frozen, target, rig)
    d = target["centre"]
    p = out["target_moved_80px"]["instep_at_event"]
    v = [d[0] - p[0], d[1] - p[1]]
    n = math.hypot(*v) or 1.0
    t4 = dict(target, centre=[d[0] - 30.0 * v[0] / n, d[1] - 30.0 * v[1] / n])
    out["target_30px_into_foot"] = validate(clip, t4, rig)
    for k, v_ in out.items():
        v_["expected"] = "FAIL"
        v_["detected"] = v_["status"] == "FAIL"
    return out


def ball_fit_key(spec: dict, rig=None, root_override=None) -> tuple:
    """authoring (spec 08.2 s33.2 / s34.3: 'the motion spec may be adjusted so the foot meets the ball'): a kicking-leg key at the ball
    time whose instep touches the INDEPENDENT target on its back surface along the kick direction. Upper body, root and the foot's global
    angle stay as authored; thigh / shin come from the analytic two-bone IK. Returns (key, report)."""
    import motion as M
    rig = rig or A.Rig()
    tgt = target_for(spec, rig)
    d = float(spec["duration_seconds"])
    tb = float(spec["ball"]["t"]) * d
    raw = M.authored_clip_v2(spec, rig)
    rot, pos = M._eval(raw, tb)
    if root_override is not None:       # final (solved) visual root at the ball time: the foot-lock solver moves the root
        pos = dict(pos, root=tuple(root_override))
    sd = spec["ball"].get("suggested_direction", [1.0, 0.0])
    n = math.hypot(*sd) or 1.0
    # contact point = back surface of the ball at the height the instep has with the boot flat on the ground (rest): a flat boot
    # cannot bring the instep lower without the sole going through the ground (the solver would then lift the foot off the ball)
    y_i = max(socket_at(rig, {}, {}, spec["ball"].get("socket", "instep_near"))[1], tgt["centre"][1] - 0.8 * R_BALL)
    dy = y_i - tgt["centre"][1]
    cp = (tgt["centre"][0] - math.sqrt(max(R_BALL * R_BALL - dy * dy, 0.0)), y_i)
    sock = BALL["sockets"][spec["ball"].get("socket", "instep_near")]
    rot0 = dict(rot)
    glob0 = sum(float(rot0.get(a_, 0.0)) for a_ in A.ancestors(rig, "foot_near")) + float(rot0.get("foot_near", 0.0))

    def solve(glob):
        rr = dict(rot0)
        for _ in range(6):                  # instep target -> ankle target (foot global angle fixed), then two-bone IK
            g = rig.globals(rr, pos)
            p_s = A.apply(g[sock["bone"]], sock["local"])
            ank = rig.joint_positions(rr, pos)[sock["bone"]]["start"]
            want = (ank[0] + cp[0] - p_s[0], ank[1] + cp[1] - p_s[1])
            r = A.solve_two_bone(rig, "leg_near", want, rr, pos, "natural", True)
            rr.update(r["rotation_delta_degrees"])
            lo, hi = rig.limits["foot_near"]["soft_deg"]
            rr["foot_near"] = min(max(glob - sum(float(rr.get(a_, 0.0)) for a_ in A.ancestors(rig, "foot_near")), lo), hi)
        p_s = socket_at(rig, rr, pos, spec["ball"].get("socket", "instep_near"))
        pen = C.foot_points(rig, rr, pos)["near"]["penetration_px"]
        return rr, math.dist(p_s, cp), pen
    # the boot must stay above the ground at contact (contact_v2 would otherwise lift the free foot and move the instep off the ball):
    # search the foot's global angle around the authored one, keep the closest angle with residual <= 0.5 px and no penetration
    best = None
    pel_used = 0.0
    pel0 = rig.raw_to_anat("pelvis", float(rot0.get("pelvis", 0.0)))
    for dpel in (0.0, -2.0, -4.0, -6.0, -8.0, -10.0):     # a forward pelvis lean rotates the hip back; reduce it only if the leg can't reach
        rot0["pelvis"] = rig.anat_to_raw("pelvis", pel0 + dpel)
        glob0 = sum(float(rot0.get(a_, 0.0)) for a_ in A.ancestors(rig, "foot_near")) + float(rot0.get("foot_near", 0.0))
        for k in range(0, 31):
            for sg in ((0,) if k == 0 else (1, -1)):
                rr, res_, pen_ = solve(glob0 + sg * 2.0 * k)
                if res_ <= 0.5 and pen_ <= 0.0:
                    best = rr
                    break
            if best is not None:
                break
        if best is not None:
            pel_used = dpel
            break
    if best is None:
        rot0["pelvis"] = rig.anat_to_raw("pelvis", pel0)
    rot = best if best is not None else solve(sum(float(rot0.get(a_, 0.0)) for a_ in A.ancestors(rig, "foot_near")) + float(rot0.get("foot_near", 0.0)))[0]
    p_s = socket_at(rig, rot, pos, spec["ball"].get("socket", "instep_near"))
    key = {"t": spec["ball"]["t"], "pose": {b: round(rig.raw_to_anat(b, rot[b]), 3) for b in ("thigh_near", "shin_near", "foot_near")}, "ball_fit": True}
    if pel_used:
        key["pose"]["pelvis"] = round(pel0 + pel_used, 3)
    return key, {"pelvis_lean_change_deg": pel_used, "reached": best is not None, "root_used": [round(x, 3) for x in pos.get("root", (0.0, 0.0))], "target": tgt, "contact_point": [round(cp[0], 2), round(cp[1], 2)], "instep_after_fit": [round(p_s[0], 2), round(p_s[1], 2)],
                 "residual_px": round(math.dist(p_s, cp), 3), "key": key}
