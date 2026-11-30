# Module 01 — Auto Body Splitter (Huyền Thoại FC · Character Factory)

Tách ảnh body base `base_idle_34.png` thành **10 bộ phận** lấy trực tiếp từ pixel nguồn
(không vẽ lại, không resize, không blur, RGBA giữ nguyên tuyệt đối).

| id | file | nội dung | suggested_z_index |
|----|------|----------|----|
| 1 | head.png | đầu + tai, gồm đường cằm | 8 |
| 2 | neck.png | phần cổ nhìn thấy (cả phần da cuộn sau cổ áo) | 6 |
| 3 | torso.png | thân áo, viền cổ áo, gấu áo; không gồm 2 tay áo | 7 |
| 4 | arm_near.png | tay áo + cả cánh tay + bàn tay gần camera (trái ảnh) | 9 |
| 5 | arm_far.png | tay áo + cả cánh tay + bàn tay xa camera (phải ảnh) | 0 |
| 6 | pelvis.png | toàn bộ quần đùi, gồm gấu quần | 5 |
| 7 | leg_near.png | da chân + tất, gần camera | 3 |
| 8 | leg_far.png | da chân + tất, xa camera | 1 |
| 9 | boot_near.png | giày gần + đinh | 4 |
| 10 | boot_far.png | giày xa + đinh | 2 |

## Cài đặt & chạy trên Windows

```bat
:: từ thư mục gốc dự án
py -3 -m venv .venv
.venv\Scripts\activate
pip install -r tools\character_factory\body_splitter\requirements.txt

python tools\character_factory\body_splitter\main.py ^
    --input assets\characters\base\source\base_idle_34.png ^
    --output assets\characters\base
```

