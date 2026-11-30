# Module 06.1 — Deformation Refinement, Corrective Skinning & Optimization

Sinh tự động bởi `build_report_md.py` từ các báo cáo JSON trong `tests/deformation_refine/results/`. Ngày: 2026-11-30T18:16:30+07:00.

## A. Tổng quan

- **Module status: FAIL** (P0 PASS 12/17; FAIL: A10; NEEDS_REVIEW: A08, A09, A11, A15; NOT_TESTED: -).
- **Đề xuất: NEEDS_MODULE_06_2**. Không tự chuyển sang Module 07.
- Đã triển khai:
  - 06.1A audit baseline: tái hiện lỗi Module 06 trong ±3 px, phân loại 8 lớp gap (part gap, inner padding, silhouette, AA, occluded, texture, mesh/weight).
  - 06.1B mesh v1.2 crease-aware: padding trong khuỷu/gối thử 1/2/3 px, chọn **3 px** bằng render Godot thật; 1 px bị loại vì cắt pixel alpha (M13).
  - 06.1C skin weights v2: falloff bất đối xứng (elbow_far, knee, shoulder), curvature + volume term, crease-contact term, inversion-refine bắt buộc 0 inversion production, holdout mới seed 20261201 (120 + 40 near-limit + 40 stress), export unorm16 Godot-exact giữ nguyên.
  - 06.1H corrective: angle-blend (closed form, rest offset = 0, bật/tắt) đã cài và benchmark nhưng **bị loại khỏi production** (gây 4–7 inversion production, không giảm gap) — giữ ở chế độ EXPERIMENTAL, mặc định tắt.
  - 06.1I TD với lịch sử; 06.1J cache offline (weights, render) + runtime (validation, corrective); 06.1K regression; 06.1L 13 motion, 14 GIF, 18 ảnh.
- Chưa thực hiện / không đạt:
  - Neck −5/−10: không sửa được bằng mesh/weight (vùng lộ không có texture) → cần texture thử nghiệm (TD-24), chưa làm vì cần quyết định của người dùng.
  - elbow_far +75 và knee_far +60 chưa đạt mục tiêu −80 %.
  - Windows runner (.ps1/.bat) và thiết bị mobile: NOT_TESTED.
- Quyết định kỹ thuật: không đổi phép đo baseline, không giảm góc test, không đổi threshold cũ; elbow_near giữ field Module 06 (bản v2 ban đầu làm crease elbow_near sâu hơn khi chạy run/sprint: 133 → 1184 px).

## B. So sánh trước và sau

Mục tiêu −80 % tại các pose production lỗi lớn (metric Module 06 không đổi):

| Joint | Góc | M06 excess | 06.1 excess | M06 largest | 06.1 largest | Cải thiện excess | Cải thiện largest | Inversion | Đạt 80 % |
|---|---|---|---|---|---|---|---|---|---|
| elbow_far | +75 | 64 | 34 | 36 | 32 | 46.9 % | 11.1 % | 0 | KHÔNG |
| elbow_far | +90 | 176 | 1 | 171 | -1 | 99.4 % | 100.0 % | 0 | ĐẠT |
| knee_far | +60 | 60 | 24 | 55 | 3 | 60.0 % | 94.5 % | 0 | KHÔNG |
| knee_far | +75 | 161 | 14 | 158 | 9 | 91.3 % | 94.3 % | 0 | ĐẠT |
| neck | -5 | 41 | 42 | 20 | 20 | -2.4 % | 0.0 % | 0 | KHÔNG |
| neck | -10 | 98 | 103 | 95 | 101 | -5.1 % | -6.3 % | 0 | KHÔNG |

Bảng đầy đủ mọi góc production/stress của các joint chính (visible = gap trong suốt nhìn thấy trên nhân vật đầy đủ):

