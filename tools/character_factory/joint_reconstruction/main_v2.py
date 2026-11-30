"""Module 02.1 — Joint Reconstruction Refinement (versioned run; v1 output is the untouched baseline).

    python tools/character_factory/joint_reconstruction/main.py --base assets/characters/base --version v2 [--optimize] [--promote]

Writes *_v2 folders/files only. --promote copies v2 over the canonical Module 02 output AFTER validation
(no FAIL), keeping the v1 snapshot in versions/module02_v1 for rollback.
"""
from __future__ import annotations

import json
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw

import assembly_preview as ap
import boundary_classifier
import exporter
import joint_optimizer as jo
import motion_probe_v2 as mp2
import part_reconstructor
import refinement
import validator
from common import LOG, ReconError, load_module01, luminance, write_json

HERE = Path(__file__).resolve().parent
SUFFIX = "_v2"
FOCUS_V2 = [
    {"title": "Neck", "part": "neck", "box": [560, 380, 730, 560]},
    {"title": "Far shoulder + far arm", "part": "arm_far", "box": [630, 470, 880, 760]},
    {"title": "Torso shoulder under near sleeve", "part": "torso", "box": [430, 450, 650, 690]},
    {"title": "Waistband", "part": "pelvis", "box": [460, 660, 820, 800]},
    {"title": "Near hip", "part": "leg_near", "box": [430, 790, 650, 970]},
    {"title": "Far hip", "part": "leg_far", "box": [610, 790, 800, 970]},
    {"title": "Near ankle (sock in boot)", "part": "leg_near", "box": [420, 1020, 640, 1190]},
    {"title": "Far ankle (sock in boot)", "part": "leg_far", "box": [620, 1000, 820, 1170]},
]


def _clean_v2(root: Path) -> Path:
    for d in (f"parts_completed{SUFFIX}", f"reconstruction_masks{SUFFIX}", f"debug/reconstruction{SUFFIX}"):
        t = root / d
        if t.exists():
            shutil.rmtree(t)
        t.mkdir(parents=True)
    for f in (f"metadata/body_parts_completed{SUFFIX}.json", f"metadata/reconstruction_report{SUFFIX}.json",
              f"metadata/joint_optimization{SUFFIX}.json"):
        (root / f).unlink(missing_ok=True)
    return root / f"debug/reconstruction{SUFFIX}"


def idle_checks(m01, comp: np.ndarray) -> dict[str, Any]:
    src = m01.source
    char = (src[..., 3] > 0) & ~m01.stray
    opaque = char & (src[..., 3] >= 250)
    aa = char & (src[..., 3] < 250)
    d = np.abs(comp.astype(int) - src.astype(int))
    def stats(m):
        ch = np.any(d > 0, 2) & m
        return {"pixels": int(m.sum()), "changed": int(ch.sum()),
                "max_rgb": int(d[..., :3][ch].max()) if ch.any() else 0, "max_alpha": int(d[..., 3][ch].max()) if ch.any() else 0}
    def bbox(a):
        ys, xs = np.nonzero(a)
        return [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1]
    dark_s = (luminance(src[..., :3]) < 100) & (src[..., 3] > 128)
    dark_c = (luminance(comp[..., :3]) < 100) & (comp[..., 3] > 128)
    feet = {}
    for b in ("boot_near", "boot_far"):
        cols = np.nonzero(m01.masks[b].any(0))[0]
        def lowest(a):
            sub = a[:, cols]
            return int(np.nonzero(sub.any(1))[0].max())
        feet[b] = {"source_lowest_row": lowest(src[..., 3] >= 128), "composite_lowest_row": lowest(comp[..., 3] >= 128),
                   "x_range": [int(cols.min()), int(cols.max())]}
    return {"opaque": stats(opaque), "anti_aliased": stats(aa),
            "bbox_source": bbox(char), "bbox_composite": bbox((comp[..., 3] > 0) & ~m01.stray),
            "lineart_pixels_source": int(dark_s.sum()), "lineart_pixels_composite": int(dark_c.sum()),
            "lineart_xor": int((dark_s ^ dark_c).sum()), "ground_contact": feet,
            "ground_contact_unchanged": all(v["source_lowest_row"] == v["composite_lowest_row"] for v in feet.values())}


