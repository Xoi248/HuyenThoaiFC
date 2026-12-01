# Animation Data Schema (Module 07)

Canonical source of truth for every animation is a **JSON clip** (`huyen_thoai_fc.animation_clip`, schema_version 1).
Godot `Animation` resources (`assets/animations/runtime/*.tres`) are *generated* from it and never edited by hand.

Implementations (must stay in sync – parity is tested by P03/P04 and E39/E41):
- Python canonical core: `tools/animation_authoring/anim_core.py`
- Godot runtime: `scripts/animation/anim_clip.gd`, `anim_validator.gd`, `anim_rig.gd`

## 1. Clip file

```json
{
 "schema": "huyen_thoai_fc.animation_clip",
 "schema_version": 1,
 "animation_id": "run_cycle_probe",
 "display_name": "run cycle probe",
 "category": "locomotion",
 "rig_family_id": "base_body_v2",
 "rig_signature": "bbd30776…",
 "duration_seconds": 0.8,
 "authoring_fps": 30,
 "loop_mode": "loop",
 "root_motion_mode": "in_place",
 "quality_status": "DRAFT",
 "tracks": {
  "thigh_near": {"rotation_delta_degrees": [{"time_seconds": 0.0, "value": -25.0, "interpolation": "smooth"}, …]},
  "root":       {"position_delta_px":      [{"time_seconds": 0.0, "value": [0.0, -6.0]}, …]}
 },
 "events": [{"event_id": "foot_contact_near", "time_seconds": 0.4, "bone_id": "foot_near", "payload": {}}],
 "metadata": {"source": "spec", "ground_bake": {…}, "ik_bakes": […]}
}
```

| Field | Rule |
|---|---|
| `schema`, `schema_version` | must be `huyen_thoai_fc.animation_clip` / `1` (`E_SCHEMA`, `E_SCHEMA_VERSION`) |
| `rig_family_id` | `base_body_v2` (= character_id of `character_definition_v4.json`) else `E_RIG_FAMILY` |
| `rig_signature` | sha256 of the accepted skeleton (`id:parent:rot(.9f):x(.6f),y(.6f)` joined by `|`). Mismatch → `E_RIG_SIGNATURE` |
| `duration_seconds` | > 0 (`E_DURATION`) |
| `authoring_fps` | 24 / 30 / 60 (`E_FPS`) – authoring grid only; runtime evaluation is continuous |
| `loop_mode` | `once` / `loop` (`E_LOOP_MODE`) |
| `root_motion_mode` | `in_place` only (`E_ROOT_MODE`): root offset is visual, the character node (gameplay / depth-sort position) never moves |
| `quality_status` | `DRAFT` / `NEEDS_REVIEW` / `VALIDATED` / `APPROVED`. `APPROVED` requires `metadata.approval_record` (`E_APPROVED_WITHOUT_RECORD`). Tools never set APPROVED |
| unknown top-level fields | kept, `W_UNKNOWN_FIELD` |

### Tracks
- Key = bone id (22 bones of the accepted rig). Unknown bone → `E_UNKNOWN_BONE`.
- `rotation_delta_degrees`: **raw rotation delta relative to the rest pose**, same unit/sign as `skeleton_definition.joint_limits`
  (Bone2D.rotation = rest_rotation + deg_to_rad(delta)). Anatomical value = raw × `anatomical_motion_sign`.
  Never wrapped: 170 → −170 interpolates through 0 (deliberate); a jump > 180° between keys gives `W_LONG_ROTATION`.
- `position_delta_px`: **root only**, `[x, y]` within the rig profile policy x ∈ [−40, 40], y ∈ [−140, 80]
  (`E_TRANSLATION_NOT_ALLOWED`, `E_TRANSLATION_RANGE`).
- `scale`: not allowed (`E_SCALE_NOT_ALLOWED`). Any other track type → `E_TRACK_TYPE`.
- Keys: `time_seconds` finite, ≥ 0 (`E_NEG_TIME`), ≤ duration (`E_TIME_OUT_OF_RANGE`), unique per track (`E_DUPLICATE_KEY`, 1e‑6 s),
  values finite (`E_NONFINITE`, also strings like `"nan"`), `interpolation` ∈ step / linear / smooth (`E_BAD_INTERP`).

### Evaluation (identical in Python and Godot)
- Segment interpolation comes from the **left** key. `u = clamp((t − t0)/(t1 − t0), 0, 1)`.
  step: v0; linear: lerp; smooth: `u²(3 − 2u)` (zero tangents, never overshoots).
- Before the first / after the last key the value is held. A bone without track = rest (delta 0).
- Loop clips are evaluated at `t mod duration`; first and last keys must match (`E_LOOP_DISCONTINUITY`), root offset must return (`E_ROOT_DRIFT`),
  seam velocity mismatch → `W_LOOP_VELOCITY`.

### Joint limits → classification
`soft_deg` = PRODUCTION, `stress_deg` = STRESS (→ `W_LIMIT_STRESS`, clip status NEEDS_REVIEW), beyond = INVALID (`E_LIMIT_INVALID`).
The validator **never clamps** data. Only the IK solver clamps (opt-in, reported).

### Events
`event_id` (required), `time_seconds` ∈ [0, duration] (`E_EVENT_TIME`), optional `bone_id` (must exist, `E_EVENT_BONE`), `payload` (dict, `E_EVENT_PAYLOAD`).
Duplicate id+time → `E_EVENT_DUPLICATE`. Loop clips: an event exactly at `duration` is rejected (`E_EVENT_LOOP_END`) – use 0.0.

### Status
Errors → `REJECTED`; warnings only → `NEEDS_REVIEW`; clean → `VALIDATED`. Runtime validation (Godot) adds
`E_PRODUCTION_GEOMETRY` (inverted / degenerate triangles on the accepted skinning at PRODUCTION samples) and
`W_GROUND_PENETRATION` / `W_SAMPLE_STRESS` (continuous sampling: frames + key boundaries + subframes).

## 2. Canonical serialization
`anim_core.dumps` / `AnimClip.to_json`: fixed top-level field order, sorted bone keys, keys sorted by time, ints for
`schema_version`/`authoring_fps`, 1‑space indent, trailing newline. `save → load → save` is byte-identical (E04, P05).

## 3. Pose file (`huyen_thoai_fc.animation_pose`)
`pose_id`, `rig_family_id`, `rig_signature`, `partial` (bool), `rotation_delta_degrees {bone: deg}`, `position_delta_px {"root": [x, y]}`, `description`.
Stored in `assets/animations/poses/`. Loading rejects rig mismatch and INVALID values.

## 4. Spec file (AI authoring input, `tools/animation_authoring/anim_core.from_spec`)
`animation_id`, `duration_seconds`, `loop`, `units` (`raw` | `anatomical`), `interpolation`, and any of:
`keys` [{time_seconds, pose | pose_ref, interpolation, ground}], `cycles` [{bone, center, amplitude, phase_deg, harmonics}],
`ik` [{chain, time_seconds, target | target_from_pose, bend, end_orientation}], `ground_bake` {stance, level, lock_x, ik_lock, flight_lift},
`events`, `metadata`. Output is always a canonical clip with `quality_status: DRAFT`.

## 5. Rig profile
`assets/animations/rig/base_body_v2_rig_profile.json` (generated by `anim_core.py profile` from the accepted skeleton, never edited):
signature, bone list / parents / rest, limits, translation policy, ground contact points, contact (4 px) and penetration (2 px) tolerances.
