# Module 05 — Auto Mesh Generator (Hybrid Renderer)

7 deformable parts → `Polygon2D` (neck, torso, arm_near, arm_far, pelvis, leg_near, leg_far);
3 rigid parts stay `Sprite2D` on their bones (head → head, boot_near → foot_near, boot_far → foot_far).
Textures V2, source image, Character Origin, the 22 bones and their rest transforms are read-only (hash-checked).

## Pipeline (`python3 tools/character_factory/auto_mesh/main.py --base assets/characters/base`)
| Step | File |
|---|---|
| Alpha analysis (opaque / 240–254 / AA / specks / holes / original vs reconstruction masks) | `alpha_analyzer.py` |
| Contour of the padded domain (alpha>0 dilated `pad` px, hole-filled) → adaptive RDP (eps_joint near joints, eps_body elsewhere) → coverage refinement (every alpha>0 pixel centre ≥ 0.75 px inside) → densify to max edge → cluster decimation (only if coverage stays valid) | `contour_extractor.py` |
| Joint regions from the Module 04 ANATOMICAL landmarks: width across the bone, radius = k × width (hip width measured inside its own shorts tube) | `joint_region_analyzer.py` |
| Internal vertices: cross-section rows across the bone (elbow/knee: 5 rows) + adaptive hex fill (spacing_joint / spacing_body) | `interior_vertex_generator.py` |
| Conforming constrained Delaunay (scipy Delaunay + constraint segment recovery by midpoint insertion); pelvis inseam constraint from the crotch to the pelvis centre | `triangulation_engine.py`, `mesh_builder.py` |
| UV = texture-local vertex (pixels) | `uv_generator.py` |
| Python geometry validation M06–M17 | `mesh_validator.py` |
| Joint texture coverage (head–neck … ankles), deficit estimate + preview | `coverage_analyzer.py` |
| TEMPORARY smoke weights (single bone / two bone) + weight-free analytic bend test | `smoke_weights.py` |
| Texture-space previews | `mesh_preview_generator.py` |
| Godot render comparisons, GIF packing, report | `validate_mesh_render.py`, `pack_mesh_motion.py`, `build_mesh_report.py` |

Parameters per part: `mesh_config.json`. `triangle` (Shewchuk) was not used: its licence forbids commercial use.

## Godot
`scripts/characters/mesh/`: `mesh_definition.gd`, `mesh_registry.gd`, `mesh_renderer_builder.gd`
(`load_mesh_definition, validate_mesh_definition, build_polygon_renderer, replace_part_renderer, restore_rigid_renderer,
get_mesh_renderer, get_vertex_count, get_triangle_count, reset_mesh_to_rest, validate_renderer, set_mode`),
`mesh_character.gd` (`MeshCharacter extends RiggedCharacter`), `mesh_debug_renderer.gd`, `mesh_preview.gd`,
`mesh_multi_instance_test.gd`. Scenes: `MeshBaseCharacter.tscn`, `AutoMeshPreview.tscn`, `MeshMultiInstanceTest.tscn`.

```
VisualRoot
  Skeleton2D > Bone2D … (Head / BootNear / BootFar Sprite2D under head / foot bones)
  DeformableRenderRoot > NeckMesh TorsoMesh ArmNearMesh ArmFarMesh PelvisMesh LegNearMesh LegFarMesh
```
Polygon2D: `position = source_offset − origin`, `polygon` = texture-local vertices, `uv` = same (pixels),
`polygons` = explicit triangles, boundary first / internal last (`internal_vertex_count`), `skeleton` = path to the
instance's Skeleton2D, `add_bone(path relative to Skeleton2D, weights)`. Not parented to a bone → no double transform.
Modes: `rigid`, `mesh_rest` (static), `mesh_bound_single` (default, every vertex → rigid bone, TEMPORARY),
`mesh_smoke_two_bone` (arms/legs/torso two-bone smoke weights, TEMPORARY). Production weights = Module 06.

## Run
```bash
./run_module05_verification.sh          # Module 04 regression (+03.1) -> mesh -> Godot tests/renders -> report
run_module05_verification.bat           # Windows (not executed yet)
godot --path . res://scenes/characters/AutoMeshPreview.tscn
godot --path . res://scenes/characters/MeshMultiInstanceTest.tscn
```

## Module 05.1 — Targeted Joint Coverage Repair (hip_near, TD-12)
Versioned, nothing accepted is overwritten:
| | Module 05 (accepted, unchanged) | Module 05.1 |
|---|---|---|
| leg_near texture | `parts_completed_v2/leg_near.png` 177×324, offset (447,823) | `parts_completed_v3/leg_near_v3.png` 198×397, offset (447,750) |
| character definition | `character_definition.json` | `character_definition_v3.json` (only leg_near differs) |
| mesh set | `mesh_definition.json` (`base_body_v2_hybrid_mesh_v1`) | `mesh_definition_v1_1.json` (`…_v1_1`, only leg_near regenerated) |
| smoke weights | `mesh_smoke_test_weights.json` | `mesh_smoke_test_weights_v1_1.json` (+ `hip_coordinated`, TEMPORARY) |

- `hip_reconstruction.py` — procedural extension of the hidden thigh up to the anatomical hip (fitted thigh contours along
  knee→hip + a hip cap, flat skin colour = median of the hidden V2 cap, 4× AA edge, clipped to the pelvis interior eroded
  3 px). Pixels are only added where V2 alpha = 0 (+45 V2 alpha<58 transition px inside the old reconstruction mask).
  Writes the texture, masks (`reconstruction_masks_v3/`), `character_definition_v3.json`, `leg_near_v3_provenance.json`.
- `main.py --character-definition character_definition_v3.json --only leg_near --config-override mesh_config_v1_1.json --suffix _v1_1`
  regenerates leg_near only (4 hip rows) and copies the other 6 meshes verbatim.
- `hip_coordinated_weights.py` — TEMPORARY group-B weights: one continuous field shared by pelvis and leg_near.
- Godot: `-- --mesh-set=v1_1` selects v1.1 in run_mesh_tests / render_validation / deformation_smoke_test / overlap_test
  (`tests/auto_mesh/mesh_test_config.gd`); `hip_deformation_probe.gd` renders the hip probes, combined poses and GIF frames.
- Python measures only: `module05_1_texture_checks.py` (C01–C06, C10), `analyze_hip_probes.py` (C08/C09),
  `module05_1_previews.py`, `pack_hip_motion.py`, `build_module05_1_report.py`.

```bash
./run_module05_1_verification.sh        # Linux/macOS  -> metadata/module05_1_validation_report.json
run_module05_1_verification.bat         # Windows (not executed here)
godot --path . res://scenes/characters/MeshBaseCharacter_v1_1.tscn
```
