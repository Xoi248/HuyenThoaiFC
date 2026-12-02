# Golden Six - Visual Acceptance Dossier (Module 08.3)

Phạm vi: chỉ Golden Six. Không clip nào được đánh dấu APPROVED - quyết định thuộc về chủ dự án.

Phân loại: V1 lỗi production mới · V2 giới hạn rig đã chấp nhận (06.2) · V3 measurement artifact · V4 lỗi nhỏ cần người dùng chấp nhận.

| Clip | Technical | Visual đề xuất | V1 | V2 | V3 | V4 | Samples cảnh báo |
|---|---|---|---|---|---|---|---|
| idle | PASS | TECHNICALLY_VALIDATED / READY_FOR_VISUAL_ACCEPTANCE | 0 | 4 | 1 | 0 | 121 |
| walk | PASS | TECHNICALLY_VALIDATED / NEEDS_VISUAL_REFINEMENT | 2 | 8 | 0 | 5 | 239 |
| run | PASS | TECHNICALLY_VALIDATED / NEEDS_VISUAL_REFINEMENT | 3 | 9 | 1 | 6 | 309 |
| sprint | PASS | TECHNICALLY_VALIDATED / NEEDS_VISUAL_REFINEMENT | 3 | 8 | 1 | 7 | 254 |
| short_pass | PASS | TECHNICALLY_VALIDATED / READY_FOR_VISUAL_ACCEPTANCE | 0 | 7 | 1 | 2 | 144 |
| normal_shot | PASS | TECHNICALLY_VALIDATED / NEEDS_VISUAL_REFINEMENT | 2 | 9 | 0 | 3 | 174 |

## idle

| Nhóm | Loại | Khớp | Samples | Thời lượng dài nhất | Worst | Hiển thị ở gameplay scale | Đề xuất |
|---|---|---|---|---|---|---|---|
| V3 | gap | wrist_far | 1 | 0.0083 s | t=0.466667: excess 7 px, largest 1 px | visible down to 128 px | none (measurement artifact) - owner confirms on the zoom |
| V2 | gap | elbow_far | 49 | 0.375 s | t=0.6: excess 15 px, largest 2 px | n/a (texture-level metric, xem ảnh) | keep (accepted rig limitation) - A08 (elbow far mid-angle regression) |
| V2 | gap | elbow_near | 48 | 0.2083 s | t=0.3: excess 11 px, largest 8 px | n/a (texture-level metric, xem ảnh) | keep (accepted rig limitation) - A11 (creases / outline / stress) - generic |
| V2 | gap | shoulder_far | 22 | 0.075 s | t=0.2: excess 8 px, largest 3 px | n/a (texture-level metric, xem ảnh) | keep (accepted rig limitation) - A11 (stress deformation) - generic |
| V2 | gap | neck | 1 | 0.0083 s | t=0.966667: excess 0 px, largest 13 px | n/a (texture-level metric, xem ảnh) | keep (accepted rig limitation) - A10 (neck coverage) |

## walk

