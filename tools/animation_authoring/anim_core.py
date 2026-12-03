#!/usr/bin/env python3
"""Module 07 - canonical animation data model (Python side): schema validation, deterministic serialization,
evaluation, pure FK, basic two-bone IK, authoring helpers. The Godot runtime (scripts/animation/*.gd) implements the
same rules; tests/animation compares both (parity E41).

Conventions (ANIMATION_DATA_SCHEMA.md):
  rotation tracks : "rotation_delta_degrees" - Bone2D local rotation = rest_rotation + delta (raw, NOT anatomical);
                    the joint limits in skeleton_definition.json use the same unit, so no conversion layer exists.
                    anatomical helpers: anat = raw * anatomical_motion_sign.
  position tracks : "position_delta_px" [x, y] - only bones allowed by the rig profile (root = visual root offset).
  time            : seconds (float). authoring_fps is only the editing grid / sampling convention.
  space           : character-local, +X right, +Y down, origin = ground anchor (Character Origin).
  missing tracks  : rest-relative identity (0 deg / [0,0]); never inherited from the previous frame.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MD = ROOT / "assets/characters/base/metadata"
PROFILE_PATH = ROOT / "assets/animations/rig/base_body_v2_rig_profile.json"
SCHEMA_ID = "huyen_thoai_fc.animation_clip"
SCHEMA_VERSION = 1
POSE_SCHEMA_ID = "huyen_thoai_fc.animation_pose"
INTERP = ("step", "linear", "smooth")
LOOP_MODES = ("loop", "once")
ROOT_MODES = ("in_place",)
CATEGORIES = ("probe", "locomotion", "action", "idle", "transition", "test", "ball_control", "passing", "shooting", "defending", "aerial", "reaction",
              "goalkeeper")   # Module 08 football categories
QUALITY = ("DRAFT", "VALIDATED", "NEEDS_REVIEW", "REJECTED", "APPROVED")
TRACK_TYPES = ("rotation_delta_degrees", "position_delta_px", "scale")
TOP_FIELDS = ("schema", "schema_version", "animation_id", "animation_name", "category", "rig_family_id", "compatible_rig_version", "rig_signature",
              "duration_seconds", "authoring_fps", "loop_mode", "root_motion_mode", "quality_status", "tracks", "events", "metadata")
REQUIRED = ("schema", "schema_version", "animation_id", "rig_family_id", "compatible_rig_version", "rig_signature", "duration_seconds",
            "authoring_fps", "loop_mode", "root_motion_mode", "tracks", "events")
IK_CHAINS = {"arm_near": ("upper_arm_near", "forearm_near", "hand_near"), "arm_far": ("upper_arm_far", "forearm_far", "hand_far"),
             "leg_near": ("thigh_near", "shin_near", "foot_near"), "leg_far": ("thigh_far", "shin_far", "foot_far")}
EPS_T = 1e-6


# ----------------------------------------------------------------------------- rig
class Rig:
    """Accepted rig (Module 06.2) seen by the animation system: bones, parents, rest locals, limits, profile policy."""

    def __init__(self, profile_path: Path = PROFILE_PATH):
        sd = json.loads((MD / "skeleton_definition.json").read_text())
        self.sdef = sd
        self.bones = [b["id"] for b in sd["bones"]]
        self.parent = {b["id"]: b["parent_id"] for b in sd["bones"]}
        self.rest_rot = {b["id"]: float(b["local_rotation_rad"]) for b in sd["bones"]}
        self.rest_pos = {b["id"]: (float(b["local_position"][0]), float(b["local_position"][1])) for b in sd["bones"]}
        self.limits = sd["joint_limits"]["bones"]
        self.sign = {b: int(self.limits.get(b, {}).get("anatomical_motion_sign", 1)) for b in self.bones}
        self.children = {b: [c for c in self.bones if self.parent[c] == b] for b in self.bones}
        rest_g = self.globals({})
        # bone end in bone-local space (from the accepted landmarks): used for drawing / ground contact
        self.end_local = {}
        for b in sd["bones"]:
            g = rest_g[b["id"]]
            self.end_local[b["id"]] = inv_apply(g, b["character_end"])
        self.profile = json.loads(Path(profile_path).read_text()) if Path(profile_path).exists() else None

    @staticmethod
    def signature_of(sd: dict) -> str:
        s = "|".join(f"{b['id']}:{b['parent_id']}:{float(b['local_rotation_rad']):.9f}:{float(b['local_position'][0]):.6f},{float(b['local_position'][1]):.6f}"
                     for b in sd["bones"])
        return hashlib.sha256(s.encode()).hexdigest()

    @property
    def signature(self) -> str:
        return self.signature_of(self.sdef)

    # ---- FK (pure, mirrors BonePoseController: local = Transform2D(rest_rot + delta, rest_origin + pos_delta))
    def globals(self, rot_deg: dict, pos_px: dict | None = None) -> dict:
        pos_px = pos_px or {}
        out = {}
        for b in self.bones:
            o = self.rest_pos[b]
            d = pos_px.get(b)
            if d is not None:
                o = (o[0] + d[0], o[1] + d[1])
            loc = mat(self.rest_rot[b] + math.radians(float(rot_deg.get(b, 0.0))), o)
            p = self.parent[b]
            out[b] = loc if p is None else mul(out[p], loc)
        return out

    def joint_positions(self, rot_deg: dict, pos_px: dict | None = None) -> dict:
        g = self.globals(rot_deg, pos_px)
        return {b: {"start": (g[b][0][2], g[b][1][2]), "end": apply(g[b], self.end_local[b])} for b in self.bones}

    # ---- limits
    def classify_bone(self, b: str, deg: float) -> str:
        lim = self.limits.get(b, {})
        if lim.get("type") == "unlimited" or "soft_deg" not in lim:
            return "PRODUCTION"
        lo, hi = lim["soft_deg"]
        slo, shi = lim["stress_deg"]
        if lo - 1e-6 <= deg <= hi + 1e-6:
            return "PRODUCTION"
        if slo - 1e-6 <= deg <= shi + 1e-6:
            return "STRESS"
        return "INVALID"

    def classify_pose(self, rot_deg: dict) -> tuple:
        worst, per = "PRODUCTION", {}
        order = {"PRODUCTION": 0, "STRESS": 1, "INVALID": 2}
        for b, v in rot_deg.items():
            c = self.classify_bone(b, v)
            if c != "PRODUCTION":
                per[b] = c
            if order[c] > order[worst]:
                worst = c
        return worst, per

    def anat_to_raw(self, b: str, anat_deg: float) -> float:
        return float(anat_deg) * self.sign.get(b, 1)

    def raw_to_anat(self, b: str, raw_deg: float) -> float:
        return float(raw_deg) * self.sign.get(b, 1)

    def translation_policy(self, b: str):
        return (self.profile or {}).get("translation_policy", {}).get(b)


def mat(rot: float, o) -> list:
    c, s = math.cos(rot), math.sin(rot)
    return [[c, -s, float(o[0])], [s, c, float(o[1])]]


def mul(a: list, b: list) -> list:
    return [[a[0][0] * b[0][0] + a[0][1] * b[1][0], a[0][0] * b[0][1] + a[0][1] * b[1][1], a[0][0] * b[0][2] + a[0][1] * b[1][2] + a[0][2]],
            [a[1][0] * b[0][0] + a[1][1] * b[1][0], a[1][0] * b[0][1] + a[1][1] * b[1][1], a[1][0] * b[0][2] + a[1][1] * b[1][2] + a[1][2]]]


def apply(m: list, p) -> tuple:
    return (m[0][0] * p[0] + m[0][1] * p[1] + m[0][2], m[1][0] * p[0] + m[1][1] * p[1] + m[1][2])


def inv_apply(m: list, p) -> tuple:
    x, y = p[0] - m[0][2], p[1] - m[1][2]
    det = m[0][0] * m[1][1] - m[0][1] * m[1][0]
    return ((m[1][1] * x - m[0][1] * y) / det, (-m[1][0] * x + m[0][0] * y) / det)


def wrap_pi(a: float) -> float:
    return (a + math.pi) % (2 * math.pi) - math.pi


# ----------------------------------------------------------------------------- profile
def build_profile() -> dict:
    """Generated rig profile (animation-side policy only; the accepted rig itself is not modified)."""
    sd = json.loads((MD / "skeleton_definition.json").read_text())
    return {
        "schema": "huyen_thoai_fc.animation_rig_profile", "schema_version": 1,
        "rig_family_id": sd["character_id"], "skeleton_id": sd["skeleton_id"], "body_base_id": sd["body_base_id"], "compatible_rig_version": "06.2",
        "accepted_commit": "c8a0df29989ffe59db5273d3803b8b17f1453454",
        "rig_signature": Rig.signature_of(sd), "signature_rule": "sha256('|'.join(f'{id}:{parent}:{rest_rot:.9f}:{x:.6f},{y:.6f}'))",
        "bones": [{"id": b["id"], "parent_id": b["parent_id"]} for b in sd["bones"]],
        "rotation_unit": "degrees, delta relative to the Bone2D rest rotation (same unit as skeleton_definition.joint_limits)",
        "limits_source": "skeleton_definition.json joint_limits (soft = PRODUCTION, stress = STRESS, beyond = INVALID); never widened here",
        "translation_policy": {"root": {"x_px": [-40.0, 40.0], "y_px": [-140.0, 80.0],
                                        "meaning": "visual root offset (bounce, weight shift, jump); never the gameplay position; in-place loops must return to the start value"}},
        "scale_policy": {}, "scale_note": "no bone may be scaled in schema v1 (bone length / proportions are part of the accepted rig)",
        "ik_chains": {k: list(v) for k, v in IK_CHAINS.items()},
        "ground": {"y_px": 0.0, "contact_tolerance_px": 4.0, "penetration_tolerance_px": 2.0,
                   "contact_points": {"near": ["foot_near", "toe_near"], "far": ["foot_far", "toe_far"]}},
        "accepted_limitations_06_2": "review/module06_2/USER_ACCEPTANCE.md",
    }


# ----------------------------------------------------------------------------- serialization
def _round(x):
    if isinstance(x, float):
        r = round(x, 6)
        return 0.0 if r == 0 else r
    if isinstance(x, list):
        return [_round(v) for v in x]
    if isinstance(x, dict):
        return {k: _round(v) for k, v in x.items()}
    return x


def canonical(clip: dict) -> dict:
    """stable ordering: top-level fields in TOP_FIELDS order (unknown ones after, sorted), tracks by bone order of the rig,
    track types sorted, keys by time, events by (time, id)."""
    c = copy.deepcopy(clip)
    out = {k: c[k] for k in TOP_FIELDS if k in c}
    for k in sorted(k for k in c if k not in TOP_FIELDS):
        out[k] = c[k]
    for k in ("schema_version", "authoring_fps"):          # integral fields stay integers (Godot's JSON parser returns floats)
        if isinstance(out.get(k), float) and out[k].is_integer():
            out[k] = int(out[k])
    tr = out.get("tracks", {})
    rig_order = [b["id"] for b in json.loads((MD / "skeleton_definition.json").read_text())["bones"]]
    order = {b: i for i, b in enumerate(rig_order)}
    if isinstance(tr, dict):
        out["tracks"] = {b: {t: sorted([{k: kk[k] for k in sorted(kk)} for kk in tr[b][t]], key=lambda kk: kk.get("time_seconds", 0))
                             for t in sorted(tr[b])} for b in sorted(tr, key=lambda b: (order.get(b, 999), b))}
    if isinstance(out.get("events"), list):
        out["events"] = sorted([{k: e[k] for k in sorted(e)} for e in out["events"]], key=lambda e: (e.get("time_seconds", 0), e.get("event_id", "")))
    if isinstance(out.get("metadata"), dict):
        out["metadata"] = {k: out["metadata"][k] for k in sorted(out["metadata"])}
    return _round(out)


def dumps(clip: dict) -> str:
    return json.dumps(canonical(clip), indent=1, ensure_ascii=False, allow_nan=False) + "\n"


def save(clip: dict, path: Path) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(dumps(clip))


def load(path: Path) -> dict:
    return json.loads(Path(path).read_text())


# ----------------------------------------------------------------------------- evaluation
def _seg_u(interp: str, u: float) -> float:
    u = min(max(u, 0.0), 1.0)                      # t within EPS before a key must not extrapolate the next segment
    if interp == "step":
        return 0.0
    if interp == "smooth":
        return u * u * (3.0 - 2.0 * u)            # cubic Hermite, zero tangents: monotonic, never overshoots
    return u


def eval_keys(keys: list, t: float):
    """keys sorted by time; value float or [x, y]. Before first / after last key: hold."""
    if not keys:
        return None
    if t <= keys[0]["time_seconds"] + EPS_T:
        return keys[0]["value"]
    if t >= keys[-1]["time_seconds"] - EPS_T:
        return keys[-1]["value"]
    for a, b in zip(keys, keys[1:]):
        if a["time_seconds"] - EPS_T <= t < b["time_seconds"] - EPS_T:
            span = b["time_seconds"] - a["time_seconds"]
            u = _seg_u(a.get("interpolation", "linear"), (t - a["time_seconds"]) / span if span > 0 else 0.0)
            if isinstance(a["value"], list):
                return [a["value"][i] + (b["value"][i] - a["value"][i]) * u for i in range(len(a["value"]))]
            return a["value"] + (b["value"] - a["value"]) * u
    return keys[-1]["value"]


def evaluate(clip: dict, t: float) -> dict:
    """-> {"rotation_delta_degrees": {bone: deg}, "position_delta_px": {bone: [x, y]}}; time clamped to [0, duration]."""
    t = min(max(float(t), 0.0), float(clip["duration_seconds"]))
    rot, pos = {}, {}
    for b, tr in clip.get("tracks", {}).items():
        if tr.get("rotation_delta_degrees"):
            rot[b] = float(eval_keys(sorted(tr["rotation_delta_degrees"], key=lambda k: k["time_seconds"]), t))
        if tr.get("position_delta_px"):
            pos[b] = [float(v) for v in eval_keys(sorted(tr["position_delta_px"], key=lambda k: k["time_seconds"]), t)]
    return {"rotation_delta_degrees": rot, "position_delta_px": pos}


def evaluate_frame(clip: dict, frame: int) -> dict:
    return evaluate(clip, frame / float(clip["authoring_fps"]))


def sample_times(clip: dict, subframes: int = 2) -> list:
    """all authoring frames + every key time + `subframes` interior points per frame interval (continuous validation)"""
    d, fps = float(clip["duration_seconds"]), float(clip["authoring_fps"])
    n = int(math.floor(d * fps + 1e-9))
    ts = {round(i / fps, 6) for i in range(n + 1)} | {round(d, 6)}
    for tr in clip.get("tracks", {}).values():
        for keys in tr.values():
            for k in keys:
                if isinstance(k, dict) and isinstance(k.get("time_seconds"), (int, float)) and 0 <= k["time_seconds"] <= d:
                    ts.add(round(float(k["time_seconds"]), 6))
    base = sorted(ts)
    for a, b in zip(base, base[1:]):
        for s in range(1, subframes + 1):
            ts.add(round(a + (b - a) * s / (subframes + 1), 6))
    return sorted(ts)


# ----------------------------------------------------------------------------- validation
def _err(lst, code, msg, path=""):
    lst.append({"code": code, "message": msg, "path": path})


def _finite(v) -> bool:
    if isinstance(v, bool):
        return False
    if isinstance(v, (int, float)):
        return math.isfinite(v)
    if isinstance(v, list):
        return all(_finite(x) for x in v)
    return False


def validate(clip, rig: Rig | None = None, subframes: int = 2) -> dict:
    """Schema + rig compatibility + limits (keys AND interpolated samples) + loop/root/events. Never modifies the clip."""
    rig = rig or Rig()
    E, W = [], []
    if not isinstance(clip, dict):
        _err(E, "E_NOT_OBJECT", "clip must be a JSON object")
        return {"status": "REJECTED", "errors": E, "warnings": W}
    for k in REQUIRED:
        if k not in clip:
            _err(E, "E_MISSING_FIELD", f"missing field '{k}'", k)
    for k in clip:
        if k not in TOP_FIELDS:
            _err(W, "W_UNKNOWN_FIELD", f"unknown top-level field '{k}' (kept, ignored)", k)
    if clip.get("schema") not in (None, SCHEMA_ID):
        _err(E, "E_SCHEMA", f"schema must be '{SCHEMA_ID}'", "schema")
    if "schema_version" in clip and clip["schema_version"] != SCHEMA_VERSION:
        _err(E, "E_SCHEMA_VERSION", f"unsupported schema_version {clip['schema_version']!r} (supported: {SCHEMA_VERSION})", "schema_version")
    prof = rig.profile or build_profile()
    if "rig_family_id" in clip and clip["rig_family_id"] != prof["rig_family_id"]:
        _err(E, "E_RIG_FAMILY", f"rig_family_id {clip['rig_family_id']!r} != {prof['rig_family_id']!r}", "rig_family_id")
    if "rig_signature" in clip and clip["rig_signature"] != rig.signature:
        _err(E, "E_RIG_SIGNATURE", "rig_signature does not match the accepted rig (bones / parents / rest transforms changed)", "rig_signature")
    d = clip.get("duration_seconds")
    if "duration_seconds" in clip and (not _finite(d) or d <= 0 or d > 60):
        _err(E, "E_DURATION", f"duration_seconds must be finite, > 0 and <= 60 (got {d!r})", "duration_seconds")
        d = None
    if "authoring_fps" in clip and clip["authoring_fps"] not in (24, 30, 60):
        _err(E, "E_FPS", f"authoring_fps must be 24, 30 or 60 (got {clip['authoring_fps']!r})", "authoring_fps")
    if "loop_mode" in clip and clip["loop_mode"] not in LOOP_MODES:
        _err(E, "E_LOOP_MODE", f"loop_mode must be one of {LOOP_MODES}", "loop_mode")
    if "root_motion_mode" in clip and clip["root_motion_mode"] not in ROOT_MODES:
        _err(E, "E_ROOT_MODE", f"root_motion_mode must be one of {ROOT_MODES} in Module 07", "root_motion_mode")
    if clip.get("quality_status") not in (None,) + QUALITY:
        _err(E, "E_QUALITY", f"quality_status must be one of {QUALITY}", "quality_status")
    if clip.get("quality_status") == "APPROVED" and not (clip.get("metadata") or {}).get("approval_record"):
        _err(E, "E_APPROVED_WITHOUT_RECORD", "APPROVED requires metadata.approval_record (owner acceptance); validators never set it", "quality_status")
    if "category" in clip and clip["category"] not in CATEGORIES:
        _err(W, "W_CATEGORY", f"unknown category {clip['category']!r}", "category")
    tracks = clip.get("tracks", {})
    if not isinstance(tracks, dict):
        _err(E, "E_TRACKS", "tracks must be an object {bone_id: {track_type: [keys]}}", "tracks")
        tracks = {}
    for b, tr in tracks.items():
        if b not in rig.bones:
            _err(E, "E_UNKNOWN_BONE", f"unknown bone '{b}'", f"tracks.{b}")
            continue
        if not isinstance(tr, dict):
            _err(E, "E_TRACK_TYPE", "bone track must be an object", f"tracks.{b}")
            continue
        for tt, keys in tr.items():
            p = f"tracks.{b}.{tt}"
            if tt not in TRACK_TYPES:
                _err(E, "E_TRACK_TYPE", f"invalid track type '{tt}'", p)
                continue
            if tt == "scale":
                _err(E, "E_SCALE_NOT_ALLOWED", f"scale tracks are not allowed for '{b}' (rig proportions are fixed)", p)
                continue
            pol = rig.translation_policy(b) if tt == "position_delta_px" else None
            if tt == "position_delta_px" and pol is None:
                _err(E, "E_TRANSLATION_NOT_ALLOWED", f"translation is not allowed for '{b}' (only {list((prof.get('translation_policy') or {}).keys())})", p)
                continue
            if not isinstance(keys, list) or not keys:
                _err(E, "E_EMPTY_TRACK", "track must be a non-empty list of keys", p)
                continue
            seen = set()
            for i, k in enumerate(keys):
                kp = f"{p}[{i}]"
                if not isinstance(k, dict) or "time_seconds" not in k or "value" not in k:
                    _err(E, "E_KEY", "key must be {time_seconds, value, interpolation}", kp)
                    continue
                tsec, v = k["time_seconds"], k["value"]
                if not _finite(tsec):
                    _err(E, "E_NONFINITE", "time_seconds is not a finite number", kp)
                    continue
                if tsec < 0:
                    _err(E, "E_NEG_TIME", f"negative time {tsec}", kp)
                if d is not None and tsec > d + EPS_T:
                    _err(E, "E_TIME_OUT_OF_RANGE", f"time {tsec} > duration {d}", kp)
                tk = round(float(tsec), 6)
                if tk in seen:
                    _err(E, "E_DUPLICATE_KEY", f"duplicate key at t={tsec}", kp)
                seen.add(tk)
                if k.get("interpolation", "linear") not in INTERP:
                    _err(E, "E_BAD_INTERP", f"interpolation {k.get('interpolation')!r} not in {INTERP}", kp)
                if tt == "rotation_delta_degrees":
                    if not _finite(v) or isinstance(v, list):
                        _err(E, "E_NONFINITE", "rotation value must be a finite number (degrees)", kp)
                        continue
                    c = rig.classify_bone(b, float(v))
                    if c == "INVALID":
                        _err(E, "E_LIMIT_INVALID", f"{b} {v:.2f} deg is beyond the stress limit {rig.limits[b].get('stress_deg')}", kp)
                    elif c == "STRESS":
                        _err(W, "W_LIMIT_STRESS", f"{b} {v:.2f} deg is in the STRESS range (soft {rig.limits[b].get('soft_deg')})", kp)
                else:
                    if not (isinstance(v, list) and len(v) == 2 and _finite(v)):
                        _err(E, "E_NONFINITE", "position value must be [x, y] finite px", kp)
                        continue
                    if not (pol["x_px"][0] <= v[0] <= pol["x_px"][1] and pol["y_px"][0] <= v[1] <= pol["y_px"][1]):
                        _err(E, "E_TRANSLATION_RANGE", f"{b} offset {v} outside {pol['x_px']}x{pol['y_px']} px", kp)
            ks = sorted([k for k in keys if isinstance(k, dict) and _finite(k.get("time_seconds")) and _finite(k.get("value"))
                         and not (tt == "rotation_delta_degrees" and isinstance(k.get("value"), list))], key=lambda k: k["time_seconds"])
            if tt == "rotation_delta_degrees":
                for a, bb in zip(ks, ks[1:]):
                    if abs(bb["value"] - a["value"]) > 180:
                        _err(W, "W_LONG_ROTATION", f"{b}: {a['value']} -> {bb['value']} deg rotates more than 180 deg between keys", p)
    evs = clip.get("events", [])
    if not isinstance(evs, list):
        _err(E, "E_EVENT", "events must be a list", "events")
        evs = []
    seen_ev = set()
    for i, e in enumerate(evs):
        p = f"events[{i}]"
        if not isinstance(e, dict) or not isinstance(e.get("event_id"), str) or not e.get("event_id"):
            _err(E, "E_EVENT", "event needs a non-empty string event_id", p)
            continue
        t = e.get("time_seconds")
        if not _finite(t) or t < 0 or (d is not None and t > d + EPS_T):
            _err(E, "E_EVENT_TIME", f"event time {t!r} outside [0, duration]", p)
            continue
        if e.get("bone_id") is not None and e["bone_id"] not in rig.bones:
            _err(E, "E_EVENT_BONE", f"event bone '{e['bone_id']}' unknown", p)
        if "payload" in e and not isinstance(e["payload"], dict):
            _err(E, "E_EVENT_PAYLOAD", "payload must be an object", p)
        key = (e["event_id"], round(float(t), 6))
        if key in seen_ev:
            _err(E, "E_EVENT_DUPLICATE", f"duplicate event {e['event_id']} at {t}", p)
        seen_ev.add(key)
        if clip.get("loop_mode") == "loop" and d is not None and abs(t - d) <= EPS_T:
            _err(E, "E_EVENT_LOOP_END", "loop clip: put the event at 0.0, not at duration (would fire twice per cycle boundary)", p)
    samples = {}
    if not E and d is not None:
        samples = continuity(clip, rig, subframes)
        for c in samples.pop("errors"):
            E.append(c)
        for c in samples.pop("warnings"):
            W.append(c)
    status = "REJECTED" if E else ("NEEDS_REVIEW" if W else "VALIDATED")
    return {"status": status, "errors": E, "warnings": W, "samples": samples}


def continuity(clip: dict, rig: Rig, subframes: int = 2) -> dict:
    """continuous validation: limit class of every sample (frames + key boundaries + subframes), loop continuity, root behaviour"""
    E, W = [], []
    ts = sample_times(clip, subframes)
    per, cls_count = [], {"PRODUCTION": 0, "STRESS": 0, "INVALID": 0}
    for t in ts:
        ev = evaluate(clip, t)
        c, bad = rig.classify_pose(ev["rotation_delta_degrees"])
        cls_count[c] += 1
        if c != "PRODUCTION":
            per.append({"time_seconds": round(t, 6), "class": c, "bones": bad})
    if cls_count["INVALID"]:
        f = next(p for p in per if p["class"] == "INVALID")
        _err(E, "E_SAMPLE_INVALID", f"{cls_count['INVALID']} samples beyond stress limits (first t={f['time_seconds']} {f['bones']})", "samples")
    if cls_count["STRESS"]:
        f = next(p for p in per if p["class"] == "STRESS")
        _err(W, "W_SAMPLE_STRESS", f"{cls_count['STRESS']} samples in the STRESS range (first t={f['time_seconds']} {f['bones']}) - not production", "samples")
    d = float(clip["duration_seconds"])
    a, b = evaluate(clip, 0.0), evaluate(clip, d)
    loop_rot = max([abs(a["rotation_delta_degrees"].get(k, 0.0) - b["rotation_delta_degrees"].get(k, 0.0))
                    for k in set(a["rotation_delta_degrees"]) | set(b["rotation_delta_degrees"])] or [0.0])
    loop_pos = max([max(abs(x - y) for x, y in zip(a["position_delta_px"].get(k, [0, 0]), b["position_delta_px"].get(k, [0, 0])))
                    for k in set(a["position_delta_px"]) | set(b["position_delta_px"])] or [0.0])
    # velocity discontinuity at the loop seam: compare the first and last frame-step velocities (deg/s)
    h = 1.0 / float(clip["authoring_fps"])
    v0 = evaluate(clip, min(h, d))["rotation_delta_degrees"]
    v1 = evaluate(clip, max(d - h, 0))["rotation_delta_degrees"]
    seam_v = max([abs((v0.get(k, 0.0) - a["rotation_delta_degrees"].get(k, 0.0)) / h - (b["rotation_delta_degrees"].get(k, 0.0) - v1.get(k, 0.0)) / h)
                  for k in set(v0) | set(v1)] or [0.0])
    root = []
    for t in ts:
        p = evaluate(clip, t)["position_delta_px"].get("root")
        if p:
            root.append(p)
    root_drift = [b["position_delta_px"].get("root", [0, 0])[i] - a["position_delta_px"].get("root", [0, 0])[i] for i in range(2)]
    if clip.get("loop_mode") == "loop":
        if loop_rot > 0.01 or loop_pos > 0.01:
            _err(E, "E_LOOP_DISCONTINUITY", f"loop clip: first/last pose differ (rotation {loop_rot:.3f} deg, position {loop_pos:.3f} px)", "tracks")
        if seam_v > 360.0:
            _err(W, "W_LOOP_VELOCITY", f"velocity jump at the loop seam {seam_v:.0f} deg/s", "tracks")
    if clip.get("root_motion_mode") == "in_place" and clip.get("loop_mode") == "loop" and max(abs(x) for x in root_drift) > 0.01:
        _err(E, "E_ROOT_DRIFT", f"in-place loop accumulates root displacement {root_drift} px per cycle", "tracks.root")
    return {"errors": E, "warnings": W, "sample_count": len(ts), "classes": cls_count, "non_production_samples": per[:50],
            "loop": {"pose_delta_deg": round(loop_rot, 6), "position_delta_px": round(loop_pos, 6), "seam_velocity_jump_deg_s": round(seam_v, 3)},
            "root": {"end_minus_start_px": [round(x, 6) for x in root_drift],
                     "x_range_px": [round(min((p[0] for p in root), default=0.0), 3), round(max((p[0] for p in root), default=0.0), 3)],
                     "y_range_px": [round(min((p[1] for p in root), default=0.0), 3), round(max((p[1] for p in root), default=0.0), 3)]}}


def ground_contact(clip: dict, rig: Rig, fps: int | None = None) -> dict:
    """foot contact / lift / penetration / slide per side, sampled at the authoring frames (character space, ground y = 0)"""
    prof = rig.profile or build_profile()
    g = prof["ground"]
    fps = fps or clip["authoring_fps"]
    n = int(math.floor(clip["duration_seconds"] * fps + 1e-9))
    out = {}
    rest = rig.joint_positions({})
    for side, bones in g["contact_points"].items():
        rest_low = max(max(rest[b]["start"][1], rest[b]["end"][1]) for b in bones)
        frames = []
        for i in range(n + 1):
            ev = evaluate(clip, i / fps)
            jp = rig.joint_positions(ev["rotation_delta_degrees"], {k: tuple(v) for k, v in ev["position_delta_px"].items()})
            pts = [jp[b]["start"] for b in bones] + [jp[b]["end"] for b in bones]
            low = max(pts, key=lambda q: q[1])
            ankle = jp[bones[0]]["start"]           # slide is measured at the ankle (the lowest point can jump heel <-> toe)
            frames.append({"frame": i, "lowest_y": round(low[1], 3), "x": round(ankle[0], 3),
                           "contact": low[1] >= rest_low - g["contact_tolerance_px"], "penetration_px": round(max(0.0, low[1] - rest_low), 3)})
        stance = [c for c in (clip.get("metadata") or {}).get("ground_bake", {}).get("contacts", []) if side in c["sides"] and c["to"] - c["from"] > 1e-9]
        slide = 0.0
        if stance:            # declared stance intervals: the ankle must not move horizontally
            for c in stance:
                xs = [f["x"] for f in frames if c["from"] - 1e-9 <= f["frame"] / fps <= c["to"] + 1e-9]
                if xs:
                    slide = max(slide, max(xs) - min(xs))
        else:                 # no declaration: consecutive frames detected in contact
            run = None
            for f in frames:
                if f["contact"]:
                    if run is not None:
                        slide = max(slide, abs(f["x"] - run))
                    else:
                        run = f["x"]
                else:
                    run = None
        out[side] = {"rest_lowest_y": round(rest_low, 3), "contact_frames": sum(f["contact"] for f in frames), "lift_frames": sum(not f["contact"] for f in frames),
                     "max_penetration_px": max(f["penetration_px"] for f in frames), "max_slide_in_contact_px": round(slide, 3),
                       "slide_basis": "declared stance intervals (metadata.ground_bake)" if stance else "detected contact frames",
                     "max_lift_px": round(max(rest_low - f["lowest_y"] for f in frames), 3)}
    return out


# ----------------------------------------------------------------------------- IK
def solve_two_bone(rig: Rig, chain: str, target, rot_deg: dict, pos_px: dict | None = None, bend: str = "natural",
                   clamp_limits: bool = True) -> dict:
    """Analytic two-bone IK in character space. target = desired start of the chain's end bone (wrist / ankle).
    Returns raw deltas (degrees) for upper + lower, reachable flag, residual error (px), clamped bones. Bone lengths are never changed."""
    up, lo, end = IK_CHAINS[chain]
    pos_px = pos_px or {}
    g = rig.globals(rot_deg, pos_px)
    par = g[rig.parent[up]]
    tp = inv_apply(par, target)                              # target in the upper bone's parent space
    o = rig.rest_pos[up]
    E = rig.rest_pos[lo]                                    # elbow / knee in upper-local
    F = rig.rest_pos[end]                                   # wrist / ankle in lower-local
    le, lf = math.hypot(*E), math.hypot(*F)
    dvec = (tp[0] - o[0], tp[1] - o[1])
    dist = math.hypot(*dvec)
    dmin, dmax = abs(le - lf) + 1e-6, le + lf - 1e-6
    reachable = dmin <= dist <= dmax
    dc = min(max(dist, dmin), dmax)
    c = (dc * dc - le * le - lf * lf) / (2 * le * lf)
    c = min(max(c, -1.0), 1.0)
    angE, angF = math.atan2(E[1], E[0]), math.atan2(F[1], F[0])
    cands = []
    for sgn in (1, -1):
        phi = sgn * math.acos(c) + angE - angF
        delta = math.degrees(wrap_pi(phi - rig.rest_rot[lo]))
        cands.append(delta)
    sign = rig.sign.get(lo, 1)
    cur = float(rot_deg.get(lo, 0.0))
    lim_lo = rig.limits.get(lo, {}).get("soft_deg")
    def score(dl):
        natural = (lim_lo[0] - 1e-6 <= dl <= lim_lo[1] + 1e-6) if lim_lo else dl * sign >= -1e-6   # inside the production range
        want = natural if bend == "natural" else not natural
        return (0 if want else 1, abs(dl - cur), dl)          # deterministic tie-break
    dl = min(cands, key=score)
    phi = math.radians(dl) + rig.rest_rot[lo]
    W = (E[0] + math.cos(phi) * F[0] - math.sin(phi) * F[1], E[1] + math.sin(phi) * F[0] + math.cos(phi) * F[1])
    du = math.degrees(wrap_pi(math.atan2(dvec[1], dvec[0]) - math.atan2(W[1], W[0]) - rig.rest_rot[up]))
    clamped = {}
    if clamp_limits:
        for b in (up, lo):
            v = du if b == up else dl
            lim = rig.limits.get(b, {}).get("soft_deg")
            if lim and not (lim[0] - 1e-9 <= v <= lim[1] + 1e-9):
                nv = min(max(v, lim[0]), lim[1])
                clamped[b] = {"requested_deg": round(v, 6), "clamped_deg": nv}
                if b == up:
                    du = nv
                else:
                    dl = nv
    res_rot = dict(rot_deg)
    res_rot[up], res_rot[lo] = du, dl
    jp = rig.joint_positions(res_rot, pos_px)
    eff = jp[end]["start"]
    err = math.hypot(eff[0] - target[0], eff[1] - target[1])
    return {"chain": chain, "rotation_delta_degrees": {up: du, lo: dl}, "reachable": reachable, "error_px": err, "clamped": clamped,
            "bend": bend, "lengths_px": [le, lf], "target": list(target), "effector": list(eff)}


# ----------------------------------------------------------------------------- ground helpers (authoring)
FOOT_CHAIN = {"near": ("thigh_near", "shin_near", "foot_near", "toe_near"), "far": ("thigh_far", "shin_far", "foot_far", "toe_far")}


def ancestors(rig: Rig, b: str) -> list:
    out, p = [], rig.parent[b]
    while p is not None:
        out.append(p)
        p = rig.parent[p]
    return out


def level_foot(rig: Rig, side: str, rot: dict) -> tuple:
    """foot delta that keeps the foot's global angle at its rest angle (= minus the sum of the ancestors' deltas),
    clamped to the foot's production range. -> (delta_deg, clamped_info | None)"""
    foot = FOOT_CHAIN[side][2]
    need = -sum(float(rot.get(a, 0.0)) for a in ancestors(rig, foot))
    lo, hi = rig.limits[foot]["soft_deg"]
    v = min(max(need, lo), hi)
    return v, ({"requested_deg": round(need, 4), "clamped_deg": v} if abs(v - need) > 1e-9 else None)


