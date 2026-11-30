extends SceneTree
## Module 06.1 Godot renderer (rendering context, NOT --headless):
##   godot --path . --rendering-driver opengl3 -s res://tests/deformation_refine/refine_render.gd -- --jobs=res://.../jobs.json --out=res://.../render/
## jobs.json = {"variants": {name: {cdef, mdef, weights, mode}}, "jobs": [...]}. A job renders one pose of one variant in a
## joint-centred viewport (integer pixel offset -> same pixel grid as the Module 06 renders) with passes:
##   tex  : only job.parts visible (the parts whose junction is measured)
##   geo  : same parts, meshes drawn flat white (= mesh/padding coverage), sprites as their alpha  -> gap classification
##   full : every part visible (occlusion by other parts)
##   rawn/recon/td21 : leg_near_v3 tint passes (reconstructed-pixel visibility, Module 05.1/06 method)
## Special job types: rest1254 (W22/A02 rest regression setup), scale_grid (gameplay sizes x backgrounds), crowd (22 instances).
## Python never draws characters; it only measures these files.

var JOBS := ""
var OUT := ""
const GEO_MESH := "shader_type canvas_item;\nvoid fragment() { COLOR = vec4(1.0); }\n"
const GEO_SPRITE := "shader_type canvas_item;\nvoid fragment() { float a = texture(TEXTURE, UV).a; COLOR = vec4(1.0, 1.0, 1.0, a > 0.0 ? 1.0 : 0.0); }\n"

var vp: SubViewport
var chars := {}
var mat_mesh: ShaderMaterial
var mat_sprite: ShaderMaterial
var tints := {}
var manifest := {"rendered": 0, "skipped_cached": 0, "errors": [], "variants": {}}


func _initialize() -> void:
	_run.call_deferred()


func _mat(code: String) -> ShaderMaterial:
	var m := ShaderMaterial.new()
	var s := Shader.new()
	s.code = code
	m.shader = s
	return m


func _cap(file: String) -> void:
	for i in 2:
		await process_frame
	await RenderingServer.frame_post_draw
	vp.get_texture().get_image().save_png(OUT + file)
	manifest["rendered"] += 1


func _make(parent: Node, v: Dictionary) -> MeshCharacter:
	var m := MeshCharacter.new()
	m.build_on_ready = false
	m.render_mode = String(v.get("mode", "mesh_bound_production"))
	m.mesh_definition_path = String(v["mdef"])
	m.smoke_weights_path = String(v.get("smoke", "res://assets/characters/base/metadata/mesh_smoke_test_weights_v1_1.json"))
	m.skin_weights_path = String(v.get("weights", ""))
	m.corrective_path = String(v.get("corrective", ""))
	parent.add_child(m)
	m.load_definition(String(v.get("cdef", "res://assets/characters/base/metadata/character_definition_v3.json")))
	if not m.build_character():
		manifest["errors"].append("build failed %s %s" % [v, m.mesh_errors])
	return m


func _pose_of(raw: Dictionary) -> Dictionary:
	var p := {}
	for b: String in raw.keys():
		p[b] = {"rotation": float(raw[b]), "position": Vector2.ZERO}
	return p


func _tinted(kind: String, masks: Dictionary) -> ImageTexture:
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


func _set_pass(c: MeshCharacter, parts: Variant, pass_name: String, leg_tex: Texture2D) -> void:
	for p: CharacterPart in c.parts.values():
		var vis := parts == null or pass_name == "full" or (parts as Array).has(p.id)
		c.set_part_visibility(p.id, vis)
		var node := p.node as CanvasItem
		if node is Polygon2D:
			node.material = mat_mesh if pass_name == "geo" else null
		elif node is Sprite2D:
			node.material = mat_sprite if pass_name == "geo" else null
	var leg := c.get_part("leg_near")
	if tints.has(pass_name):
		leg.set_renderer_texture(tints[pass_name])
	else:
		leg.set_renderer_texture(leg_tex)


func _bg(color: Variant) -> void:
	for ch in vp.get_children():
		if ch is ColorRect:
			ch.queue_free()
	if color == null:
		vp.transparent_bg = true
		return
	vp.transparent_bg = false
	var r := ColorRect.new()
	r.color = Color(color[0], color[1], color[2])
	r.size = Vector2(vp.size)
	r.z_index = RenderingServer.CANVAS_ITEM_Z_MIN
	r.z_as_relative = false
	vp.add_child(r)


