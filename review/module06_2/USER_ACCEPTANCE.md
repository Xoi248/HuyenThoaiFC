# Module 06.2 — Bản ghi nghiệm thu của chủ dự án (USER_ACCEPTANCE)

Tài liệu này là **quyết định của người dùng**, tách riêng khỏi kết quả kiểm thử.
`acceptance_report.json` gốc của Module 06.2 được giữ nguyên, không sửa bất kỳ trạng thái FAIL / NEEDS_REVIEW nào.

| Mục | Giá trị |
|---|---|
| Module ID | 06.2 — Targeted Texture Repair & Final Rig Validation |
| Quyết định | **ACCEPTED_WITH_CONDITIONS** (phương án A: nghiệm thu có điều kiện, chuyển sang Module 07) |
| Không phải | PASS tuyệt đối / APPROVED |
| Ngày quyết định | 2026-12-01 |
| Implementation commit (source được kiểm thử) | `a1206e296e3e8ffb274f7c5b71f699b879fa4a65` |
| Review head commit (metadata + ảnh/GIF review) | `0827e98cc10a10205d6afab0f7bb1d1d74ae113f` |
| Accepted commit / tag | merge commit của PR #1 vào `main`, tag `module-06.2-accepted-conditional` (SHA đầy đủ ghi trong `PROJECT_STATUS.json`) |
| Kết quả kiểm thử gốc | `review/module06_2/acceptance_report.json` — khuyến nghị READY_WITH_ACCEPTANCE_REQUIRED |

## 1. Candidate được chấp nhận (xác minh lại trên dữ liệu repository, 2026-12-01)

| Thành phần | Báo cáo | Thực tế trong repo | Khớp |
|---|---|---|---|
| Bone2D | 22 | `skeleton_definition.json`: 22 bones (root → toe_far) | ✅ |
| Polygon2D | 7 | `mesh_definition_v1_3.json`: neck, torso, arm_near, arm_far, pelvis, leg_near, leg_far | ✅ |
| Sprite2D rigid | 3 | head, boot_near, boot_far (rigid attachments) | ✅ |
| Neck texture | Neck V3 | `parts_completed_v3/neck_v3.png` qua `character_definition_v4.json` | ✅ |
| Mesh | V1.3 | `mesh_definition_v1_3.json` — 1283 vertices / 2063 triangles | ✅ |
| Production weights | V3 | `skin_weights_definition_v3.json` (hard cap 06.2I) | ✅ |
| Variant selection | per-part | `tools/character_factory/deformation_refine/hybrids/final_v1_3.json` | ✅ |
| Character Origin | (662.7816, 1217) | `skeleton_definition.json.character_origin` | ✅ |
| Anatomical landmarks, hierarchy | Module 04 | `skeleton_definition.json` (không đổi từ baseline) | ✅ |
| CharacterDepthSorter | Module 03 | `scripts/characters/character_depth_sorter.gd` (không đổi) | ✅ |
| Corrective deformation | tắt mặc định | `MeshBaseCharacterWeighted_v3.tscn` không đặt `corrective_path` | ✅ |

Không phát hiện sai lệch giữa báo cáo và source.

## 2. Điều kiện người dùng chấp nhận

1. Rest pose lệch **1178 px, tối đa 3/255 mỗi kênh** so với Module 06; silhouette (bbox) giống hệt, ground anchor giống hệt (`rest_check.json`: `bbox_identical=true`, `ground_anchor_identical=true`). Tolerance này **chỉ** áp dụng cho candidate 06.2; mọi thay đổi mới phải so với render rest của 06.2 và không được phát sinh pixel khác.
2. Neck coverage cải thiện ~50 %, chưa đạt mục tiêu giảm 80 % (A10/B03 FAIL).
3. Elbow far còn regression ở góc trung gian +45/+60 (A08 NEEDS_REVIEW).
4. Knee far +60° chưa đạt mục tiêu định lượng (A09/B06 NEEDS_REVIEW).
5. Idle và Pass còn regression nhẹ về gap metric (A15 NEEDS_REVIEW).
6. Còn lỗi crease, outline và stress deformation (A11, A20, A21 NEEDS_REVIEW; TD-16, TD-22).
7. Hiệu năng Windows và mobile chưa xác minh (TD-10, TD-17).

## 3. Tiêu chí chưa đạt (giữ nguyên trong acceptance_report.json)

- FAIL: A10, B03.
- NEEDS_REVIEW: A02, A08, A09, A11, A15, A19, A20, A21, B02, B04, B06, B10, B11.

## 4. Technical Debt còn lại

TD-01, TD-02, TD-03, TD-04, TD-06, TD-08, TD-13, TD-15, TD-16, TD-17, TD-26 (OPEN);
TD-10, TD-14, TD-22, TD-23, TD-24, TD-25, TD-27 (PARTIALLY_RESOLVED); TD-07 (MITIGATED_AT_REST).
Các giới hạn trên phải được Animation Editor (Module 07) phản ánh trong validation và giới hạn production animation; không được coi là đã giải quyết.

## 5. Module 06.3

Người dùng quyết định **không triển khai Module 06.3** tại thời điểm này.

## 6. Điều kiện chuyển sang Module 07

- Module 07 xây trên đúng accepted rig này (hash ghi trong `tests/animation/baseline/accepted_rig_manifest.json`).
- Module 07 không được sửa skeleton, bone IDs, rest transforms, pivots, texture/mesh/weights production, ground anchor, tỉ lệ nhân vật.
- Validation của Module 07 phải phân biệt giới hạn đã chấp nhận ở trên với regression mới do animation gây ra.
- Module 07 không được merge vào `main` và không được đánh dấu APPROVED trước khi người dùng nghiệm thu.
