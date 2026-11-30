extends Control
## CharacterAssemblyPreview — inspection scene for Module 03. UI is built in code (no manual editor work).
## Nothing here writes metadata: the exploded view and the group sliders only change node transforms,
## and Reset / slider = 0 assign the stored rest pose exactly.

const DEFINITION_PATH := "res://assets/characters/base/metadata/character_definition.json"
const DIFF_SHADER := """
shader_type canvas_item;
uniform sampler2D source_tex : filter_nearest;
uniform float gain = 4.0;
void fragment() {
	vec4 a = texture(TEXTURE, UV);
	vec4 b = texture(source_tex, UV);
	vec3 d = abs(a.rgb * a.a - b.rgb * b.a) * gain;
	float da = abs(a.a - b.a) * gain;
	COLOR = vec4(max(d, vec3(da, 0.0, 0.0)), 1.0);
}
"""
const BACKGROUNDS := {
	"Xám trung tính": Color(0.5, 0.5, 0.5),
	"Nền sáng": Color(0.93, 0.93, 0.9),
	"Nền tối": Color(0.08, 0.08, 0.1),
	"Sân cỏ": Color(0.18, 0.52, 0.22),
	"Checkerboard": Color(0, 0, 0, 0),
}
const SIZES := {"Native": 0.0, "64 px": 64.0, "96 px": 96.0, "128 px": 128.0, "192 px": 192.0, "256 px": 256.0}
const COMPARE_MODES := ["assembled", "source", "side_by_side", "overlay", "difference"]

var viewport: SubViewport
var world: Node2D
var bg_rect: ColorRect
var checker: TextureRect
var camera: Camera2D
var assembler: CharacterAssembler
var debug_renderer: CharacterDebugRenderer
var source_root: Node2D
var source_sprite: Sprite2D
var diff_viewport: SubViewport
var diff_assembler: CharacterAssembler
var diff_sprite: Sprite2D
var part_select: OptionButton
var part_visible: CheckBox
var exploded: HSlider
var upper_y: HSlider
var head_rot: HSlider
var info: Label
var compare_mode: String = "assembled"
var target_height: float = 0.0


func _ready() -> void:
	set_anchors_preset(Control.PRESET_FULL_RECT)
	var hb := HBoxContainer.new()
	hb.set_anchors_preset(Control.PRESET_FULL_RECT)
	add_child(hb)
	var panel_scroll := ScrollContainer.new()
	panel_scroll.custom_minimum_size = Vector2(300, 0)
	hb.add_child(panel_scroll)
	var panel := VBoxContainer.new()
	panel.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	panel_scroll.add_child(panel)

	var vpc := SubViewportContainer.new()
	vpc.stretch = true
	vpc.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	vpc.size_flags_vertical = Control.SIZE_EXPAND_FILL
	hb.add_child(vpc)
	viewport = SubViewport.new()
	viewport.transparent_bg = false
	vpc.add_child(viewport)

	var bg_layer := CanvasLayer.new()
	bg_layer.layer = -1
	viewport.add_child(bg_layer)
	bg_rect = ColorRect.new()
	bg_rect.set_anchors_preset(Control.PRESET_FULL_RECT)
	bg_rect.color = BACKGROUNDS["Xám trung tính"]
	bg_layer.add_child(bg_rect)
	checker = TextureRect.new()
	checker.set_anchors_preset(Control.PRESET_FULL_RECT)
	checker.texture = _make_checker()
	checker.stretch_mode = TextureRect.STRETCH_TILE
	checker.visible = false
	bg_layer.add_child(checker)

	world = Node2D.new()
	viewport.add_child(world)
	camera = Camera2D.new()
	world.add_child(camera)

	source_root = Node2D.new()
	source_root.name = "SourceRoot"
	world.add_child(source_root)
	assembler = CharacterAssembler.new()
	assembler.name = "BaseCharacter"
	world.add_child(assembler)       # _ready builds it
	if assembler.definition == null or not assembler.definition.is_valid():
		_add_label(panel, "LỖI: không load được definition. Xem Output.")
		return
	source_sprite = Sprite2D.new()
	source_sprite.centered = false
	source_sprite.texture = load(String(assembler.definition.data["source_image_path"])) as Texture2D
	source_sprite.position = -assembler.definition.origin     # source pixel (x,y) -> character (x,y) - origin
	source_root.add_child(source_sprite)

	debug_renderer = CharacterDebugRenderer.new()
	debug_renderer.attach(assembler)
	_build_difference_pipeline()
	_build_panel(panel)
	_apply_compare_mode()
	_apply_size()


