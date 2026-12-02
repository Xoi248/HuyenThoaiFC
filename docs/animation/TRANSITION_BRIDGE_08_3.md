# Module 08.3 — Golden transition bridge, Sprint geometry, Validator line-art

Phạm vi: chỉ Golden Six và 15 required Golden transitions. 24 clip chính + `gk_recover` đóng băng; Base Rig không đổi.

## 1. Vì sao crossfade 08.2 không đạt

`review/module08_3/transition_baseline_audit.json` (replica Python tái lập đúng số Godot 08.2):

* **ROOT_POPPING**: `ground_aware_v3` nâng visual root theo một envelope có đoạn taper 15 % ở hai đầu → khi penetration của tư thế blend lớn
  (run→shot: chân duỗi của run blend với tư thế đứng), root nhảy 5–10 px/tick, mọi điểm bị kéo theo.
* **POSE_DISCONTINUITY bị crossfade "kéo qua"**: khoảng cách nguồn–đích 30–90 px (đầu, mắt cá) trong 0.12–0.45 s → thêm 2–8 px/tick
  ngoài chuyển động của chính clip.
* Hai yếu tố trên cộng với blend xoay khớp (FK phi tuyến) làm bàn chân đi đường vòng.

## 2. Phương pháp (đơn giản nhất đạt ngân sách metric V2)

| Thành phần | Mô tả |
|---|---|
| Entry selection (Method A) | Lưới thời gian nguồn 1/120 s (idle 1/30 s); mỗi điểm lưới có một entry đã lập kế hoạch: thời điểm đích `start_time`, chế độ đích `play` (đồng hồ đích 1x) hoặc `hold` (tư thế anticipation của action là mục tiêu tĩnh tới khi w = 1, sau đó action chạy 1x). Runtime chọn điểm lưới đầu tiên ≥ thời điểm nguồn thực tế có entry khả thi; nguồn tiếp tục chạy (wait, không đổi gì) tới đúng thời điểm đó (sub-frame). |
| Contact-aware trajectory bridge (Method B) | Body: crossfade theo khớp; **hai mắt cá: crossfade Cartesian** bằng IK hai xương (góc bàn chân toàn cục cũng crossfade); bàn chân nào vẫn xuống dưới mặt đất được nâng bằng **ground IK** (đùi + cẳng chân, bàn chân giữ góc); phần dư → visual root lift (≤ 0.3 px dung sai). |
| Lịch trọng số w(t) | Quy hoạch động **minimax** trên lưới w (41 mức) ở 120 Hz: mỗi bước, mọi điểm đo (2 mắt cá, pelvis, head) di chuyển ≤ max(bước nguồn-một-mình, bước đích ở đồng hồ của nó) + 2.4 px trên **mọi cửa sổ 1/60 s** (lag 1 và 2, kể cả cửa sổ cắt qua thời điểm bắt đầu bridge). Ngưỡng V2 là 3 px; 0.6 px là biên cho khác biệt float Godot / Python. |
| Action destinations | Bridge phải kết thúc trước ball contact; ≥ 0.15 s anticipation luôn được giữ; tư thế tại ball contact = clip đã validate (chứng minh trong T30). |
| Method C (authored bridge clip) | **Không cần**: A + B đạt ngân sách V2 cho 15/15 cặp trong planner; dừng theo stop condition (spec §65). |

Dữ liệu: `assets/animations/registry/transition_bridges_v1.json` (bake offline bởi `tools/animation_authoring/transition_bridge.py`,
input clip SHA256 ghi trong từng bảng). Registry v3: trường `transition_bridges`. Runtime: `TransitionBridge` (lookup / bridge_pose),
`AnimPlayer.play_bridge`, `FootballAnimLibrary.transition`. Không có optimizer, không parse JSON mỗi frame (mảng PackedFloat32 cache một lần).

## 3. Event ownership / interrupt

* Trong lúc **wait**: clip nguồn vẫn là clip hiện tại và phát event của nó (foot contact…).
* Từ lúc bridge bắt đầu: chỉ clip đích phát event; `ball_contact` chỉ phát một lần / play serial, bridge không bao giờ phát.
* Request mới khi đang bridge / blend: **snapshot tư thế thực tế** rồi crossfade theo profile 08.2 (không quay lại pha nguồn cũ, không giữ IK / lift cũ).

## 4. Độ trễ trình diễn (presentation latency)

Bridge có thể làm action bắt đầu muộn hơn request; số đo trong `transition_latency_report.json` (request → wait → bridge start →
action clock start → ball contact). Đây là **thông số trình diễn thử nghiệm**, không phải thông số match simulation; gameplay không phải
chờ animation.

## 5. Sprint geometry

`AnimValidator.geometry` và Module 06 dùng cùng công thức (signed area ratio). `weight_config_v2.json`: **0.01 = degeneracy**, **0.03 = production
quality**. Tam giác duy nhất dưới 0.03: `leg_far #221` (mặt sau gối xa, mixed-alpha) khi `shin_far` chạm soft limit 100° ở pha recovery swing.
Sửa cục bộ: chỉ các key `shin_far` > 94° được bão hoà trơn (đỉnh 97.35°), mọi bone / key time / contact / event khác giữ nguyên → 0.042.
Clip mới: `assets/animations/football_v3_3/locomotion/sprint.json` (version 4); clip 08.2 giữ nguyên ở `football_v3`.

## 6. Visual validator — lineart_v1

Lý do 08.2 bỏ sót: `boundary_fill` chỉ nhìn biên ngoài của cả nhân vật; outline tay gần nằm *bên trong* silhouette. lineart_v1 đo biên **từng part
group**, chỉ tính pixel biên nhìn thấy trong full render, không có nét tối trong bán kính 3 px. Phạm vi đã kiểm chứng và giới hạn: xem
`visual_validator_holdout.json` (outline mỏng có viền bán trong suốt → FP; đoạn outline bị che gần hết → FN; outline nội bộ lộ ra → ngoài phạm vi).
