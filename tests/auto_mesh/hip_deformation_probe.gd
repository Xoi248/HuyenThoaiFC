extends SceneTree
## Module 05.1 - hip_near deformation probes, combined poses and motion frames (Godot runtime, NOT --headless):
##   godot --path . --rendering-driver opengl3 -s res://tests/auto_mesh/hip_deformation_probe.gd
## Characters (shown one at a time in the same SubViewport, native 1:1 source pixels):
##   rigid_v2   : Module 04 rigid Sprite2D rig, V2 textures (reference)
##   mesh_v1_A  : accepted Module 05 mesh (v1), single-bone binding       (BEFORE)
##   mesh_v1_B  : accepted v1 mesh with the same TEMPORARY hip-coordinated field (mesh_smoke_test_weights_v1_hip_compare.json)
##   mesh_v11_A : Module 05.1 mesh v1.1, group A = rigid pelvis + leg_near 100 % thigh_near
##   mesh_v11_B : Module 05.1 mesh v1.1, group B = TEMPORARY hip-coordinated pelvis/leg_near weights
## For v1.1 an extra "tint" render swaps leg_near_v3 for a copy whose reconstructed hip pixels are pure magenta:
## the difference to the normal render = reconstructed skin that is actually visible. Python only measures/packs.

const CDEF_V2 := "res://assets/characters/base/metadata/character_definition.json"
const CDEF_V3 := "res://assets/characters/base/metadata/character_definition_v3.json"
const OUT := "res://tests/auto_mesh/results_v1_1/hip/"
const VP_SIZE := Vector2i(760, 820)
const HIP_AT := Vector2(380, 300)
const GIF_SCALE := 0.5
const GIF_SIZE := Vector2i(400, 430)
const GIF_HIP_AT := Vector2(200, 170)
const FRAMES := 48
const ANGLES := [0, 15, -15, 30, -30, 45, -45, 60, -60]

var vp: SubViewport
var chars := {}
var tint_tex: ImageTexture
var norm_tex: ImageTexture
var v3_tex: Texture2D
var manifest := {"probes": {}, "combined": {}, "motions": {}}
var verts := {}


func _initialize() -> void:
	_run.call_deferred()


func _cap(file: String) -> void:
	for i in 3:
		await process_frame
	await RenderingServer.frame_post_draw
	vp.get_texture().get_image().save_png(OUT + file)


func _make(key: String, cls: String, cdef: String, mdef: String, smoke: String, mode: String) -> RiggedCharacter:
	var c: RiggedCharacter
	if cls == "mesh":
		var m := MeshCharacter.new()
		m.render_mode = mode
		m.mesh_definition_path = mdef
		m.smoke_weights_path = smoke
		c = m
	else:
		c = RiggedCharacter.new()
	c.build_on_ready = false
	vp.add_child(c)
	c.load_definition(cdef)
	c.build_character()
	chars[key] = c
	return c


func _place(scale_f: float, hip_at: Vector2) -> void:
	for c: RiggedCharacter in chars.values():
		var hip := CharacterDefinition.vec2(c.skeleton_generator.definition.landmarks["hip_near"]["character"])
		c.scale = Vector2(scale_f, scale_f)
		c.position = hip_at - hip * scale_f


func _show(key: String) -> void:
	for k: String in chars.keys():
		(chars[k] as Node2D).visible = k == key


func _pose(pose: Dictionary) -> void:
	for c: RiggedCharacter in chars.values():
		c.pose.apply_pose(pose)


func _anat(bone: String, deg: float) -> Dictionary:
	var c: RiggedCharacter = chars["rigid_v2"]
	return {"rotation": deg_to_rad(deg) * c.pose.anatomical_sign(bone), "position": Vector2.ZERO}


func _dump_vertices(tag: String) -> void:
	var mc: MeshCharacter = chars["mesh_v11"]
	var d := {}
	for pid: String in ["leg_near", "pelvis"]:
		var V := MeshDebugRenderer.deformed_character_vertices(mc, mc.mesh_builder.get_mesh_renderer(pid))
		var arr := []
		for v in V:
			arr.append([snappedf(v.x, 0.0001), snappedf(v.y, 0.0001)])
		d[pid] = arr
	verts[tag] = d


func _seam_cap(c: RiggedCharacter, file: String) -> void:
	## pelvis + leg_near only: the hip seam without the arm/torso or inter-leg gaps
	for p: CharacterPart in c.parts.values():
		c.set_part_visibility(p.id, p.id == "pelvis" or p.id == "leg_near")
	await _cap(file)
	for p: CharacterPart in c.parts.values():
		c.set_part_visibility(p.id, true)