# --------------------------------------------------------------------- UI
func _build_panel(panel: VBoxContainer) -> void:
	_add_label(panel, "Module 03 — Character Assembly Preview")
	_add_label(panel, "Background")
	var bg := OptionButton.new()
	for k: String in BACKGROUNDS.keys():
		bg.add_item(k)
	bg.item_selected.connect(func(i: int) -> void: _set_background(bg.get_item_text(i)))
	panel.add_child(bg)

	_add_label(panel, "Kích thước (chiều cao silhouette)")
	var sz := OptionButton.new()
	for k: String in SIZES.keys():
		sz.add_item(k)
	sz.item_selected.connect(func(i: int) -> void:
		target_height = SIZES[sz.get_item_text(i)]
		_apply_size())
	panel.add_child(sz)
	_add_label(panel, "Zoom camera")
	var zoom := _add_slider(panel, 0.1, 8.0, 0.05, 1.0)
	zoom.value_changed.connect(func(v: float) -> void: camera.zoom = Vector2(v, v))

	_add_label(panel, "Compare mode")
	var cm := OptionButton.new()
	for m: String in COMPARE_MODES:
		cm.add_item(m)
	cm.item_selected.connect(func(i: int) -> void:
		compare_mode = COMPARE_MODES[i]
		_apply_compare_mode())
	panel.add_child(cm)

	_add_label(panel, "Debug")
	_add_toggle(panel, "Part bounds", false, func(on: bool) -> void: debug_renderer.show_bounds = on)
	_add_toggle(panel, "Part ID", false, func(on: bool) -> void: debug_renderer.show_ids = on)
	_add_toggle(panel, "Character Origin", true, func(on: bool) -> void: debug_renderer.show_origin = on)
	_add_toggle(panel, "Ground line", true, func(on: bool) -> void: debug_renderer.show_ground = on)
	_add_toggle(panel, "Test pivots (KHÔNG phải khớp)", false, func(on: bool) -> void: debug_renderer.show_pivots = on)
	_add_toggle(panel, "Layer order (z)", false, func(on: bool) -> void: debug_renderer.show_layers = on)

	_add_label(panel, "Bật/tắt từng part")
	var row := HBoxContainer.new()
	panel.add_child(row)
	part_select = OptionButton.new()
	for pid: String in assembler.definition.layer_order:
		part_select.add_item(pid)
	row.add_child(part_select)
	part_visible = CheckBox.new()
	part_visible.text = "visible"
	part_visible.button_pressed = true
	row.add_child(part_visible)
	part_select.item_selected.connect(func(i: int) -> void:
		var p := assembler.get_part(part_select.get_item_text(i))
		part_visible.set_pressed_no_signal(p.node.visible))
	part_visible.toggled.connect(func(on: bool) -> void:
		assembler.set_part_visibility(part_select.get_item_text(part_select.selected), on))

	_add_label(panel, "Exploded view (0 = rest pose chính xác)")
	exploded = _add_slider(panel, 0.0, 1.0, 0.01, 0.0)
	exploded.value_changed.connect(func(_v: float) -> void: _apply_pose())
	_add_label(panel, "Group test: UpperBodyGroup ΔY (px source)")
	upper_y = _add_slider(panel, -40.0, 40.0, 1.0, 0.0)
	upper_y.value_changed.connect(func(_v: float) -> void: _apply_pose())
	_add_label(panel, "Group test: HeadGroup xoay (độ, quanh test pivot)")
	head_rot = _add_slider(panel, -20.0, 20.0, 0.5, 0.0)
	head_rot.value_changed.connect(func(_v: float) -> void: _apply_pose())

	var reset := Button.new()
	reset.text = "Reset về Rest Pose"
	reset.pressed.connect(_reset)
	panel.add_child(reset)
	info = Label.new()
	info.autowrap_mode = TextServer.AUTOWRAP_WORD
	panel.add_child(info)
	_update_info()


func _add_label(parent: Control, t: String) -> Label:
	var l := Label.new()
	l.text = t
	parent.add_child(l)
	return l


func _add_slider(parent: Control, lo: float, hi: float, step: float, v: float) -> HSlider:
	var s := HSlider.new()
	s.min_value = lo
	s.max_value = hi
	s.step = step
	s.value = v
	s.custom_minimum_size = Vector2(260, 20)
	parent.add_child(s)
	return s


func _add_toggle(parent: Control, t: String, on: bool, cb: Callable) -> void:
	var c := CheckBox.new()
	c.text = t
	c.button_pressed = on
	c.toggled.connect(cb)
	parent.add_child(c)


func _make_checker() -> Texture2D:
	var img := Image.create_empty(32, 32, false, Image.FORMAT_RGBA8)
	for y in 32:
		for x in 32:
			var light := ((x >> 4) + (y >> 4)) % 2 == 0
			img.set_pixel(x, y, Color(0.8, 0.8, 0.8) if light else Color(0.55, 0.55, 0.55))
	return ImageTexture.create_from_image(img)


