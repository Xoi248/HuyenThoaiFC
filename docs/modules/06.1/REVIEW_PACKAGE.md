# Module 06.1 — Deformation Refinement, Corrective Skinning & Optimization (review package)

Project: Huyền Thoại FC – Auto Character Factory (Python + Godot 4.7.2, gl_compatibility / opengl3).
This zip keeps the project's relative folder structure (`huyen_thoai_fc/...`) so code, dependencies and results can be traced and re-run.

## Where to look first

| What | File |
|---|---|
| Final report (Vietnamese, sections A–H) | `tests/deformation_refine/results/module06_1_report.md` |
| Acceptance A01–A24 + 80 % gap target table | `tests/deformation_refine/results/acceptance_report.json` |
| 18 review images | `review/module06_1/images/*.png` |
| 14 GIFs (Module 06 left, 06.1 right) | `review/module06_1/gifs/*.gif`, validation `tests/deformation_refine/results/gif_validation.json` |
| Technical debt (with history) | `assets/characters/base/metadata/technical_debt.json`, diff `tests/deformation_refine/results/technical_debt_update.json` |
| SHA256 of every file in the zip | `review/module06_1/SHA256SUMS.txt` |

## New definitions (assets/characters/base/metadata/)

- `mesh_definition_v1_2.json` – crease-aware mesh (inner elbow/knee padding 3 px, extra joint rows), TD referenced not embedded (`technical_debt_ref`, `geometry_hashes`). Candidates `mesh_definition_v1_2_p1/p2/p3.json` + their reports kept as evidence (p1 rejected: cuts alpha pixels).
- `skin_weights_definition_v2.json` – production weights 06.1 (config `tools/character_factory/auto_weights/weight_config_v2.json`), `weights_python_validation_v2.json`.
- `skin_weights_definition_v1_2_method_v1.json` – Module 06 method on mesh v1.2 (comparison variant).
- `skin_weights_definition_v2_ablB.json` – ablation B (stronger contact, rejected).
- `corrective_shapes_definition_v1.json` – angle-blend corrective, **EXPERIMENTAL, rejected for production** (off by default; only used when `MeshCharacter.corrective_path` is set).
- `deformation_constraints.json`; profile `tools/character_factory/deformation_refine/deformation_profile.json`.
- Input manifest: `tests/deformation_refine/results/input_manifest.json` (+ `input_manifest_verify.json`); output hashes: `SHA256SUMS.txt`.

Accepted data NOT modified: source image, Module 01/02/02.1 textures, mesh v1/v1_1, skin_weights_definition_v1, skeleton, landmarks, character_definition_v3 (A01, A14).

## Source code

- `tools/character_factory/deformation_refine/` – all 06.1 tools: `input_manifest.py`, `jobs_06_1.py`, `deformation_audit.py`, `audit_outputs.py`,
  `mesh_v1_2.py`, `select_padding.py`, `compare_variants.py` (Godot render + audit + render cache), `corrective.py`, `rest_check.py`, `holdout_eval.py`,
  `motions_06_1.py`, `gifs_06_1.py`, `images_06_1.py`, `post_metrics.py`, `regression_06_1.py`, `td_update.py`, `build_module06_1_report.py`, `build_report_md.py`, `package_review.py`.
- Modified earlier-module code (backward compatible, old configs give byte-identical results – checked by the regression):
  `auto_mesh/alpha_analyzer.py` (per-pixel padding map), `auto_mesh/main.py` (`--td-reference`), `auto_weights/main.py` (generic mesh, cache, contact pairs, inversion refine),
  `auto_weights/pose_constraint_optimizer.py` (curvature, volume, contact terms), `auto_weights/anatomical_region_analyzer.py` (asymmetric falloff),
  `auto_weights/pose_library.py` (near-limit / stress sets), `auto_weights/seam_weight_coordinator.py` (per-pair rigid weight).
- Godot: `scripts/characters/mesh/corrective_deformer.gd` (new), `mesh_character.gd` (corrective hook), `skin_weights_definition.gd` (validation cache),
  `mesh_renderer_builder.gd`; tests `tests/deformation_refine/{refine_render.gd, run_refine_tests.gd, benchmark_06_1.gd}`, `tests/auto_mesh/mesh_test_config.gd` (v1_2 sets),
  scene `scenes/characters/MeshBaseCharacterWeighted_v2.tscn`.

## Re-running

```
./run_module06_1_verification.sh                 # everything (~1.5–2 h on 2 cores, regression included)
./run_module06_1_verification.sh --joint=elbow_far
./run_module06_1_verification.sh --production | --holdout | --benchmark | --regression | --review
./run_module06_1_verification.sh --rebuild-cache | --no-cache
```
Windows: `run_module06_1_verification.ps1 -Mode ...` / `.bat` – written, **NOT_TESTED**.

## Not in the zip (regenerable)

- Raw intermediate renders: `tests/deformation_refine/results/{holdout_render, motion_render, padding_render, audit_render}` and the geo/full passes of `main_render`
  (~1.2 GB). Every value measured on them is in the shipped `*_audit/audit.json`, `holdout_validation.json`, `motion_metrics.json`, `padding_selection.json`;
  `_render_cache_keys.json` files are shipped so a re-render can be checked job by job. Rebuild: `--holdout`, `--review`, `--production`.
- Weight optimisation cache (`tests/deformation_refine/cache/`), regression backup, `.godot/`, `assets/characters/base/debug/` (earlier modules' debug output), engine binaries.

## Environment of this run

Linux, Godot 4.7.2.stable.official (opengl3 on Mesa llvmpipe under Xvfb), Python 3 + numpy/scipy/Pillow, 2 CPU cores.
Performance numbers are llvmpipe numbers: they rank variants on this machine only, never a mobile FPS.
