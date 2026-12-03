#!/usr/bin/env python3
"""Module 08.3 - Golden transition bridges (offline builder; the runtime only reads the baked tables).

Method per transition (spec 08.3 s12, simplest method that meets the continuity budget):
  * entry selection (Method A, refined phase matching): for every source time s on a grid, the bridge may WAIT (the source keeps
    playing, unchanged) until a source time s' where an entry into the destination at time d is feasible; (wait, d) minimise the
    presentation latency
  * contact-aware trajectory bridge (Method B): from (s', d) the crossfade weight w(k) advances, per 1/60 s tick, as fast as the
    continuity budget allows (every tracked point moves at most max(step source-alone, step destination-alone) + THR px per tick);
    a foot that the blended pose would push below its ground line is raised by two-bone IK (ground_ik, foot keeps its global angle);
    the residual is absorbed by a rate-limited visual root lift
  * action destinations: the bridge must END before the destination's ball contact (contact geometry = the validated clip)
Everything is a pure function of (clip data, entry times) -> baked per grid point into
assets/animations/registry/transition_bridges_v1.json (shared, immutable runtime data; no optimizer at runtime).

  python3 transition_bridge.py build [--only run->normal_shot,...] [--jobs 2]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import transition_sim as S  # noqa: E402

OUT = ROOT / "assets/animations/registry/transition_bridges_v1.json"
THR = 2.4                 # planner budget (px / tick); the acceptance threshold of metric V2 is 3 px - margin for runtime float differences
# planner v2.2: larger margin where the transition holdout #1 (12 random phases) showed sub-frame sampling sensitivity of short, fast bridges
# (bridge starting inside a 1/60 s frame): idle -> walk 5.05, idle -> normal_shot 3.14, walk -> idle 3.02 px. Holdout #1 is therefore
# reported as USED FOR TUNING and a new holdout (#2, other phases) is the independent evidence.
THR_OVERRIDE = {"idle->walk": 1.6, "idle->short_pass": 1.8, "idle->normal_shot": 1.6, "walk->idle": 2.0}
LIFT_UP, LIFT_DOWN = 1.2, 1.0
GRID = {"idle": 1 / 30, "walk": 1 / 120, "run": 1 / 120, "sprint": 1 / 120, "short_pass": 1 / 120, "normal_shot": 1 / 120}
HZ = 120.0
MAX_WAIT = {"idle": 0.25, "short_pass": 0.2, "normal_shot": 0.2}          # loops (walk / run / sprint): one cycle
MAX_TICKS = 48


def dest_candidates(a, s, b):
    """destination start times considered for an entry at source time s"""
    if b.ball:                                                     # action: anticipation part, the contact always stays after the bridge
        last = b.ball["time_seconds"] - 0.15                      # >= 0.15 s of anticipation is always kept before the contact
        return [round(x * 0.08, 4) for x in range(0, int(last / 0.08) + 1)]
    if b.id == "idle":
        cands = [round(x * 0.1, 4) for x in range(int(b.d / 0.1))]
    else:
        cands = [round(x / 60, 4) for x in range(int(round(b.d * 60)))]
    cur = a.pose(s)
    cands.sort(key=lambda t: S.leg_distance(cur, b.pose(t)))
    return cands[:4]


def plan_entry(args):
    """all candidate entries at source time s' -> best feasible (latency, ticks, d, mode, schedule) or None, plus the best-effort fallback"""
    src, dst, s = args
    thr = THR_OVERRIDE.get(f"{src}->{dst}", THR)
    L = S.library()
    a, b = L[src], L[dst]
    best = fallback = None
    modes = ("play", "hold") if b.ball else ("play",)
    for d in dest_candidates(a, s, b):
        for mode in modes:
            dl = int(math.floor((b.ball["time_seconds"] - d) * 60)) - 3 if (b.ball and mode == "play") else None
            sc = S.schedule_dp(a, s, b, d, thr=thr, max_ticks=MAX_TICKS, dest_mode=mode, deadline_ticks=dl, ik=True, hz=HZ)
            lat = (sc["ticks"] / 60 if mode == "hold" else 0.0) + (b.ball["time_seconds"] - d) if b.ball else sc["ticks"] / 60
            cand = (round(lat, 6), sc["ticks"], d, mode, sc)
            if sc["complete"] and (best is None or cand[:3] < best[:3]):
                best = cand
            if fallback is None or (sc["worst_cost_px"], cand[0]) < (fallback[4]["worst_cost_px"], fallback[0]):
                fallback = cand
    return s, best, fallback


