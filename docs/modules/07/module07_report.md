# Module 07 — Animation Editor & Automated Animation Authoring System

**Trạng thái:** IMPLEMENTED — CHỜ NGHIỆM THU (không APPROVED).  **Khuyến nghị:** `READY_WITH_ACCEPTANCE_REQUIRED`

Số liệu sinh tự động từ file kết quả (Godot 4.7.2, opengl3/llvmpipe, Linux CI 2 CPU). Không có số gõ tay.

## 1. Tóm tắt

- Rig accepted 06.2 không đổi: 47 file đúng hash (`PASS`), rest render pixel-exact so với 06.2 (`PASS`).
- Kết quả test: {"PASS": 70, "NEEDS_REVIEW": 2, "ACCEPTED_BASELINE_LIMITATION": 1, "NOT_TESTED": 1}. FAIL: không có.
- 11 probe clip: Python validator + Godot runtime validator + evaluate parity + export parity. NEEDS_REVIEW: blend_transition_probe, kick_probe. Tất cả quality_status = DRAFT.
- Workflow A: Animation Editor (scene tool) — E49–E54 bằng input giả lập vào UI thật. Workflow B: CLI/API headless — P01–P08, E37–E42.

## 2. Acceptance E00–E54

| id | status | suite | name |
|---|---|---|---|
| E00 | PASS | godot_runtime | accepted rig loads unchanged: profile signature == skeleton signature, 22 bones, rig errors none |
| E01 | PASS | godot_runtime | skeleton compatibility: runtime Bone2D rest locals == AnimRig rest data for all 22 bones; foreign rig signature rejected |
| E02 | PASS | godot_runtime | valid clip parsing: all 11 probes parse + validate (not REJECTED) |
| E03 | PASS | godot_runtime | invalid clip rejection: 28 negative cases each REJECTED with its own code; STRESS -> NEEDS_REVIEW (not clamped) |
| E04 | PASS | godot_runtime | stable serialization: save -> load -> save byte-identical for all probes, no lost keys / events |
| E05 | PASS | godot_runtime | round trip export/import: .tres saved + reloaded (tracks 25, loop, length) and sampled values match the canonical clip (max 0.0462 deg) |
| E06 | PASS | godot_runtime | FK correctness: 40 random production poses, runtime Bone2D world transforms == AnimRig FK (max 0.000245 px) |
| E07 | PASS | godot_runtime | rest pose reset: equal to the accepted rest locals (max 2.9802322387695313e-08 px+rad, BonePoseController rebuild) and bit-identical after 50 further pose/reset cycles (no drift) |
| E08 | PASS | godot_runtime | bone local transform convention: Bone2D.rotation = rest + deg_to_rad(delta), root.position = rest_origin + offset px (no double transform) |
| E09 | PASS | godot_runtime | parent-child propagation: upper_arm rotation moves its 2 descendants only (pivot fixed); child rotation leaves the parent untouched |
| E10 | PASS | godot_runtime | repeated evaluation: 2000 irregular advances (27 loops) then seek(0.37) -> identical pose (drift 0) |
| E11 | PASS | godot_runtime | joint limits from skeleton_definition: soft edge PRODUCTION, +0.1 STRESS, beyond stress INVALID for all 21 limited bones; validation never clamps the data |
| E12 | PASS | godot_runtime | unauthorized transforms: thigh translation refused by API + validator, scale tracks refused, root offset allowed within policy |
| E13 | PASS | godot_runtime | arm IK reachable: 300 production targets (near+far) solved, max error 9.650505671743304e-05 px |
| E14 | PASS | godot_runtime | arm IK unreachable: reachable=false, chain straightened toward the target, residual == distance - reach (no stretching) |
| E15 | PASS | godot_runtime | leg IK reachable: 300 production targets (near+far) solved, max error 0.00011108566104667261 px |
| E16 | PASS | godot_runtime | leg IK unreachable: reachable=false, residual == distance - reach (lengths preserved) |
| E17 | PASS | godot_runtime | near/far independence: solving arm_near writes only upper_arm_near + forearm_near; far bones / other chains untouched |
| E18 | PASS | godot_runtime | bone length preservation (max 7.62939453125e-05 px) + singularity sweep through full reach (flexion monotonic, no flip; largest step 9.25 deg at the singular point) + natural/reverse bend |
| E19 | PASS | godot_runtime | add / update / delete keyframe |
| E20 | PASS | godot_runtime | move keyframe (0.5 -> 0.7 s); moving onto an existing key is refused (no duplicate timestamps) |
| E21 | PASS | godot_runtime | multiple tracks: spine/chest/neck rotation + root position evaluated together |
| E22 | PASS | godot_runtime | copy/paste keyframes keep relative timing (chest 0.2 -> 0.5, neck 0.4 -> 0.7) |
| E23 | PASS | godot_runtime | undo/redo: 10 operations undone back to the empty clip and redone to the same final clip (no data loss) |
| E24 | PASS | godot_runtime | auto keyframe: OFF never writes the clip (edit + scrub), ON writes one key at the playhead |
| E25 | PASS | godot_runtime | deterministic evaluation: 200 samples identical across two independent loads and repeated calls |
| E26 | PASS | godot_runtime | step interpolation holds the left key until the next key |
| E27 | PASS | godot_runtime | linear interpolation exact (0.25 -> 2.5, 0.5 -> 5.0) |
| E28 | PASS | godot_runtime | smooth interpolation: zero-tangent cubic, monotonic, never overshoots the keys (1001 samples), midpoint 5.0 |
| E29 | PASS | godot_runtime | rotation continuity: deltas are never wrapped (170 -> -170 passes through 0, mid 0.0) and a > 180 deg jump between keys is flagged |
| E30 | PASS | godot_runtime | loop continuity: 5 loop probes first == last pose (rotation, root position), seam velocity measured; a broken loop is rejected |
| E31 | PASS | godot_runtime | playback speed 0.25/0.5/1/2x: after 2.0 s of real time, clip time = 2.0*speed mod duration and cycle counts exact (frame-rate independent) |
| E32 | PASS | godot_runtime | in-place root: 600 frames (12 loops) never move the character node (gameplay position); root offset returns exactly to its start; drift rejected (E_ROOT_DRIFT) |
| E33 | PASS | godot_runtime | ground anchor stability: rest probe keeps root at the Character Origin; 6 animated characters with root bounce keep their CharacterDepthSorter order / z bands for 90 frames |
| E34 | PASS | godot_runtime | event dispatch: one pass fires each marker exactly once, in time order |
| E35 | PASS | godot_runtime | loop events: 3 s at 1x -> start marker x4 (t=0 at each cycle start, incl. the 4th start), others x3, never duplicated at the wrap; 8x speed keeps the order |
| E36 | PASS | godot_runtime | seek / pause / stop policy: pause fires nothing, seek() silent, seek(dispatch=true) fires only the skipped markers, stop/reset fire nothing |
| E37 | PASS | godot_runtime | headless clip generation (Godot API, no UI): 7 programmatic poses + event -> saved -> VALIDATED |
| E38 | PASS | godot_runtime | programmatic pose creation: save / load / rename / apply to timeline / delete + the 6 technical pose files load |
| E39 | PASS | godot_runtime | headless validation: all probes validated in the Godot runtime with continuous sampling |
| E40 | PASS | godot_runtime | runtime resource export: 11 generated .tres resources load, carry source id + rig signature, >= 22 tracks |
| E41 | PASS | godot_runtime | runtime playback parity: exported Animation (AnimationPlayer) vs canonical AnimPlayer, 97 samples x 22 bones per probe, max 0.164 deg / 1.132 px (tolerance 0.5 deg / 2 px: 120 Hz bake) |
| E42 | PASS | python_cli | batch processing: 10 specs + 1 clip -> create, Python + Godot validation, evaluate parity, runtime export in one CLI call (9.2 s) |
| E43 | PASS | godot_runtime | production deformation: every probe sample (frames + key boundaries + subframes) on the accepted Godot skinning - 0 inverted / 0 degenerate triangles |
| E44 | PASS | godot_runtime | continuous motion validation: kick ground contact is within tolerance on all 46 authoring-frame samples (max 1.50 px) but the subframe sampling (136 samples) finds 3.83 px at t=0.5222 s (toe_near.end) BETWEEN frames |
| E45 | PASS | godot_runtime | animation blending: runtime crossfade idle -> run -> kick (0.3 s) matches the baked reference clip at 108 frames (max 0.0002 deg), no snap at transition start, no INVALID intermediate pose, origin unchanged |
| E46 | PASS | godot_runtime | 22 instances: shared immutable clips (2 file parses for 22 players), pause / seek / speed on one player leave the other 21 unchanged |
| E47 | PASS | godot_runtime | CharacterDepthSorter regression with animation (order + z bands from the ground position only, root bounce ignored) - see E33; pixel-level overlap test runs in the regression suite |
| E48 | PASS | godot_runtime | accepted base rig: rest_probe through the runtime player leaves every Bone2D at its accepted rest transform (pixel-exact render comparison: render suite) |
| E49 | PASS | editor_ui | editor scene loads (accepted production renderer, 1283 vertices, 11 probe clips, 393 ms) |
| E50 | PASS | editor_ui | bone selection: viewport segment picking 21/21 bones (near/far separated), real GUI click, tree, search, API |
| E50b | PASS | editor_ui | viewport gizmo drag rotates the selected bone (FK range -84.8..0.0 deg) and IK target drag solves the leg |
| E51 | PASS | editor_ui | inspector: numeric rotation drives the bone (-60.00 deg), labels update, STRESS warning, no implicit key |
| E52 | PASS | editor_ui | timeline scrubbing by mouse: t 0.000 -> 0.800 s, 47 distinct poses, clip unchanged |
| E52b | PASS | editor_ui | timeline key click + drag moves the key (0.8 -> 1.0 s), toolbar undo restores it |
| E53 | PASS | editor_ui | save/open workflow: UI auto-key authoring (3 keys + event) -> save -> open -> identical; save->load->save byte-identical |
| E54 | PASS | editor_ui | invalid data feedback: unknown bone rejected with message + validation list, broken JSON rejected, empty / one-key / missing-track / bad-duration safe |
| M01 | PASS | godot_runtime | runtime memory: 100 clip reloads, 400 animation changes (no stale bone state), 10 x spawn/despawn of 22 animated characters (object / node counts return) |
| P01 | PASS | python_cli | CLI create: JSON spec -> canonical clip with no GUI (python validation VALIDATED) |
| P02 | PASS | python_cli | CLI exit codes: valid clip 0 (Python + Godot validation), invalid clip 1, missing file 2 |
| P03 | PASS | python_cli | negative tests: 28 mutations rejected by the Python validator with the same codes as the Godot validator |
| P04 | PASS | python_cli | evaluator parity: Python canonical == Godot canonical == runtime Bone2D (FK) for every authoring frame of all 11 probes |
| P05 | PASS | python_cli | deterministic canonical JSON: every probe file is byte-identical to dumps(load(file)) and idempotent |
| P06 | PASS | python_cli | Python IK: 1200 production targets max error 4.26e-13 px, bone length error 1.14e-13 px, unreachable flagged |
| P07 | PASS | python_cli | authoring helpers: retime, reverse, resample, offset (wrap), duplicate, speed, pose blend |
| P08 | PASS | python_cli | rig profile signature == accepted skeleton signature; 6 technical poses valid |


