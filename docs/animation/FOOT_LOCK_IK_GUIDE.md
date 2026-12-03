# Foot Lock IK Guide (Module 08C)

Nền: two-bone IK Module 07 (`anim_core.solve_two_bone`, `two_bone_ik.gd`). Module 08 thêm lớp foot-lock trong `tools/animation_authoring/motion.py`.

## Quy trình mỗi mẫu (lock grid 120–240 Hz)
1. **Contact-aware target**: interval PLANTED → ankle target = vị trí lúc acquisition (`x0`, hoặc rest khi `anchor: rest`), world lock `x0 − v·elapsed`.
   Interval bị cắt bởi seam của loop được gộp thành **một** interval wrap (một anchor).
2. **Foot roll thay vì kéo dài xương**: thử bàn chân phẳng; nếu không với tới hoặc ngoài range của bàn chân, bàn chân lăn quanh điểm thấp nhất
   (gót hoặc mũi) với góc nhỏ nhất đủ với tới – tìm rời rạc 3° rồi **bisection** liên tục (không giật bậc 3°). Pivot giữ đúng vị trí → không trượt.
3. **Fixed point ankle ↔ foot angle** (16 vòng, có damping): giới hạn góc bàn chân ràng buộc vị trí ankle; hội tụ < 0.02 px.
4. **Ổn định hướng gập / temporal coherence**: các mẫu giải theo thứ tự thời gian, chọn nghiệm gần nghiệm mẫu trước nhất (không nhảy nhánh);
   clip loop chạy 2 lượt để mẫu đầu nối tiếp mẫu cuối.
5. **Joint limit**: luôn clamp trong production range – **không bao giờ mở rộng limit**. Không đạt → `LIMIT_REACHED` (với tới nhưng vướng limit)
   hoặc `UNREACHABLE` (xa quá chiều dài chân), residual được ghi lại.
6. **Visual root compensation** (trong translation policy root x ∈ [−40, 40], y ∈ [−140, 80]): hạ/nâng root tối thiểu để mọi chân đang khoá với tới;
   nếu vẫn vướng limit, lưới 1 px (và x khi `root_x_comp`) tìm offset nhỏ nhất đưa residual < 0.5 px. Không bao giờ thay đổi vị trí logic.
7. **Acquisition / release**: trọng số IK ramp smoothstep trong `ramp_s` quanh interval → không snap.
8. **Không xuyên sân ở mọi mẫu**: chân tự do được nhấc IK giữ góc bàn chân; cả hai chân tự do → nâng root; động tác thân thấp
   (`slide_ground_profile`, `airborne_body_ground`) nâng toàn thân theo độ lún lớn nhất.
9. **Adaptive refinement**: dò 1/4, 1/2, 3/4 mỗi khoảng key; chỗ nào lún > 0.25 px thì giải đúng thời điểm đó và chèn key (≤ 4 lượt).

Kết quả bake vào rotation tracks của 6 bone chân + root position; thân trên giữ key authored. Log solver: `metadata.solver`
(status OK / ROLL_TOE / ROLL_HEEL / LIMIT_REACHED / UNREACHABLE, max_residual_px, root_comp_px, refined_samples).

## Runtime
IK chỉ ở authoring → runtime không tốn IK cho 22 nhân vật. Ground-aware blending (08D) chỉ chỉnh visual root khi crossfade.

## Kick regression
`kick_probe` (Module 07) giữ nguyên. `kick_probe_v2` = cùng key authored + cùng hợp đồng contact (chân trụ far PLANTED cả clip) qua solver 08C
(`tools/animation_authoring/kick_regression_08.py` → `tests/animation/results/football/kick_regression.json`).
