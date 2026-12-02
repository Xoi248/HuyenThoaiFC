# Module 08.3 — Transition Finalization & Visual Acceptance (candidate, KHÔNG phải APPROVED)

Phạm vi: **chỉ Golden Six và 15 Golden transitions**. 24 clip + gk_recover đóng băng; Base Rig không đổi. Kỹ thuật: `docs/animation/TRANSITION_BRIDGE_08_3.md`.

- Technical gate (Golden scope): **NEEDS_REVIEW** · Visual gate: **NEEDS_VISUAL_REFINEMENT** · Full-library gate: không đánh giá là PASS.

## 1. 15 transitions (Godot, metric V2, 1x, 6 pha nguồn)

| Transition | 08.2 excess | 08.3 excess | Root pop | Pen | Disc. start/end | Duration (s) | Latency (s) | Holdout max (0.5–2x) | Trạng thái |
|---|---|---|---|---|---|---|---|---|---|
| idle->walk | 3.842 | 1.438 | 0.0 | 0.0 | 0.002/0.0354 | 0.150–0.200 | 0.2267 | 13.694 | PASS |
| walk->idle | 5.983 | 1.92 | 0.0 | 0.0 | 0.0502/0.0179 | 0.117–0.433 | 0.355 | 4.814 | PASS |
| walk->run | 10.691 | 2.281 | 0.0 | 0.193 | 0.0376/0.0416 | 0.250–0.700 | 0.6 | 4.105 | PASS |
| run->walk | 6.85 | 2.763 | 0.0 | 0.033 | 0.0618/0.0426 | 0.317–0.550 | 0.5077 | 4.219 | PASS |
| run->sprint | 9.653 | 2.013 | 0.0 | 0.047 | 0.0729/0.0509 | 0.117–0.617 | 0.5017 | 4.564 | PASS |
| sprint->run | 3.551 | 1.994 | 0.0 | 0.03 | 0.1184/0.0461 | 0.100–0.250 | 0.2406 | 4.721 | PASS |
| run->idle | 10.614 | 2.343 | 0.0 | 0.009 | 0.0638/0.0082 | 0.517–0.800 | 1.0577 | 4.706 | PASS |
| idle->short_pass | 5.426 | 1.125 | 0.0 | 0.003 | 0.0016/0.0064 | 0.083–0.083 | 0.3333 | 3.428 | PASS |
| run->short_pass | 18.304 | 2.296 | 0.0 | 0.009 | 0.0638/0.046 | 0.217–0.617 | 0.8667 | 4.688 | PASS |
| short_pass->idle | 2.834 | 2.138 | 0.0 | 0.001 | 0.0314/0.0012 | 0.083–0.350 | 0.3415 | 4.084 | PASS |
| short_pass->run | 11.952 | 2.11 | 0.0 | 0.034 | 0.0314/0.0201 | 0.150–0.750 | 0.7582 | 3.869 | PASS |
| idle->normal_shot | 6.639 | 1.404 | 0.0 | 0.017 | 0.002/0.0324 | 0.050–0.083 | 0.35 | 5.63 | PASS |
| run->normal_shot | 21.925 | 2.018 | 0.0 | 0.018 | 0.0595/0.0758 | 0.133–0.517 | 0.7667 | 3.662 | PASS |
| normal_shot->idle | 4.662 | 1.825 | 0.0 | 0.004 | 0.028/0.0012 | 0.050–0.500 | 0.4878 | 3.367 | PASS |
| normal_shot->run | 11.962 | 2.046 | 0.0 | 0.021 | 0.0253/0.0194 | 0.067–0.633 | 0.6406 | 4.06 | PASS |

## 2. Acceptance A01–A20

| ID | Tiêu chí | Trạng thái |
|---|---|---|
| A01 | Base Rig 47/47 | PASS |
| A02 | frozen library 25/25 (source + runtime) | PASS |
| A03 | rest pose: no new pixel difference | PASS |
| A04 | Golden F11 / F12 PASS | PASS |
| A05 | Golden F27 PASS | PASS |
| A06 | ground penetration <= 2 px (clips + transitions) | PASS |
| A07 | foot lock <= 5 px (planted intervals) | NEEDS_REVIEW |
| A08 | transition continuity: no actual discontinuity > 2 px / serious popping | PASS |
| A09 | transition metric V2: 15/15 <= 3 px | PASS |
| A10 | critical transitions (run->normal_shot, run->short_pass, run->idle, idle->walk) | PASS |
| A11 | sprint geometry: threshold reconciled, >= 0.03 | PASS |
| A12 | sprint motion / contact / loop preserved | PASS |
| A13 | visual validator: missing line art detected, no regression on validated fixtures | PASS |
| A14 | visual acceptance dossiers for the 6 clips | PASS |
| A15 | ball contact independent target PASS | PASS |
| A16 | no duplicate / missed gameplay events | PASS |
| A17 | runtime parity (canonical == Godot playback) | PASS |
| A18 | 22 characters independent | PASS |
| A19 | semantic regression policy 1.1 PASS, raw historical failure reported | PASS |
| A20 | evidence: code, data, lossless images, motion previews | PASS |

Tổng: {'PASS': 19, 'NEEDS_REVIEW': 1}

## 3. Golden visual (dossier: GOLDEN_VISUAL_ACCEPTANCE.md)

