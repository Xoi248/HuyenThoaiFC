# Animation Authoring API (Workflow B – AI / headless)

Mục tiêu: một AI agent (hoặc script CI) tạo, sửa, kiểm tra, render và export animation **không cần mở Animation Editor**.
Mọi đường đi đều ghi ra cùng một JSON canonical (xem `ANIMATION_DATA_SCHEMA.md`).

## 1. CLI – `tools/animation_authoring/animation_tool.py`

| Lệnh | Việc làm | Godot? |
|---|---|---|
| `create --spec s.json [--out c.json]` | spec → clip canonical (keys / pose_ref / cycles / IK bake / ground bake / events), validate Python | không |
| `validate --clip c.json [--out r.json] [--fast] [--subframes N]` | Python schema/limits/continuity; không `--fast` thì thêm Godot runtime validation trên rig accepted (geometry, ground contact) | có |
| `evaluate --clip c.json` | parity: Python evaluator vs Godot evaluator vs Bone2D thật (FK) ở mọi authoring frame | có |
| `export --clip c.json [--resource res://…tres]` | bake Godot `Animation` (.tres) + parity AnimationPlayer vs AnimPlayer + events | có |
| `render --clip c.json --gif out.gif [--frames 48]` | frame PNG từ Godot (xvfb trên Linux) → GIF + gif_check | có (display) |
| `pose --id x --pose '{…}' [--anatomical] [--partial] --out p.json` | tạo pose file (kiểm tra limits) | không |
| `ik --chain arm_near --target X,Y [--pose …] [--bend natural|reverse] [--no-clamp]` | two-bone IK → rotation deltas | không |
| `batch --manifest m.json [--out report.json]` | nhiều job create/validate/evaluate/export trong 1 lần gọi | có |

Exit code: `0` OK, `1` validation failure (REJECTED / FAIL), `2` usage / IO. Biến môi trường `GODOT_BIN`.
Mỗi lệnh in một dòng JSON cuối cùng trên stdout (dễ parse).

Ví dụ quy trình AI:
```bash
python3 tools/animation_authoring/animation_tool.py create   --spec specs/wave.spec.json --out assets/animations/clips/wave.json
python3 tools/animation_authoring/animation_tool.py validate --clip assets/animations/clips/wave.json --out /tmp/wave.validation.json
python3 tools/animation_authoring/animation_tool.py render   --clip assets/animations/clips/wave.json --gif /tmp/wave.gif
python3 tools/animation_authoring/animation_tool.py export   --clip assets/animations/clips/wave.json
```
Agent đọc `errors[].code` / `warnings[].code` trong report để sửa spec rồi chạy lại. Status cuối cùng tối đa là
`VALIDATED`; `APPROVED` chỉ người duyệt đặt (cần `metadata.approval_record`).

## 2. Python library – `anim_core.py`
- `Rig()` – rig accepted (bones, parents, rest, limits, `classify_bone/pose`, `joint_positions`, `anat_to_raw`, `signature`).
- Clip: `new_clip`, `set_key`, `remove_key`, `apply_pose`, `add_event`, `retime`, `adjust_speed`, `reverse`, `offset_keys`, `resample`, `duplicate`.
- Motion helpers: `blend_poses`, `cyclic`, `alternating`, `pose_sequence`, `mirror_pose`, `make_pose`, `load_pose`.
- IK: `solve_two_bone(rig, chain, target, pose, bend="natural", clamp_limits=True)` → `{rotation_delta_degrees, reachable, error_px, clamped}`.
- Ground: `bake_ground` (stance foot on ground, không xuyên nền, `level`, `lock_x`, `ik_lock`), `ground_contact` (đo slide/penetration).
- `validate(clip, rig)`, `evaluate(clip, t)`, `dumps/save/load` (canonical), `from_spec(spec)`.

## 3. Godot API (runtime / tool scripts, không UI)
- `AnimAuthoring` (scripts/animation/anim_authoring.gd): `new_clip`, `load_clip`, `save_clip`, `set_duration/loop_mode/fps`,
  preview `set_time/set_pose_bone/reset_*`, key `add_key/update_key/remove_key/move_key/duplicate_key/copy_keys/paste_keys`,
  `insert_pose_keys(bone|chain|full)`, `apply_pose_at`, `solve_ik_at` (bake IK vào rotation key + ghi `metadata.ik_bakes`),
  `add_event/remove_event`, pose library `save_pose/load_pose/rename_pose/delete_pose`, `undo/redo`, `validate`.
- `AnimClip`, `AnimValidator`, `TwoBoneIK`, `AnimExporter.export_file(clip, ch, path)`.
- `anim_cli.gd` – `--cmd=validate|evaluate|export|render|batch` (được CLI Python gọi).

## 4. Đảm bảo
- Deterministic: cùng spec → cùng byte JSON (P05, E04, E25).
- Python ≡ Godot: cùng mã lỗi trên 28 case âm (P03), cùng giá trị đánh giá (P04, < 1e‑4°).
- Không bao giờ chỉnh rig: tool chỉ đọc skeleton/mesh/weights; `rig_integrity.py verify` kiểm 47 file.
