class_name SkeletonGenerator
extends RefCounted
## Builds a real Skeleton2D / Bone2D hierarchy from SkeletonDefinition (no editor work).
## Convention: Bone2D local +X points start->end; Node2D rotation carries the direction; bone_angle = 0,
## length explicit, autocalculate OFF -> nothing is rotated twice. Bone2D.rest = local rest transform.

const SKELETON_NAME := "Skeleton2D"
const POS_TOL := 0.01        # px, float32 over ~1200 px coordinates
const ROT_TOL := 0.0001      # rad

var definition: SkeletonDefinition = null
var registry: BoneRegistry = BoneRegistry.new()
var skeleton: Skeleton2D = null
var last_errors: PackedStringArray = []


func load_skeleton_definition(definition_path: String) -> bool:
	definition = SkeletonDefinition.load_cached(definition_path)
	last_errors = definition.errors.duplicate()
	for e: String in last_errors:
		push_error("[SkeletonGenerator] %s" % e)
	return definition.is_valid()


func validate_skeleton_definition() -> bool:
	if definition == null:
		last_errors = PackedStringArray(["no skeleton definition loaded"])
		return false
	definition.validate()
	last_errors = definition.errors.duplicate()
	return definition.is_valid()


func build_skeleton(parent: Node2D) -> Skeleton2D:
	## Creates Skeleton2D (identity transform) under parent and every Bone2D with its rest transform.
	if definition == null or not definition.is_valid():
		push_error("[SkeletonGenerator] build_skeleton(): invalid definition")
		return null
	clear_skeleton()
	skeleton = Skeleton2D.new()
	skeleton.name = SKELETON_NAME
	skeleton.z_index = 0
	skeleton.z_as_relative = true
	parent.add_child(skeleton)
	var nodes := {}
	for b: Dictionary in definition.bones:      # parent-before-child order
		var bone := create_bone(b)
		var pid: Variant = b["parent_id"]
		var host: Node = skeleton if pid == null else nodes[String(pid)]
		host.add_child(bone)
		nodes[String(b["id"])] = bone
	for b: Dictionary in definition.bones:
		configure_bone_rest(nodes[String(b["id"])], b)
	create_bone_registry(nodes)
	return skeleton


func create_bone(b: Dictionary) -> Bone2D:
	var bone := Bone2D.new()
	bone.name = String(b["id"])
	bone.set_meta("bone_id", String(b["id"]))
	# must be OFF before entering the tree: Bone2D auto-calculates on READY (before its children exist)
	bone.set_autocalculate_length_and_angle(false)
	bone.set_length(float(b["length"]))
	bone.set_bone_angle(0.0)
	bone.rest = SkeletonDefinition.xf(b["rest_transform"])
	bone.transform = bone.rest
	bone.z_index = 0
	bone.z_as_relative = true
	return bone


func configure_bone_rest(bone: Bone2D, b: Dictionary) -> void:
	var rest := SkeletonDefinition.xf(b["rest_transform"])
	bone.set_autocalculate_length_and_angle(false)
	bone.set_length(float(b["length"]))
	bone.set_bone_angle(0.0)
	bone.rest = rest
	bone.transform = rest


func create_bone_registry(nodes: Dictionary) -> void:
	registry.clear()
	registry.skeleton = skeleton
	for b: Dictionary in definition.bones:
		var e := BoneRegistry.Entry.new()
		e.id = String(b["id"])
		e.parent_id = "" if b["parent_id"] == null else String(b["parent_id"])
		e.bone = nodes[e.id]
		e.rest_local = SkeletonDefinition.xf(b["rest_transform"])
		e.rest_global = SkeletonDefinition.xf(b["global_rest_transform"])
		e.length = float(b["length"])
		e.definition = b
		registry.entries[e.id] = e
		registry.order.append(e.id)


func get_bone(bone_id: String) -> Bone2D:
	return registry.get_bone(bone_id)