def lowest_point(rig: Rig, side: str, rot: dict, pos: dict) -> float:
    jp = rig.joint_positions(rot, pos)
    return max(max(jp[b]["start"][1], jp[b]["end"][1]) for b in FOOT_CHAIN[side][2:])


def ground_snap(rig: Rig, rot: dict, pos: dict, planted: list, lift_px: float = 0.0) -> tuple:
    """root y offset that puts the lowest contact point of the given sides exactly on the rest contact line (minus lift_px
    for flight phases); x unchanged. `pos["root"]` must be the offset DECLARED by the pose (not an interpolated value).
    -> (new root offset [x, y], info)"""
    rest = rig.joint_positions({}, {})
    cur = list(pos.get("root", (0.0, 0.0)))
    dy = 0.0
    infos = {}
    for side in planted:
        rest_low = max(max(rest[b]["start"][1], rest[b]["end"][1]) for b in FOOT_CHAIN[side][2:])
        low = lowest_point(rig, side, rot, {**pos, "root": tuple(cur)})
        infos[side] = round(rest_low - low, 4)
    if infos:
        dy = min(infos.values()) - float(lift_px)   # the lowest contact foot touches (never pushed through the floor)
    pol = rig.translation_policy("root") or {"y_px": [-1e9, 1e9]}
    ny = min(max(cur[1] + dy, pol["y_px"][0]), pol["y_px"][1])
    return [cur[0], ny], {"contact": planted, "lift_px": float(lift_px), "root_dy_px": round(dy, 4), "clamped": abs(ny - (cur[1] + dy)) > 1e-9}