func _set_background(key: String) -> void:
	var c: Color = BACKGROUNDS[key]
	checker.visible = key == "Checkerboard"
	bg_rect.visible = not checker.visible
	bg_rect.color = c


# --------------------------------------------------------------------- pose (preview-only, no metadata writes)
func _apply_pose() -> void:
	var e := exploded.value
	var center := Vector2(0.0, -assembler.definition.height_above_ground * 0.5)
	for p: CharacterPart in assembler.parts.values():
		if e == 0.0:
			p.node.transform = p.rest_transform        # exact rest, not rest + 0*dir
			continue
		var c := p.bounds_character.get_center()
		var dir := (c - center).normalized() if c.distance_to(center) > 0.001 else Vector2.UP
		var t := p.rest_transform
		t.origin = p.rest_transform.origin + dir * e * 160.0
		p.node.transform = t
	assembler.set_group_transform("UpperBodyGroup", Transform2D(0.0, Vector2(0.0, upper_y.value)))
	var head := assembler.get_part("head")
	var pivot: Vector2 = head.test_pivot_hint if head.test_pivot_hint != null else head.bounds_character.get_center()
	# rotation about the head test pivot: T(p) * R * T(-p)
	var r := deg_to_rad(head_rot.value)
	assembler.set_group_transform("HeadGroup",
		Transform2D(0.0, pivot) * Transform2D(r, Vector2.ZERO) * Transform2D(0.0, -pivot))
	_update_info()


func _reset() -> void:
	exploded.set_value_no_signal(0.0)
	upper_y.set_value_no_signal(0.0)
	head_rot.set_value_no_signal(0.0)
	assembler.reset_to_rest_pose()
	part_visible.set_pressed_no_signal(true)
	_update_info()


func _update_info() -> void:
	if info == null:
		return
	var b := assembler.get_character_bounds()
	var v := assembler.validate_assembly()
	info.text = "origin(source)=%s\nscale=%.4f\nbounds=%s\nvalidate_assembly: %s %s" % [
		assembler.definition.origin, assembler.get_visual_scale(), b,
		"PASS" if v["passed"] else "FAIL", "" if v["passed"] else str(v["errors"])]


# --------------------------------------------------------------------- size / compare
func _apply_size() -> void:
	if target_height <= 0.0:
		assembler.set_native_size()
	else:
		assembler.set_visual_height(target_height)
	var s := assembler.get_visual_scale()
	source_root.scale = Vector2(s, s)
	diff_sprite.scale = Vector2(s, s)
	_frame_camera()
	_update_info()


func _frame_camera() -> void:
	var b := assembler.get_character_bounds()
	var c := b.get_center()
	if compare_mode == "side_by_side":
		c.x -= b.size.x * 0.55
	camera.position = c


func _apply_compare_mode() -> void:
	var s := assembler.get_visual_scale()
	assembler.visible = compare_mode in ["assembled", "side_by_side", "overlay"]
	source_root.visible = compare_mode in ["source", "side_by_side", "overlay"]
	source_sprite.modulate.a = 0.5 if compare_mode == "overlay" else 1.0
	source_root.z_index = 200 if compare_mode == "overlay" else 0
	source_root.position = Vector2(-assembler.get_character_bounds().size.x * 1.1, 0.0) if compare_mode == "side_by_side" else Vector2.ZERO
	diff_sprite.visible = compare_mode == "difference"
	diff_sprite.scale = Vector2(s, s)
	_frame_camera()


func _build_difference_pipeline() -> void:
	# Rest-pose assembly rendered at scale 1 into a source-sized transparent viewport, then compared
	# per pixel to the source image by a shader. Visual aid only; the numeric comparison is
	# tools/character_factory/character_assembly/validate_render.py on godot_idle_render.png.
	diff_viewport = SubViewport.new()
	diff_viewport.transparent_bg = true
	diff_viewport.size = Vector2i(assembler.definition.source_size)
	diff_viewport.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	add_child(diff_viewport)
	diff_assembler = CharacterAssembler.new()
	diff_assembler.position = assembler.definition.origin   # character origin -> its source pixel position
	diff_assembler.texture_filter_mode = CanvasItem.TEXTURE_FILTER_NEAREST
	diff_viewport.add_child(diff_assembler)
	diff_sprite = Sprite2D.new()
	diff_sprite.centered = false
	diff_sprite.position = -assembler.definition.origin
	diff_sprite.texture = diff_viewport.get_texture()
	var mat := ShaderMaterial.new()
	var sh := Shader.new()
	sh.code = DIFF_SHADER
	mat.shader = sh
	mat.set_shader_parameter("source_tex", source_sprite.texture)
	diff_sprite.material = mat
	diff_sprite.visible = false
	world.add_child(diff_sprite)
