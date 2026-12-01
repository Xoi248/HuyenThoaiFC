# Animation Transitions (Module 08D)

## 1. Vì sao crossfade tuyến tính làm chân xuyên sân
Crossfade Module 07 nội suy **từng rotation local** của hai clip. Vị trí bàn chân là hàm phi tuyến của chuỗi hip→knee→ankle:
trung bình hai bộ góc làm chân ngắn/dài đi và xoay bàn chân, nên pose trung gian có thể lún dưới ground line dù cả hai pose nguồn
đều chạm đất đúng. Đo lại trên probe Module 07: xem `review/module08/module07_baseline_audit.json` (D3) và F13.

## 2. Giải pháp đã chọn: ground-aware crossfade (chi phí thấp)
`AnimPlayer.play_with_profile(clip, {blend_seconds, ground_aware, contact_priority, phase_match})`:
- Chỉ khi đang blend: tính lại từ đầu mỗi frame (không tích luỹ) một offset **visual root y**:
  1. không chân nào dưới ground line (nâng bằng độ lún lớn nhất);
  2. contact priority: chân mà **cả hai clip** khai báo PLANTED ở thời điểm hiện tại được kéo về mặt đất nếu blend làm nó lơ lửng,
     miễn không làm chân kia lún.
- Offset là hàm liên tục của pose blend → bằng 0 ở w = 0 và w = 1 với clip hợp lệ (không snap), kẹp trong translation policy.
- Phase matching (loop → loop): clip đích bắt đầu ở cùng pha chu kỳ, căn theo `metadata.locomotion.contact_phase_near`.
- Không dùng IK runtime; chi phí đo ở F53 / benchmark.
Đã cân nhắc: transition clip riêng (tốn dữ liệu, không phủ hết cặp), IK cục bộ runtime (đắt cho 22 nhân vật). Visual root compensation
**không** dùng để nâng nhân vật trong mọi trường hợp – chỉ khi crossfade gây lún.

## 3. Transition profiles
`assets/animations/registry/animation_transition_profiles.json`: profile đầu tiên khớp `from`/`to` (token = animation_id hoặc
`metadata.transition_profile`, `*` = mọi clip). Mỗi profile: blend_seconds (khác nhau theo động tác), ground_policy, phase_match,
event_ownership (`target`), interrupt, optional_transition_clip.

## 4. Event ownership + interrupt
- Khi blend, **chỉ clip đích** phát event. Gameplay events (`ball_contact`, `tackle_contact`, `block_contact`, `header_contact`,
  `catch_contact`, `save_contact`) phát qua signal `gameplay_event` **tối đa một lần mỗi play instance** (`play_serial`), kể cả seek/loop/blend.
- `can_interrupt(force)`: theo `metadata.interrupt[phase]` (`interruptible` / `on_force` / `after_contact`). Match simulation luôn có thể
  `force` – animation lock không bao giờ chặn gameplay. `fast_forward_to("recovery")` rút ngắn presentation không phát event bị bỏ qua.

## 5. Ma trận kiểm thử
Idle→Walk, Walk→Run, Run→Sprint, Sprint→Run, Run→Idle, Run→Dribble, Run→Pass, Run→Shoot, Shoot→Idle, Jump→Landing,
Tackle→Recovery (standing + sliding), GK Ready→Catch, GK Ready→Dive – mỗi cặp chuyển ở 6 pha nguồn, ground_aware OFF và ON (F14–F20).