def bake_ground(clip: dict, contacts: list, rig: Rig | None = None, flight_lift_px: float = 0.0, fps: int | None = None) -> dict:
    """Per-frame ground baking (authoring helper, writes keys; runtime runs nothing):
      contacts = [{"from": t0, "to": t1, "sides": ["near", "far"], "level": true}]  stance intervals
      for every authoring frame (+ key times): stance feet optionally levelled (foot delta, clamped to its production range),
      root y = height that puts the lowest stance foot on the ground, then lowered/raised so NO foot penetrates; flight frames
      (no stance foot) keep every foot above the ground with flight_lift_px. The root position track is replaced (x kept)."""
    rig = rig or Rig()
    fps = fps or clip["authoring_fps"]
    d = clip["duration_seconds"]
    n = int(math.floor(d * fps + 1e-9))
    times = sorted({round(i / fps, 9) for i in range(n + 1)} | {round(d, 9)})
    rest = rig.joint_positions({}, {})
    rest_low = {side: max(max(rest[b]["start"][1], rest[b]["end"][1]) for b in FOOT_CHAIN[side][2:]) for side in FOOT_CHAIN}
    root_keys, foot_keys, log = [], {"near": [], "far": []}, {"clamped_feet": 0, "frames": len(times), "root_y_range": [1e9, -1e9], "root_x_range": [1e9, -1e9],
                                                             "x_lock_clamped_frames": 0}
    anchor_x = {}            # stance interval index -> ankle x at the interval start (x lock)
    leg_keys = {}            # IK foot lock: bone -> [(t, deg)]
    base_root = {k["time_seconds"]: k["value"] for k in clip["tracks"].get("root", {}).get("position_delta_px", [])}
    for t in times:
        ev = evaluate(clip, t)
        rot = dict(ev["rotation_delta_degrees"])
        rx = ev["position_delta_px"].get("root", [0.0, 0.0])[0]
        stance = []
        ik_locked = []
        for ci, c in enumerate(contacts):      # IK foot lock: the stance ankle stays at its rest position (two-bone IK, lengths kept)
            if c.get("ik_lock") and c["from"] - 1e-9 <= t <= c["to"] + 1e-9:
                for side in c["sides"]:
                    chain = f"leg_{side}"
                    target = rest[FOOT_CHAIN[side][2]]["start"]
                    r = solve_two_bone(rig, chain, target, rot, {"root": (0.0, 0.0)}, "natural", True)
                    rot.update(r["rotation_delta_degrees"])
                    for b, v in r["rotation_delta_degrees"].items():
                        leg_keys.setdefault(b, []).append((t, v))
                    ik_locked.append(side)
                    log["ik_lock_max_error_px"] = max(log.get("ik_lock_max_error_px", 0.0), r["error_px"])
                    log["ik_lock_clamped_frames"] = log.get("ik_lock_clamped_frames", 0) + (1 if r["clamped"] else 0)
        for c in contacts:
            if c["from"] - 1e-9 <= t <= c["to"] + 1e-9:
                for side in c["sides"]:
                    if side not in stance:
                        stance.append(side)
                    if c.get("level", True) and t not in {tt for tt, _ in foot_keys[side]}:
                        v, cl = level_foot(rig, side, rot)
                        rot[FOOT_CHAIN[side][2]] = v
                        foot_keys[side].append((t, v))
                        log["clamped_feet"] += 1 if cl else 0
        pol = rig.translation_policy("root")
        for ci, c in enumerate(contacts):           # x lock: keep the first locked stance ankle at its interval-start x via the root x offset
            if c.get("lock_x") and c["from"] - 1e-9 <= t <= c["to"] + 1e-9:
                side = c["sides"][0]
                ax = rig.joint_positions(rot, {"root": (0.0, 0.0)})[FOOT_CHAIN[side][2]]["start"][0]
                anchor_x.setdefault(ci, ax)
                want = anchor_x[ci] - ax
                rx = min(max(want, pol["x_px"][0]), pol["x_px"][1])
                log["x_lock_clamped_frames"] += 1 if abs(rx - want) > 1e-6 else 0
                break
        pos = {"root": (rx, 0.0)}
        gap = {side: rest_low[side] - lowest_point(rig, side, rot, pos) for side in FOOT_CHAIN}   # dy that puts this foot on the ground
        if stance:
            dy = min(gap[sd] for sd in stance)
        else:
            dy = min(gap.values()) - float(flight_lift_px)
        dy = min(dy, min(gap.values()))                       # never push any foot through the ground
        dy = min(max(dy, pol["y_px"][0]), pol["y_px"][1])
        root_keys.append((t, [round(rx, 6), round(dy, 6)]))
        log["root_y_range"] = [min(log["root_y_range"][0], dy), max(log["root_y_range"][1], dy)]
        log["root_x_range"] = [min(log["root_x_range"][0], rx), max(log["root_x_range"][1], rx)]
    clip["tracks"].setdefault("root", {})["position_delta_px"] = [{"time_seconds": t, "value": v, "interpolation": "linear"} for t, v in root_keys]
    def inside(t: float, spans: list) -> bool:
        return any(a - 1e-9 <= t <= b + 1e-9 for a, b in spans)
    lock_spans = [(c["from"], c["to"]) for c in contacts if c.get("ik_lock")]
    level_spans = {side: [(c["from"], c["to"]) for c in contacts if side in c["sides"] and c.get("level", True)] for side in FOOT_CHAIN}
    for b, ks in leg_keys.items():        # IK-locked leg deltas replace EVERY authored key inside the locked intervals
        tr = clip["tracks"].setdefault(b, {}).setdefault("rotation_delta_degrees", [])
        keep = [k for k in tr if not inside(k["time_seconds"], lock_spans)]
        clip["tracks"][b]["rotation_delta_degrees"] = sorted(keep + [{"time_seconds": t, "value": round(v, 6), "interpolation": "linear"} for t, v in ks],
                                                              key=lambda k: k["time_seconds"])
    for side, ks in foot_keys.items():
        if not ks:
            continue
        foot = FOOT_CHAIN[side][2]
        tr = clip["tracks"].setdefault(foot, {}).setdefault("rotation_delta_degrees", [])
        stance_times = {round(t, 9) for t, _ in ks}
        old_interp = {round(k["time_seconds"], 9): k.get("interpolation", "linear") for k in tr}
        keep = [k for k in tr if round(k["time_seconds"], 9) not in stance_times and not inside(k["time_seconds"], [sp for sp in level_spans[side] if sp[1] > sp[0]])]
        clip["tracks"][foot]["rotation_delta_degrees"] = sorted(
            keep + [{"time_seconds": t, "value": round(v, 6), "interpolation": old_interp.get(round(t, 9), "linear")} for t, v in ks],
            key=lambda k: k["time_seconds"])
    # pass 2: root height recomputed from the FINAL rotations (keys written above), so the ground constraint holds on the saved data
    rkeys = clip["tracks"]["root"]["position_delta_px"]
    pol = rig.translation_policy("root")
    for k in rkeys:
        t = k["time_seconds"]
        ev = evaluate(clip, t)
        rot = ev["rotation_delta_degrees"]
        stance = sorted({sd for c in contacts if c["from"] - 1e-9 <= t <= c["to"] + 1e-9 for sd in c["sides"]})
        pos = {"root": (k["value"][0], 0.0)}
        gap = {side: rest_low[side] - lowest_point(rig, side, rot, pos) for side in FOOT_CHAIN}
        dy = min(gap[sd] for sd in stance) if stance else min(gap.values()) - float(flight_lift_px)
        dy = min(max(min(dy, min(gap.values())), pol["y_px"][0]), pol["y_px"][1])
        k["value"] = [k["value"][0], round(dy, 6)]
    log["root_y_range"] = [round(x, 3) for x in log["root_y_range"]]
    log["root_x_range"] = [round(x, 3) for x in log["root_x_range"]]
    log["contacts"] = contacts
    log["flight_lift_px"] = flight_lift_px
    clip.setdefault("metadata", {})["ground_bake"] = log
    return log


