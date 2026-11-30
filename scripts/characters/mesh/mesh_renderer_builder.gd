class_name MeshRendererBuilder
extends RefCounted
## Module 05 hybrid renderer: 7 deformable parts -> Polygon2D under VisualRoot/DeformableRenderRoot (identity =
## Skeleton2D space), 3 rigid parts (head, boots) stay Sprite2D under their bones.
##
## Polygon2D.position = source_offset - character_origin, polygon = texture-local vertices, uv = same values
## (Godot Polygon2D.uv is in texture pixels), polygons = explicit triangles (no re-triangulation by Godot),
## boundary vertices first, internal vertices last (internal_vertex_count).
## Skinning (temporary, Module 05 smoke tests only): Polygon2D.skeleton = path to Skeleton2D, add_bone(path relative
## to Skeleton2D, weights). The Polygon2D is NOT parented to a bone -> no double transform.

const ROOT_NAME := "DeformableRenderRoot"
const MODES := ["rigid", "mesh_rest", "mesh_bound_single", "mesh_smoke_two_bone", "mesh_smoke_hip_coordinated", "mesh_bound_production"]

var definition: MeshDefinition = null
var registry: MeshRegistry = MeshRegistry.new()
var render_root: Node2D = null
var smoke: Dictionary = {}
var skin: SkinWeightsDefinition = null      # Module 06 production weights (shared read-only)
var last_errors: PackedStringArray = []


func load_mesh_definition(p: String) -> bool:
	definition = MeshDefinition.load_cached(p)
	last_errors = definition.errors.duplicate()
	return definition.is_valid()


func load_smoke_weights(p: String) -> bool:
	if not FileAccess.file_exists(p):
		return false
	smoke = JSON.parse_string(FileAccess.get_file_as_string(p))
	return typeof(smoke) == TYPE_DICTIONARY


func load_skin_weights(ch: RiggedCharacter, p: String, mesh_path: String) -> PackedStringArray:
	skin = SkinWeightsDefinition.load_cached(p)
	var errs := skin.errors.duplicate()
	if errs.is_empty():
		var ids := ch.get_registry().order
		errs.append_array(skin.validate_cached(definition, mesh_path, ch.skeleton_definition_path, ids))
	if not errs.is_empty():
		skin = null
	return errs


func validate_mesh_definition(ch: RiggedCharacter) -> bool:
	if definition == null:
		return false
	definition.validate()
	last_errors = definition.errors.duplicate()
	if not definition.origin.is_equal_approx(ch.definition.origin):
		last_errors.append("mesh origin %s != character origin %s" % [definition.origin, ch.definition.origin])
	for pid: String in definition.meshes.keys():
		if not ch.parts.has(pid):
			last_errors.append("mesh for unknown part %s" % pid)
			continue
		var m: Dictionary = definition.meshes[pid]
		var p: CharacterPart = ch.parts[pid]
		if not CharacterDefinition.vec2(m["source_offset"]).is_equal_approx(p.source_offset):
			last_errors.append("%s: source offset differs from character definition" % pid)
		if Vector2(float(m["texture_width"]), float(m["texture_height"])) != p.texture_size:
			last_errors.append("%s: texture size differs" % pid)
	return last_errors.is_empty()


func build_polygon_renderer(ch: RiggedCharacter, part_id: String) -> Polygon2D:
	var pk: Dictionary = definition.packed[part_id]
	var m: Dictionary = definition.meshes[part_id]
	var p: CharacterPart = ch.parts[part_id]
	var pg := Polygon2D.new()
	pg.name = String(p.definition.get("node_name", part_id)) + "Mesh"
	pg.texture = p.texture
	pg.polygon = pk["polygon"]
	pg.uv = pk["uv"]
	pg.polygons = pk["polygons"]
	pg.internal_vertex_count = int(pk["internal"])
	pg.color = Color.WHITE
	pg.antialiased = false
	pg.z_as_relative = true
	pg.z_index = int(m["z_index"])
	pg.position = CoordinateConverter.texture_to_character(Vector2.ZERO, p.source_offset, ch.definition.origin)
	pg.set_meta("part_id", part_id)
	return pg


