extends Control
## AutoMeshPreview (Module 05) — optional inspection UI, built in code. Debug overlays draw the live Polygon2D arrays.

const MODES := ["Mesh character (rest)", "Rigid character", "Original character", "Mesh wireframe", "Mesh vertices",
	"Boundary vertices only", "Internal vertices only", "Triangle quality heatmap", "Joint regions", "Candidate bone influence regions",
	"Reconstruction regions", "Skeleton overlay", "UV debug", "Texture coverage", "Deformation smoke test"]

var viewport: SubViewport
var camera: Camera2D
var mc: MeshCharacter
var rc: RiggedCharacter
var src: Sprite2D
var mdr: MeshDebugRenderer
var sdr: SkeletonDebugRenderer
var part_sel: OptionButton
var angle: HSlider
var info: Label
var mode := "Mesh character (rest)"
var uv_mat: ShaderMaterial
var t := 0.0


func _ready() -> void:
	set_anchors_preset(Control.PRESET_FULL_RECT)
	var hb := HBoxContainer.new()
	hb.set_anchors_preset(Control.PRESET_FULL_RECT)
	add_child(hb)
	var panel := VBoxContainer.new()
	panel.custom_minimum_size = Vector2(320, 0)
	hb.add_child(panel)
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
	var bg := ColorRect.new()
	bg.color = Color(0.32, 0.34, 0.36)
	bg.set_anchors_preset(Control.PRESET_FULL_RECT)
	layer.add_child(bg)
	camera = Camera2D.new()
	camera.zoom = Vector2(0.75, 0.75)
	camera.position = Vector2(0, -600)
	viewport.add_child(camera)
	mc = MeshCharacter.new()
	mc.render_mode = "mesh_bound_single"
	viewport.add_child(mc)
	rc = RiggedCharacter.new()
	viewport.add_child(rc)
	src = Sprite2D.new()
	src.centered = false
	src.texture = load(String(mc.definition.data["source_image_path"])) as Texture2D
	src.position = -mc.definition.origin
	viewport.add_child(src)
	mdr = MeshDebugRenderer.new()
	mdr.attach(mc)
	sdr = SkeletonDebugRenderer.new()
	sdr.attach(mc)
	uv_mat = ShaderMaterial.new()
	var sh := Shader.new()
	sh.code = "shader_type canvas_item;\nvoid fragment() { vec4 c = texture(TEXTURE, UV); COLOR = vec4(UV.x, UV.y, 0.0, max(c.a, 0.35)); }\n"
	uv_mat.shader = sh
	var l := Label.new()
	l.text = "Module 05 — Auto Mesh Preview"
	panel.add_child(l)
	var ms := OptionButton.new()
	for m: String in MODES:
		ms.add_item(m)
	ms.item_selected.connect(func(i: int) -> void:
		mode = MODES[i]
		_apply())
	panel.add_child(ms)
	var l2 := Label.new()
	l2.text = "Part"
	panel.add_child(l2)
	part_sel = OptionButton.new()
	part_sel.add_item("(all)")
	for pid: String in mc.mesh_builder.definition.meshes.keys():
		part_sel.add_item(pid)
	part_sel.item_selected.connect(func(_i: int) -> void: _apply())
	panel.add_child(part_sel)
	var l3 := Label.new()
	l3.text = "Zoom"
	panel.add_child(l3)
	var z := HSlider.new()
	z.min_value = 0.2
	z.max_value = 4.0
	z.step = 0.05
	z.value = 0.75
	z.custom_minimum_size = Vector2(280, 20)
	z.value_changed.connect(func(v: float) -> void: camera.zoom = Vector2(v, v))
	panel.add_child(z)
	var l4 := Label.new()
	l4.text = "Smoke test angle (elbow/knee, deg) — 0 = auto loop"
	panel.add_child(l4)
	angle = HSlider.new()
	angle.min_value = 0
	angle.max_value = 90
	angle.step = 1
	angle.custom_minimum_size = Vector2(280, 20)
	panel.add_child(angle)
	info = Label.new()
	info.autowrap_mode = TextServer.AUTOWRAP_WORD
	panel.add_child(info)
	_apply()


func _apply() -> void:
	var part := "" if part_sel == null or part_sel.selected <= 0 else part_sel.get_item_text(part_sel.selected)
	mc.visible = mode != "Rigid character" and mode != "Original character"
	rc.visible = mode == "Rigid character"
	src.visible = mode == "Original character"
	mdr.only_part = part
	mdr.show_wire = mode in ["Mesh wireframe", "Triangle quality heatmap", "Joint regions", "Deformation smoke test", "Skeleton overlay"]
	mdr.show_vertices = mode in ["Mesh vertices", "Boundary vertices only", "Internal vertices only"]
	mdr.vertex_filter = "boundary" if mode == "Boundary vertices only" else ("internal" if mode == "Internal vertices only" else "all")
	mdr.show_quality = mode == "Triangle quality heatmap"
	mdr.show_joint_regions = mode == "Joint regions"
	mdr.show_influence = mode == "Candidate bone influence regions"
	mdr.show_reconstruction = mode == "Reconstruction regions" or mode == "Texture coverage"
	mdr.veil_alpha = 0.35 if mode in ["Mesh wireframe", "Mesh vertices", "Boundary vertices only", "Internal vertices only", "Joint regions"] else 0.0
	sdr.visible = mode in ["Skeleton overlay", "Deformation smoke test"]
	for pid: String in mc.mesh_builder.definition.meshes.keys():
		var pg := mc.mesh_builder.get_mesh_renderer(pid)
		pg.material = uv_mat if mode == "UV debug" else null
		pg.self_modulate = Color(1, 1, 1, 0.55) if mode == "Texture coverage" else Color.WHITE
	var want := "mesh_smoke_two_bone" if mode == "Deformation smoke test" else "mesh_bound_single"
	if mc.render_mode != want:
		mc.set_render_mode(want)
	if mode != "Deformation smoke test":
		mc.reset_to_rest_pose()
	info.text = "vertices %d  triangles %d\nmode: %s (TEMPORARY weights in smoke mode)" % [mc.mesh_builder.get_vertex_count(part), mc.mesh_builder.get_triangle_count(part), mc.render_mode]


func _process(delta: float) -> void:
	if mode != "Deformation smoke test":
		return
	t += delta
	var a := angle.value if angle.value > 0.0 else 45.0 - 45.0 * cos(t * 2.0)
	for b: String in ["forearm_near", "shin_near", "forearm_far", "shin_far"]:
		mc.pose.set_bone_rotation_delta(b, deg_to_rad(a) * mc.pose.anatomical_sign(b))