# ----------------------------------------------------------------------------- authoring helpers
def new_clip(animation_id: str, duration: float, fps: int = 30, loop: bool = True, name: str | None = None, category: str = "probe",
             rig: Rig | None = None) -> dict:
    rig = rig or Rig()
    return {"schema": SCHEMA_ID, "schema_version": SCHEMA_VERSION, "animation_id": animation_id, "animation_name": name or animation_id,
            "category": category, "rig_family_id": (rig.profile or build_profile())["rig_family_id"], "compatible_rig_version": "06.2",
            "rig_signature": rig.signature, "duration_seconds": float(duration), "authoring_fps": int(fps),
            "loop_mode": "loop" if loop else "once", "root_motion_mode": "in_place", "quality_status": "DRAFT", "tracks": {}, "events": [], "metadata": {}}


def set_key(clip: dict, bone: str, t: float, value, track: str = "rotation_delta_degrees", interpolation: str = "linear") -> None:
    keys = clip["tracks"].setdefault(bone, {}).setdefault(track, [])
    for k in keys:
        if abs(k["time_seconds"] - t) <= EPS_T:
            k["value"], k["interpolation"] = value, interpolation
            return
    keys.append({"time_seconds": float(t), "value": value, "interpolation": interpolation})
    keys.sort(key=lambda k: k["time_seconds"])


