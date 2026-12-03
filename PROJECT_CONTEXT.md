# Huyền Thoại FC — Project Context (cho AI reviewer và người tiếp quản)

Tài liệu này đủ để một AI khác (ví dụ ChatGPT) review dự án **không cần lịch sử hội thoại**. Trạng thái máy đọc được: `PROJECT_STATUS.json`; danh sách module và đường dẫn review: `REVIEW_INDEX.json`.

## 1. Mục tiêu dự án
- Game bóng đá mobile **7 người**, thu thập thẻ cầu thủ, trận đấu do AI tự chơi (auto-battler). Phong cách **2D Chibi Anime**, góc nhìn 3/4.
- Hàng trăm cầu thủ dùng **chung một base body + chung animation**, khác nhau ở đầu/chi tiết riêng.
- **Auto Character Factory**: từ một ảnh nhân vật, tự động tách bộ phận, dựng xương, mesh, skin weights, kiểm thử — **không chỉnh tay** (không Photoshop, không đặt vertex, không weight painting, không thao tác thủ công trong Godot Editor).

## 2. Công nghệ
- **Godot 4.7.2 stable**, renderer **GL Compatibility (opengl3)**; mục tiêu mobile.
- **Python 3.11+** (numpy, scipy, Pillow) cho pipeline offline.
- Kiểm thử render chạy Godot thật (Linux CI dùng Mesa llvmpipe + Xvfb — số hiệu năng chỉ so sánh tương đối, **không phải FPS mobile**).

## 3. Kiến trúc nhân vật (accepted rig = Module 06.2, ACCEPTED_WITH_CONDITIONS)
- **Skeleton2D 22 Bone2D** (`metadata/skeleton_definition.json`), joint limits production (`soft_deg`) / stress (`stress_deg`).
- **10 bộ phận lớn**: 7 **Polygon2D** biến dạng (neck, torso, arm_near, arm_far, pelvis, leg_near, leg_far) + 3 **Sprite2D** cứng (head, boot_near, boot_far).
- Skinning: Godot Polygon2D **linear blend skinning**, ≤ 4 influences/vertex, weights xuất **unorm16 Godot-exact** (`auto_weights/weight_exporter.py`) ⇒ rest pose pixel-identical.
- Toạ độ: character = source − origin (662.78, 1217) (ground anchor ở đế giày).
- Layer order (dưới → trên): arm_far, leg_far, boot_far, leg_near, boot_near, pelvis, neck, torso, head, arm_near. `CharacterDepthSorter` sắp nhiều nhân vật.

