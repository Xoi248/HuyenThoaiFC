extends SceneTree
## TD-09 multi-character layer ordering test (needs a rendering context, NOT --headless):
##   godot --path . -s res://tests/character_assembly/overlap_test.gd
##   godot --path . -s res://tests/character_assembly/overlap_test.gd -- --rigged   (Module 04: RiggedCharacter, results in
##   res://tests/auto_skeleton/results/overlap_rigged/)
##   godot --path . -s res://tests/character_assembly/overlap_test.gd -- --mesh     (Module 05: MeshCharacter -> tests/auto_mesh/results/overlap_mesh/)
## Cases: A two players partly overlapping, B three players at different Y with overlaps,
##        C one player walking from behind to in front of another (24 frames), D two players with the same Y.
## Each case is rendered twice: "naive" (all characters z 0 -> parts sorted globally, expected to interleave)
## and "sorted" (CharacterDepthSorter z bands). For every render we export:
##   *_color.png  real colours on pitch green
##   *_id.png     ID pass: each character drawn as a flat colour where texture alpha >= 0.5 (transparent bg)
##   *_solo{i}.png ID pass of character i alone (same transform) -> its own silhouette
## Python (validate_overlap.py) then checks, per pixel, that the visible character is the front-most one
## whose silhouette covers the pixel. Godot renders, Python only compares.

var DEF := "res://assets/characters/base/metadata/character_definition.json"
var OUT := "res://tests/character_assembly/results/overlap/"
var rigged := false
var meshed := false
const VP_SIZE := Vector2i(640, 360)
const HEIGHT := 192.0
const ID_COLORS: Array = [Color(1, 0, 0), Color(0, 1, 0), Color(0, 0, 1)]
const ID_SHADER := """
shader_type canvas_item;
uniform vec4 id_color : source_color;
void fragment() {
	float a = texture(TEXTURE, UV).a;
	COLOR = vec4(id_color.rgb, a >= 0.5 ? 1.0 : 0.0);
}
"""

var vp: SubViewport
var bg: ColorRect
var id_shader: Shader
var manifest := {"cases": {}}


func _initialize() -> void:
	_run.call_deferred()


func _capture(file: String) -> void:
	for i in 3:
		await process_frame
	await RenderingServer.frame_post_draw
	vp.get_texture().get_image().save_png(OUT + file)


func _make_chars(parent: Node2D, positions: Array) -> Array[CharacterAssembler]:
	var out: Array[CharacterAssembler] = []
	for i in positions.size():
		var a: CharacterAssembler = MeshTestConfig.make_mesh_character("mesh_bound_single") if meshed else (RiggedCharacter.new() if rigged else CharacterAssembler.new())
		a.name = "P%d" % i
		a.build_on_ready = false
		parent.add_child(a)
		a.load_definition(DEF)
		a.build_character()
		a.set_visual_height(HEIGHT)
		a.position = positions[i]
		out.append(a)
	return out


func _set_id_mode(chars: Array[CharacterAssembler], on: bool) -> void:
	bg.visible = not on
	vp.transparent_bg = on
	for i in chars.size():
		for p: CharacterPart in chars[i].parts.values():
			if on:
				var m := ShaderMaterial.new()
				m.shader = id_shader
				m.set_shader_parameter("id_color", ID_COLORS[i])
				p.node.material = m
				p.node.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
			else:
				p.node.material = null
				p.node.texture_filter = CanvasItem.TEXTURE_FILTER_PARENT_NODE


func _render_case(tag: String, positions: Array, sorted: bool, with_solo: bool) -> Dictionary:
	var holder: Node2D
	if sorted:
		var s := CharacterDepthSorter.new()
		s.auto_sort = false
		holder = s
	else:
		holder = Node2D.new()
	vp.add_child(holder)
	var chars := _make_chars(holder, positions)
	if sorted:
		(holder as CharacterDepthSorter).sort_now()
	var z: Array = []
	for c: CharacterAssembler in chars:
		z.append(c.z_index)
	await _capture(tag + "_color.png")
	_set_id_mode(chars, true)
	await _capture(tag + "_id.png")
	if with_solo:
		for i in chars.size():
			for j in chars.size():
				chars[j].visible = (i == j)
			await _capture(tag + "_solo%d.png" % i)
		for c: CharacterAssembler in chars:
			c.visible = true
	_set_id_mode(chars, false)
	vp.remove_child(holder)
	holder.free()
	var pos: Array = []
	for p: Vector2 in positions:
		pos.append([p.x, p.y])
	return {"positions": pos, "character_z": z, "sorted": sorted}


func _run() -> void:
	if OS.get_cmdline_user_args().has("--rigged"):
		rigged = true
		OUT = "res://tests/auto_skeleton/results/overlap_rigged/"
	if OS.get_cmdline_user_args().has("--mesh"):
		meshed = true
		MeshTestConfig.init_from_args()
		DEF = MeshTestConfig.cdef
		OUT = MeshTestConfig.results + "overlap_mesh/"
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(OUT))
	id_shader = Shader.new()
	id_shader.code = ID_SHADER
	vp = SubViewport.new()
	vp.size = VP_SIZE
	vp.disable_3d = true
	vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	root.add_child(vp)
	bg = ColorRect.new()
	bg.color = Color(0.18, 0.52, 0.22)
	bg.size = Vector2(VP_SIZE)
	bg.z_index = RenderingServer.CANVAS_ITEM_Z_MIN
	bg.z_as_relative = false
	vp.add_child(bg)

	var cases := {
		# spacing ~1/3 of a character width (~85 px at 192 px height) -> large overlaps of arms, legs and heads
		"A": [Vector2(325, 300), Vector2(295, 315)],   # back player on the right: its near arm (z9) meets the front player's far side
		"B": [Vector2(275, 290), Vector2(305, 335), Vector2(335, 312)],
		"D": [Vector2(300, 310), Vector2(328, 310)],
	}
	for key: String in cases.keys():
		for mode: String in ["naive", "sorted"]:
			manifest["cases"]["%s_%s" % [key, mode]] = await _render_case("case_%s_%s" % [key, mode], cases[key], mode == "sorted", true)

	# Case C: P1 walks from behind (y 270) to in front (y 350) of P0 (y 310) in 24 frames
	var frames := 24
	for mode: String in ["naive", "sorted"]:
		for f in frames:
			var y := lerpf(270.0, 350.0, float(f) / float(frames - 1))
			var tag := "case_C_%s_f%02d" % [mode, f]
			manifest["cases"][tag] = await _render_case(tag, [Vector2(310, 310), Vector2(335, y)], mode == "sorted", true)

	manifest["godot_version"] = Engine.get_version_info()["string"]
	manifest["adapter"] = RenderingServer.get_video_adapter_name()
	manifest["rendering_driver"] = RenderingServer.get_current_rendering_driver_name()
	manifest["id_colors"] = ["red", "green", "blue"]
	manifest["tie_break"] = "equal ground Y -> later child drawn in front"
	manifest["character_class"] = "MeshCharacter" if meshed else ("RiggedCharacter" if rigged else "CharacterAssembler")
	var f := FileAccess.open(OUT + "overlap_manifest.json", FileAccess.WRITE)
	f.store_string(JSON.stringify(manifest, "  "))
	f.close()
	print("overlap test renders written to ", OUT)
	quit(0)
