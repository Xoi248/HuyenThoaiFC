# Module 08.2 – Golden Motion Quality Gate (báo cáo ứng viên, chưa nghiệm thu)

Phạm vi: **Golden Six**. Trạng thái dưới đây là của Golden scope; thư viện 30 clip KHÔNG được tuyên bố đạt.

## Golden Six

| Clip | Acquisition | Release | Loop F27 | Penetration | Foot lock | Geometry (min area) | Visual v3 | Ball contact | Runtime parity | Final |
|---|---|---|---|---|---|---|---|---|---|---|
| idle | 2 biên, F11 fail 0, gián đoạn 0 | 2 biên, F12 fail 0, gián đoạn 0 | 6.28 deg/s | 0.002 px | 0.029 px | 0 inversion, 0.7671 | NEEDS_REVIEW | – | PASS | **NEEDS_REVIEW** |
| walk | 4 biên, F11 fail 0, gián đoạn 0 | 4 biên, F12 fail 0, gián đoạn 0 | 20.32 deg/s | 0.004 px | 4.0 px | 0 inversion, 0.1741 | NEEDS_REVIEW | – | PASS | **NEEDS_REVIEW** |
| run | 3 biên, F11 fail 0, gián đoạn 0 | 3 biên, F12 fail 0, gián đoạn 0 | 68.08 deg/s | 0.197 px | 4.0 px | 0 inversion, 0.092 | NEEDS_REVIEW | – | PASS | **NEEDS_REVIEW** |
| sprint | 3 biên, F11 fail 0, gián đoạn 0 | 3 biên, F12 fail 0, gián đoạn 0 | 141.73 deg/s | 0.046 px | 4.009 px | 0 inversion, 0.0192 | NEEDS_REVIEW | – | PASS | **NEEDS_REVIEW** |
| short_pass | 2 biên, F11 fail 0, gián đoạn 0 | 2 biên, F12 fail 0, gián đoạn 0 | – | 0.083 px | 0.014 px | 0 inversion, 0.2398 | NEEDS_REVIEW | PASS, gap 0.54 px | PASS | **NEEDS_REVIEW** |
| normal_shot | 2 biên, F11 fail 0, gián đoạn 0 | 2 biên, F12 fail 0, gián đoạn 0 | – | 0.053 px | 0.37 px | 0 inversion, 0.0531 | NEEDS_REVIEW | PASS, gap 5.04 px | PASS | **NEEDS_REVIEW** |

## Global vs Golden (F11 / F12 / F27)

| Phạm vi | Biên | F11 fail | F12 fail | Gián đoạn thật (boundary_v1) |
|---|---|---|---|---|
| Module 08 – toàn thư viện 30 | 91 | 27 | 24 | 17 |
| Module 08 – Golden subset | 30 | 10 | 8 | 7 |
| Module 08 – 24 clip đóng băng | 61 | 17 | 16 | 10 |
| Module 08.1 – toàn thư viện 30 | 91 | 7 | 6 | 10 |
| Module 08.1 – Golden subset | 30 | 2 | 1 | 5 |
| Module 08.1 – 24 clip đóng băng | 61 | 5 | 5 | 5 |
| Module 08.2 – toàn thư viện 30 | 93 | 5 | 5 | 5 |
| Module 08.2 – Golden subset | 32 | 0 | 0 | 0 |
| Module 08.2 – 24 clip đóng băng | 61 | 5 | 5 | 5 |

F27 toàn thư viện: v1 False, v2 False, v3 True; lỗi còn lại: {'v1': ['sprint', 'dribble_run'], 'v2': ['sprint'], 'v3': []}

## Transition (1x, 6 pha, metric V2 của 08.1)

