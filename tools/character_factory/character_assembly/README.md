# Module 03 — Character Assembly

Input chính thức: output V2 của Module 02.1 (`assets/characters/base/parts_completed_v2/*.png`,
`metadata/body_parts_completed_v2.json`). Module 03 không sửa texture V2, không ghi đè dữ liệu Module 01/02.

## Godot project
Repo chưa có Godot project, nên Module 03 tạo **project tối thiểu cho Character Factory** (`project.godot`, feature
`4.7`, renderer `gl_compatibility`), chỉ có scene của Character Factory, không có gameplay scene. Khi gộp vào project
game thật: copy `scripts/characters/`, `scenes/characters/`, `assets/characters/base/{parts_completed_v2,source,metadata}`
và các file `.png.import`; không cần copy `project.godot`.

`.gdignore` được đặt ở `tools/`, `debug/`, `versions/`, `parts_raw/`, `parts_full_canvas/`, `parts_completed/` (v1),
`reconstruction_masks*/` để Godot không import dữ liệu tooling/debug. Đây chỉ là file marker rỗng.

## Character Definition (single source of truth)
`assets/characters/base/metadata/character_definition.json` — sinh bởi `generate_definition.py`, mọi path là `res://`.

| Hệ toạ độ | Gốc | Trục |
|---|---|---|
| Source Image Space | góc trên-trái ảnh gốc 1254×1254 | +X phải, +Y xuống |
| Character Local Space | Character Origin = (662.7816, 1217.0) source | +X phải, +Y xuống, thân ở Y âm |
| Texture Space | góc trên-trái texture của part | `source = texture + source_offset` |

Character Origin: ground line = cạnh dưới hàng pixel đế giày thấp nhất (y=1216 → 1217.0); x = trung bình tâm vùng tiếp
đất 4 px của 2 giày (536.74 và 787.83) → 662.78. Không làm tròn sớm.

Quy ước Sprite2D: `centered=false`, `offset=0`, `position = source_offset − origin`; mọi Group ở rest = identity
⇒ source_offset không bị cộng 2 lần. Thứ tự vẽ: `Sprite2D.z_index = layer index` (z_as_relative), mọi group z=0.

Layer order (từ Actual Layer Composite V2): arm_far 0, leg_far 1, boot_far 2, leg_near 3, boot_near 4, pelvis 5,
neck 6, torso 7, head 8, arm_near 9.

## Scene
- `scenes/characters/BaseCharacter.tscn` — root `CharacterAssembler`; cây node dựng bằng code lúc `_ready`:
  `BaseCharacter > VisualRoot > {FarLegGroup(LegFar, BootFar), NearLegGroup(LegNear, BootNear), PelvisGroup(Pelvis),
  UpperBodyGroup(FarArmGroup(ArmFar), Neck, Torso, NearArmGroup(ArmNear), HeadGroup(Head))}, DebugRoot`.
- `scenes/characters/CharacterAssemblyPreview.tscn` — main scene: background, kích thước 64–256 px, zoom, debug toggle,
  compare (assembled/source/side_by_side/overlay/difference), exploded view, test group transform, reset.
- `scenes/characters/CharacterMultiInstanceTest.tscn` — 1/11/22 instance (phím 1/2/3), R = rebuild, F = FPS label.

Truy cập part luôn qua ID: `assembler.get_part("arm_near")` (registry `CharacterPart`), không qua node path.
Test pivot chỉ để debug, **không phải khớp giải phẫu** (TD-05).

## Lệnh chạy
```bash
# Python (không cần Godot)
python3 tools/character_factory/character_assembly/generate_definition.py --base assets/characters/base
python3 tools/character_factory/character_assembly/validate_definition.py \
    --definition assets/characters/base/metadata/character_definition.json \
    --out tests/character_assembly/python_definition_report.json
python3 tools/character_factory/character_assembly/validate_gifs.py \
    --gifs assets/characters/base/debug/reconstruction_v2/gifs \
    --out assets/characters/base/debug/reconstruction_v2/gifs/gif_validation_report.json
python3 tools/character_factory/character_assembly/regenerate_motion_gifs.py   # chỉ khi cần dựng lại GIF
python3 -m pytest -q tests/character_assembly/test_validate_render.py

# Godot 4.7.2 (từ thư mục gốc repo)
godot --headless --path . --import
godot --headless --path . -s res://tests/character_assembly/run_assembly_tests.gd          # Test 01–11
godot --path . --rendering-driver opengl3 -s res://tests/character_assembly/render_validation.gd  # Test 12 (cần GPU/display)
python3 tools/character_factory/character_assembly/validate_render.py                       # so sánh Godot vs Python
python3 tools/character_factory/character_assembly/build_assembly_report.py                 # gộp report

# Linux không màn hình: xvfb-run -s "-screen 0 1920x1400x24" godot --path . -s res://tests/.../render_validation.gd
# Windows: thay `godot` bằng đường dẫn Godot_v4.7.2-stable_win64_console.exe
```
Mở preview: `godot --path . res://scenes/characters/CharacterAssemblyPreview.tscn`.