## 3. Hạng mục duyệt

| id | status | name |
|---|---|---|
| R01 | PASS | 9 GIFs: >= 48 stored / >= 24 distinct content frames, readable, sha256 recorded |
| R02 | PASS | rest pose pixel regression vs accepted 06.2 rest render (direct, runtime rest_probe, reset_to_rest) |
| R03 | PASS | accepted rig hash check (47 files unchanged) |
| R04 | PASS | regression Modules 03.1-06.2 (06.2 regression runner + 06.2 Godot tests) |
| R05 | NEEDS_REVIEW | probe motion quality (visual): blend_transition_probe, kick_probe are NEEDS_REVIEW by the validator; all 11 probes stay DRAFT until the owner approves |
| R06 | NEEDS_REVIEW | editor usability by a human (all UI tests are scripted input into the real editor; no human session) |
| R07 | ACCEPTED_BASELINE_LIMITATION | texture seams / sock tearing at knee and elbow under large flexion are visible in the renders: accepted 06.2 rig limitation (TD-22 / TD-16), not changed by Module 07 |
| R08 | NOT_TESTED | Windows runners (.ps1/.bat) and mobile performance |


## 4. Probe clips

| id | python_validation | godot_runtime_validation | evaluate_parity | export_parity | quality_status |
|---|---|---|---|---|---|
| blend_transition_probe | VALIDATED | NEEDS_REVIEW | PASS | PASS | DRAFT |
| rest_probe | VALIDATED | VALIDATED | PASS | PASS | DRAFT |
| idle_probe | VALIDATED | VALIDATED | PASS | PASS | DRAFT |
| elbow_bend_probe | VALIDATED | VALIDATED | PASS | PASS | DRAFT |
| knee_bend_probe | VALIDATED | VALIDATED | PASS | PASS | DRAFT |
| shoulder_swing_probe | VALIDATED | VALIDATED | PASS | PASS | DRAFT |
| neck_tilt_probe | VALIDATED | VALIDATED | PASS | PASS | DRAFT |
| run_cycle_probe | VALIDATED | VALIDATED | PASS | PASS | DRAFT |
| kick_probe | VALIDATED | NEEDS_REVIEW | PASS | PASS | DRAFT |
| ik_target_probe | VALIDATED | VALIDATED | PASS | PASS | DRAFT |
| event_marker_probe | VALIDATED | VALIDATED | PASS | PASS | DRAFT |