| Nhóm | Loại | Khớp | Samples | Thời lượng dài nhất | Worst | Hiển thị ở gameplay scale | Đề xuất |
|---|---|---|---|---|---|---|---|
| V1 | gap | knee_far | 7 | 0.0367 s | t=0.116667: excess 28 px, largest 26 px | visible down to 128 px | fix (local animation correction) or owner decision |
| V1 | gap | ankle_far | 2 | 0.02 s | t=0.833333: excess 21 px, largest 18 px | visible at source scale only | fix (local animation correction) or owner decision |
| V4 | reconstruction_exposure | knee_near/neck ROI | 24 | 0.12 s | t=0.65: rec_unexpected 79 px | n/a (texture-level metric, xem ảnh) | owner acceptance (conditional) |
| V4 | gap | ankle_far | 15 | 0.07 s | t=0.8: excess 18 px, largest 15 px | visible at source scale only | owner acceptance (conditional) |
| V4 | texture_tear | knee_far | 1 | 0.0033 s | t=0.1: branch 13 (env 5.76) | n/a (texture-level metric, xem ảnh) | owner acceptance (conditional) |
| V4 | texture_tear | knee_near | 1 | 0.0033 s | t=0.616667: branch 6 (env 3.12) | n/a (texture-level metric, xem ảnh) | owner acceptance (conditional) |
| V4 | gap | wrist_far | 1 | 0.0033 s | t=0.833333: excess 7 px, largest 3 px | visible down to 192 px | owner acceptance (conditional) |
| V2 | gap | elbow_far | 48 | 0.3867 s | t=0.5: excess 13 px, largest 2 px | n/a (texture-level metric, xem ảnh) | keep (accepted rig limitation) - A08 (elbow far mid-angle regression) |
| V2 | gap | elbow_near | 39 | 0.1033 s | t=0.85: excess 20 px, largest 8 px | n/a (texture-level metric, xem ảnh) | keep (accepted rig limitation) - A11 (creases / outline / stress) - generic |
| V2 | gap | shoulder_far | 38 | 0.3367 s | t=0.1: excess 6 px, largest 3 px | n/a (texture-level metric, xem ảnh) | keep (accepted rig limitation) - A11 (stress deformation) - generic |
| V2 | gap | knee_far | 21 | 0.1033 s | t=0.0: excess 14 px, largest 9 px | n/a (texture-level metric, xem ảnh) | keep (accepted rig limitation) - A09 (knee far +60) |
| V2 | reconstruction_exposure | knee_near/neck ROI | 15 | 0.0367 s | t=0.216667: rec_unexpected 39 px | n/a (texture-level metric, xem ảnh) | keep (accepted rig limitation) |
| V2 | gap | knee_near | 15 | 0.0533 s | t=0.116667: excess 6 px, largest 11 px | n/a (texture-level metric, xem ảnh) | keep (accepted rig limitation) - A11 (creases) / TD-16 / TD-22 - generic |
| V2 | texture_tear | knee_far | 9 | 0.0867 s | t=0.116667: branch 7 (env 5.13) | n/a (texture-level metric, xem ảnh) | keep (accepted rig limitation) - A09 (knee far +60) |
| V2 | texture_tear | knee_near | 3 | 0.07 s | t=0.733333: branch 4 (env 2.31) | n/a (texture-level metric, xem ảnh) | keep (accepted rig limitation) - A11 (creases) / TD-16 / TD-22 - generic |

## run