## 4. Character Factory pipeline (module)
| Module | Nội dung |
|---|---|
| 01 | tách bộ phận (body_splitter) |
| 02 / 02.1 | hoàn thiện texture bị che ở khớp (joint_reconstruction), texture v2 / v3 |
| 03 / 03.1 | character assembly, CharacterDepthSorter, overlap; 03.1 = kiểm chứng runtime Godot |
| 04 | auto skeleton, anatomical landmarks, joint limits |
| 05 / 05.1 | auto mesh (constrained Delaunay, padding); 05.1 = sửa coverage khớp hip_near, mesh v1.1, leg_near_v3 |
| 06 | auto weight painting (anatomical fields + pose-aware L-BFGS), weights v1 |
| 06.1 | deformation refinement: mesh v1.2, weights v2 (FAIL – A10 cổ) |
| 06.2 | targeted texture repair (neck_v3), per-part variant selection, final rig validation — **ACCEPTED_WITH_CONDITIONS** (`review/module06_2/USER_ACCEPTANCE.md`) |
| 07 | Animation Editor & AI animation authoring — **ACCEPTED_WITH_CONDITIONS** (`review/module07/USER_ACCEPTANCE.md`, merge vào `main`) |
| 08 | Football Animation Library & Motion Quality System (branch `module/08`, PR #3) — **NEEDS_ANIMATION_REFINEMENT** (chưa nghiệm thu) |
| 08.1 | Football Motion Refinement & Contact Continuity (branch `module/08.1`, cha = Module 08 `16170090080d`): solver tiếp xúc v2, thư viện versioned v2, validator v2, gk_recover, regression di động (TD-34) — **ứng viên, chờ nghiệm thu** (`review/module08_1/module08_1_report.md`) |
| 08.2 | Golden Motion Quality Gate (branch `module/08.2`, cha = 08.1 `3428c82`): chỉ Golden Six (idle, walk, run, sprint, short_pass, normal_shot), thư viện v3 = 5 clip Golden mới + 24 clip + gk_recover đóng băng ở 08.1; profile theo clip, validator v3, mục tiêu bóng độc lập, regression policy v1 (TD-34) — **ứng viên, chờ nghiệm thu** (`review/module08_2/module08_2_report.md`) |
| 08.3 | Transition Finalization & Visual Acceptance (branch `module/08.3`, cha = 08.2 `4db95fa`): 15 Golden transitions qua contact-aware bridge (bảng bake `transition_bridges_v1.json`), sprint geometry sửa cục bộ (v4), validator lineart_v1, dossier nghiệm thu visual Golden Six — **ứng viên, chờ nghiệm thu** (`review/module08_3/module08_3_report.md`, khuyến nghị GOLDEN_GATE_NEEDS_REFINEMENT) |
| 09 | Character variants (khuôn mặt, áo đấu, trang phục thủ môn) — **chưa bắt đầu, chỉ khi 08 / 08.1 / 08.2 / 08.3 được nghiệm thu** |

## 5. Quyết định kỹ thuật đã được phê duyệt

- Module 06.2 nghiệm thu **có điều kiện** (phương án A); không triển khai 06.3. Các lỗi còn lại của 06.2 vẫn là Technical Debt và giới hạn production animation. Tolerance rest pose (1178 px, ≤3/255) chỉ áp dụng cho candidate 06.2.
- 10 bộ phận lớn + Skeleton2D + mesh deformation (không quay lại 20 bộ phận).
- Head/boots là Sprite2D cứng; không sửa head texture để che khe cổ.
- Weights là dữ liệu sinh tự động, có version; định nghĩa (mesh, weights, character) **versioned file**, file cũ không bao giờ bị ghi đè.
- Corrective deformation **không** là production mặc định (chi phí cao, đã thử ở 06.1).
- C07 (Module 05.1) giữ **ACCEPTED_WITH_TOLERANCE**; không tuyên bố 05.1 pixel-identical với 05.

## 6. Quy tắc không được vi phạm
- Không ghi đè source image, texture/definition/mesh/weights/skeleton/landmarks đã nghiệm thu (kiểm bằng `tests/deformation_refine/baseline_module06/input_manifest.json`).
- Không đổi 22 Bone2D, hierarchy, Character Origin; không dời joint để che lỗi.
- Không giảm góc test, không đổi ngưỡng, không bỏ pose khó, không sửa animation probe để PASS.
- Không che lỗi bằng opacity/patch/ảnh vẽ sẵn; không hậu kỳ render; không PASS cho mục chưa kiểm thử.
- Không tự đóng Technical Debt khi chưa có bằng chứng; TD-10/TD-17 không đóng bằng số llvmpipe.
- Không tự chuyển module tiếp theo; không merge `main` / tạo tag approved trước khi người dùng nghiệm thu.

## 7. Versioning, Git và bàn giao
- Repo private `Xoi248/HuyenThoaiFC`. Nhánh `main` = trạng thái đã nghiệm thu; mỗi module một nhánh `module/<id>` (commit baseline trước, commit kết quả sau).
- Artefact lớn (ZIP, render, GIF): GitHub Release (prerelease) của module; báo cáo nhẹ (MD/JSON) nằm trực tiếp trong Git (`docs/modules/<id>/`, `review/module<id>/`).
- Tag `module-<id>-accepted` chỉ sau khi người dùng nghiệm thu. Chi tiết: `docs/VERSIONING.md`.

## 8. Quy trình nghiệm thu
1. Đọc `REVIEW_INDEX.json` → `review/module<id>/review_manifest.json` (nhóm REQUIRED_REVIEW trước).
2. Kiểm `acceptance_report.json` (P0/P1), báo cáo module, ảnh/GIF visual review.
3. Chạy lại: `./run_module<id>_verification.sh` (Linux/macOS) hoặc `.ps1/.bat` (Windows – có thể NOT_TESTED).
4. Người dùng quyết định APPROVED / yêu cầu sửa.

## 9. Rollback
- Tag `baseline-modules-01-06-accepted` và các tag `module-<id>-accepted`: `git checkout <tag>`.
- Trong một version: chọn lại file định nghĩa cũ (character_definition_v3, mesh v1_1, skin v1 …) — các file đều còn nguyên.

## 10. Giới hạn kỹ thuật hiện tại
- Head/torso có **interior alpha 252–254 (TD-08)** ⇒ không thể giấu pixel dưới chúng bit-exact.
- Neck: khe cằm–cổ áo ở tư thế ngửa cổ một phần nằm ở vùng **nhìn thấy tại rest** (không thể lấp mà giữ rest pose).
- LBS 2D: khớp gập sâu (elbow/knee) có túi crease; giải bằng mesh/weights cục bộ, không bằng corrective mặc định.
- Hiệu năng/Windows/mobile: chưa kiểm thử trên thiết bị thật (TD-10, TD-17).
