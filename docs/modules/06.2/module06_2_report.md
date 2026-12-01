# Module 06.2 — Targeted Texture Repair & Final Rig Validation

**Trạng thái:** IMPLEMENTED — CHỜ NGHIỆM THU (không APPROVED).  **Khuyến nghị:** `READY_WITH_ACCEPTANCE_REQUIRED`

Số liệu dưới đây được sinh tự động từ kết quả đo (Godot 4.7.2 render, llvmpipe) — không có số nào gõ tay. Metric khe hở = metric Module 06 (excess so với chính variant đó ở rest / thành phần lớn nhất).

## 1. Tóm tắt

- Ứng viên cuối: `character_definition_v4.json` (neck_v3) + `mesh_definition_v1_3.json` (1283 vertices / 2063 triangles) + `skin_weights_definition_v3.json`. 22 Bone2D, 7 Polygon2D, 3 Sprite2D rigid — không đổi.
- Lắp ráp theo từng bộ phận (06.2D), mỗi bộ phận dùng đúng weights sinh cho topology của nó (không copy weight theo index):
  - **neck** → variant N: N halves the neck wedge (-10: 98->48 px, -5: 41->21 px) with no new error; X fills it but visibly changes the rest pose (rejected); A/B keep the full wedge
  - **arm_near** → variant A: B (06.1) regressed elbow_near motion (82 -> 151 px) and +90 (largest 84); A restores Module 06 behaviour (motion 82 px, +90 largest 19)
  - **arm_far** → variant D: D is the only variant meeting +75 (<=12 / <=7) while keeping +90; +45/+60 are worse than Module 06 (NEEDS_REVIEW), motion elbow_far 690 -> 268 px
  - **leg_far** → variant B: D / E are much worse at +45..+60 (60: 85 / 79 px); B keeps +75 (14/9) but misses the +60 target (24/3 vs <=12/<=3)
  - **leg_near** → variant B: 06.2H: keep 06.1 (no regression to fix)
  - **torso** → variant B: keep 06.1; hard cap upper_arm->torso <= 0.35 enforced on the final arrays (5 vertices, max change 0.0054)
  - **pelvis** → variant B: 06.2H: keep 06.1 hip
- 06.2I: cap cứng upper_arm→torso ≤ 0.35 áp lên mảng weight cuối (5 vertex torso, thay đổi tối đa 0.0054). Module 06 (0.373) và 06.1 (0.3554) đều vượt cap này.

## 2. Kết quả theo mục tiêu 06.2 (Module 06 → 06.1 → 06.2, excess/largest px)

| ID | Khớp | Module 06 | 06.1 | 06.2 | Mục tiêu | Kết quả |
|---|---|---|---|---|---|---|
| B03a | neck -5° | 41/20 | 42/20 | 21/18 | ≤8/≤4 | **KHÔNG ĐẠT** |
| B03b | neck -10° | 98/95 | 103/101 | 48/46 | ≤19/≤19 | **KHÔNG ĐẠT** |
| B04a | elbow_far +75° | 64/36 | 34/32 | 10/7 | ≤12/≤7 | ĐẠT |
| B04b | elbow_far +90° | 176/171 | 1/-1 | 2/0 | ≤3/≤2 | ĐẠT |
| B06a | knee_far +60° | 60/55 | 24/3 | 24/3 | ≤12/≤3 | **KHÔNG ĐẠT** |
| B06b | knee_far +75° | 161/158 | 14/9 | 14/9 | ≤14/≤9 | ĐẠT |

elbow_far +45/+60 (excess/largest, M06 / 06.1 / 06.2): {45: {'m06': [13, 2], 'v12_w2': [37, 27], 'v13': [38, 30]}, 60: {'m06': [24, 7], 'v12_w2': [37, 32], 'v13': [39, 34]}} → 06.2 vẫn **xấu hơn Module 06** ở hai góc này.  
elbow_near +90: {'m06': [2, 19], 'v12_w2': [71, 84], 'v13': [2, 19]} (06.1 làm hỏng 84 px, 06.2 trở về mức Module 06).

## 3. Cổ (P0 — A10/A19/B03)

