class_name CharacterAssembler
extends Node2D
## Module 03 — builds a 2D character from character_definition.json (10 parts, V2 textures).
##
## Conventions (one for every part, documented in the definition):
##  * BaseCharacter origin (0,0) = Character Origin: between the feet on the ground line, +Y down.
##  * Sprite2D.centered = false, offset = (0,0): sprite.position = texture top-left in character space.
##  * Every group Node2D rests at the identity transform, so source_offset is never added twice.
##  * Render order: Sprite2D.z_index = layer index from the definition (z_as_relative = true); every
##    intermediate node keeps z_index 0 -> effective z = this node's z + layer index, independent of grouping
##    and of node creation order.
##  * Debug graphics live under DebugRoot, never in VisualRoot / never in the textures.

signal character_built
signal character_cleared

@export_file("*.json") var definition_path: String = "res://assets/characters/base/metadata/character_definition.json"
@export var build_on_ready: bool = true
@export var texture_filter_mode: CanvasItem.TextureFilter = CanvasItem.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS

var definition: CharacterDefinition = null
var parts: Dictionary = {}       # part id (String) -> CharacterPart
var groups: Dictionary = {}      # group id (String) -> Node2D
var visual_root: Node2D = null
var debug_root: Node2D = null
var last_errors: PackedStringArray = []

# Texture2D resources are shared by every instance (no per-instance image copies).
static var _texture_cache: Dictionary = {}


func _ready() -> void:
	if build_on_ready and definition_path != "":
		if load_definition(definition_path):
			build_character()


# ------------------------------------------------------------------ definition
func load_definition(path: String) -> bool:
	definition_path = path
	definition = CharacterDefinition.load_from_file(path)
	last_errors = definition.errors.duplicate()
	for e: String in last_errors:
		push_error("[CharacterAssembler] %s" % e)
	return definition.is_valid()


# ------------------------------------------------------------------ build / clear
func build_character() -> bool:
	if definition == null or not definition.is_valid():
		push_error("[CharacterAssembler] build_character(): no valid definition loaded")
		return false
	clear_character()
	last_errors = PackedStringArray()

	visual_root = Node2D.new()
	visual_root.name = "VisualRoot"
	visual_root.texture_filter = texture_filter_mode
	add_child(visual_root)
	debug_root = Node2D.new()
	debug_root.name = "DebugRoot"
	debug_root.z_index = 10   # just above part layers 0..9, inside the character z band (TD-09)
	add_child(debug_root)
	groups["VisualRoot"] = visual_root

	# groups: create parents before children (definition order may be arbitrary)
	var pending: Array = definition.groups.duplicate()
	var guard := 0
	while not pending.is_empty() and guard < 64:
		guard += 1
		var still: Array = []
		for g: Dictionary in pending:
			var gid := String(g.get("id", ""))
			var parent_id := String(g.get("parent", "VisualRoot"))
			if gid == "" or groups.has(gid):
				last_errors.append("invalid or duplicate group '%s'" % gid)
				continue
			if not groups.has(parent_id):
				still.append(g)
				continue
			var gn := Node2D.new()
			gn.name = gid
			gn.z_index = 0
			gn.z_as_relative = true
			(groups[parent_id] as Node2D).add_child(gn)
			groups[gid] = gn
		pending = still
	for g: Dictionary in pending:
		last_errors.append("group '%s' has unknown parent '%s'" % [g.get("id", "?"), g.get("parent", "?")])

	for pd: Dictionary in definition.parts:
		var part := _build_part(pd)
		if part != null:
			parts[part.id] = part

	for e: String in last_errors:
		push_error("[CharacterAssembler] %s" % e)
	character_built.emit()
	return last_errors.is_empty()


