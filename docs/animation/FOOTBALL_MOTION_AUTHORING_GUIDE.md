# Football Motion Authoring Guide (AI / headless)

Hướng dẫn cho một AI hoặc developer khác tạo animation mới **không cần đặt bone hay key bằng tay**.

## 1. Tạo animation mới – 9 bước
1. **Viết motion specification** (Python trong `tools/animation_authoring/football_specs.py`, dùng helper `gait(...)`, `kick(...)`, `action(...)`):
   - `motion_id`, `category`, `priority`, `duration_seconds`, `loop`, `fps`, `interpolation`.
   - `keys`: danh sách `{t (0..1), pose {bone: độ anatomical}, root [x, y] px, interp}` – chỉ các phase pose có chủ đích (anticipation,
     weight transfer, action, follow-through, recovery), không phải một hàm sine cho toàn thân.
   - `contacts`: `{side near|far, from, to (0..1), type PLANTED|TOE_CONTACT|HEEL_CONTACT|SLIDE, lock, anchor rest?}` – khai báo chân chịu lực.
   - `phases`, `events` (`id`, `t`, `bone`, `socket`, `payload`), `ball` (socket + contact_type + suggested_direction), `interrupt`.
   - `virtual_speed_px_s`: `"auto"` cho locomotion (stride / stance time), 0 cho động tác tại chỗ.
   - `solver`: `lock_fps` (120–240), `ramp_s`, `root_x_comp`, `lift_margin_px`, `slide_ground_profile` / `airborne_body_ground` cho động tác thân thấp.
2. **Sinh spec**: `python3 tools/animation_authoring/football_specs.py` → `motion_specifications.json`.
3. **Sinh clip canonical** (FK keys → IK foot-lock → contact → events): `python3 tools/animation_authoring/football_library.py build --only <id>`.
   Pipeline (`motion.py generate_clip`): phase keys → raw rotation keys → foot-lock IK (08C) bake 120–240 Hz + adaptive refinement →
   events + metadata (phases, contacts, ball contact với `contact_position` từ socket, solver log, spec hash).
4. **FK/IK**: FK là các phase pose; IK chỉ chạy lúc authoring (two-bone, natural bend trong production range, không kéo dài xương,
   không mở rộng limit) rồi bake vào rotation tracks. Runtime không chạy IK.
5. **Contact metadata**: lấy từ spec `contacts` → `metadata.contacts` (giây) + events `foot_contact_*` / `foot_release_*`.
6. **Validator**: `python3 tools/animation_authoring/animation_tool.py batch --manifest assets/animations/football/football_batch.json`
   (Godot geometry + ground outline + evaluate parity + export) và `python3 tools/animation_authoring/visual_validator.py --clips <id>`.
7. **Export runtime**: bước `export` của batch → `assets/animations/runtime/football/<id>.tres` (+ parity AnimationPlayer ≡ AnimPlayer).
8. **Registry**: `python3 tools/animation_authoring/football_library.py registry` (tự đọc các báo cáo) → registry + gate status.
9. **Tái sử dụng cho variants**: không cần làm gì nếu `rig_signature` giữ nguyên (xem FOOTBALL_ANIMATION_LIBRARY.md §4).

Hoặc chạy toàn bộ: `./run_module08_verification.sh --generate-one <id>` / `--validate-one <id>` / `--core` / `--extended`.

## 2. Nguyên tắc chuyển động (chibi football)
- Tư thế rõ, silhouette đọc được ở 64–128 px; timing dứt khoát; hơi cường điệu nhưng **không** đổi độ dài xương, không vượt production limit.
- Shot/pass: chân trụ PLANTED có interval rõ; ball_contact đúng phase `contact`; follow-through dài hơn ở long pass / power shot.
- Locomotion: chân luân phiên, tay đối ứng, run khác walk (lean, flight, bounce), sprint khác run (cadence, lean, arm drive) – không chỉ tăng speed.
- Không dùng hiệu ứng để che lỗi cơ thể.

## 3. Determinism
Cùng spec + cùng rig → cùng byte JSON (canonical serialization, solver không random). Kiểm tra: F25 (`football_python_tests.json`).