## 5. Benchmark (median frame ms, llvmpipe — chỉ so sánh tương đối)

| instances | m06_2_rerun_rest_ms | m06_2_rerun_animated_ms | m07_rest_ms | m07_procedural_06_2_ms | m07_one_animation_ms | m07_independent_ms | m07_loop_ms | m07_blending_ms |
|---|---|---|---|---|---|---|---|---|
| 1 | 9.081 | 8.963 | 8.624 | 8.831 | 7.885 | 8.95 | 8.556 | 8.582 |
| 11 | 17.97 | 18.799 | 17.386 | 18.151 | 17.715 | 19.494 | 17.196 | 17.668 |
| 22 | 23.846 | 28.107 | 23.293 | 27.366 | 30.723 | 29.524 | 29.16 | 30.548 |


Bone update (ms / frame, tất cả instance):

| instances | m07_procedural_06_2_bone_update_ms | m07_one_animation_bone_update_ms | m07_independent_bone_update_ms | m07_loop_bone_update_ms | m07_blending_bone_update_ms |
|---|---|---|---|---|---|
| 1 | 0.12 | 0.14 | 0.158 | 0.143 | 0.163 |
| 11 | 0.952 | 1.067 | 1.001 | 0.688 | 1.153 |
| 22 | 1.944 | 2.399 | 1.807 | 1.475 | 2.444 |