def remove_key(clip: dict, bone: str, t: float, track: str = "rotation_delta_degrees") -> bool:
    keys = clip["tracks"].get(bone, {}).get(track, [])
    n = len(keys)
    keys[:] = [k for k in keys if abs(k["time_seconds"] - t) > EPS_T]
    if not keys and bone in clip["tracks"]:
        clip["tracks"][bone].pop(track, None)
        if not clip["tracks"][bone]:
            clip["tracks"].pop(bone)
    return len(keys) != n


def apply_pose(clip: dict, t: float, pose: dict, interpolation: str = "linear", rig: Rig | None = None, anatomical: bool = False) -> None:
    """pose = {bone: deg} (raw delta, or anatomical when anatomical=True) and optional {"root_offset_px": [x, y]}"""
    rig = rig or Rig()
    for b, v in pose.items():
        if b == "root_offset_px":
            set_key(clip, "root", t, [float(v[0]), float(v[1])], "position_delta_px", interpolation)
        else:
            set_key(clip, b, t, rig.anat_to_raw(b, v) if anatomical else float(v), "rotation_delta_degrees", interpolation)


def add_event(clip: dict, event_id: str, t: float, payload: dict | None = None, bone_id: str | None = None) -> None:
    e = {"event_id": event_id, "time_seconds": float(t)}
    if payload:
        e["payload"] = payload
    if bone_id:
        e["bone_id"] = bone_id
    clip["events"].append(e)