| Joint | Góc | Lớp | M06 gap | 06.1 gap | M06 largest | 06.1 largest | M06 visible | 06.1 visible | Inversion M06/06.1 | Visual |
|---|---|---|---|---|---|---|---|---|---|---|
| elbow_near | -5 | PRODUCTION | 11 | 7 | 0 | -1 | 11 | 7 | 0/0 | tốt hơn |
| elbow_near | +15 | PRODUCTION | 9 | 10 | 2 | 0 | 10 | 12 | 0/0 | tương đương |
| elbow_near | +30 | PRODUCTION | 0 | 1 | 3 | 0 | 1 | 1 | 0/0 | tương đương |
| elbow_near | +45 | PRODUCTION | -7 | 4 | 0 | 0 | -12 | -1 | 0/0 | xấu hơn |
| elbow_near | +60 | PRODUCTION | 5 | -1 | 3 | 1 | 0 | -7 | 0/0 | tốt hơn |
| elbow_near | +75 | PRODUCTION | 13 | 6 | 12 | 7 | -1 | -2 | 0/0 | tương đương |
| elbow_near | +90 | PRODUCTION | 2 | 71 | 19 | 84 | -11 | 26 | 0/0 | xấu hơn |
| elbow_near | +105 | STRESS | -20 | -4 | -1 | 3 | -17 | -1 | 1/0 | xấu hơn |
| elbow_near | +120 | STRESS | -29 | -19 | -2 | -2 | -26 | -17 | 2/1 | xấu hơn |
| elbow_far | -5 | PRODUCTION | 2 | 5 | -1 | 0 | 2 | 1 | 0/0 | tương đương |
| elbow_far | +15 | PRODUCTION | 8 | 9 | -1 | -1 | 3 | 4 | 0/0 | tương đương |
| elbow_far | +30 | PRODUCTION | 6 | 9 | 1 | 0 | 3 | 4 | 0/0 | tương đương |
| elbow_far | +45 | PRODUCTION | 13 | 37 | 2 | 27 | 8 | 36 | 0/0 | xấu hơn |
| elbow_far | +60 | PRODUCTION | 24 | 37 | 7 | 32 | 22 | 35 | 0/0 | xấu hơn |
| elbow_far | +75 | PRODUCTION | 64 | 34 | 36 | 32 | 59 | 35 | 0/0 | tốt hơn |
| elbow_far | +90 | PRODUCTION | 176 | 1 | 171 | -1 | 171 | -3 | 0/0 | tốt hơn |
| elbow_far | +105 | STRESS | 37 | 1 | 21 | 0 | 32 | 1 | 1/3 | tốt hơn |
| elbow_far | +120 | STRESS | 5 | 3 | 1 | -1 | 5 | -1 | 2/4 | tốt hơn |
| knee_near | -5 | PRODUCTION | -5 | 2 | 1 | 0 | -3 | 2 | 0/0 | xấu hơn |
| knee_near | +15 | PRODUCTION | -4 | 1 | -2 | 0 | -3 | 2 | 0/0 | xấu hơn |
| knee_near | +30 | PRODUCTION | 3 | 2 | -2 | 0 | 4 | 4 | 0/0 | tương đương |
| knee_near | +45 | PRODUCTION | 8 | 0 | 3 | 0 | 11 | 4 | 0/0 | tốt hơn |
| knee_near | +60 | PRODUCTION | 40 | -2 | 22 | 7 | 43 | 0 | 0/0 | tốt hơn |
| knee_near | +75 | PRODUCTION | 23 | 29 | 11 | 45 | 28 | 31 | 0/0 | tương đương |
| knee_near | +90 | PRODUCTION | 8 | -19 | 20 | -3 | 13 | -14 | 0/0 | tốt hơn |
| knee_near | +105 | STRESS | -26 | -21 | -2 | -2 | -21 | -16 | 0/0 | xấu hơn |
| knee_near | +120 | STRESS | -31 | -31 | -4 | -4 | -26 | -26 | 1/2 | tương đương |
| knee_far | -5 | PRODUCTION | -1 | -2 | 1 | 1 | 0 | -2 | 0/0 | tương đương |
| knee_far | +15 | PRODUCTION | -3 | 9 | 0 | 3 | -4 | 8 | 0/0 | xấu hơn |
| knee_far | +30 | PRODUCTION | 2 | 3 | 2 | 1 | 2 | 2 | 0/0 | tương đương |
| knee_far | +45 | PRODUCTION | 5 | 1 | 1 | -1 | 5 | 0 | 0/0 | tốt hơn |
| knee_far | +60 | PRODUCTION | 60 | 24 | 55 | 3 | 59 | 25 | 0/0 | tốt hơn |
| knee_far | +75 | PRODUCTION | 161 | 14 | 158 | 9 | 141 | 1 | 0/0 | tốt hơn |
| knee_far | +90 | PRODUCTION | 26 | -10 | 36 | -2 | 27 | -9 | 0/0 | tốt hơn |
| knee_far | +105 | STRESS | -6 | -21 | 2 | -4 | -5 | -20 | 0/1 | tốt hơn |
| knee_far | +120 | STRESS | -17 | -27 | 1 | -3 | -16 | -26 | 0/2 | tốt hơn |
| neck | -15 | STRESS | 81 | 38 | 63 | 13 | 81 | 38 | 0/0 | tốt hơn |
| neck | -10 | PRODUCTION | 98 | 103 | 95 | 101 | 98 | 103 | 0/0 | xấu hơn |
| neck | -5 | PRODUCTION | 41 | 42 | 20 | 20 | 41 | 42 | 0/0 | tương đương |
| neck | +5 | PRODUCTION | -2 | -2 | -2 | -2 | -2 | -2 | 0/0 | tương đương |
| neck | +10 | PRODUCTION | -2 | -1 | -2 | -1 | -2 | -1 | 0/0 | tương đương |
| neck | +15 | STRESS | -2 | 0 | -2 | -1 | -2 | 0 | 0/0 | tương đương |
| shoulder_far | -45 | STRESS | 3 | 3 | 0 | 0 | 3 | 3 | 0/0 | tương đương |
| shoulder_far | -30 | PRODUCTION | 3 | 3 | 0 | 0 | 3 | 3 | 0/0 | tương đương |
| shoulder_far | -15 | PRODUCTION | 0 | 0 | 0 | 0 | 0 | 0 | 0/0 | tương đương |
| shoulder_far | +15 | PRODUCTION | 7 | 4 | 0 | 0 | 7 | 4 | 0/0 | tương đương |
| shoulder_far | +30 | PRODUCTION | 6 | 4 | 1 | 1 | 6 | 4 | 0/0 | tương đương |
| shoulder_far | +45 | STRESS | 8 | 5 | 2 | 2 | 8 | 5 | 0/0 | tương đương |
| hip_near | -60 | STRESS | 0 | 0 | 0 | 0 | 0 | 0 | 0/0 | tương đương |
| hip_near | -45 | STRESS | 0 | 0 | 0 | 0 | 0 | 0 | 0/0 | tương đương |
| hip_near | -30 | PRODUCTION | 0 | 0 | 0 | 0 | 0 | 0 | 0/0 | tương đương |
| hip_near | -15 | PRODUCTION | 0 | 0 | 0 | 0 | 0 | 0 | 0/0 | tương đương |
| hip_near | +15 | PRODUCTION | 0 | 0 | 0 | 0 | 0 | 0 | 0/0 | tương đương |
| hip_near | +30 | PRODUCTION | 0 | 0 | 0 | 0 | 0 | 0 | 0/0 | tương đương |
| hip_near | +45 | STRESS | 0 | 0 | 0 | 0 | 0 | 0 | 0/0 | tương đương |
| hip_near | +60 | STRESS | 0 | 0 | 0 | 0 | 0 | 0 | 4/2 | tương đương |

