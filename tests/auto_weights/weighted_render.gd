extends SceneTree
## Module 06 Godot renders (needs a rendering context, NOT --headless):
##   godot --path . --rendering-driver opengl3 -s res://tests/auto_weights/weighted_render.gd
## Executes tests/auto_weights/render_jobs.json (written by tools/character_factory/auto_weights/render_jobs.py):
## every job = variant (binding mode / weight file) + pose (raw Bone2D deltas) + visible parts + optional tint.
## Variants are separate MeshCharacter instances (character_definition_v3 / mesh_definition_v1_1), shown one at a time.
## Also: W22 rest render (1254x1254, origin at its source pixel, identical to the Module 05.1 setup), gameplay scale
## preview, 22-instance preview. Outputs: res://tests/auto_weights/results/render/

var JOBS := "res://tests/auto_weights/render_jobs.json"
var OUT := "res://tests/auto_weights/results/render/"
var quick := false
const CDEF := "res://assets/characters/base/metadata/character_definition_v3.json"
const MDEF := "res://assets/characters/base/metadata/mesh_definition_v1_1.json"
const SMOKE := "res://assets/characters/base/metadata/mesh_smoke_test_weights_v1_1.json"
const PROD := "res://assets/characters/base/metadata/skin_weights_definition_v1.json"
const GEO_SHADER := "shader_type canvas_item;\nvoid fragment() { COLOR = vec4(1.0); }\n"

var vp: SubViewport
var chars := {}
var tex_tint := {}
var leg_tex_orig: Texture2D
var geo_mat: ShaderMaterial
var manifest := {"jobs": [], "errors": []}


func _initialize() -> void:
	_run.call_deferred()


func _cap(file: String) -> void:
	for i in 2:
		await process_frame
	await RenderingServer.frame_post_draw
	vp.get_texture().get_image().save_png(OUT + file)


func _make(parent: Node, mode: String, weights: String) -> MeshCharacter:
	var m := MeshCharacter.new()
	m.build_on_ready = false
	m.render_mode = mode
	m.mesh_definition_path = MDEF
	m.smoke_weights_path = SMOKE
	m.skin_weights_path = weights
	parent.add_child(m)
	m.load_definition(CDEF)
	if not m.build_character():
		manifest["errors"].append("build failed %s %s %s" % [mode, weights, m.mesh_errors])
	return m


func _tinted(kind: String, masks: Dictionary) -> ImageTexture:
	## raw PNG + fix_alpha_edges for every copy, so *_rawn and *_recon/_td21 differ ONLY in the masked pixels
	var img := Image.load_from_file(ProjectSettings.globalize_path(masks["texture"]))
	img.convert(Image.FORMAT_RGBA8)
	if kind != "rawn":
		var mk := Image.load_from_file(ProjectSettings.globalize_path(masks[kind]))
		for y in img.get_height():
			for x in img.get_width():
				if mk.get_pixel(x, y).r > 0.5:
					img.set_pixel(x, y, Color(1, 0, 1, img.get_pixel(x, y).a))
	img.fix_alpha_edges()
	return ImageTexture.create_from_image(img)


func _show(key: String) -> void:
	for k: String in chars.keys():
		(chars[k] as Node2D).visible = k == key


func _place(view: Dictionary) -> void:
	vp.size = Vector2i(int(view["size"][0]), int(view["size"][1]))
	for c: MeshCharacter in chars.values():
		c.scale = Vector2.ONE * float(view["scale"])
		c.position = Vector2(float(view["origin_at"][0]), float(view["origin_at"][1]))


func _pose_of(raw: Dictionary) -> Dictionary:
	var p := {}
	for b: String in raw.keys():
		p[b] = {"rotation": float(raw[b]), "position": Vector2.ZERO}
	return p


func _parts(c: MeshCharacter, parts: Variant) -> void:
	for p: CharacterPart in c.parts.values():
		c.set_part_visibility(p.id, parts == null or (parts as Array).has(p.id))


func _set_tint(c: MeshCharacter, tint: Variant) -> void:
	var leg := c.get_part("leg_near")
	for pid: String in c.mesh_builder.definition.meshes.keys():
		c.mesh_builder.get_mesh_renderer(pid).material = geo_mat if tint == "geo" else null
	if tint == null or tint == "geo":
		leg.set_renderer_texture(leg_tex_orig)
	else:
		leg.set_renderer_texture(tex_tint[tint])
	for sp: String in ["head", "boot_near", "boot_far"]:
		c.set_part_visibility(sp, tint != "geo" and c.get_part(sp).node.visible)


