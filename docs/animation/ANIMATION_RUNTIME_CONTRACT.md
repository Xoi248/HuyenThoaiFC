# Animation Runtime Contract (Module 08)

## Gameplay → animation
- Gameplay (match simulation, tương lai) yêu cầu bằng **action id** (`FootballAnimLibrary.play_action(player, "SHOOT_POWER")`) hoặc animation id.
- Animation chỉ là **presentation**: không đổi match grid, occupancy, vị trí logic, tactical assignment, kết quả hành động.
- Animation event chỉ báo thời điểm presentation (ví dụ chân chạm bóng). Gameplay tự quyết định có dùng hay không.

## In-place
- Mọi clip `root_motion_mode = in_place`. Không tích luỹ displacement. Offset visual root cục bộ (jump, slide, dive, follow-through) nằm trong
  translation policy và được ghi trong clip (`tracks.root.position_delta_px`, `metadata.solver.root_comp_px`).
- CharacterDepthSorter xếp theo **vị trí logic** (global_position.y của node nhân vật = chân), không theo offset visual root (F51).

## Hiệu năng
- JSON parse + validate + compile **một lần**/clip/process (`AnimClipLibrary`); 22 nhân vật dùng chung dữ liệu bất biến (F50).
- Không regenerate mesh, không chạy validator ảnh, không chạy optimizer / IK nặng trong runtime. Ground-aware correction chỉ chạy khi blend.

## API
| Lớp | Hàm |
|---|---|
| FootballAnimLibrary | `get_default()`, `ids()`, `clip(id)`, `clip_for_action(action)`, `profile_for(from, to)`, `play(player, id, force)`, `play_action(...)` |
| AnimPlayer | `play`, `play_with_profile`, `pause/resume/stop/reset_to_rest`, `seek(t, dispatch)`, `set_speed`, `advance(dt)`, `can_interrupt(force)`, `fast_forward_to(phase)`, signals `anim_event`, `gameplay_event`, `finished`, `looped` |
| FootContacts | `sample(character)`, `point(character, side, name)`, `declared(clip, side, t)` |

## Tương thích
Clip Module 07 (probes) chạy không đổi. Rig khác signature bị từ chối. Windows / Android / iOS: **chưa kiểm thử** (TD-10, TD-17).
