# Module 02 — Auto Joint Reconstruction (Huyền Thoại FC · Character Factory)

Hoàn thiện các vùng bị che khuất của 10 bộ phận do Module 01 tách ra để có overlap khi chuyển động.
Pixel gốc giữ nguyên tuyệt đối; pixel mới được ghi riêng bằng mask. Không dùng image generation,
không blur, không alpha-dilation.

## Chạy trên Windows

```bat
:: từ thư mục gốc dự án, sau khi đã chạy Module 01
.venv\Scripts\activate
pip install -r tools\character_factory\body_splitter\requirements.txt
python tools\character_factory\joint_reconstruction\main.py --base assets\characters\base
python -m pytest tools\character_factory\joint_reconstruction\tests -q
```

Exit code: `0` PASS · `3` NEEDS_REVIEW (không có FAIL) · `2` FAIL · `1` lỗi dữ liệu/cấu hình.
`--skip-probe` bỏ motion probe (nhanh hơn, validation không đầy đủ).

Tool **không ghi** vào `source/`, `parts_raw/`, `parts_full_canvas/` hay metadata của Module 01. Nó đọc lại
và kiểm tra lại toàn bộ dữ liệu Module 01 (0 thiếu / 0 trùng / 0 đổi RGBA, sha256 ảnh nguồn) trước khi chạy.

## Nguyên tắc cốt lõi

* **Vùng được phép**: pixel mới của bộ phận P chỉ được nằm dưới pixel GỐC của bộ phận che phía trước
  (z cao hơn, khai báo trong config) có alpha ≥ `occluder_min_alpha` (240). Vì vậy ở tư thế Idle mọi pixel mới
  đều bị che → silhouette và hình ảnh không đổi; không thể thêm nền.
* **Không có pixel nào của bộ phận không bị che được thêm**: head, arm_near, boot_near, boot_far đứng trên mọi
  bộ phận chúng chạm → không có vùng ẩn → 0 px (lý do ghi trong config/metadata).
* **Tiếp xúc ngẫu nhiên** (đầu–vai áo, tay–quần): đã đo trên ảnh — mỗi bên tự có viền riêng (2 nét, fill cách nhau 21–29 px),
  nên không tái tạo, không nối.

## Thuật toán theo vùng

| Vùng | Phương pháp |
|---|---|
| Cổ (lên dưới đầu, xuống trong áo) | `tube`: khung toạ độ xiên (lát cắt song song đường cằm/cổ áo), contour hai bên ngoại suy, màu ánh xạ từ các lát nguyên vẹn (median). Viền phải thuộc cổ áo ở Module 01 → tổng hợp bằng profile viền trái phản chiếu. Không nét ngang ở hai đầu. |
| Đùi dưới ống quần, đáy tất trong giày | `tube`: hai viền chân/tất kéo dài liền mạch, dải cel shading nối tiếp; khe sliver tại mối nối được lấp bằng màu pixel cùng bộ phận gần nhất. |
| Cạp quần dưới áo | `tube`: hai viền hông quần + nếp gấp kéo lên; không tạo viền ngang ở eo. |
| Vai torso dưới tay áo gần + hõm nách | `tube` (+ `inherit_silhouette_outline`): viền vai trùng silhouette tay áo nên dùng đúng pixel viền đó; đoạn nách là slab mở hai phía. |
| Tay xa sau torso | `far_arm`: đo từng hàng dọc trục tay (mép trong/ngoài, bề rộng lộ), bề rộng thật = tay gần × hệ số phối cảnh (0.88 tay áo, 0.92 bắp tay), contour mép trong fit đa thức bậc 2 theo vùng (tay áo/da), màu = profile viền trung vị + profile thân trung vị của chính tay xa, gấu tay áo nối tiếp. Không lật tay gần. |

Sửa Module 01 đi kèm (chạy lại validation 15/15): dải anti-alias + ringing của nét viền phía trước bị gán cho
bộ phận phía sau → hiện thành đường mảnh ngang khớp khi xoay. Đã thêm bước `aa_fringe_to_front` trong
`body_splitter/mask_generator.py` (kiểm tra pha trộn màu nét↔fill bằng least-squares).

## Output

