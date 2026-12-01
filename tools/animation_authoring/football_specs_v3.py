#!/usr/bin/env python3
"""Module 08.2 - Golden Six motion specifications v3 (per-clip motion profiles; Golden scope only).

  python3 football_specs_v3.py   -> assets/animations/football_v3/motion_specifications_v3.json

Scope (spec 08.2 s4): only walk, run, sprint, short_pass, normal_shot get a v3 spec. idle stays the Module 08 clip (byte-identical,
VALIDATED, re-validated by G29). The 24 other main clips + gk_recover stay the Module 08.1 v2 files (frozen, hash manifest G01).

v3 spec = the reviewed v2 spec of the clip + the clip's PROFILE below (never a library-wide parameter). Every change is recorded in
spec["v3_changes"] with its reason and therefore enters the clip's spec_sha256. Profile fields:
  edge_blend      golden_v3.edge_blend window per edge kind (s), fit span, blend space - contact-boundary curve adjustment
  cycle_rotate    loops only, preferred: the FINISHED (solved) cycle is re-keyed so the seam sits delta_s into it - exact, no joint value
                  changes (golden_v3.rotate_loop)
  cycle_origin    loops only (experiment, not used): the loop seam is moved to the given phase of the SAME periodic motion (keys, contacts, phases and
                  events are all re-expressed from that phase; nothing is retimed relative to the motion). Used only where the seam
                  sat on a contact edge (measured: review/module08_2/loop_velocity_validation.json)
  pose_clamp      per-clip authored pose constraints (anatomical deg) applied to every authored key, with the measured defect they avoid
  solver.ankle_comfort  contact_v2 DP opt-in: support-foot ankle comfort range (anatomical deg); the roll schedule prefers heel-off
                  / toe roll over a deep ankle fold (sock-boot separation measured at foot_far >= +5 deg on the accepted rig)
  retime          once clips: piecewise-linear time warp of the authored motion [(old_s, new_s), ...] + new duration - a motion-design
                  change with its own reason (never applied to hide a metric: the reason states the motion defect)"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))

V2 = ROOT / "assets/animations/football_v2/motion_specifications_v2.json"
OUT = ROOT / "assets/animations/football_v3/motion_specifications_v3.json"
GOLDEN = ["idle", "walk", "run", "sprint", "short_pass", "normal_shot"]
REFINED = ["walk", "run", "sprint", "short_pass", "normal_shot"]

PROFILES: dict = {
    "walk": {
        "pose_clamp": {"range": {"foot_near": [-30.0, 5.0], "foot_far": [-30.0, 5.0]}, "reason": "heel-strike dorsiflexion 8 deg -> 5 deg (sock-boot notch above +5 deg on the accepted rig)"},
        "solver": {"ankle_comfort": {"far": [-30.0, 5.0]}, "ankle_comfort_weight": 0.5},
        "edge_blend": {"acquire_s": 0.10, "release_s": 0.10, "fit_s": 0.03, "space": "cartesian"},
        "cycle_rotate": {"delta_s": 0.3, "reason": "the 08.1 walk seam showed 178 deg/s (thigh_near at its swing extremum, F27 h = 1/30 s); "
                         "with the 08.2 profile the cycle origin would show 237 deg/s; 0.3 s into the solved cycle the motion is flat "
                         "(~20 deg/s, 0.05 s from every contact edge). Module 08: 88 deg/s"},
        "reasons": ["walk acquire near (t=0.25) / release far (t=0.35): leg joint velocity jump 619 / 372 deg/s at the contact instant "
                    "(ankle velocity jump 1575 / 1093 px/s; contact_v2 ramp clamped at the production range) -> C2 ankle approach / "
                    "departure over 0.1 s (double-support gait: free span 0.4 s)"]},
    "run": {
        "pose_clamp": {"range": {"neck": [0.0, 10.0], "head": [0.0, 15.0], "forearm_near": [0.0, 72.0], "forearm_far": [0.0, 72.0], "foot_near": [-30.0, 5.0], "foot_far": [-30.0, 5.0]}, "reason": "neck -2.2 / head -3.7 (head tipped back against the forward lean) opened the neck seam (88 px); elbow flexion 84 deg opened the elbow (64 px; 72 deg = accepted range); heel-strike dorsiflexion capped at 5 deg"},
        "edge_blend": {"acquire_s": 0.08, "release_s": 0.12, "fit_s": 0.03, "space": "cartesian"},
        "cycle_rotate": {"delta_s": 0.308333, "reason": "the 08.1 run seam sat on the far-foot stance (267 deg/s, shin_far; also 267 at the "
                         "08.2 cycle origin); 0.308 s into the solved cycle (near mid-stance) the motion is flat (~68 deg/s, 0.09 s from every "
                         "contact edge); Module 08: 86.6 deg/s. Note: the support-foot ankle-comfort opt-in was tried on run / sprint and "
                         "rejected (planted-foot lock error 6.0-6.1 px > 5 px)"},
        "reasons": ["run acquire near / far: ankle velocity jump 771 / 1067 px/s at the contact instant -> C2 approach over 0.08 s; "
                    "release 0.12 s: toe-off into the high heel-recovery swing (a 0.07 s window concentrated the acceleration: F11 3.4 px)"]},
    "sprint": {
        "pose_clamp": {"range": {"neck": [0.0, 10.0], "head": [0.0, 15.0], "forearm_near": [0.0, 72.0], "forearm_far": [0.0, 72.0], "foot_near": [-30.0, 5.0], "foot_far": [-30.0, 5.0]}, "reason": "neck -4.2 / head -10 opened the neck seam (47-55 px; any head tilt below 0 with neck 0 re-opens it: probe 73 px at head -5); elbow 86-90 deg opened the elbow (45-53 px); heel-strike dorsiflexion capped at 5 deg"},
        "edge_blend": {"acquire_s": 0.04, "release_s": 0.04, "fit_s": 0.02, "space": "cartesian"},
        "cycle_rotate": {"delta_s": 0.183333, "reason": "the 08.1 sprint seam sat 5 ms before the far-foot toe-off: F27 measured the "
                         "push-off acceleration (415 deg/s; the solved 08.2 cycle would show 519 deg/s at its origin; ~60 % of all sprint "
                         "phases exceed 360 at h = 1/30 s - a 0.52 s cadence is fast everywhere). Seam moved to near-foot mid-stance of "
                         "the SAME solved cycle (0.183 s, ~142 deg/s, 0.05 s from every contact edge)"},
        "reasons": ["sprint: same C2 contact approach / departure, short windows (free span 0.13-0.15 s; 0.05/0.06 s made the "
                    "near-acquisition IK path bend sharply: F27-quantity spike 2072 deg/s at t=0.1)"]},
    "short_pass": {
        "ball_fit": {"reason": "the 08.1/08.2 pass met the ball 49 px short of a ball placed beside the support foot (instep 88 px behind it)"},
        "solver": {"ankle_comfort": {"far": [-30.0, 5.0]}, "ankle_comfort_weight": 0.5},
        "edge_blend": {"acquire_s": 0.05, "release_s": 0.05, "fit_s": 0.025, "space": "cartesian"},
        "retime": {"warp": [[0, 0], [0.11, 0.17], [0.198, 0.30], [0.55, 0.652]], "duration_s": 0.652,
                   "reason": "the support step took 77 ms (ankle 4096 px/s, both feet in the air 0.04-0.11 s = a hop in a standing pass) and "
                             "the backswing 88 ms: step 0.033 -> 0.17 s (137 ms), backswing top 0.30 s; contact -> end unchanged in length "
                             "(ball contact 0.275 -> 0.357 s; normal_shot 0.389 s, 0.72 s - short_pass stays shorter)"},
        "contacts_override": {"contacts": [{"side": "far", "from": 0.260736, "to": 1.0, "type": "PLANTED", "x": 64.0},
                                           {"side": "near", "from": 0.0, "to": 0.291411, "type": "PLANTED", "anchor": "rest"},
                                           {"side": "near", "from": 0.8, "to": 1.0, "type": "PLANTED"},
                                           {"side": "far", "from": 0.0, "to": 0.08, "type": "PLANTED", "anchor": "rest"}],
                              "reason": "support foot (far) plants 24 px AHEAD of its rest position (x 64) instead of 37 px behind it; the kicking "
                                        "foot (near) stays planted until 20 ms after the support plant (weight transfer, no double-float hop)"},
        "drop_far_step_key": {"t": 0.169479, "reason": "the authored mid-step key (thigh 12, shin 55) flicked the support heel 110 px "
                                                     "backward and 63 px up before the plant"},
        "extra_keys": {"keys": [{"t": 0.17, "pose": {"thigh_far": 26, "shin_far": 34, "foot_far": 2}}],
                       "reason": "forward support step: knee forward and up (thigh 26, shin 34) at mid-step"},
        "reasons": ["short_pass release far (t=0.033): ankle velocity jump 1420 px/s (support foot left the ground with a kink); acquire "
                    "far: F11 6.44 px (77 ms step)"]},
    "normal_shot": {
        "ball_fit": {"reason": "the shot met the ball 72 px short (instep 111 px behind a ball beside the support foot)"},
        "solver": {"ankle_comfort": {"far": [-30.0, 5.0]}, "ankle_comfort_weight": 0.5},
        "edge_blend": {"acquire_s": 0.08, "release_s": 0.12, "fit_s": 0.025, "space": "cartesian"},
        "retime": {"warp": [[0, 0], [0.1728, 0.1728], [0.3024, 0.334], [0.3888, 0.3888], [0.72, 0.72]], "duration_s": 0.72,
                   "reason": "backswing top 0.302 -> 0.334 s: the kicking foot now leaves the ground AFTER the support plant (no hop) and "
                             "needs 154 ms (330 px ankle travel) to reach the top; ball contact time (0.389 s) and duration unchanged, "
                             "downswing 55 ms (acceleration phase)"},
        "contacts_override": {"contacts": [{"side": "far", "from": 0.24, "to": 1.0, "type": "PLANTED", "x": 70.0},
                                           {"side": "near", "from": 0.0, "to": 0.25, "type": "PLANTED", "anchor": "rest"},
                                           {"side": "near", "from": 0.84, "to": 1.0, "type": "PLANTED"},
                                           {"side": "far", "from": 0.0, "to": 0.065, "type": "PLANTED", "anchor": "rest"}],
                              "reason": "support foot plants 30 px ahead of rest (x 70) instead of 32 px behind; the kicking foot stays "
                                        "planted until 7 ms after the support plant (Module 08/08.1: both feet off 0.056-0.173 s)"},
        "drop_far_step_key": {"t": 0.1525, "reason": "same backward support-heel flick as short_pass (thigh 12, shin 55)"},
        "extra_keys": {"keys": [{"t": 0.1525, "pose": {"thigh_far": 24, "shin_far": 34, "foot_far": 2}}],
                       "reason": "forward support step at mid-step"},
        "reasons": ["normal_shot: same contact-boundary C2 treatment and support-step redesign as short_pass; kick-probe support lock "
                    "(2.0 px) must be preserved (G09); acquisition window 0.08 s: after the ball fit the follow-through rises from a "
                    "vertical contact leg, a 0.05 s plant window gave F11 7.5 px at the recovery plant"]},
}


def shift_loop(spec: dict, p: float) -> dict:
    """re-express a loop spec from phase p (normalized): t -> (t - p) mod 1 for keys, contacts, phases, events"""
    s = copy.deepcopy(spec)
    w = lambda t: round((float(t) - p) % 1.0, 6)  # noqa: E731
    for k in s["keys"]:
        k["t"] = w(k["t"])
    for c in s.get("contacts", []):
        a, b = w(c["from"]), w(c["to"])
        c["from"], c["to"] = a, (b if b > 1e-9 else 1.0)
    for e in s.get("events", []):
        e["t"] = w(e["t"])
    s["phases"] = [{"name": "cycle_first_half", "from": 0.0, "to": 0.5}, {"name": "cycle_second_half", "from": 0.5, "to": 1.0}]
    return s


def retime(spec: dict, warp: list, new_d: float) -> dict:
    """piecewise-linear warp of absolute times [(old_s, new_s), ...] (monotone, includes (0,0) and (old_d, new_d))"""
    s = copy.deepcopy(spec)
    d = float(spec["duration_seconds"])

    def f(tn):
        t = float(tn) * d
        for (a0, a1), (b0, b1) in zip(warp, warp[1:]):
            if a0 - 1e-9 <= t <= b0 + 1e-9:
                u = (t - a0) / (b0 - a0) if b0 > a0 else 0.0
                return round((a1 + u * (b1 - a1)) / new_d, 6)
        raise ValueError(t)
    for k in s["keys"]:
        k["t"] = f(k["t"])
    for c in s.get("contacts", []):
        c["from"], c["to"] = f(c["from"]), f(c["to"])
    for ph in s.get("phases", []):
        ph["from"], ph["to"] = f(ph["from"]), f(ph["to"])
    for e in s.get("events", []):
        e["t"] = f(e["t"])
    if s.get("ball"):
        s["ball"]["t"] = f(s["ball"]["t"])
    s["duration_seconds"] = new_d
    return s


def build(profiles: dict | None = None) -> dict:
    profiles = profiles or PROFILES
    v2 = json.loads(V2.read_text())
    by = {m["motion_id"]: m for m in v2["motions"]}
    out = []
    for mid in REFINED:
        sp = copy.deepcopy(by[mid])
        pr = profiles[mid]
        ch = [f"Module 08.2 golden profile: {r}" for r in pr.get("reasons", [])]
        if pr.get("retime"):
            sp = retime(sp, pr["retime"]["warp"], pr["retime"]["duration_s"])
            ch.append(f"retime {pr['retime']['warp']} -> duration {pr['retime']['duration_s']} s: {pr['retime']['reason']}")
        if pr.get("cycle_origin") is not None:
            sp = shift_loop(sp, pr["cycle_origin"]["phase"])
            ch.append(f"cycle origin moved to phase {pr['cycle_origin']['phase']} of the same motion: {pr['cycle_origin']['reason']}")
        if pr.get("contacts_override"):
            sp["contacts"] = copy.deepcopy(pr["contacts_override"]["contacts"])
            ch.append(f"contact intervals redesigned: {pr['contacts_override']['reason']}")
        if pr.get("cycle_rotate") is not None:
            ch.append(f"loop seam placed {pr['cycle_rotate']['delta_s']} s into the solved cycle (golden_v3.rotate_loop, exact re-keying of "
                      f"the same motion): {pr['cycle_rotate']['reason']}")
        if pr.get("drop_far_step_key"):     # replace the authored mid-step key of the support leg (see profile reason)
            sp["keys"] = [k for k in sp["keys"] if not (abs(k["t"] - pr["drop_far_step_key"]["t"]) < 1e-6 and set(k.get("pose", {})) <= {"thigh_far", "shin_far", "foot_far"})]
            ch.append(f"support-leg mid-step key at t={pr['drop_far_step_key']['t']} removed: {pr['drop_far_step_key']['reason']}")
        if pr.get("extra_keys"):
            sp["keys"] = sp["keys"] + copy.deepcopy(pr["extra_keys"]["keys"])
            ch.append(f"extra authored keys: {pr['extra_keys']['reason']}")
        if pr.get("pose_clamp"):            # per-clip authored pose constraints (anatomical deg), applied to every authored key
            n_cl = 0
            for k in sp["keys"]:
                for b, v in list(k.get("pose", {}).items()):
                    if b in pr["pose_clamp"]["range"]:
                        lo, hi = pr["pose_clamp"]["range"][b]
                        nv = min(max(float(v), lo), hi)
                        if abs(nv - float(v)) > 1e-9:
                            k["pose"][b] = nv
                            n_cl += 1
            ch.append(f"pose constraints {pr['pose_clamp']['range']} ({n_cl} authored values clamped): {pr['pose_clamp']['reason']}")
        if pr.get("ball_fit"):              # kicking-leg key at the ball time: instep meets the independent ball target
            import anim_core as A_
            import ball_targets as BT
            import motion as M_
            rig_ = A_.Rig()
            root_ov = None
            base_keys = copy.deepcopy(sp["keys"])
            for _pass in range(2):        # pass 2 refits with the SOLVED root at the ball time (the foot-lock solver moves the root)
                sp["keys"] = copy.deepcopy(base_keys)
                key, rep = BT.ball_fit_key(sp, rig_, root_ov)
                sp["keys"] = [k for k in sp["keys"] if not (abs(k["t"] - key["t"]) < 1e-6 and set(k.get("pose", {})) <= {"thigh_near", "shin_near", "foot_near"})]
                for k in sp["keys"]:      # the authored contact key keeps its upper body / root; its kicking-leg values are replaced
                    if abs(k["t"] - key["t"]) < 1e-6:
                        for b in ("thigh_near", "shin_near", "foot_near") + (("pelvis",) if "pelvis" in key["pose"] else ()):
                            k.get("pose", {}).pop(b, None)
                sp["keys"].append(key)
                if _pass == 0:
                    tmp = dict(sp, solver=dict(sp.get("solver", {}), edge_blend=dict(pr["edge_blend"]), **pr.get("solver", {})))
                    gc = M_.generate_clip(tmp, rig_)
                    root_ov = A_.evaluate(gc, float(sp["ball"]["t"]) * float(sp["duration_seconds"]))["position_delta_px"]["root"]
            sp["ball_fit"] = rep
            ch.append(f"ball contact fit: kicking-leg pose at the ball time solved so the instep meets the independent ball target "
                      f"{rep['target']['centre']} (residual {rep['residual_px']} px): {pr['ball_fit']['reason']}")
        sv = dict(sp.get("solver", {}))
        sv["edge_blend"] = dict(pr["edge_blend"])
        for k, v in pr.get("solver", {}).items():
            sv[k] = v
        sp["solver"] = sv
        if pr.get("solver", {}).get("ankle_comfort"):
            ch.append(f"support-foot ankle comfort range {pr['solver']['ankle_comfort']} (weight {pr['solver'].get('ankle_comfort_weight')}): the "
                      "accepted rig shows a sock-boot notch at foot_far >= +5 deg (static render); the stance roll schedule prefers heel-off")
        sp["v3_changes"] = ch
        sp["golden_profile"] = {k: v for k, v in pr.items() if k != "reasons"}
        out.append(sp)
    doc = {"schema": "huyen_thoai_fc.motion_specifications", "schema_version": 3, "rig_family_id": v2.get("rig_family_id"),
           "generator": "tools/animation_authoring/football_specs_v3.py (on motion_specifications_v2.json)",
           "baseline": "assets/animations/football_v2/motion_specifications_v2.json (Module 08.1 candidate, unchanged)",
           "scope": "Golden Six only (spec 08.2 s4): idle carried over from Module 08 (v1), 24 main clips + gk_recover frozen at Module 08.1 (v2)",
           "carry_over": {"idle": "Module 08 VALIDATED clip kept byte-identical (spec 08.2 s29)"},
           "motions": out}
    return doc


def main() -> int:
    doc = build()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(doc, indent=1) + "\n")
    print(OUT, len(doc["motions"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
