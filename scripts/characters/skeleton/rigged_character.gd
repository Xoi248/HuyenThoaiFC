class_name RiggedCharacter
extends CharacterAssembler
## Module 04 rigged character = Module 03 CharacterAssembler (unchanged texture assembly, part registry,
## z layers, depth sorting) + a per-instance Skeleton2D built from skeleton_definition.json + rigid attachments.
##
## Scene after build:
##   RiggedCharacter (Node2D, z band set by CharacterDepthSorter)
##     VisualRoot (gameplay scale)
##       FarLegGroup ... HeadGroup   (Module 03 groups, now EMPTY: sprites live under bones)
##       Skeleton2D (identity = character local space)
##         root (Bone2D) > pelvis > ... each Sprite2D under its rigid bone, z_index = layer 0..9
##     DebugRoot
## Static data (CharacterDefinition, SkeletonDefinition, textures) is shared; nodes and pose are per instance.

@export_file("*.json") var skeleton_definition_path: String = "res://assets/characters/base/metadata/skeleton_definition.json"
@export var rig_on_build: bool = true

var skeleton_generator: SkeletonGenerator = null
var pose: BonePoseController = null
var attachments: RigidAttachmentController = null
var rig_errors: PackedStringArray = []


func build_character() -> bool:
	var ok := super.build_character()
	if ok and rig_on_build:
		ok = build_rig()
	return ok


func build_rig() -> bool:
	rig_errors = PackedStringArray()
	skeleton_generator = SkeletonGenerator.new()
	if not skeleton_generator.load_skeleton_definition(skeleton_definition_path):
		rig_errors = skeleton_generator.last_errors
		return false
	var sdef := skeleton_generator.definition
	if not sdef.origin.is_equal_approx(definition.origin):
		rig_errors.append("skeleton origin %s != character origin %s" % [sdef.origin, definition.origin])
		return false
	if skeleton_generator.build_skeleton(visual_root) == null:
		rig_errors.append("build_skeleton failed")
		return false
	attachments = RigidAttachmentController.new()
	rig_errors.append_array(attachments.bind_parts(self, skeleton_generator.registry, sdef.attachments))
	pose = BonePoseController.new(skeleton_generator.registry, sdef)
	for e: String in rig_errors:
		push_error("[RiggedCharacter] %s" % e)
	return rig_errors.is_empty()


func clear_character() -> void:
	if skeleton_generator != null:
		skeleton_generator.registry.clear()
		skeleton_generator.skeleton = null      # freed with VisualRoot by super
	pose = null
	attachments = null
	super.clear_character()


func reset_to_rest_pose() -> void:
	if pose != null:
		pose.reset_all_bones()
	super.reset_to_rest_pose()


func rebuild_skeleton_only() -> bool:
	## Debug: rebuild Skeleton2D and re-bind the sprites without reloading textures.
	if skeleton_generator == null:
		return false
	reset_to_rest_pose()
	# move sprites back to their Module 03 groups at their character-space rest transform
	for p: CharacterPart in parts.values():
		var char_rest: Transform2D = skeleton_generator.registry.character_transform(p.parent_group) * p.rest_transform
		p.node.get_parent().remove_child(p.node)
		var g: Node2D = groups[String(p.definition["parent_group"])]
		g.add_child(p.node)
		p.node.transform = char_rest
		p.rest_transform = char_rest
		p.group_node = g
		p.parent_group = String(p.definition["parent_group"])
	skeleton_generator.clear_skeleton()
	return build_rig()


# ---------------------------------------------------------------- convenience (bone ids, never indices)
func get_bone(bone_id: String) -> Bone2D:
	return skeleton_generator.get_bone(bone_id) if skeleton_generator != null else null


func get_skeleton() -> Skeleton2D:
	return skeleton_generator.skeleton if skeleton_generator != null else null


func get_registry() -> BoneRegistry:
	return skeleton_generator.registry if skeleton_generator != null else null