func _build_part(pd: Dictionary) -> CharacterPart:
	var pid := String(pd["id"])
	if parts.has(pid):
		last_errors.append("duplicate part id '%s'" % pid)
		return null
	var gid := String(pd["parent_group"])
	if not groups.has(gid):
		last_errors.append("part %s: unknown parent_group '%s'" % [pid, gid])
		return null
	var tex := _load_texture(String(pd["texture_path"]))
	if tex == null:
		last_errors.append("part %s: texture not found or not loadable: %s" % [pid, pd["texture_path"]])
		return null
	var expected := CharacterDefinition.vec2(pd["texture_size"])
	var actual := Vector2(tex.get_width(), tex.get_height())
	if not actual.is_equal_approx(expected):
		last_errors.append("part %s: texture is %s but definition says %s (textures must never be resized)" % [pid, actual, expected])

	var tr: Dictionary = pd["transform"]
	var rest := Transform2D(deg_to_rad(float(tr.get("rotation_deg", 0.0))),
		CharacterDefinition.vec2(tr.get("scale", [1, 1])), 0.0, CharacterDefinition.vec2(tr["position"]))

	var sprite := Sprite2D.new()
	sprite.name = String(pd.get("node_name", pid))
	sprite.texture = tex
	sprite.centered = false
	sprite.offset = Vector2.ZERO
	sprite.transform = rest
	sprite.z_as_relative = true
	sprite.z_index = int(pd["z_index"])
	sprite.visible = bool(pd.get("visible", true))
	sprite.set_meta("part_id", pid)
	(groups[gid] as Node2D).add_child(sprite)

	var part := CharacterPart.new()
	part.id = pid
	part.node = sprite
	part.texture = tex
	part.texture_path = String(pd["texture_path"])
	part.texture_size = expected
	part.source_offset = CharacterDefinition.vec2(pd["source_offset"])
	part.rest_transform = rest
	part.parent_group = gid
	part.group_node = groups[gid]
	part.layer_index = int(pd["z_index"])
	part.bounds_character = CoordinateConverter.texture_rect_in_character(part.source_offset, expected, definition.origin)
	var hint: Variant = pd.get("test_pivot_hint", null)
	if typeof(hint) == TYPE_DICTIONARY:
		part.test_pivot_hint = CharacterDefinition.vec2((hint as Dictionary).get("character", []))
	part.definition = pd
	return part


func clear_character() -> void:
	for p: CharacterPart in parts.values():
		p.node = null
		p.group_node = null
	parts.clear()
	groups.clear()
	for child: Node in get_children():
		if child.name == "VisualRoot" or child.name == "DebugRoot":
			remove_child(child)
			child.free()      # immediate: a rebuild in the same frame must not see the old nodes
	visual_root = null
	debug_root = null
	character_cleared.emit()


static func _load_texture(path: String) -> Texture2D:
	if _texture_cache.has(path):
		return _texture_cache[path]
	var tex: Texture2D = null
	if ResourceLoader.exists(path):
		tex = load(path) as Texture2D           # imported texture (preferred; import presets apply)
	if tex == null and FileAccess.file_exists(path):
		# fallback when the project has not been imported yet (e.g. first headless run)
		var img := Image.load_from_file(ProjectSettings.globalize_path(path))
		if img != null and not img.is_empty():
			tex = ImageTexture.create_from_image(img)
	if tex != null:
		_texture_cache[path] = tex
	return tex


static func clear_texture_cache() -> void:
	_texture_cache.clear()


static func texture_cache_size() -> int:
	return _texture_cache.size()


# ------------------------------------------------------------------ registry access
func get_part(part_id: String) -> CharacterPart:
	if not parts.has(part_id):
		push_error("[CharacterAssembler] unknown part '%s'" % part_id)
		return null
	return parts[part_id]


func get_group(group_id: String) -> Node2D:
	return groups.get(group_id, null)


func get_part_ids() -> PackedStringArray:
	return PackedStringArray(parts.keys())


func set_part_texture(part_id: String, texture_path: String) -> bool:
	var p := get_part(part_id)
	if p == null:
		return false
	var tex := _load_texture(texture_path)
	if tex == null:
		push_error("[CharacterAssembler] set_part_texture: cannot load %s" % texture_path)
		return false
	p.set_renderer_texture(tex)
	p.texture = tex
	p.texture_path = texture_path
	p.texture_size = Vector2(tex.get_width(), tex.get_height())
	return true


func set_part_visibility(part_id: String, visible_flag: bool) -> void:
	var p := get_part(part_id)
	if p != null:
		p.node.visible = visible_flag


func set_part_transform(part_id: String, t: Transform2D) -> void:
	var p := get_part(part_id)
	if p != null:
		p.node.transform = t


func set_group_transform(group_id: String, t: Transform2D) -> void:
	var g := get_group(group_id)
	if g == null:
		push_error("[CharacterAssembler] unknown group '%s'" % group_id)
		return
	g.transform = t


