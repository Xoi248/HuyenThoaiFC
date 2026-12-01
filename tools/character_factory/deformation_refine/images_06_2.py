#!/usr/bin/env python3
"""Module 06.2 - the 17 review images. Every character pixel comes from a Godot render (refine_render.gd) or from the texture
files themselves; this script only lays tiles out and writes annotations.
Versions: m06 = Module 06 | v12_w2 = Module 06.1 | v13 = Module 06.2 final candidate (NOT APPROVED).
  python3 images_06_2.py [--out review/module06_2/images]"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools/character_factory/auto_weights"))
import images_06_1 as I  # noqa: E402
from compare_variants import RES, render  # noqa: E402
from jobs_06_1 import MD, body_jobs, write  # noqa: E402
from kinematics import Skeleton  # noqa: E402

R2 = ROOT / "tests/deformation_refine/results_06_2"
BASE = ROOT / "assets/characters/base"
V3 = ["m06", "v12_w2", "v13"]
LAB = {"m06": "Module 06", "v12_w2": "Module 06.1", "v13": "Module 06.2 (candidate)"}
I.VAR_LABEL.update({"m06": "Module 06 (mesh v1.1 + skin v1)", "v12_w2": "Module 06.1 (mesh v1.2 + skin v2)", "v13": "Module 06.2 candidate (mesh v1.3 + skin v3)"})
EXTRA = json.loads((ROOT / "tests/deformation_refine/jobs/extra_06_2.json").read_text())


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def tex_tile(p: Path, lines, s=3, bg=(40, 40, 40)) -> Image.Image:
    t = Image.open(p).convert("RGBA")
    b = Image.new("RGBA", t.size, bg + (255,))
    b.alpha_composite(t)
    return I.tile(b.convert("RGB").resize((t.width * s, t.height * s), Image.NEAREST), lines)


def neck_texture(out: Path) -> None:
    cd3 = {p["id"]: p for p in json.loads((MD / "character_definition_v3.json").read_text())["parts"]}
    cd4 = {p["id"]: p for p in json.loads((MD / "character_definition_v4.json").read_text())["parts"]}
    p2, p3 = ROOT / cd3["neck"]["texture_path"].replace("res://", ""), ROOT / cd4["neck"]["texture_path"].replace("res://", "")
    o2, o3 = cd3["neck"]["source_offset"], cd4["neck"]["source_offset"]
    a, b = Image.open(p2).convert("RGBA"), Image.open(p3).convert("RGBA")
    # place the old texture in the new frame to show added pixels only
    fr = Image.new("RGBA", b.size, (0, 0, 0, 0))
    fr.paste(a, (int(round(o2[0] - o3[0])), int(round(o2[1] - o3[1]))))
    A, B = np.array(fr), np.array(b)
    added = (A[..., 3] == 0) & (B[..., 3] > 0)
    changed_orig = (A[..., 3] > 0) & (np.abs(A.astype(int) - B.astype(int)).max(-1) > 0)
    hl = B.copy()
    hl[added] = [255, 0, 255, 255]
    tiles = [tex_tile(p2, [f"neck_v2 (Module 02.1/06.1) {a.width}x{a.height}", f"sha256 {sha(p2)[:16]}"]),
             tex_tile(p3, [f"neck_v3 (06.2B) {b.width}x{b.height}", f"sha256 {sha(p3)[:16]}"]),
             I.tile(Image.fromarray(hl).convert("RGB").resize((b.width * 3, b.height * 3), Image.NEAREST),
                    [f"magenta = {int(added.sum())} added pixels", f"original pixels changed: {int(changed_orig.sum())}"])]
    I.grid(tiles, 3, "neck_texture_before_after", "new pixels only in the pose-needed / rest-hidden region; original neck pixels bit-identical (asserted in neck_reconstruction.py)").save(out / "neck_texture_before_after.png")


def neck_mask(out: Path) -> None:
    d = BASE / "reconstruction_masks_v4/neck"
    tiles = [tex_tile(d / f"{n}.png", [n], s=3, bg=(0, 0, 0)) for n in ("pose_needed_mask", "rest_hidden_region_mask", "original_pixel_protection_mask",
                                                                          "needed_but_visible_at_rest_mask", "reconstruction_mask")]
    I.grid(tiles, 5, "neck_reconstruction_mask", "pose-needed (inverse LBS of gaps over the 06.2B pose set) AND hidden at rest (head/torso alpha >= 252) minus original pixels = reconstruction; needed-but-visible stays empty (TD)").save(out / "neck_reconstruction_mask.png")


def neck_mesh(out: Path) -> None:
    tiles = []
    for mf, lab in (("mesh_definition_v1_2.json", "mesh v1.2 neck (06.1)"), ("mesh_definition_v1_3.json", "mesh v1.3 neck (06.2C, on neck_v3)")):
        m = json.loads((MD / mf).read_text())["meshes"]["neck"]
        tex = Image.open(ROOT / m["texture_path"].replace("res://", "")).convert("RGBA")
        s = 3
        b = Image.new("RGBA", tex.size, I.BG + (255,))
        b.alpha_composite(tex)
        b = b.resize((tex.width * s, tex.height * s), Image.NEAREST)
        V = np.array(m["vertices_texture_local"], float)
        T = np.array(m["triangle_indices"]).reshape(-1, 3)
        I.wire(b, V, T, (0, 0), s, (0, 0, 255, 120), m["boundary_vertex_count"], (255, 0, 255, 255))
        tiles.append(I.tile(b.convert("RGB"), [lab, f"V {m['vertex_count']}  T {m['triangle_count']}  boundary {m['boundary_vertex_count']}"]))
    I.grid(tiles, 2, "neck_mesh_before_after", "magenta = boundary ring, blue = triangles").save(out / "neck_mesh_before_after.png")


def rest(out: Path) -> None:
    rd = RES / "rest_render"
    rc = json.loads((R2 / "rest_check.json").read_text()) if (R2 / "rest_check.json").exists() else {}
    tiles = []
    for v in V3:
        tiles.append(I.tile(I.on_bg(rd / f"rest__{v}__tex.png", (40, 40, 40)).resize((418, 418)), [LAB[v], f"changed px vs Module 06 ref: {rc.get('variants', {}).get(v, {}).get('changed_pixels', '?')}"]))
    I.grid(tiles, 3, "rest_pose_comparison", "1254x1254 Godot production renders, rest pose (downscaled for the sheet)").save(out / "rest_pose_comparison.png")
    ref = Image.open(rd / "rest__m06__tex.png").convert("RGBA")
    cur = Image.open(rd / "rest__v13__tex.png").convert("RGBA")
    d = np.abs(np.array(ref).astype(int) - np.array(cur).astype(int)).max(-1)
    ys, xs = np.nonzero(d)
    tiles = [I.tile(Image.open(R1 / "rest_diff_v13.png").convert("RGB").resize((418, 418), Image.NEAREST), ["magenta = changed pixels (full frame)", f"{int((d > 0).sum())} px, max {int(d.max())} levels"])]
    if len(xs):
        x0, x1, y0, y1 = max(xs.min() - 30, 0), xs.max() + 30, max(ys.min() - 30, 0), ys.max() + 30
        z = 3
        crop_r = I.on_bg(rd / "rest__m06__tex.png", (40, 40, 40)).crop((x0, y0, x1, y1))
        crop_c = I.on_bg(rd / "rest__v13__tex.png", (40, 40, 40)).crop((x0, y0, x1, y1))
        amp = np.clip(d[y0:y1, x0:x1] * 60, 0, 255).astype(np.uint8)
        tiles += [I.tile(crop_r.resize((crop_r.width * z, crop_r.height * z), Image.NEAREST), ["Module 06 rest (crop x3)"]),
                  I.tile(crop_c.resize((crop_c.width * z, crop_c.height * z), Image.NEAREST), ["06.2 candidate rest (crop x3)"]),
                  I.tile(Image.fromarray(amp).convert("RGB").resize((amp.shape[1] * z, amp.shape[0] * z), Image.NEAREST), ["|diff| x60 (crop x3)", f"bbox x{x0 + 30}-{x1 - 30} y{y0 + 30}-{y1 - 30}"])]
    I.grid(tiles, 4, "rest_pose_difference", "06.2 vs Module 06 accepted production rest render (TD-08: head/torso interior alpha 253-254 lets reconstructed neck pixels through by <= a few levels)").save(out / "rest_pose_difference.png")


R1 = RES


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=ROOT / "review/module06_2/images")
    ap.add_argument("--audit", default="main_06_2")
    a = ap.parse_args()
    out = a.out
    out.mkdir(parents=True, exist_ok=True)
    audit = json.loads((RES / f"{a.audit}_audit/audit.json").read_text())["jobs"]
    rdir = RES / f"{a.audit}_render"
    neck_texture(out)
    neck_mask(out)
    neck_mesh(out)
    I.joint_sheet(audit, rdir, "neck", V3, "neck_deformation_comparison").save(out / "neck_deformation_comparison.png")
    for jn in ("elbow_near", "elbow_far", "knee_near", "knee_far"):
        I.joint_sheet(audit, rdir, jn, V3, f"{jn}_comparison", [0, 30, 45, 60, 75, 90, 100, 120]).save(out / f"{jn}_comparison.png")
    sh = [I.joint_sheet(audit, rdir, jn, V3, jn) for jn in ("shoulder_near", "shoulder_far")]
    c = Image.new("RGB", (sum(t.width for t in sh) + 8, max(t.height for t in sh) + 30), (12, 12, 12))
    ImageDraw.Draw(c).text((6, 6), "shoulder_regression_comparison (Module 06 / 06.1 / 06.2)", fill=(255, 255, 255), font=I.F15)
    x = 0
    for t in sh:
        c.paste(t, (x, 30))
        x += t.width + 4
    c.save(out / "shoulder_regression_comparison.png")
    I.joint_sheet(audit, rdir, "hip_near", V3, "hip_regression_comparison").save(out / "hip_regression_comparison.png")
    rest(out)
    # Godot body renders: production sheet + gameplay scale
    sk = Skeleton(MD / "skeleton_definition.json")
    ps = json.loads((RES / "pose_sets_v2.json").read_text())["production"]
    jobs = body_jobs(sk, V3, {k: v["raw"] for k, v in ps.items()}, "prod", scale=0.33, size=(300, 430))
    run_pose = sk.anat({"thigh_near": 25, "shin_near": 60, "thigh_far": -20, "shin_far": 85, "upper_arm_near": -25, "upper_arm_far": 25,
                        "forearm_near": 75, "forearm_far": 75, "spine": 6, "neck": -5})
    bgs = {"grass": (58, 140, 64), "dark": (30, 32, 36), "light": (225, 228, 222), "stadium_blue": (40, 70, 130)}
    for h in (64, 96, 128, 192, 256):
        sc = h / 1180.0
        for bn, bc in bgs.items():
            for v in V3:
                jobs.append({"name": f"gs__{h}__{bn}__{v}", "group": "gameplay", "variant": v, "raw": {b: float(r) for b, r in run_pose.items()}, "parts": None,
                             "size": [int(h * 0.75) + 12, h + 12], "scale": sc, "center_char": [0.0, -590.0], "passes": ["tex"], "bg": [c / 255 for c in bc]})
    jp = ROOT / "tests/deformation_refine/jobs/image_jobs_06_2.json"
    write(jp, ["m06", "v12_w2"], jobs, extra_variants={"v13": EXTRA["v13"]})
    brd = R2 / "image_render"
    render(jp, brd, R2 / "godot_image_render.log")
    hv = json.loads((R2 / "holdout_validation.json").read_text())
    tiles = []
    for k in ps:
        for v in V3:
            tiles.append(I.tile(I.on_bg(brd / f"prod__{k}__{v}__tex.png"), [k[:30], LAB[v]]))
    I.grid(tiles, 9, "production_pose_sheet", f"{len(ps)} production poses x 3 versions (Godot renders at 1/3 scale)").save(out / "production_pose_sheet.png")
    rows = []
    for h in (64, 96, 128, 192, 256):
        tiles = []
        for bn in bgs:
            for v in V3:
                im = Image.open(brd / f"gs__{h}__{bn}__{v}__tex.png").convert("RGB")
                tiles.append(I.tile(im, [f"{h}px {bn[:8]}", {"m06": "M06", "v12_w2": "06.1", "v13": "06.2"}[v]], w=max(im.width, 84)))
        rows.append(I.grid(tiles, 12, f"{h} px", ""))
    W = max(r.width for r in rows)
    sheet = Image.new("RGB", (W, sum(r.height for r in rows) + 40), (12, 12, 12))
    d = ImageDraw.Draw(sheet)
    d.text((6, 4), "gameplay_scale_comparison", fill=(255, 255, 255), font=I.F15)
    d.text((6, 24), "run pose (elbows 75, knee_far 85, neck -5) rendered by Godot at 64-256 px on 4 backgrounds; M06 / 06.1 / 06.2 per background", fill=(190, 190, 190), font=I.F11)
    y = 40
    for r in rows:
        sheet.paste(r, (0, y))
        y += r.height
    sheet.save(out / "gameplay_scale_comparison.png")
    # holdout worst cases (worst 8 of the 06.2 candidate in the NEW sets, all 3 versions side by side)
    hd = R2 / "holdout_render"
    tiles = []
    for tag in ("holdout_v3", "near_limit_v3", "stress_v3"):
        for job, gap in hv["worst8"][tag]["v13"]:
            for v in V3:
                kk = job.rsplit("__", 1)[0] + "__" + v
                if (hd / f"{kk}__tex.png").exists():
                    tiles.append(I.tile(I.on_bg(hd / f"{kk}__tex.png").resize((170, 170)), [f"{tag}"[:24], job.split("__")[1][:24], f"{LAB[v][:12]}" + (f"  vis {gap}px" if v == "v13" else "")]))
    I.grid(tiles, 9, "holdout_worst_cases", "8 worst measurements of the 06.2 candidate per NEW set (seed 20261230-32), Module 06 / 06.1 / 06.2 side by side").save(out / "holdout_worst_cases.png")
    # multi instance preview from the 48-frame motion renders
    md = R2 / "motions48/motion_render"
    fr = sorted(md.glob("crowd_run__v13__f*__tex.png"))
    if fr:
        f = fr[min(6, len(fr) - 1)].name.split("__")[2]
        tl = [I.tile(I.on_bg(md / f"crowd_run__{v}__{f}__tex.png", (46, 132, 56)), [f"{LAB[v]} - 22 instances, run {f}, CharacterDepthSorter"]) for v in V3 if (md / f"crowd_run__{v}__{f}__tex.png").exists()]
        I.grid(tl, 1, "multi_instance_preview", "each instance plays the run motion with its own phase (Godot, one SubViewport)").save(out / "multi_instance_preview.png")
    # texture integrity
    cd3 = {p["id"]: p for p in json.loads((MD / "character_definition_v3.json").read_text())["parts"]}
    cd4 = {p["id"]: p for p in json.loads((MD / "character_definition_v4.json").read_text())["parts"]}
    same = {pid: cd3[pid]["texture_path"] == cd4[pid]["texture_path"] and sha(ROOT / cd3[pid]["texture_path"].replace("res://", "")) == sha(ROOT / cd4[pid]["texture_path"].replace("res://", "")) for pid in cd3}
    tiles = []
    for h in (128, 256):
        for v in V3:
            im = Image.open(brd / f"gs__{h}__light__{v}__tex.png").convert("RGB")
            tiles.append(I.tile(im.resize((im.width * 2, im.height * 2), Image.NEAREST), [f"{h}px light x2", LAB[v][:16]]))
    lines = [f"{p}: {'same file+sha' if s else 'CHANGED (neck_v3, 06.2B)'}" for p, s in same.items()]
    I.grid(tiles, 6, "texture_integrity_comparison", "textures v3 -> v4: " + "; ".join(lines)[:260]).save(out / "texture_integrity_comparison.png")
    (R2 / "texture_integrity.json").write_text(json.dumps({"character_definition_v3_vs_v4_same_texture": same,
                                                           "changed": [p for p, s in same.items() if not s]}, indent=1))
    names = sorted(p.name for p in out.glob("*.png"))
    print(len(names), names)
    return 0


if __name__ == "__main__":
    sys.exit(main())