func get_bone_index(bone_id: String) -> int:
	return registry.get_bone_index(bone_id)


func get_bone_rest_transform(bone_id: String) -> Transform2D:
	var e := registry.get_entry(bone_id)
	return e.rest_local if e != null else Transform2D.IDENTITY


func get_bone_current_transform(bone_id: String) -> Transform2D:
	var b := registry.get_bone(bone_id)
	return b.transform if b != null else Transform2D.IDENTITY


func reset_skeleton() -> void:
	for id: String in registry.order:
		var e: BoneRegistry.Entry = registry.entries[id]
		e.bone.transform = e.rest_local


func clear_skeleton() -> void:
	if skeleton != null and is_instance_valid(skeleton):
		var p := skeleton.get_parent()
		if p != null:
			p.remove_child(skeleton)
		skeleton.free()
	skeleton = null
	registry.clear()


func rebuild_skeleton(parent: Node2D) -> Skeleton2D:
	return build_skeleton(parent)


func validate_skeleton() -> Dictionary:
	## Checks the BUILT nodes against the definition.
	var errs := PackedStringArray()
	if skeleton == null or not is_instance_valid(skeleton) or not skeleton.is_inside_tree():
		return {"passed": false, "errors": PackedStringArray(["skeleton not built / not in tree"])}
	var n := skeleton.get_bone_count()
	if n != definition.bones.size():
		errs.append("Skeleton2D reports %d bones, definition has %d" % [n, definition.bones.size()])
	var seen_idx := {}
	for i in n:
		var bn := skeleton.get_bone(i)
		if bn == null:
			errs.append("Skeleton2D.get_bone(%d) is null" % i)
			continue
		if bn.get_index_in_skeleton() != i:
			errs.append("bone %s index %d != %d" % [bn.name, bn.get_index_in_skeleton(), i])
		seen_idx[String(bn.name)] = i
	var bone_nodes := skeleton.find_children("*", "Bone2D", true, false)
	if bone_nodes.size() != definition.bones.size():
		errs.append("%d Bone2D nodes under Skeleton2D (expected %d)" % [bone_nodes.size(), definition.bones.size()])
	for id: String in registry.order:
		var e: BoneRegistry.Entry = registry.entries[id]
		if not seen_idx.has(id):
			errs.append("bone %s not registered in Skeleton2D" % id)
		var parent_node := e.bone.get_parent()
		var expected_parent: Node = skeleton if e.parent_id == "" else registry.get_bone(e.parent_id)
		if parent_node != expected_parent:
			errs.append("bone %s parent is %s, expected %s" % [id, parent_node.name, expected_parent.name])
		if e.bone.rest.origin.distance_to(e.rest_local.origin) > POS_TOL or absf(angle_difference(e.bone.rest.get_rotation(), e.rest_local.get_rotation())) > ROT_TOL:
			errs.append("bone %s: Bone2D.rest differs from definition" % id)
		if absf(e.bone.get_length() - e.length) > 0.001 or e.bone.get_bone_angle() != 0.0 or e.bone.get_autocalculate_length_and_angle():
			errs.append("bone %s: length/angle convention broken" % id)
		var g := registry.character_transform(id)
		if g.origin.distance_to(e.rest_global.origin) > POS_TOL or absf(angle_difference(g.get_rotation(), e.rest_global.get_rotation())) > ROT_TOL:
			errs.append("bone %s: global rest %s != definition %s" % [id, g.origin, e.rest_global.origin])
		var start := CharacterDefinition.vec2(e.definition["character_start"])
		var end := CharacterDefinition.vec2(e.definition["character_end"])
		if g.origin.distance_to(start) > POS_TOL or (g * Vector2(e.length, 0.0)).distance_to(end) > POS_TOL:
			errs.append("bone %s: start/end landmark mismatch" % id)
	return {"passed": errs.is_empty(), "errors": errs, "bone_count": n}
