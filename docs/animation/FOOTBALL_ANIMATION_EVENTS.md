# Football Animation Events

## Event IDs
| Event | Loại | Ghi chú |
|---|---|---|
| foot_contact_near / far | presentation | lúc chân bắt đầu PLANTED (không phát cho loop đứng yên cả chu kỳ, không phát ở t = 0 của clip once bắt đầu đã đứng) |
| foot_release_near / far | presentation | lúc chân rời đất |
| ball_contact | **gameplay-equivalent** | một event cho mọi chạm bóng chân (pass / shot / dribble_touch / trap / receive / volley); `payload.contact_type` cho biết loại |
| tackle_contact, block_contact, header_contact, catch_contact, save_contact | **gameplay-equivalent** | chạm của tackle / block / đánh đầu / bắt bóng / cứu thua |
| takeoff, landing_contact | presentation | aerial / dive |
| animation_peak, recovery_start, animation_finished | presentation | `animation_finished` chỉ ở clip once, tại `duration` |

**Không phát hai event gameplay cho cùng một chạm**: thư viện dùng `ball_contact` + `contact_type` thay vì phát song song
`ball_contact` và `ball_shot`/`ball_pass` (spec có liệt kê các id đó; chúng được biểu diễn bằng `contact_type` để tránh kích hoạt hai lần).

## Payload
`action_id, contact_side, contact_type, socket_id, contact_position [x, y] (character space, tính từ socket ở đúng thời điểm),
suggested_direction, presentation metadata`. Event không sửa match state, không quyết định bóng vào lưới, tackle thành công, lực sút.

## Dispatch (AnimPlayer)
- Bắn khi `t_prev < t_e ≤ t_now` (+ `t_e = 0` lúc bắt đầu và mỗi vòng loop); nhiều marker trong một update được bắn đủ, đúng thứ tự,
  ở mọi playback speed và dt lớn (F32).
- pause / stop / reset / seek mặc định không bắn; `seek(t, true)` bắn phần bị bỏ qua.
- Loop: mỗi chu kỳ đúng một lần (F33). Blend: chỉ clip đích. Gameplay events: một lần / play instance (`gameplay_event`, `play_serial`).

## Kiểm tra (F30–F33, `event_validation`)
Thời gian trong duration, đúng phase (`ball_contact` nằm trong phase `contact`), thứ tự, dt lớn, speed thay đổi, không trùng khi loop / transition,
không bắn ngoài ý muốn khi seek, `animation_finished` đúng policy.