func _ensure_root(ch: RiggedCharacter) -> void:
	if render_root != null and is_instance_valid(render_root):
		return
	render_root = Node2D.new()
	render_root.name = ROOT_NAME
	render_root.z_as_relative = true
	render_root.z_index = 0
	ch.visual_root.add_child(render_root)


func replace_part_renderer(ch: RiggedCharacter, part_id: String) -> Polygon2D:
	## swap the rigid Sprite2D for a Polygon2D (the sprite is detached, never drawn twice)
	_ensure_root(ch)
	var p: CharacterPart = ch.parts[part_id]
	var e := registry.get_entry(part_id)
	if e == null:
		e = MeshRegistry.Entry.new()
		e.part_id = part_id
		registry.entries[part_id] = e
	if e.polygon != null and is_instance_valid(e.polygon):
		return e.polygon
	if p.node is Sprite2D:
		e.sprite = p.node as Sprite2D
		e.sprite_parent_bone = p.parent_group
		e.sprite_bind = p.rest_transform
		e.sprite.get_parent().remove_child(e.sprite)
	var pg := build_polygon_renderer(ch, part_id)
	render_root.add_child(pg)
	e.polygon = pg
	e.mode = "mesh_rest"
	p.node = pg
	p.renderer_type = "Polygon2D"
	p.rest_transform = pg.transform
	p.group_node = render_root
	p.parent_group = ROOT_NAME
	return pg


func restore_rigid_renderer(ch: RiggedCharacter, part_id: String) -> void:
	var e := registry.get_entry(part_id)
	var p: CharacterPart = ch.parts[part_id]
	if e == null or e.sprite == null:
		return
	if e.polygon != null and is_instance_valid(e.polygon):
		e.polygon.get_parent().remove_child(e.polygon)
		e.polygon.free()
	e.polygon = null
	var bone := ch.get_bone(e.sprite_parent_bone)
	bone.add_child(e.sprite)
	e.sprite.transform = e.sprite_bind
	p.node = e.sprite
	p.renderer_type = "Sprite2D"
	p.rest_transform = e.sprite_bind
	p.group_node = bone
	p.parent_group = e.sprite_parent_bone
	e.sprite = null
	e.mode = "rigid"


func _bind(ch: RiggedCharacter, pg: Polygon2D, weights: Dictionary) -> PackedStringArray:
	## weights: bone id -> PackedFloat32Array (len = vertex count). Paths are relative to Skeleton2D.
	var errs := PackedStringArray()
	pg.clear_bones()
	var sk := ch.get_skeleton()
	pg.skeleton = pg.get_path_to(sk)
	var n := pg.polygon.size()
	var bound := PackedStringArray()
	for bid: String in weights.keys():
		var b := ch.get_bone(bid)
		if b == null:
			errs.append("unknown bone %s" % bid)
			continue
		var w: PackedFloat32Array = weights[bid]
		if w.size() != n:
			errs.append("%s: %d weights for %d vertices" % [bid, w.size(), n])
			continue
		pg.add_bone(sk.get_path_to(b), w)
		bound.append(bid)
	var e := registry.get_entry(String(pg.get_meta("part_id")))
	if e != null:
		e.bound_bones = bound
	return errs


