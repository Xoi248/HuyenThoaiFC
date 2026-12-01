#!/usr/bin/env python3
"""Module 08 - motion specifications of the Football Animation Library V1 (30 clips), written as deterministic code.
All angles are ANATOMICAL degrees (positive = the joint's positive_anatomical_motion in skeleton_definition.joint_limits:
pelvis/spine/chest/neck/head forward, shoulder shrug up, upper arm raise forward, elbow flexion, wrist up, hip flexion
(knee forward), knee flexion, ankle dorsiflexion). Every pose stays inside the PRODUCTION (soft) range - the specs never use
the stress range. "root" in a pose = rotation of the whole visual body about the Character Origin (deg, + = clockwise on screen,
i.e. the head moves toward +X / the facing direction). Root offsets [x, y] are visual only (+y down) inside the rig policy
x [-40, 40], y [-140, 80]. Times are normalized (0..1).

  python3 football_specs.py   -> assets/animations/football/motion_specifications.json"""
from __future__ import annotations

import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "assets/animations/football/motion_specifications.json"
LEGB = ("thigh", "shin", "foot")


def side_pose(side: str, thigh=None, shin=None, foot=None) -> dict:
    p = {}
    for b, v in zip(LEGB, (thigh, shin, foot)):
        if v is not None:
            p[f"{b}_{side}"] = v
    return p


def other(side: str) -> str:
    return "far" if side == "near" else "near"


# ----------------------------------------------------------------------------------------------------------- locomotion
def gait(motion_id, duration, *, tf, tb, shin_contact, shin_stance, shin_toeoff, shin_heel, shin_drive, drive_thigh, contact,
         spine, chest, pelvis, head, arm_amp, arm_bias, forearm, forearm_amp, bounce_down, bounce_up, shoulder=0.0, double_support=False, crouch=0.0,
         speed="auto", category="locomotion", display=None, priority="P0", extra_events=None, ball=None, hand_extra=None, dribble=None, swing_peak=None):
    """bipedal cycle: near foot strikes at 0.0, far foot at 0.5. Stance (PLANTED, locked by the solver) lasts `contact` of the cycle."""
    keys = []
    def leg(side, off):
        pts = [(0.0, tf, shin_contact, 8.0), (contact * 0.45, (tf + tb) * 0.45, shin_stance, None), (contact, tb, shin_toeoff, -12.0),
               (contact + (0.5 - contact) * 0.55 + 0.1 if swing_peak is None else swing_peak, tb * 0.35, shin_heel, -18.0), (0.78, drive_thigh, shin_drive, -4.0), (0.93, tf * 0.98, shin_contact + 10, 6.0)]
        for t, th, sh, ft in pts:
            keys.append({"t": round((t + off) % 1.0, 4), "pose": side_pose(side, th, sh, ft)})
    leg("near", 0.0)
    leg("far", 0.5)
    # arms: each arm swings opposite to the leg of its own side (near arm back when the near leg is forward)
    for i in range(8):
        t = i / 8
        s = math.cos(2 * math.pi * t)          # +1 at near strike (near leg forward)
        keys.append({"t": t, "pose": {"upper_arm_near": round(arm_bias - arm_amp * s, 3), "upper_arm_far": round(arm_bias + arm_amp * s, 3),
                                       "forearm_near": round(forearm + forearm_amp * max(0.0, s), 3), "forearm_far": round(forearm + forearm_amp * max(0.0, -s), 3),
                                       "shoulder_near": round(shoulder - 2.0 * s, 3), "shoulder_far": round(shoulder + 2.0 * s, 3)}})
    # trunk + root bounce (period 0.5): lowest in mid stance, highest in flight / mid swing
    for i in range(9):
        t = i / 8
        ph = (t % 0.5) / 0.5
        dip = math.cos(2 * math.pi * (ph - contact))        # +1 at mid stance (approx.)
        y = crouch + bounce_down * max(0.0, dip) - bounce_up * max(0.0, -dip)
        twist = math.cos(2 * math.pi * t)
        keys.append({"t": t, "root": [0.0, round(y, 3)],
                     "pose": {"pelvis": round(pelvis + 1.5 * dip, 3), "spine": round(spine + 1.0 * dip, 3), "chest": round(chest - 1.5 * twist * 0.5, 3),
                              "neck": round(-0.4 * (spine + chest) * 0.5, 3), "head": round(head - 0.8 * dip, 3)}})
    # the loop seam is placed in mid swing (near strike at 0.25), never on a foot strike: a strike is a real velocity change
    OFF = 0.25
    for k in keys:
        k["t"] = round((k["t"] + OFF) % 1.0, 4)
    contacts = [{"side": "near", "from": OFF, "to": round((OFF + contact) % 1.0, 4), "type": "PLANTED"},
                {"side": "far", "from": round((OFF + 0.5) % 1.0, 4), "to": round((OFF + 0.5 + contact) % 1.0, 4), "type": "PLANTED"}]
    extra_events = [dict(e, t=round((e["t"] + OFF) % 1.0, 4)) for e in (extra_events or [])]
    if ball:
        ball = dict(ball, t=round((ball["t"] + OFF) % 1.0, 4))
    spec = {"motion_id": motion_id, "display_name": display or motion_id.replace("_", " "), "motion_type": "locomotion_cycle", "category": category,
            "priority": priority, "duration_seconds": duration, "loop": True, "fps": 30, "interpolation": "smooth", "keys": keys,
            "contacts": contacts, "virtual_speed_px_s": speed,
            "phases": [{"name": "cycle_first_half", "from": 0.0, "to": 0.5}, {"name": "cycle_second_half", "from": 0.5, "to": 1.0}],
            "interrupt": {"cycle_first_half": "interruptible", "cycle_second_half": "interruptible"},
            "events": [{"id": "animation_peak", "t": round(OFF + contact * 0.45, 4), "payload": {"note": "near mid-stance"}}] + extra_events,
            "transition_profile": "locomotion", "solver": {"lock_fps": 240, "ramp_s": min(0.06, duration * 0.08), "lift_margin_px": 1.5}}
    if ball:
        spec["ball"] = ball
    return spec


