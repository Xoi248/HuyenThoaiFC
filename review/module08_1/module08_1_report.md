# Module 08.1 - Football Motion Refinement & Contact Continuity - bao cao ky thuat

Nhanh `module/08.1`, cha = Module 08 `16170090080dfc14ccd7e7abd351b925c872184a`. Rig da nghiem thu (06.2) `c8a0df29989ffe59db5273d3803b8b17f1453454`. Module 07 accepted `752d7d46a2aff0702a6c958d9bd8aca82f7923cc`.
Khuyen nghi: **NEEDS_ANIMATION_REFINEMENT**. Khong clip nao APPROVED. Module 08 / 08.1 chua nghiem thu.

## 1. Ba loi goc (cung phuong phap do, cung nguong)

| test | Module 08 | Module 08.1 |
|---|---|---|
| F11 acquisition | 27 bien loi, xau nhat 126.027 px (run) | 7 bien loi, xau nhat 8.685 px (through_pass) |
| F12 release | 24 bien loi, xau nhat 99.144 px (gk_dive) | 6 bien loi, xau nhat 57.585 px (sliding_tackle) |
| F27 loop | loi: ['sprint', 'dribble_run'] | loi: ['sprint'] |

Tong 91 bien tiep xuc PLANTED. Nguyen nhan con lai (08.1): {'C_HARD_CONTACT_STATE_SWITCH': 1, 'B_IK_TARGET_OR_BRANCH_DISCONTINUITY': 7, 'A_RAW_AUTHORED_POSE_DISCONTINUITY': 5}. Chi tiet: `contact_continuity_validation.json`.

## 2. Loop seam (F27, h = 1/30 s; 1/120 s de phan biet chuyen dong nhanh voi gay)

| clip | 08: 1/30 | 08.1: 1/30 | 08.1: 1/120 | trung vi chu ky 08.1 (1/30) |
|---|---|---|---|---|
| idle | 6.3 | 6.3 | 1.6 | 3.2 |
| walk | 88.4 | 178.1 | 45.1 | 313.6 |
| run | 86.6 | 267.0 | 46.7 | 267.0 |
| sprint | 1511.7 | 415.3 | 79.8 | 415.3 |
| dribble_run | 1702.2 | 206.3 | 83.0 | 220.1 |
| gk_ready | 8.0 | 20.7 | 5.4 | 17.6 |
| dribble_walk | 35.9 | 144.8 | 37.4 | 156.3 |

## 3. Transition (Godot, 1x, 6 source phase; excess = buoc blend - max(buoc nguon, buoc dich))

| transition | 08 max_step | 08.1 max_step | 08 excess | 08.1 excess | 08.1 xuyen san | 08.1 root pop |
|---|---|---|---|---|---|---|
| dribble_run->run | 128.1 | 91.9 | 12.39 | 6.01 | 0.01 | 4.0 |
| dribble_run->short_pass | 122.3 | 123.4 | 26.23 | 33.56 | 0.0 | 25.56 |
| gk_catch->gk_ready | 7.0 | 7.1 | 6.06 | 6.76 | 0.0 | 0.73 |
| gk_dive->gk_recover | - | 54.6 | - | 1.19 | 0.0 | 0.0 |
| gk_ready->gk_catch | 33.3 | 34.4 | 5.37 | 6.25 | 0.0 | 1.91 |
| gk_ready->gk_dive | 167.5 | 87.1 | 3.64 | 1.93 | 0.0 | 0.62 |
| idle->walk | 73.9 | 62.9 | 4.57 | 2.97 | 0.0 | 3.03 |
| jump->landing | 50.4 | 48.9 | 23.56 | 22.57 | 0.0 | 1.82 |
| normal_shot->idle | 35.1 | 40.2 | 8.08 | 8.08 | 0.0 | 0.96 |
| power_shot->run | 118.1 | 81.1 | 24.34 | 25.17 | 0.0 | 20.16 |
| run->dribble_run | 130.6 | 86.6 | 7.73 | 4.21 | 0.0 | 4.0 |
| run->idle | 107.9 | 67.6 | 21.54 | 20.37 | 0.0 | 22.3 |
| run->normal_shot | 214.0 | 209.3 | 41.97 | 44.88 | 0.0 | 20.53 |
| run->short_pass | 124.6 | 126.3 | 32.86 | 37.73 | 0.0 | 19.62 |
| run->sprint | 145.4 | 103.2 | 14.23 | 15.95 | 0.01 | 4.0 |
| sliding_tackle->idle | 85.6 | 78.2 | 56.91 | 50.64 | 0.0 | 8.27 |
| sprint->run | 132.4 | 120.7 | 7.82 | 3.97 | 0.01 | 5.8 |
| standing_tackle->idle | 18.3 | 24.5 | 4.44 | 3.61 | 0.0 | 1.22 |
| walk->run | 128.1 | 68.3 | 18.31 | 16.74 | 0.01 | 10.02 |