def build_one(src: str, dst: str, jobs: int = 2) -> dict:
    L = S.library()
    a, b = L[src], L[dst]
    step = GRID[src]
    n = int(round(a.d / step)) if a.loop else int(round(a.d / step)) + 1
    grid = [round(i * step, 6) for i in range(n)]
    t0 = time.time()
    with ProcessPoolExecutor(jobs) as ex:
        res = {s: (best, fb) for s, best, fb in ex.map(plan_entry, [(src, dst, s) for s in grid], chunksize=4)}
    max_wait = a.d if a.loop and src != "idle" else MAX_WAIT.get(src, 0.0)
    entries = []
    for i, s in enumerate(grid):
        chosen = None
        for j in range(0, n if a.loop else n - i):
            w = j * step
            if w > max_wait + 1e-9:
                break
            s2 = grid[(i + j) % n] if a.loop else grid[i + j]
            best = res[s2][0]
            if best is not None:
                chosen = (w, s2, best)
                break
        status = "FEASIBLE"
        if chosen is None:                                         # no feasible entry within the allowed wait: best effort, reported
            fb = res[s][1]
            chosen = (0.0, s, fb)
            status = "BEST_EFFORT"
        w, s2, (lat, ticks, d, mode, sc) = chosen
        entries.append({"source_time": s, "wait": round(w, 6), "entry_source_time": s2, "start_time": d, "dest_mode": mode, "ticks": ticks,
                        "latency_s": round(w + lat, 4), "status": status, "worst_cost_px": sc["worst_cost_px"],
                        "w": [round(x, 5) for x in sc["w"]], "lift": [round(x, 3) for x in sc["lift"]]})
    reg = {e["animation_id"]: e for e in json.loads(S.REG.read_text())["animations"]}
    inputs = {c: hashlib.sha256((ROOT / reg[c]["source_clip"]).read_bytes()).hexdigest() for c in (src, dst)}
    return {"transition_id": f"{src}->{dst}", "input_clip_sha256": inputs, "source_clip_id": src, "destination_clip_id": dst, "bridge_type": "contact_aware_bridge_v1 (minimax DP weight schedule, Cartesian ankles, ground IK)",
            "grid_seconds": step, "source_loop": a.loop, "ik": True, "planner": {"thr_px": THR_OVERRIDE.get(f"{src}->{dst}", THR), "planner_version": "2.2", "lift_up_px": LIFT_UP, "lift_down_px": LIFT_DOWN,
            "max_wait_s": max_wait, "max_frames": MAX_TICKS, "tick_hz": HZ}, "entries": entries,
            "feasible_entries": sum(e["status"] == "FEASIBLE" for e in entries), "build_seconds": round(time.time() - t0, 1)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["build"])
    ap.add_argument("--only", default="")
    ap.add_argument("--jobs", type=int, default=2)
    a = ap.parse_args()
    doc = json.loads(OUT.read_text()) if OUT.exists() else {"schema": "huyen_thoai_fc.transition_bridges", "version": 1, "transitions": {}}
    only = [x for x in a.only.split(",") if x]
    for src, dst in S.MATRIX:
        key = f"{src}->{dst}"
        if only and key not in only:
            continue
        t = build_one(src, dst, a.jobs)
        doc["transitions"][key] = t
        print(key, "feasible", t["feasible_entries"], "/", len(t["entries"]), "max wait", max(e["wait"] for e in t["entries"]),
              "max latency", max(e["latency_s"] for e in t["entries"]), f"{t['build_seconds']}s", flush=True)
        OUT.write_text(json.dumps(doc, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