| Nhóm | Loại | Khớp | Samples | Thời lượng dài nhất | Worst | Hiển thị ở gameplay scale | Đề xuất |
|---|---|---|---|---|---|---|---|
| V1 | gap | knee_far | 8 | 0.0435 s | t=0.116667: excess 31 px, largest 27 px | visible down to 96 px | fix (local animation correction) or owner decision |
| V1 | gap | ankle_far | 3 | 0.0008 s | t=0.116667: excess 22 px, largest 22 px | visible at source scale only | fix (local animation correction) or owner decision |
| V1 | gap | knee_near | 3 | 0.0175 s | t=0.416667: excess 50 px, largest 57 px | visible down to 64 px | fix (local animation correction) or owner decision |
| V4 | reconstruction_exposure | knee_near/neck ROI | 37 | 0.3101 s | t=0.233333: rec_unexpected 99 px | n/a (texture-level metric, xem ảnh) | owner acceptance (conditional) |
| V4 | gap | shoulder_far | 26 | 0.1341 s | t=0.6: excess 17 px, largest 9 px | visible down to 64 px | owner acceptance (conditional) |
| V4 | gap | ankle_far | 21 | 0.2175 s | t=0.133333: excess 20 px, largest 14 px | visible at source scale only | owner acceptance (conditional) |
| V4 | texture_tear | knee_near | 6 | 0.0341 s | t=0.216667: branch 21 (env 10.06) | n/a (texture-level metric, xem ảnh) | owner acceptance (conditional) |
| V4 | texture_tear | knee_far | 1 | 0.0008 s | t=0.016667: branch 13 (env 8.0) | n/a (texture-level metric, xem ảnh) | owner acceptance (conditional) |
| V4 | gap | knee_far | 1 | 0.0008 s | t=0.066667: excess 18 px, largest 13 px | visible down to 128 px | owner acceptance (conditional) |
| V3 | gap | wrist_far | 1 | 0.0008 s | t=0.216667: excess 6 px, largest 2 px | visible down to 96 px | none (measurement artifact) - owner confirms on the zoom |
| V2 | gap | elbow_near | 46 | 0.7008 s | t=0.033333: excess 27 px, largest 12 px | n/a (texture-level metric, xem ảnh) | keep (accepted rig limitation) - A11 (creases / outline / stress) - generic |
| V2 | gap | elbow_far | 46 | 0.7008 s | t=0.266667: excess 32 px, largest 24 px | n/a (texture-level metric, xem ảnh) | keep (accepted rig limitation) - A08 (elbow far mid-angle regression) |
| V2 | texture_tear | knee_far | 27 | 0.1175 s | t=0.633333: branch 12 (env 10.98) | n/a (texture-level metric, xem ảnh) | keep (accepted rig limitation) - A09 (knee far +60) |
| V2 | gap | knee_far | 24 | 0.1349 s | t=0.033333: excess 11 px, largest 9 px | n/a (texture-level metric, xem ảnh) | keep (accepted rig limitation) - A09 (knee far +60) |
| V2 | gap | shoulder_far | 20 | 0.0341 s | t=0.033333: excess 10 px, largest 4 px | n/a (texture-level metric, xem ảnh) | keep (accepted rig limitation) - A11 (stress deformation) - generic |
| V2 | gap | knee_near | 16 | 0.0341 s | t=0.183333: excess 29 px, largest 27 px | n/a (texture-level metric, xem ảnh) | keep (accepted rig limitation) - A11 (creases) / TD-16 / TD-22 - generic |
| V2 | texture_tear | knee_near | 15 | 0.1008 s | t=0.2: branch 13 (env 10.6) | n/a (texture-level metric, xem ảnh) | keep (accepted rig limitation) - A11 (creases) / TD-16 / TD-22 - generic |
| V2 | reconstruction_exposure | knee_near/neck ROI | 7 | 0.0341 s | t=0.416667: rec_unexpected 46 px | n/a (texture-level metric, xem ảnh) | keep (accepted rig limitation) |
| V2 | gap | wrist_far | 1 | 0.0008 s | t=0.183333: excess 3 px, largest 5 px | n/a (texture-level metric, xem ảnh) | keep (accepted rig limitation) - A15 (idle / pass gap metric) - generic |

## sprint

