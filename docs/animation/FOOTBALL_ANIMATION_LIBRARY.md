# Football Animation Library V1 (Module 08)

Thư viện animation dùng chung cho mọi cầu thủ có cùng rig family `base_body_v2` (rig Module 06.2 đã nghiệm thu).
Không phụ thuộc chỉ số cầu thủ, độ hiếm thẻ, skill, đội, giải hay cách cài đặt match simulation.

## 1. Ba lớp dữ liệu (không sửa độc lập)
| Lớp | File | Vai trò |
|---|---|---|
| Motion specification | `assets/animations/football/motion_specifications.json` (sinh bởi `tools/animation_authoring/football_specs.py`) | INPUT authoring: phase poses (độ anatomical), contact intervals, events, ball contact, solver settings |
| Canonical clip | `assets/animations/football/<category>/<animation_id>.json` | OUTPUT authored, nguồn sự thật. `metadata.spec_sha256` gắn với spec đã sinh ra nó |
| Runtime resource | `assets/animations/runtime/football/<animation_id>.tres` | Godot `Animation` sinh tự động (parity-tested), không sửa tay |

Sửa animation = sửa spec (hoặc code sinh spec) → chạy lại pipeline. Không sửa clip JSON bằng tay rồi để spec lệch.

## 2. Registry – nguồn đường dẫn duy nhất
`assets/animations/registry/football_animation_registry.json` (schema `huyen_thoai_fc.football_animation_registry` v1). Mỗi entry:
`animation_id, display_name, category, priority, rig_family_id, rig_signature, source_clip, runtime_resource, duration_seconds, authoring_fps,
loop_mode, root_motion_mode, contact_intervals, events, action_phases, supported_directions, recommended_playback_speed, transition_profile,
interrupt_policy, ball_contact, locomotion, validation_status, python_validation, godot_validation, visual_review_status, quality_status, version, content_hash, spec_sha256`.

Runtime đọc registry qua `FootballAnimLibrary` (`scripts/animation/runtime/football_anim_library.gd`); không script nào khác hardcode đường dẫn clip.

Các file định nghĩa đi kèm:
- `football_action_mapping.json` – ACTION id → animation id (hợp đồng presentation; không có logic chọn chuyền/sút/tackle, không quyết định kết quả).
- `animation_transition_profiles.json` – blend duration, ground policy, phase match, event ownership, interrupt theo cặp (category|clip).
- `animation_quality_profiles.json` – mức FAST / FULL / BATCH và ngưỡng (không bao giờ hạ để PASS).
- `rig_compatibility_manifest.json` – rig family + signature + hash rig accepted mà thư viện hợp lệ.
- `assets/animations/rig/foot_contact_definition.json`, `ball_contact_definition.json` – điểm tiếp đất của giày, socket bóng.

## 3. Danh sách 30 clip
| Nhóm | Clip | Ưu tiên |
|---|---|---|
| Locomotion | idle, walk, run, sprint, run_start, run_stop | P0 |
| Ball control | dribble_run, receive_ball (P0); dribble_walk, trap_ball, turn_with_ball (P1) | |
| Passing / Shooting | short_pass, long_pass, normal_shot, power_shot (P0); through_pass, volley (P1) | |
| Defending | standing_tackle (P0); sliding_tackle, block, interception (P1) | |
| Aerial | jump, landing (P0); header (P1) | |
| Reaction | celebration (P0); disappointed, hit_reaction (P1) | |
| Goalkeeper | gk_ready, gk_catch (P0); gk_dive (P1) | |

Trạng thái thực tế từng clip (validation, ground, visual, export) nằm trong `review/module08/per_clip_metrics.json` và báo cáo module.
`quality_status` của mọi clip là DRAFT/VALIDATED/NEEDS_REVIEW/REJECTED; **APPROVED chỉ do chủ dự án đặt** (cần `metadata.approval_record`).

## 4. Tái sử dụng cho character variants (Module 09 / 10)
Một nhân vật mới dùng được thư viện khi có cùng skeleton (bone id, hierarchy, rest transform, limits → cùng `rig_signature`).
Kit, mặt, màu áo (Module 09) không đổi signature. Signature khác → clip bị từ chối (`E_RIG_SIGNATURE`), không chạy sai âm thầm.

## 5. Hướng nhìn
Rig là 3/4 hướng phải. Hỗ trợ: `right_3_4` và `mirrored_left_3_4` (lật ngang toàn bộ visual node, giữ ground anchor, near/far giữ nguyên
ý nghĩa anatomical – không swap bone). **Không có** front/back view; cần hướng khác phải là requirement cho Character Factory, không bóp méo rig.
