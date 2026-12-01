#!/usr/bin/env python3
"""Module 07 - technical pose library + 11 animation probe SPECS, turned into canonical clips through the public API
(anim_core.from_spec - exactly what an AI author does). Probes verify the tool; they are NOT the football animation library.
Amplitudes are natural football-like values inside the PRODUCTION limits; they are never reduced to hide rig limitations
(neck / elbow_far / knee_far limitations of Module 06.2 are reported by the validator as accepted baseline limitations).
  python3 build_probes.py   -> assets/animations/{poses,specs,probes}/ + specs/probes_batch.json"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools/character_factory/auto_weights"))
import anim_core as A  # noqa: E402
from pose_library import PRODUCTION_POSES as P  # noqa: E402  (Module 06 accepted test poses, anatomical degrees)

AN = ROOT / "assets/animations"
POSES = {  # technical test poses (anatomical degrees)
    "rest": ({}, "rest pose (all deltas 0)"),
    "arm_bend": ({"upper_arm_near": 20, "forearm_near": 90, "upper_arm_far": 15, "forearm_far": 80}, "both elbows flexed near the production limit"),
    "knee_bend": ({"thigh_near": 25, "shin_near": 100, "thigh_far": 10, "shin_far": 60}, "knee flexion (near at the production limit)"),
    "running_anticipation": (P["running_anticipation"], "Module 06 production pose"),
    "running_stride": (P["running_stride_a"], "Module 06 production pose (stride A)"),
    "shooting_anticipation": (P["shooting_backswing"], "Module 06 production pose (shooting backswing)"),
}


def spec_files() -> dict:
    S = {}
    S["rest_probe"] = {"animation_id": "rest_probe", "duration_seconds": 1.0, "loop": False, "category": "test", "keys": [],
                       "metadata": {"purpose": "empty-track clip: every bone must stay at the accepted rest pose (rest regression)"}}
    S["idle_probe"] = {"animation_id": "idle_probe", "duration_seconds": 2.0, "loop": True, "category": "idle", "units": "anatomical", "interpolation": "smooth",
                       "keys": [{"time_seconds": 0.0, "pose": {"spine": 0, "chest": 0, "neck": 0, "upper_arm_near": -4, "upper_arm_far": 4, "forearm_near": 12,
                                                               "forearm_far": 10, "shin_near": 4, "shin_far": 4, "thigh_near": 2, "thigh_far": 2}},
                                {"time_seconds": 1.0, "pose": {"spine": 3, "chest": 3, "neck": 2, "upper_arm_near": -2, "upper_arm_far": 6, "forearm_near": 16,
                                                               "forearm_far": 14, "shin_near": 10, "shin_far": 10, "thigh_near": 5, "thigh_far": 5},
                                 "ground": {"plant": ["near", "far"], "root_snap": True}},
                                {"time_seconds": 2.0, "pose": {"spine": 0, "chest": 0, "neck": 0, "upper_arm_near": -4, "upper_arm_far": 4, "forearm_near": 12,
                                                               "forearm_far": 10, "shin_near": 4, "shin_far": 4, "thigh_near": 2, "thigh_far": 2},
                                 "ground": {"plant": ["near", "far"], "root_snap": True}}],
                       "ground_bake": {"contacts": [{"from": 0.0, "to": 2.0, "sides": ["near", "far"], "level": True, "lock_x": True}]},
                       "metadata": {"purpose": "breathing idle; both feet planted (foot levelled + root height snapped by the ground helper)",
                                    "ground_contact_expectation": "planted"}}
    S["elbow_bend_probe"] = {"animation_id": "elbow_bend_probe", "duration_seconds": 1.6, "loop": False, "units": "anatomical", "interpolation": "smooth",
                             "keys": [{"time_seconds": 0.0, "pose": {"forearm_near": 0, "forearm_far": 0}},
                                      {"time_seconds": 0.8, "pose": {"forearm_near": 90, "forearm_far": 90}},
                                      {"time_seconds": 1.6, "pose": {"forearm_near": 0, "forearm_far": 0}}],
                             "metadata": {"purpose": "elbow flexion 0 -> 90 (production limit) -> 0, both sides; elbow_far 45-60 is an accepted 06.2 limitation"}}
    S["knee_bend_probe"] = {"animation_id": "knee_bend_probe", "duration_seconds": 2.4, "loop": False, "units": "anatomical", "interpolation": "smooth",
                            "keys": [{"time_seconds": 0.0, "pose": {"shin_near": 0, "thigh_near": 0, "shin_far": 0, "thigh_far": 0}},
                                     {"time_seconds": 0.3, "pose": {"shin_near": 40, "thigh_near": 22, "shin_far": 0, "thigh_far": 0}},
                                     {"time_seconds": 0.6, "pose": {"shin_near": 100, "thigh_near": 25, "shin_far": 0, "thigh_far": 0}},
                                     {"time_seconds": 0.9, "pose": {"shin_near": 40, "thigh_near": 22, "shin_far": 0, "thigh_far": 0}},
                                     {"time_seconds": 1.2, "pose": {"shin_near": 0, "thigh_near": 0, "shin_far": 0, "thigh_far": 0}},
                                     {"time_seconds": 1.5, "pose": {"shin_near": 0, "thigh_near": 0, "shin_far": 40, "thigh_far": 22}},
                                     {"time_seconds": 1.8, "pose": {"shin_near": 0, "thigh_near": 0, "shin_far": 100, "thigh_far": 25}},
                                     {"time_seconds": 2.1, "pose": {"shin_near": 0, "thigh_near": 0, "shin_far": 40, "thigh_far": 22}},
                                     {"time_seconds": 2.4, "pose": {"shin_near": 0, "thigh_near": 0, "shin_far": 0, "thigh_far": 0}}],
                            "ground_bake": {"contacts": [{"from": 0.0, "to": 1.2, "sides": ["far"], "level": True, "lock_x": True}, {"from": 1.2, "to": 2.4, "sides": ["near"], "level": True, "lock_x": True},
                                                         {"from": 0.0, "to": 0.0, "sides": ["near"]}, {"from": 1.2, "to": 1.2, "sides": ["far"]}, {"from": 2.4, "to": 2.4, "sides": ["far"]}]},
                            "metadata": {"purpose": "knee flexion to the production limit 100 deg, one leg at a time while the other stands; knee_far +60 is an accepted 06.2 limitation"}}
    S["shoulder_swing_probe"] = {"animation_id": "shoulder_swing_probe", "duration_seconds": 1.6, "loop": True, "units": "anatomical", "interpolation": "smooth",
                                 "cycles": [{"bone": "upper_arm_near", "center": 0, "amplitude": 30, "phase_deg": 0},
                                            {"bone": "upper_arm_far", "center": 0, "amplitude": 30, "phase_deg": 180},
                                            {"bone": "forearm_near", "center": 30, "amplitude": 15, "phase_deg": 0},
                                            {"bone": "forearm_far", "center": 30, "amplitude": 15, "phase_deg": 180}],
                                 "metadata": {"purpose": "shoulder swing -30..+30 (production limit), arms in anti-phase"}}
    S["neck_tilt_probe"] = {"animation_id": "neck_tilt_probe", "duration_seconds": 2.0, "loop": True, "units": "anatomical", "interpolation": "smooth",
                            "cycles": [{"bone": "neck", "center": 0, "amplitude": 10, "phase_deg": 0}, {"bone": "head", "center": 0, "amplitude": 15, "phase_deg": 0}],
                            "metadata": {"purpose": "neck -10..+10 with head -15..+15 (production limits); the neck wedge is the accepted 06.2 limitation TD-24"}}
    # Module 06 stride poses re-balanced for ground contact in the 3/4 view: push-off leg extended with toes down,
    # swing leg folded higher (the static Module 06 test poses were not calibrated to the ground line)
    sa = {**P["running_stride_a"], "thigh_far": -15, "shin_far": 10, "foot_far": -20, "shin_near": 100, "foot_near": 10}
    sb = {**P["running_stride_b"], "thigh_near": -15, "shin_near": 10, "foot_near": -20, "shin_far": 100, "foot_far": 10}
    mid_a = {k: (sa.get(k, 0) + sb.get(k, 0)) / 2 for k in set(sa) | set(sb)}
    S["run_cycle_probe"] = {"animation_id": "run_cycle_probe", "duration_seconds": 0.8, "loop": True, "category": "locomotion", "units": "anatomical",
                            "interpolation": "smooth",
                            "keys": [{"time_seconds": 0.0, "pose": sa},
                                     {"time_seconds": 0.2, "pose": mid_a},
                                     {"time_seconds": 0.4, "pose": sb},
                                     {"time_seconds": 0.6, "pose": mid_a},
                                     {"time_seconds": 0.8, "pose": sa}],
                            "events": [{"event_id": "foot_contact_far", "time_seconds": 0.0, "bone_id": "foot_far"},
                                       {"event_id": "foot_contact_near", "time_seconds": 0.4, "bone_id": "foot_near"}],
                            "ground_bake": {"contacts": [{"from": 0.0, "to": 0.1, "sides": ["far"], "level": False}, {"from": 0.4, "to": 0.5, "sides": ["near"], "level": False},
                                                         {"from": 0.8, "to": 0.8, "sides": ["far"], "level": False}], "flight_lift_px": 10},
                            "metadata": {"purpose": "in-place run cycle from the Module 06 stride poses; push-off foot snapped to the ground, flight phase lifted 10 px; treadmill: the contact foot moves back"}}
    S["kick_probe"] = {"animation_id": "kick_probe", "duration_seconds": 1.4, "loop": False, "category": "action", "units": "anatomical", "interpolation": "smooth",
                       "keys": [{"time_seconds": 0.0, "pose": {}},
                                {"time_seconds": 0.35, "pose": P["shooting_backswing"]},
                                {"time_seconds": 0.45, "pose": {**{k: (P["shooting_backswing"].get(k, 0) + P["shooting_contact"].get(k, 0)) / 2 for k in
                                                                   set(P["shooting_backswing"]) | set(P["shooting_contact"])}, "thigh_near": 0, "shin_near": 75},
                                 "ground": {"plant": ["far"], "root_snap": True}},
                                {"time_seconds": 0.55, "pose": P["shooting_contact"], "interpolation": "linear"},
                                {"time_seconds": 0.8, "pose": P["shooting_follow_through"]},
                                {"time_seconds": 1.4, "pose": {}}],
                       "events": [{"event_id": "ball_contact", "time_seconds": 0.55, "bone_id": "foot_near", "payload": {"power": 1.0}},
                                  {"event_id": "impact", "time_seconds": 0.55}, {"event_id": "animation_peak", "time_seconds": 0.8},
                                  {"event_id": "animation_finished", "time_seconds": 1.4}],
                       "ground_bake": {"contacts": [{"from": 0.0, "to": 1.4, "sides": ["far"], "level": True, "ik_lock": True}, {"from": 0.0, "to": 0.0, "sides": ["near"], "level": True},
                                                    {"from": 1.4, "to": 1.4, "sides": ["near"], "level": True}]},
                       "metadata": {"purpose": "kick: rest -> backswing -> contact -> follow-through -> rest; support foot (far) planted by the ground helper",
                                    "ground_contact_expectation": "support_far"}}
    rig = A.Rig()
    def wrist(anat: dict, chain: str) -> list:
        raw = {b: rig.anat_to_raw(b, v) for b, v in anat.items()}
        p = rig.joint_positions(raw)[A.IK_CHAINS[chain][2]]["start"]
        return [round(p[0], 4), round(p[1], 4)]
    arm_t = [wrist({"upper_arm_near": 25, "forearm_near": 60}, "arm_near"), wrist({"upper_arm_near": 10, "forearm_near": 90}, "arm_near"),
             wrist({"upper_arm_near": -20, "forearm_near": 30}, "arm_near")]
    leg_t = [wrist({"thigh_near": 25, "shin_near": 45}, "leg_near"), wrist({"thigh_near": 30, "shin_near": 90}, "leg_near"),
             wrist({"thigh_near": 10, "shin_near": 20}, "leg_near")]
    S["ik_target_probe"] = {"animation_id": "ik_target_probe", "duration_seconds": 2.0, "loop": False, "interpolation": "smooth",
                            "keys": [{"time_seconds": 0.0, "pose": {}}, {"time_seconds": 2.0, "pose": {}}],
                            "ik": [{"time_seconds": 0.5, "chain": "arm_near", "target": arm_t[0]}, {"time_seconds": 1.0, "chain": "arm_near", "target": arm_t[1]},
                                   {"time_seconds": 1.5, "chain": "arm_near", "target": arm_t[2]}, {"time_seconds": 0.5, "chain": "leg_near", "target": leg_t[0], "end_orientation": "rest"},
                                   {"time_seconds": 1.0, "chain": "leg_near", "target": leg_t[1], "end_orientation": "rest"},
                                   {"time_seconds": 1.5, "chain": "leg_near", "target": leg_t[2], "end_orientation": "rest"}],
                            "ground_bake": {"contacts": [{"from": 0.0, "to": 2.0, "sides": ["far"], "level": True, "lock_x": True}, {"from": 0.0, "to": 0.0, "sides": ["near"]},
                                                         {"from": 2.0, "to": 2.0, "sides": ["near"]}]},
                            "metadata": {"purpose": "hand reach + foot lift authored ONLY as IK targets (character px), baked into rotation tracks; runtime does not run IK",
                                         "target_source": "FK of production poses (reachable inside the soft limits)"}}
    S["event_marker_probe"] = {"animation_id": "event_marker_probe", "duration_seconds": 1.0, "loop": True, "units": "anatomical", "interpolation": "smooth",
                               "cycles": [{"bone": "spine", "center": 0, "amplitude": 6}],
                               "events": [{"event_id": "foot_contact_near", "time_seconds": 0.0, "bone_id": "foot_near"},
                                          {"event_id": "animation_peak", "time_seconds": 0.25, "payload": {"note": "peak"}},
                                          {"event_id": "foot_contact_far", "time_seconds": 0.5, "bone_id": "foot_far"},
                                          {"event_id": "impact", "time_seconds": 0.75, "payload": {"strength": 0.5}}],
                               "metadata": {"purpose": "event dispatch: loop, seek, pause, speed"}}
    return S


def blend_transition(clips: dict) -> dict:
    """blend_transition_probe: idle (0-0.6 s) -> 0.3 s crossfade -> run (2 cycles) -> 0.3 s crossfade -> kick. Baked at 30 fps with exactly the
    AnimPlayer crossfade formula (source clip keeps advancing; weight = elapsed / blend, linear in delta degrees) - E45 compares the Godot
    runtime crossfade with this clip."""
    idle, run, kick = clips["idle_probe"], clips["run_cycle_probe"], clips["kick_probe"]
    segs = [("idle", 0.0, 0.6), ("run", 0.6, 0.6 + 1.6), ("kick", 2.2, 2.2 + 1.4)]
    blend = 0.3
    fps = 30
    d = 3.6
    c = A.new_clip("blend_transition_probe", d, fps, False, category="transition")
    src = {"idle": idle, "run": run, "kick": kick}

    def local(name, start, t):
        cl = src[name]
        lt = t - start
        if cl["loop_mode"] == "loop":
            lt = lt % cl["duration_seconds"]
        return A.evaluate(cl, min(max(lt, 0.0), cl["duration_seconds"]))

    n = int(round(d * fps))
    for i in range(n + 1):
        t = i / fps
        cur = max([s for s in segs if s[1] <= t + 1e-9], key=lambda s: s[1])
        ev = local(cur[0], cur[1], t)
        k = segs.index(cur)
        if k > 0 and t - cur[1] < blend:
            prev = segs[k - 1]
            w = (t - cur[1]) / blend
            ep = local(prev[0], prev[1], t)
            rot = A.blend_poses(ep["rotation_delta_degrees"], ev["rotation_delta_degrees"], w)
            pos = A.blend_poses(ep["position_delta_px"], ev["position_delta_px"], w)
            ev = {"rotation_delta_degrees": rot, "position_delta_px": pos}
        for b in A.Rig().bones:
            v = ev["rotation_delta_degrees"].get(b)
            if v is not None or b in c["tracks"]:
                A.set_key(c, b, t, round(float(v or 0.0), 6))
        rp = ev["position_delta_px"].get("root", [0.0, 0.0])
        A.set_key(c, "root", t, [round(rp[0], 6), round(rp[1], 6)], "position_delta_px")
    # bones that appear later get an explicit rest key at 0 so the track exists over the whole clip
    for b, tr in c["tracks"].items():
        ks = tr.get("rotation_delta_degrees")
        if ks and ks[0]["time_seconds"] > 0:
            ks.insert(0, {"time_seconds": 0.0, "value": 0.0, "interpolation": "linear"})
    A.add_event(c, "foot_contact_near", 0.6)
    A.add_event(c, "foot_contact_far", 1.0)
    A.add_event(c, "foot_contact_near", 1.4)
    A.add_event(c, "foot_contact_far", 1.8)
    A.add_event(c, "ball_contact", 2.75, {"power": 1.0}, "foot_near")
    c["metadata"] = {"purpose": "baked crossfade reference: idle -> run -> kick, 0.3 s linear crossfades", "segments": [list(s) for s in segs], "blend_seconds": blend,
                     "generated_by": "build_probes.blend_transition (AnimPlayer crossfade formula)"}
    return c


def main() -> int:
    rig = A.Rig()
    (AN / "poses").mkdir(parents=True, exist_ok=True)
    (AN / "specs").mkdir(parents=True, exist_ok=True)
    (AN / "probes").mkdir(parents=True, exist_ok=True)
    for pid, (pose, desc) in POSES.items():
        raw = {b: rig.anat_to_raw(b, v) for b, v in pose.items()}
        p = A.make_pose(pid, raw, partial=False, rig=rig, description=desc + " (anatomical source values converted to raw deltas)")
        errs = A.validate_pose(p, rig)
        assert not errs, (pid, errs)
        (AN / "poses" / f"{pid}.json").write_text(json.dumps(p, indent=1) + "\n")
    specs = spec_files()
    clips = {}
    for sid, s in specs.items():
        s = {"spec_id": sid, **s}
        (AN / "specs" / f"{sid}.spec.json").write_text(json.dumps(s, indent=1) + "\n")
        c = A.from_spec(s, rig)
        clips[sid] = c
    clips["blend_transition_probe"] = blend_transition(clips)
    order = ["rest_probe", "idle_probe", "elbow_bend_probe", "knee_bend_probe", "shoulder_swing_probe", "neck_tilt_probe", "run_cycle_probe", "kick_probe",
             "blend_transition_probe", "ik_target_probe", "event_marker_probe"]
    out = {}
    for k in order:
        A.save(clips[k], AN / "probes" / f"{k}.json")
        r = A.validate(clips[k], rig)
        out[k] = (r["status"], [e["code"] for e in r["errors"]][:4], [w["code"] for w in r["warnings"]][:4])
    (AN / "specs" / "probes_batch.json").write_text(json.dumps({
        "comment": "AI batch: build every probe from its spec, validate in Python + Godot, evaluate parity, export runtime resources",
        "specs": [f"assets/animations/specs/{k}.spec.json" for k in order if k != "blend_transition_probe"],
        "clips": ["assets/animations/probes/blend_transition_probe.json"],
        "steps": ["validate", "evaluate", "export"], "out_dir": "tests/animation/results/batch"}, indent=1) + "\n")
    for k, v in out.items():
        print(f"{k:24} {v}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