func _run() -> void:
	for a: String in OS.get_cmdline_user_args():
		if a.begins_with("--jobs="):
			JOBS = a.substr(7)
		elif a.begins_with("--out="):
			OUT = a.substr(6)
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(OUT))
	var doc: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(JOBS))
	manifest["godot_version"] = Engine.get_version_info()["string"]
	manifest["adapter"] = RenderingServer.get_video_adapter_name()
	manifest["rendering_driver"] = RenderingServer.get_current_rendering_driver_name()
	mat_mesh = _mat(GEO_MESH)
	mat_sprite = _mat(GEO_SPRITE)
	vp = SubViewport.new()
	vp.size = Vector2i(256, 256)
	vp.transparent_bg = true
	vp.disable_3d = true
	vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	root.add_child(vp)
	var variants: Dictionary = doc["variants"]
	for k: String in variants.keys():
		chars[k] = _make(vp, variants[k])
		manifest["variants"][k] = {"mode": (chars[k] as MeshCharacter).render_mode, "errors": (chars[k] as MeshCharacter).mesh_errors}
	if doc.has("masks"):
		for kind: String in ["rawn", "recon", "td21"]:
			tints[kind] = _tinted(kind, doc["masks"])
	var leg_tex := {}
	for k: String in chars.keys():
		leg_tex[k] = (chars[k] as MeshCharacter).get_part("leg_near").get_renderer_texture()
	var skip := {}
	for s: String in (doc.get("skip_existing", []) as Array):
		skip[s] = true
	for j: Dictionary in doc["jobs"]:
		var jt := String(j.get("type", "joint"))
		var name := String(j["name"])
		if jt == "rest1254":
			vp.size = Vector2i(1254, 1254)
			_bg(null)
			for k: String in chars.keys():
				var c: MeshCharacter = chars[k]
				c.visible = k == String(j["variant"])
				c.scale = Vector2.ONE
				c.position = c.definition.origin
				c.pose.apply_pose({})
				c.apply_corrective()
				_set_pass(c, null, "tex", leg_tex[k])
			await _cap(name + "__tex.png")
			continue
		var passes: Array = j.get("passes", ["tex"])
		var all_cached := true
		for ps: String in passes:
			if not skip.has(name + "__" + ps + ".png"):
				all_cached = false
		if all_cached:
			manifest["skipped_cached"] += passes.size()
			continue
		vp.size = Vector2i(int(j["size"][0]), int(j["size"][1]))
		_bg(j.get("bg"))
		var sc := float(j.get("scale", 1.0))
		var ctr := Vector2(float(j["center_char"][0]), float(j["center_char"][1]))
		var pos := (Vector2(vp.size) * 0.5 - ctr * sc).floor() if sc == 1.0 else Vector2(vp.size) * 0.5 - ctr * sc
		for k: String in chars.keys():
			var c: MeshCharacter = chars[k]
			c.visible = k == String(j["variant"])
			c.scale = Vector2.ONE * sc
			c.position = pos
		var cv: MeshCharacter = chars[String(j["variant"])]
		cv.pose.apply_pose(_pose_of(j["raw"]))
		cv.apply_corrective()
		for ps: String in passes:
			_set_pass(cv, j.get("parts"), ps, leg_tex[String(j["variant"])])
			await _cap(name + "__" + ps + ".png")
		_set_pass(cv, null, "tex", leg_tex[String(j["variant"])])
	# crowd preview (22 instances, CharacterDepthSorter) per requested variant
	for cj: Dictionary in (doc.get("crowd", []) as Array):
		var cvp := SubViewport.new()
		cvp.size = Vector2i(1260, 600)
		cvp.disable_3d = true
		cvp.render_target_update_mode = SubViewport.UPDATE_ALWAYS
		root.add_child(cvp)
		var bgr := ColorRect.new()
		bgr.color = Color(0.18, 0.52, 0.22)
		bgr.size = Vector2(cvp.size)
		bgr.z_index = RenderingServer.CANVAS_ITEM_Z_MIN
		bgr.z_as_relative = false
		cvp.add_child(bgr)
		var sorter := CharacterDepthSorter.new()
		sorter.auto_sort = false
		cvp.add_child(sorter)
		var poses: Array = cj.get("poses", [])
		var crowd: Array = []
		for i in 22:
			var c := _make(sorter, variants[String(cj["variant"])])
			c.set_visual_height(150.0)
			c.position = Vector2(60 + (i % 11) * 110, 250 + int(i / 11.0) * 290 + (i % 2) * 30)
			if not poses.is_empty():
				c.pose.apply_pose(_pose_of(poses[i % poses.size()]))
			c.apply_corrective()
			crowd.append(c)
		sorter.sort_now()
		var keep := vp
		vp = cvp
		var frames: Array = cj.get("frames", [])
		if frames.is_empty():
			await _cap(String(cj["name"]) + "__tex.png")
		else:
			# Module 06.1: animated crowd - every instance plays the motion with its own phase offset
			for fi in frames.size():
				for i in crowd.size():
					var c: MeshCharacter = crowd[i]
					c.pose.apply_pose(_pose_of(frames[(fi + i * int(cj.get("phase_step", 3))) % frames.size()]))
					c.apply_corrective()
				sorter.sort_now()
				await _cap("%s__f%03d__tex.png" % [String(cj["name"]), fi])
		vp = keep
		cvp.queue_free()
	var f := FileAccess.open(OUT + "render_manifest.json", FileAccess.WRITE)
	f.store_string(JSON.stringify(manifest, " "))
	f.close()
	print("06.1 renders: ", manifest["rendered"], " cached ", manifest["skipped_cached"], " errors ", manifest["errors"])
	quit(0 if manifest["errors"].is_empty() else 1)
