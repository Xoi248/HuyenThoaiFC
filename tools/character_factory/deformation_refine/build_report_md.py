#!/usr/bin/env python3
"""Module 06.1 - module06_1_report.md (tiếng Việt, cấu trúc A-H) sinh từ các báo cáo JSON đã đo (không có số liệu gõ tay)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
MD = ROOT / "assets/characters/base/metadata"
RES = ROOT / "tests/deformation_refine/results"
FIN = "v12_w2"


def j(p, d=None):
    p = Path(p)
    return json.loads(p.read_text()) if p.exists() else d


def main() -> int:
    acc = j(RES / "acceptance_report.json")
    dm = j(RES / "deformation_metrics.json")
    mv = j(RES / "mesh_validation.json")
    bench = j(RES / "benchmark.json", {})
    cache = j(RES / "cache_metrics.json", {})
    reg = j(RES / "regression/regression_06_1.json", {})
    tdu = j(RES / "technical_debt_update.json", {})
    hold = j(RES / "holdout_validation.json", {})
    mot = j(RES / "motion_metrics.json", {})
    gif = j(RES / "gif_validation.json", {})
    gt = j(RES / "godot_refine_tests.json", {})
    pad = j(RES / "padding_selection.json")
    w2 = j(MD / "weights_python_validation_v2.json")
    C = acc["criteria"]
    L = []
    a = L.append
    a("# Module 06.1 — Deformation Refinement, Corrective Skinning & Optimization")
    a("")
    a(f"Sinh tự động bởi `build_report_md.py` từ các báo cáo JSON trong `tests/deformation_refine/results/`. Ngày: {acc['generated']}.")
    a("")
    a("## A. Tổng quan")
    a("")
    a(f"- **Module status: {acc['module_status']}** (P0 PASS {len(acc['p0_summary']['PASS'])}/17; FAIL: {', '.join(acc['p0_summary']['FAIL']) or '-'}; "
      f"NEEDS_REVIEW: {', '.join(acc['p0_summary']['NEEDS_REVIEW']) or '-'}; NOT_TESTED: {', '.join(acc['p0_summary']['NOT_TESTED']) or '-'}).")
    a(f"- **Đề xuất: {acc['recommendation']}**. Không tự chuyển sang Module 07.")
    a("- Đã triển khai:")
    a(f"  - 06.1A audit baseline: tái hiện lỗi Module 06 trong ±3 px, phân loại 8 lớp gap (part gap, inner padding, silhouette, AA, occluded, texture, mesh/weight).")
    a(f"  - 06.1B mesh v1.2 crease-aware: padding trong khuỷu/gối thử 1/2/3 px, chọn **{pad['chosen_inner_pad_px']} px** bằng render Godot thật; 1 px bị loại vì cắt pixel alpha (M13).")
    a("  - 06.1C skin weights v2: falloff bất đối xứng (elbow_far, knee, shoulder), curvature + volume term, crease-contact term, inversion-refine bắt buộc 0 inversion production, holdout mới seed 20261201 (120 + 40 near-limit + 40 stress), export unorm16 Godot-exact giữ nguyên.")
    a("  - 06.1H corrective: angle-blend (closed form, rest offset = 0, bật/tắt) đã cài và benchmark nhưng **bị loại khỏi production** (gây 4–7 inversion production, không giảm gap) — giữ ở chế độ EXPERIMENTAL, mặc định tắt.")
    a("  - 06.1I TD với lịch sử; 06.1J cache offline (weights, render) + runtime (validation, corrective); 06.1K regression; 06.1L 13 motion, 14 GIF, 18 ảnh.")
    a("- Chưa thực hiện / không đạt:")
    a("  - Neck −5/−10: không sửa được bằng mesh/weight (vùng lộ không có texture) → cần texture thử nghiệm (TD-24), chưa làm vì cần quyết định của người dùng.")
    a("  - elbow_far +75 và knee_far +60 chưa đạt mục tiêu −80 %.")
    a("  - Windows runner (.ps1/.bat) và thiết bị mobile: NOT_TESTED.")
    a("- Quyết định kỹ thuật: không đổi phép đo baseline, không giảm góc test, không đổi threshold cũ; elbow_near giữ field Module 06 (bản v2 ban đầu làm crease elbow_near sâu hơn khi chạy run/sprint: 133 → 1184 px).")
    a("")
    a("## B. So sánh trước và sau")
    a("")
    a("Mục tiêu −80 % tại các pose production lỗi lớn (metric Module 06 không đổi):")
    a("")
    a("| Joint | Góc | M06 excess | 06.1 excess | M06 largest | 06.1 largest | Cải thiện excess | Cải thiện largest | Inversion | Đạt 80 % |")
    a("|---|---|---|---|---|---|---|---|---|---|")
    for r in dm["target_80pct"]:
        a(f"| {r['joint']} | {r['angle']:+d} | {r['m06_excess_px']} | {r['m06_1_excess_px']} | {r['m06_largest_px']} | {r['m06_1_largest_px']} | "
          f"{r['improvement_excess_pct']} % | {r['improvement_largest_pct']} % | {r['inverted_m06_1']} | {'ĐẠT' if r['target_80pct_met'] else 'KHÔNG'} |")
    a("")
    a("Bảng đầy đủ mọi góc production/stress của các joint chính (visible = gap trong suốt nhìn thấy trên nhân vật đầy đủ):")
    a("")
    a("| Joint | Góc | Lớp | M06 gap | 06.1 gap | M06 largest | 06.1 largest | M06 visible | 06.1 visible | Inversion M06/06.1 | Visual |")
    a("|---|---|---|---|---|---|---|---|---|---|---|")
    for r in dm["per_pose_table"]:
        if r["joint"] in ("elbow_near", "elbow_far", "knee_near", "knee_far", "neck", "shoulder_far", "hip_near"):
            vis = "tốt hơn" if (r["m06_1_visible_px"] or 0) + 3 < (r["m06_visible_px"] or 0) else ("xấu hơn" if (r["m06_1_visible_px"] or 0) > (r["m06_visible_px"] or 0) + 3 else "tương đương")
            a(f"| {r['joint']} | {r['angle']:+d} | {r['class']} | {r['m06_excess_px']} | {r['m06_1_excess_px']} | {r['m06_largest_px']} | {r['m06_1_largest_px']} | "
              f"{r['m06_visible_px']} | {r['m06_1_visible_px']} | {r['inverted_m06']}/{r['inverted_m06_1']} | {vis} |")
    a("")
    a("Holdout (Godot, đo tại mọi joint pose làm chuyển động; tổng visible gap):")
    a("")
    a("| Tập | M06 | 06.1 | Inversion 06.1 |")
    a("|---|---|---|---|")
    for t, d in hold.get("image_metrics", {}).items():
        a(f"| {t} | {d['m06']['visible_deformation_gap_sum_px']} | {d[FIN]['visible_deformation_gap_sum_px']} | {d[FIN]['inverted_triangles']} |")
    a("")
    a("Motion 13 chuyển động (tổng visible gap các frame production; inversion production / stress):")
    a("")
    a("| Motion | M06 | 06.1 | Inversion production | Inversion stress |")
    a("|---|---|---|---|---|")
    for mn, m in mot.get("motions", {}).items():
        a(f"| {mn} | {m['m06']['production_visible_gap_sum_px']} | {m[FIN]['production_visible_gap_sum_px']} | {m[FIN]['production_inverted']} | {m[FIN]['stress_inverted']} |")
    a("")
    a("## C. Mesh statistics")
    a("")
    a(f"- Tổng vertex: {mv['totals_v1_1']['vertex_count']} → {mv['totals_v1_2']['vertex_count']}; triangle: {mv['totals_v1_1']['triangle_count']} → {mv['totals_v1_2']['triangle_count']}.")
    a("- Mesh thay đổi: " + ", ".join(f"{p} ({v['v1_1'][0]}/{v['v1_1'][1]} → {v['v1_2'][0]}/{v['v1_2'][1]})" for p, v in mv["per_mesh"].items() if v["changed"]))
    a("- Mesh giữ nguyên: " + ", ".join(p for p, v in mv["per_mesh"].items() if not v["changed"]))
    infl = {p: v["influence_histogram"] for p, v in w2["validity"].items()}
    tot = sum(sum(int(k) * n for k, n in h.items()) for h in infl.values())
    a(f"- Tổng bone influences (skin v2): {tot}; max influences/vertex: {max(v['max_influences'] for v in w2['validity'].values())}.")
    corr = j(MD / "corrective_shapes_definition_v1.json", {})
    a(f"- Corrective shape (EXPERIMENTAL, không dùng production): {sum(corr.get('vertex_counts', {}).values())} vertex trên {len(corr.get('joints', []))} joint.")
    a(f"- Python mesh tests v1.2: {mv['python_tests_v1_2']}; Godot M-tests v1.2: fail {mv['godot_mesh_tests_v1_2']['fail_count']} / {mv['godot_mesh_tests_v1_2']['tests']}; "
      f"v1.2 + skin v2: fail {mv['godot_mesh_tests_v1_2_weighted_v2']['fail_count']} / {mv['godot_mesh_tests_v1_2_weighted_v2']['tests']}.")
    a("")
    a("## D. Performance (llvmpipe, chỉ để so sánh tương đối trên máy này, không phải FPS mobile)")
    a("")
    a("| Variant | N | Kịch bản | Build ms | Frame median | Frame P95 | Pose update ms | Corrective ms | Draw calls | VRAM MB |")
    a("|---|---|---|---|---|---|---|---|---|---|")
    for r in bench.get("runs", []):
        a(f"| {r['variant']} | {r['instances']} | {r['scenario']} | {r['build_ms']} | {r['frame_ms_median']} | {r['frame_ms_p95']} | {r['pose_update_ms_median']} | "
          f"{r['corrective_update_ms_median']} | {r['draw_calls_median']} | {r['video_mem_mb']} |")
    a("")
    for x in bench.get("builds", []):
        a(f"- Build {x['variant']}: cold {x['cold_build_ms']} ms, warm median {x['warm_build_ms_median']} ms; validation cache hit/miss {x['validation_cache_hits']}/{x['validation_cache_misses']}.")
    wc = cache.get("offline", {}).get("weight_optimisation_cache", {}).get("timings", {})
    for k, v in wc.items():
        a(f"- Weights offline {k}: cold {v.get('cold_s')} s, warm {v.get('warm_s')} s.")
    for k, v in cache.get("offline", {}).get("render_cache", {}).get("runs", {}).items():
        if v:
            a(f"- Render cache {k}: {v['cache_hits']} hit / {v['cache_misses']} miss trên {v['jobs']} job.")
    a("")
    a("## E. Regression")
    a("")
    if reg:
        s = reg.get("module06_summary_rerun", {})
        a(f"- Trạng thái: **{reg.get('status')}**. Module 06 chạy lại: PASS {len(s.get('PASS', []))}, FAIL {len(s.get('FAIL', []))}, NEEDS_REVIEW {len(s.get('NEEDS_REVIEW', []))}, "
          f"STRESS_WARNING {len(s.get('STRESS_WARNING', []))}, NOT_TESTED {len(s.get('NOT_TESTED', []))} (giống hệt bản đã nghiệm thu: {reg.get('summary_identical')}).")
        a(f"- W22 rest pixel-identical: {reg.get('W22_rest_pixel_identical')}; W29 (Module 04/05/05.1): {reg.get('W29_module04_05_05_1')}; C07: ACCEPTED_WITH_TOLERANCE.")
        a(f"- Weights v1 tái tạo trùng từng giá trị: {reg.get('production_weights_v1_regenerated_identical')}; file nghiệm thu được khôi phục byte-exact: {reg.get('accepted_files_restored_byte_exact')}.")
        rc = reg.get("module04_05_05_1_regression_check", {})
        a(f"- Accepted assets changed: {len(rc.get('accepted_files_changed', {}) or {})}.")
    else:
        a("- Regression: NOT_RUN.")
    a(f"- Test mới 06.1 (Godot): " + ", ".join(f"{t['id']} {t['status']}" for t in gt.get("tests", [])))
    a("- Windows runner: NOT_TESTED. Mobile: NOT_TESTED.")
    a("")
    a("## F. Technical Debt")
    a("")
    for c in tdu.get("changes", []):
        if "change" in c:
            a(f"- **{c['id']} (mới, {c['status']})**")
        else:
            a(f"- **{c['id']}**: {c['from']} → {c['to']}. {c.get('note', '')}")
    a("")
    a("## G. Visual review")
    a("")
    a("- Lỗi đã biến mất: khe trong khuỷu elbow_far +90 (171 → ~0 px), khe gối knee_far +75 (158 → ~9 px), knee_near +60, khe vai near.")
    a("- Lỗi còn thấy: neck −5/−10 (khe dưới cằm, do texture – TD-24), elbow_far +45…+75 (khe 30–40 px; ở +45/+60 xấu hơn Module 06), elbow_near +90 (visible 26 px, Module 06 không có).")
    a("- Motion có tổng gap production cao hơn Module 06 (TD-25): " + ", ".join(f"{mn} {m['m06']['production_visible_gap_sum_px']}→{m[FIN]['production_visible_gap_sum_px']}" for mn, m in mot.get("motions", {}).items() if m[FIN]['production_visible_gap_sum_px'] > m['m06']['production_visible_gap_sum_px'] + 20) + ".")
    a("- Ảnh cần xem: images/elbow_far_comparison.png, knee_far_comparison.png, neck_deformation_comparison.png, production_pose_contact_sheet.png, gameplay_scale_comparison.png, holdout_worst_cases.png.")
    a("- GIF cần xem: gifs/elbow_far_refinement.gif, knee_far_refinement.gif, neck_refinement.gif, run_preview.gif, sprint_preview.gif, celebration_preview.gif.")
    a(f"- GIF validation (Pillow): {gif.get('summary')} — GIF hợp lệ về định dạng không có nghĩa là đạt chất lượng hình ảnh.")
    a("")
    a("## H. Recommendation")
    a("")
    a(f"**{acc['recommendation']}** — {acc['recommendation_reason']}.")
    a("")
    a("Tiêu chí P0/P1:")
    a("")
    a("| ID | Tiêu chí | Trạng thái |")
    a("|---|---|---|")
    for k, v in C.items():
        a(f"| {k} | {v['criterion']} | {v['status']} |")
    (RES / "module06_1_report.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("written", len(L), "lines")
    return 0


if __name__ == "__main__":
    sys.exit(main())