# ----------------------------------------------------------------------------------------------------------- kicks
def kick(motion_id, duration, category, *, kicking="near", plant_t, back_t, contact_t, follow_t, recover_t, back, contact, follow,
         anticip, lean_back, lean_contact, lean_follow, arm_balance, root_contact=(0.0, 0.0), socket=None, contact_type="pass",
         direction=(1.0, 0.0), event_id="ball_contact", priority="P0", display=None, extra_events=None, approach_step=True, arcs=None,
         interrupt=None, settle=None):
    """shared kick structure: approach -> plant support foot -> backswing -> acceleration -> contact -> follow-through -> recovery.
    back / contact / follow = (thigh, shin, foot) of the kicking leg; lean_* = (pelvis, spine, chest)."""
    sup = other(kicking)
    k = kicking
    keys = [
        {"t": 0.0, "pose": {**side_pose(k, 4, 8, 0), **side_pose(sup, 2, 6, 0), "pelvis": 2, "spine": 3, "chest": 2, "neck": 0, "head": 0,
                            f"upper_arm_{k}": -4, f"upper_arm_{sup}": 4, f"forearm_{k}": 18, f"forearm_{sup}": 18, "shoulder_near": 0, "shoulder_far": 0},
         "root": [0.0, 0.0]},
        {"t": anticip[0], "pose": {**side_pose(sup, *anticip[1]), **side_pose(k, *anticip[2]), "pelvis": anticip[3][0], "spine": anticip[3][1], "chest": anticip[3][2],
                                   f"upper_arm_{k}": arm_balance[0][0], f"upper_arm_{sup}": arm_balance[0][1], f"forearm_{k}": 30, f"forearm_{sup}": 35},
         "root": [0.0, 2.0]},
        {"t": plant_t, "pose": {**side_pose(sup, 6, 22, 0), "pelvis": lean_back[0] * 0.5, "spine": lean_back[1] * 0.5, "chest": lean_back[2] * 0.5}, "root": [2.0, 6.0]},
        {"t": back_t, "pose": {**side_pose(k, *back), **side_pose(sup, 2, 26, 0), "pelvis": lean_back[0], "spine": lean_back[1], "chest": lean_back[2],
                               "neck": 3, "head": 4, f"upper_arm_{k}": arm_balance[1][0], f"upper_arm_{sup}": arm_balance[1][1],
                               f"forearm_{k}": 35, f"forearm_{sup}": 55, f"shoulder_{sup}": 6}, "root": [4.0, 8.0]},
        {"t": contact_t, "pose": {**side_pose(k, *contact), **side_pose(sup, -4, 18, 0), "pelvis": lean_contact[0], "spine": lean_contact[1], "chest": lean_contact[2],
                                  "neck": 5, "head": 8, f"upper_arm_{k}": arm_balance[2][0], f"upper_arm_{sup}": arm_balance[2][1],
                                  f"forearm_{k}": 40, f"forearm_{sup}": 40, f"shoulder_{sup}": 2}, "root": [root_contact[0], root_contact[1]], "interp": "linear"},
        {"t": follow_t, "pose": {**side_pose(k, *follow), **side_pose(sup, -8, 20, 0), "pelvis": lean_follow[0], "spine": lean_follow[1], "chest": lean_follow[2],
                                 "neck": 3, "head": 5, f"upper_arm_{k}": arm_balance[3][0], f"upper_arm_{sup}": arm_balance[3][1],
                                 f"forearm_{k}": 45, f"forearm_{sup}": 30}, "root": [root_contact[0] * 0.6, root_contact[1] - 2.0]},
        {"t": recover_t, "pose": {**side_pose(k, 10, 30, 0), **side_pose(sup, 2, 12, 0), "pelvis": 3, "spine": 4, "chest": 2, "neck": 0, "head": 2,
                                  f"upper_arm_{k}": 0, f"upper_arm_{sup}": 6, f"forearm_{k}": 25, f"forearm_{sup}": 25, f"shoulder_{sup}": 0}, "root": [1.0, 2.0]},
        {"t": 1.0, "pose": {**side_pose(k, 4, 8, 0), **side_pose(sup, 2, 6, 0), "pelvis": 2, "spine": 3, "chest": 2, "neck": 0, "head": 0,
                            f"upper_arm_{k}": -4, f"upper_arm_{sup}": 4, f"forearm_{k}": 18, f"forearm_{sup}": 18}, "root": [0.0, 0.0]},
    ]
    if approach_step:       # the support foot steps forward: lift (knee flexion) between its release and the plant
        t_rel = max(0.04, anticip[0] * 0.5)
        keys.append({"t": round((t_rel + plant_t) * 0.5, 4), "pose": side_pose(sup, max(12, anticip[1][0]), max(55, anticip[1][1]), 4)})
        keys = [kk for kk in keys if not (abs(kk["t"] - anticip[0]) < 1e-9)] + [
            {"t": anticip[0], "pose": {**side_pose(k, *anticip[2]), "pelvis": anticip[3][0], "spine": anticip[3][1], "chest": anticip[3][2],
                                       f"upper_arm_{k}": arm_balance[0][0], f"upper_arm_{sup}": arm_balance[0][1], f"forearm_{k}": 30, f"forearm_{sup}": 35},
             "root": [0.0, 2.0]}]
    if settle:
        keys.append({"t": settle[0], "pose": {**side_pose(k, *settle[1])}})
    contacts = [{"side": sup, "from": 0.0, "to": 1.0, "type": "PLANTED", "anchor": "rest"},
                {"side": k, "from": 0.0, "to": round(max(0.04, anticip[0] * 0.6), 4), "type": "PLANTED", "anchor": "rest"},
                {"side": k, "from": recover_t, "to": 1.0, "type": "PLANTED"}]
    if approach_step:
        contacts[0] = {"side": sup, "from": round(plant_t, 4), "to": 1.0, "type": "PLANTED"}
        contacts.append({"side": sup, "from": 0.0, "to": round(max(0.04, anticip[0] * 0.5), 4), "type": "PLANTED", "anchor": "rest"})
    phases = [{"name": "anticipation", "from": 0.0, "to": plant_t}, {"name": "plant", "from": plant_t, "to": back_t},
              {"name": "backswing", "from": back_t, "to": round(back_t + (contact_t - back_t) * 0.5, 4)},
              {"name": "acceleration", "from": round(back_t + (contact_t - back_t) * 0.5, 4), "to": contact_t},
              {"name": "contact", "from": contact_t, "to": round(contact_t + 0.02, 4)},
              {"name": "follow_through", "from": round(contact_t + 0.02, 4), "to": recover_t}, {"name": "recovery", "from": recover_t, "to": 1.0}]
    ev = [{"id": event_id, "t": contact_t, "bone": f"foot_{k}", "socket": socket or f"instep_{k}",
           "payload": {"contact_type": contact_type, "contact_side": k, "suggested_direction": list(direction), **({"presentation_arc": arcs} if arcs else {})}},
          {"id": "animation_peak", "t": back_t, "payload": {"note": "top of the backswing"}},
          {"id": "recovery_start", "t": recover_t}] + (extra_events or [])
    return {"motion_id": motion_id, "display_name": display or motion_id.replace("_", " "), "motion_type": "kick", "category": category, "priority": priority,
            "duration_seconds": duration, "loop": False, "fps": 30, "interpolation": "smooth", "keys": keys, "contacts": contacts, "phases": phases,
            "events": ev, "kicking_leg": k, "support_leg": sup,
            "ball": {"t": contact_t, "socket": socket or f"instep_{k}", "contact_type": contact_type, "suggested_direction": list(direction)},
            "interrupt": interrupt or {"anticipation": "on_force", "plant": "on_force", "backswing": "after_contact", "acceleration": "after_contact",
                                        "contact": "after_contact", "follow_through": "interruptible", "recovery": "interruptible"},
            "transition_profile": "action", "solver": {"lock_fps": 120, "ramp_s": 0.04, "root_x_comp": True}}


def action(motion_id, duration, category, keys, contacts, phases, events, *, priority="P1", display=None, ball=None, interrupt=None,
           transition="action", loop=False, solver=None, motion_type="action"):
    s = {"motion_id": motion_id, "display_name": display or motion_id.replace("_", " "), "motion_type": motion_type, "category": category,
         "priority": priority, "duration_seconds": duration, "loop": loop, "fps": 30, "interpolation": "smooth", "keys": keys, "contacts": contacts,
         "phases": phases, "events": events, "transition_profile": transition, "solver": solver or {"lock_fps": 120, "ramp_s": 0.04}}
    if ball:
        s["ball"] = ball
    s["interrupt"] = interrupt or {p["name"]: ("interruptible" if p["name"] in ("recovery", "follow_through", "idle") else "on_force") for p in phases}
    return s


STAND = {"thigh_near": 0, "shin_near": 0, "foot_near": 0, "thigh_far": 0, "shin_far": 0, "foot_far": 0}


def both_planted(a=0.0, b=1.0):
    return [{"side": "near", "from": a, "to": b, "type": "PLANTED", "anchor": "rest"}, {"side": "far", "from": a, "to": b, "type": "PLANTED", "anchor": "rest"}]


