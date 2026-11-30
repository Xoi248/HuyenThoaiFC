class_name MeshCharacter
extends RiggedCharacter
## Module 05 hybrid character = RiggedCharacter (skeleton, bone/part registries, depth sorting) with 7 Polygon2D
## deformable parts + 3 rigid Sprite2D parts (head, boots).
##   VisualRoot
##     <Module 03 groups (empty)>
##     Skeleton2D > Bone2D hierarchy (head/boot Sprite2D under head/foot bones)
##     DeformableRenderRoot > NeckMesh, TorsoMesh, ArmNearMesh, ArmFarMesh, PelvisMesh, LegNearMesh, LegFarMesh
## render_mode: rigid | mesh_rest | mesh_bound_single (default, TEMPORARY single-bone binding) | mesh_smoke_two_bone
##              | mesh_smoke_hip_coordinated (05.1) | mesh_bound_production (Module 06, needs skin_weights_path)

@export_file("*.json") var mesh_definition_path: String = "res://assets/characters/base/metadata/mesh_definition.json"
@export_file("*.json") var smoke_weights_path: String = "res://assets/characters/base/metadata/mesh_smoke_test_weights.json"
@export var render_mode: String = "mesh_bound_single"
## Module 06: production skin weights, used by render_mode "mesh_bound_production" (empty = not loaded)
@export_file("*.json") var skin_weights_path: String = ""
## Module 06.1H: optional angle-blend crease corrective (only with mesh_bound_production; empty = off). Rest offset is exactly 0.
@export_file("*.json") var corrective_path: String = ""
@export var corrective_enabled: bool = true:
	set(v):
		corrective_enabled = v
		if corrective != null:
			corrective.enabled = v
			corrective.apply()

var mesh_builder: MeshRendererBuilder = null
var mesh_errors: PackedStringArray = []
var corrective: CorrectiveDeformer = null


func build_rig() -> bool:
	var ok := super.build_rig()
	if not ok:
		return false
	# a skeleton-only rebuild keeps VisualRoot: drop the previous (already emptied) DeformableRenderRoot first
	var old := visual_root.get_node_or_null(MeshRendererBuilder.ROOT_NAME)
	if old != null:
		visual_root.remove_child(old)
		old.free()
	mesh_builder = MeshRendererBuilder.new()
	mesh_errors = PackedStringArray()
	if not mesh_builder.load_mesh_definition(mesh_definition_path):
		mesh_errors = mesh_builder.last_errors
		push_error("[MeshCharacter] %s" % [mesh_errors])
		return false
	mesh_builder.load_smoke_weights(smoke_weights_path)
	if not mesh_builder.validate_mesh_definition(self):
		mesh_errors = mesh_builder.last_errors
		push_error("[MeshCharacter] %s" % [mesh_errors])
		return false
	if skin_weights_path != "":
		var werrs := mesh_builder.load_skin_weights(self, skin_weights_path, mesh_definition_path)
		if not werrs.is_empty():
			mesh_errors = werrs
			push_error("[MeshCharacter] skin weights: %s" % [werrs])
			return false
	mesh_errors = mesh_builder.set_mode(self, render_mode)
	if mesh_errors.is_empty():
		mesh_errors = _setup_corrective()
	return mesh_errors.is_empty()


func _setup_corrective() -> PackedStringArray:
	corrective = null
	if corrective_path == "" or render_mode != "mesh_bound_production":
		return PackedStringArray()
	var def := CorrectiveDeformer.load_definition(corrective_path)
	if def.is_empty():
		return PackedStringArray(["corrective: cannot read %s" % corrective_path])
	var polys := {}
	for pid: String in mesh_builder.definition.meshes.keys():
		polys[pid] = mesh_builder.get_mesh_renderer(pid)
	var c := CorrectiveDeformer.new()
	var errs := c.setup(self, def, polys, mesh_builder.definition.meshes)
	if errs.is_empty():
		c.enabled = corrective_enabled
		corrective = c
	return errs


## Module 06.1H: refresh the corrective offsets for the current pose (no-op when nothing changed)
func apply_corrective() -> void:
	if corrective != null:
		corrective.apply()


func _process(_delta: float) -> void:
	if corrective != null:
		corrective.apply()


func set_render_mode(mode: String) -> bool:
	reset_to_rest_pose()
	render_mode = mode
	mesh_errors = mesh_builder.set_mode(self, mode)
	if mesh_errors.is_empty():
		mesh_errors = _setup_corrective()
	return mesh_errors.is_empty()


func clear_character() -> void:
	if mesh_builder != null:
		mesh_builder.registry.clear()       # detached sprites freed here; polygons go with VisualRoot
		mesh_builder.render_root = null
	mesh_builder = null
	corrective = null
	super.clear_character()


func reset_to_rest_pose() -> void:
	super.reset_to_rest_pose()
	if mesh_builder != null:
		mesh_builder.reset_mesh_to_rest(self)
	if corrective != null:
		corrective.restore_rest()


func rebuild_skeleton_only() -> bool:
	var mode := render_mode
	if mesh_builder != null:
		mesh_builder.set_mode(self, "rigid")
	var ok := super.rebuild_skeleton_only()
	render_mode = mode
	return ok


func _notification(what: int) -> void:
	# detached rigid sprites are orphan nodes while the mesh is active: free them with the character
	if what == NOTIFICATION_PREDELETE and mesh_builder != null:
		mesh_builder.registry.clear()