- 3 nhóm phương pháp (giới hạn của spec): (1) texture coverage ẩn: `neck_v3.png` thêm 1182 px chỉ ở vùng head/torso che (alpha ≥ 252) — pixel gốc giữ nguyên (True); (2) mesh v1_3 neck + weights cục bộ (rigid pair cổ→ngực) — không thêm cải thiện; (3) thử nghiệm `neck_v3x` lấp cả vùng nhìn thấy ở rest — lấp hết khe nhưng làm đổi silhouette rest (da thừa cạnh cằm) → **loại**.
- Phần còn lại: 1066 px cần lấp nằm ở vùng **nhìn thấy ở rest** (alpha 0 / dải AA cằm–cổ áo) — không thể lấp mà giữ rest pixel-identical.
- Kết quả: neck -10° 98/95 → 48/46 px; -5° 41/20 → 21/18 px (~50 %, mục tiêu 80 % không đạt).
- Rest pose (B02): 1178 px khác, tối đa 3 mức màu, bbox/ground giữ nguyên — do neck_v3 nằm dưới alpha 253–254 của head/torso (TD-08). Ghi NEEDS_REVIEW, không tự áp tolerance.

## 4. Chuyển động liên tục (48 frame; cột 24f = cùng cách lấy mẫu 06.1)

| Motion | M06 24f | 06.1 24f | 06.2 24f | 06.2 48f | frames | inv |
|---|---|---|---|---|---|---|
| elbow_near | 82 | 112 | 82 | 188 | 48 | 0 |
| elbow_far | 690 | 224 | 268 | 486 | 48 | 0 |
| knee_near | 512 | 234 | 234 | 484 | 48 | 0 |
| knee_far | 500 | 188 | 188 | 456 | 48 | 0 |
| neck | 551 | 516 | 515 | 1101 | 48 | 0 |
| shoulder | 48 | 38 | 44 | 94 | 48 | 0 |
| hip | 0 | 0 | 0 | 0 | 48 | 0 |
| idle | 151 | 214 | 169 | 377 | 48 | 0 |
| run | 2798 | 1729 | 1050 | 1916 | 48 | 0 |
| sprint | 2112 | 1501 | 921 | 1619 | 48 | 0 |
| pass | 564 | 597 | 568 | 1288 | 48 | 0 |
| shoot | 802 | 608 | 766 | 1602 | 48 | 0 |
| celebration | 2105 | 2296 | 1496 | 2935 | 48 | 0 |

4 regression của 06.1: elbow_near: 82 → 112 → 82 (đã xử lý); idle: 151 → 214 → 169 (**còn**); pass: 564 → 597 → 568 (đã xử lý); celebration: 2105 → 2296 → 1496 (đã xử lý)

## 5. Acceptance A01–A24

| ID | Tiêu chí | Trạng thái |
|---|---|---|
| A01 | accepted input assets unchanged | PASS |
| A02 | rest pose pixel-identical to Module 06 | NEEDS_REVIEW |
| A03 | no triangle inversion in production range | PASS |
| A04 | no degenerate triangle in production range | PASS |
| A05 | no invalid weights (final Godot arrays) | PASS |
| A06 | no cross-leg / cross-side leakage | PASS |
| A07 | pelvis deformation not worse | PASS |
| A08 | elbow_far +75 target / +90 kept / +45..60 not worse than Module 06 | NEEDS_REVIEW |
| A09 | knee_far +60 target / +75 kept | NEEDS_REVIEW |
| A10 | neck -5/-10 targets (<=8/4, <=19/19, >= 80 %) | FAIL |
| A11 | no significant new outline breaks | NEEDS_REVIEW |
| A12 | foot not separated from shin | PASS |
| A13 | hidden hip reconstruction not exposed beyond tolerance | PASS |
| A14 | all earlier regressions keep their accepted state | PASS |
| A15 | no serious defect in intermediate production motion frames | NEEDS_REVIEW |
| A16 | multi-character depth sorting: no wrong-order pixels | PASS |
| A17 | CPU/GPU deformation consistency >= accepted | PASS |
| A18 | shoulder silhouette not worse than Module 06 | PASS |
| A19 | neck/collar contour smoother | NEEDS_REVIEW |
| A20 | inner elbow/knee crease more natural | NEEDS_REVIEW |
| A21 | stress range improved without hurting production | NEEDS_REVIEW |
| A22 | build/validation caching effective | PASS |
| A23 | TD and geometry hash separated in the new version | PASS |
| A24 | no significant unexplained runtime regression | PASS |

## 6. Acceptance B01–B15

