class_name BonePoseController
extends RefCounted
## Pose API. Every call SETS a delta relative to the rest pose (never accumulates):
## set_bone_rotation_delta("head", 0.2) called 100 times gives the same pose as calling it once.
## local = Transform2D(rest_rotation + rotation_delta, rest_scale, rest_skew, rest_origin + position_delta)

var registry: BoneRegistry = null
var definition: SkeletonDefinition = null
var _deltas: Dictionary = {}     # id -> {"rotation": float, "position": Vector2}


func _init(reg: BoneRegistry = null, def: SkeletonDefinition = null) -> void:
	registry = reg
	definition = def


func _apply(bone_id: String) -> void:
	var e := registry.get_entry(bone_id)
	if e == null:
		return
	var d: Dictionary = _deltas.get(bone_id, {"rotation": 0.0, "position": Vector2.ZERO})
	var r := e.rest_local
	e.bone.transform = Transform2D(r.get_rotation() + float(d["rotation"]), r.get_scale(), r.get_skew(), r.origin + (d["position"] as Vector2))


func _delta(bone_id: String) -> Dictionary:
	if not _deltas.has(bone_id):
		_deltas[bone_id] = {"rotation": 0.0, "position": Vector2.ZERO}
	return _deltas[bone_id]


func get_bone(bone_id: String) -> Bone2D:
	return registry.get_bone(bone_id)


func get_bone_local_pose(bone_id: String) -> Transform2D:
	var b := registry.get_bone(bone_id)
	return b.transform if b != null else Transform2D.IDENTITY


func get_bone_global_pose(bone_id: String) -> Transform2D:
	## character space (Skeleton2D space)
	return registry.character_transform(bone_id)


func get_rotation_delta(bone_id: String) -> float:
	return float((_deltas.get(bone_id, {"rotation": 0.0}) as Dictionary)["rotation"])


func set_bone_rotation_delta(bone_id: String, radians: float, clamp_soft: bool = false) -> void:
	if not registry.has_bone(bone_id):
		push_error("[BonePoseController] unknown bone '%s'" % bone_id)
		return
	if clamp_soft:
		radians = clamp_to_soft_limits(bone_id, radians)
	_delta(bone_id)["rotation"] = radians
	_apply(bone_id)


func set_bone_position_delta(bone_id: String, offset: Vector2) -> void:
	if not registry.has_bone(bone_id):
		push_error("[BonePoseController] unknown bone '%s'" % bone_id)
		return
	_delta(bone_id)["position"] = offset
	_apply(bone_id)


func set_bone_pose(bone_id: String, pose: Dictionary) -> void:
	## pose = {"rotation": rad (delta), "position": Vector2 (delta)}
	if not registry.has_bone(bone_id):
		push_error("[BonePoseController] unknown bone '%s'" % bone_id)
		return
	var d := _delta(bone_id)
	d["rotation"] = float(pose.get("rotation", 0.0))
	d["position"] = pose.get("position", Vector2.ZERO)
	_apply(bone_id)


func reset_bone_pose(bone_id: String) -> void:
	_deltas.erase(bone_id)
	_apply(bone_id)


func reset_all_bones() -> void:
	_deltas.clear()
	for id: String in registry.order:
		_apply(id)


func capture_pose() -> Dictionary:
	var out := {}
	for id: String in _deltas.keys():
		var d: Dictionary = _deltas[id]
		out[id] = {"rotation": float(d["rotation"]), "position": d["position"]}
	return out


func apply_pose(pose_data: Dictionary, reset_others: bool = true) -> void:
	if reset_others:
		_deltas.clear()
	for id: String in pose_data.keys():
		if registry.has_bone(id):
			var p: Dictionary = pose_data[id]
			_deltas[id] = {"rotation": float(p.get("rotation", 0.0)), "position": p.get("position", Vector2.ZERO)}
	for id: String in registry.order:
		_apply(id)


func get_joint_world_position(joint_id: String) -> Vector2:
	## Global (scene) position of an anatomical landmark, following the current pose.
	var lm: Dictionary = definition.landmarks.get(joint_id, {})
	if lm.is_empty() or lm.get("attached_bone") == null:
		push_error("[BonePoseController] unknown joint '%s'" % joint_id)
		return Vector2.ZERO
	var b := registry.get_bone(String(lm["attached_bone"]))
	return b.get_global_transform() * CharacterDefinition.vec2(lm["bone_local"])


func get_joint_character_position(joint_id: String) -> Vector2:
	var lm: Dictionary = definition.landmarks.get(joint_id, {})
	if lm.is_empty() or lm.get("attached_bone") == null:
		return Vector2.ZERO
	return registry.character_transform(String(lm["attached_bone"])) * CharacterDefinition.vec2(lm["bone_local"])


func clamp_to_soft_limits(bone_id: String, radians: float) -> float:
	var lim: Dictionary = definition.limits.get(bone_id, {})
	if not lim.has("soft_deg"):
		return radians
	var r: Array = lim["soft_deg"]
	return clampf(radians, deg_to_rad(float(r[0])), deg_to_rad(float(r[1])))


func anatomical_sign(bone_id: String) -> int:
	## +1/-1: sign of the rotation delta that produces this bone's positive anatomical motion (flexion, lift...)
	var lim: Dictionary = definition.limits.get(bone_id, {})
	return int(lim.get("anatomical_motion_sign", 1))
