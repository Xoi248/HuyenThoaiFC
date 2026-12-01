# Module 08 — Football Animation Library & Motion Quality System

**Trạng thái:** IMPLEMENTED — CHỜ NGHIỆM THU (không APPROVED). **Khuyến nghị:** `NEEDS_ANIMATION_REFINEMENT`

Tạo lúc 2026-12-01T17:06+07:00; mọi số đọc từ file kết quả (Godot 4.7.2 opengl3/llvmpipe, Linux 2 CPU).

## 1. Thư viện

Mục tiêu 30 · đã tạo 30 · VALIDATED 1 · NEEDS_REVIEW 29 · REJECTED 0 · chưa làm 0. P0: 1/18 VALIDATED. Không clip nào APPROVED.

| id | category | s | loop | events | contact | geometry | visual | export | final | lý do |
|---|---|---|---|---|---|---|---|---|---|---|
| idle | locomotion | 2.0 | loop | 1 | PASS | PASS | ACCEPTED_BASELINE_LIMITATION | PASS | **VALIDATED** |  |
| walk | locomotion | 1.0 | loop | 5 | NEEDS_REVIEW | PASS | NEEDS_REVIEW | PASS | **NEEDS_REVIEW** | planted foot lock error 10.00 px; visual NEEDS_REVIEW at t=0.333333 (elbow_near, elbow_far, knee_near, ankle_far) |
| run | locomotion | 0.7 | loop | 5 | NEEDS_REVIEW | PASS | NEEDS_REVIEW | PASS | **NEEDS_REVIEW** | godot W_GROUND_PENETRATION; planted foot lock error 5.97 px; visual NEEDS_REVIEW at t=0.175 (neck, shoulder_far, elbow_near, elbow_far, knee_far) |
| sprint | locomotion | 0.52 | loop | 5 | NEEDS_REVIEW | PASS | NEEDS_REVIEW | PASS | **NEEDS_REVIEW** | python W_LOOP_VELOCITY; godot W_LOOP_VELOCITY; godot W_GROUND_PENETRATION; planted foot lock error 5.84 px; visual NEEDS_REVIEW at t=0.333333 (neck, shoulder_fa |
| run_start | locomotion | 0.34 | once | 5 | PASS | PASS | NEEDS_REVIEW | PASS | **NEEDS_REVIEW** | visual NEEDS_REVIEW at t=0.166667 (neck, elbow_near, elbow_far, knee_far, ankle_far) |
| run_stop | locomotion | 0.42 | once | 4 | PASS | PASS | NEEDS_REVIEW | PASS | **NEEDS_REVIEW** | visual NEEDS_REVIEW at t=0.0 (neck, shoulder_far, elbow_near, knee_near) |
| dribble_run | ball_control | 0.74 | loop | 6 | PASS | PASS | NEEDS_REVIEW | PASS | **NEEDS_REVIEW** | python W_LOOP_VELOCITY; godot W_LOOP_VELOCITY; godot W_GROUND_PENETRATION; visual NEEDS_REVIEW at t=0.6 (shoulder_far, elbow_near, elbow_far, knee_near, ankle_f |
| receive_ball | ball_control | 0.5 | once | 5 | PASS | PASS | NEEDS_REVIEW | PASS | **NEEDS_REVIEW** | visual NEEDS_REVIEW at t=0.15 (shoulder_far, elbow_far, knee_near, ankle_far) |
| short_pass | passing | 0.55 | once | 8 | PASS | PASS | NEEDS_REVIEW | PASS | **NEEDS_REVIEW** | visual NEEDS_REVIEW at t=0.2 (neck, shoulder_far, elbow_far, knee_near, ankle_far) |
| long_pass | passing | 0.8 | once | 8 | PASS | PASS | NEEDS_REVIEW | PASS | **NEEDS_REVIEW** | visual NEEDS_REVIEW at t=0.266667 (neck, shoulder_far, elbow_near, elbow_far, knee_near, ankle_far) |
| normal_shot | shooting | 0.72 | once | 8 | PASS | PASS | NEEDS_REVIEW | PASS | **NEEDS_REVIEW** | visual NEEDS_REVIEW at t=0.3 (neck, shoulder_far, elbow_near, elbow_far, ankle_far) |
| power_shot | shooting | 0.96 | once | 8 | PASS | PASS | NEEDS_REVIEW | PASS | **NEEDS_REVIEW** | godot W_GROUND_PENETRATION; visual NEEDS_REVIEW at t=0.133333 (shoulder_far, elbow_near, elbow_far, knee_near, knee_far, ankle_far) |
| standing_tackle | defending | 0.6 | once | 5 | PASS | PASS | NEEDS_REVIEW | PASS | **NEEDS_REVIEW** | visual NEEDS_REVIEW at t=0.108 (neck, shoulder_far, elbow_near, elbow_far, ankle_far) |
| jump | aerial | 0.62 | once | 5 | NEEDS_REVIEW | PASS | NEEDS_REVIEW | PASS | **NEEDS_REVIEW** | planted foot lock error 8.22 px; visual NEEDS_REVIEW at t=0.2 (neck, shoulder_far, elbow_far, ankle_far) |
| landing | aerial | 0.36 | once | 6 | PASS | PASS | NEEDS_REVIEW | PASS | **NEEDS_REVIEW** | visual NEEDS_REVIEW at t=0.2 (neck, shoulder_far, elbow_far, ankle_far) |
| celebration | reaction | 1.6 | once | 9 | NEEDS_REVIEW | PASS | NEEDS_REVIEW | PASS | **NEEDS_REVIEW** | godot W_GROUND_PENETRATION; planted foot lock error 9.87 px; visual NEEDS_REVIEW at t=1.333333 (neck, shoulder_far, elbow_near, elbow_far) |
| gk_ready | goalkeeper | 1.4 | loop | 1 | PASS | PASS | NEEDS_REVIEW | PASS | **NEEDS_REVIEW** | visual NEEDS_REVIEW at t=0.0 (neck, elbow_near, elbow_far, ankle_far) |
| gk_catch | goalkeeper | 0.6 | once | 3 | PASS | PASS | NEEDS_REVIEW | PASS | **NEEDS_REVIEW** | visual NEEDS_REVIEW at t=0.252 (neck, shoulder_far, elbow_near, elbow_far, knee_near, ankle_far) |
| dribble_walk | ball_control | 1.0 | loop | 6 | PASS | PASS | NEEDS_REVIEW | PASS | **NEEDS_REVIEW** | godot W_GROUND_PENETRATION; visual NEEDS_REVIEW at t=0.52 (shoulder_far, elbow_near, elbow_far, knee_far, ankle_far) |
| trap_ball | ball_control | 0.5 | once | 5 | PASS | PASS | NEEDS_REVIEW | PASS | **NEEDS_REVIEW** | godot W_GROUND_PENETRATION; visual NEEDS_REVIEW at t=0.41 (neck, elbow_near, elbow_far, wrist_far, ankle_far) |
| turn_with_ball | ball_control | 0.5 | once | 5 | NEEDS_REVIEW | PASS | NEEDS_REVIEW | PASS | **NEEDS_REVIEW** | planted foot world slide 7.29 px; visual NEEDS_REVIEW at t=0.133333 (elbow_near, elbow_far) |
| through_pass | passing | 0.56 | once | 8 | PASS | PASS | NEEDS_REVIEW | PASS | **NEEDS_REVIEW** | visual NEEDS_REVIEW at t=0.1848 (neck, shoulder_far, elbow_far, knee_near, ankle_far) |
| volley | shooting | 0.8 | once | 9 | PASS | PASS | NEEDS_REVIEW | PASS | **NEEDS_REVIEW** | godot W_GROUND_PENETRATION; visual NEEDS_REVIEW at t=0.384 (shoulder_far, elbow_near, elbow_far, knee_near) |
| sliding_tackle | defending | 1.0 | once | 9 | NEEDS_REVIEW | PASS | NEEDS_REVIEW | PASS | **NEEDS_REVIEW** | godot W_GROUND_PENETRATION; planted foot lock error 22.95 px; visual NEEDS_REVIEW at t=0.18 (neck, elbow_far, knee_near) |
| block | defending | 0.5 | once | 3 | PASS | PASS | NEEDS_REVIEW | PASS | **NEEDS_REVIEW** | visual NEEDS_REVIEW at t=0.3 (neck, elbow_near, elbow_far, knee_near, ankle_far) |
| interception | defending | 0.5 | once | 5 | PASS | PASS | NEEDS_REVIEW | PASS | **NEEDS_REVIEW** | visual NEEDS_REVIEW at t=0.466667 (shoulder_far, elbow_near, elbow_far, ankle_far) |
| header | aerial | 0.72 | once | 5 | PASS | PASS | NEEDS_REVIEW | PASS | **NEEDS_REVIEW** | visual NEEDS_REVIEW at t=0.4 (neck, shoulder_far, elbow_near, elbow_far) |
| disappointed | reaction | 1.2 | once | 3 | PASS | PASS | NEEDS_REVIEW | PASS | **NEEDS_REVIEW** | godot W_GROUND_PENETRATION; visual NEEDS_REVIEW at t=0.72 (shoulder_far, elbow_near, knee_near, ankle_far) |
| hit_reaction | reaction | 0.4 | once | 3 | PASS | PASS | NEEDS_REVIEW | PASS | **NEEDS_REVIEW** | visual NEEDS_REVIEW at t=0.133333 (neck, elbow_near, elbow_far, knee_near, ankle_far) |
| gk_dive | goalkeeper | 1.0 | once | 6 | PASS | PASS | NEEDS_REVIEW | PASS | **NEEDS_REVIEW** | godot W_GROUND_PENETRATION; visual NEEDS_REVIEW at t=0.5 (neck, shoulder_far, elbow_near, elbow_far, knee_far) |

## 2. Tiêu chí

- M08-A01 Module 07 conditional acceptance recorded: **PASS**
- M08-A02 accepted Base Rig unchanged: **PASS**
- M08-A03 Ground Contact System works: **PASS**
- M08-A04 foot-lock IK improvement with evidence: **PASS**
- M08-A05 kick ground penetration regression handled: **PASS**
- M08-A06 ground-aware transition works: **PASS**
- M08-A07 blend penetration <= 2 px in the required production transitions: **PASS**
- M08-A08 full visual deformation validator with coverage + negative tests: **NEEDS_REVIEW**
- M08-A09 Animation Registry works: **PASS**
- M08-A10 motion specification -> canonical clip by code: **PASS**
- M08-A11 headless batch authoring: **PASS**
- M08-A12 runtime export exact: **PASS**
- M08-A13 football events: **PASS**
- M08-A14 in-place policy keeps the logical position: **PASS**
- M08-A15 transitions dispatch no duplicate events: **PASS**
- M08-A16 22 characters with independent state: **PASS**
- M08-A17 CharacterDepthSorter regression: **PASS**
- M08-A18 no new rest pose regression: **PASS**
- M08-A19 regression runner does not modify immutable accepted assets: **PASS**
- M08-A20 enough evidence for independent review: **PASS**
- M08-B01 P0 core clips done (18/18 created, 1 VALIDATED by the gate): **NEEDS_REVIEW**
- M08-B02 walk / run / sprint quality + clear difference: **NEEDS_REVIEW**
- M08-B03 normal / power shot phases + silhouette: **NEEDS_REVIEW**
- M08-B04 passing ball contact event exact: **PASS**
- M08-B05 dribble contact metadata: **NEEDS_REVIEW**
- M08-B06 landing without serious penetration: **PASS**
- M08-B07 no production inversion / degenerate triangle: **PASS**
- M08-B08 no forbidden transform: **PASS**
- M08-B09 no production joint-limit violation: **PASS**
- M08-B10 every clip has a full validation report: **PASS**
- M08-B11 loop clips seamless: **FAIL**
- M08-B12 acceptable visual quality at gameplay scale: **NEEDS_REVIEW**

## 3. Kiểm thử
{"PASS": 66, "FAIL": 3, "NEEDS_REVIEW": 1, "NOT_TESTED": 1} · FAIL: ['F11', 'F12', 'F27']

| id | status | suite | test |
|---|---|---|---|
| F00 | PASS | python | Module 07 acceptance record: USER_ACCEPTANCE.md = ACCEPTED_WITH_CONDITIONS, original acceptance_report.json byte-identical to the reviewed handover (counts {'PASS': 70, 'NEEDS_REVI |
| F01 | PASS | python | accepted rig integrity: 47 accepted files hash-identical to the Module 06.2 manifest |
| F02 | PASS | python | skeleton compatibility: registry + 30 clips carry the accepted rig signature / family |
| F03 | PASS | godot_runtime | animation schema compatibility: 30 registry clips load through AnimClipLibrary and pass the Godot validator (not REJECTED); registry signature == rig |
| F04 | PASS | python | existing clip regression: Module 07 Godot suite re-run (49 PASS, FAIL []); 11 probe clips + specs unchanged vs the accepted Module 07 commit |
| F05 | PASS | godot_runtime | runtime renderer compatibility: production scene (7 Polygon2D, 3 Sprite2D, 22 Bone2D) unchanged, 1283 vertices |
| F06 | PASS | godot_runtime | foot contact points: rest pose -> both boot outlines exactly on their ground lines (sum error 0.0001 px), state PLANTED |
| F07 | PASS | godot_runtime | ground penetration detection (negative fixture: root pushed 10 px into the pitch): measured 10.000 / 10.000 px |
| F08 | PASS | godot_runtime | planted / ground validation at runtime (60 Hz playback of every clip on the real Bone2D chain): max penetration 0.70 px; clips over 2 px: [] |
| F09 | PASS | python | foot-lock IK (kick, support foot planted the whole clip): penetration 0.638 -> 0.126 px, support lock error 33.489 -> 3.0 px, world slide 4.697 -> 0.753 px, limit samples 0 |
| F10 | PASS | python | unreachable foot target (900 px away): status UNREACHABLE, residual 704.5 px reported, bone length error 2.84e-14 px, joints inside production range |
| F11 | FAIL | python | contact acquisition: ankle path continuous around every PLANTED start (no step change > max(3 px, 2.5 x local median) per 1/240 s) |
| F12 | FAIL | python | contact release: same continuity test around every PLANTED end |
| F13 | PASS | godot_runtime | ground-aware compensation on the Module 07 blend scenario (idle->run->kick probes, 0.3 s): linear 9.13 px -> ground-aware 0.00 px |
| F14 | PASS | godot_runtime | transition idle -> walk (idle_to_locomotion): ground-aware max penetration 0.00 px (linear crossfade 7.48 px), root drift 0.0, duplicate gameplay events 0, max visual root correcti |
| F14b | PASS | godot_runtime | transition run -> idle (locomotion_to_idle): ground-aware max penetration 0.00 px (linear crossfade 41.19 px), root drift 0.0, duplicate gameplay events 0, max visual root correcti |
| F15 | PASS | godot_runtime | transition walk -> run (locomotion_to_locomotion): ground-aware max penetration 0.12 px (linear crossfade 26.09 px), root drift 0.0, duplicate gameplay events 0, max visual root co |
| F15b | PASS | godot_runtime | transition run -> dribble_run (locomotion_to_locomotion): ground-aware max penetration 0.08 px (linear crossfade 15.56 px), root drift 0.0, duplicate gameplay events 0, max visual  |
| F16 | PASS | godot_runtime | transition run -> sprint (locomotion_to_locomotion): ground-aware max penetration 0.03 px (linear crossfade 19.73 px), root drift 0.0, duplicate gameplay events 0, max visual root  |
| F17 | PASS | godot_runtime | transition sprint -> run (locomotion_to_locomotion): ground-aware max penetration 0.12 px (linear crossfade 23.43 px), root drift 0.0, duplicate gameplay events 0, max visual root  |
| F18 | PASS | godot_runtime | transition run -> short_pass (to_action): ground-aware max penetration 0.00 px (linear crossfade 25.44 px), root drift 0.0, duplicate gameplay events 0, max visual root correction  |
| F19 | PASS | godot_runtime | transition run -> normal_shot (to_action): ground-aware max penetration 0.00 px (linear crossfade 35.52 px), root drift 0.0, duplicate gameplay events 0, max visual root correction |
| F19b | PASS | godot_runtime | transition normal_shot -> idle (action_to_base): ground-aware max penetration 0.00 px (linear crossfade 2.66 px), root drift 0.0, duplicate gameplay events 0, max visual root corre |
| F20 | PASS | godot_runtime | transition jump -> landing (aerial_to_landing): ground-aware max penetration 0.00 px (linear crossfade 3.18 px), root drift 0.0, duplicate gameplay events 0, max visual root correc |
| F20b | PASS | godot_runtime | transition standing_tackle -> idle (action_to_base): ground-aware max penetration 0.00 px (linear crossfade 3.43 px), root drift 0.0, duplicate gameplay events 0, max visual root c |
| F20c | PASS | godot_runtime | transition sliding_tackle -> idle (action_to_base): ground-aware max penetration 0.00 px (linear crossfade 35.57 px), root drift 0.0, duplicate gameplay events 0, max visual root c |
| F20d | PASS | godot_runtime | transition gk_ready -> gk_catch (goalkeeper_save): ground-aware max penetration 0.00 px (linear crossfade 0.21 px), root drift 0.0, duplicate gameplay events 0, max visual root cor |
| F20e | PASS | godot_runtime | transition gk_ready -> gk_dive (goalkeeper_save): ground-aware max penetration 0.00 px (linear crossfade 0.04 px), root drift 0.0, duplicate gameplay events 0, max visual root corr |
| F21 | PASS | godot_runtime | interrupt + event ownership: phase policies ["anticipation", "plant", "backswing", "acceleration", "contact", "follow_through", "recovery"]; non-forced interrupt during anticipatio |
| F22 | PASS | python | registry validation: schema v1, 30 entries, source paths + content hashes match, runtime resources present=True, 30 action ids all resolve |
| F23 | PASS | python | clip compatibility: 30 clips pass the Python validator on the accepted rig (not REJECTED) |
| F24 | PASS | python | motion specification -> canonical clip by code: regenerating short_pass + landing from their specs reproduces the stored bytes; every clip's spec_sha256 matches its current spec |
| F25 | PASS | python | canonical serialization: dumps(load(file)) == file for all 30 clips |
| F26 | PASS | python | runtime export: 30 Godot Animation resources, AnimationPlayer vs AnimPlayer parity (max 0.069 deg), events match |
| F27 | FAIL | python | locomotion loops: 7 loop clips seamless (pose + velocity seam, root drift) |
| F28 | PASS | python | action phases: every action clip has >= 3 phases (anticipation .. recovery) and its gameplay-equivalent event lies in a contact phase |
| F29 | PASS | python | distinct clip content: pose-space RMS distance of the required pairs >= 4 deg (min pair 5.78); closest pair overall (5.78, 'interception', 'standing_tackle') |
| F30 | PASS | godot_runtime | foot contact events: every clip with a declared stance acquisition (PLANTED interval starting after t = 0) emits foot_contact_* |
| F31 | PASS | godot_runtime | ball contact events: gameplay-equivalent event time == metadata.ball_contact.time_seconds for every ball clip |
| F32 | PASS | godot_runtime | event timing: one cycle at speed 0.5 / 1 / 2 and dt 1/60 .. 0.71 s (several markers inside one update) dispatches exactly the clip's event set |
| F33 | PASS | godot_runtime | event loop behaviour: 4 run cycles -> every event exactly 4 times ({ "foot_release_far": 4, "foot_contact_near": 4, "animation_peak": 4, "foot_release_near": 4, "foot_contact_far": |
| F34 | PASS | godot_runtime | variable delta time: pose at clip time 0.4 s identical through dt 1/60, 0.1, 0.013 (max deviation 7.105427357601002e-15 deg) |
| F35 | PASS | godot_runtime | variable playback speed 0.5x / 2x reaches the same pose at the same clip time (included in F34 paths) |
| F36 | PASS | godot_runtime | in-place behaviour: all 30 clips keep the visual root offset inside the translation policy (max |x| 40.0, |y| 117.4 px) |
| F37 | PASS | godot_runtime | logical position isolation: character node stays at its logical position (321.0, 654.0) after playing all clips (now (321.0, 654.0)) |
| F38 | PASS | python | triangle inversion: 0 production samples with inverted triangles in all 30 clips (Godot geometry on the accepted skinning) |
| F39 | PASS | python | degenerate triangles: min area ratio over all clips 0.019 (threshold 0.01 kept) |
| F40 | PASS | python | joint limits: no INVALID key / sample; STRESS samples reported per clip |
| F41 | PASS | python | ground checks: authoring (4 subframes) + runtime (60 Hz) penetration <= 2 px; over: {} |
| F42 | NEEDS_REVIEW | python | visual seam gap (part-group renders, 06 method): hip fixture NEEDS_REVIEW, rest control PASS; fixtures NOT caught (texture tearing without transparent holes - outside the gap metri |
| F43 | PASS | python | outline validation: dark-stroke components vs rest per joint ROI measured on 404 Godot frames (max new breaks 3) |
| F44 | NOT_TESTED | python | hidden reconstruction visibility / texture exposure: requires per-part tinted render passes (06.2 refine renderer) - NOT integrated in the Module 08 frame renderer |
| F45 | PASS | python | continuous motion validation: every clip evaluated on authoring frames + key boundaries + subframes (Python 4 subframes, Godot runtime samples) |
| F46 | PASS | godot_runtime | 1 character(s): registry playback + forced transitions for 45 frames without error |
| F47 | PASS | godot_runtime | 11 character(s): registry playback + forced transitions for 45 frames without error |
| F48 | PASS | godot_runtime | 22 characters: registry playback + forced transitions for 45 frames without error |
| F49 | PASS | godot_runtime | independent animation state: 22 players -> 22 distinct (clip, time) states |
| F50 | PASS | godot_runtime | shared immutable clips: 0 new file parses for 22 players x 30 clips (cache entries 33) |
| F51 | PASS | godot_runtime | CharacterDepthSorter with 22 animated players: z bands follow the LOGICAL ground y (animation root offsets do not reorder) |
| F52 | PASS | godot_runtime | resource cleanup: after freeing 34 players the node count delta is 0, object delta 1 |
| F53 | PASS | godot_runtime | animation transition performance: advance during a ground-aware blend 218 us / frame (ground correction median 35 us) on llvmpipe CI |
| F54 | PASS | godot_ui | Animation Library Browser (Module 07 editor extension): categories, registry clip opens in the editor, phases / contacts / ball / validation shown, live ground state, worst-frame j |
| F55 | PASS | python | AI authoring API: a new motion spec (not in the library) -> canonical clip by code, validator VALIDATED, penetration 0.0 px |
| F55b | PASS | godot_ui | 22-player demo: 21 different clips, 652 events (48 gameplay), depth order by logical ground y, replay |
| F56 | PASS | python | headless generation: the whole library is built by football_library.py build (no GUI, no manual key) and exported by the Godot batch |
| F56b | PASS | godot_ui | Football Animation Showcase: clip select, play/replay/loop/speed/scale, skeleton/ground/ball overlays, 6 comparison modes |
| F57 | PASS | python | batch validation: Godot batch over 30 clips (validate + evaluate + export) status PASS |
| F58 | PASS | python | regression runner isolation: old runners (03.1-06.2 chain) executed in a temporary git worktree; none of the files they regenerate appears changed in the working tree; accepted rig |
| F59 | PASS | python | accepted assets integrity: 47 files of the Module 08 start snapshot unchanged |
| F62 | PASS | python | negative fixtures: 13/13 injected defects detected (fixtures are never registered as production clips) |
| H01 | PASS | godot_runtime | holdout transitions (seed 4242): 48 random pairs, random source phase, speed 0.8-1.25, 9 with a second switch mid-blend: ground-aware max 0.52 px (linear 42.39 px), duplicate gamep |

## 4. Ground / foot lock / blend

- kick: {"penetration_ok": true, "planted_error_ok": true, "world_slide_px": 0.753, "limit_reached_samples": 0, "unreachable_samples": 0, "root_compensation_px": [3.0, 5.962]}
- Module 07 blend scenario: {"ground_aware": 0.0, "linear_m07": 9.133}
- transition matrix (ground-aware max / linear max): 0.12 / 41.19 px; holdout {"max_pen_ground_aware": 0.5196533203125, "max_pen_linear": 42.3873901367188, "dup_gameplay": 0}
- Python holdout: max penetration 1.47 px, INVALID samples 0, STRESS samples 0

## 5. Benchmark (median frame ms)

| n | idle | loco | independent | action | trans linear | trans ground-aware | ground corr ms | M07 rerun independent | M07 rerun blending |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 9.254 | 10.082 | 8.816 | 8.867 | 10.869 | 10.516 | 0.07 | 9.236 | 9.297 |
| 11 | 24.089 | 23.796 | 25.865 | 19.721 | 22.887 | 21.737 | 0.454 | 19.442 | 19.256 |
| 22 | 32.616 | 33.814 | 32.764 | 34.297 | 34.006 | 33.651 | 0.851 | 31.75 | 29.833 |

## 6. Regression

- rig: PASS (47 file) · rest: PASS · Module 07 suites: {"PASS": 58, "NOT_TESTED": 1} · isolated 03.1–06.2: PASS

## 7. Technical debt

- TD-10: PARTIALLY_RESOLVED → PARTIALLY_RESOLVED — 08: run_module08_verification.ps1/.bat written, NOT_TESTED
- TD-17: OPEN → OPEN — 08: benchmark on llvmpipe only
- TD-22: PARTIALLY_RESOLVED → PARTIALLY_RESOLVED — Module 08 visual validator classifies seams vs the 06.2 envelope; rig unchanged
- TD-28: OPEN → RESOLVED_PENDING_ACCEPTANCE — 08D ground-aware crossfade: transition matrix max 0.12 px, holdout 0.52 px (linear: 41.2 px); visual review of the correction pending
- TD-29: OPEN → RESOLVED_PENDING_ACCEPTANCE — kick_probe_v2 (same keys/contract): penetration 0.126 px, support lock error 3.0 px, world slide 0.753 px, LIMIT_REACHED samples 0
- TD-30: OPEN → OPEN — Module 08 added the registry browser panel; curve editor / box select / event + pose rename UI still missing
- TD-31: None → OPEN — gate reasons listed per clip
- TD-32: None → OPEN — reported, not hidden
- TD-33: None → OPEN — limitation documented
- TD-34: None → OPEN — regression_verify / regression_06_1_outputs exit 1 inside the worktree: mesh_definition*.json store ABSOLUTE texture paths (/tmp/htfc_m08_regression/... vs /home/claude/huyen_thoai_fc/...), mesh_coverage_report*.json lose the 'rigid_sweep_module04' block and character_assembly python_definition_repo
