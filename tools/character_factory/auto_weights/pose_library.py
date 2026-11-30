"""Module 06 - deformation test poses (NOT an animation library). Named poses are written in anatomical degrees
(positive = flexion / lift / forward / raise, per joint_limits.anatomical_motion_sign) and converted to raw Bone2D
deltas. Classification uses the skeleton's own limits: inside soft_deg = PRODUCTION, inside stress_deg = STRESS,
beyond = ANATOMICALLY_INVALID. Training, validation (named production poses), holdout (seeded random) and the
continuous motions are disjoint sets."""
from __future__ import annotations

import numpy as np

SKIN_BONES = ["pelvis", "spine", "chest", "neck", "head", "shoulder_near", "upper_arm_near", "forearm_near", "hand_near",
              "shoulder_far", "upper_arm_far", "forearm_far", "hand_far", "thigh_near", "shin_near", "foot_near",
              "thigh_far", "shin_far", "foot_far"]

# anatomical degrees
PRODUCTION_POSES = {
    "rest": {},
    "head_tilt_left": {"head": -15, "neck": -8},
    "head_tilt_right": {"head": 15, "neck": 8},
    "arm_raise_near": {"upper_arm_near": 30, "shoulder_near": 10},
    "arm_raise_far": {"upper_arm_far": 30, "shoulder_far": 10},
    "elbow_bend_near": {"forearm_near": 90},
    "elbow_bend_far": {"forearm_far": 90},
    "wrist_rotation": {"hand_near": 20, "hand_far": -20, "forearm_near": 30, "forearm_far": 30},
    "spine_lean_forward": {"spine": 15, "chest": 12},
    "spine_lean_back": {"spine": -15, "chest": -12},
    "waist_rotation": {"pelvis": 15, "spine": -12},
    "thigh_lift_near": {"thigh_near": 30, "shin_near": 20},
    "thigh_lift_far": {"thigh_far": 30, "shin_far": 20},
    "knee_bend_near": {"shin_near": 100},
    "knee_bend_far": {"shin_far": 100},
    "ankle_rotation": {"foot_near": 20, "foot_far": -20},
    "running_anticipation": {"spine": 10, "chest": 5, "thigh_near": 20, "shin_near": 45, "thigh_far": -10, "shin_far": 20,
                             "upper_arm_near": -20, "forearm_near": 70, "upper_arm_far": 20, "forearm_far": 60},
    "running_stride_a": {"pelvis": 5, "spine": 8, "thigh_near": 30, "shin_near": 85, "foot_near": 10, "thigh_far": -28, "shin_far": 35,
                         "upper_arm_near": -28, "forearm_near": 80, "upper_arm_far": 28, "forearm_far": 75},
    "running_stride_b": {"pelvis": -5, "spine": 8, "thigh_near": -28, "shin_near": 40, "thigh_far": 30, "shin_far": 90, "foot_far": 10,
                         "upper_arm_near": 28, "forearm_near": 75, "upper_arm_far": -28, "forearm_far": 80},
    "passing_pose": {"pelvis": -8, "spine": 5, "thigh_near": 22, "shin_near": 25, "foot_near": -15, "thigh_far": -8, "shin_far": 15,
                     "upper_arm_near": -15, "forearm_near": 30, "upper_arm_far": 20, "forearm_far": 25},
    "shooting_backswing": {"pelvis": -10, "spine": -8, "chest": -6, "thigh_near": -30, "shin_near": 100, "foot_near": -18,
                           "thigh_far": 8, "shin_far": 25, "upper_arm_near": 30, "forearm_near": 40, "upper_arm_far": -25, "forearm_far": 35},
    "shooting_contact": {"pelvis": 8, "spine": 10, "chest": 5, "thigh_near": 25, "shin_near": 30, "foot_near": -20,
                         "thigh_far": -5, "shin_far": 35, "upper_arm_near": -20, "forearm_near": 35, "upper_arm_far": 25, "forearm_far": 30},
    "shooting_follow_through": {"pelvis": 15, "spine": 12, "chest": 8, "thigh_near": 30, "shin_near": 10, "foot_near": -10,
                                "thigh_far": -20, "shin_far": 45, "upper_arm_near": -30, "forearm_near": 50, "upper_arm_far": 30, "forearm_far": 40},
    "ball_control_pose": {"spine": 12, "chest": 8, "head": 12, "neck": 6, "thigh_near": 28, "shin_near": 60, "foot_near": 15,
                          "thigh_far": -5, "shin_far": 25, "upper_arm_near": 15, "forearm_near": 30, "upper_arm_far": -15, "forearm_far": 30},
    "landing_pose": {"pelvis": 10, "spine": 12, "thigh_near": 30, "shin_near": 95, "foot_near": 18, "thigh_far": 25, "shin_far": 90, "foot_far": 18,
                     "upper_arm_near": 25, "forearm_near": 30, "upper_arm_far": 25, "forearm_far": 30},
    "celebration_pose": {"spine": -12, "chest": -10, "head": -12, "upper_arm_near": 30, "shoulder_near": 15, "forearm_near": 60,
                         "upper_arm_far": 30, "shoulder_far": 15, "forearm_far": 60, "thigh_near": 15, "shin_near": 30},
}

