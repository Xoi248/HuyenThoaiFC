# Animation Validation Guide

## Tầng kiểm tra
| Tầng | Công cụ | Kiểm gì |
|---|---|---|
| 1. Schema | `anim_core.validate` / `AnimValidator.validate` | field bắt buộc, kiểu, version, rig family + signature, track type, key hợp lệ, interpolation, events |
| 2. Limits | cùng validator | mỗi key + mỗi sample: PRODUCTION / STRESS (warning, NEEDS_REVIEW) / INVALID (error). Không clamp |
| 3. Continuity | `continuity` | loop seam (pose + root), seam velocity, rotation jump > 180°, root drift |
| 4. Continuous sampling | `sample_times` | authoring frames + key boundaries + N subframe/khoảng (mặc định 2) – bắt lỗi giữa các frame |
| 5. Geometry (Godot) | `anim_cli.gd validate` → `AnimValidator.geometry` | skinning thật của rig accepted: tam giác inverted (ratio ≤ 0), degenerate (< 0.01), stretch; PRODUCTION sample có lỗi → `E_PRODUCTION_GEOMETRY` |
| 6. Ground contact (Godot) | `_ground_sample` | điểm tiếp đất (toe/heel/ankle) so với ground của Character Origin: xuyên nền > 2 px → `W_GROUND_PENETRATION`; slide của ankle trong khoảng stance khai báo |
| 7. Runtime parity | `evaluate`, `export` | Python ≡ Godot ≡ Bone2D; `.tres` qua AnimationPlayer ≡ AnimPlayer (≤ 0.21°), events khớp |

Status: có error → `REJECTED`; chỉ warning → `NEEDS_REVIEW`; sạch → `VALIDATED`. `APPROVED` chỉ khi có approval record của người duyệt.

## Mã lỗi
Errors: E_MISSING_FIELD, E_SCHEMA, E_SCHEMA_VERSION, E_RIG_FAMILY, E_RIG_SIGNATURE, E_DURATION, E_FPS, E_LOOP_MODE, E_ROOT_MODE,
E_QUALITY, E_APPROVED_WITHOUT_RECORD, E_TRACKS, E_UNKNOWN_BONE, E_TRACK_TYPE, E_SCALE_NOT_ALLOWED, E_TRANSLATION_NOT_ALLOWED, E_EMPTY_TRACK,
E_KEY, E_NONFINITE, E_NEG_TIME, E_TIME_OUT_OF_RANGE, E_DUPLICATE_KEY, E_BAD_INTERP, E_LIMIT_INVALID, E_TRANSLATION_RANGE, E_EVENT,
E_EVENT_TIME, E_EVENT_BONE, E_EVENT_PAYLOAD, E_EVENT_DUPLICATE, E_EVENT_LOOP_END, E_SAMPLE_INVALID, E_LOOP_DISCONTINUITY, E_ROOT_DRIFT,
E_PRODUCTION_GEOMETRY.
Warnings: W_UNKNOWN_FIELD, W_CATEGORY, W_LIMIT_STRESS, W_LONG_ROTATION, W_SAMPLE_STRESS, W_LOOP_VELOCITY, W_GROUND_PENETRATION.

## Chạy
```bash
python3 tools/animation_authoring/animation_tool.py validate --clip X.json            # đầy đủ (Python + Godot)
python3 tools/animation_authoring/animation_tool.py validate --clip X.json --fast     # chỉ Python
./run_module07_verification.sh --validate                                            # toàn bộ test 07
```

## Điều validator KHÔNG chứng minh được
- “Đẹp / tự nhiên” của chuyển động – cần duyệt bằng mắt (GIF, contact sheet).
- Vết nứt texture tại khớp gối/khuỷu ở góc lớn (giới hạn của rig 06.2 đã nghiệm thu có điều kiện) – geometry check chỉ bắt tam giác lật/suy biến,
  không bắt seam texture. elbow_bend_probe có min area ratio 0.032 (gần ngưỡng 0.01) → cần xem ảnh.
- Hiệu năng trên thiết bị thật (Windows/mobile NOT_TESTED).
