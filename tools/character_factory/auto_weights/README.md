# Module 06 — Auto Weight Painting & Deformation Optimization

Production skinning weights for the hybrid chibi character (7 Polygon2D meshes + 3 rigid Sprite2D), generated
fully automatically from the accepted Module 05.1 baseline. Nobody paints weights or edits vertices/bones by hand.

| Input (read-only, accepted) | Output (new, versioned) |
|---|---|
| `character_definition_v3.json`, `skeleton_definition.json` (22 Bone2D), `anatomical_landmarks.json` | `metadata/skin_weights_definition_v1.json` (production, `base_body_v2_hybrid_mesh_v1_1_skin_v1`) |
| `mesh_definition_v1_1.json` (1228 V / 1971 T), `leg_near_v3.png` | `metadata/skin_weights_initial_v1.json` (initial field, comparison only) |
| `mesh_smoke_test_weights_v1_1.json` (comparison only) | `metadata/weights_python_validation.json`, `metadata/module06_validation_report.json` |

## Pipeline (`main.py`)

1. **`bone_candidate_resolver.py`** builds candidate bones from each part's anatomical joint tree (`weight_config.json → parts`).
   It also enforces near/far isolation: `arm_near` never gets `*_far`, `leg_near` never gets `*_far`, and so on.
   The pelvis is the documented exception: it gets both thighs, gated by the inseam.
2. **`anatomical_region_analyzer.py`** turns each joint into a cut line through the real landmark.
   - The cut runs along the bisector of the parent and child bone directions, or the child direction for hips and shoulders.
   - Joint widths come from the joint rows measured in Module 05/05.1.
   - Hips get the crotch-side lateral falloff.
3. **`pelvis_weight_solver.py`** adds the inseam gate from the Module 05 seam polyline.
   - `thigh_near` acts only on the near shorts leg and `thigh_far` only on the far one.
   - The gate is sharp below the seam top and widens above it (one-piece waist).
4. **`initial_weight_generator.py`** composes the tree. A child gets `share·t`, and the parent keeps `share·(1−Σt)`.
   - Local bones are limited by radius and cap; for example, `upper_arm_*` may influence the torso only around the shoulder stub, by ≤ 0.35.
   - The allowed set per vertex comes from the field widened ×1.6, with at most 4 influences.
   - Anchors are vertices with a single allowed bone; they are fixed at 100 %.
5. **`weight_constraint_solver.py`** runs constrained Laplacian smoothing.
   - Only free vertices and allowed bones are touched, and only along mesh edges, so nothing crosses the pelvis inseam boundary.
   - Weights are normalised after every iteration.
6. **`pose_constraint_optimizer.py`** runs L-BFGS on per-vertex softmax logits, with an analytic gradient checked against finite differences.
   - Training poses: joint sweeps, seeded random combinations and a coupled-joint grid.
   - Objective terms: inversion/collapse, area band, edge stretch/compression, seam mismatch between connected meshes (`seam_weight_coordinator.py`), smoothness, prior to the anatomical field, and local-bone caps.
7. **Prune, normalise and export as exact unorm16** (`weight_exporter.py`).
   - Godot's Polygon2D weight path (verified against renders): keep up to 4 weights sorted, normalise them in float32, then convert to uint16 by truncation.
   - Plain float weights lose 1/65535 on some vertices. The first export changed the rest render by 4841 px (max 4/255); a single vertex later changed it by 74 px.
   - The exporter now uses integer counts k/65535 with Σk = 65535. For each vertex it picks float32 encodings whose *simulated* Godot conversion yields exactly k.
   - Result: the rest render is pixel-identical.
8. **Validation (`weight_validator.py`)** on sets that are disjoint from training:
   - the 26 named production poses,
   - 120 seeded holdout poses,
   - 10 continuous motions × 96 frames.

   All four weight sets are compared: Module 05 single-bone, 05.1 temporary, 06 initial and 06 optimised.

`kinematics.py` mirrors the Godot FK and Polygon2D LBS exactly. W21 checks it against Godot: the maximum vertex difference is about 1e-3 px.

## Godot runtime
- Mode `mesh_bound_production` in `MeshRendererBuilder` needs `MeshCharacter.skin_weights_path`.
  - `SkinWeightsDefinition` (`scripts/characters/mesh/skin_weights_definition.gd`) is cached read-only and shared between instances.
  - Before binding it validates schema, mesh set id, file sha256 of the mesh/skeleton definitions, vertex counts, array lengths, finite and normalised weights, influence count ≤ 4, candidate bones and skeleton bones.
- The old modes (`rigid`, `mesh_rest`, `mesh_bound_single`, `mesh_smoke_two_bone`, `mesh_smoke_hip_coordinated`) are unchanged.
- Scene: `scenes/characters/MeshBaseCharacterWeighted.tscn`.

## Tests / renders
- `tests/auto_weights/run_weight_tests.gd`: W00–W09, W20, the W21 dump, W26 and W28 (headless).
- `weighted_render.gd`: all Godot renders listed in `render_jobs.json`, written by `render_jobs.py`.
- `benchmark.gd`: rigid / single / temporary / production at 1, 11 and 22 instances, static and motion.
- `analyze_weighted_renders.py`: seam gaps, visible reconstruction / TD-21, GPU vs CPU silhouette, W21.
- `module06_previews.py`: review images and the 7 GIFs.
- `regression_check.py`: W29.
- `build_module06_report.py`: builds the report.

```bash
./run_module06_verification.sh                 # full (≈1 h on llvmpipe incl. Module 04/05/05.1 regression)
SKIP_REGRESSION=1 ./run_module06_verification.sh
run_module06_verification.bat                  # Windows (not executed here)
```