JOINT_SWEEPS = {  # joint test name -> (bone, anatomical degrees list) ; classification per limits
    "elbow_near": ("forearm_near", [0, 15, 30, 45, 60, 75, 90, 105, 120, -5]),
    "elbow_far": ("forearm_far", [0, 15, 30, 45, 60, 75, 90, 105, 120, -5]),
    "knee_near": ("shin_near", [0, 15, 30, 45, 60, 75, 90, 105, 120, -5]),
    "knee_far": ("shin_far", [0, 15, 30, 45, 60, 75, 90, 105, 120, -5]),
    "hip_near": ("thigh_near", [-60, -45, -30, -15, 0, 15, 30, 45, 60]),
    "hip_far": ("thigh_far", [-60, -45, -30, -15, 0, 15, 30, 45, 60]),
    "shoulder_near": ("upper_arm_near", [-45, -30, -15, 0, 15, 30, 45]),
    "shoulder_far": ("upper_arm_far", [-45, -30, -15, 0, 15, 30, 45]),
    "wrist_near": ("hand_near", [-30, -20, -10, 0, 10, 20, 30]),
    "wrist_far": ("hand_far", [-30, -20, -10, 0, 10, 20, 30]),
    "ankle_near": ("foot_near", [-30, -20, -10, 0, 10, 20, 30]),
    "ankle_far": ("foot_far", [-30, -20, -10, 0, 10, 20, 30]),
    "neck": ("neck", [-15, -10, -5, 0, 5, 10, 15]),
    "head": ("head", [-25, -15, 0, 15, 25]),
    "waist": ("pelvis", [-30, -20, -10, 0, 10, 20, 30]),
    "spine": ("spine", [-25, -15, -8, 0, 8, 15, 25]),
    "chest": ("chest", [-30, -20, -10, 0, 10, 20, 30]),
    "clavicle_near": ("shoulder_near", [-20, -10, 0, 10, 20]),
    "clavicle_far": ("shoulder_far", [-20, -10, 0, 10, 20]),
}