def retime(clip: dict, new_duration: float) -> dict:
    c = copy.deepcopy(clip)
    s = new_duration / clip["duration_seconds"]
    for tr in c["tracks"].values():
        for keys in tr.values():
            for k in keys:
                k["time_seconds"] = k["time_seconds"] * s
    for e in c["events"]:
        e["time_seconds"] *= s
    c["duration_seconds"] = float(new_duration)
    return c


def adjust_speed(clip: dict, speed: float) -> dict:
    return retime(clip, clip["duration_seconds"] / speed)


def reverse(clip: dict) -> dict:
    c = copy.deepcopy(clip)
    d = c["duration_seconds"]
    for tr in c["tracks"].values():
        for tt, keys in tr.items():
            ks = sorted(keys, key=lambda k: k["time_seconds"])
            interps = [k.get("interpolation", "linear") for k in ks]
            new = []
            for i, k in enumerate(reversed(ks)):
                # segment interpolation belongs to the left key: after reversal, the left key of a segment is the old right key
                j = len(ks) - 2 - i
                new.append({"time_seconds": d - k["time_seconds"], "value": k["value"], "interpolation": interps[j] if j >= 0 else interps[-1]})
            tr[tt] = new
    for e in c["events"]:
        e["time_seconds"] = d - e["time_seconds"]
        if c["loop_mode"] == "loop" and abs(e["time_seconds"] - d) <= EPS_T:
            e["time_seconds"] = 0.0           # loop seam: an event at duration would fire twice per cycle boundary
    c["animation_id"] = clip["animation_id"] + "_reversed"
    return c