| Transition | Excess 08.1 → 08.2 (px) | Root pop 08.1 → 08.2 (px) | Penetration | Planted drift | Trạng thái |
|---|---|---|---|---|---|
| idle->normal_shot | 13.28 → 6.64 | 8.51 → 1.15 | 0.00 | 0.85 → 1.20 | NEEDS_REVIEW |
| idle->short_pass | 12.92 → 5.43 | 11.93 → 0.86 | 0.00 | 0.31 → 0.99 | NEEDS_REVIEW |
| idle->walk | 2.97 → 3.84 | 1.82 → 1.22 | 0.00 | 2.53 → 2.67 | FAIL |
| normal_shot->idle | 8.08 → 4.66 | 0.96 → 0.61 | 0.00 | 3.21 → 1.89 | NEEDS_REVIEW |
| normal_shot->run | 24.57 → 11.96 | 13.93 → 5.12 | 0.00 | 0.00 → 2.46 | NEEDS_REVIEW |
| run->idle | 20.37 → 10.61 | 17.73 → 7.58 | 0.00 | 11.22 → 6.05 | NEEDS_REVIEW |
| run->normal_shot | 44.88 → 21.93 | 20.53 → 10.19 | 0.00 | 12.60 → 2.37 | NEEDS_REVIEW |
| run->short_pass | 37.73 → 18.30 | 12.85 → 10.59 | 0.01 | 10.63 → 2.22 | NEEDS_REVIEW |
| run->sprint | 15.95 → 9.65 | 4.00 → 2.31 | 0.01 | 5.37 → 4.07 | NEEDS_REVIEW |
| run->walk | 16.19 → 6.85 | 10.27 → 0.98 | 0.00 | 1.96 → 0.08 | NEEDS_REVIEW |
| short_pass->idle | 4.11 → 2.83 | 0.31 → 0.64 | 0.00 | 3.23 → 1.64 | PASS |
| short_pass->run | 23.22 → 11.95 | 10.39 → 5.87 | 0.00 | 0.00 → 2.37 | NEEDS_REVIEW |
| sprint->run | 3.97 → 3.55 | 2.59 → 1.14 | 0.10 | 0.00 → 0.00 | NEEDS_REVIEW |
| walk->idle | 10.13 → 5.98 | 9.93 → 6.86 | 0.00 | 7.81 → 3.21 | NEEDS_REVIEW |
| walk->run | 16.74 → 10.69 | 10.02 → 2.22 | 0.07 | 7.58 → 5.54 | NEEDS_REVIEW |

## Visual validator v3
Ground truth: TP 7, TN 5, FP 0, FN 1.

| Fixture | Kỳ vọng | Kết quả | Ground truth |
|---|---|---|---|
| GT_knee_near_tear_90 | DETECT | TP | texture tear: the sock top edge of the near leg is torn into a zig-zag with skin showing (production knee range, accepted rig) |
| GT_knee_far_tear_90 | DETECT | TP | texture tear on the far knee |
| GT_ankle_far_sockboot_15 | DETECT | TP | sock-boot separation: transparent notch between the far sock and the boot heel |
| GT_neck_seam_run081 | DETECT | TP | neck seam separation: Module 08.1 run pose (neck -2.2, head -3.7 against a forward lean) opens the front of the neck |
| GT_elbow_gap_84 | DETECT | TP | actual visible joint gap at the near elbow (84 deg flexion in the run pose) |
| GT_alpha_hole_test_asset | DETECT | TP | alpha artifact: TEST-ONLY torso texture with a 16 px transparent hole |
| GT_missing_lineart_test_asset | DETECT | FN | missing line art: TEST-ONLY near-arm texture with its whole outline erased (skin colour) |
| CTRL_rest | CLEAN | TN | accepted rest pose |
| CTRL_test_asset_path_copy | PATH_CONTROL | N/A (reference for the test-asset fixtures) | control for the two test-asset fixtures: byte copies of the production torso / arm textures through the same override path (NEAREST filtering) - prove |
| CTRL_arm_swing | CLEAN | TN | natural silhouette opening between arm and torso (background visible between them is NOT a gap) |
| CTRL_stride | CLEAN | TN | legitimate space between the legs |
| CTRL_neck_nod_expected_rec | CLEAN | TN | valid reconstruction visibility: a forward nod shows the EXPECTED neck reconstruction (blue class), not a defect |
| CTRL_knee_far_tear_occluded | DETECT | TP | occluded defect: a far-knee crease hidden behind the near leg is not visible in the full render (must not be reported as visible) | CORRECTED: visible |
| CTRL_run082_neutral_neck | CLEAN | TN | Module 08.2 run pose at t=0 (neck 0, head 0) |