def specs() -> list:
    S = []
    # ================================================================ P0 locomotion
    S.append(action("idle", 2.0, "locomotion", [
        {"t": t, "root": [0.0, round(1.5 * math.sin(2 * math.pi * t) ** 2, 3)],
         "pose": {"chest": round(-1.2 + 1.6 * math.sin(2 * math.pi * t), 3), "spine": round(1.0 + 0.8 * math.sin(2 * math.pi * t + 0.6), 3), "pelvis": 0.5,
                  "neck": round(-0.6 * math.sin(2 * math.pi * t), 3), "head": round(1.5 * math.sin(2 * math.pi * t + 1.2), 3),
                  "shoulder_near": round(1.2 * math.sin(2 * math.pi * t), 3), "shoulder_far": round(1.2 * math.sin(2 * math.pi * t), 3),
                  "upper_arm_near": round(-2 + 1.5 * math.sin(2 * math.pi * t + 0.4), 3), "upper_arm_far": round(2 + 1.5 * math.sin(2 * math.pi * t + 0.4), 3),
                  "forearm_near": round(12 + 2 * math.sin(2 * math.pi * t), 3), "forearm_far": round(14 + 2 * math.sin(2 * math.pi * t), 3),
                  **STAND, "shin_near": 3, "shin_far": 3}} for t in (0.0, 0.25, 0.5, 0.75)],
        both_planted(), [{"name": "idle", "from": 0.0, "to": 1.0}], [{"id": "animation_peak", "t": 0.25, "payload": {"note": "inhale peak"}}],
        priority="P0", loop=True, transition="idle", motion_type="idle_cycle", interrupt={"idle": "interruptible"}))
    S.append(gait("walk", 1.0, tf=15, tb=-14, shin_contact=4, shin_stance=10, shin_toeoff=12, shin_heel=48, shin_drive=40, drive_thigh=17, contact=0.6,
                  spine=2, chest=0, pelvis=1, head=0, arm_amp=12, arm_bias=0, forearm=18, forearm_amp=10, bounce_down=1.0, bounce_up=3.0, double_support=True, crouch=10))
    S.append(gait("run", 0.7, tf=16, tb=-24, shin_contact=14, shin_stance=34, shin_toeoff=22, shin_heel=92, shin_drive=72, drive_thigh=27, contact=0.32,
                  spine=7, chest=4, pelvis=5, head=-4, arm_amp=22, arm_bias=2, forearm=72, forearm_amp=12, bounce_down=6.0, bounce_up=10.0, crouch=34))
    S.append(gait("sprint", 0.52, tf=19, tb=-26, shin_contact=18, shin_stance=40, shin_toeoff=20, shin_heel=100, shin_drive=88, drive_thigh=30, contact=0.26,
                  spine=13, chest=8, pelvis=9, head=-10, arm_amp=26, arm_bias=3, forearm=86, forearm_amp=4, bounce_down=7.0, bounce_up=16.0, shoulder=2, crouch=44))
    S.append(action("run_start", 0.34, "locomotion", [
        {"t": 0.0, "pose": {**STAND, "shin_near": 3, "shin_far": 3, "spine": 1, "chest": 0, "pelvis": 0, "upper_arm_near": -2, "upper_arm_far": 2, "forearm_near": 12, "forearm_far": 14}, "root": [0, 0]},
        {"t": 0.3, "pose": {**side_pose("near", 8, 30, 0), **side_pose("far", 6, 28, 0), "spine": 10, "chest": 6, "pelvis": 8, "head": -6,
                            "upper_arm_near": 14, "upper_arm_far": -16, "forearm_near": 60, "forearm_far": 50}, "root": [0, 10]},
        {"t": 0.62, "pose": {**side_pose("near", -20, 18, -12), **side_pose("far", 24, 60, 0), "spine": 10, "chest": 6, "pelvis": 7, "head": -6,
                             "upper_arm_near": 22, "upper_arm_far": -22, "forearm_near": 74, "forearm_far": 72}, "root": [0, 4]},
        {"t": 1.0, "pose": {**side_pose("near", -24, 22, -12), **side_pose("far", 27, 72, -4), "spine": 7, "chest": 4, "pelvis": 5, "head": -4,
                            "upper_arm_near": 24, "upper_arm_far": -20, "forearm_near": 72, "forearm_far": 84}, "root": [0, -6]}],
        [{"side": "near", "from": 0.0, "to": 0.9, "type": "PLANTED", "anchor": "rest"}, {"side": "far", "from": 0.0, "to": 0.35, "type": "PLANTED", "anchor": "rest"}],
        [{"name": "anticipation", "from": 0.0, "to": 0.3}, {"name": "push_off", "from": 0.3, "to": 0.9}, {"name": "to_locomotion", "from": 0.9, "to": 1.0}],
        [{"id": "foot_release_far", "t": 0.36}, {"id": "animation_peak", "t": 0.62}], priority="P0", transition="locomotion_start",
        interrupt={"anticipation": "interruptible", "push_off": "interruptible", "to_locomotion": "interruptible"}))
    S.append(action("run_stop", 0.42, "locomotion", [
        {"t": 0.0, "pose": {**side_pose("near", 16, 14, 8), **side_pose("far", -24, 22, -12), "spine": 7, "chest": 4, "pelvis": 5, "head": -4,
                            "upper_arm_near": -20, "upper_arm_far": 24, "forearm_near": 72, "forearm_far": 84}, "root": [0, 0]},
        {"t": 0.3, "pose": {**side_pose("near", 14, 34, 6), **side_pose("far", 10, 50, -6), "spine": -4, "chest": -3, "pelvis": -4, "head": 4,
                            "upper_arm_near": 10, "upper_arm_far": 14, "forearm_near": 50, "forearm_far": 46}, "root": [0, 10]},
        {"t": 0.6, "pose": {**side_pose("near", 6, 22, 0), **side_pose("far", 4, 18, 0), "spine": -2, "chest": -1, "pelvis": -2, "head": 2,
                            "upper_arm_near": 4, "upper_arm_far": 4, "forearm_near": 30, "forearm_far": 30}, "root": [0, 6]},
        {"t": 1.0, "pose": {**STAND, "shin_near": 3, "shin_far": 3, "spine": 1, "chest": 0, "pelvis": 0, "head": 0,
                            "upper_arm_near": -2, "upper_arm_far": 2, "forearm_near": 12, "forearm_far": 14}, "root": [0, 0]}],
        [{"side": "near", "from": 0.0, "to": 1.0, "type": "PLANTED", "anchor": "rest"}, {"side": "far", "from": 0.45, "to": 1.0, "type": "PLANTED"}],
        [{"name": "braking", "from": 0.0, "to": 0.45}, {"name": "weight_transfer", "from": 0.45, "to": 0.7}, {"name": "recovery", "from": 0.7, "to": 1.0}],
        [{"id": "animation_peak", "t": 0.3, "payload": {"note": "max braking"}}, {"id": "recovery_start", "t": 0.7}], priority="P0", transition="locomotion_stop",
        interrupt={"braking": "interruptible", "weight_transfer": "interruptible", "recovery": "interruptible"}))
    # ================================================================ P0 ball control / passing / shooting
    S.append(gait("dribble_run", 0.74, tf=12, tb=-18, shin_contact=16, shin_stance=34, shin_toeoff=22, shin_heel=70, shin_drive=58, drive_thigh=20, contact=0.36,
                  spine=10, chest=6, pelvis=6, head=6, arm_amp=14, arm_bias=-2, forearm=50, forearm_amp=10, bounce_down=5.0, bounce_up=5.0, crouch=36,
                  category="ball_control", display="dribble run",
                  extra_events=[{"id": "ball_contact", "t": 0.9, "bone": "foot_near", "socket": "instep_near",
                                 "payload": {"contact_type": "dribble_touch", "contact_side": "near", "suggested_direction": [1, 0]}}],
                  ball={"t": 0.9, "socket": "instep_near", "contact_type": "dribble_touch", "suggested_direction": [1, 0], "touch_every_cycle": True}))
    S.append(action("receive_ball", 0.5, "ball_control", [
        {"t": 0.0, "pose": {**STAND, "shin_near": 4, "shin_far": 4, "spine": 3, "chest": 2, "upper_arm_near": -2, "upper_arm_far": 4, "forearm_near": 14, "forearm_far": 14}, "root": [0, 0]},
        {"t": 0.3, "pose": {**side_pose("near", 18, 30, 12), **side_pose("far", 2, 24, 0), "spine": 8, "chest": 6, "pelvis": 4, "head": 10, "neck": 4,
                            "upper_arm_near": -14, "upper_arm_far": 18, "forearm_near": 30, "forearm_far": 34}, "root": [0, 6]},
        {"t": 0.45, "pose": {**side_pose("near", 14, 34, 16), "spine": 9, "head": 12}, "root": [0, 8], "interp": "linear"},
        {"t": 0.62, "pose": {**side_pose("near", 6, 26, 4), **side_pose("far", 4, 28, 0), "spine": 7, "chest": 5, "head": 8,
                             "upper_arm_near": -6, "upper_arm_far": 10, "forearm_near": 24, "forearm_far": 26}, "root": [0, 8]},
        {"t": 1.0, "pose": {**side_pose("near", 4, 10, 0), **side_pose("far", 2, 8, 0), "spine": 4, "chest": 2, "pelvis": 2, "head": 4, "neck": 0,
                            "upper_arm_near": -4, "upper_arm_far": 4, "forearm_near": 18, "forearm_far": 18}, "root": [0, 2]}],
        [{"side": "far", "from": 0.0, "to": 1.0, "type": "PLANTED", "anchor": "rest"}, {"side": "near", "from": 0.0, "to": 0.12, "type": "PLANTED", "anchor": "rest"}, {"side": "near", "from": 0.8, "to": 1.0, "type": "PLANTED"}],
        [{"name": "preparation", "from": 0.0, "to": 0.3}, {"name": "contact", "from": 0.3, "to": 0.45}, {"name": "absorb", "from": 0.45, "to": 0.62}, {"name": "recovery", "from": 0.62, "to": 1.0}],
        [{"id": "ball_contact", "t": 0.45, "bone": "foot_near", "socket": "instep_near", "payload": {"contact_type": "receive", "contact_side": "near", "suggested_direction": [0, 0]}},
         {"id": "recovery_start", "t": 0.62}],
        priority="P0", ball={"t": 0.45, "socket": "instep_near", "contact_type": "receive", "suggested_direction": [0, 0]},
        interrupt={"preparation": "interruptible", "contact": "after_contact", "absorb": "interruptible", "recovery": "interruptible"}))
    S.append(kick("short_pass", 0.55, "passing", plant_t=0.2, back_t=0.36, contact_t=0.5, follow_t=0.64, recover_t=0.8,
                  anticip=(0.12, (8, 12, 0), (2, 14, 0), (3, 4, 2)), back=(-14, 58, -6), contact=(12, 14, -8), follow=(18, 12, -6),
                  lean_back=(0, 1, 0), lean_contact=(5, 6, 3), lean_follow=(4, 5, 3), arm_balance=[(-6, 8), (-10, 16), (-4, 18), (0, 10)],
                  contact_type="pass", direction=(1.0, 0.0), display="short pass"))
    S.append(kick("long_pass", 0.8, "passing", plant_t=0.26, back_t=0.44, contact_t=0.56, follow_t=0.74, recover_t=0.86,
                  anticip=(0.14, (14, 22, 0), (4, 20, 0), (2, 3, 1)), back=(-26, 96, -10), contact=(16, 18, -14), follow=(30, 22, -10),
                  lean_back=(-6, -6, -4), lean_contact=(2, 2, 1), lean_follow=(-4, -4, -2), arm_balance=[(-10, 16), (-24, 28), (-14, 30), (6, 12)],
                  contact_type="long_pass", direction=(0.85, -0.53), arcs={"suggested_apex_px": 260}, display="long pass"))
    S.append(kick("normal_shot", 0.72, "shooting", plant_t=0.24, back_t=0.42, contact_t=0.54, follow_t=0.7, recover_t=0.84,
                  anticip=(0.13, (12, 20, 0), (4, 18, 0), (4, 5, 3)), back=(-28, 100, -14), contact=(14, 14, -16), follow=(28, 14, -12),
                  lean_back=(-2, -3, -2), lean_contact=(8, 9, 5), lean_follow=(6, 8, 4), arm_balance=[(-10, 14), (-22, 28), (-12, 26), (4, 6)],
                  root_contact=(6.0, 4.0), contact_type="shot", direction=(1.0, -0.1), display="normal shot"))
    S.append(kick("power_shot", 0.96, "shooting", plant_t=0.3, back_t=0.5, contact_t=0.6, follow_t=0.78, recover_t=0.88,
                  anticip=(0.16, (18, 34, 0), (8, 30, 0), (6, 8, 5)), back=(-30, 100, -18), contact=(18, 10, -18), follow=(30, 6, -14),
                  lean_back=(-12, -10, -8), lean_contact=(12, 13, 8), lean_follow=(10, 12, 7), arm_balance=[(-16, 22), (-30, 30), (-26, 30), (10, -10)],
                  root_contact=(14.0, 10.0), contact_type="power_shot", direction=(1.0, -0.15), display="power shot"))
    # ================================================================ P0 defending / aerial / reaction / goalkeeper
    S.append(action("standing_tackle", 0.6, "defending", [
        {"t": 0.0, "pose": {**STAND, "shin_near": 8, "shin_far": 8, "spine": 6, "chest": 4, "pelvis": 4, "upper_arm_near": -4, "upper_arm_far": 6, "forearm_near": 30, "forearm_far": 30}, "root": [0, 4]},
        {"t": 0.25, "pose": {**side_pose("near", 4, 42, 0), **side_pose("far", 10, 36, 0), "spine": 12, "chest": 8, "pelvis": 10, "head": -2,
                             "upper_arm_near": 10, "upper_arm_far": -14, "forearm_near": 50, "forearm_far": 40}, "root": [0, 18]},
        {"t": 0.45, "pose": {**side_pose("near", 30, 6, 12), **side_pose("far", -6, 46, 0), "spine": 4, "chest": 2, "pelvis": 2, "head": 4,
                             "upper_arm_near": -20, "upper_arm_far": 24, "forearm_near": 40, "forearm_far": 30}, "root": [8, 22], "interp": "linear"},
        {"t": 0.62, "pose": {**side_pose("near", 26, 10, 10), **side_pose("far", -8, 44, 0), "spine": 3, "head": 4}, "root": [8, 22]},
        {"t": 1.0, "pose": {**side_pose("near", 4, 10, 0), **side_pose("far", 2, 10, 0), "spine": 5, "chest": 3, "pelvis": 3, "head": 0,
                            "upper_arm_near": -2, "upper_arm_far": 4, "forearm_near": 24, "forearm_far": 24}, "root": [0, 2]}],
        [{"side": "far", "from": 0.0, "to": 1.0, "type": "PLANTED", "anchor": "rest"}, {"side": "near", "from": 0.0, "to": 0.18, "type": "PLANTED", "anchor": "rest"}, {"side": "near", "from": 0.88, "to": 1.0, "type": "PLANTED"}],
        [{"name": "approach", "from": 0.0, "to": 0.25}, {"name": "weight_shift", "from": 0.25, "to": 0.38}, {"name": "reach", "from": 0.38, "to": 0.45},
         {"name": "contact", "from": 0.45, "to": 0.62}, {"name": "recovery", "from": 0.62, "to": 1.0}],
        [{"id": "tackle_contact", "t": 0.45, "bone": "foot_near", "socket": "toe_near", "payload": {"contact_type": "tackle", "contact_side": "near"}},
         {"id": "recovery_start", "t": 0.62}], priority="P0", ball={"t": 0.45, "socket": "toe_near", "contact_type": "tackle", "suggested_direction": [0.6, 0.0]}))
    S.append(action("jump", 0.62, "aerial", [
        {"t": 0.0, "pose": {**STAND, "shin_near": 3, "shin_far": 3, "spine": 1, "upper_arm_near": -2, "upper_arm_far": 2, "forearm_near": 12, "forearm_far": 14}, "root": [0, 0]},
        {"t": 0.28, "pose": {**side_pose("near", 20, 56, 10), **side_pose("far", 18, 52, 10), "spine": 14, "chest": 8, "pelvis": 10, "head": -8,
                             "upper_arm_near": -28, "upper_arm_far": -26, "forearm_near": 30, "forearm_far": 30}, "root": [0, 40]},
        {"t": 0.42, "pose": {**side_pose("near", -4, 6, -18), **side_pose("far", -2, 8, -18), "spine": 2, "chest": 0, "pelvis": 0, "head": -2,
                             "upper_arm_near": 30, "upper_arm_far": 28, "forearm_near": 40, "forearm_far": 40}, "root": [0, -40], "interp": "linear"},
        {"t": 0.62, "pose": {**side_pose("near", 8, 24, -8), **side_pose("far", 12, 30, -8), "spine": 0, "head": -4, "upper_arm_near": 30, "upper_arm_far": 30,
                             "forearm_near": 30, "forearm_far": 32}, "root": [0, -120]},
        {"t": 0.8, "pose": {**side_pose("near", 10, 30, -4), **side_pose("far", 12, 32, -4), "spine": 2, "upper_arm_near": 20, "upper_arm_far": 22}, "root": [0, -72]},
        {"t": 1.0, "pose": {**side_pose("near", 6, 18, -6), **side_pose("far", 8, 20, -6), "spine": 4, "chest": 2, "upper_arm_near": 10, "upper_arm_far": 12,
                            "forearm_near": 24, "forearm_far": 26}, "root": [0, -10]}],
        both_planted(0.0, 0.4),
        [{"name": "crouch", "from": 0.0, "to": 0.28}, {"name": "push_off", "from": 0.28, "to": 0.4}, {"name": "airborne", "from": 0.4, "to": 0.62},
         {"name": "apex", "from": 0.62, "to": 0.7}, {"name": "descent", "from": 0.7, "to": 1.0}],
        [{"id": "takeoff", "t": 0.4}, {"id": "animation_peak", "t": 0.62, "payload": {"note": "apex"}}], priority="P0", transition="aerial",
        interrupt={"crouch": "on_force", "push_off": "on_force", "airborne": "on_force", "apex": "on_force", "descent": "on_force"}))
    S.append(action("landing", 0.36, "aerial", [
        {"t": 0.0, "pose": {**side_pose("near", 6, 18, -6), **side_pose("far", 8, 20, -6), "spine": 4, "chest": 2, "upper_arm_near": 10, "upper_arm_far": 12,
                            "forearm_near": 24, "forearm_far": 26}, "root": [0, -10]},
        {"t": 0.16, "pose": {**side_pose("near", 8, 22, 0), **side_pose("far", 10, 24, 0), "spine": 5}, "root": [0, 0], "interp": "linear"},
        {"t": 0.42, "pose": {**side_pose("near", 22, 60, 8), **side_pose("far", 22, 58, 8), "spine": 14, "chest": 8, "pelvis": 14, "head": -8,
                             "upper_arm_near": 18, "upper_arm_far": 16, "forearm_near": 40, "forearm_far": 40}, "root": [0, 44]},
        {"t": 0.7, "pose": {**side_pose("near", 10, 26, 2), **side_pose("far", 10, 26, 2), "spine": 6, "chest": 3, "pelvis": 5, "head": -2,
                            "upper_arm_near": 4, "upper_arm_far": 6, "forearm_near": 24, "forearm_far": 24}, "root": [0, 12]},
        {"t": 1.0, "pose": {**STAND, "shin_near": 3, "shin_far": 3, "spine": 1, "chest": 0, "pelvis": 0, "head": 0, "upper_arm_near": -2, "upper_arm_far": 2,
                            "forearm_near": 12, "forearm_far": 14}, "root": [0, 0]}],
        both_planted(0.16, 1.0),
        [{"name": "descent", "from": 0.0, "to": 0.16}, {"name": "impact", "from": 0.16, "to": 0.42}, {"name": "stabilization", "from": 0.42, "to": 0.7},
         {"name": "recovery", "from": 0.7, "to": 1.0}],
        [{"id": "landing_contact", "t": 0.16}, {"id": "animation_peak", "t": 0.42, "payload": {"note": "max compression"}}, {"id": "recovery_start", "t": 0.7}],
        priority="P0", transition="landing", interrupt={"descent": "on_force", "impact": "on_force", "stabilization": "interruptible", "recovery": "interruptible"}))
    S.append(action("celebration", 1.6, "reaction", [
        {"t": 0.0, "pose": {**STAND, "shin_near": 3, "shin_far": 3, "spine": 1, "upper_arm_near": -2, "upper_arm_far": 2, "forearm_near": 12, "forearm_far": 14}, "root": [0, 0]},
        {"t": 0.14, "pose": {**side_pose("near", 16, 44, 6), **side_pose("far", 14, 40, 6), "spine": 10, "chest": 6, "pelvis": 10, "head": 4,
                             "upper_arm_near": -20, "upper_arm_far": -18, "forearm_near": 70, "forearm_far": 70}, "root": [0, 30]},
        {"t": 0.26, "pose": {**side_pose("near", -2, 10, -14), **side_pose("far", 0, 12, -14), "spine": -8, "chest": -10, "pelvis": -4, "neck": -6, "head": -10,
                             "upper_arm_near": 30, "upper_arm_far": 30, "forearm_near": 10, "forearm_far": 12, "shoulder_near": 12, "shoulder_far": 12}, "root": [0, -60]},
        {"t": 0.4, "pose": {**side_pose("near", 4, 20, -6), **side_pose("far", 6, 22, -6), "spine": -6, "chest": -10, "head": -10,
                            "upper_arm_near": 30, "upper_arm_far": 30, "forearm_near": 14, "forearm_far": 16}, "root": [0, -24]},
        {"t": 0.5, "pose": {**side_pose("near", 6, 20, 0), **side_pose("far", 6, 20, 0), "spine": -4, "chest": -8}, "root": [0, 6]},
        {"t": 0.62, "pose": {**side_pose("near", 2, 8, 0), **side_pose("far", 2, 8, 0), "spine": -6, "chest": -12, "neck": -6, "head": -12,
                             "upper_arm_near": 30, "upper_arm_far": 24, "forearm_near": 80, "forearm_far": 20, "hand_near": 10, "shoulder_near": 10}, "root": [0, 0]},
        {"t": 0.74, "pose": {"upper_arm_near": 26, "forearm_near": 55, "hand_near": -6, "chest": -10}},
        {"t": 0.86, "pose": {"upper_arm_near": 30, "forearm_near": 84, "hand_near": 10, "chest": -12}},
        {"t": 1.0, "pose": {**STAND, "shin_near": 3, "shin_far": 3, "spine": 1, "chest": 0, "pelvis": 0, "neck": 0, "head": 0, "upper_arm_near": -2, "upper_arm_far": 2,
                            "forearm_near": 12, "forearm_far": 14, "hand_near": 0, "shoulder_near": 0, "shoulder_far": 0}, "root": [0, 0]}],
        both_planted(0.0, 0.2) + both_planted(0.48, 1.0),
        [{"name": "anticipation", "from": 0.0, "to": 0.14}, {"name": "jump", "from": 0.14, "to": 0.48}, {"name": "fist_pump", "from": 0.48, "to": 0.9},
         {"name": "recovery", "from": 0.9, "to": 1.0}],
        [{"id": "takeoff", "t": 0.2}, {"id": "animation_peak", "t": 0.3, "payload": {"note": "arms up"}}, {"id": "landing_contact", "t": 0.48}, {"id": "recovery_start", "t": 0.9}],
        priority="P0", transition="reaction"))
    S.append(action("gk_ready", 1.4, "goalkeeper", [
        {"t": t, "root": [round(3.0 * math.sin(2 * math.pi * t), 3), round(24 + 2.0 * math.cos(4 * math.pi * t), 3)],
         "pose": {**side_pose("near", 16, 40, 8), **side_pose("far", 16, 40, 8), "pelvis": 12, "spine": 10, "chest": 6, "neck": -4, "head": -8,
                  "upper_arm_near": round(14 + 2 * math.sin(2 * math.pi * t), 3), "upper_arm_far": round(18 - 2 * math.sin(2 * math.pi * t), 3),
                  "forearm_near": 46, "forearm_far": 50, "hand_near": 8, "hand_far": 8, "shoulder_near": 4, "shoulder_far": 4}} for t in (0.0, 0.25, 0.5, 0.75)],
        both_planted(), [{"name": "ready", "from": 0.0, "to": 1.0}], [{"id": "animation_peak", "t": 0.25, "payload": {"note": "weight on near foot"}}],
        priority="P0", loop=True, transition="goalkeeper", motion_type="idle_cycle", interrupt={"ready": "interruptible"}))
    S.append(action("gk_catch", 0.6, "goalkeeper", [
        {"t": 0.0, "pose": {**side_pose("near", 16, 40, 8), **side_pose("far", 16, 40, 8), "pelvis": 12, "spine": 10, "chest": 6, "neck": -4, "head": -8,
                            "upper_arm_near": 14, "upper_arm_far": 18, "forearm_near": 46, "forearm_far": 50, "hand_near": 8, "hand_far": 8}, "root": [0, 24]},
        {"t": 0.3, "pose": {**side_pose("near", 8, 26, 4), **side_pose("far", 10, 28, 4), "pelvis": 4, "spine": 2, "chest": -2, "head": -6,
                            "upper_arm_near": 30, "upper_arm_far": 30, "forearm_near": 12, "forearm_far": 14, "hand_near": 14, "hand_far": 14, "shoulder_near": 8, "shoulder_far": 8}, "root": [0, 10]},
        {"t": 0.42, "pose": {"upper_arm_near": 28, "upper_arm_far": 28, "forearm_near": 30, "forearm_far": 32, "chest": 0, "spine": 4}, "root": [0, 12], "interp": "linear"},
        {"t": 0.62, "pose": {**side_pose("near", 12, 34, 6), **side_pose("far", 12, 34, 6), "pelvis": 8, "spine": 10, "chest": 8, "head": 4,
                             "upper_arm_near": 6, "upper_arm_far": 10, "forearm_near": 88, "forearm_far": 86, "hand_near": 10, "hand_far": 10}, "root": [0, 18]},
        {"t": 1.0, "pose": {**side_pose("near", 6, 16, 2), **side_pose("far", 6, 16, 2), "pelvis": 4, "spine": 6, "chest": 4, "head": 2, "neck": 0,
                            "upper_arm_near": 4, "upper_arm_far": 8, "forearm_near": 80, "forearm_far": 78, "hand_near": 4, "hand_far": 4, "shoulder_near": 0, "shoulder_far": 0}, "root": [0, 6]}],
        both_planted(),
        [{"name": "anticipation", "from": 0.0, "to": 0.3}, {"name": "reach", "from": 0.3, "to": 0.42}, {"name": "contact", "from": 0.42, "to": 0.48},
         {"name": "absorb", "from": 0.48, "to": 0.62}, {"name": "stabilization", "from": 0.62, "to": 1.0}],
        [{"id": "catch_contact", "t": 0.42, "bone": "hand_near", "socket": "hand_near", "payload": {"contact_type": "catch"}}, {"id": "recovery_start", "t": 0.62}],
        priority="P0", ball={"t": 0.42, "socket": "hand_near", "contact_type": "catch", "suggested_direction": [0, 0]}))
    # ================================================================ P1
    S += p1_specs()
    return S