def offset_keys(clip: dict, dt: float, wrap: bool = True) -> dict:
    c = copy.deepcopy(clip)
    d = c["duration_seconds"]
    for tr in c["tracks"].values():
        for tt in tr:
            for k in tr[tt]:
                t = k["time_seconds"] + dt
                k["time_seconds"] = (t % d if wrap else min(max(t, 0.0), d))
            tr[tt].sort(key=lambda k: k["time_seconds"])
    return c


def resample(clip: dict, fps: int | None = None, interpolation: str = "linear") -> dict:
    """bake every track at a fixed rate (exact values of the source at each sample)"""
    fps = fps or clip["authoring_fps"]
    c = copy.deepcopy(clip)
    d = c["duration_seconds"]
    n = int(math.floor(d * fps + 1e-9))
    times = [i / fps for i in range(n + 1)] + ([d] if abs(n / fps - d) > EPS_T else [])
    for b, tr in clip["tracks"].items():
        for tt in tr:
            c["tracks"][b][tt] = [{"time_seconds": t, "value": eval_keys(sorted(tr[tt], key=lambda k: k["time_seconds"]), t), "interpolation": interpolation}
                                  for t in times]
    c["authoring_fps"] = fps if fps in (24, 30, 60) else c["authoring_fps"]
    return c


def duplicate(clip: dict, new_id: str) -> dict:
    c = copy.deepcopy(clip)
    c["animation_id"], c["quality_status"] = new_id, "DRAFT"
    return c


def blend_poses(a: dict, b: dict, w: float) -> dict:
    ks = set(a) | set(b)
    out = {}
    for k in ks:
        va, vb = a.get(k), b.get(k)
        if isinstance(va, (list, tuple)) or isinstance(vb, (list, tuple)):
            va, vb = list(va or [0.0, 0.0]), list(vb or [0.0, 0.0])
            out[k] = [x + (y - x) * w for x, y in zip(va, vb)]
        else:
            va, vb = float(va or 0.0), float(vb or 0.0)
            out[k] = va + (vb - va) * w
    return out


def cyclic(clip: dict, bone: str, center: float, amplitude: float, phase: float = 0.0, keys_per_cycle: int = 8,
           interpolation: str = "smooth", anatomical: bool = False, rig: Rig | None = None) -> None:
    """one sine-like cycle over the clip (loop-safe: first == last)"""
    rig = rig or Rig()
    d = clip["duration_seconds"]
    for i in range(keys_per_cycle + 1):
        t = d * i / keys_per_cycle
        v = center + amplitude * math.sin(2 * math.pi * (i / keys_per_cycle) + phase)
        v = round(v, 6)
        set_key(clip, bone, t, rig.anat_to_raw(bone, v) if anatomical else v, interpolation=interpolation)
    k = clip["tracks"][bone]["rotation_delta_degrees"]
    k[-1]["value"] = k[0]["value"]


def alternating(clip: dict, bone_a: str, bone_b: str, center: float, amplitude: float, **kw) -> None:
    """two bones in anti-phase (e.g. thigh_near / thigh_far during a run)"""
    cyclic(clip, bone_a, center, amplitude, 0.0, **kw)
    cyclic(clip, bone_b, center, amplitude, math.pi, **kw)


def pose_sequence(clip: dict, poses: list, interpolation: str = "smooth", rig: Rig | None = None, anatomical: bool = False) -> None:
    """poses: [(time_seconds, {bone: deg, ...}), ...]; bones missing from a pose get a rest key when another pose uses them"""
    rig = rig or Rig()
    bones = sorted({b for _, p in poses for b in p})
    for t, p in poses:
        full = {b: p.get(b, [0.0, 0.0] if b == "root_offset_px" else 0.0) for b in bones}
        apply_pose(clip, t, full, interpolation, rig, anatomical)


def mirror_pose(pose: dict) -> dict:
    """NOT a facing flip: swaps near/far tracks only (documented as an authoring convenience for symmetric cycles);
    a facing flip needs a projection convention that is not verified in Module 07."""
    out = {}
    for b, v in pose.items():
        nb = b.replace("_near", "_TMP").replace("_far", "_near").replace("_TMP", "_far")
        out[nb] = v
    return out