PowerShell: thay `^` bằng backtick `` ` `` hoặc viết lệnh trên một dòng.

Exit code: `0` = mọi kiểm tra đạt · `2` = chạy xong nhưng validation fail (module CHƯA đạt) · `1` = lỗi đầu vào/cấu hình.
Thêm `--verbose` để xem log chi tiết, `--config đường_dẫn.json` để dùng profile khác.

Chạy test: `python -m pytest tools\character_factory\body_splitter\tests -q`

Chạy lại bao nhiêu lần cũng được: tool xoá và tạo lại `parts_raw/`, `parts_full_canvas/`, `metadata/`, `debug/`
trong thư mục output; **không bao giờ** ghi vào `source/` (từ chối chạy nếu ảnh nguồn nằm trong các thư mục đó).
Output tất định: 2 lần chạy cho ra PNG giống nhau từng byte.

## Thuật toán

Áo, quần, tất, giày cùng màu trắng nên không phân vùng bằng màu. Pipeline dựa trên **cấu trúc nét vẽ**:

1. **Image analyzer** — kiểm tra PNG có alpha thật (báo lỗi nếu nền caro/nền đặc bị "nướng" vào ảnh),
   tính silhouette = các thành phần 8-liên thông alpha>0 chạm vào lõi alpha≥32. Pixel alpha>0 tách rời
   silhouette là *stray noise*: chỉ được loại khi alpha ≤ `stray_pixel_max_alpha` (mặc định 2), ngược lại báo lỗi.
2. **Region detector** — lineart đen (luminance < 100) là rào chắn. Hai đường may vai (không có nét đen)
   được định nghĩa bằng polyline normalized trong `config.json`, snap về pixel tối nhất của seam (±3 px)
   rồi raster thành rào chắn. Vùng fill còn lại tách bằng 4-connectivity; vùng chứa seed → bộ phận của seed;
   một vùng chứa seed của 2 bộ phận → **lỗi "barrier leak"** (không đoán). Vùng không seed (tai, đinh giày…)
   gán theo đa số trong vành bao quanh.
3. **Pixel ownership** — pixel fill giữ nhãn; pixel lineart/viền AA gán cho fill gần nhất trong tầm 1 bề dày nét.
   Nét viền **chung** giữa 2 bộ phận thuộc bộ phận phía trước (z cao hơn) chỉ khi pixel nằm *giữa* hai fill
   (vector ngược chiều, tổng khoảng cách ≤ 13 px) — nhờ vậy đường cằm thuộc head, cổ áo/gấu áo thuộc torso,
   gấu quần thuộc pelvis, cổ giày thuộc boot, mà không kéo theo "gai" viền của bộ phận phía sau.
   Cuối cùng gắn lại các đốm viền mồ côi để mỗi bộ phận là một mảnh liên thông.
   **Bổ sung khi làm Module 02:** dải anti-alias và pixel ringing (sáng vượt fill) của nét viền phía trước
   từng rơi vào bộ phận phía sau tại đường cắt → thành đường mảnh ngang khớp khi xoay. Bước `aa_fringe_to_front`
   chuyển các pixel đó về bộ phận phía trước khi màu của chúng đúng là pha trộn nét↔fill (least-squares,
   residual ≤ 16) — nếp gấp vải màu tím xám không bị bắt nhầm. (~1.750 px.)
4. **Part extractor** — copy pixel sở hữu nguyên RGBA → full canvas + cropped.
5. **Joint analyzer** — ghi ranh giới 9 khớp, front/back, loại ranh giới (lineart / seam_cut),
   polyline, vùng cần vẽ bù cho Module 02 (mask PNG). Không vẽ bù.
6. **Reconstruction** — dựng lại *chỉ từ file trên đĩa + body_parts.json*, cả ownership-restore và alpha-composite.
7. **Validator** — 15 kiểm tra tự động, tách riêng *bảo toàn pixel* và *đúng giải phẫu*.

Mọi toạ độ riêng của ảnh base nằm trong `config.json` (normalized: x/width, y/height, gốc trên-trái).
Không có toạ độ hardcode trong file Python.

## Output (trong `--output`)

```
parts_raw/<part>.png              cropped, dùng cho Godot / atlas
parts_full_canvas/<part>.png      cùng kích thước & hệ toạ độ với nguồn
metadata/body_parts.json          vị trí, bbox, normalized bbox, pixel_count, z-index
metadata/joint_boundaries.json    ranh giới khớp + vùng reconstruction cho Module 02
metadata/joint_masks/*.png        mask ranh giới & vùng cần vẽ bù từng khớp
debug/ownership_map.png           màu theo bộ phận; ownership_map_ids.png = id thô (0..10)
debug/segmentation_preview.png    overlay màu + tên
debug/boundary_overlay.png        ranh giới (đỏ), seam cut (cyan), tên khớp
debug/exploded_view.png           10 bộ phận trải ra
debug/reconstructed.png           ghép lại (RGBA thật); reconstructed_composited.png = alpha composite theo z
debug/comparison.png              nguồn | ghép lại | phân vùng
debug/difference_map.png          xám = giống; đỏ = đổi RGBA; tím = thiếu; vàng = trùng; xanh = noise bị loại
debug/stray_noise_excluded.png    các pixel noise alpha=1 không thuộc bộ phận nào
debug/validation_report.json      kết quả nghiệm thu
debug/segmentation_report.json    chi tiết seed, seam cut, component
```

Đặt bộ phận về canvas gốc: vẽ `texture_path` với góc trên-trái tại `(x, y)`.
Trong Godot `Sprite2D` (centered = true): `position = crop_center_on_source`.

## Khi đổi body base

Profile chỉ đúng cho ảnh base này. Nếu vẽ lại base: chạy tool, đọc lỗi (seed rơi vào nét, barrier leak,
khớp không chạm…), chỉnh seed / seam cut trong `config.json`, chạy lại và **soi `boundary_overlay.png` +
`exploded_view.png`** — ảnh ghép giống nguồn không chứng minh phân vùng đúng.