def p1_specs() -> list:
    S = []
    S.append(gait("dribble_walk", 1.0, tf=11, tb=-12, shin_contact=6, shin_stance=14, shin_toeoff=12, shin_heel=40, shin_drive=36, drive_thigh=14, contact=0.6,
                  spine=7, chest=4, pelvis=3, head=8, arm_amp=8, arm_bias=-2, forearm=26, forearm_amp=8, bounce_down=1.5, bounce_up=2.0, double_support=True, crouch=14,
                  category="ball_control", display="dribble walk", priority="P1",
                  extra_events=[{"id": "ball_contact", "t": 0.92, "bone": "foot_near", "socket": "instep_near",
                                 "payload": {"contact_type": "dribble_touch", "contact_side": "near", "suggested_direction": [1, 0]}}],
                  ball={"t": 0.92, "socket": "instep_near", "contact_type": "dribble_touch", "suggested_direction": [1, 0], "touch_every_cycle": True}))
    S.append(action("trap_ball", 0.5, "ball_control", [
        {"t": 0.0, "pose": {**STAND, "shin_near": 4, "shin_far": 4, "spine": 3, "chest": 2, "upper_arm_near": -2, "upper_arm_far": 4, "forearm_near": 14, "forearm_far": 14}, "root": [0, 0]},
        {"t": 0.32, "pose": {**side_pose("near", 26, 44, 18), **side_pose("far", 0, 22, 0), "spine": 2, "chest": 0, "pelvis": -2, "head": 12, "neck": 6,
                             "upper_arm_near": -20, "upper_arm_far": 26, "forearm_near": 26, "forearm_far": 20, "shoulder_far": 8}, "root": [-2, 4]},
        {"t": 0.46, "pose": {**side_pose("near", 22, 56, 20), "head": 14}, "root": [-2, 6], "interp": "linear"},
        {"t": 0.66, "pose": {**side_pose("near", 12, 30, 6), **side_pose("far", 4, 24, 0), "spine": 5, "chest": 3, "head": 8,
                             "upper_arm_near": -6, "upper_arm_far": 10, "forearm_near": 22, "forearm_far": 22, "shoulder_far": 0}, "root": [0, 6]},
        {"t": 1.0, "pose": {**side_pose("near", 4, 10, 0), **side_pose("far", 2, 8, 0), "spine": 4, "chest": 2, "pelvis": 2, "head": 4, "neck": 0,
                            "upper_arm_near": -4, "upper_arm_far": 4, "forearm_near": 18, "forearm_far": 18}, "root": [0, 2]}],
        [{"side": "far", "from": 0.0, "to": 1.0, "type": "PLANTED", "anchor": "rest"}, {"side": "near", "from": 0.0, "to": 0.1, "type": "PLANTED", "anchor": "rest"}, {"side": "near", "from": 0.82, "to": 1.0, "type": "PLANTED"}],
        [{"name": "preparation", "from": 0.0, "to": 0.32}, {"name": "contact", "from": 0.32, "to": 0.46}, {"name": "control", "from": 0.46, "to": 0.66}, {"name": "recovery", "from": 0.66, "to": 1.0}],
        [{"id": "ball_contact", "t": 0.46, "bone": "foot_near", "socket": "sole_near", "payload": {"contact_type": "trap", "contact_side": "near", "suggested_direction": [0, 0]}},
         {"id": "recovery_start", "t": 0.66}], ball={"t": 0.46, "socket": "sole_near", "contact_type": "trap", "suggested_direction": [0, 0]}))
    S.append(action("turn_with_ball", 0.5, "ball_control", [
        {"t": 0.0, "pose": {**side_pose("near", 8, 20, 0), **side_pose("far", 4, 16, 0), "spine": 7, "chest": 4, "pelvis": 4, "upper_arm_near": -4, "upper_arm_far": 8, "forearm_near": 40, "forearm_far": 40}, "root": [0, 4]},
        {"t": 0.3, "pose": {**side_pose("far", 14, 46, 6), **side_pose("near", 2, 30, 0), "spine": 12, "chest": 10, "pelvis": 10, "head": 10, "neck": 4,
                            "upper_arm_near": 22, "upper_arm_far": -22, "forearm_near": 30, "forearm_far": 60, "root": -6}, "root": [-8, 14]},
        {"t": 0.48, "pose": {**side_pose("near", 20, 40, -10), "spine": 6, "chest": 2, "head": 6, "root": -8}, "root": [-12, 14], "interp": "linear"},
        {"t": 0.7, "pose": {**side_pose("near", 6, 26, 0), **side_pose("far", 10, 30, 0), "spine": 9, "chest": 6, "pelvis": 6, "head": 2,
                            "upper_arm_near": -10, "upper_arm_far": 14, "forearm_near": 50, "forearm_far": 44, "root": -3}, "root": [-6, 8]},
        {"t": 1.0, "pose": {**side_pose("near", 8, 20, 0), **side_pose("far", 4, 16, 0), "spine": 7, "chest": 4, "pelvis": 4, "head": 0, "neck": 0,
                            "upper_arm_near": -4, "upper_arm_far": 8, "forearm_near": 40, "forearm_far": 40, "root": 0}, "root": [0, 4]}],
        [{"side": "far", "from": 0.0, "to": 1.0, "type": "PLANTED", "anchor": "rest"}, {"side": "near", "from": 0.0, "to": 0.12, "type": "PLANTED", "anchor": "rest"}, {"side": "near", "from": 0.84, "to": 1.0, "type": "PLANTED"}],
        [{"name": "weight_shift", "from": 0.0, "to": 0.3}, {"name": "touch", "from": 0.3, "to": 0.48}, {"name": "drive_out", "from": 0.48, "to": 0.7}, {"name": "recovery", "from": 0.7, "to": 1.0}],
        [{"id": "ball_contact", "t": 0.48, "bone": "foot_near", "socket": "sole_near", "payload": {"contact_type": "turn_touch", "contact_side": "near", "suggested_direction": [-1, 0]}},
         {"id": "recovery_start", "t": 0.7}], ball={"t": 0.48, "socket": "sole_near", "contact_type": "turn_touch", "suggested_direction": [-1, 0]},
        solver={"lock_fps": 120, "ramp_s": 0.04, "root_x_comp": True}))
    S.append(kick("through_pass", 0.56, "passing", plant_t=0.18, back_t=0.33, contact_t=0.44, follow_t=0.62, recover_t=0.78, priority="P1",
                  anticip=(0.1, (10, 18, 0), (4, 16, 0), (6, 8, 5)), back=(-18, 70, -10), contact=(20, 8, -18), follow=(28, 6, -16),
                  lean_back=(4, 6, 4), lean_contact=(10, 12, 8), lean_follow=(12, 14, 10), arm_balance=[(-8, 10), (-16, 22), (-18, 6), (-6, 4)],
                  root_contact=(10.0, 6.0), contact_type="through_pass", direction=(1.0, 0.05), display="through pass"))
    S.append(kick("volley", 0.8, "shooting", plant_t=0.22, back_t=0.42, contact_t=0.54, follow_t=0.7, recover_t=0.86, priority="P1",
                  anticip=(0.12, (10, 22, 0), (6, 20, 0), (0, 0, -2)), back=(-6, 100, -10), contact=(30, 6, -18), follow=(30, 4, -14),
                  lean_back=(-14, -12, -10), lean_contact=(-16, -14, -12), lean_follow=(-10, -8, -6), arm_balance=[(-12, 20), (20, 30), (24, 30), (10, 10)],
                  root_contact=(-6.0, 12.0), contact_type="volley", direction=(1.0, -0.2), display="volley",
                  extra_events=[{"id": "animation_peak", "t": 0.54, "payload": {"note": "airborne ball contact at knee height"}}]))
    S.append(action("sliding_tackle", 1.0, "defending", [
        {"t": 0.0, "pose": {**side_pose("near", 14, 20, 6), **side_pose("far", -18, 24, -8), "spine": 8, "chest": 5, "pelvis": 6, "upper_arm_near": -16, "upper_arm_far": 18,
                            "forearm_near": 60, "forearm_far": 64}, "root": [0, 0]},
        {"t": 0.2, "pose": {**side_pose("near", 26, 60, 10), **side_pose("far", -4, 80, -6), "spine": 4, "chest": 0, "pelvis": 2, "head": 4,
                            "upper_arm_near": -24, "upper_arm_far": 20, "forearm_near": 30, "forearm_far": 40, "root": -14}, "root": [-10, 20]},
        {"t": 0.38, "pose": {**side_pose("near", 30, 0, -8), **side_pose("far", -20, 100, 8), "spine": -10, "chest": -14, "pelvis": -12, "neck": 4, "head": 10,
                             "upper_arm_near": -30, "upper_arm_far": 30, "forearm_near": 10, "forearm_far": 20, "hand_near": 16, "root": -26}, "root": [-30, 20], "interp": "linear"},
        {"t": 0.6, "pose": {**side_pose("near", 30, 0, -10), **side_pose("far", -22, 100, 8), "spine": -10, "chest": -14, "pelvis": -12, "head": 10, "root": -26}, "root": [-34, 22]},
        {"t": 0.8, "pose": {**side_pose("near", 26, 40, 0), **side_pose("far", 2, 90, 0), "spine": 6, "chest": 2, "pelvis": 2, "head": 4,
                            "upper_arm_near": -10, "upper_arm_far": 22, "forearm_near": 40, "forearm_far": 40, "hand_near": 0, "root": -12}, "root": [-16, 24]},
        {"t": 1.0, "pose": {**side_pose("near", 10, 30, 0), **side_pose("far", 8, 34, 0), "spine": 8, "chest": 4, "pelvis": 6, "head": 0,
                            "upper_arm_near": -2, "upper_arm_far": 6, "forearm_near": 30, "forearm_far": 30, "root": 0}, "root": [0, 10]}],
        [{"side": "near", "from": 0.0, "to": 0.12, "type": "PLANTED", "anchor": "rest"}, {"side": "far", "from": 0.0, "to": 0.18, "type": "PLANTED", "anchor": "rest"},
         {"side": "far", "from": 0.9, "to": 1.0, "type": "PLANTED"}, {"side": "near", "from": 0.92, "to": 1.0, "type": "PLANTED"},
         {"side": "near", "from": 0.36, "to": 0.62, "type": "SLIDE", "lock": False}],
        [{"name": "approach", "from": 0.0, "to": 0.2}, {"name": "drop", "from": 0.2, "to": 0.38}, {"name": "slide", "from": 0.38, "to": 0.6},
         {"name": "recovery", "from": 0.6, "to": 1.0}],
        [{"id": "tackle_contact", "t": 0.42, "bone": "foot_near", "socket": "sole_near", "payload": {"contact_type": "tackle", "contact_side": "near",
                                                                                                    "ground_profile": "slide (body low, no standing-foot rule)"}},
         {"id": "recovery_start", "t": 0.6}], ball={"t": 0.42, "socket": "sole_near", "contact_type": "tackle", "suggested_direction": [1, 0]},
        solver={"lock_fps": 120, "ramp_s": 0.04, "root_x_comp": True, "slide_ground_profile": True}))
    S.append(action("block", 0.5, "defending", [
        {"t": 0.0, "pose": {**STAND, "shin_near": 8, "shin_far": 8, "spine": 5, "chest": 3, "pelvis": 3, "upper_arm_near": -2, "upper_arm_far": 4, "forearm_near": 24, "forearm_far": 24}, "root": [0, 4]},
        {"t": 0.3, "pose": {**side_pose("near", 14, 40, 6), **side_pose("far", 12, 38, 6), "spine": -6, "chest": -8, "pelvis": 6, "neck": -4, "head": -8,
                            "upper_arm_near": -12, "upper_arm_far": -10, "forearm_near": 88, "forearm_far": 86, "shoulder_near": 10, "shoulder_far": 10}, "root": [-4, 22]},
        {"t": 0.42, "pose": {"spine": -10, "chest": -12, "head": -12}, "root": [-8, 24], "interp": "linear"},
        {"t": 0.6, "pose": {**side_pose("near", 12, 36, 4), **side_pose("far", 10, 34, 4), "spine": -4, "chest": -6, "head": -4}, "root": [-6, 20]},
        {"t": 1.0, "pose": {**side_pose("near", 4, 12, 0), **side_pose("far", 2, 12, 0), "spine": 4, "chest": 2, "pelvis": 2, "neck": 0, "head": 0,
                            "upper_arm_near": -2, "upper_arm_far": 4, "forearm_near": 26, "forearm_far": 26, "shoulder_near": 0, "shoulder_far": 0}, "root": [0, 4]}],
        both_planted(),
        [{"name": "bracing", "from": 0.0, "to": 0.3}, {"name": "contact", "from": 0.3, "to": 0.6}, {"name": "recovery", "from": 0.6, "to": 1.0}],
        [{"id": "block_contact", "t": 0.42, "bone": "chest", "socket": "chest", "payload": {"contact_type": "block"}}, {"id": "recovery_start", "t": 0.6}],
        ball={"t": 0.42, "socket": "chest", "contact_type": "block", "suggested_direction": [-1, 0]}, solver={"lock_fps": 120, "ramp_s": 0.04, "root_x_comp": True}))
    S.append(action("interception", 0.5, "defending", [
        {"t": 0.0, "pose": {**STAND, "shin_near": 6, "shin_far": 6, "spine": 5, "chest": 3, "pelvis": 3, "upper_arm_near": -2, "upper_arm_far": 4, "forearm_near": 30, "forearm_far": 30}, "root": [0, 2]},
        {"t": 0.24, "pose": {**side_pose("near", 6, 30, 0), **side_pose("far", 4, 28, 0), "spine": 10, "chest": 6, "pelvis": 8, "upper_arm_near": 8, "upper_arm_far": -8}, "root": [0, 12]},
        {"t": 0.46, "pose": {**side_pose("near", 30, 30, 20), **side_pose("far", -12, 40, -4), "spine": 12, "chest": 8, "pelvis": 6, "head": 6,
                             "upper_arm_near": -26, "upper_arm_far": 30, "forearm_near": 30, "forearm_far": 20}, "root": [14, 22], "interp": "linear"},
        {"t": 0.62, "pose": {**side_pose("near", 26, 34, 16), "spine": 10}, "root": [14, 22]},
        {"t": 1.0, "pose": {**side_pose("near", 6, 14, 0), **side_pose("far", 4, 14, 0), "spine": 5, "chest": 3, "pelvis": 3, "head": 0,
                            "upper_arm_near": -2, "upper_arm_far": 4, "forearm_near": 30, "forearm_far": 30}, "root": [0, 2]}],
        [{"side": "far", "from": 0.0, "to": 1.0, "type": "PLANTED", "anchor": "rest"}, {"side": "near", "from": 0.0, "to": 0.28, "type": "PLANTED", "anchor": "rest"}, {"side": "near", "from": 0.86, "to": 1.0, "type": "PLANTED"}],
        [{"name": "read", "from": 0.0, "to": 0.24}, {"name": "lunge", "from": 0.24, "to": 0.46}, {"name": "contact", "from": 0.46, "to": 0.62}, {"name": "recovery", "from": 0.62, "to": 1.0}],
        [{"id": "ball_contact", "t": 0.46, "bone": "foot_near", "socket": "instep_near", "payload": {"contact_type": "interception", "contact_side": "near", "suggested_direction": [0.3, 0]}},
         {"id": "recovery_start", "t": 0.62}], ball={"t": 0.46, "socket": "instep_near", "contact_type": "interception", "suggested_direction": [0.3, 0]},
        solver={"lock_fps": 120, "ramp_s": 0.04, "root_x_comp": True}))
    S.append(action("header", 0.72, "aerial", [
        {"t": 0.0, "pose": {**STAND, "shin_near": 3, "shin_far": 3, "spine": 1, "upper_arm_near": -2, "upper_arm_far": 2, "forearm_near": 12, "forearm_far": 14}, "root": [0, 0]},
        {"t": 0.24, "pose": {**side_pose("near", 20, 52, 10), **side_pose("far", 18, 50, 10), "spine": 10, "chest": 6, "pelvis": 8, "head": -6,
                             "upper_arm_near": -26, "upper_arm_far": -24, "forearm_near": 30, "forearm_far": 30}, "root": [0, 36]},
        {"t": 0.36, "pose": {**side_pose("near", -2, 6, -18), **side_pose("far", 0, 8, -18), "spine": -6, "chest": -10, "pelvis": -4, "neck": -8, "head": -12,
                             "upper_arm_near": 26, "upper_arm_far": 24, "forearm_near": 50, "forearm_far": 50, "shoulder_near": 8, "shoulder_far": 8}, "root": [0, -30], "interp": "linear"},
        {"t": 0.52, "pose": {**side_pose("near", 10, 30, -10), **side_pose("far", 12, 34, -10), "spine": -10, "chest": -14, "neck": -10, "head": -14,
                             "upper_arm_near": 12, "upper_arm_far": 18}, "root": [0, -100]},
        {"t": 0.62, "pose": {"spine": 12, "chest": 10, "neck": 8, "head": 14, "upper_arm_near": -10, "upper_arm_far": -6, "forearm_near": 60, "forearm_far": 60}, "root": [4, -104], "interp": "linear"},
        {"t": 0.8, "pose": {**side_pose("near", 10, 30, -4), **side_pose("far", 12, 32, -4), "spine": 8, "chest": 6, "neck": 4, "head": 6}, "root": [4, -50]},
        {"t": 1.0, "pose": {**side_pose("near", 6, 18, -6), **side_pose("far", 8, 20, -6), "spine": 4, "chest": 2, "neck": 0, "head": 0, "upper_arm_near": 10,
                            "upper_arm_far": 12, "forearm_near": 24, "forearm_far": 26, "shoulder_near": 0, "shoulder_far": 0}, "root": [0, -10]}],
        both_planted(0.0, 0.36),
        [{"name": "anticipation", "from": 0.0, "to": 0.24}, {"name": "rise", "from": 0.24, "to": 0.52}, {"name": "contact", "from": 0.52, "to": 0.62},
         {"name": "follow_through", "from": 0.62, "to": 0.8}, {"name": "descent", "from": 0.8, "to": 1.0}],
        [{"id": "takeoff", "t": 0.36}, {"id": "header_contact", "t": 0.62, "bone": "head", "socket": "forehead", "payload": {"contact_type": "header", "suggested_direction": [1, 0.2]}}],
        ball={"t": 0.62, "socket": "forehead", "contact_type": "header", "suggested_direction": [1, 0.2]}, transition="aerial"))
    S.append(action("disappointed", 1.2, "reaction", [
        {"t": 0.0, "pose": {**STAND, "shin_near": 3, "shin_far": 3, "spine": 1, "upper_arm_near": -2, "upper_arm_far": 2, "forearm_near": 12, "forearm_far": 14}, "root": [0, 0]},
        {"t": 0.3, "pose": {"spine": 10, "chest": 12, "neck": 8, "head": 14, "pelvis": 2, "shoulder_near": -12, "shoulder_far": -12, "upper_arm_near": 2, "upper_arm_far": -2,
                            "forearm_near": 4, "forearm_far": 4, "hand_near": -6, "hand_far": -6, "shin_near": 8, "shin_far": 8}, "root": [0, 6]},
        {"t": 0.6, "pose": {"spine": 12, "chest": 14, "neck": 10, "head": 15, "shoulder_near": -14, "shoulder_far": -14}, "root": [0, 8]},
        {"t": 0.82, "pose": {"spine": 8, "chest": 9, "neck": 6, "head": 8, "shoulder_near": -6, "shoulder_far": -6}, "root": [0, 4]},
        {"t": 1.0, "pose": {"spine": 5, "chest": 5, "neck": 3, "head": 4, "pelvis": 1, "shoulder_near": -3, "shoulder_far": -3, "upper_arm_near": -2, "upper_arm_far": 2,
                            "forearm_near": 10, "forearm_far": 10, "hand_near": 0, "hand_far": 0, "shin_near": 4, "shin_far": 4}, "root": [0, 2]}],
        both_planted(),
        [{"name": "react", "from": 0.0, "to": 0.3}, {"name": "slump", "from": 0.3, "to": 0.82}, {"name": "recovery", "from": 0.82, "to": 1.0}],
        [{"id": "animation_peak", "t": 0.6, "payload": {"note": "deepest slump"}}, {"id": "recovery_start", "t": 0.82}], transition="reaction",
        interrupt={"react": "interruptible", "slump": "interruptible", "recovery": "interruptible"}))
    S.append(action("hit_reaction", 0.4, "reaction", [
        {"t": 0.0, "pose": {**STAND, "shin_near": 4, "shin_far": 4, "spine": 3, "chest": 2, "upper_arm_near": -2, "upper_arm_far": 4, "forearm_near": 20, "forearm_far": 20}, "root": [0, 0]},
        {"t": 0.2, "pose": {"spine": -12, "chest": -14, "pelvis": 6, "neck": -8, "head": -12, "upper_arm_near": 22, "upper_arm_far": 26, "forearm_near": 30, "forearm_far": 28,
                            "shoulder_near": 8, "shoulder_far": 8, **side_pose("near", -6, 20, 0), **side_pose("far", 10, 26, 0), "root": -4}, "root": [-14, 6], "interp": "linear"},
        {"t": 0.45, "pose": {"spine": 6, "chest": 4, "pelvis": 6, "neck": 4, "head": 6, "upper_arm_near": 6, "upper_arm_far": 10, "root": 2,
                             **side_pose("near", 6, 24, 0), **side_pose("far", 4, 20, 0)}, "root": [-6, 10]},
        {"t": 1.0, "pose": {**STAND, "shin_near": 4, "shin_far": 4, "spine": 3, "chest": 2, "pelvis": 0, "neck": 0, "head": 0, "upper_arm_near": -2, "upper_arm_far": 4,
                            "forearm_near": 20, "forearm_far": 20, "shoulder_near": 0, "shoulder_far": 0, "root": 0}, "root": [0, 0]}],
        both_planted(),
        [{"name": "recoil", "from": 0.0, "to": 0.2}, {"name": "balance", "from": 0.2, "to": 0.45}, {"name": "recovery", "from": 0.45, "to": 1.0}],
        [{"id": "animation_peak", "t": 0.2, "payload": {"note": "max recoil"}}, {"id": "recovery_start", "t": 0.45}], transition="reaction",
        solver={"lock_fps": 120, "ramp_s": 0.04, "root_x_comp": True}, interrupt={"recoil": "on_force", "balance": "interruptible", "recovery": "interruptible"}))
    S.append(action("gk_dive", 1.0, "goalkeeper", [
        {"t": 0.0, "pose": {**side_pose("near", 16, 40, 8), **side_pose("far", 16, 40, 8), "pelvis": 12, "spine": 10, "chest": 6, "neck": -4, "head": -8,
                            "upper_arm_near": 14, "upper_arm_far": 18, "forearm_near": 46, "forearm_far": 50, "hand_near": 8, "hand_far": 8, "root": 0}, "root": [0, 24]},
        {"t": 0.18, "pose": {**side_pose("near", 22, 60, 10), **side_pose("far", 10, 50, 6), "pelvis": 14, "spine": 8, "upper_arm_near": 6, "upper_arm_far": 8, "root": 6}, "root": [-6, 40]},
        {"t": 0.27, "pose": {**side_pose("near", 6, 24, -10), **side_pose("far", 14, 50, 0), "pelvis": 6, "spine": 2, "upper_arm_near": 16, "upper_arm_far": 18,
                             "root": 24}, "root": [8, 30]},
        {"t": 0.36, "pose": {**side_pose("near", -12, 10, -16), **side_pose("far", 24, 70, 0), "pelvis": -8, "spine": -10, "chest": -12, "neck": -6, "head": -10,
                             "upper_arm_near": 30, "upper_arm_far": 30, "forearm_near": 6, "forearm_far": 8, "hand_near": 10, "hand_far": 10, "shoulder_near": 12, "shoulder_far": 12,
                             "root": 52}, "root": [30, -70], "interp": "linear"},
        {"t": 0.5, "pose": {**side_pose("near", -16, 8, -18), **side_pose("far", 20, 50, -6), "root": 70, "spine": -12, "chest": -14}, "root": [40, -60]},
        {"t": 0.7, "pose": {**side_pose("near", 4, 30, -6), **side_pose("far", 22, 60, 0), "pelvis": 0, "spine": 4, "chest": 2, "head": 6, "neck": 2,
                            "upper_arm_near": 18, "upper_arm_far": 20, "forearm_near": 70, "forearm_far": 70, "shoulder_near": 0, "shoulder_far": 0, "root": 78}, "root": [40, 40]},
        {"t": 1.0, "pose": {**side_pose("near", 10, 40, 0), **side_pose("far", 22, 60, 0), "pelvis": 6, "spine": 8, "chest": 6, "head": 8,
                            "upper_arm_near": 6, "upper_arm_far": 10, "forearm_near": 88, "forearm_far": 86, "root": 80}, "root": [40, 60]}],
        [{"side": "near", "from": 0.0, "to": 0.25, "type": "PLANTED", "anchor": "rest"},
         {"side": "far", "from": 0.0, "to": 0.12, "type": "PLANTED", "anchor": "rest"}],      # far foot leaves first (the body starts to rotate), near pushes off
        [{"name": "load", "from": 0.0, "to": 0.18}, {"name": "push_off", "from": 0.18, "to": 0.36}, {"name": "extension", "from": 0.36, "to": 0.5},
         {"name": "save", "from": 0.5, "to": 0.56}, {"name": "landing", "from": 0.56, "to": 1.0}],
        [{"id": "takeoff", "t": 0.25}, {"id": "save_contact", "t": 0.5, "bone": "hand_near", "socket": "hand_near", "payload": {"contact_type": "save", "suggested_direction": [0, -1]}},
         {"id": "landing_contact", "t": 0.7}],
        ball={"t": 0.5, "socket": "hand_near", "contact_type": "save", "suggested_direction": [0, -1]}, transition="goalkeeper",
        solver={"lock_fps": 120, "ramp_s": 0.04, "airborne_body_ground": True}))
    return S


def build() -> dict:
    doc = {"schema": "huyen_thoai_fc.motion_specifications", "schema_version": 1, "rig_family_id": "base_body_v2",
           "angles": "anatomical degrees (positive = positive_anatomical_motion of skeleton_definition.joint_limits); 'root' = whole-body rotation",
           "times": "normalized 0..1", "generator": "tools/animation_authoring/football_specs.py", "motions": specs()}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(doc, indent=1) + "\n")
    return doc


if __name__ == "__main__":
    d = build()
    print(len(d["motions"]), "motion specifications ->", OUT.relative_to(ROOT))