Holdout (Godot, đo tại mọi joint pose làm chuyển động; tổng visible gap):

| Tập | M06 | 06.1 | Inversion 06.1 |
|---|---|---|---|
| holdout_m06 | 4529 | 2891 | 0 |
| holdout_v2 | 4860 | 3516 | 0 |
| near_limit | 557 | 459 | 0 |
| stress_group | 1035 | 436 | 38 |
| production | 814 | 482 | 0 |

Motion 13 chuyển động (tổng visible gap các frame production; inversion production / stress):

| Motion | M06 | 06.1 | Inversion production | Inversion stress |
|---|---|---|---|---|
| elbow_near | 82 | 112 | 0 | 3 |
| elbow_far | 690 | 224 | 0 | 16 |
| knee_near | 512 | 234 | 0 | 6 |
| knee_far | 500 | 188 | 0 | 6 |
| neck | 551 | 516 | 0 | 0 |
| shoulder | 48 | 38 | 0 | 0 |
| hip | 0 | 0 | 0 | 0 |
| idle | 151 | 214 | 0 | 0 |
| run | 2798 | 1729 | 0 | 0 |
| sprint | 2112 | 1501 | 0 | 0 |
| pass | 564 | 597 | 0 | 0 |
| shoot | 802 | 608 | 0 | 0 |
| celebration | 2105 | 2296 | 0 | 0 |

