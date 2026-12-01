#!/usr/bin/env python3
"""Module 08 - Football Animation Library V1 builder (headless, deterministic).

  python3 football_library.py build [--only id1,id2] [--jobs 2]   specs -> canonical clips + definitions + registry (Python validation,
                                                                   ground metrics); Godot export / runtime validation: animation_tool.py batch
  python3 football_library.py registry                             rebuild the registry from the clips + Godot reports already on disk

Outputs
  assets/animations/football/<category>/<animation_id>.json        canonical AnimationClip (source of truth)
  assets/animations/runtime/football/<animation_id>.tres           generated Godot Animation (by the Godot exporter)
  assets/animations/registry/football_animation_registry.json      the ONE registry runtime + tools read
  assets/animations/registry/football_action_mapping.json          action id -> animation id contract (no gameplay logic)
  assets/animations/registry/animation_transition_profiles.json    category/clip transition profiles (blend, ground policy, phase match ...)
  assets/animations/registry/animation_quality_profiles.json       thresholds per validation level (never lowered to pass)
  assets/animations/registry/rig_compatibility_manifest.json       rig family + signature + accepted asset hashes the library is valid for
  tests/animation/results/football/<id>.python.json                per-clip Python validation + ground metrics"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import anim_core as A  # noqa: E402
import contacts as C  # noqa: E402
import motion as M  # noqa: E402

LIB = ROOT / "assets/animations/football"
REG = ROOT / "assets/animations/registry"
RT = "assets/animations/runtime/football"
RES = ROOT / "tests/animation/results/football"
SPECS = LIB / "motion_specifications.json"
VERSION = 1
REG_NAME = "football_animation_registry.json"
SUPPORT: list = []          # supporting clips (not part of the 30-clip main library), v2 only


def use_version(v: int) -> None:
    """Module 08.1: v2 = versioned directories; the Module 08 (v1) clips, runtime resources, reports and registry stay untouched"""
    global LIB, RT, RES, SPECS, VERSION, REG_NAME
    VERSION = v
    if v >= 3:
        LIB = ROOT / "assets/animations/football_v3"
        RT = "assets/animations/runtime/football_v3"
        RES = ROOT / "tests/animation/results/football_v3"
        SPECS = LIB / "motion_specifications_v3.json"
        REG_NAME = "football_animation_registry_v3.json"
    elif v >= 2:
        LIB = ROOT / "assets/animations/football_v2"
        RT = "assets/animations/runtime/football_v2"
        RES = ROOT / "tests/animation/results/football_v2"
        SPECS = LIB / "motion_specifications_v2.json"
        REG_NAME = "football_animation_registry_v2.json"

ACTION_MAP = {
    "IDLE": "idle", "MOVE_SLOW": "walk", "MOVE_NORMAL": "run", "MOVE_FAST": "sprint", "MOVE_START": "run_start", "MOVE_STOP": "run_stop",
    "DRIBBLE_SLOW": "dribble_walk", "DRIBBLE": "dribble_run", "RECEIVE": "receive_ball", "TRAP": "trap_ball", "TURN_WITH_BALL": "turn_with_ball",
    "SHORT_PASS": "short_pass", "LONG_PASS": "long_pass", "THROUGH_PASS": "through_pass", "SHOOT_NORMAL": "normal_shot", "SHOOT_POWER": "power_shot",
    "VOLLEY": "volley", "TACKLE": "standing_tackle", "SLIDING_TACKLE": "sliding_tackle", "BLOCK": "block", "INTERCEPT": "interception",
    "JUMP": "jump", "HEADER": "header", "LAND": "landing", "CELEBRATE": "celebration", "DISAPPOINTED": "disappointed", "HIT_REACTION": "hit_reaction",
    "GK_READY": "gk_ready", "GK_SAVE_CATCH": "gk_catch", "GK_SAVE_DIVE": "gk_dive"}

TRANSITIONS = {
    "schema": "huyen_thoai_fc.animation_transition_profiles", "schema_version": 1,
    "rule": "presentation only: the match simulation decides WHICH action plays and WHEN; these profiles only decide HOW the switch looks",
    "ground_policy_values": {"ground_aware": "visual-root correction during the crossfade only (no penetration; planted foot of both clips kept down)",
                             "none": "plain linear crossfade (Module 07 behaviour)", "authored": "use the transition clip instead of a crossfade"},
    "default": {"blend_seconds": 0.15, "ground_policy": "ground_aware", "phase_match": False, "event_ownership": "target", "interrupt": "respect_clip_policy"},
    "matching": "a token matches a clip's animation_id or its metadata.transition_profile ('*' = any); the FIRST matching profile wins",
    "profiles": [
        {"id": "aerial_to_landing", "from": "aerial", "to": "landing", "blend_seconds": 0.06, "ground_policy": "ground_aware", "phase_match": False,
         "event_ownership": "target", "note": "jump / header end airborne; landing starts from the matching pose (authored continuity)"},
        {"id": "goalkeeper_save", "from": "gk_ready|idle", "to": "gk_catch|gk_dive", "blend_seconds": 0.08, "ground_policy": "ground_aware",
         "phase_match": False, "event_ownership": "target"},
        {"id": "dive_recovery", "from": "gk_dive", "to": "gk_ready|idle", "blend_seconds": 0.3, "ground_policy": "ground_aware", "phase_match": False,
         "event_ownership": "target", "note": "the dive ends lying on the ground (root rotation): a get-up clip does not exist yet (limitation)"},
        {"id": "locomotion_to_locomotion", "from": "locomotion", "to": "locomotion", "blend_seconds": 0.25, "ground_policy": "ground_aware",
         "phase_match": True, "event_ownership": "target"},
        {"id": "idle_to_locomotion", "from": "idle|gk_ready|locomotion_start", "to": "locomotion|locomotion_start", "blend_seconds": 0.2,
         "ground_policy": "ground_aware", "phase_match": False, "event_ownership": "target", "optional_transition_clip": "run_start"},
        {"id": "locomotion_to_idle", "from": "locomotion|locomotion_stop", "to": "idle|locomotion_stop|gk_ready", "blend_seconds": 0.25,
         "ground_policy": "ground_aware", "phase_match": False, "event_ownership": "target", "optional_transition_clip": "run_stop"},
        {"id": "to_action", "from": "locomotion|idle|locomotion_start|locomotion_stop|gk_ready", "to": "action|aerial", "blend_seconds": 0.12,
         "ground_policy": "ground_aware", "phase_match": False, "event_ownership": "target"},
        {"id": "action_to_base", "from": "action|landing|reaction", "to": "idle|locomotion|gk_ready|action|aerial", "blend_seconds": 0.18,
         "ground_policy": "ground_aware", "phase_match": False, "event_ownership": "target",
         "interrupt": "recovery may be shortened by the gameplay request (AnimPlayer.fast_forward_to('recovery'))"},
        {"id": "to_reaction", "from": "*", "to": "reaction", "blend_seconds": 0.1, "ground_policy": "ground_aware", "phase_match": False,
         "event_ownership": "target"}]}


# Module 08.2 Golden transition profiles (measured: review/module08_2/transition_validation.json; experiments listed there)
_G = {"ground_policy": "ground_aware_v3", "event_ownership": "target"}
GOLDEN_TRANSITIONS = [
    dict(_G, id="golden_idle_walk", **{"from": "idle", "to": "walk"}, blend_seconds=0.3, phase_match=False, dest_window=[0.65, 0.75],
         note="walk starts inside its double-support phase (0.65-0.75 s of the 08.2 cycle = the 08.1 cycle origin), chosen by leg-pose match"),
    dict(_G, id="golden_walk_idle", **{"from": "walk", "to": "idle"}, blend_seconds=0.45, phase_match=False),
    dict(_G, id="golden_walk_run", **{"from": "walk", "to": "run"}, blend_seconds=0.4, phase_match=True),
    dict(_G, id="golden_run_walk", **{"from": "run", "to": "walk"}, blend_seconds=0.35, phase_match=True, phase_sync=True),
    dict(_G, id="golden_run_sprint", **{"from": "run", "to": "sprint"}, blend_seconds=0.4, phase_match=True),
    dict(_G, id="golden_sprint_run", **{"from": "sprint", "to": "run"}, blend_seconds=0.25, phase_match=True),
    dict(_G, id="golden_run_idle", **{"from": "run|sprint", "to": "idle"}, blend_seconds=0.45, phase_match=False),
    dict(_G, id="golden_idle_action", **{"from": "idle", "to": "short_pass|normal_shot"}, blend_seconds=0.12, phase_match=False),
    dict(_G, id="golden_run_action", **{"from": "run|walk|sprint", "to": "short_pass|normal_shot"}, blend_seconds=0.3, phase_match=False,
         dest_window=[0.0, 0.15], note="destination start chosen in [0, 0.15] s by leg-pose match (support step of the anticipation); "
                                        "ball contact at 0.357 / 0.389 s always plays"),
    dict(_G, id="golden_action_idle", **{"from": "short_pass|normal_shot", "to": "idle"}, blend_seconds=0.3, phase_match=False),
    dict(_G, id="golden_action_run", **{"from": "short_pass|normal_shot", "to": "run|walk|sprint"}, blend_seconds=0.3, phase_match=False)]


QUALITY = {
    "schema": "huyen_thoai_fc.animation_quality_profiles", "schema_version": 1,
    "rule": "accepted thresholds are never lowered to make a clip pass; a clip is VALIDATED only when every FULL check passes; APPROVED only by the owner",
    "levels": {
        "FAST": {"checks": ["schema", "joint limits (keys + samples)", "transform policy", "basic ground (frames)"], "subframes": 0},
        "FULL": {"checks": ["FAST", "continuous motion (frames + key boundaries + 4 subframes)", "Godot geometry on the accepted skinning",
                            "outline-based ground contact", "events", "Godot-rendered visual deformation (worst frames)", "runtime export parity"], "subframes": 4},
        "BATCH": {"checks": ["FULL for many clips", "worst cases", "contact sheets", "machine-readable reports"]}},
    "thresholds": {"ground_penetration_px": 2.0, "contact_tolerance_px": 4.0, "planted_foot_slide_world_px": 5.0, "foot_lock_error_px": 5.0,
                   "min_triangle_area_ratio": 0.01, "production_inverted_triangles": 0, "production_degenerate_triangles": 0,
                   "export_parity_deg": 0.5, "visual_gap": "per joint ROI, excess over the accepted rest render: PASS <= 5 px excess and <= 4 px largest component; within the 06.2 v13 per-joint envelope = ACCEPTED_BASELINE_LIMITATION; above = NEEDS_REVIEW; largest > max(3 x envelope, 150 px) = REJECTED (tools/animation_authoring/visual_validator.py)",
                   "silhouette_opaque_ratio": [0.70, 1.12],
                   "loop_pose_discontinuity_deg": 0.01, "loop_seam_velocity_deg_s": 360.0,
                   "source": "Module 07 profile (contact 4 px, penetration 2 px), Module 06.2 geometry thresholds, Module 08 spec (foot lock 5 px)"}}


def _category_dir(cat: str) -> str:
    return {"locomotion": "locomotion", "ball_control": "ball_control", "passing": "passing", "shooting": "shooting", "defending": "defending",
            "aerial": "aerial", "reaction": "reactions", "goalkeeper": "goalkeeper"}[cat]


def clip_path(spec: dict) -> Path:
    return LIB / _category_dir(spec["category"]) / f"{spec['motion_id']}.json"


def build_one(spec: dict) -> dict:
    rig = A.Rig()
    clip = M.generate_clip(spec, rig)
    p = clip_path(spec)
    A.save(clip, p)
    v = A.validate(clip, rig, 4)
    vs = (clip["metadata"].get("locomotion") or {}).get("virtual_speed_px_s", 0.0)
    g = C.measure(clip, rig, 4, vs, None, float(clip["metadata"].get("virtual_accel_px_s2", 0.0) or 0.0))
    rep = {"animation_id": spec["motion_id"], "clip": str(p.relative_to(ROOT)), "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
           "python_validation": {"status": v["status"], "errors": v["errors"], "warnings": v["warnings"], "samples": v["samples"]},
           "ground": {k: g[k] for k in g if k != "timeline"}, "ground_timeline": g["timeline"], "solver": clip["metadata"]["solver"]}
    RES.mkdir(parents=True, exist_ok=True)
    (RES / f"{spec['motion_id']}.python.json").write_text(json.dumps(rep, indent=1) + "\n")
    return {"id": spec["motion_id"], "status": v["status"], "pen": g["max_penetration_px"],
            "slide": {s: g["sides"][s]["foot_slide_world_px"] for s in g["sides"]}, "lock": {s: g["sides"][s]["foot_lock_error_px"] for s in g["sides"]}}


def write_definitions(specs: list) -> None:
    REG.mkdir(parents=True, exist_ok=True)
    rig = A.Rig()
    (REG / "football_action_mapping.json").write_text(json.dumps({
        "schema": "huyen_thoai_fc.football_action_mapping", "schema_version": 1,
        "rule": "animation contract only: gameplay requests an ACTION id, the registry resolves the clip. No passing / shooting / tackling decision, "
                "no outcome, no stats here; GK_SAVE_* is chosen by the match simulation request",
        "mapping": ACTION_MAP}, indent=1) + "\n")
    (REG / "animation_transition_profiles.json").write_text(json.dumps(TRANSITIONS, indent=1) + "\n")
    (REG / "animation_quality_profiles.json").write_text(json.dumps(QUALITY, indent=1) + "\n")
    rm = json.loads((ROOT / "tests/animation/baseline/accepted_rig_manifest.json").read_text())
    (REG / "rig_compatibility_manifest.json").write_text(json.dumps({
        "schema": "huyen_thoai_fc.rig_compatibility_manifest", "schema_version": 1, "rig_family_id": "base_body_v2", "rig_signature": rig.signature,
        "accepted_rig": "Module 06.2 (ACCEPTED_WITH_CONDITIONS) - 22 Bone2D, 7 Polygon2D, 3 Sprite2D, neck v3, mesh v1.3, weights v3",
        "accepted_rig_manifest": "tests/animation/baseline/accepted_rig_manifest.json", "accepted_rig_commit": rm.get("accepted_commit"),
        "foot_contact_definition_sha256": hashlib.sha256((ROOT / "assets/animations/rig/foot_contact_definition.json").read_bytes()).hexdigest(),
        "reuse": "any character produced with the same skeleton (bone ids, hierarchy, rest transforms, limits -> same rig_signature) plays the library "
                 "unchanged; a different signature is rejected (E_RIG_SIGNATURE). Kits / faces (Module 09) do not change the signature."}, indent=1) + "\n")


def _entry(s: dict, p: Path, res: Path, rt: str, rig) -> dict | None:
        if not p.exists():
            return None
        c = A.load(p)
        md = c["metadata"]
        py = json.loads((res / f"{s['motion_id']}.python.json").read_text()) if (res / f"{s['motion_id']}.python.json").exists() else {}
        gv = res / f"{s['motion_id']}.godot_validation.json"
        gstat = json.loads(gv.read_text())["status"] if gv.exists() else "NOT_RUN"
        final = json.loads((res / f"{s['motion_id']}.final.json").read_text()) if (res / f"{s['motion_id']}.final.json").exists() else {}
        RT_ = rt
        return {
            "animation_id": c["animation_id"], "display_name": c.get("animation_name"), "category": c["category"], "priority": s.get("priority"),
            "rig_family_id": c["rig_family_id"], "rig_signature": c["rig_signature"], "source_clip": str(p.relative_to(ROOT)),
            "runtime_resource": f"{RT_}/{c['animation_id']}.tres", "duration_seconds": c["duration_seconds"], "authoring_fps": c["authoring_fps"],
            "loop_mode": c["loop_mode"], "root_motion_mode": c["root_motion_mode"], "contact_intervals": md.get("contacts", []),
            "events": [{"event_id": e["event_id"], "time_seconds": e["time_seconds"]} for e in c["events"]], "action_phases": md.get("phases", []),
            "supported_directions": md.get("supported_directions"), "recommended_playback_speed": md.get("recommended_speed_range"),
            "transition_profile": md.get("transition_profile"), "interrupt_policy": md.get("interrupt", {}),
            "ball_contact": md.get("ball_contact"), "locomotion": md.get("locomotion"),
            "validation_status": final.get("final_status", py.get("python_validation", {}).get("status", "NOT_RUN")),
            "python_validation": py.get("python_validation", {}).get("status"), "godot_validation": gstat,
            "visual_review_status": "PENDING_OWNER_REVIEW", "quality_status": c["quality_status"],
            "version": 3 if "Module 08.2" in str(md.get("generator", "")) else (2 if "Module 08.1" in str(md.get("generator", "")) else 1),
            "content_hash": hashlib.sha256(p.read_bytes()).hexdigest(), "spec_sha256": md.get("spec_sha256")}


def write_registry(specs: list) -> dict:
    rig = A.Rig()
    entries = []
    support = []
    if VERSION >= 3:          # Module 08.2: Golden Six candidate on top of the frozen Module 08.1 library
        v2reg = json.loads((REG / "football_animation_registry_v2.json").read_text())
        golden = {x["motion_id"]: x for x in specs}
        for e2 in v2reg["animations"]:
            mid = e2["animation_id"]
            if mid in golden:
                e = _entry(golden[mid], clip_path(golden[mid]), RES, RT, rig)
                e["version"] = 3
                e["golden_scope"] = True
                e["baseline_v2_entry"] = {"source_clip": e2["source_clip"], "content_hash": e2["content_hash"]}
            else:
                e = json.loads(json.dumps(e2))
                e["golden_scope"] = mid == "idle"
                e["frozen_at"] = "Module 08 (v1, carried over)" if mid == "idle" else "Module 08.1 (v2)"
                gsv = ROOT / "review/module08_2/golden_six_validation.json"
                if mid == "idle" and gsv.exists():   # Golden gate verdict, never the carried-over Module 08 status (spec: no automatic exemption)
                    e["validation_status_module08"] = e.get("validation_status")
                    e["validation_status"] = json.loads(gsv.read_text())["clips"]["idle"]["final_status"]
            entries.append(e)
        for e2 in v2reg.get("supporting", []):
            e = json.loads(json.dumps(e2))
            e["frozen_at"] = "Module 08.1 (v2)"
            support.append(e)
    elif VERSION >= 2:
        carry = json.loads(SPECS.read_text()).get("carry_over", {})
        v1specs = {x["motion_id"]: x for x in json.loads((ROOT / "assets/animations/football/motion_specifications.json").read_text())["motions"]}
        byid = {x["motion_id"]: x for x in specs}
        order = [x["motion_id"] for x in json.loads((ROOT / "assets/animations/football/motion_specifications.json").read_text())["motions"]]
        for mid in order:
            if mid in carry:          # Module 08 clip kept byte-identical (v1 paths, v1 reports)
                e = _entry(v1specs[mid], ROOT / "assets/animations/football" / _category_dir(v1specs[mid]["category"]) / f"{mid}.json",
                           ROOT / "tests/animation/results/football", "assets/animations/runtime/football", rig)
                if e:
                    e["carried_over_from"] = "Module 08 (v1)"
                    e["carry_over_reason"] = carry[mid]
                    entries.append(e)
            elif mid in byid:
                e = _entry(byid[mid], clip_path(byid[mid]), RES, RT, rig)
                if e:
                    entries.append(e)
        for sp in specs:
            if sp.get("supporting"):
                e = _entry(sp, clip_path(sp), RES, RT, rig)
                if e:
                    e["supporting_for"] = sp.get("supporting")
                    support.append(e)
    else:
        for s in specs:
            e = _entry(s, clip_path(s), RES, RT, rig)
            if e:
                entries.append(e)
    doc = {"schema": "huyen_thoai_fc.football_animation_registry", "schema_version": 1, "library": "Football Animation Library V1", "rig_family_id": "base_body_v2",
           "rig_signature": rig.signature, "action_mapping": "assets/animations/registry/football_action_mapping.json",
           "transition_profiles": "assets/animations/registry/animation_transition_profiles.json",
           "foot_contact_definition": "assets/animations/rig/foot_contact_definition.json", "ball_contact_definition": "assets/animations/rig/ball_contact_definition.json",
           "motion_specifications": str(SPECS.relative_to(ROOT)), "count": len(entries), "animations": entries,
           "rule": "the ONLY list of football animation paths; runtime (FootballAnimLibrary) and tools read this file"}
    if VERSION >= 3:
        tp = json.loads((REG / "animation_transition_profiles_v2.json").read_text())
        tp["schema_version"] = 3
        tp["module"] = "Module 08.2 (candidate): Module 08.1 profiles unchanged + Golden Six transition profiles (first match wins)"
        tp["golden_rule"] = ("golden_* profiles match ONLY Golden Six animation ids (never a category token), so every transition of a frozen "
                             "clip resolves exactly as in Module 08.1. Opt-in keys: ground_policy ground_aware_v3 (baked, smoothed correction "
                             "envelope), phase_sync (source advanced at the destination cycle rate), dest_window [a, b] s (destination start "
                             "chosen by leg-pose match; the action's ball contact lies after b)")
        tp["profiles"] = GOLDEN_TRANSITIONS + tp["profiles"]
        (REG / "animation_transition_profiles_v3.json").write_text(json.dumps(tp, indent=1) + "\n")
        doc.update({"schema_version": 3, "library": "Football Animation Library V1.2 (Module 08.2 Golden Six candidate)",
                    "transition_profiles": "assets/animations/registry/animation_transition_profiles_v3.json",
                    "baseline_registry": "assets/animations/registry/football_animation_registry_v2.json (Module 08.1, unchanged)",
                    "golden_six": ["idle", "walk", "run", "sprint", "short_pass", "normal_shot"],
                    "frozen_rule": "24 main clips + gk_recover point at the Module 08.1 v2 files (byte-identical, hash manifest "
                                   "review/module08_2/frozen_clip_manifest.json); idle points at the Module 08 v1 file",
                    "supporting_count": len(support), "supporting": support,
                    "supporting_rule": "supporting clips (e.g. gk_recover) complete a transition of a main clip; they are NOT part of the 30-clip main library"})
    elif VERSION >= 2:
        tp = json.loads(json.dumps(TRANSITIONS))
        tp["schema_version"] = 2
        tp["module"] = "Module 08.1 (candidate): Module 08 profiles + goalkeeper recovery chain (TD-33)"
        for pr in tp["profiles"]:
            if pr["id"] == "dive_recovery":
                pr.update({"from": "gk_dive", "to": "gk_recover", "blend_seconds": 0.05,
                           "note": "gk_recover starts at the exact gk_dive end pose (supporting clip); no snap to the ready pose"})
        tp["profiles"].insert(0, {"id": "recovery_to_ready", "from": "gk_recover", "to": "gk_ready|idle", "blend_seconds": 0.05, "ground_policy": "ground_aware",
                                  "phase_match": False, "event_ownership": "target", "note": "gk_recover ends at the exact gk_ready start pose"})
        tp["recovery_chains"] = {"gk_dive": ["gk_recover", "gk_ready"]}
        (REG / "animation_transition_profiles_v2.json").write_text(json.dumps(tp, indent=1) + "\n")
        doc["transition_profiles"] = "assets/animations/registry/animation_transition_profiles_v2.json"
        doc.update({"schema_version": 2, "library": "Football Animation Library V1.1 (Module 08.1 candidate)",
                    "baseline_registry": "assets/animations/registry/football_animation_registry.json (Module 08, unchanged)",
                    "supporting_count": len(support), "supporting": support,
                    "supporting_rule": "supporting clips (e.g. gk_recover) complete a transition of a main clip; they are NOT part of the 30-clip main library"})
    (REG / REG_NAME).write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    return doc


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["build", "registry"])
    ap.add_argument("--only")
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--version", type=int, default=1)
    a = ap.parse_args()
    use_version(a.version)
    specs = json.loads(SPECS.read_text())["motions"]
    if a.version < 2:
        write_definitions(specs)
    if a.cmd == "build":
        todo = [s for s in specs if not a.only or s["motion_id"] in a.only.split(",")]
        with ProcessPoolExecutor(a.jobs, initializer=use_version, initargs=(a.version,)) as ex:
            for r in ex.map(build_one, todo):
                print(json.dumps(r))
    doc = write_registry(specs)
    print("registry:", doc["count"], "animations")
    return 0


if __name__ == "__main__":
    sys.exit(main())
