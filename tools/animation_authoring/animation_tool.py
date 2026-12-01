#!/usr/bin/env python3
"""Module 07 - animation_tool: headless AI animation authoring CLI (no Animation Editor GUI needed).

  python3 tools/animation_authoring/animation_tool.py create   --spec spec.json [--out clip.json]
  python3 tools/animation_authoring/animation_tool.py validate --clip clip.json [--out report.json] [--fast]
  python3 tools/animation_authoring/animation_tool.py evaluate --clip clip.json [--out eval.json]
  python3 tools/animation_authoring/animation_tool.py export   --clip clip.json [--resource res://.../x.tres] [--out report.json]
  python3 tools/animation_authoring/animation_tool.py render   --clip clip.json --gif out.gif [--frames 48] [--size 300x430] [--scale 0.33]
  python3 tools/animation_authoring/animation_tool.py pose     --id run_stride --pose '{"thigh_near": -25}' [--anatomical] [--partial] --out pose.json
  python3 tools/animation_authoring/animation_tool.py ik       --chain arm_near --target X,Y [--pose '{...}'] [--bend natural|reverse]
  python3 tools/animation_authoring/animation_tool.py batch    --manifest clips.json [--out batch_report.json]

Exit codes: 0 ok, 1 validation failure (REJECTED / FAIL), 2 usage or IO error.
validate = Python schema/limits/continuity (fast) + Godot runtime validation on the accepted rig (geometry, ground);
--fast skips Godot. evaluate / export / render always run in Godot 4.7.2 (GODOT_BIN, default /opt/godot/...).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import anim_core as A  # noqa: E402

GODOT = os.environ.get("GODOT_BIN") or shutil.which("godot") or "/opt/godot/Godot_v4.7.2-stable_linux.x86_64"
CLI = "res://tools/animation_authoring/godot/anim_cli.gd"


def godot(args: list, display: bool = False, timeout: int = 1800) -> tuple:
    cmd = [GODOT, "--audio-driver", "Dummy", "--path", str(ROOT)]
    if display:
        cmd += ["--rendering-driver", "opengl3"]
        if sys.platform.startswith("linux") and not os.environ.get("DISPLAY") and shutil.which("xvfb-run"):
            cmd = ["xvfb-run", "-a", "-s", "-screen 0 1920x1400x24"] + cmd
    else:
        cmd.insert(1, "--headless")
    cmd += ["-s", CLI, "--"] + args
    t0 = time.time()
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    errs = [ln for ln in (p.stdout + p.stderr).splitlines() if "SCRIPT ERROR" in ln or "Parse Error" in ln]
    return p.returncode, time.time() - t0, errs, p.stdout[-2000:]


def _abs(p: str | Path) -> str:
    return str(Path(p).resolve())


def cmd_create(a) -> int:
    spec = json.loads(Path(a.spec).read_text())
    clip = A.from_spec(spec)
    rep = A.validate(clip)
    clip["quality_status"] = "DRAFT"
    out = Path(a.out or (ROOT / "assets/animations/probes" / f"{clip['animation_id']}.json"))
    A.save(clip, out)
    print(json.dumps({"created": str(out), "python_validation": rep["status"], "errors": rep["errors"][:5], "warnings": rep["warnings"][:5]}))
    return 1 if rep["status"] == "REJECTED" else 0


def validate_clip(path: Path, out: Path | None, fast: bool = False, subframes: int = 2) -> dict:
    clip = A.load(path)
    py = A.validate(clip, subframes=subframes)
    res = {"clip": str(path), "python": {k: py[k] for k in ("status", "errors", "warnings")}, "python_samples": py.get("samples", {})}
    try:
        res["ground_contact_python"] = A.ground_contact(clip, A.Rig()) if py["status"] != "REJECTED" else None
    except Exception as e:  # noqa: BLE001
        res["ground_contact_python"] = {"error": str(e)}
    if not fast:
        tmp = Path(out).with_suffix(".godot.json") if out else Path("/tmp") / f"{path.stem}.godot_validate.json"
        code, secs, errs, _ = godot(["--cmd=validate", f"--clip={_abs(path)}", f"--out={_abs(tmp)}", f"--subframes={subframes}"])
        g = json.loads(tmp.read_text()) if tmp.exists() else {"status": "REJECTED", "errors": [{"code": "E_GODOT", "message": f"exit {code} {errs}"}]}
        res["godot"] = g
        res["godot_seconds"] = round(secs, 2)
        res["script_errors"] = errs
    st = [res["python"]["status"]] + ([res["godot"]["status"]] if "godot" in res else [])
    res["status"] = "REJECTED" if "REJECTED" in st else ("NEEDS_REVIEW" if "NEEDS_REVIEW" in st else "VALIDATED")
    if out:
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_text(json.dumps(res, indent=1) + "\n")
    return res


def cmd_validate(a) -> int:
    r = validate_clip(Path(a.clip), Path(a.out) if a.out else None, a.fast, a.subframes)
    g = r.get("godot", {}).get("geometry", {})
    print(json.dumps({"clip": a.clip, "status": r["status"], "python": r["python"]["status"], "godot": r.get("godot", {}).get("status"),
                      "errors": (r["python"]["errors"] + r.get("godot", {}).get("errors", []))[:6],
                      "production_geometry_violations": g.get("production_samples_with_inversion_or_degenerate")}))
    return 1 if r["status"] == "REJECTED" else 0


def cmd_evaluate(a) -> int:
    out = Path(a.out or f"/tmp/{Path(a.clip).stem}.evaluate.json")
    code, secs, errs, _ = godot(["--cmd=evaluate", f"--clip={_abs(a.clip)}", f"--out={_abs(out)}"])
    g = json.loads(out.read_text())
    clip = A.load(Path(a.clip))
    # Python canonical evaluator vs Godot canonical evaluator (same JSON) -> parity
    mx = 0.0
    for f in g["frames"]:
        ev = A.evaluate(clip, f["time_seconds"])["rotation_delta_degrees"]
        for b, v in f["bones"].items():
            mx = max(mx, abs(v["delta_deg"] - ev.get(b, 0.0)))
    g["python_vs_godot_evaluator_max_deg"] = mx
    g["status"] = "PASS" if g["status"] == "PASS" and mx < 1e-4 else "FAIL"
    out.write_text(json.dumps(g, indent=1) + "\n")
    print(json.dumps({"status": g["status"], "runtime_vs_fk_px": g["max_runtime_vs_fk_px"], "runtime_vs_canonical_deg": g["max_runtime_vs_canonical_deg"],
                      "python_vs_godot_deg": mx, "out": str(out)}))
    return 0 if g["status"] == "PASS" else 1


def cmd_export(a) -> int:
    clip = A.load(Path(a.clip))
    resp = a.resource or f"res://assets/animations/runtime/{clip['animation_id']}.tres"
    out = Path(a.out or f"/tmp/{Path(a.clip).stem}.export.json")
    code, secs, errs, _ = godot(["--cmd=export", f"--clip={_abs(a.clip)}", f"--resource={resp}", f"--out={_abs(out)}"])
    r = json.loads(out.read_text()) if out.exists() else {"status": "FAIL", "errors": errs}
    print(json.dumps({k: r.get(k) for k in ("status", "resource", "max_rotation_diff_deg", "max_bone_end_diff_px", "events_match")}))
    return 0 if r.get("status") == "PASS" else 1


def gif_from_frames(files: list, gif: Path, frame_ms: int) -> dict:
    from PIL import Image
    ims = [Image.open(f).convert("RGB") for f in files]
    gif.parent.mkdir(parents=True, exist_ok=True)
    ims[0].save(gif, save_all=True, append_images=ims[1:], duration=frame_ms, loop=0, optimize=False, disposal=1)
    return gif_check(gif)


def gif_check(gif: Path) -> dict:
    from PIL import Image
    im = Image.open(gif)
    n, durs, hashes = 0, [], set()
    while True:
        try:
            im.seek(n)
        except EOFError:
            break
        durs.append(im.info.get("duration", 0))
        hashes.add(hashlib.sha256(im.convert("RGB").tobytes()).hexdigest())
        n += 1
    return {"file": str(gif), "frames": n, "distinct_frames": len(hashes), "frame_duration_ms": sorted(set(durs)), "total_duration_ms": sum(durs),
            "readable": n > 0, "sha256": hashlib.sha256(gif.read_bytes()).hexdigest(), "bytes": gif.stat().st_size, "size": list(im.size)}


def cmd_render(a) -> int:
    clip = A.load(Path(a.clip))
    od = Path(a.frames_dir or f"/tmp/anim_frames/{clip['animation_id']}")
    if od.exists():
        shutil.rmtree(od)
    out = od / "render.json"
    args = ["--cmd=render", f"--clip={_abs(a.clip)}", f"--out_dir={_abs(od)}", f"--frames={a.frames}", f"--size={a.size}", f"--scale={a.scale}",
            f"--out={_abs(out)}"] + (["--ground_line"] if a.ground_line else [])
    code, secs, errs, _ = godot(args, display=True)
    r = json.loads(out.read_text())
    loops = clip["loop_mode"] == "loop"
    ms = int(round(1000.0 * clip["duration_seconds"] / (a.frames if loops else max(a.frames - 1, 1))))
    info = gif_from_frames(r["files"], Path(a.gif), ms) if a.gif else {}
    print(json.dumps({"status": r["status"], "frames": r["frames"], "gif": info}))
    return 0 if r["status"] == "PASS" else 1


def cmd_pose(a) -> int:
    rig = A.Rig()
    pose = json.loads(a.pose)
    if a.anatomical:
        pose = {b: (v if b == "root_offset_px" else rig.anat_to_raw(b, v)) for b, v in pose.items()}
    p = A.make_pose(a.id, pose, a.partial, rig, a.description or "")
    errs = A.validate_pose(p, rig)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(p, indent=1) + "\n")
    print(json.dumps({"pose": a.out, "errors": errs}))
    return 1 if errs else 0


def cmd_ik(a) -> int:
    rig = A.Rig()
    pose = json.loads(a.pose) if a.pose else {}
    x, y = (float(v) for v in a.target.split(","))
    r = A.solve_two_bone(rig, a.chain, (x, y), pose, None, a.bend, not a.no_clamp)
    print(json.dumps(r))
    return 0


def cmd_batch(a) -> int:
    """manifest: {"specs": [spec paths], "clips": [clip paths], "steps": ["create","validate","evaluate","export","render"], "out_dir": "...",
                  "gif_dir": "...", "frames": 48}"""
    m = json.loads(Path(a.manifest).read_text())
    base = Path(a.manifest).parent
    steps = m.get("steps", ["create", "validate", "export"])
    od = Path(m.get("out_dir", "/tmp/anim_batch"))
    if not od.is_absolute():
        od = ROOT / od
    clips = [ROOT / c if not Path(c).is_absolute() else Path(c) for c in m.get("clips", [])]
    res = {"manifest": str(a.manifest), "steps": steps, "results": []}
    t0 = time.time()
    for s in m.get("specs", []):
        sp = Path(s) if Path(s).is_absolute() else (base / s if (base / s).exists() else ROOT / s)
        spec = json.loads(sp.read_text())
        clip = A.from_spec(spec)
        cp = ROOT / m.get("clip_dir", "assets/animations/probes") / f"{clip['animation_id']}.json"
        A.save(clip, cp)
        clips.append(cp)
    fails = 0
    jobs = []
    for cp in clips:
        row = {"clip": str(cp.relative_to(ROOT)) if str(cp).startswith(str(ROOT)) else str(cp)}
        if "validate" in steps:
            r = validate_clip(cp, od / f"{cp.stem}.validation.json", fast=True)
            row["python_validation"] = r["status"]
            jobs.append({"cmd": "validate", "clip": _abs(cp), "out": _abs(od / f"{cp.stem}.godot_validation.json")})
        if "evaluate" in steps:
            jobs.append({"cmd": "evaluate", "clip": _abs(cp), "out": _abs(od / f"{cp.stem}.evaluate.json")})
        if "export" in steps:
            clip = A.load(cp)
            jobs.append({"cmd": "export", "clip": _abs(cp), "resource": f"res://{m.get('resource_dir', 'assets/animations/runtime')}/{clip['animation_id']}.tres", "bake_fps": int(m.get("bake_fps", 120)),
                         "out": _abs(od / f"{cp.stem}.export.json")})
        res["results"].append(row)
    if jobs:
        od.mkdir(parents=True, exist_ok=True)
        mp = od / "godot_batch_manifest.json"
        mp.write_text(json.dumps({"jobs": jobs}, indent=1))
        code, secs, errs, _ = godot(["--cmd=batch", f"--manifest={_abs(mp)}", f"--out={_abs(od / 'godot_batch_result.json')}"])
        gb = json.loads((od / "godot_batch_result.json").read_text())
        res["godot_batch"] = gb
        res["godot_seconds"] = round(secs, 1)
        res["script_errors"] = errs
        for row in res["results"]:
            for j in gb["jobs"]:
                if Path(j["clip"]).name == Path(row["clip"]).name:
                    row[j["cmd"]] = j["status"]
            if any(row.get(k) in ("REJECTED", "FAIL") for k in ("python_validation", "validate", "evaluate", "export")):
                fails += 1
    if "render" in steps:
        gd = Path(m.get("gif_dir", od / "gifs"))
        for row in res["results"]:
            cp = ROOT / row["clip"] if not Path(row["clip"]).is_absolute() else Path(row["clip"])
            ns = argparse.Namespace(clip=str(cp), gif=str(gd / f"{cp.stem}.gif"), frames=m.get("frames", 48), size=m.get("size", "300x430"),
                                    scale=m.get("scale", 0.33), frames_dir=None, ground_line=True)
            row["render"] = "PASS" if cmd_render(ns) == 0 else "FAIL"
    res["failures"] = fails
    res["seconds"] = round(time.time() - t0, 1)
    res["status"] = "PASS" if fails == 0 else "FAIL"
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps({"status": res["status"], "clips": len(res["results"]), "failures": fails, "seconds": res["seconds"]}))
    return 0 if fails == 0 else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("create"); p.add_argument("--spec", required=True); p.add_argument("--out")
    p = sub.add_parser("validate"); p.add_argument("--clip", required=True); p.add_argument("--out"); p.add_argument("--fast", action="store_true")
    p.add_argument("--subframes", type=int, default=2)
    p = sub.add_parser("evaluate"); p.add_argument("--clip", required=True); p.add_argument("--out")
    p = sub.add_parser("export"); p.add_argument("--clip", required=True); p.add_argument("--resource"); p.add_argument("--out")
    p = sub.add_parser("render"); p.add_argument("--clip", required=True); p.add_argument("--gif"); p.add_argument("--frames", type=int, default=48)
    p.add_argument("--size", default="300x430"); p.add_argument("--scale", type=float, default=0.33); p.add_argument("--frames-dir"); p.add_argument("--ground-line", action="store_true")
    p = sub.add_parser("pose"); p.add_argument("--id", required=True); p.add_argument("--pose", required=True); p.add_argument("--out", required=True)
    p.add_argument("--anatomical", action="store_true"); p.add_argument("--partial", action="store_true"); p.add_argument("--description")
    p = sub.add_parser("ik"); p.add_argument("--chain", required=True); p.add_argument("--target", required=True); p.add_argument("--pose")
    p.add_argument("--bend", default="natural"); p.add_argument("--no-clamp", action="store_true")
    p = sub.add_parser("batch"); p.add_argument("--manifest", required=True); p.add_argument("--out")
    a = ap.parse_args()
    try:
        return {"create": cmd_create, "validate": cmd_validate, "evaluate": cmd_evaluate, "export": cmd_export, "render": cmd_render,
                "pose": cmd_pose, "ik": cmd_ik, "batch": cmd_batch}[a.cmd](a)
    except (FileNotFoundError, json.JSONDecodeError) as e:
        print(json.dumps({"status": "ERROR", "error": str(e)}))
        return 2


if __name__ == "__main__":
    sys.exit(main())
