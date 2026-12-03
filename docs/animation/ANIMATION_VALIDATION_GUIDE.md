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

## Module 08 – mức kiểm tra và quality gate
| Mức | Gồm | Công cụ |
|---|---|---|
| FAST | schema, joint limits (key + sample), transform policy, ground cơ bản | `animation_tool.py validate --fast`, `anim_core.validate` |
| FULL | FAST + continuous (frames + key boundaries + 4 subframes), geometry Godot trên skinning accepted, ground contact theo outline giày, events, visual Godot-rendered (frame xấu nhất), export parity | `animation_tool.py batch` + `visual_validator.py --clips <id>` |
| BATCH | FULL cho nhiều clip, worst cases, contact sheets, report máy đọc | `run_module08_verification.sh --validate-all` |

Visual validator (`tools/animation_authoring/visual_validator.py`) dùng lại metric gap của Module 06/06.2 (closing r = 4 trừ opaque, excess so với rest,
largest component) trên **render production đầy đủ** ở độ phân giải nguồn, theo ROI từng khớp (cổ, vai, khuỷu, cổ tay, eo, hông, gối, cổ chân/giày),
cộng outline breaks và tỉ lệ silhouette. Phân loại so với **envelope 06.2 đã nghiệm thu theo từng khớp**: PASS / ACCEPTED_BASELINE_LIMITATION /
NEEDS_REVIEW / REJECTED. "Hidden reconstruction visibility" và "texture exposure" cần render pass tô màu từng phần – **chưa tích hợp** (F44 NOT_TESTED, TD-32).
Không có ngưỡng nào bị hạ; 0 tam giác lật **không đủ** để clip hợp lệ.

Quality gate (`football_gate.py`): REJECTED khi validator REJECTED / tam giác production lật / parity lỗi / visual REJECTED; NEEDS_REVIEW khi có
warning, xuyên sân > 2 px (authoring hoặc runtime 60 Hz), foot lock > 5 px, world slide > 5 px, visual NEEDS_REVIEW hoặc thiếu bằng chứng;
VALIDATED khi mọi đo lường đạt. APPROVED chỉ do chủ dự án.
Negative fixtures (`football_python_tests.py` N01–N12, `visual_validator.py --fixtures`) chứng minh validator bắt được lỗi thật.

## Module 08.1 - visual validator v2 / v2.1 (`visual_validator_v2.py`, `visual_exposure_roi.py`)

* **Diagnostic texture pass** (`frame_render.gd` `diag_textures`): for one render, every production texture is swapped (in memory) for a
  same-size category image: white fill, green line art, blue reconstruction EXPECTED to show (neck_v3 pose_needed, leg_near_v3
  hip_extension + transition), magenta reconstruction NOT expected. Production files are never written.
* **v2.0** (whole image, excess over the rest render): `rec_unexpected` (hidden reconstruction visibility), `boundary_fill` (missing outline /
  cut edge / internal cap), `interior_outline` (hidden contour). Gating (`per-clip status`) = Module 08 gap metric + `rec_unexpected <= 25`
  + `boundary_fill <= 150`; `interior_outline` is reported, not gating (occlusion: a carried-over idle breathing scored +193 px).
* **v2.1** (joint ROI, envelope = 78 PRODUCTION single-joint poses of the accepted 06.2 table): PASS / ACCEPTED_BASELINE_LIMITATION /
  NEEDS_REVIEW per joint. Controls pass; it misses knee / ankle fixtures that v2.0 catches -> reported side by side, v2.0 gates.
* **FULL sampling**: 10 Hz frames + every contact edge + events + phase starts + loop seam (coverage per clip in
  `review/module08_1/visual_validation_coverage.json`). BATCH = FULL for every clip, 2 shards.
* **Fixtures** (`--fixtures`): neck 60 / neck -55 + head -40 / knee 175 / elbow -175 / hip 120 / ankle 80 / spine -60 must not pass;
  rest / arm swing / stride controls must pass. Result per metric version in `texture_exposure_validation.json`.