## C. Mesh statistics

- Tổng vertex: 1228 → 1265; triangle: 1971 → 2034.
- Mesh thay đổi: neck (101/157 → 109/175), arm_near (196/315 → 202/317), arm_far (149/231 → 158/248), leg_near (244/399 → 243/397), leg_far (170/271 → 185/299)
- Mesh giữ nguyên: torso, pelvis
- Tổng bone influences (skin v2): 2191; max influences/vertex: 4.
- Corrective shape (EXPERIMENTAL, không dùng production): 353 vertex trên 8 joint.
- Python mesh tests v1.2: 78/78; Godot M-tests v1.2: fail 0 / 18; v1.2 + skin v2: fail 0 / 18.

## D. Performance (llvmpipe, chỉ để so sánh tương đối trên máy này, không phải FPS mobile)

| Variant | N | Kịch bản | Build ms | Frame median | Frame P95 | Pose update ms | Corrective ms | Draw calls | VRAM MB |
|---|---|---|---|---|---|---|---|---|---|
| m06 | 1 | rest | 6.56 | 10.785 | 16.024 | 0.0 | 0.0 | 10.0 | 28.82 |
| m06 | 1 | animated | 6.56 | 9.331 | 11.12 | 0.131 | 0.002 | 10.0 | 28.82 |
| m06 | 1 | combined | 6.56 | 9.103 | 12.931 | 0.132 | 0.002 | 10.0 | 28.82 |
| m06 | 11 | rest | 101.9 | 17.551 | 27.134 | 0.0 | 0.0 | 80.0 | 29.48 |
| m06 | 11 | animated | 101.9 | 19.567 | 24.531 | 1.091 | 0.007 | 80.0 | 29.48 |
| m06 | 11 | combined | 101.9 | 19.568 | 26.332 | 1.061 | 0.006 | 80.0 | 29.48 |
| m06 | 22 | rest | 202.63 | 25.143 | 34.908 | 0.0 | 0.0 | 157.0 | 30.22 |
| m06 | 22 | animated | 202.63 | 29.858 | 36.858 | 2.112 | 0.014 | 157.0 | 30.22 |
| m06 | 22 | combined | 202.63 | 33.17 | 46.22 | 2.345 | 0.014 | 157.0 | 30.22 |
| v12_w2 | 1 | rest | 9.57 | 9.549 | 12.358 | 0.0 | 0.0 | 10.0 | 28.82 |
| v12_w2 | 1 | animated | 9.57 | 10.697 | 14.646 | 0.145 | 0.002 | 10.0 | 28.82 |
| v12_w2 | 1 | combined | 9.57 | 8.933 | 11.813 | 0.134 | 0.002 | 10.0 | 28.82 |
| v12_w2 | 11 | rest | 69.72 | 19.225 | 23.945 | 0.0 | 0.0 | 80.0 | 29.5 |
| v12_w2 | 11 | animated | 69.72 | 19.934 | 27.948 | 1.054 | 0.007 | 80.0 | 29.5 |
| v12_w2 | 11 | combined | 69.72 | 19.878 | 25.251 | 1.191 | 0.007 | 80.0 | 29.5 |
| v12_w2 | 22 | rest | 151.16 | 26.188 | 34.959 | 0.0 | 0.0 | 157.0 | 30.26 |
| v12_w2 | 22 | animated | 151.16 | 33.452 | 39.922 | 2.28 | 0.014 | 157.0 | 30.26 |
| v12_w2 | 22 | combined | 151.16 | 30.06 | 38.12 | 2.316 | 0.014 | 157.0 | 30.26 |
| v12_w2_corrective | 1 | rest | 10.77 | 10.062 | 14.281 | 0.0 | 0.0 | 10.0 | 28.82 |
| v12_w2_corrective | 1 | animated | 10.77 | 10.576 | 14.461 | 0.136 | 0.182 | 10.0 | 28.82 |
| v12_w2_corrective | 1 | combined | 10.77 | 10.303 | 11.53 | 0.132 | 0.17 | 10.0 | 28.82 |
| v12_w2_corrective | 11 | rest | 68.99 | 16.149 | 24.534 | 0.0 | 0.0 | 80.0 | 29.5 |
| v12_w2_corrective | 11 | animated | 68.99 | 26.669 | 37.457 | 0.956 | 1.701 | 80.0 | 29.5 |
| v12_w2_corrective | 11 | combined | 68.99 | 29.683 | 37.061 | 1.061 | 1.76 | 80.0 | 29.5 |
| v12_w2_corrective | 22 | rest | 155.08 | 26.504 | 36.361 | 0.0 | 0.0 | 157.0 | 30.26 |
| v12_w2_corrective | 22 | animated | 155.08 | 51.62 | 64.6 | 2.102 | 3.568 | 157.0 | 30.26 |
| v12_w2_corrective | 22 | combined | 155.08 | 55.509 | 69.577 | 2.619 | 4.068 | 157.0 | 30.26 |

