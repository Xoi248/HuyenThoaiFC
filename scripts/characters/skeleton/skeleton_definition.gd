class_name SkeletonDefinition
extends RefCounted
## Static skeleton data (Module 04), loaded from skeleton_definition.json. Shared read-only by all instances.

const REQUIRED_KEYS := [
	"schema_version", "skeleton_id", "body_base_id", "character_definition_path", "character_definition_hash",
	"source_image_size", "character_origin", "coordinate_system", "bone_axis_convention", "rest_pose_id", "bones",
	"anatomical_landmarks", "attachments", "joint_limits", "confidence_summary", "technical_debt",
]
const REQUIRED_BONE_KEYS := [
	"id", "parent_id", "role", "start_landmark_id", "end_landmark_id", "character_start", "character_end",
	"local_position", "local_rotation_rad", "local_scale", "rest_transform", "global_rest_transform", "length",
	"is_deform_bone", "related_parts",
]
const MIN_BONE_LENGTH := 1.0

var path: String = ""
var data: Dictionary = {}
var errors: PackedStringArray = []
var origin: Vector2 = Vector2.ZERO
var bones: Array = []            # bone dictionaries in parent-before-child order
var bone_by_id: Dictionary = {}
var landmarks: Dictionary = {}
var attachments: Array = []
var limits: Dictionary = {}

static var _cache: Dictionary = {}


static func load_cached(definition_path: String) -> SkeletonDefinition:
	if _cache.has(definition_path):
		return _cache[definition_path]
	var d := SkeletonDefinition.load_from_file(definition_path)
	if d.is_valid():
		_cache[definition_path] = d
	return d


static func clear_cache() -> void:
	_cache.clear()


static func load_from_file(definition_path: String) -> SkeletonDefinition:
	var d := SkeletonDefinition.new()
	d.path = definition_path
	if not FileAccess.file_exists(definition_path):
		d.errors.append("skeleton definition not found: %s" % definition_path)
		return d
	var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(definition_path))
	if typeof(parsed) != TYPE_DICTIONARY:
		d.errors.append("skeleton definition is not a JSON object")
		return d
	d.data = parsed
	d.validate()
	return d


static func xf(v: Variant) -> Transform2D:
	var t: Dictionary = v
	return Transform2D(CharacterDefinition.vec2(t["x"]), CharacterDefinition.vec2(t["y"]), CharacterDefinition.vec2(t["origin"]))


static func _finite_xf(t: Transform2D) -> bool:
	return t.x.is_finite() and t.y.is_finite() and t.origin.is_finite()


func is_valid() -> bool:
	return errors.is_empty()


func get_bone(bone_id: String) -> Dictionary:
	return bone_by_id.get(bone_id, {})


func validate() -> void:
	errors.clear()
	bones.clear()
	bone_by_id.clear()
	for k: String in REQUIRED_KEYS:
		if not data.has(k):
			errors.append("missing key '%s'" % k)
	if not errors.is_empty():
		return
	origin = CharacterDefinition.vec2(data["character_origin"])
	landmarks = data["anatomical_landmarks"]
	attachments = data["attachments"]
	limits = (data["joint_limits"] as Dictionary).get("bones", {})
	var raw: Array = data["bones"]
	for b: Dictionary in raw:
		for k: String in REQUIRED_BONE_KEYS:
			if not b.has(k):
				errors.append("bone %s: missing '%s'" % [b.get("id", "?"), k])
		var bid := String(b.get("id", ""))
		if bid == "":
			errors.append("bone without id")
			continue
		if bone_by_id.has(bid):
			errors.append("duplicate bone id '%s'" % bid)
			continue
		bone_by_id[bid] = b
		var length := float(b.get("length", 0.0))
		if not is_finite(length) or length < MIN_BONE_LENGTH:
			errors.append("bone %s: invalid length %s" % [bid, length])
		if not _finite_xf(xf(b["rest_transform"])) or not _finite_xf(xf(b["global_rest_transform"])):
			errors.append("bone %s: NaN/inf in transform" % bid)
		var sc := CharacterDefinition.vec2(b["local_scale"])
		if not sc.is_equal_approx(Vector2.ONE):
			errors.append("bone %s: rest scale must be (1,1), got %s" % [bid, sc])
	if not errors.is_empty():
		return
	var roots := 0
	for b: Dictionary in raw:
		var p: Variant = b["parent_id"]
		if p == null:
			roots += 1
		elif not bone_by_id.has(String(p)):
			errors.append("bone %s: missing parent '%s'" % [b["id"], p])
	if roots != 1:
		errors.append("expected exactly one root bone, found %d" % roots)
	# cycle check + parent-before-child order
	for b: Dictionary in raw:
		var seen := {}
		var cur: Variant = b["id"]
		while cur != null:
			if seen.has(cur):
				errors.append("circular hierarchy at bone '%s'" % b["id"])
				break
			seen[cur] = true
			cur = (bone_by_id[String(cur)] as Dictionary)["parent_id"] if bone_by_id.has(String(cur)) else null
	if not errors.is_empty():
		return
	var placed := {}
	var guard := 0
	while bones.size() < raw.size() and guard < 64:
		guard += 1
		for b: Dictionary in raw:
			var bid := String(b["id"])
			if placed.has(bid):
				continue
			var p: Variant = b["parent_id"]
			if p == null or placed.has(String(p)):
				bones.append(b)
				placed[bid] = true