func _run() -> void:
	for a: String in OS.get_cmdline_user_args():          # -- --jobs=res://... --out=res://... (subset runs while developing)
		if a.begins_with("--jobs="):
			JOBS = a.substr(7)
			quick = true
		elif a.begins_with("--out="):
			OUT = a.substr(6)
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(OUT))
	var doc: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(JOBS))
	manifest["godot_version"] = Engine.get_version_info()["string"]
	manifest["adapter"] = RenderingServer.get_video_adapter_name()
	manifest["rendering_driver"] = RenderingServer.get_current_rendering_driver_name()
	geo_mat = ShaderMaterial.new()
	var sh := Shader.new()
	sh.code = GEO_SHADER
	geo_mat.shader = sh

	# ---- W22 rest render: same setup as Module 05/05.1 render_validation (1254x1254, origin at source pixel, scale 1)
	vp = SubViewport.new()
	vp.size = Vector2i(1254, 1254)
	vp.transparent_bg = true
	vp.disable_3d = true
	vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	root.add_child(vp)
	var variants: Dictionary = doc["variants"]
	for k: String in variants.keys():
		var v: Dictionary = variants[k]
		chars[k] = _make(vp, String(v["mode"]), String(v.get("weights", "")))
	var opt: MeshCharacter = chars["optimized"]
	leg_tex_orig = opt.get_part("leg_near").get_renderer_texture()
	for c: MeshCharacter in chars.values():
		c.position = c.definition.origin
	for k: String in ["optimized", "single", "temporary", "initial"]:
		_show(k)
		await _cap("rest_%s_1254.png" % k)
	manifest["rest"] = {"renderer_optimized": opt.mesh_builder.validate_renderer(opt), "mode": opt.render_mode}

	for kind: String in ["rawn", "recon", "td21"]:
		tex_tint[kind] = _tinted(kind, doc["masks"])

	# ---- jobs (full view first, then small)
	var jobs: Array = doc["jobs"]
	for vname: String in ["full", "small"]:
		_place(doc["views"][vname])
		var bg: ColorRect = null
		if vname == "small":
			vp.transparent_bg = false
			bg = ColorRect.new()
			bg.color = Color(0.93, 0.93, 0.93)
			bg.size = Vector2(vp.size)
			bg.z_index = RenderingServer.CANVAS_ITEM_Z_MIN
			bg.z_as_relative = false
			vp.add_child(bg)
		for j: Dictionary in jobs:
			if String(j.get("view", "full")) != vname:
				continue
			var c: MeshCharacter = chars[String(j["variant"])]
			_show(String(j["variant"]))
			c.pose.apply_pose(_pose_of(j["raw"]))
			_parts(c, j.get("parts"))
			_set_tint(c, j.get("tint"))
			await _cap(String(j["name"]) + ".png")
			manifest["jobs"].append(String(j["name"]))
		for c: MeshCharacter in chars.values():
			c.pose.apply_pose({})
			_parts(c, null)
			_set_tint(c, null)
		if bg != null:
			bg.queue_free()

	if quick:
		quit(0)
		return
	# ---- gameplay scale preview (production weights, running stride pose) + 22-instance preview
	var gv := SubViewport.new()
	gv.size = Vector2i(1000, 640)
	gv.disable_3d = true
	gv.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	root.add_child(gv)
	var g_bg := ColorRect.new()
	g_bg.color = Color(0.18, 0.52, 0.22)
	g_bg.size = Vector2(gv.size)
	gv.add_child(g_bg)
	var x := 60.0
	var stride: Dictionary = {}
	for j: Dictionary in jobs:
		if String(j["name"]) == "prod__running_stride_a__optimized":
			stride = j["raw"]
	for h: float in [64.0, 96.0, 128.0, 192.0, 256.0]:
		var a := _make(gv, "mesh_bound_production", PROD)
		a.set_visual_height(h)
		a.position = Vector2(x + h * 0.25, 300)
		var b := _make(gv, "mesh_bound_production", PROD)
		b.set_visual_height(h)
		b.position = Vector2(x + h * 0.25, 610)
		b.pose.apply_pose(_pose_of(stride))
		x += h * 0.5 + 60.0
	var keep := vp
	vp = gv
	await _cap("weighted_gameplay_scale_preview.png")
	gv.queue_free()

	var mv := SubViewport.new()
	mv.size = Vector2i(1260, 600)
	mv.disable_3d = true
	mv.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	root.add_child(mv)
	var m_bg := ColorRect.new()
	m_bg.color = Color(0.18, 0.52, 0.22)
	m_bg.size = Vector2(mv.size)
	m_bg.z_index = RenderingServer.CANVAS_ITEM_Z_MIN
	m_bg.z_as_relative = false
	mv.add_child(m_bg)
	var sorter := CharacterDepthSorter.new()
	sorter.auto_sort = false
	mv.add_child(sorter)
	var prod_names: Array = []
	for j: Dictionary in jobs:
		if String(j["group"]) == "production" and String(j["variant"]) == "optimized":
			prod_names.append(j)
	for i in 22:
		var c := _make(sorter, "mesh_bound_production", PROD)
		c.set_visual_height(150.0)
		c.position = Vector2(60 + (i % 11) * 110, 250 + int(i / 11.0) * 290 + (i % 2) * 30)
		c.pose.apply_pose(_pose_of((prod_names[i % prod_names.size()] as Dictionary)["raw"]))
	sorter.sort_now()
	vp = mv
	await _cap("weighted_multi_instance_preview.png")
	vp = keep
	var f := FileAccess.open(OUT + "render_manifest.json", FileAccess.WRITE)
	manifest["job_count"] = manifest["jobs"].size()
	f.store_string(JSON.stringify(manifest, " "))
	f.close()
	print("weighted renders: ", manifest["job_count"], " errors ", manifest["errors"])
	quit(0 if manifest["errors"].is_empty() else 1)