## 4. Kick regression (boot outline, cung spec Module 07)

* Module 07: support lock 33.489 px, world slide 4.697 px, xuyen san 0.638 px, LIMIT 0, UNREACHABLE 0
* Module 08: support lock 3.0 px, world slide 0.753 px, xuyen san 0.126 px, LIMIT 0, UNREACHABLE 0
* Module 08.1: support lock 2.0 px, world slide 0.144 px, xuyen san 0.01 px, LIMIT 0, UNREACHABLE 0

## 5. Visual validator

* 440 mau visual / 31 clip (Module 08: 404). Reconstruction visibility + texture exposure TICH HOP (khong con NOT_INTEGRATED).
* Fixture v2.0: NEG_neck_60=bat, NEG_neck_m55_head_m40=bat, NEG_knee_near_175=bat, NEG_elbow_near_m175=LOT, NEG_hip_near_120=bat, NEG_ankle_far_80=bat, NEG_spine_m60=LOT, CTRL_rest=bat, CTRL_arm_swing=bat, CTRL_stride=bat
* Fixture v2.1 (joint-local): NEG_neck_60=bat, NEG_neck_m55_head_m40=bat, NEG_knee_near_175=LOT, NEG_elbow_near_m175=LOT, NEG_hip_near_120=bat, NEG_ankle_far_80=LOT, NEG_spine_m60=LOT, CTRL_rest=bat, CTRL_arm_swing=bat, CTRL_stride=bat
* Gate visual: per-clip visual status = max(Module 08 gap metric (unchanged), exposure core v2.0: whole-image reconstruction-unexpected excess <= 25 px and boundary-fill excess <= 150 px). interior line-art excess is reported (status_v2_0_full) but not gating: proven non-discriminating (occlusion; see visual_exposure_v2_1.json CTRL_stride / idle).

## 6. Golden six + thu vien

