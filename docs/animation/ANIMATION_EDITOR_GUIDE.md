# Animation Editor Guide (Workflow A – interactive)

Scene: `scenes/tools/animation_editor/AnimationEditor.tscn` (script `scripts/animation/editor/animation_editor.gd`).
Chạy: mở project bằng Godot 4.7.2 → mở scene → **Run Current Scene (F6)**. Editor là một tool scene chạy trong game window,
không phải plugin của Godot editor. Nhân vật hiển thị là production scene `MeshBaseCharacterWeighted_v3.tscn` (rig accepted 06.2,
corrective off) – không có renderer riêng cho editor.

## Bố cục
| Vùng | Nội dung |
|---|---|
| Toolbar (2 hàng) | New / Open / Save / Save As / Import / Export (.tres) / Undo / Redo / Validate / Reset Pose · clip chooser (11 probe) · duration, fps, loop · Auto key · overlay: texture, skeleton, wireframe, labels, bbox, limits, onion · preview size · reset camera |
| Trái | **Skeleton hierarchy** (Tree 22 bone) + ô search |
| Giữa | Viewport (SubViewport): nhân vật, skeleton overlay, gizmo xoay, IK target, onion skin (frame trước/sau, mờ) |
| Phải | **Bone inspector**: id, parent, rest local rotation, current local rotation, rotation delta (raw), anatomical value, class (PRODUCTION/STRESS/INVALID), soft/stress range, position (root only); SpinBox delta; nút Add key, Reset bone / chain, Copy xf / Paste xf; IK chain option + “Solve IK at playhead (key it)”; **Pose library** (Save current pose, Apply pose at playhead) |
| Dưới | **Timeline**: ruler, playhead, key theo track, hàng `(events)` hiển thị marker; nút Play/Pause, Stop, < >, Key, Key chain, Key all, Del key, Dup key, Copy, Paste |
| Dưới cùng | **Validation** list (double-click = nhảy tới frame lỗi), status bar |

## Thao tác
- Chọn bone: click vào đoạn xương trong viewport (picking theo khoảng cách tới segment, tách near/far), click Tree, hoặc search.
- Xoay (FK): kéo gizmo trong viewport hoặc nhập số ở inspector. Giá trị là **delta raw so với rest** (cùng đơn vị joint limits).
  Vượt soft range → cảnh báo STRESS; vượt stress → INVALID (không tự clamp).
- IK: bật IK mode, chọn chain (arm_near/far, leg_near/far), kéo target; **Solve IK at playhead (key it)** ghi rotation key cho 2 bone của chain.
  IK không lưu như constraint runtime – chỉ là công cụ tạo key.
- Key: `K` hoặc nút Key (bone đang chọn) · Key chain · Key all. **Auto key OFF** (mặc định): chỉnh pose chỉ là preview,
  không ghi clip. **Auto key ON**: mỗi chỉnh sửa ghi key tại playhead.
- Timeline: kéo playhead để scrub; click key để chọn (Shift+click = chọn thêm), kéo để di chuyển (không cho trùng timestamp); Del key xoá; Dup key / Copy / Paste giữ khoảng cách thời gian; Ctrl+wheel zoom, wheel cuộn track.
- Phím tắt: Space play/pause · ←/→ frame trước/sau · K key · Ctrl+Z / Ctrl+Y undo/redo · Delete xoá key chọn.
- Events: timeline **hiển thị** marker; thêm/xoá event hiện qua API (`AnimAuthoring.add_event/remove_event`) hoặc spec/CLI – chưa có nút UI riêng.
- Save: JSON canonical (byte-identical khi save lại). Export: `.tres` vào `assets/animations/runtime/` + parity check.
- Validation: chạy validator Godot (schema, limits, continuity, geometry nhanh). Validation đầy đủ (subframe, ground, export parity) bằng CLI:
  `python3 tools/animation_authoring/animation_tool.py validate --clip <file>`.

## Giới hạn hiện tại (trung thực)
- Không có curve editor (tangent tuỳ chỉnh): chỉ step / linear / smooth.
- Không có multi-select bone; multi-select key chỉ bằng Shift+click (chưa có box select, chưa có ripple edit).
- Chưa có nút UI để thêm event, rename/delete pose (có trong API `AnimAuthoring`).
- Onion skin hiển thị 1 frame trước + 1 frame sau (P1, tối giản).
- IK chỉ two-bone, không có IK runtime / foot-lock runtime; foot lock chỉ ở bước authoring (`bake_ground`, CLI).
- Kiểm thử UI là tự động (scripted input thật vào Control/viewport, E49–E54); **chưa có người dùng thao tác thực tế** →
  độ “dễ dùng” cần đại ca thử trực tiếp (NEEDS_REVIEW).