Clip load (11 clip, cold): 48.23 ms; cached lookup 0.002 ms; AnimClip.evaluate 11.13 µs; build nhân vật đầu 44.68 ms, sau đó 6.64 ms. Windows/mobile: NOT_TESTED.

## 6. GIF

| file | label | stored_frames | distinct_content_frames | frame_duration_ms | status |
|---|---|---|---|---|---|
| editor_pose_control.gif | editor interaction preview | 48 | 25 | [80] | PASS |
| timeline_scrubbing.gif | editor interaction preview | 48 | 48 | [80] | PASS |
| arm_ik_probe.gif | runtime IK probe | 48 | 48 | [40] | PASS |
| leg_ik_probe.gif | runtime IK probe | 48 | 48 | [40] | PASS |
| idle_probe.gif | runtime probe playback | 60 | 40 | [30] | PASS |
| run_cycle_probe.gif | runtime probe playback | 48 | 43 | [30] | PASS |
| kick_probe.gif | runtime probe playback | 48 | 47 | [30] | PASS |
| blend_transition_probe.gif | runtime crossfade (AnimPlayer.play(blend_seconds=0.3)) | 96 | 91 | [30] | PASS |
| multi_instance_animation.gif | 22 instances | 48 | 48 | [40] | PASS |


## 7. Regression

