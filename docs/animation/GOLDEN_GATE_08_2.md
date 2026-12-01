# Module 08.2 – Golden Motion Quality Gate (kỹ thuật)

Phạm vi: **chỉ Golden Six** (idle, walk, run, sprint, short_pass, normal_shot). 24 clip chính còn lại + `gk_recover` đóng băng ở
Module 08.1 (byte-identical, `review/module08_2/frozen_clip_manifest.json`). Không đổi Base Rig.

## Thư viện v3
* Registry `assets/animations/registry/football_animation_registry_v3.json`: 5 clip Golden trỏ vào `assets/animations/football_v3/`
  (runtime `assets/animations/runtime/football_v3/`), `idle` trỏ clip Module 08 (v1), 24 clip + `gk_recover` trỏ file v2.
* Godot đọc v3 mặc định; `--football-registry=v1|v2|v3` để so sánh.
* Spec: `tools/animation_authoring/football_specs_v3.py` → `motion_specifications_v3.json`; mỗi clip có **profile riêng**
  (`PROFILES`), mọi thay đổi ghi lý do trong `v3_changes` (vào `spec_sha256`).

## Công cụ authoring mới (opt-in, clip đóng băng không chạm tới)
| Thành phần | File | Ý nghĩa |
|---|---|---|
| `edge_blend` | `golden_v3.py` | Cửa sổ trước acquisition / sau release: quintic C2 trên quỹ đạo mắt cá (x, y) + góc bàn chân, IK hai xương; khớp vị trí / vận tốc / gia tốc của stance và swing |
| `rotate_loop` | `golden_v3.py` | Đặt điểm nối loop vào pha phẳng của **cùng** chu kỳ đã giải (re-key chính xác, không đổi giá trị khớp) |
| `ankle_comfort` | `contact_v2.py` | Chi phí DP cho cổ chân trụ vượt +5° (giảm khe tất–giày); chỉ walk / short_pass / normal_shot (run / sprint: lock 6 px → bỏ) |
| `ball_fit` | `ball_targets.py` | Key chân sút tại thời điểm chạm bóng để mu bàn chân chạm **mục tiêu bóng độc lập** (rig rest + spec) |
| `pose_clamp`, `retime`, `contacts_override` | `football_specs_v3.py` | Ràng buộc pose theo clip, đổi nhịp có lý do chuyển động, thiết kế lại bước chân trụ |

## Runtime (opt-in theo profile chuyển tiếp `golden_*`)
* `ground_policy: ground_aware_v3` – bao (envelope) hiệu chỉnh root được tính sẵn khi bắt đầu chuyển tiếp (49 mẫu, làm mượt C1), không popping do `max()` đổi chân.
* `dest_window` – chọn thời điểm bắt đầu clip đích theo độ khớp pose chân (run → pass / shot), ball contact luôn sau cửa sổ.
* `phase_sync` – nguồn chạy theo nhịp chu kỳ đích (chỉ run → walk).
* Profile file: `animation_transition_profiles_v3.json`; profile `golden_*` chỉ khớp id Golden → chuyển tiếp của clip đóng băng như 08.1.

## Đo lường
* `golden_metrics.py`: F11/F12/F27 nguyên văn + `boundary_v1` (giới hạn trái / phải, vận tốc, gia tốc, bước tối đa 1/30…1/480 s, phân loại) + `seam_v1`.
* `visual_validator_v3.py`: metric v2 giữ nguyên + detector rách texture ở gối (đối chiếu envelope tĩnh trên rig đã nghiệm thu) + lỗ kín ở thân + fixture ground truth.
* `ball_targets.py`: kiểm tra chạm bóng không gian với mục tiêu độc lập + 4 ca âm.
* `tests/animation/run_golden_tests_082.gd`: 15 chuyển tiếp Golden × 6 pha (metric V2 của 08.1, không đổi công thức).
* `tests/animation/football_python_tests_082.py`: G00–G45.
* Regression: `isolated_regression_082.py` + `tests/animation/baseline/regression_comparison_policy_v1.json` (TD-34).

Chạy: `./run_module08_2_verification.sh --all` (Windows: `.ps1` / `.bat`, NOT_TESTED).
