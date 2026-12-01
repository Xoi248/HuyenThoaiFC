# Ground Contact System (Module 08B)

Dùng chung cho authoring (Python `tools/animation_authoring/contacts.py`), validation và runtime transition (Godot `scripts/animation/contacts/foot_contacts.gd`).

## 1. Quy ước toạ độ
Character local space: +X phải, +Y xuống, gốc = Character Origin của rig accepted. Vị trí logic cầu thủ do match simulation điều khiển (node nhân vật);
visual root (bone `root`) độc lập với vị trí logic. **Ground anchor không bao giờ bị đổi để animation PASS.**

## 2. Điểm tiếp xúc bàn chân
Suy ra từ **texture giày đã nghiệm thu** (alpha ≥ 128, cùng ngưỡng định nghĩa ground line ở Module 03), đặt bằng transform của
`character_definition_v4`, biểu diễn trong local space của bone mà giày gắn cứng (boot_near → foot_near, boot_far → foot_far).
`assets/animations/rig/foot_contact_definition.json` (kèm hash nguồn) chứa: outline mặt dưới, heel zone, toe zone, điểm đặt tên
`heel, sole, toe, toe_tip, ball_of_foot, foot_pivot`, `ground_y` mỗi bên (near 0, far −10 – chân far đứng lùi trong góc 3/4).
Không chỉnh texture hay skeleton. Không đo xuyên sân bằng vị trí ankle bone.

## 3. Trạng thái
`PLANTED` (heel và toe zone trong 4 px so với rest) · `TOE_CONTACT` · `HEEL_CONTACT` · `SWING` (chân kia chạm đất) · `AIRBORNE` (không chân nào chạm).
Chân rời đất không phải lỗi: run/sprint/jump/volley/dive có pha airborne hợp lệ. Khai báo contact bằng `metadata.contacts` (interval giây).

## 4. Metrics (`contacts.measure`)
| Metric | Ý nghĩa |
|---|---|
| max_penetration_px / _norm | điểm thấp nhất của outline dưới ground line (authoring frames + 4 subframes), px nguồn và theo chiều cao 1170 px |
| foot_lock_error_px | |điểm thấp nhất − ground| trong interval PLANTED khai báo (vừa không lún vừa không lơ lửng) |
| foot_slide_world_px / _local_px | với mọi điểm outline đang chạm đất: biên độ x trong world (x + virtual_speed·t) / local |
| planted_displacement_world_px | dịch chuyển 2D lớn nhất của điểm chạm |
| detected_states, state_changes, max_transition_jump_px | trạng thái theo mẫu, số lần đổi, bước nhảy lớn nhất quanh lúc đổi |
| contact duration / clearance | `declared_planted_seconds`, `max_clearance_px` |

Locomotion in-place: chân trụ **được phép** trượt trong local space với tốc độ ảo; chỉ world-space slide được dùng để đánh giá.
Tốc độ ảo = stride / stance time của chân near (`metadata.locomotion`), chỉ là metadata authoring, chưa phải tốc độ gameplay.

## 5. Runtime
`FootContacts.sample(character)` đọc transform Bone2D thật → dùng trong ground-aware blending (08D) và test F06–F08, F13–F20.