## Acceptance criteria

| ID | Tiêu chí | Trạng thái |
|---|---|---|
| A01 | Base Rig integrity 47/47 | PASS |
| A02 | 25 frozen clips not regenerated / changed | PASS |
| A03 | rest pose 0 px | PASS |
| A04 | contact acquisition Golden subset | PASS |
| A05 | contact release Golden subset | PASS |
| A06 | loop velocity Golden + sprint F27 | PASS |
| A07 | ground penetration <= 2 px | PASS |
| A08 | foot lock <= 5 px | PASS |
| A09 | transition quality (no serious discontinuity / popping) | FAIL |
| A10 | visual validator: ground truth fixtures + negative tests | NEEDS_REVIEW |
| A11 | geometry: no production violation | PASS |
| A12 | ball contact independent target | PASS |
| A13 | Golden Six: 6 reports, target 6/6 VALIDATED | NEEDS_REVIEW |
| A14 | runtime parity | PASS |
| A15 | 22 characters independent | PASS |
| A16 | logical position unchanged | PASS |
| A17 | isolated regression runner exit 0 | PASS |
| A18 | evidence: code, data, lossless images, GIFs | PASS |

Tổng: {'PASS': 15, 'FAIL': 1, 'NEEDS_REVIEW': 2}

## Regression / runtime / performance

- Rig 47/47: PASS; rest pose: PASS; frozen clips: PASS (changed []).
- Isolated regression (policy v1): PASS, exit 0, runner raw exit 1.
- Module 08 Godot suite (v3): {'PASS': 38}; Module 08 Python suite (v3): {'PASS': 26, 'FAIL': 2, 'NEEDS_REVIEW': 2}; Module 08.1 Godot suite (v3): {'FAIL': 3, 'NEEDS_REVIEW': 1, 'PASS': 9}.
- Benchmark: v2 vs v3 within the measured run-to-run noise (22 characters: 28-32 vs 30-36 ms median; idle with identical clips differs by the same amount); draw calls / nodes / memory equal.
- Holdout (seed 8201): PASS.
- Historical byte check regression_06_2.py (unchanged): FAIL, violations ['assets/characters/base/metadata/assembly_validation_report_v2.json', 'assets/characters/base/parts_completed_v3/leg_near_v3.png.import'], all semantically identical under policy 1.1: True. Finding: in 08.1 this check never ran inside the clone (no local `main` ref -> git merge-base crashed); fixed in the runner, full residual diff in review/module08_2/regression_policy_evidence.json.

## Khuyến nghị

**GOLDEN_GATE_NEEDS_REFINEMENT**

- Không còn lỗi Class A ở 6 clip Golden, F11/F12 Golden subset 0 lỗi, F27 PASS, contact ball PASS, regression exit 0.
- Nhưng: 6/6 clip NEEDS_REVIEW về visual (gap / exposure / tear); transition vượt ngưỡng 3 px: FAIL ['G21a'], NEEDS_REVIEW 13 cặp (run->short_pass 18.3 px, run->normal_shot 21.9 px); idle->walk xấu hơn 08.1 (2.97 -> 3.84 px).
- Không đề xuất Module 09; không APPROVED. Cần chủ dự án duyệt visual và quyết định có mở vòng refinement transition hay không.