| clip | trang thai | ly do chinh |
|---|---|---|
| idle | VALIDATED |  |
| walk | NEEDS_REVIEW | contact acquire near t=0.25: step change 5.068 px > 3.0 px (F11/F12 rule); visual NEEDS_REVIEW at t=0.52 (elbow_near, knee_near, knee_far) |
| run | NEEDS_REVIEW | visual NEEDS_REVIEW at t=0.2 (neck, shoulder_far, elbow_near, elbow_far, knee_far) |
| sprint | NEEDS_REVIEW | python W_LOOP_VELOCITY; godot W_LOOP_VELOCITY; loop seam velocity 415.3 deg/s > 360 (F27 rule) |
| run_start | NEEDS_REVIEW | contact release near t=0.306: step change 8.846 px > 4.753 px (F11/F12 rule); visual NEEDS_REVIEW at t=0.119 (neck, shoulder_far, elbow_near, elbow_far, knee_near, ankle_far) |
| run_stop | NEEDS_REVIEW | visual NEEDS_REVIEW at t=0.0 (neck, shoulder_far, elbow_near) |
| dribble_run | NEEDS_REVIEW | visual NEEDS_REVIEW at t=0.6 (shoulder_far, elbow_near, elbow_far, knee_near, ankle_far) |
| receive_ball | NEEDS_REVIEW | visual NEEDS_REVIEW at t=0.15 (shoulder_far, elbow_far, knee_near, ankle_far) |
| short_pass | NEEDS_REVIEW | contact acquire far t=0.11: step change 6.44 px > 3.0 px (F11/F12 rule); contact release far t=0.033: step change 9.881 px > 3.506 px (F11/F12 rule); visual NEEDS_REVIEW at t=0.2 (neck, shoulder_far, elbow_far, knee_near |
| long_pass | NEEDS_REVIEW | contact acquire near t=0.688: step change 5.81 px > 3.0 px (F11/F12 rule); visual NEEDS_REVIEW at t=0.208 (neck, shoulder_far, elbow_near, elbow_far, knee_near, ankle_far) |
| normal_shot | NEEDS_REVIEW | visual NEEDS_REVIEW at t=0.2 (shoulder_far, elbow_near, elbow_far, knee_near, ankle_far) |
| power_shot | NEEDS_REVIEW | visual NEEDS_REVIEW at t=0.48 (neck, shoulder_near, shoulder_far, elbow_far) |
| standing_tackle | NEEDS_REVIEW | contact release near t=0.108: step change 9.702 px > 8.908 px (F11/F12 rule); visual NEEDS_REVIEW at t=0.15 (neck, shoulder_far, elbow_near, elbow_far, knee_near, ankle_far) |
| jump | NEEDS_REVIEW | planted foot lock error 24.61 px; contact release near t=0.248: step change 15.385 px > 8.328 px (F11/F12 rule); contact release far t=0.248: step change 11.405 px > 10.355 px (F11/F12 rule) |
| landing | NEEDS_REVIEW | planted foot lock error 10.74 px; contact acquire far t=0.0576: step change 6.681 px > 3.0 px (F11/F12 rule); visual NEEDS_REVIEW at t=0.2 (neck, shoulder_far, elbow_near, elbow_far) |
| celebration | NEEDS_REVIEW | planted foot lock error 18.37 px; visual NEEDS_REVIEW at t=0.3 (neck, shoulder_far, elbow_near, elbow_far) |
| gk_ready | NEEDS_REVIEW | visual NEEDS_REVIEW at t=0.0 (neck, elbow_near, elbow_far, ankle_far) |
| gk_catch | NEEDS_REVIEW | visual NEEDS_REVIEW at t=0.252 (neck, shoulder_far, elbow_far) |
| dribble_walk | NEEDS_REVIEW | visual NEEDS_REVIEW at t=0.52 (shoulder_far, elbow_far, knee_near, knee_far, ankle_far) |
| trap_ball | NEEDS_REVIEW | visual NEEDS_REVIEW at t=0.41 (neck, elbow_near, ankle_far) |
| turn_with_ball | NEEDS_REVIEW | visual NEEDS_REVIEW at t=0.2 (elbow_far) |
| through_pass | NEEDS_REVIEW | contact acquire far t=0.1008: step change 8.685 px > 3.291 px (F11/F12 rule); contact acquire near t=0.4368: step change 4.391 px > 3.0 px (F11/F12 rule); visual NEEDS_REVIEW at t=0.1848 (neck, shoulder_far, elbow_near,  |
| volley | NEEDS_REVIEW | contact acquire near t=0.688: step change 8.554 px > 3.0 px (F11/F12 rule); visual NEEDS_REVIEW at t=0.384 (elbow_near, elbow_far, knee_near) |
| sliding_tackle | NEEDS_REVIEW | planted foot lock error 30.68 px; planted foot world slide 22.33 px; contact release far t=0.18: step change 57.585 px > 16.164 px (F11/F12 rule) |
| block | NEEDS_REVIEW | visual NEEDS_REVIEW at t=0.3 (neck, elbow_near, elbow_far, ankle_far) |
| interception | NEEDS_REVIEW | visual NEEDS_REVIEW at t=0.43 (shoulder_far, elbow_far, ankle_far) |
| header | NEEDS_REVIEW | planted foot lock error 22.10 px; visual NEEDS_REVIEW at t=0.4 (neck, shoulder_far, elbow_near, elbow_far) |
| disappointed | NEEDS_REVIEW | visual NEEDS_REVIEW at t=0.7 (shoulder_far, elbow_near, knee_near, ankle_far) |
| hit_reaction | NEEDS_REVIEW | visual NEEDS_REVIEW at t=0.1 (neck, shoulder_far, elbow_near) |
| gk_dive | NEEDS_REVIEW | planted foot lock error 12.06 px; planted foot world slide 9.49 px; visual NEEDS_REVIEW at t=0.5 (neck, shoulder_far, elbow_near, elbow_far, knee_far) |
| gk_recover (supporting) | NEEDS_REVIEW | planted foot lock error 9.36 px; visual NEEDS_REVIEW at t=0.5 (neck, shoulder_far, elbow_near, elbow_far, knee_near, knee_far, ankle_far) |

Thu vien chinh: {'VALIDATED': 1, 'NEEDS_REVIEW': 29, 'REJECTED': 0}. P0 VALIDATED: 1 / 18.

## 7. Tieu chi nghiem thu

* A01_baseline_integrity: PASS
* A02_rest_pose: PASS
* A03_contact_acquisition: FAIL
* A04_contact_release: FAIL
* A05_loop_velocity: FAIL
* A06_transition_continuity: FAIL
* A07_ground_penetration: PASS
* A08_foot_lock: FAIL
* A09_full_visual_validator: PASS
* A10_geometry: PASS
* A11_golden_six: FAIL
* A12_core_library: FAIL
* A13_complete_library: PASS
* A14_ball_contact: FAIL
* A15_runtime_parity: PASS
* A16_in_place: PASS
* A17_runtime_independence: PASS
* A18_depth_sorting: PASS
* A19_regression: FAIL
* A20_evidence: NEEDS_REVIEW (owner visual review)

## 8. Regression / hieu nang / TD

* Rest pose: PASS; rig 47 file: xem regression_report.json; Module 07 suite: re-run.
* Chuoi 03.1-06.2 (TD-34): {'status': 'FAIL', 'runner_exit': 1, 'unexplained_differences': ['assets/characters/base/metadata/assembly_validation_report_v2.json']}
* Benchmark: [{'instances': 1, 'scenario': 'idle', 'module08': {'bone_update_ms_median': 0.192, 'bone_update_ms_p95': 0.358, 'build_ms': 10.13, 'draw_calls_median': 10.0, 'events_dispatched': 2, 'frame_ms_median': 7.236, 'frame_ms_p95': 11.459, 'ground_correction_ms_median': 0.0, 'node_count': 45.0, 'static_mem_delta_mb': 0.48, 'video_mem_mb': 28.84}, 'module08_1': {'bone_update_ms_median': 0.181, 'bone_update_ms_p95': 0.226, 'build_ms': 9.66, 'draw_calls_median': 10.0, 'events_dispatched': 2, 'frame_ms_median': 7.026, 'frame_ms_p95': 9.764, 'ground_correction_ms_median': 0.0, 'node_count': 45.0, 'static_mem_delta_mb': 0.48, 'video_mem_mb': 28.84}}, {'instances': 1, 'scenario': 'locomotion', 'module08': {'bone_update_ms_median': 0.189, 'bone_update_ms_p95': 0.274, 'build_ms': 10.13, 'draw_calls_median': 10.0, 'events_dispatched': 15, 'frame_ms_median': 7.514, 'frame_ms_p95': 11.841, 'ground_correction_ms_median': 0.0, 'node_count': 45.0, 'static_mem_delta_mb': 0.48, 'video_mem_mb': 28.84}, 'module08_1': {'bone_update_ms_median': 0.187, 'bone_update_ms_p95': 0.298, 'build_ms': 9.66, 'draw_calls_median': 10.0, 'events_dispatched': 15, 'frame_ms_median': 7.219, 'frame_ms_p95': 10.937, 'ground_correction_ms_median': 0.0, 'node_count': 45.0, 'static_mem_delta_mb': 0.48, 'video_mem_mb': 28.84}}, {'instances': 1, 'scenario': 'independent', 'module08': {'bone_update_ms_median': 0.186, 'bone_update_ms_p95': 0.312, 'build_ms': 10.13, 'draw_calls_median': 10.0, 'events_dispatched': 21, 'frame_ms_median': 7.895, 'frame_ms_p95': 11.735, 'ground_correction_ms_median': 0.0, 'node_count': 45.0, 'static_mem_delta_mb': 0.48, 'video_mem_mb': 28.84}, 'module08_1': {'bone_update_ms_median': 0.193, 'bone_update_ms_p95': 0.3, 'build_ms': 9.66, 'draw_calls_median': 10.0, 'events_dispatched': 21, 'frame_ms_median': 7.579, 'frame_ms_p95': 11.398, 'ground_correction_ms_median': 0.0, 'node_count': 45.0, 'static_mem_delta_mb': 0.48, 'video_mem_mb': 28.84}}, {'instances': 1, 'scenario': 'action_heavy', 'module08': {'bone_update_ms_median': 0.186, 'bone_update_ms_p95': 0.274, 'build_ms': 10.13, 'draw_calls_median': 10.0, 'events_dispatched': 39, 'frame_ms_median': 7.226, 'frame_ms_p95': 8.684, 'ground_correction_ms_median': 0.0, 'node_count': 45.0, 'static_mem_delta_mb': 0.48, 'video_mem_mb': 28.84}, 'module08_1': {'bone_update_ms_median': 0.194, 'bone_update_ms_p95': 0.268, 'build_ms': 9.66, 'draw_calls_median': 10.0, 'events_dispatched': 39, 'frame_ms_median': 7.173, 'frame_ms_p95': 8.628, 'ground_correction_ms_median': 0.0, 'node_count': 45.0, 'static_mem_delta_mb': 0.48, 'video_mem_mb': 28.84}}, {'instances': 1, 'scenario': 'transition_linear', 'module08': {'bone_update_ms_median': 0.239, 'bone_update_ms_p95': 0.531, 'build_ms': 10.13, 'draw_calls_median': 10.0, 'events_dispatched': 17, 'frame_ms_median': 7.278, 'frame_ms_p95': 10.493, 'ground_correction_ms_median': 0.0, 'node_count': 45.0, 'static_mem_delta_mb': 0.48, 'video_mem_mb': 28.84}, 'module08_1': {'bone_update_ms_median': 0.237, 'bone_update_ms_p95': 0.574, 'build_ms': 9.66, 'draw_calls_median': 10.0, 'events_dispatched': 17, 'frame_ms_median': 7.384, 'frame_ms_p95': 12.022, 'ground_correction_ms_median': 0.0, 'node_count': 45.0, 'static_mem_delta_mb': 0.48, 'video_mem_mb': 28.84}}, {'instances': 1, 'scenario': 'transition_ground_aware', 'module08': {'bone_update_ms_median': 0.228, 'bone_update_ms_p95': 0.656, 'build_ms': 10.13, 'draw_calls_median': 10.0, 'events_dispatched': 17, 'frame_ms_median': 7.017, 'frame_ms_p95': 10.276, 'ground_correction_ms_median': 0.055, 'node_count': 45.0, 'static_mem_delta_mb': 0.48, 'video_mem_mb': 28.84}, 'module08_1': {'bone_update_ms_median': 0.24, 'bone_update_ms_p95': 0.735, 'build_ms': 9.66, 'draw_calls_median': 10.0, 'events_dispatched': 17, 'frame_ms_median': 7.224, 'frame_ms_p95': 10.531, 'ground_correction_ms_median': 0.066, 'node_count': 45.0, 'static_mem_delta_mb': 0.48, 'video_mem_mb': 28.84}}, {'instances': 11, 'scenario': 'idle', 'module08': {'bone_update_ms_median': 1.402, 'bone_update_ms_p95': 1.805, 'build_ms': 86.96, 'draw_calls_median': 80.0, 'events_dispatched': 16, 'frame_ms_median': 16.763, 'frame_ms_p95': 21.63, 'ground_correction_ms_median': 0.0, 'node_count': 495.0, 'static_mem_delta_mb': 7.95, 'video_mem_mb': 29.54}, 'module08_1': {'bone_update_ms_median': 1.448, 'bone_update_ms_p95': 1.967, 'build_ms': 86.42, 'draw_calls_median': 80.0, 'events_dispatched': 16, 'frame_ms_median': 16.369, 'frame_ms_p95': 22.185, 'ground_correction_ms_median': 0.0, 'node_count': 495.0, 'static_mem_delta_mb': 7.67, 'video_mem_mb': 29.54}}, {'instances': 11, 'scenario': 'locomotion', 'module08': {'bone_update_ms_median': 1.815, 'bone_update_ms_p95': 2.767, 'build_ms': 86.96, 'draw_calls_median': 80.0, 'events_dispatched': 245, 'frame_ms_median': 19.969, 'frame_ms_p95': 28.916, 'ground_correction_ms_median': 0.0, 'node_count': 495.0, 'static_mem_delta_mb': 7.95, 'video_mem_mb': 29.54}, 'module08_1': {'bone_update_ms_median': 1.801, 'bone_update_ms_p95': 3.003, 'build_ms': 86.42, 'draw_calls_median': 80.0, 'events_dispatched': 245, 'frame_ms_median': 19.723, 'frame_ms_p95': 28.49, 'ground_correction_ms_median': 0.0, 'node_count': 495.0, 'static_mem_delta_mb': 7.67, 'video_mem_mb': 29.54}}, {'instances': 11, 'scenario': 'independent', 'module08': {'bone_update_ms_median': 1.906, 'bone_update_ms_p95': 2.299, 'build_ms': 86.96, 'draw_calls_median': 80.0, 'events_dispatched': 276, 'frame_ms_median': 17.377, 'frame_ms_p95': 24.507, 'ground_correction_ms_median': 0.0, 'node_count': 495.0, 'static_mem_delta_mb': 7.95, 'video_mem_mb': 29.54}, 'module08_1': {'bone_update_ms_median': 2.025, 'bone_update_ms_p95': 2.89, 'build_ms': 86.42, 'draw_calls_median': 80.0, 'events_dispatched': 276, 'frame_ms_median': 19.018, 'frame_ms_p95': 26.748, 'ground_correction_ms_median': 0.0, 'node_count': 495.0, 'static_mem_delta_mb': 7.67, 'video_mem_mb': 29.54}}, {'instances': 11, 'scenario': 'action_heavy', 'module08': {'bone_update_ms_median': 1.864, 'bone_update_ms_p95': 2.741, 'build_ms': 86.96, 'draw_calls_median': 80.0, 'events_dispatched': 295, 'frame_ms_median': 18.919, 'frame_ms_p95': 26.437, 'ground_correction_ms_median': 0.0, 'node_count': 495.0, 'static_mem_delta_mb': 7.95, 'video_mem_mb': 29.54}, 'module08_1': {'bone_update_ms_median': 1.77, 'bone_update_ms_p95': 2.526, 'build_ms': 86.42, 'draw_calls_median': 80.0, 'events_dispatched': 295, 'frame_ms_median': 17.664, 'frame_ms_p95': 25.422, 'ground_correction_ms_median': 0.0, 'node_count': 495.0, 'static_mem_delta_mb': 7.67, 'video_mem_mb': 29.54}}, {'instances': 11, 'scenario': 'transition_linear', 'module08': {'bone_update_ms_median': 2.497, 'bone_update_ms_p95': 4.084, 'build_ms': 86.96, 'draw_calls_median': 80.0, 'events_dispatched': 268, 'frame_ms_median': 20.779, 'frame_ms_p95': 29.059, 'ground_correction_ms_median': 0.0, 'node_count': 495.0, 'static_mem_delta_mb': 7.95, 'video_mem_mb': 29.54}, 'module08_1': {'bone_update_ms_median': 2.184, 'bone_update_ms_p95': 3.07, 'build_ms': 86.42, 'draw_calls_median': 80.0, 'events_dispatched': 268, 'frame_ms_median': 18.051, 'frame_ms_p95': 25.089, 'ground_correction_ms_median': 0.0, 'node_count': 495.0, 'static_mem_delta_mb': 7.67, 'video_mem_mb': 29.54}}, {'instances': 11, 'scenario': 'transition_ground_aware', 'module08': {'bone_update_ms_median': 2.657, 'bone_update_ms_p95': 4.75, 'build_ms': 86.96, 'draw_calls_median': 80.0, 'events_dispatched': 268, 'frame_ms_median': 20.537, 'frame_ms_p95': 34.051, 'ground_correction_ms_median': 0.513, 'node_count': 495.0, 'static_mem_delta_mb': 7.95, 'video_mem_mb': 29.54}, 'module08_1': {'bone_update_ms_median': 2.337, 'bone_update_ms_p95': 3.357, 'build_ms': 86.42, 'draw_calls_median': 80.0, 'events_dispatched': 268, 'frame_ms_median': 17.745, 'frame_ms_p95': 25.065, 'ground_correction_ms_median': 0.465, 'node_count': 495.0, 'static_mem_delta_mb': 7.67, 'video_mem_mb': 29.54}}, {'instances': 22, 'scenario': 'idle', 'module08': {'bone_update_ms_median': 3.227, 'bone_update_ms_p95': 5.387, 'build_ms': 162.71, 'draw_calls_median': 157.0, 'events_dispatched': 36, 'frame_ms_median': 29.893, 'frame_ms_p95': 38.634, 'ground_correction_ms_median': 0.0, 'node_count': 990.0, 'static_mem_delta_mb': 15.62, 'video_mem_mb': 30.31}, 'module08_1': {'bone_update_ms_median': 2.972, 'bone_update_ms_p95': 4.058, 'build_ms': 157.26, 'draw_calls_median': 157.0, 'events_dispatched': 36, 'frame_ms_median': 26.613, 'frame_ms_p95': 34.244, 'ground_correction_ms_median': 0.0, 'node_count': 990.0, 'static_mem_delta_mb': 15.69, 'video_mem_mb': 30.31}}, {'instances': 22, 'scenario': 'locomotion', 'module08': {'bone_update_ms_median': 3.588, 'bone_update_ms_p95': 5.665, 'build_ms': 162.71, 'draw_calls_median': 157.0, 'events_dispatched': 484, 'frame_ms_median': 32.202, 'frame_ms_p95': 43.567, 'ground_correction_ms_median': 0.0, 'node_count': 990.0, 'static_mem_delta_mb': 15.62, 'video_mem_mb': 30.31}, 'module08_1': {'bone_update_ms_median': 3.358, 'bone_update_ms_p95': 4.909, 'build_ms': 157.26, 'draw_calls_median': 157.0, 'events_dispatched': 484, 'frame_ms_median': 29.359, 'frame_ms_p95': 38.788, 'ground_correction_ms_median': 0.0, 'node_count': 990.0, 'static_mem_delta_mb': 15.69, 'video_mem_mb': 30.31}}, {'instances': 22, 'scenario': 'independent', 'module08': {'bone_update_ms_median': 4.166, 'bone_update_ms_p95': 6.151, 'build_ms': 162.71, 'draw_calls_median': 157.0, 'events_dispatched': 561, 'frame_ms_median': 33.713, 'frame_ms_p95': 43.581, 'ground_correction_ms_median': 0.0, 'node_count': 990.0, 'static_mem_delta_mb': 15.62, 'video_mem_mb': 30.31}, 'module08_1': {'bone_update_ms_median': 4.109, 'bone_update_ms_p95': 5.58, 'build_ms': 157.26, 'draw_calls_median': 157.0, 'events_dispatched': 561, 'frame_ms_median': 31.831, 'frame_ms_p95': 40.01, 'ground_correction_ms_median': 0.0, 'node_count': 990.0, 'static_mem_delta_mb': 15.69, 'video_mem_mb': 30.31}}, {'instances': 22, 'scenario': 'action_heavy', 'module08': {'bone_update_ms_median': 3.518, 'bone_update_ms_p95': 4.977, 'build_ms': 162.71, 'draw_calls_median': 157.0, 'events_dispatched': 552, 'frame_ms_median': 29.552, 'frame_ms_p95': 39.082, 'ground_correction_ms_median': 0.0, 'node_count': 990.0, 'static_mem_delta_mb': 15.62, 'video_mem_mb': 30.31}, 'module08_1': {'bone_update_ms_median': 3.836, 'bone_update_ms_p95': 5.762, 'build_ms': 157.26, 'draw_calls_median': 157.0, 'events_dispatched': 552, 'frame_ms_median': 32.517, 'frame_ms_p95': 42.447, 'ground_correction_ms_median': 0.0, 'node_count': 990.0, 'static_mem_delta_mb': 15.69, 'video_mem_mb': 30.31}}, {'instances': 22, 'scenario': 'transition_linear', 'module08': {'bone_update_ms_median': 4.25, 'bone_update_ms_p95': 6.45, 'build_ms': 162.71, 'draw_calls_median': 157.0, 'events_dispatched': 524, 'frame_ms_median': 30.584, 'frame_ms_p95': 40.651, 'ground_correction_ms_median': 0.0, 'node_count': 990.0, 'static_mem_delta_mb': 15.62, 'video_mem_mb': 30.31}, 'module08_1': {'bone_update_ms_median': 4.457, 'bone_update_ms_p95': 6.444, 'build_ms': 157.26, 'draw_calls_median': 157.0, 'events_dispatched': 524, 'frame_ms_median': 32.395, 'frame_ms_p95': 44.024, 'ground_correction_ms_median': 0.0, 'node_count': 990.0, 'static_mem_delta_mb': 15.69, 'video_mem_mb': 30.31}}, {'instances': 22, 'scenario': 'transition_ground_aware', 'module08': {'bone_update_ms_median': 5.079, 'bone_update_ms_p95': 7.393, 'build_ms': 162.71, 'draw_calls_median': 157.0, 'events_dispatched': 524, 'frame_ms_median': 34.646, 'frame_ms_p95': 41.715, 'ground_correction_ms_median': 0.953, 'node_count': 990.0, 'static_mem_delta_mb': 15.62, 'video_mem_mb': 30.31}, 'module08_1': {'bone_update_ms_median': 5.468, 'bone_update_ms_p95': 8.065, 'build_ms': 157.26, 'draw_calls_median': 157.0, 'events_dispatched': 524, 'frame_ms_median': 35.898, 'frame_ms_p95': 45.702, 'ground_correction_ms_median': 1.036, 'node_count': 990.0, 'static_mem_delta_mb': 15.69, 'video_mem_mb': 30.31}}]
* TD-28: PARTIALLY_RESOLVED
* TD-29: RESOLVED_PENDING_ACCEPTANCE
* TD-31: OPEN
* TD-32: PARTIALLY_RESOLVED
* TD-33: RESOLVED_PENDING_ACCEPTANCE
* TD-34: PARTIALLY_RESOLVED

## 9. Tests

{"module08_tests_on_v2_ui": {"PASS": 3, "FAIL": 0, "NEEDS_REVIEW": 0}, "module08_tests_on_v2_python": {"PASS": 24, "FAIL": 3, "NEEDS_REVIEW": 2, "NOT_TESTED": 1}, "module08_tests_on_v2_godot": {"PASS": 38, "FAIL": 0, "NEEDS_REVIEW": 0, "NOT_TESTED": 0}, "module08_1_python_R": {"PASS": 29, "FAIL": 8, "NEEDS_REVIEW": 1, "NOT_TESTED": 2}, "module08_1_godot_R": {"FAIL": 3, "NEEDS_REVIEW": 1, "PASS": 9}}