| Clip | Technical | Đề xuất | V1 | V2 | V3 | V4 |
|---|---|---|---|---|---|---|
| idle | PASS | TECHNICALLY_VALIDATED / READY_FOR_VISUAL_ACCEPTANCE | 0 | 4 | 1 | 0 |
| walk | PASS | TECHNICALLY_VALIDATED / NEEDS_VISUAL_REFINEMENT | 2 | 8 | 0 | 5 |
| run | PASS | TECHNICALLY_VALIDATED / NEEDS_VISUAL_REFINEMENT | 3 | 9 | 1 | 6 |
| sprint | PASS | TECHNICALLY_VALIDATED / NEEDS_VISUAL_REFINEMENT | 3 | 8 | 1 | 7 |
| short_pass | PASS | TECHNICALLY_VALIDATED / READY_FOR_VISUAL_ACCEPTANCE | 0 | 7 | 1 | 2 |
| normal_shot | PASS | TECHNICALLY_VALIDATED / NEEDS_VISUAL_REFINEMENT | 2 | 9 | 0 | 3 |

## 4. Visual validator

- Ground truth: {'08_2_set_with_lineart_v1': {'TP': 8, 'TN': 5, 'FP': 0, 'FN': 0}, '08_2_set_as_recorded_in_08_2': {'TP': 7, 'TN': 5, 'FP': 0, 'FN': 1}, 'new_fixtures_08_3': {'TP': 1, 'TN': 4, 'FP': 1, 'FN': 1}, 'holdout_1_08_3': {'TP': 1, 'TN': 2, 'FP': 0, 'FN': 1}, 'holdout_2_08_3': {'TP': 2, 'TN': 2, 'FP': 0, 'FN': 0}, 'all_except_holdouts': {'TP': 9, 'TN': 9, 'FP': 1, 'FN': 1}}

## 5. Regression / performance

- Isolated chain: PASS (policy exit 0, raw runner exit 1)
- Historical suites on 08.3: {'module08_godot': {'PASS': 38}, 'module08_1_godot': {'FAIL': 3, 'NEEDS_REVIEW': 1, 'PASS': 9}, 'module08_python': {'PASS': 26, 'FAIL': 2, 'NEEDS_REVIEW': 2}, 'module08_2_golden_tests': {'PASS': 31, 'NEEDS_REVIEW': 23, 'FAIL': 1}}
- Benchmark: {'repetitions': {'082': 3, '083': 3}, 'registry_load_ms_median': {'082': 2.73, '083': 18.13}, 'golden_scenarios_bone_update_ratio_083_vs_082_max': 1.889, 'golden_transitions_22': {'frame_ms_median': {'082': {'median': 35.529, 'min': 34.933, 'max': 36.013}, '083': {'median': 37.759, 'min': 37.128, 'max': 39.124}}, 'bone_update_ms_median': {'082': {'median': 5.3, 'min': 5.11, 'max': 5.516}, '083': {'median': 8.156, 'min': 8.001, 'max': 8.423}}, 'bridge_pose_ms_median': {'082': {'median': 0.0, 'min': 0.0, 'max': 0.0}, '083': {'median': 0.31, 'min': 0.306, 'max': 0.314}}, 'bridge_pose_ms_p95': {'082': {'median': 0.0, 'min': 0.0, 'max': 0.0}, '083': {'median': 0.536, 'min': 0.502, 'max': 0.543}}}, 'golden_simultaneous_22': {'frame_ms_median': {'082': {'median': 31.868, 'min': 31.513, 'max': 32.662}, '083': {'median': 33.262, 'min': 32.288, 'max': 34.151}}, 'frame_ms_p95': {'082': {'median': 50.43, 'min': 47.122, 'max': 58.177}, '083': {'median': 48.004, 'min': 44.682, 'max': 48.006}}, 'bone_update_ms_median': {'082': {'median': 4.476, 'min': 4.408, 'max': 4.652}, '083': {'median': 6.663, 'min': 6.542, 'max': 6.783}}, 'bridge_pose_ms_median': {'082': {'median': 0.0, 'min': 0.0, 'max': 0.0}, '083': {'median': 0.313, 'min': 0.309, 'max': 0.314}}}, 'non_golden_regressions': [], 'adapter': 'llvmpipe (LLVM 20.1.2, 256 bits)', 'platforms_not_tested': ['Windows', 'Android', 'iOS']}

## 6. Technical debt

- {'TD-28': 'RESOLVED_IN_GOLDEN_SCOPE', 'TD-32': 'PARTIALLY_RESOLVED', 'TD-35': 'PARTIALLY_RESOLVED', 'TD-36': 'OPEN', 'TD-37': 'USER_ACCEPTANCE_REQUIRED', 'TD-38': 'USER_ACCEPTANCE_REQUIRED'}

## 7. Recommendation

- **GOLDEN_GATE_NEEDS_REFINEMENT** (candidate; NOT approved, NOT READY_FOR_MODULE_09)
- Open items behind it:
  - world support-foot slide in static pairs (A07 / T10): {'idle->short_pass': 1.5906, 'short_pass->idle': 28.3459, 'idle->normal_shot': 1.6571, 'normal_shot->idle': 32.7994}
  - holdout #2 (fresh phases, 1x): 13/15 <= 3 px (walk->idle 3.21, run->sprint 3.44) - the 6-phase 15/15 PASS does not generalise to every phase
  - bridge velocity jumps 120-1830 px/s at bridge start/end (C0 weight schedule; T08 / T09)
  - action latency from run: run->short_pass up to ~0.91 s, run->normal_shot ~0.83 s to ball contact (TD-37)
  - V1 visual groups in walk / run / sprint / normal_shot (deep-flexion line-art gaps beyond the 06.2 envelope, TD-38)
