# Module 07 — Bản ghi nghiệm thu của chủ dự án (USER_ACCEPTANCE)

Đây là **quyết định của người dùng**, tách riêng khỏi kết quả kiểm thử tự động.
`acceptance_report.json` gốc của Module 07 **giữ nguyên** (không sửa trạng thái NEEDS_REVIEW / NOT_TESTED / ACCEPTED_BASELINE_LIMITATION nào).

| Mục | Giá trị |
|---|---|
| Module ID | 07 — Animation Editor & Automated Animation Authoring System |
| Quyết định | **ACCEPTED_WITH_CONDITIONS** (không phải PASS tuyệt đối, không phải APPROVED) |
| Ngày quyết định | 2026-12-01 |
| Tested implementation commit | `72143c0488aa01d1316679fa800bd0a1afb3cfdf` |
| Reviewed handover commit | `eb9d37123e2002a10bf2e7bff12dd358e99ccc9d` (branch `module/07`, PR #2) |
| Kết quả kiểm thử gốc | `review/module07/acceptance_report.json` — khuyến nghị READY_WITH_ACCEPTANCE_REQUIRED |
| Module 07.1 | **Không triển khai riêng**. Các vấn đề còn lại chuyển sang Module 08 / Technical Debt |

## 1. Xác minh số liệu bàn giao với file thực tế (2026-12-01)

| Số liệu bàn giao | `acceptance_report.json` / `validation_report.json` thực tế | Khớp |
|---|---|---|
| 74 mục kiểm thử | counts tổng = 74 (E00–E54 + E50b, E52b, M01, P01–P08, R01–R08) | ✅ |
| 70 PASS | `counts.PASS = 70` | ✅ |
| 2 NEEDS_REVIEW | R05 (chất lượng probe kick/blend), R06 (editor chưa có người dùng thật) | ✅ |
| 1 ACCEPTED_BASELINE_LIMITATION | R07 (seam gối/khuỷu của rig 06.2) | ✅ |
| 1 NOT_TESTED | R08 (Windows / mobile) | ✅ |
| 0 FAIL | `fails = []` | ✅ |
| 11 probe, 0 REJECTED, 2 NEEDS_REVIEW | `validation_report.summary`: kick_probe, blend_transition_probe | ✅ |
| Diff tested → reviewed commit | chỉ report/review/docs, runners, `build_module07_report.py`, `project_state.json`, TD registry (không đổi runtime/editor/authoring source) | ✅ |

## 2. Chức năng được chấp nhận
Animation Editor · Skeleton Hierarchy · Bone Inspector · Forward Kinematics · Basic two-bone IK · Timeline & Keyframe System ·
Undo/Redo · Auto Keyframe · Animation JSON schema v1 · Animation Authoring API · Headless CLI · Animation Resource Export ·
Runtime Animation Player · Animation Events · Basic Animation Blending (linear crossfade) · Multi-character animation independence ·
CharacterDepthSorter integration.

## 3. Giới hạn còn tồn tại (điều kiện nghiệm thu) → chuyển sang Module 08 / Technical Debt
Số liệu dưới là của lần review Module 07; Module 08 phải **tái đo** trước khi dùng làm baseline (`review/module08/module07_baseline_audit.json`).

| Vấn đề (theo review 07) | Nơi xử lý |
|---|---|
| Ground penetration khi crossfade 21.2 px (blend_transition_probe) | 08D ground-aware blending · TD-28 |
| Kick probe: foot-lock IK chạm joint limits 9 frame, sai lệch chân trụ tối đa 32 px | 08C foot-lock IK · TD-29 |
| Mũi giày xuyên sân 3.83 px tại ~0.5222 s (subframe) | 08B/08C · TD-29 |
| Visual deformation validation chưa tích hợp đủ metric của 06.2 | 08E full visual validator |
| Tam giác vùng gối/khuỷu bị nén mạnh (elbow_bend_probe min area ratio 0.032) | 08E (giữ ngưỡng) · TD-22 |
| Curve Editor, multi-key selection, một số UI control chưa đủ | TD-30 (chỉ xử lý nếu ảnh hưởng workflow tự động) |
| Regression runner cũ có side effect metadata (assembly_validation_report_v2.json, leg_near_v3.png.import) | 08 runner isolation |
| Windows và mobile runtime chưa xác minh | TD-10, TD-17 (giữ OPEN) |

Không Technical Debt nào được đóng chỉ vì người dùng chấp nhận chuyển module.

## 4. Quyết định
- Module 07 = **ACCEPTED_WITH_CONDITIONS**, được merge vào `main`, tag `module-07-accepted-conditional` (nếu GitHub cho phép).
- Không mở Module 07.1. Tiếp tục **Module 08 — Football Animation Library & Motion Quality System** trên branch `module/08`.