def before_after_v1_v2(m01, v1_parts, v2_parts, tile=260) -> Image.Image:
    font = ap._font(15)
    h, w = m01.h, m01.w
    b1 = {p.name: p for p in v1_parts}
    b2 = {p.name: p for p in v2_parts}
    rows = []
    for f in FOCUS_V2:
        x0, y0, x1, y1 = f["box"]
        sc = tile / max(x1 - x0, y1 - y0)
        size = (int((x1 - x0) * sc), int((y1 - y0) * sc))
        p1, p2 = b1[f["part"]], b2[f["part"]]
        full1, full2 = ap.place(p1, h, w), ap.place(p2, h, w)
        n1, n2 = ap.place_mask(p1, p1.new, h, w), ap.place_mask(p2, p2.new, h, w)
        raw = full1.copy(); raw[n1] = 0
        ims = [raw, ap.mark_new(full1, n1), full1, ap.mark_new(full2, n2), full2]
        tiles = [ap.on_checker(a[y0:y1, x0:x1]).resize(size, Image.NEAREST) for a in ims]
        row = Image.new("RGB", (5 * (size[0] + 12), size[1] + 30), (255, 255, 255))
        for i, t in enumerate(tiles):
            row.paste(t, (i * (size[0] + 12), 30))
        ImageDraw.Draw(row).text((4, 6), f"{f['title']}  -  raw | v1 (green) | v1 | v2 (green) | v2", font=font, fill=(0, 0, 0))
        rows.append(row)
    W = max(r.width for r in rows)
    out = Image.new("RGB", (W, sum(r.height + 8 for r in rows)), (255, 255, 255))
    y = 0
    for r in rows:
        out.paste(r, (0, y)); y += r.height + 8
    return out