# ----------------------------------------------------------------------------- spec -> clip (AI authoring)
def from_spec(spec: dict, rig: Rig | None = None, poses_dir: Path | None = None) -> dict:
    """Build a clip from a declarative spec (see ANIMATION_AUTHORING_API.md):
    {animation_id, duration_seconds, authoring_fps, loop, category, units: "raw"|"anatomical", interpolation,
     keys: [{time_seconds, pose: {bone: deg, root_offset_px: [x,y]} | pose_ref: "name", interpolation}],
     cycles: [{bone, center, amplitude, phase_deg, keys_per_cycle}], ik: [{time_seconds, chain, target: [x,y] | target_offset_from_rest: [dx,dy], bend}],
     events: [{event_id, time_seconds, payload, bone_id}], metadata}"""
    rig = rig or Rig()
    clip = new_clip(spec["animation_id"], spec["duration_seconds"], spec.get("authoring_fps", 30), spec.get("loop", True), spec.get("animation_name"),
                    spec.get("category", "probe"), rig)
    anat = spec.get("units", "raw") == "anatomical"
    interp = spec.get("interpolation", "smooth")
    poses = []
    for k in spec.get("keys", []):
        p = dict(k.get("pose") or {})
        if k.get("pose_ref"):
            pf = load_pose(Path(poses_dir or ROOT / "assets/animations/poses") / f"{k['pose_ref']}.json")
            p = {**pose_to_flat(pf), **p}
        poses.append((k["time_seconds"], p, k.get("interpolation", interp)))
    if poses:
        bones = sorted({b for _, p, _ in poses for b in p})
        for t, p, it in poses:
            full = {b: p.get(b, [0.0, 0.0] if b == "root_offset_px" else 0.0) for b in bones}
            apply_pose(clip, t, full, it, rig, anat)
    for c in spec.get("cycles", []):
        cyclic(clip, c["bone"], c.get("center", 0.0), c["amplitude"], math.radians(c.get("phase_deg", 0.0)), c.get("keys_per_cycle", 8),
               c.get("interpolation", interp), anat, rig)
    # per-key ground helpers: {"plant": ["far"], "root_snap": true} -> foot levelled + root height so planted feet touch the ground
    ground_log = []
    for k in spec.get("keys", []):
        g = k.get("ground")
        if not g:
            continue
        t = k["time_seconds"]
        ev = evaluate(clip, t)
        rot = dict(ev["rotation_delta_degrees"])
        declared = (k.get("pose") or {}).get("root_offset_px", [0.0, 0.0])
        pos = {kk: tuple(v) for kk, v in ev["position_delta_px"].items()}
        pos["root"] = (float(declared[0]), float(declared[1]))   # snap from the pose's own declared offset, never the interpolated one
        entry = {"time_seconds": t, "feet": {}}
        for side in g.get("plant", []):
            v, cl = level_foot(rig, side, rot)
            rot[FOOT_CHAIN[side][2]] = v
            set_key(clip, FOOT_CHAIN[side][2], t, round(v, 6), interpolation=k.get("interpolation", interp))
            entry["feet"][side] = {"foot_delta_deg": round(v, 4), "clamped": cl}
        if g.get("root_snap"):
            rp, info = ground_snap(rig, rot, pos, g.get("contact", g.get("plant", [])), g.get("lift_px", 0.0))
            set_key(clip, "root", t, [round(rp[0], 6), round(rp[1], 6)], "position_delta_px", k.get("interpolation", interp))
            entry["root"] = info
        ground_log.append(entry)
    if ground_log:
        clip.setdefault("metadata", {})["ground_helpers"] = ground_log
    for ik in spec.get("ik", []):
        t = ik["time_seconds"]
        ev = evaluate(clip, t)
        rot, pos = ev["rotation_delta_degrees"], {k: tuple(v) for k, v in ev["position_delta_px"].items()}
        if "target" in ik:
            tgt = ik["target"]
        else:
            rest = rig.joint_positions({}, {})[IK_CHAINS[ik["chain"]][2]]["start"]
            tgt = (rest[0] + ik["target_offset_from_rest"][0], rest[1] + ik["target_offset_from_rest"][1])
        r = solve_two_bone(rig, ik["chain"], tgt, rot, pos, ik.get("bend", "natural"), ik.get("clamp_limits", True))
        for b, v in r["rotation_delta_degrees"].items():
            set_key(clip, b, t, round(v, 6), interpolation=ik.get("interpolation", interp))
        if ik.get("end_orientation") == "rest" and ik["chain"].startswith("leg_"):
            rot2 = dict(rot)
            rot2.update(r["rotation_delta_degrees"])
            v, cl = level_foot(rig, ik["chain"].split("_")[1], rot2)
            set_key(clip, IK_CHAINS[ik["chain"]][2], t, round(v, 6), interpolation=ik.get("interpolation", interp))
            r["clamped"] = {**r["clamped"], **({"foot_level": cl} if cl else {})}
        clip.setdefault("metadata", {}).setdefault("ik_bakes", []).append(
            {"time_seconds": t, "chain": ik["chain"], "target": [round(x, 4) for x in tgt], "reachable": r["reachable"],
             "error_px": round(r["error_px"], 4), "clamped": r["clamped"], "bend": r["bend"]})
    if spec.get("ground_bake"):
        gb = spec["ground_bake"]
        bake_ground(clip, gb["contacts"], rig, gb.get("flight_lift_px", 0.0))
    for e in spec.get("events", []):
        add_event(clip, e["event_id"], e["time_seconds"], e.get("payload"), e.get("bone_id"))
    md = clip.setdefault("metadata", {})
    md.update(spec.get("metadata", {}))
    md["generated_from_spec"] = spec.get("spec_id", spec["animation_id"])
    md["units_in_spec"] = "anatomical" if anat else "raw"
    return clip


# ----------------------------------------------------------------------------- pose library
def make_pose(pose_id: str, pose: dict, partial: bool = False, rig: Rig | None = None, description: str = "") -> dict:
    rig = rig or Rig()
    return {"schema": POSE_SCHEMA_ID, "schema_version": 1, "pose_id": pose_id, "description": description,
            "rig_family_id": (rig.profile or build_profile())["rig_family_id"], "rig_signature": rig.signature, "partial": partial,
            "rotation_delta_degrees": {b: float(v) for b, v in pose.items() if b != "root_offset_px"},
            "position_delta_px": ({"root": [float(x) for x in pose["root_offset_px"]]} if "root_offset_px" in pose else {})}


def load_pose(path: Path) -> dict:
    return json.loads(Path(path).read_text())


def pose_to_flat(p: dict) -> dict:
    out = dict(p.get("rotation_delta_degrees", {}))
    if p.get("position_delta_px", {}).get("root"):
        out["root_offset_px"] = p["position_delta_px"]["root"]
    return out


def validate_pose(p: dict, rig: Rig | None = None) -> list:
    rig = rig or Rig()
    errs = []
    if p.get("schema") != POSE_SCHEMA_ID or p.get("schema_version") != 1:
        errs.append("E_POSE_SCHEMA")
    if p.get("rig_signature") != rig.signature:
        errs.append("E_RIG_SIGNATURE")
    for b, v in p.get("rotation_delta_degrees", {}).items():
        if b not in rig.bones:
            errs.append(f"E_UNKNOWN_BONE:{b}")
        elif not _finite(v):
            errs.append(f"E_NONFINITE:{b}")
        elif rig.classify_bone(b, v) == "INVALID":
            errs.append(f"E_LIMIT_INVALID:{b}")
    for b in p.get("position_delta_px", {}):
        if rig.translation_policy(b) is None:
            errs.append(f"E_TRANSLATION_NOT_ALLOWED:{b}")
    return errs


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "profile":
        PROFILE_PATH.parent.mkdir(parents=True, exist_ok=True)
        PROFILE_PATH.write_text(json.dumps(build_profile(), indent=1) + "\n")
        print("wrote", PROFILE_PATH)