| Nhóm | Loại | Khớp | Samples | Thời lượng dài nhất | Worst | Hiển thị ở gameplay scale | Đề xuất |
|---|---|---|---|---|---|---|---|
| V1 | gap | knee_far | 2 | 0.0181 s | t=0.133333: excess 28 px, largest 22 px | visible down to 96 px | fix (local animation correction) or owner decision |
| V1 | gap | ankle_far | 2 | 0.0181 s | t=0.15: excess 24 px, largest 21 px | visible at source scale only | fix (local animation correction) or owner decision |
| V1 | texture_tear | knee_far | 1 | 0.0015 s | t=0.016667: branch 22 (env 9.71) | n/a (texture-level metric, xem ảnh) | fix (local animation correction) or owner decision |
| V4 | reconstruction_exposure | knee_near/neck ROI | 36 | 0.3015 s | t=0.183333: rec_unexpected 96 px | n/a (texture-level metric, xem ảnh) | owner acceptance (conditional) |
| V4 | gap | shoulder_far | 24 | 0.1015 s | t=0.25: excess 21 px, largest 10 px | visible down to 96 px | owner acceptance (conditional) |
| V4 | gap | ankle_far | 15 | 0.1848 s | t=0.206667: excess 16 px, largest 15 px | visible down to 256 px | owner acceptance (conditional) |
| V4 | texture_tear | knee_near | 6 | 0.0081 s | t=0.266667: branch 24 (env 12.33) | n/a (texture-level metric, xem ảnh) | owner acceptance (conditional) |
| V4 | texture_tear | knee_far | 5 | 0.0031 s | t=0.007507: branch 20 (env 9.64) | n/a (texture-level metric, xem ảnh) | owner acceptance (conditional) |
| V4 | gap | knee_far | 3 | 0.0015 s | t=0.416667: excess 22 px, largest 15 px | visible down to 96 px | owner acceptance (conditional) |
| V4 | gap | wrist_far | 1 | 0.0015 s | t=0.51: excess 6 px, largest 3 px | visible at source scale only | owner acceptance (conditional) |
| V3 | gap | ankle_far | 1 | 0.0015 s | t=0.45: excess 6 px, largest 1 px | visible at source scale only | none (measurement artifact) - owner confirms on the zoom |
| V2 | gap | elbow_far | 39 | 0.5215 s | t=0.233333: excess 34 px, largest 25 px | n/a (texture-level metric, xem ảnh) | keep (accepted rig limitation) - A08 (elbow far mid-angle regression) |
| V2 | gap | elbow_near | 38 | 0.3433 s | t=0.3: excess 23 px, largest 13 px | n/a (texture-level metric, xem ảnh) | keep (accepted rig limitation) - A11 (creases / outline / stress) - generic |
| V2 | gap | knee_far | 23 | 0.0848 s | t=0.283333: excess 15 px, largest 8 px | n/a (texture-level metric, xem ảnh) | keep (accepted rig limitation) - A09 (knee far +60) |
| V2 | texture_tear | knee_far | 19 | 0.0848 s | t=0.05: branch 14 (env 10.24) | n/a (texture-level metric, xem ảnh) | keep (accepted rig limitation) - A09 (knee far +60) |
| V2 | gap | shoulder_far | 15 | 0.0548 s | t=0.0: excess 9 px, largest 4 px | n/a (texture-level metric, xem ảnh) | keep (accepted rig limitation) - A11 (stress deformation) - generic |
| V2 | texture_tear | knee_near | 14 | 0.0515 s | t=0.183333: branch 16 (env 11.37) | n/a (texture-level metric, xem ảnh) | keep (accepted rig limitation) - A11 (creases) / TD-16 / TD-22 - generic |
| V2 | gap | knee_near | 9 | 0.0015 s | t=0.15: excess 20 px, largest 19 px | n/a (texture-level metric, xem ảnh) | keep (accepted rig limitation) - A11 (creases) / TD-16 / TD-22 - generic |
| V2 | reconstruction_exposure | knee_near/neck ROI | 1 | 0.0015 s | t=0.4: rec_unexpected 35 px | n/a (texture-level metric, xem ảnh) | keep (accepted rig limitation) |

## short_pass

| Nhóm | Loại | Khớp | Samples | Thời lượng dài nhất | Worst | Hiển thị ở gameplay scale | Đề xuất |
|---|---|---|---|---|---|---|---|
| V4 | reconstruction_exposure | knee_near/neck ROI | 29 | 0.2367 s | t=0.3: rec_unexpected 59 px | n/a (texture-level metric, xem ảnh) | owner acceptance (conditional) |
| V4 | gap | ankle_far | 2 | 0.0033 s | t=0.066667: excess 5 px, largest 5 px | visible at source scale only | owner acceptance (conditional) |
| V3 | gap | ankle_far | 1 | 0.0033 s | t=0.5: excess 6 px, largest 2 px | visible down to 256 px | none (measurement artifact) - owner confirms on the zoom |
| V2 | gap | elbow_far | 35 | 0.4845 s | t=0.316667: excess 35 px, largest 33 px | n/a (texture-level metric, xem ảnh) | keep (accepted rig limitation) - A08 (elbow far mid-angle regression) |
| V2 | gap | elbow_near | 33 | 0.1479 s | t=0.383333: excess 25 px, largest 10 px | n/a (texture-level metric, xem ảnh) | keep (accepted rig limitation) - A11 (creases / outline / stress) - generic |
| V2 | gap | shoulder_far | 16 | 0.0533 s | t=0.333333: excess 12 px, largest 3 px | n/a (texture-level metric, xem ảnh) | keep (accepted rig limitation) - A11 (stress deformation) - generic |
| V2 | gap | knee_near | 11 | 0.0367 s | t=0.3: excess 13 px, largest 15 px | n/a (texture-level metric, xem ảnh) | keep (accepted rig limitation) - A11 (creases) / TD-16 / TD-22 - generic |
| V2 | gap | neck | 11 | 0.1133 s | t=0.3: excess 4 px, largest 26 px | n/a (texture-level metric, xem ảnh) | keep (accepted rig limitation) - A10 (neck coverage) |
| V2 | reconstruction_exposure | knee_near/neck ROI | 4 | 0.0367 s | t=0.433333: rec_unexpected 32 px | n/a (texture-level metric, xem ảnh) | keep (accepted rig limitation) |
| V2 | texture_tear | knee_near | 2 | 0.0033 s | t=0.233333: branch 4 (env 2.46) | n/a (texture-level metric, xem ảnh) | keep (accepted rig limitation) - A11 (creases) / TD-16 / TD-22 - generic |