func reset_to_rest_pose() -> void:
	# assign the stored rest values (never incremental) -> no position/scale drift after any number of resets
	for gid: String in groups.keys():
		if gid != "VisualRoot":
			(groups[gid] as Node2D).transform = Transform2D.IDENTITY
	for p: CharacterPart in parts.values():
		p.node.transform = p.rest_transform
		p.node.visible = bool(p.definition.get("visible", true))


# ------------------------------------------------------------------ size
func get_visual_scale() -> float:
	return visual_root.scale.x if visual_root != null else 1.0


func set_visual_height(target_height: float) -> void:
	## Uniform scale so the silhouette from the ground line to the top of the head is target_height px.
	## The Character Origin stays at (0,0): feet stay on the ground line.
	if definition == null or visual_root == null or target_height <= 0.0:
		return
	var s := target_height / definition.height_above_ground
	visual_root.scale = Vector2(s, s)
	if debug_root != null:
		debug_root.queue_redraw()


func set_native_size() -> void:
	if visual_root != null:
		visual_root.scale = Vector2.ONE


func get_character_bounds() -> Rect2:
	## Current bounds (in this node's local space) of all visible part textures, including group transforms.
	var r := Rect2()
	var first := true
	for p: CharacterPart in parts.values():
		if not p.node.is_visible_in_tree():
			continue
		var xf: Transform2D = get_global_transform().affine_inverse() * p.node.get_global_transform()
		var rect := Rect2(Vector2.ZERO, p.texture_size)
		var pts: Array[Vector2] = [xf * rect.position, xf * Vector2(rect.end.x, rect.position.y),
			xf * rect.end, xf * Vector2(rect.position.x, rect.end.y)]
		for q: Vector2 in pts:
			if first:
				r = Rect2(q, Vector2.ZERO)
				first = false
			else:
				r = r.expand(q)
	return r


# ------------------------------------------------------------------ validation
func validate_assembly() -> Dictionary:
	var errs: PackedStringArray = []
	if definition == null or not definition.is_valid():
		errs.append("no valid definition")
		return {"passed": false, "errors": errs}
	if parts.size() != CharacterDefinition.OFFICIAL_PART_IDS.size():
		errs.append("expected 10 parts, built %d" % parts.size())
	var names := {}
	for p: CharacterPart in parts.values():
		var expected_pos := CoordinateConverter.texture_to_character(Vector2.ZERO, p.source_offset, definition.origin)
		var in_root: Transform2D = visual_root.get_global_transform().affine_inverse() * p.node.get_global_transform()
		if in_root.origin.distance_to(expected_pos) > 0.001 and p.is_at_rest():
			errs.append("%s: rest position %s != expected %s" % [p.id, in_root.origin, expected_pos])
		if p.node.z_index != int(p.definition["z_index"]) or not p.node.z_as_relative:
			errs.append("%s: z_index %d (relative=%s) != definition %d" % [p.id, p.node.z_index, p.node.z_as_relative, p.definition["z_index"]])
		if p.node is Sprite2D:
			var s := p.node as Sprite2D
			if s.centered or s.offset != Vector2.ZERO:
				errs.append("%s: sprite must be centered=false offset=0" % p.id)
		elif p.node is Polygon2D:
			var pg := p.node as Polygon2D
			if pg.offset != Vector2.ZERO or pg.texture == null or pg.uv.size() != pg.polygon.size():
				errs.append("%s: polygon must have offset 0, a texture and one uv per vertex" % p.id)
		else:
			errs.append("%s: unsupported renderer %s" % [p.id, p.node.get_class()])
		if names.has(p.node.name):
			errs.append("duplicate node name %s" % p.node.name)
		names[p.node.name] = true
	for g: Node2D in groups.values():
		if g != visual_root and g.z_index != 0:
			errs.append("group %s has z_index %d (must be 0)" % [g.name, g.z_index])
	# render order from z only
	var order: Array = parts.values()
	order.sort_custom(func(a: CharacterPart, b: CharacterPart) -> bool: return a.layer_index < b.layer_index)
	var got := PackedStringArray()
	for p: CharacterPart in order:
		got.append(p.id)
	if got != definition.layer_order:
		errs.append("layer order %s != definition %s" % [got, definition.layer_order])
	var visual_children := 0
	for c: Node in get_children():
		if c.name == "VisualRoot":
			visual_children += 1
	if visual_children != 1:
		errs.append("found %d VisualRoot nodes" % visual_children)
	return {"passed": errs.is_empty(), "errors": errs, "parts": parts.size(), "layer_order": got}