func _render_set(prefix: String) -> void:
	## renders every variant of the current pose
	var mc: MeshCharacter = chars["mesh_v11"]
	var v1: MeshCharacter = chars["mesh_v1"]
	_show("rigid_v2")
	await _cap(prefix + "_rigid_v2.png")
	await _seam_cap(chars["rigid_v2"], prefix + "_rigid_v2_seam.png")
	_show("mesh_v1")
	var pose1 := v1.pose.capture_pose()
	v1.set_render_mode("mesh_bound_single")          # set_render_mode resets the pose -> re-apply
	v1.pose.apply_pose(pose1)
	await _cap(prefix + "_mesh_v1_A.png")
	await _seam_cap(v1, prefix + "_mesh_v1_A_seam.png")
	v1.set_render_mode("mesh_smoke_hip_coordinated")   # same TEMPORARY field on the accepted v1 mesh (BEFORE, group B)
	v1.pose.apply_pose(pose1)
	await _cap(prefix + "_mesh_v1_B.png")
	await _seam_cap(v1, prefix + "_mesh_v1_B_seam.png")
	for g: Array in [["A", "mesh_bound_single"], ["B", "mesh_smoke_hip_coordinated"]]:
		var pose := mc.pose.capture_pose()
		mc.set_render_mode(g[1])
		mc.pose.apply_pose(pose)
		_show("mesh_v11")
		var part := mc.get_part("leg_near")
		part.set_renderer_texture(v3_tex)
		await _cap("%s_mesh_v11_%s.png" % [prefix, g[0]])
		await _seam_cap(mc, "%s_mesh_v11_%s_seam.png" % [prefix, g[0]])
		part.set_renderer_texture(norm_tex)
		await _cap("%s_mesh_v11_%s_rawn.png" % [prefix, g[0]])
		part.set_renderer_texture(tint_tex)
		await _cap("%s_mesh_v11_%s_tint.png" % [prefix, g[0]])
		part.set_renderer_texture(v3_tex)
		_dump_vertices("%s_%s" % [prefix, g[0]])