```
parts_completed/<part>.png                       texture hoàn chỉnh (crop theo bbox mới)
reconstruction_masks/<part>/original_visible_mask.png | reconstruction_mask.png | final_alpha_mask.png
reconstruction_masks/<part>/original_visible_texture.png | reconstructed_texture.png | boundary_classes.png
reconstruction_masks/pelvis/deform_regions/{waist,near_shorts_leg,far_shorts_leg,crotch}.png
metadata/body_parts_completed.json               offset mới, bbox, mask paths, method, confidence, limitations
metadata/reconstruction_report.json              số liệu, motion probe, 18 kiểm tra PASS/NEEDS_REVIEW/FAIL
debug/reconstruction/*.png                       sheets, before/after, idle A/B, diff, boundary classes, motion probe
```

Ghép lại: vẽ `completed_texture_path` tại `completed_source_offset`, theo `suggested_z_index` tăng dần.
Texture mở rộng lên/trái đã có offset mới → nhân vật không dịch.

## Validation (18 mục)

Pixel gốc bit-exact, mask đầy đủ, offset chính xác (mode A == nguồn), không thêm nền, mỗi bộ phận một mảnh,
khe hở motion probe, không viền đen giả tại đường cắt, không nối tay–quần / đầu–vai, composite thực tế (mode B)
== nguồn trừ sai lệch giải thích được, overlap cổ, tay xa, đáy tất, metadata, preview, Module 01 nguyên vẹn,
và chất lượng thị giác (luôn NEEDS_REVIEW — số học không chứng minh được thẩm mỹ).

---

## Module 02.1 — Joint Reconstruction Refinement (`--version v2`)

```bat
python tools\character_factory\joint_reconstruction\main.py --base assets\characters\base --version v2 [--optimize] [--no-gif] [--promote]
python -m pytest tools\character_factory\joint_reconstruction\tests -q
```

* Chạy trên kết quả Module 02 (v1) và **không ghi đè**: ghi vào `parts_completed_v2/`, `reconstruction_masks_v2/`,
  `metadata/*_v2.json`, `debug/reconstruction_v2/` (+ `gifs/`). Snapshot rollback: `versions/module02_v1/`.
  `--promote` (chỉ khi không FAIL) mới chép v2 đè lên bản chuẩn.
* `--optimize` chạy lại tìm tham số (≈1,5 phút); mặc định dùng `optimized_params_v2.json` đã lưu.
* Config: `reconstruction_config_v2.json` (`joints_v2`, `recolor_v2`, `cel_fill`, `optimizer`, `gap_metric_v2`, `motion_probe_v2`).

| File | Vai trò |
|---|---|
| `gap_metrics.py` | Gap v2: chỉ đếm pixel trong suốt trong lõi khớp, gần mép cắt hở (lớp 3/4) và nằm GIỮA hai bộ phận; AA đếm riêng. Loại khoảng trống tay–thân, giữa hai chân, thay đổi silhouette do xoay. |
| `joint_analysis.py` | Trục chi, bề rộng chi tại khớp, pivot prior giải phẫu. |
| `adaptive_geometry.py` | Nắp elip quanh pivot + nối mượt với contour v1; cel fill (k-means RGB, lọc nếp mảnh, làm mềm mối nối, nối tiếp ranh giới trang phục như gấu tay áo); lineart theo phân tích phơi lộ (chỉ biên thực sự lộ trong dải góc thử). |
| `joint_optimizer.py` | Local search (pivot → nắp → tinh chỉnh pivot); mục tiêu cân bằng gap, stress gap (×0,3), pixel lộ ngoài vỏ khớp, diện tích, lệch pivot. |
| `refinement.py` | Áp nắp tối ưu / tô lại cel cho từng khớp; pixel gốc không đổi. |
| `motion_probe_v2.py` | Probe theo nhóm (chân+giày tại hông, giày tại cổ chân, cả thân trên khi nhún), đo v1@pivot v1, v1@pivot v2, v2@pivot v2 bằng cùng thước đo; GIF v1|v2; preview pivot; preview 128/256 px. |
| `main_v2.py` | Luồng chạy versioned, idle checks (opaque vs AA, bbox, lineart, tiếp đất), báo cáo `reconstruction_report_v2.json`. |