- Build m06: cold 53.95 ms, warm median 11.84 ms; validation cache hit/miss 5/1.
- Build v12_w2: cold 24.01 ms, warm median 8.71 ms; validation cache hit/miss 5/1.
- Build v12_w2_corrective: cold 20.78 ms, warm median 7.4 ms; validation cache hit/miss 5/1.
- Weights offline method_v1_on_mesh_v1_2: cold 528.9 s, warm 10.9 s.
- Weights offline v2: cold 748.8 s, warm 196.8 s.
- Render cache main: 486 hit / 162 miss trên 648 job.
- Render cache holdout: 1337 hit / 1337 miss trên 2674 job.
- Render cache motion: 1865 hit / 1865 miss trên 3730 job.

## E. Regression

- Trạng thái: **PASS**. Module 06 chạy lại: PASS 24, FAIL 0, NEEDS_REVIEW 5, STRESS_WARNING 1, NOT_TESTED 0 (giống hệt bản đã nghiệm thu: True).
- W22 rest pixel-identical: PASS; W29 (Module 04/05/05.1): PASS; C07: ACCEPTED_WITH_TOLERANCE.
- Weights v1 tái tạo trùng từng giá trị: True; file nghiệm thu được khôi phục byte-exact: True.
- Accepted assets changed: 0.
- Test mới 06.1 (Godot): D01 PASS, D02 PASS, D03 PASS, D04 PASS, D05 PASS, D06 PASS, D07 PASS, D08 PASS, D09 PASS, D10 PASS, D11-dump DUMPED
- Windows runner: NOT_TESTED. Mobile: NOT_TESTED.

## F. Technical Debt

