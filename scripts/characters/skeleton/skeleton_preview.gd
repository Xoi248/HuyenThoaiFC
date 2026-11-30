extends Control
## AutoSkeletonPreview — optional visual inspection of the Module 04 rig. UI built in code.
## The user does not have to touch anything here to complete Module 04 (all checks are automated).

const MODES := ["Skeleton Overlay", "Rigid Attachment Preview", "Skeleton Only", "Assembled Character", "Original Image",
	"Original vs Reconstructed"]

var viewport: SubViewport
var world: Node2D
var camera: Camera2D
var bg: ColorRect
var rig: RiggedCharacter
var renderer: SkeletonDebugRenderer
var source_sprite: Sprite2D
var recon_root: Node2D
var bone_select: OptionButton
var slider: HSlider
var slider_label: Label
var clamp_box: CheckBox
var info: Label
var mode: String = "Skeleton Overlay"


func _ready() -> void:
	set_anchors_preset(Control.PRESET_FULL_RECT)
	var hb := HBoxContainer.new()
	hb.set_anchors_preset(Control.PRESET_FULL_RECT)
	add_child(hb)
	var scroll := ScrollContainer.new()
	scroll.custom_minimum_size = Vector2(320, 0)
	hb.add_child(scroll)
	var panel := VBoxContainer.new()
	panel.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	scroll.add_child(panel)
	var vpc := SubViewportContainer.new()
	vpc.stretch = true
	vpc.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	vpc.size_flags_vertical = Control.SIZE_EXPAND_FILL
	hb.add_child(vpc)
	viewport = SubViewport.new()
	vpc.add_child(viewport)
	var layer := CanvasLayer.new()
	layer.layer = -1
	viewport.add_child(layer)
	bg = ColorRect.new()
	bg.color = Color(0.32, 0.34, 0.36)
	bg.set_anchors_preset(Control.PRESET_FULL_RECT)
	layer.add_child(bg)
	world = Node2D.new()
	viewport.add_child(world)
	camera = Camera2D.new()
	camera.zoom = Vector2(0.75, 0.75)
	camera.position = Vector2(0, -600)
	world.add_child(camera)

	rig = RiggedCharacter.new()
	rig.name = "RiggedBaseCharacter"
	world.add_child(rig)
	if rig.get_skeleton() == null:
		var l := Label.new()
		l.text = "LỖI: không build được rig. Xem Output."
		panel.add_child(l)
		return
	source_sprite = Sprite2D.new()
	source_sprite.centered = false
	source_sprite.texture = load(String(rig.definition.data["source_image_path"])) as Texture2D
	source_sprite.position = -rig.definition.origin
	world.add_child(source_sprite)
	recon_root = Node2D.new()
	world.add_child(recon_root)
	_build_reconstruction_overlay()
	renderer = SkeletonDebugRenderer.new()
	renderer.attach(rig)
	_build_panel(panel)
	_apply_mode()


func _build_reconstruction_overlay() -> void:
	# reconstructed pixels (Module 02.1 masks, debug only, read from disk) tinted magenta over the assembled body
	for p: Dictionary in rig.definition.parts:
		var mp := String(p.get("reconstruction_mask_path", ""))
		if mp == "":
			continue
		var img := Image.load_from_file(ProjectSettings.globalize_path(mp))
		if img == null or img.is_empty():
			continue
		img.convert(Image.FORMAT_RGBA8)
		var tint := Image.create_empty(img.get_width(), img.get_height(), false, Image.FORMAT_RGBA8)
		for y in img.get_height():
			for x in img.get_width():
				if img.get_pixel(x, y).r > 0.5:
					tint.set_pixel(x, y, Color(1, 0, 1, 0.55))
		var s := Sprite2D.new()
		s.centered = false
		s.texture = ImageTexture.create_from_image(tint)
		s.position = CharacterDefinition.vec2(p["source_offset"]) - rig.definition.origin
		recon_root.add_child(s)


