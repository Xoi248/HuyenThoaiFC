# Module 04 — Auto Skeleton Generator

Input (read-only): `assets/characters/base/source/base_idle_34.png`, Module 01 ownership map
(`debug/ownership_map_ids.png`), `metadata/character_definition.json` (Module 03, unchanged, its sha256 is stored in
`skeleton_definition.json`). Textures V2 are never modified.

## Pipeline
| Step | File | Output |
|---|---|---|
| Measure visible landmarks (shirt hem, shorts hems, crotch, sleeve cuffs, skin bands, sock tops, boot collars/soles, limb cross-sections, width profiles, centreline turning) | `landmark_detector.py`, `anatomical_analyzer.py` | 35 landmarks |
| Hidden joints (hips in shorts, shoulders in sleeves, ankles/ball of foot in boots) = ratios between measured landmarks | `anatomical_config.json` | marked `inferred`, confidence 0.5–0.6 |
| Bone geometry: +X start→end, `global = T(start)·R(atan2)`, `local = parent_global⁻¹ · global` | `transform_calculator.py`, `skeleton_definition_generator.py` | `skeleton_definition.json` |
| Data checks | `skeleton_validator.py` | PY-S01…S11 |
| Previews on the source image | `preview_generator.py` | `debug/auto_skeleton/*.png` |
| Rigid coverage sweep (anatomical vs test pivot) | `coverage_analysis.py` | `debug/auto_skeleton/joint_coverage_analysis.json` |
| Godot S23 / GIF / overlap comparisons | `validate_skeleton_render.py`, `pack_pose_probes.py`, `../character_assembly/validate_overlap.py` | `tests/auto_skeleton/results/` |
| Report | `build_skeleton_report.py` | `metadata/skeleton_validation_report.json` |

Module 02.1 test pivots stay in `character_definition.joint_hints` and are only **compared**
(`test_pivot_comparison`, `anatomical_vs_test_pivots.png`). They are never an input.

## Godot
- `scripts/characters/skeleton/`: `skeleton_definition.gd` (load/validate: duplicates, missing parent, cycles, NaN/inf,
  length, scale), `skeleton_generator.gd` (real `Skeleton2D` + 22 `Bone2D`; autocalculate OFF before entering the tree,
  `bone_angle = 0`, explicit `length`, `rest` = local rest), `bone_registry.gd` (id → Bone2D; indices are runtime-only),
  `bone_pose_controller.gd` (deltas relative to rest, idempotent), `rigid_attachment_controller.gd`
  (`bind = bone_rest⁻¹ · sprite_rest`, Sprite2D re-parented under its bone, one mechanism only), `rigged_character.gd`
  (`RiggedCharacter extends CharacterAssembler`), `skeleton_debug_renderer.gd`, `skeleton_pose_probes.gd`,
  `skeleton_preview.gd`, `skeleton_multi_instance_test.gd`.
- Scenes: `scenes/characters/RiggedBaseCharacter.tscn`, `AutoSkeletonPreview.tscn`, `SkeletonMultiInstanceTest.tscn`.

Hierarchy: `root > pelvis > spine > chest > {neck > head, shoulder_near > upper_arm_near > forearm_near > hand_near,
shoulder_far > … > hand_far}`, `pelvis > thigh_X > shin_X > foot_X > toe_X` (X = near/far).
`root` = Character Origin (ground) → pelvis centre (placement control). `shoulder_*` = clavicle/shoulder-control bones
from the sternal notch (`clavicle_root`) to the shoulder joint.

Rotation sign: Godot 2D (+Y down) → positive = clockwise on screen. The sign of each bone's anatomical motion
(elbow/knee flexion, thigh lift, dorsiflexion…) is measured on the rest geometry and stored in `joint_limits.json`
(`anatomical_motion_sign`); `BonePoseController.anatomical_sign()` exposes it. Soft limits = optional preview clamp,
never applied automatically.

## Run
```bash
./run_module04_verification.sh                        # macOS/Linux (GODOT_PATH=... optional)
run_module04_verification.bat                         # Windows (not executed yet, TD-10)
# individual steps
python3 tools/character_factory/auto_skeleton/main.py --base assets/characters/base
godot --headless --path . --import
godot --headless --path . -s res://tests/auto_skeleton/run_skeleton_tests.gd
godot --path . --rendering-driver opengl3 -s res://tests/auto_skeleton/render_validation.gd
godot --path . --rendering-driver opengl3 -s res://tests/auto_skeleton/pose_probe.gd
godot --path . --rendering-driver opengl3 -s res://tests/character_assembly/overlap_test.gd -- --rigged
# preview
godot --path . res://scenes/characters/AutoSkeletonPreview.tscn
godot --path . res://scenes/characters/SkeletonMultiInstanceTest.tscn
```

## Known limits (see metadata/technical_debt.json)
Rigid textures do not bend (TD-14); near-hip rigid coverage gap (TD-12); inferred hidden joints (TD-13);
Windows runner not executed (TD-10).