func _run() -> void:
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(OUT))
	vp = SubViewport.new()
	vp.size = VP_SIZE
	vp.transparent_bg = true
	vp.disable_3d = true
	vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	root.add_child(vp)
	_make("rigid_v2", "rigid", CDEF_V2, "", "", "")
	_make("mesh_v1", "mesh", CDEF_V2, "res://assets/characters/base/metadata/mesh_definition.json",
		"res://assets/characters/base/metadata/mesh_smoke_test_weights_v1_hip_compare.json", "mesh_bound_single")
	var mc := _make("mesh_v11", "mesh", CDEF_V3, "res://assets/characters/base/metadata/mesh_definition_v1_1.json",
		"res://assets/characters/base/metadata/mesh_smoke_test_weights_v1_1.json", "mesh_bound_single") as MeshCharacter
	# tinted copy of leg_near_v3 (reconstructed hip pixels -> magenta, alpha kept)
	v3_tex = mc.get_part("leg_near").get_renderer_texture()
	var img := Image.load_from_file(ProjectSettings.globalize_path("res://assets/characters/base/parts_completed_v3/leg_near_v3.png"))
	var mask := Image.load_from_file(ProjectSettings.globalize_path("res://assets/characters/base/reconstruction_masks_v3/leg_near/hip_extension_mask.png"))
	img.convert(Image.FORMAT_RGBA8)
	# same CPU-side preparation for both copies (raw PNG + fix_alpha_edges, no mipmaps) so that the ONLY difference
	# between *_rawn and *_tint renders is the colour of the reconstructed pixels
	var raw := img.duplicate() as Image
	raw.fix_alpha_edges()
	norm_tex = ImageTexture.create_from_image(raw)
	var tinted := 0
	for y in img.get_height():
		for x in img.get_width():
			if mask.get_pixel(x, y).r > 0.5:
				var a := img.get_pixel(x, y).a
				img.set_pixel(x, y, Color(1, 0, 1, a))
				tinted += 1
	img.fix_alpha_edges()
	tint_tex = ImageTexture.create_from_image(img)
	manifest["tinted_pixels"] = tinted
	_place(1.0, HIP_AT)
	manifest["viewport"] = {"size": [VP_SIZE.x, VP_SIZE.y], "hip_near_at": [HIP_AT.x, HIP_AT.y], "scale": 1.0}

	# ---- C08 hip probes (thigh_near only; anatomical +: thigh lift / flexion)
	for ang: int in ANGLES:
		_pose({"thigh_near": _anat("thigh_near", float(ang))})
		await _render_set("probe_%+03d" % ang)
	manifest["probes"] = {"bone": "thigh_near", "angles": ANGLES, "soft_deg": [-30, 30], "stress_deg": [-60, 60]}

	# ---- C09 combined poses
	var combos := {
		"thigh_lift": {"thigh_near": _anat("thigh_near", 55.0)},
		"thigh_swing_back": {"thigh_near": _anat("thigh_near", -35.0)},
		"hip_knee": {"thigh_near": _anat("thigh_near", 40.0), "shin_near": _anat("shin_near", 75.0)},
		"hip_ankle": {"thigh_near": _anat("thigh_near", 30.0), "foot_near": _anat("foot_near", 20.0)},
		"run_like": {"thigh_near": _anat("thigh_near", 45.0), "shin_near": _anat("shin_near", 60.0), "thigh_far": _anat("thigh_far", -25.0),
			"shin_far": _anat("shin_far", 35.0), "pelvis": _anat("pelvis", 5.0), "upper_arm_near": _anat("upper_arm_near", -25.0),
			"upper_arm_far": _anat("upper_arm_far", 25.0)},
		"shoot_like": {"thigh_near": _anat("thigh_near", -40.0), "shin_near": _anat("shin_near", 95.0), "foot_near": _anat("foot_near", -15.0),
			"pelvis": _anat("pelvis", -8.0), "spine": _anat("spine", -6.0), "upper_arm_near": _anat("upper_arm_near", 30.0)},
	}
	for k: String in combos.keys():
		_pose(combos[k])
		await _render_set("combo_%s" % k)
	manifest["combined"] = {}
	for k: String in combos.keys():
		var d := {}
		for b: String in (combos[k] as Dictionary).keys():
			d[b] = snappedf(rad_to_deg(float(combos[k][b]["rotation"])) * float((chars["rigid_v2"] as RiggedCharacter).pose.anatomical_sign(b)), 0.01)
		manifest["combined"][k] = d
	_pose({})

	# ---- motion frames (GIFs): rigid_v2 | mesh_v1 A (before) | mesh_v11 B | mesh_v11 B + skeleton
	vp.size = GIF_SIZE
	vp.transparent_bg = false
	var bg := ColorRect.new()
	bg.color = Color(0.93, 0.93, 0.93)
	bg.size = Vector2(GIF_SIZE)
	bg.z_index = RenderingServer.CANVAS_ITEM_Z_MIN
	bg.z_as_relative = false
	vp.add_child(bg)
	_place(GIF_SCALE, GIF_HIP_AT)
	var sdr := SkeletonDebugRenderer.new()
	sdr.attach(mc)
	sdr.line_px = 2.0
	sdr.show_origin = false
	mc.set_render_mode("mesh_smoke_hip_coordinated")
	(chars["mesh_v1"] as MeshCharacter).set_render_mode("mesh_smoke_hip_coordinated")
	for mo: String in ["hip_swing", "combined"]:
		for f in FRAMES:
			var t := float(f) / float(FRAMES)
			var s := sin(TAU * t)
			var c := 0.5 - 0.5 * cos(TAU * t)
			var pose := {}
			if mo == "hip_swing":
				pose = {"thigh_near": _anat("thigh_near", 50.0 * s)}
			else:
				pose = {"thigh_near": _anat("thigh_near", 40.0 * s), "shin_near": _anat("shin_near", 10.0 + 70.0 * c),
					"foot_near": _anat("foot_near", 12.0 * s), "thigh_far": _anat("thigh_far", -25.0 * s),
					"shin_far": _anat("shin_far", 10.0 + 40.0 * (1.0 - c)), "pelvis": _anat("pelvis", 4.0 * s),
					"upper_arm_near": _anat("upper_arm_near", -25.0 * s), "upper_arm_far": _anat("upper_arm_far", 25.0 * s)}
			_pose(pose)
			for panel: Array in [["rigid_v2", false], ["mesh_v1", false], ["mesh_v11", false], ["mesh_v11", true]]:
				_show(panel[0])
				sdr.visible = panel[1]
				await _cap("motion_%s_f%02d_%s%s.png" % [mo, f, panel[0], "_skeleton" if panel[1] else ""])
		manifest["motions"][mo] = {"frames": FRAMES, "panels": ["rigid V2 (Module 04)", "mesh v1 + same hip-coordinated TEMPORARY weights (Module 05, before)",
			"mesh v1.1 hip-coordinated TEMPORARY weights (Module 05.1)", "mesh v1.1 + skeleton"],
			"amplitude_deg": {"thigh_near": 50 if mo == "hip_swing" else 40}}
	_pose({})
	manifest["godot_version"] = Engine.get_version_info()["string"]
	manifest["adapter"] = RenderingServer.get_video_adapter_name()
	manifest["note"] = "Group B weights are TEMPORARY Module 05.1 test weights (mesh_smoke_test_weights_v1_1.json: hip_coordinated); not production skinning"
	var fo := FileAccess.open(OUT + "hip_manifest.json", FileAccess.WRITE)
	fo.store_string(JSON.stringify(manifest, "  "))
	fo.close()
	fo = FileAccess.open(OUT + "hip_vertices.json", FileAccess.WRITE)
	fo.store_string(JSON.stringify(verts))
	fo.close()
	print("hip probe renders written: tinted px ", tinted)
	quit(0)