func _build_panel(panel: VBoxContainer) -> void:
	_label(panel, "Module 04 — Auto Skeleton Preview")
	var m := OptionButton.new()
	for t: String in MODES:
		m.add_item(t)
	m.item_selected.connect(func(i: int) -> void:
		mode = MODES[i]
		_apply_mode())
	panel.add_child(m)
	_label(panel, "Hiển thị")
	_toggle(panel, "Bones", true, func(on: bool) -> void: renderer.show_bones = on)
	_toggle(panel, "Joints", true, func(on: bool) -> void: renderer.show_joints = on)
	_toggle(panel, "Anatomical landmarks", false, func(on: bool) -> void: renderer.show_landmarks = on)
	_toggle(panel, "Test pivots (Module 02.1)", false, func(on: bool) -> void: renderer.show_test_pivots = on)
	_toggle(panel, "Bone IDs", false, func(on: bool) -> void: renderer.show_ids = on)
	_toggle(panel, "Bone lengths", false, func(on: bool) -> void: renderer.show_lengths = on)
	_toggle(panel, "Bone local axes", false, func(on: bool) -> void: renderer.show_axes = on)
	_toggle(panel, "Ground origin", true, func(on: bool) -> void: renderer.show_origin = on)
	_toggle(panel, "Joint limits (soft)", false, func(on: bool) -> void: renderer.show_limits = on)
	_label(panel, "Zoom")
	var z := _slider(panel, 0.2, 3.0, 0.05, 0.75)
	z.value_changed.connect(func(v: float) -> void: camera.zoom = Vector2(v, v))
	_label(panel, "Bone (xoay delta so với rest, độ)")
	bone_select = OptionButton.new()
	for id: String in rig.get_registry().order:
		bone_select.add_item(id)
	panel.add_child(bone_select)
	slider = _slider(panel, -120.0, 120.0, 1.0, 0.0)
	slider_label = _label(panel, "0°")
	clamp_box = CheckBox.new()
	clamp_box.text = "Clamp theo soft limit"
	panel.add_child(clamp_box)
	bone_select.item_selected.connect(func(_i: int) -> void:
		slider.set_value_no_signal(rad_to_deg(rig.pose.get_rotation_delta(_bone())))
		slider_label.text = "%.0f°" % slider.value)
	slider.value_changed.connect(func(v: float) -> void:
		rig.pose.set_bone_rotation_delta(_bone(), deg_to_rad(v), clamp_box.button_pressed)
		slider_label.text = "%.0f° (applied %.1f°)" % [v, rad_to_deg(rig.pose.get_rotation_delta(_bone()))])
	_label(panel, "Pose probe")
	var pp := OptionButton.new()
	for p: Dictionary in SkeletonPoseProbes.POSES:
		pp.add_item("%s %s" % [p["id"], p["name"]])
	pp.item_selected.connect(func(i: int) -> void:
		rig.pose.apply_pose(SkeletonPoseProbes.to_pose(SkeletonPoseProbes.POSES[i], rig.pose))
		slider.set_value_no_signal(0.0))
	panel.add_child(pp)
	var reset := Button.new()
	reset.text = "Reset Rest Pose"
	reset.pressed.connect(func() -> void:
		rig.reset_to_rest_pose()
		slider.set_value_no_signal(0.0)
		slider_label.text = "0°")
	panel.add_child(reset)
	info = Label.new()
	info.autowrap_mode = TextServer.AUTOWRAP_WORD
	var v := rig.skeleton_generator.validate_skeleton()
	info.text = "bones=%d  validate_skeleton=%s\nRigid preview: tay/chân là texture liền, chưa uốn cong (Module 05 mesh)." % [
		int(v["bone_count"]), "PASS" if v["passed"] else "FAIL %s" % [v["errors"]]]
	panel.add_child(info)


func _bone() -> String:
	return bone_select.get_item_text(bone_select.selected)


func _label(p: Control, t: String) -> Label:
	var l := Label.new()
	l.text = t
	p.add_child(l)
	return l


func _slider(p: Control, lo: float, hi: float, st: float, v: float) -> HSlider:
	var s := HSlider.new()
	s.min_value = lo
	s.max_value = hi
	s.step = st
	s.value = v
	s.custom_minimum_size = Vector2(280, 20)
	p.add_child(s)
	return s


func _toggle(p: Control, t: String, on: bool, cb: Callable) -> void:
	var c := CheckBox.new()
	c.text = t
	c.button_pressed = on
	c.toggled.connect(cb)
	p.add_child(c)


func _apply_mode() -> void:
	rig.visual_root.visible = mode in ["Skeleton Overlay", "Rigid Attachment Preview", "Assembled Character", "Original vs Reconstructed"]
	renderer.veil_alpha = 0.55 if mode == "Skeleton Overlay" else 0.0
	renderer.visible = mode in ["Skeleton Overlay", "Skeleton Only", "Rigid Attachment Preview"]
	source_sprite.visible = mode == "Original Image"
	recon_root.visible = mode == "Original vs Reconstructed"