## normal_shot

| Nhóm | Loại | Khớp | Samples | Thời lượng dài nhất | Worst | Hiển thị ở gameplay scale | Đề xuất |
|---|---|---|---|---|---|---|---|
| V1 | gap | ankle_far | 2 | 0.0173 s | t=0.083333: excess 17 px, largest 16 px | visible at source scale only | fix (local animation correction) or owner decision |
| V1 | gap | knee_near | 1 | 0.0007 s | t=0.25: excess 44 px, largest 50 px | visible down to 96 px | fix (local animation correction) or owner decision |
| V4 | reconstruction_exposure | knee_near/neck ROI | 30 | 0.1507 s | t=0.316667: rec_unexpected 96 px | n/a (texture-level metric, xem ảnh) | owner acceptance (conditional) |
| V4 | gap | ankle_far | 4 | 0.0055 s | t=0.066667: excess 15 px, largest 15 px | visible down to 256 px | owner acceptance (conditional) |
| V4 | texture_tear | knee_near | 1 | 0.0007 s | t=0.433333: branch 4 (env 1.59) | n/a (texture-level metric, xem ảnh) | owner acceptance (conditional) |
| V2 | gap | elbow_far | 40 | 0.534 s | t=0.1728: excess 42 px, largest 32 px | n/a (texture-level metric, xem ảnh) | keep (accepted rig limitation) - A08 (elbow far mid-angle regression) |
| V2 | gap | elbow_near | 35 | 0.2673 s | t=0.433333: excess 17 px, largest 9 px | n/a (texture-level metric, xem ảnh) | keep (accepted rig limitation) - A11 (creases / outline / stress) - generic |
| V2 | gap | shoulder_far | 20 | 0.0673 s | t=0.25: excess 7 px, largest 4 px | n/a (texture-level metric, xem ảnh) | keep (accepted rig limitation) - A11 (stress deformation) - generic |
| V2 | gap | neck | 12 | 0.1013 s | t=0.3: excess 12 px, largest 33 px | n/a (texture-level metric, xem ảnh) | keep (accepted rig limitation) - A10 (neck coverage) |
| V2 | texture_tear | knee_near | 10 | 0.1173 s | t=0.3: branch 15 (env 10.78) | n/a (texture-level metric, xem ảnh) | keep (accepted rig limitation) - A11 (creases) / TD-16 / TD-22 - generic |
| V2 | gap | knee_near | 9 | 0.054 s | t=0.266667: excess 24 px, largest 29 px | n/a (texture-level metric, xem ảnh) | keep (accepted rig limitation) - A11 (creases) / TD-16 / TD-22 - generic |
| V2 | reconstruction_exposure | knee_near/neck ROI | 7 | 0.0507 s | t=0.266667: rec_unexpected 43 px | n/a (texture-level metric, xem ảnh) | keep (accepted rig limitation) |
| V2 | gap | knee_far | 2 | 0.0173 s | t=0.116667: excess 13 px, largest 5 px | n/a (texture-level metric, xem ảnh) | keep (accepted rig limitation) - A09 (knee far +60) |
| V2 | texture_tear | knee_far | 1 | 0.0007 s | t=0.116667: branch 4 (env 2.25) | n/a (texture-level metric, xem ảnh) | keep (accepted rig limitation) - A09 (knee far +60) |