def run_v2(args) -> int:
    t0 = time.time()
    try:
        cfg_path = args.config if args.config.name != "reconstruction_config.json" else HERE / "reconstruction_config_v2.json"
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        root = args.base
        LOG.info("== Module 02.1 Joint Reconstruction Refinement | config=%s", cfg_path.name)
        m01 = load_module01(root, cfg["global"]["lineart_luminance_threshold"])
        if not (root / "metadata" / "body_parts_completed.json").is_file():
            raise ReconError("Module 02 v1 baseline missing: run main.py without --version first.")
        dbg = _clean_v2(root)
        cls_map, cls_report = boundary_classifier.classify(m01, cfg)

        LOG.info("-- v1 reconstruction (same engine/config targets as the baseline)")
        v1 = part_reconstructor.reconstruct_all(m01, cfg)
        base_meta = json.loads((root / "metadata" / "body_parts_completed.json").read_text())
        mism = {p["name"]: (p["reconstructed_pixel_count"], int(v1[p["name"]].new_mask.sum())) for p in base_meta["parts"]
                if p["reconstructed_pixel_count"] != int(v1[p["name"]].new_mask.sum())}
        if mism:
            LOG.warning("v1 engine output differs from the stored baseline: %s", mism)
        v1_new = {n: r.new_mask for n, r in v1.items()}
        alphas = {n: r.rgba[..., 3].astype(np.float32) / 255 for n, r in v1.items()}

        LOG.info("-- Joint analysis + optimisation")
        ctxs = {n: jo.build_ctx(m01, cfg, cls_map, n, v1_new) for n in cfg["joints_v2"]}
        opt_file = HERE / "optimized_params_v2.json"
        if args.optimize or not opt_file.is_file():
            opt = {n: jo.optimise(m01, cfg, ctxs[n], alphas) for n in ctxs}
            write_json(opt_file, {"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                  "objective": cfg["optimizer"], "joints": {n: {"best": o["best"], "geometry": ctxs[n].geo}
                                                                            for n, o in opt.items()}})
            write_json(root / "metadata" / f"joint_optimization{SUFFIX}.json", {n: o for n, o in opt.items()})
        else:
            saved = json.loads(opt_file.read_text())["joints"]
            opt = {n: {"best": saved[n]["best"]} for n in ctxs}
            LOG.info("   using saved optimised parameters (%s); pass --optimize to search again", opt_file.name)

        LOG.info("-- Applying adaptive joint geometry")
        v2, apply_info = refinement.apply_v2(m01, cfg, cls_map, v1, opt, ctxs)
        targets_v2 = {n: r.targets for n, r in v2.items()}
        pivots_v2 = {n: o["best"]["pivot"] for n, o in opt.items()}
        meta = exporter.export(m01, cfg, v2, cls_map, cls_report, pivots_v2, root, SUFFIX,
                               {"version": "module02.1_v2", "baseline": "metadata/body_parts_completed.json (Module 02 v1)",
                                "rollback_snapshot": "versions/module02_v1/"})

        LOG.info("-- Idle assembly from disk (A protected / B actual layer composite)")
        meta, parts2 = ap.load_completed(root, f"body_parts_completed{SUFFIX}.json")
        _, parts1 = ap.load_completed(root)
        h, w = m01.h, m01.w
        mode_a = ap.mode_a_protected(parts2, h, w)
        mode_b = ap.mode_b_composite(parts2, h, w)
        comp_stats = ap.analyse_composite(m01, mode_b, parts2)
        idle = idle_checks(m01, mode_b)
        mode_b1 = ap.mode_b_composite(parts1, h, w)
        idle_v1 = idle_checks(m01, mode_b1)
        LOG.info("   v2 composite: opaque changed %d (max rgb %d) | AA changed %d | silhouette +%d/-%d | ground contact unchanged: %s",
                 idle["opaque"]["changed"], idle["opaque"]["max_rgb"], idle["anti_aliased"]["changed"],
                 comp_stats["silhouette_added_pixels"], comp_stats["silhouette_lost_pixels"], idle["ground_contact_unchanged"])

        previews: dict[str, str] = {}
        def save(img, name):
            (img if isinstance(img, Image.Image) else Image.fromarray(img)).save(dbg / name)
            previews[name] = f"debug/reconstruction{SUFFIX}/{name}"
        save(ap.parts_sheet(parts2, False, "Completed parts v2 (Module 02.1)"), "completed_parts_sheet_v2.png")
        save(ap.parts_sheet(parts2, True, "v2 reconstructed pixels in green"), "reconstruction_mask_preview_v2.png")
        save(before_after_v1_v2(m01, parts1, parts2), "before_after_v2.png")
        save(mode_b, "idle_assembly_composite_v2.png")
        diff = np.abs(mode_b.astype(int) - m01.source.astype(int)).max(2)
        dimg = np.zeros((h, w, 3), np.uint8)
        dimg[m01.source[..., 3] > 0] = (40, 40, 40)
        dimg[(diff > 0) & (m01.source[..., 3] >= 250)] = (255, 200, 0)
        dimg[(diff > 0) & (m01.source[..., 3] < 250) & (m01.source[..., 3] > 0)] = (0, 200, 255)
        dimg[diff > 8] = (255, 0, 0)
        save(dimg, "idle_difference_v2.png")

        LOG.info("-- Grouped motion probe (v1 vs v2, same gap metric v2)")
        sets = {"v1": {p.name: ap.place(p, h, w) for p in parts1}, "v2": {p.name: ap.place(p, h, w) for p in parts2}}
        order = [p.name for p in parts2]
        probe = mp2.run(m01, cfg, cls_map, sets, order, ctxs, opt)
        for r in probe["rows"]:
            LOG.info("   %-18s %-12s max gap  v1@v1piv %4d | v1@v2piv %4d | v2 %4d   stress v1 %s v2 %s", r["probe"], r["status"],
                     r["max_gap_v1_at_v1_pivot"], r["max_gap_v1_at_v2_pivot"], r["max_gap_v2_at_v2_pivot"],
                     r["max_stress_gap_v1"], r["max_stress_gap_v2"])
        s_v2, s_cmp = mp2.sheet(m01, probe, sets, order, ctxs)
        save(s_v2, "motion_probe_sheet_v2.png")
        save(s_cmp, "motion_comparison_v1_v2.png")
        save(mp2.pivot_preview(m01, ctxs, opt), "joint_pivot_preview.png")
        save(mp2.gameplay_scale(m01, cfg, sets, order, ctxs, opt, probe["H"]), "gameplay_scale_preview.png")
        gif_dir = dbg / "gifs"
        gif_dir.mkdir(exist_ok=True)
        gifs = {} if args.no_gif else mp2.gifs(m01, cfg, probe, sets, order, ctxs, opt, gif_dir)
        for k in gifs:
            previews[k] = f"debug/reconstruction{SUFFIX}/gifs/{k}"
        if gifs:
            write_json(gif_dir / "gif_validation.json", gifs)

        LOG.info("-- Validation")
        rows_valid = [r for r in probe["rows"] if not r["debug"]]
        val = validator.validate(m01, cfg, meta, parts2, mode_a, comp_stats, rows_valid, targets_v2, root, list(previews.values()))

        joints_table = {}
        for name, ctx in ctxs.items():
            row = next(r for r in probe["rows"] if r["group"] != "upper_body" and not r["debug"]
                       and cfg["motion_probe_v2"]["groups"][r["group"]].get("joint_v2") == name)
            b = opt[name]["best"]
            info2 = targets_v2[ctx.part].get(f"v2:{name}", {})
            joints_table[name] = {
                "reconstructed_part": ctx.part, "occluders": ctx.jc["occluders"], "moving_in_probe": ctx.jc["moving"],
                "pivot_v1": list(mp2.V1_PIVOTS[name]), "pivot_prior": ctx.geo["prior_pivot"], "pivot_v2": b["pivot"],
                "method_v1": next((t["method"] for t in v1[ctx.part].targets.values() if isinstance(t, dict) and "method" in t), None),
                "method_v2": f"joint_cap_v2 (ellipse kr={b['kr']}, kd={b['kd']}, cs={b['cs']}) + cel fill + exposure lineart",
                "new_pixels_part_v1": int(v1[ctx.part].new_mask.sum()), "new_pixels_part_v2": int(v2[ctx.part].new_mask.sum()),
                "new_pixels_joint_region_v2": info2.get("new_pixels"),
                "outline_pixels_v2": info2.get("outline_px"),
                "tested_values_deg": row["values"], "stress_values_deg": row["stress_values"],
                "max_gap_v1_at_v1_pivot": row["max_gap_v1_at_v1_pivot"], "max_gap_v1_at_v2_pivot": row["max_gap_v1_at_v2_pivot"],
                "max_gap_v2": row["max_gap_v2_at_v2_pivot"], "sum_gap_v1": row["sum_gap_v1_at_v1_pivot"], "sum_gap_v2": row["sum_gap_v2_at_v2_pivot"],
                "max_stress_gap_v1": row["max_stress_gap_v1"], "max_stress_gap_v2": row["max_stress_gap_v2"],
                "status": row["status"], "cases": row["cases"],
            }
        report = {
            "schema_version": "2.1.0", "version": "module02.1_v2",
            "overall_status": val["overall_status"], "status_counts": val["counts"],
            "gap_metric": "gap_metrics v2 (joint core ROI, open cut edges, between-parts test); v1 re-measured with the same metric",
            "joints": joints_table,
            "upper_body_bounce": next((r for r in probe["rows"] if r["group"] == "upper_body"), None),
            "debug_probes": [r for r in probe["rows"] if r["debug"]],
            "idle": {"v2": {**idle, **comp_stats}, "v1": idle_v1},
            "apply_info": apply_info,
            "checks": val["checks"],
            "previews": previews,
        }
        write_json(root / "metadata" / f"reconstruction_report{SUFFIX}.json", report)

        if args.promote:
            if val["overall_status"] == "FAIL":
                LOG.error("Not promoting: validation FAIL")
            else:
                for d in ("parts_completed", "reconstruction_masks"):
                    shutil.rmtree(root / d)
                    shutil.copytree(root / f"{d}{SUFFIX}", root / d)
                m = json.loads((root / "metadata" / f"body_parts_completed{SUFFIX}.json").read_text())
                for p in m["parts"]:
                    for k, v in list(p.items()):
                        if isinstance(v, str):
                            p[k] = v.replace(f"parts_completed{SUFFIX}/", "parts_completed/").replace(f"reconstruction_masks{SUFFIX}/", "reconstruction_masks/")
                write_json(root / "metadata" / "body_parts_completed.json", m)
                LOG.info("Promoted v2 to the canonical Module 02 output (v1 kept in versions/module02_v1).")
    except ReconError as exc:
        LOG.error("FAILED: %s", exc)
        return 1
    LOG.info("Done in %.1fs | %s | %s", time.time() - t0, val["overall_status"], val["counts"])
    return {"PASS": 0, "NEEDS_REVIEW": 3, "FAIL": 2}[val["overall_status"]]