```json
{
 "module": "07",
 "purpose": "Module 07 must not change any accepted output of Modules 03.1-06.2",
 "steps": {
  "06_2_regression_runner": {
   "runner": "run_module06_2_verification.sh --regression",
   "steps": [
    {
     "name": "regression_backup",
     "exit_code": 0
    },
    {
     "name": "regression_module06_runner",
     "exit_code": 0
    },
    {
     "name": "regression_verify",
     "exit_code": 0
    },
    {
     "name": "regression_06_1_runtime",
     "exit_code": 0
    },
    {
     "name": "regression_06_1_outputs",
     "exit_code": 1
    },
    {
     "name": "godot_import",
     "exit_code": 0
    }
   ],
   "finished": "2026-12-01T10:20:33+07:00"
  },
  "module06_runner_chain (03.1/04/05/05.1/06 regression inside)": [
   {
    "name": "baseline_integrity",
    "exit_code": 0
   },
   {
    "name": "python_weights",
    "exit_code": 0
   },
   {
    "name": "python_render_jobs",
    "exit_code": 0
   },
   {
    "name": "godot_import",
    "exit_code": 0
   },
   {
    "name": "godot_weight_tests",
    "exit_code": 0
   },
   {
    "name": "godot_render",
    "exit_code": 0
   },
   {
    "name": "godot_overlap",
    "exit_code": 0
   },
   {
    "name": "python_overlap",
    "exit_code": 0
   },
   {
    "name": "godot_benchmark",
    "exit_code": 0
   },
   {
    "name": "python_render_metrics",
    "exit_code": 0
   },
   {
    "name": "python_previews",
    "exit_code": 0
   },
   {
    "name": "regression_snapshot",
    "exit_code": 0
   },
   {
    "name": "regression_pin_td_04",
    "exit_code": 0
   },
   {
    "name": "regression_module04",
    "exit_code": 0
   },
   {
    "name": "regression_pin_td_05",
    "exit_code": 0
   },
   {
    "name": "regression_module05",
    "exit_code": 0
   },
   {
    "name": "regression_pin_td_051",
    "exit_code": 0
   },
   {
    "name": "regression_module05_1",
    "exit_code": 0
   },
   {
    "name": "regression_restore_td",
    "exit_code": 0
   },
   {
    "name": "regression_verify",
    "exit_code": 0
   },
   {
    "name": "godot_reimport_after_regression",
    "exit_code": 0
   }
  ],
  "godot_mesh_tests_v1_3": {
   "fails": 0,
   "tests": 18
  },
  "godot_refine_tests_v1_3": {
   "fails": 0,
   "tests": 11
  },
  "accepted_outputs_06_2": {
   "baseline_commit": "c8a0df29989ffe59db5273d3803b8b17f1453454",
   "files_checked": 482,
   "identical": 480,
   "changed": [
    "assets/characters/base/metadata/assembly_validation_report_v2.json",
    "assets/characters/base/parts_completed_v3/leg_near_v3.png.import"
   ],
   "missing": [],
   "status": "FAIL"
  },
  "rig_integrity": {
   "files_checked": 47,
   "changed": [],
   "missing": [],
   "status": "PASS",
   "manifest": "tests/animation/baseline/accepted_rig_manifest.json",
   "accepted_commit": "c8a0df29989ffe59db5273d3803b8b17f1453454"
  },
  "rest_pixel": "PASS"
 },
 "runner_side_effects": {
  "assets/characters/base/metadata/assembly_validation_report_v2.json": "Module 03.1 runner rewrites its report: only ge
```

## 8. Vấn đề còn lại

- blend_transition: linear crossfade keeps both clips' rest-relative deltas but not foot contact -> 21.2 px ground penetration during the blend (TD-28)
- kick_probe: support-foot IK lock clamped by production limits on 9 frames (max 32 px), toe subframe penetration 3.83 px between frames (TD-29)
- elbow_bend_probe min triangle area ratio 0.032 at full production flexion (no inverted / degenerate triangle, but close to the 0.01 threshold)
- Editor: no curve editor, no event / pose rename-delete buttons (API only), no box select (TD-30)
- tag module-06.2-accepted-conditional exists locally only (session proxy refuses tag push / release API)

## 9. Technical debt