class Poses:
    def __init__(self, sk):
        self.sk = sk

    def raw(self, anat: dict) -> dict:
        return self.sk.anat(anat)

    def classify(self, raw: dict) -> str:
        cls = "PRODUCTION"
        for b, r in raw.items():
            d = np.degrees(r)
            lo, hi = self.sk.limits[b]["soft_deg"]
            slo, shi = self.sk.limits[b]["stress_deg"]
            if not (lo - 1e-6 <= d <= hi + 1e-6):
                if slo - 1e-6 <= d <= shi + 1e-6:
                    cls = "STRESS"
                else:
                    return "ANATOMICALLY_INVALID"
        return cls

    def production(self) -> dict:
        out = {}
        for k, a in PRODUCTION_POSES.items():
            r = self.raw(a)
            out[k] = {"anat_deg": a, "raw": r, "class": self.classify(r)}
        return out

    def sweeps(self) -> dict:
        out = {}
        for jn, (b, angs) in JOINT_SWEEPS.items():
            for a in angs:
                r = self.raw({b: a})
                out[f"{jn}@{a:+d}"] = {"joint": jn, "bone": b, "anat_deg": {b: a}, "raw": r, "class": self.classify(r)}
        return out

    def _random(self, seed: int, count: int, kmin: int, kmax: int, stress_frac: float = 0.0) -> list:
        rng = np.random.default_rng(seed)
        out = []
        while len(out) < count:
            k = int(rng.integers(kmin, kmax + 1))
            bones = rng.choice(SKIN_BONES, size=k, replace=False)
            raw = {}
            for b in bones:
                lo, hi = self.sk.limits[b]["stress_deg" if rng.random() < stress_frac else "soft_deg"]
                raw[str(b)] = np.radians(float(rng.uniform(lo, hi)))
            out.append({"raw": raw, "class": self.classify(raw)})
        return out

    def training(self, seed: int, tc: dict | None = None) -> list:
        """sweeps (production + stress) and seeded random combos; never the named production poses or the holdout seed"""
        tr = []
        for k, p in self.sweeps().items():
            if p["class"] != "ANATOMICALLY_INVALID":
                tr.append({"name": k, **p})
        tc = tc or {"random_poses": 90, "random_bones_min": 2, "random_bones_max": 8, "stress_fraction": 0.15, "seed_offset": 7}
        for i, p in enumerate(self._random(seed + tc["seed_offset"], tc["random_poses"], tc["random_bones_min"], tc["random_bones_max"], stress_frac=tc["stress_fraction"])):
            if p["class"] != "ANATOMICALLY_INVALID":
                tr.append({"name": f"train_random_{i:03d}", **p})
        if tc.get("pair_grid"):
            tr.extend(self.pair_grid(tc["pair_grid"]))
        return tr

    def pair_grid(self, pairs: list) -> list:
        out = []
        for a, b in pairs:
            va = [self.sk.limits[a]["soft_deg"][0], 0.0, self.sk.limits[a]["soft_deg"][1]]
            vb = [self.sk.limits[b]["soft_deg"][0], 0.0, self.sk.limits[b]["soft_deg"][1]]
            for x in va:
                for y in vb:
                    if x == 0.0 and y == 0.0:
                        continue
                    raw = {a: np.radians(x), b: np.radians(y)}
                    out.append({"name": f"grid_{a}{x:+.0f}_{b}{y:+.0f}", "raw": raw, "class": self.classify(raw)})
        return out

    def near_limit(self, seed: int, count: int) -> list:
        """Module 06.1 holdout group: 2-5 bones, each at 85-100 % of its soft (production) limit, random side"""
        rng = np.random.default_rng(seed)
        out = []
        while len(out) < count:
            bones = rng.choice(SKIN_BONES, size=int(rng.integers(2, 6)), replace=False)
            raw = {}
            for b in bones:
                lo, hi = self.sk.limits[b]["soft_deg"]
                lim = hi if rng.random() < 0.5 else lo
                raw[str(b)] = np.radians(float(lim * rng.uniform(0.85, 1.0)))
            out.append({"name": f"nearlimit_{len(out):03d}", "raw": raw, "class": self.classify(raw)})
        return out

    def stress_group(self, seed: int, count: int) -> list:
        """Module 06.1 holdout group: 1-3 bones beyond the soft limit (inside stress_deg)"""
        rng = np.random.default_rng(seed)
        out = []
        while len(out) < count:
            bones = rng.choice(SKIN_BONES, size=int(rng.integers(1, 4)), replace=False)
            raw = {}
            for b in bones:
                lo, hi = self.sk.limits[b]["soft_deg"]
                slo, shi = self.sk.limits[b]["stress_deg"]
                if shi > hi and (rng.random() < 0.5 or slo >= lo):
                    raw[str(b)] = np.radians(float(rng.uniform(hi, shi)))
                elif slo < lo:
                    raw[str(b)] = np.radians(float(rng.uniform(slo, lo)))
            if raw and self.classify(raw) == "STRESS":
                out.append({"name": f"stress_{len(out):03d}", "raw": raw, "class": "STRESS"})
        return out

    def holdout(self, seed: int, count: int, kmin: int, kmax: int) -> list:
        return [{"name": f"holdout_{i:03d}", **p} for i, p in enumerate(self._random(seed, count, kmin, kmax))]

    def motions(self, frames: int = 96) -> dict:
        t = np.arange(frames) / frames
        s, c = np.sin(2 * np.pi * t), 0.5 - 0.5 * np.cos(2 * np.pi * t)
        def seq(fn):
            return [self.raw(fn(i)) for i in range(frames)]
        return {
            "elbow_bend_near": seq(lambda i: {"forearm_near": 90 * c[i]}),
            "elbow_bend_far": seq(lambda i: {"forearm_far": 90 * c[i]}),
            "knee_bend_near": seq(lambda i: {"shin_near": 100 * c[i]}),
            "knee_bend_far": seq(lambda i: {"shin_far": 100 * c[i]}),
            "hip_swing_near": seq(lambda i: {"thigh_near": 30 * s[i]}),
            "hip_swing_far": seq(lambda i: {"thigh_far": 30 * s[i]}),
            "shoulder_swing": seq(lambda i: {"upper_arm_near": 30 * s[i], "upper_arm_far": -30 * s[i], "shoulder_near": 8 * c[i], "shoulder_far": 8 * c[i]}),
            "spine_lean": seq(lambda i: {"spine": 15 * s[i], "chest": 12 * s[i], "pelvis": -6 * s[i]}),
            "run": seq(lambda i: {"pelvis": 5 * s[i], "spine": 8, "thigh_near": 29 * s[i], "shin_near": 15 + 75 * c[i], "foot_near": 10 * s[i],
                                  "thigh_far": -29 * s[i], "shin_far": 15 + 75 * (1 - c[i]), "foot_far": -10 * s[i],
                                  "upper_arm_near": -28 * s[i], "forearm_near": 75, "upper_arm_far": 28 * s[i], "forearm_far": 75}),
            "shoot": seq(lambda i: self._shoot(t[i])),
        }

    @staticmethod
    def _shoot(t: float) -> dict:
        keys = [(0.0, {}), (0.3, PRODUCTION_POSES["shooting_backswing"]), (0.55, PRODUCTION_POSES["shooting_contact"]),
                (0.8, PRODUCTION_POSES["shooting_follow_through"]), (1.0, {})]
        for (t0, a), (t1, b) in zip(keys, keys[1:]):
            if t0 <= t <= t1:
                u = (t - t0) / (t1 - t0)
                u = u * u * (3 - 2 * u)
                bones = set(a) | set(b)
                return {k: (1 - u) * a.get(k, 0.0) + u * b.get(k, 0.0) for k in bones}
        return {}