| ID | Tiêu chí | Trạng thái |
|---|---|---|
| B01 | asset integrity (nothing accepted overwritten) | PASS |
| B02 | rest pose pixel-identical to 06.1 | NEEDS_REVIEW |
| B03 | neck coverage targets | FAIL |
| B04 | elbow_far | NEEDS_REVIEW |
| B05 | elbow_near: no new significant error, motion not worse than Module 06 | PASS |
| B06 | knee_far | NEEDS_REVIEW |
| B07 | hip and pelvis not regressed | PASS |
| B08 | production geometry (no inversion / degeneration) | PASS |
| B09 | all hard weight constraints (incl. upper_arm->torso cap 0.35) | PASS |
| B10 | continuous motion: 4 regressions removed or NEEDS_REVIEW | NEEDS_REVIEW |
| B11 | visual quality 96-256 px (+64 px check) | NEEDS_REVIEW |
| B12 | no significant unexplained runtime regression | PASS |
| B13 | 22 characters independent | PASS |
| B14 | earlier modules keep their accepted state | PASS |
| B15 | traceability (version, hash, provenance of every changed texture/mesh/weights/code) | PASS |

## 7. Hình học, weights, holdout

- Weight validation trên mảng Godot cuối: PASS (chuẩn hoá unorm16 khớp Godot, ≤4 influence, không âm, không cross-side, cô lập vùng pelvis, cap 0.35, anchor).
- Godot tests: mesh v1_3 0 lỗi, weighted v3 0 lỗi; D01–D11 0 lỗi; D11 CPU/GPU 0.000292 px; overlap PASS.

Holdout (bộ mới seed 20261230–32 chưa từng dùng để tune):

| Set | poses | inv prod M06 | 06.1 | 06.2 | inv all M06 | 06.1 | 06.2 | vis gap M06 | 06.1 | 06.2 |
|---|---|---|---|---|---|---|---|---|---|---|
| holdout_v3 | 120 | 0 | 0 | 0 | 0 | 0 | 0 | 5025 | 3175 | 2710 |
| near_limit_v3 | 40 | 0 | 0 | 0 | 0 | 0 | 0 | 708 | 459 | 364 |
| stress_v3 | 40 | 0 | 0 | 0 | 7 | 31 | 30 | 574 | 387 | 296 |
| holdout_m06 | 120 | 0 | 0 | 0 | 0 | 0 | 0 | 4529 | 2891 | 2397 |
| holdout_v2 | 120 | 0 | 0 | 0 | 0 | 0 | 0 | 4860 | 3516 | 2786 |

- Stress (ngoài giới hạn production, không đổi limit): CPU stress group {'m06': 12, 'v12_w2': 37, 'v13': 40}; Godot sweeps {'m06': 13, 'v12_w2': 15, 'v13': 20}. Nguyên nhân: forearm_far > 90°, shin_far > 100°.
- Outline breaks (max/job production): {'m06': 4, 'v12_w2': 5, 'v13': 5}.

## 8. Hiệu năng (llvmpipe — chỉ so sánh tương đối)

- 22 nhân vật animated, median frame ms: {'m06': 41.277, 'v12_w2': 39.576, 'v13': 39.195}; combined: {'m06': 39.455, 'v12_w2': 40.565, 'v13': 39.603}.
- Build cold/warm: m06: 45.61/7.78 ms; v12_w2: 33.42/11.29 ms; v13: 34.46/12.07 ms

## 9. Regression

- Module 04–06: PASS; 06.1 runtime tests lỗi: 0; assets so với baseline 06.2 (b4fa70d): 369/370 giống byte, đổi: ['assets/characters/base/metadata/technical_debt.json'].

## 10. Technical debt