- **TD-06**: OPEN → OPEN. 06.1: not modified (texture integrity rule). Proposal only: restrict the Module 01 fringe transfer to <= 2 px around the front core line and re-run 01 -> 02 -> 02.1 as a NEW texture version (v4) after approval. Visibility at gameplay scale documented in images/gameplay_scale_comparison.png and textu
- **TD-08**: OPEN → OPEN. 06.1: untouched by rule (no alpha quantisation). Distinction kept in the 06.1 audit: AA / interior-alpha pixels are classified separately and never counted as deformation gaps.
- **TD-10**: PARTIALLY_RESOLVED → PARTIALLY_RESOLVED. 06.1: Windows runners (run_module06_1_verification.ps1/.bat) written but NOT_TESTED (no Windows machine); llvmpipe results never close this item.
- **TD-17**: OPEN → OPEN. 06.1 llvmpipe, 22 animated: Module 06 29.858 ms vs 06.1 33.452 ms median frame; still llvmpipe only (software GL) -> stays OPEN until measured on a real Android/iOS device.
- **TD-23**: OPEN → PARTIALLY_RESOLVED. new versioned definitions (mesh_definition_v1_2.json, skin_weights_definition_v2.json, corrective_shapes_definition_v1.json) store only technical_debt_ref + geometry_hashes (TD changes never change them). Accepted v1/v1_1 definitions must stay byte-identical, so the old generators still embed the TD
- **TD-22**: OPEN → PARTIALLY_RESOLVED. mesh v1_2 (inner crease padding 3 px chosen by Godot renders among 1/2/3 px; 1 px cut alpha pixels -> rejected) + skin weights v2 (crease contact term). Production sum of positive excess (Module 06 metric): elbow_far 293 -> 132 px, knee_far 254 -> 51 px. Pockets at elbow_far 90 deg and knee_far 75 d
- **TD-24 (mới, OPEN)**
- **TD-25 (mới, OPEN)**
- **TD-26 (mới, OPEN)**

## G. Visual review

- Lỗi đã biến mất: khe trong khuỷu elbow_far +90 (171 → ~0 px), khe gối knee_far +75 (158 → ~9 px), knee_near +60, khe vai near.
- Lỗi còn thấy: neck −5/−10 (khe dưới cằm, do texture – TD-24), elbow_far +45…+75 (khe 30–40 px; ở +45/+60 xấu hơn Module 06), elbow_near +90 (visible 26 px, Module 06 không có).
- Motion có tổng gap production cao hơn Module 06 (TD-25): elbow_near 82→112, idle 151→214, pass 564→597, celebration 2105→2296.
- Ảnh cần xem: images/elbow_far_comparison.png, knee_far_comparison.png, neck_deformation_comparison.png, production_pose_contact_sheet.png, gameplay_scale_comparison.png, holdout_worst_cases.png.
- GIF cần xem: gifs/elbow_far_refinement.gif, knee_far_refinement.gif, neck_refinement.gif, run_preview.gif, sprint_preview.gif, celebration_preview.gif.
- GIF validation (Pillow): {'count': 14, 'pass': 14} — GIF hợp lệ về định dạng không có nghĩa là đạt chất lượng hình ảnh.

## H. Recommendation

**NEEDS_MODULE_06_2** — elbow_far 90 / knee_far 75 fixed, but elbow_far 75, knee_far 60 below the 80 % target and neck needs texture reconstruction (TD-24); no automatic acceptance.

Tiêu chí P0/P1:

| ID | Tiêu chí | Trạng thái |
|---|---|---|
| A01 | accepted input assets unchanged | PASS |
| A02 | rest pose pixel-identical to Module 06 | PASS |
| A03 | no triangle inversion in production range | PASS |
| A04 | no degenerate triangle in production range | PASS |
| A05 | no invalid weights | PASS |
| A06 | no cross-leg leakage | PASS |
| A07 | pelvis deformation not worse | PASS |
| A08 | elbow_far +75/+90 clearly improved (numbers + images) | NEEDS_REVIEW |
| A09 | knee_far +60/+75 clearly improved | NEEDS_REVIEW |
| A10 | neck -5/-10 clearly improved | FAIL |
| A11 | no significant new outline breaks | NEEDS_REVIEW |
| A12 | foot not separated from shin | PASS |
| A13 | hidden hip reconstruction not exposed beyond tolerance | PASS |
| A14 | all earlier regressions keep their accepted state | PASS |
| A15 | no serious defect in intermediate production motion frames | NEEDS_REVIEW |
| A16 | multi-character depth sorting: no wrong-order pixels | PASS |
| A17 | CPU/GPU deformation consistency >= accepted | PASS |
| A18 | shoulder silhouette smoother | PASS |
| A19 | neck/collar contour smoother | FAIL |
| A20 | inner elbow/knee crease more natural | NEEDS_REVIEW |
| A21 | stress range improved without hurting production | NEEDS_REVIEW |
| A22 | build/validation time improved by caching | PASS |
| A23 | TD and geometry hash separated in the new version | PASS |
| A24 | no significant unexplained runtime regression | PASS |
