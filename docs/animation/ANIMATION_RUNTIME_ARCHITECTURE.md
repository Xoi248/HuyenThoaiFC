# Animation Runtime Architecture (Module 07)

```
JSON clip (canonical) ──AnimClipLibrary (parse+validate+compile ONCE, shared, immutable)──► AnimClip
                                                                                          │ evaluate(t) (binary search, packed arrays)
AnimPlayer (1 per character, all mutable state) ─────────────────────────────────────────┘
   time / speed / state / cycles / blend / event cursor
   └─► BonePoseController.set_bone_pose / reset_bone_pose  (rest-relative deltas)
         └─► Bone2D (accepted Skeleton2D of MeshCharacter)  ──► Polygon2D skinning (06.2 weights)
AnimExporter ──► Godot Animation (.tres) for tools that need AnimationPlayer (parity-tested, not the primary runtime path)
```

## Thành phần
| Script | Vai trò |
|---|---|
| `anim_rig.gd` (AnimRig) | Đọc rig accepted (skeleton_definition + profile): bones, parents, rest, limits, motion sign, signature, FK (`globals`, `joint_positions`), IK chains |
| `anim_clip.gd` (AnimClip) | Dữ liệu clip + compile sang mảng packed; `evaluate(t)` → `{rotation: {bone: deg}, position: {root: Vector2}}` |
| `anim_clip_library.gd` | Cache dùng chung theo path; đếm số lần parse (`loads`) |
| `anim_player.gd` (AnimPlayer) | play / pause / resume / stop / reset_to_rest / seek(t, dispatch) / set_speed / advance(delta); crossfade; events; signals `anim_event`, `finished`, `looped` |
| `anim_validator.gd` | Validator runtime (mirror Python) + geometry check trên skinning thật |
| `two_bone_ik.gd` | Two-bone IK (authoring) |
| `anim_exporter.gd` | Bake sang Godot Animation: 22 rotation tracks @120 Hz + sample sát trước mỗi key, root position, 1 method track / event (callback mode IMMEDIATE) |

## Quy tắc runtime
- **Không** parse JSON, rebuild Skeleton2D/mesh/texture mỗi frame. 22 player → 1 bản dữ liệu mỗi clip (E46: 2 lần parse cho 22 player).
- Root motion = **visual only**: offset root bone; node nhân vật (vị trí gameplay, CharacterDepthSorter) không bị đổi (E32, E33, E47).
- Bone không còn được clip điều khiển → trả về rest (`_touched`), không giữ state cũ khi đổi animation (M01).
- Frame-rate independent: thời gian clip = thời gian thực × speed (E31).
- Crossfade: nội suy tuyến tính delta rest-relative giữa source (vẫn chạy tiếp) và target trong `blend_seconds`; chỉ target phát event.
  Hạn chế đã biết: crossfade tuyến tính không giữ chân chạm đất (blend_transition: xuyên nền 21.2 px trong lúc blend) → TD.
- Event: bắn khi `t_prev < te ≤ t_now` (+ `te == 0` lúc bắt đầu và mỗi lần wrap loop); pause/stop/reset/seek mặc định không bắn;
  `seek(t, true)` bắn các event bị bỏ qua; nhiều event / frame được bắn theo thứ tự thời gian ở mọi speed (E34–E36).

## Hiệu năng (llvmpipe, máy CI 2 CPU – chỉ so sánh tương đối)
Xem `review/module07/benchmark.json`. 22 nhân vật: bone update (AnimPlayer.advance cho 22 player) ≈ 1.5–2.4 ms/frame,
so với 1.9 ms của chuyển động procedural 06.2 trong cùng lần chạy; `AnimClip.evaluate` ≈ vài µs/lần. Windows / mobile: NOT_TESTED.

## Mở rộng sau (không thuộc 07)
State machine gameplay, IK runtime / foot lock runtime, additive layers, compression, curve editor.