- **TD-06** OPEN→OPEN: 06.2K: far-arm outline still OPEN - at 96-256 px gameplay scale the 1-2 px fringe is not distinguishable (gameplay_scale_comparison.png); no texture change made.
- **TD-08** OPEN→OPEN: 06.2: still untouched (no alpha quantisation). Consequence documented: hidden neck coverage under head/torso interior alpha 253-254 is visible by <= 3 levels at rest (1178 px) -> B02 NEEDS_REVIEW.
- **TD-10** PARTIALLY_RESOLVED→PARTIALLY_RESOLVED: 06.2: Windows runners (run_module06_2_verification.ps1/.bat) written but NOT_TESTED.
- **TD-16** RESOLVED→OPEN: 06.2M stress analysis (stress poses only, limits unchanged): stress-group inversions m06 12, 06.1 37, 06.2 40; driven by forearm_far > 90 deg and shin_far > 100 deg (beyond production). Production 0.
- **TD-17** OPEN→OPEN: 06.2 llvmpipe, 22 animated: m06 41.277 / 06.1 39.576 / 06.2 39.195 ms median frame; still software GL -> OPEN until a real device.
- **TD-22** PARTIALLY_RESOLVED→PARTIALLY_RESOLVED: 06.2E/G: arm_far = mesh v1.2 p2 + local re-optimisation (contact 75 deg): elbow_far +75 64/36 -> 10/7 px, +90 kept (2/0); +45/+60 still above Module 06 ({45: {'m06': [13, 2], 'v12_w2': [37, 27], 'v13': [38, 30]}, 60: {'m06': [24, 7], 'v12_w2': [37, 32], 'v13': [39, 34]}}); knee_far +60 24/3 (target 12/3 not met, leg_far variants D/E worse).
- **TD-24** OPEN→PARTIALLY_RESOLVED: 06.2B neck_v3 (pose-aware hidden coverage, +1182 px only where head/torso alpha >= 252 at rest) + mesh v1_3 neck + local weights: neck -10: 98/95 -> 48/46 px, -5: 41/20 -> 21/18 px (targets <=19/19 and <=8/4 NOT met). Remaining wedge = pixels visible at rest (alpha 0 / AA band of chin and collar): 1066 px could only be filled by changing the rest pose (experimental neck_v3x filled it but altered t
- **TD-25** OPEN→PARTIALLY_RESOLVED: 06.2: elbow_near restored to Module 06 (arm_near variant A); four motion regressions re-measured with the 06.1 sampling: elbow_near 82->82; idle 151->169; pass 564->568; celebration 2105->1496. Production poses worse than Module 06 remaining: elbow_far +45/+60.
- **TD-26** OPEN→OPEN: 06.2: local re-optimisation of single parts (frozen others) instead of global re-runs; budget unchanged; elbow_far 75 target reached with a part-local problem.
- **TD-27** →PARTIALLY_RESOLVED: the optimiser treats local_bone_constraints.cap (torso <- upper_arm <= 0.35) as a penalty: Module 06 reached 0.373, 06.1 0.3554. 06.2I enforces it as a hard post-pass (hard_caps.py) on the final arrays only.

## 11. Lỗi còn lại & quyết định cần chủ dự án

- P0 A10/B03 neck: -10 48/46 px (target 19/19), -5 21/18 (target 8/4); Module 06 98/95 and 41/20
- B02 rest pose: 1178 px differ by <= 3 levels (neck_v3 under TD-08 alpha); bbox/ground identical
- A08 elbow_far +45/+60 worse than Module 06: {45: {'m06': [13, 2], 'v12_w2': [37, 27], 'v13': [38, 30]}, 60: {'m06': [24, 7], 'v12_w2': [37, 32], 'v13': [39, 34]}}
- A09/B06 knee_far +60: 24/3 px (target 12/3)
- A15 motions above Module 06 (24f sampling): {'idle': [151, 169]}
- A21 stress inversions (beyond production): {'m06': 12, 'v12_w2': 37, 'v13': 40}
- A11 outline breaks per job max: {'m06': 4, 'v12_w2': 5, 'v13': 5}

Phương án cho cổ (cần chọn):

1. Chấp nhận có điều kiện khe cổ còn lại (~50 % Module 06, ở gameplay scale khó thấy — xem gameplay_scale_comparison.png) — chi phí 0.
2. Giới hạn neck extension ≤ -5° trong Animation Editor (Module 07) — chi phí thấp, không đổi asset.
3. Cho phép đổi rest pose ở vùng cằm/cổ áo (texture neck_v4 nhìn thấy được) — cần duyệt hình ảnh, rest không còn pixel-identical.
4. Rollback cổ về neck_v2 (rest pixel-identical tuyệt đối, khe cổ như 06.1).

## 12. Tái lập

```
./run_module06_2_verification.sh --validate     # chỉ kiểm chứng ứng viên cuối
./run_module06_2_verification.sh --all          # tái sinh toàn bộ
```
Windows: `run_module06_2_verification.ps1/.bat` (NOT_TESTED).

Module 07 **chưa bắt đầu** — chờ nghiệm thu 06.2.