func set_mode(ch: RiggedCharacter, mode: String) -> PackedStringArray:
	## rigid | mesh_rest (static Polygon2D) | mesh_bound_single (every vertex -> rigid bone, w=1, TEMPORARY)
	## | mesh_smoke_two_bone (two-bone smoke weights for arms/legs/torso, single bone elsewhere, TEMPORARY)
	## | mesh_smoke_hip_coordinated (Module 05.1: pelvis near-shorts-leg <-> thigh_near and leg_near top <-> pelvis, TEMPORARY)
	## | mesh_bound_production (Module 06: skin_weights_definition_v1.json, every mesh, validated before binding)
	var errs := PackedStringArray()
	if not MODES.has(mode):
		errs.append("unknown mode %s" % mode)
		return errs
	for pid: String in definition.meshes.keys():
		if mode == "rigid":
			restore_rigid_renderer(ch, pid)
			continue
		var pg := replace_part_renderer(ch, pid)
		var e := registry.get_entry(pid)
		var n := pg.polygon.size()
		if mode == "mesh_rest":
			pg.clear_bones()
			pg.skeleton = NodePath("")
		elif mode == "mesh_bound_production":
			if skin == null:
				errs.append("mesh_bound_production: no validated skin weights loaded")
				continue
			errs.append_array(_bind(ch, pg, skin.weights_for(pid)))
		elif mode == "mesh_smoke_hip_coordinated" and (smoke.get("hip_coordinated", {}) as Dictionary).has(pid):
			var hc: Dictionary = (smoke["hip_coordinated"] as Dictionary)[pid]
			var wh := {}
			for bid: String in (hc["bones"] as Dictionary).keys():
				wh[bid] = PackedFloat32Array(hc["bones"][bid])
			errs.append_array(_bind(ch, pg, wh))
		elif mode == "mesh_bound_single" or not (smoke.get("two_bone", {}) as Dictionary).has(pid):
			var ones := PackedFloat32Array()
			ones.resize(n)
			ones.fill(1.0)
			errs.append_array(_bind(ch, pg, {String(definition.meshes[pid]["rigid_bone"]): ones}))
		else:
			var tb: Dictionary = (smoke["two_bone"] as Dictionary)[pid]
			var w := {}
			for bid: String in (tb["bones"] as Dictionary).keys():
				w[bid] = PackedFloat32Array(tb["bones"][bid])
			errs.append_array(_bind(ch, pg, w))
		e.mode = mode
	return errs


func get_mesh_renderer(part_id: String) -> Polygon2D:
	var e := registry.get_entry(part_id)
	return e.polygon if e != null else null


func get_vertex_count(part_id: String = "") -> int:
	var total := 0
	for pid: String in registry.entries.keys():
		if part_id != "" and pid != part_id:
			continue
		var pg := get_mesh_renderer(pid)
		if pg != null:
			total += pg.polygon.size()
	return total


func get_triangle_count(part_id: String = "") -> int:
	var total := 0
	for pid: String in registry.entries.keys():
		if part_id != "" and pid != part_id:
			continue
		var pg := get_mesh_renderer(pid)
		if pg != null:
			total += pg.polygons.size()
	return total


func reset_mesh_to_rest(ch: RiggedCharacter) -> void:
	## mesh vertices are never mutated (deformation = skinning in the renderer) -> resetting the bones is enough;
	## re-assign the definition arrays anyway so a debug edit cannot survive a reset.
	for pid: String in registry.entries.keys():
		var pg := get_mesh_renderer(pid)
		if pg != null:
			pg.polygon = definition.packed[pid]["polygon"]
			pg.uv = definition.packed[pid]["uv"]
			pg.transform = (ch.parts[pid] as CharacterPart).rest_transform


func validate_renderer(ch: RiggedCharacter) -> Dictionary:
	var errs := PackedStringArray()
	var meshes := 0
	var rigid := 0
	for p: CharacterPart in ch.parts.values():
		if p.node is Polygon2D:
			meshes += 1
			var pg := p.node as Polygon2D
			var pk: Dictionary = definition.packed[p.id]
			if pg.polygon.size() != (pk["polygon"] as PackedVector2Array).size() or pg.uv.size() != pg.polygon.size():
				errs.append("%s: vertex/uv count" % p.id)
			if pg.polygons.size() != int(pk["triangles"]) or pg.internal_vertex_count != int(pk["internal"]):
				errs.append("%s: triangles/internal count" % p.id)
			if pg.texture != p.texture or pg.z_index != p.layer_index or not pg.z_as_relative:
				errs.append("%s: texture or z lost" % p.id)
			if pg.get_parent() != render_root:
				errs.append("%s: polygon not under %s" % [p.id, ROOT_NAME])
			var e := registry.get_entry(p.id)
			if e != null and e.sprite != null and e.sprite.is_inside_tree():
				errs.append("%s: old Sprite2D still in the tree" % p.id)
		elif p.node is Sprite2D:
			rigid += 1
	return {"passed": errs.is_empty(), "errors": errs, "mesh_parts": meshes, "rigid_parts": rigid}
