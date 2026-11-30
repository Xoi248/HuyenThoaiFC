extends SceneTree
## Module 05 rendering (needs a rendering context, NOT --headless):
##   godot --path . --rendering-driver opengl3 -s res://tests/auto_mesh/render_validation.gd
## Same setup as Module 04 S23: 1254x1254 transparent viewport, Character Origin at its source pixel, scale 1,
## project import settings, VisualRoot filter linear_with_mipmaps, debug off.
## Outputs in res://tests/auto_mesh/results/render/ (+ json of CPU-skinned vertices for M21/M22).

var CDEF := "res://assets/characters/base/metadata/character_definition.json"
var OUT := "res://tests/auto_mesh/results/render/"
const SRC := Vector2i(1254, 1254)
const GEO_SHADER := "shader_type canvas_item;\nvoid fragment() { COLOR = vec4(1.0); }\n"

var info := {}
var geo_mat: ShaderMaterial


func _initialize() -> void:
	_run.call_deferred()


func _cap(vp: SubViewport, file: String) -> void:
	for i in 3:
		await process_frame
	await RenderingServer.frame_post_draw
	vp.get_texture().get_image().save_png(OUT + file)


func _vp(size: Vector2i, transparent: bool) -> SubViewport:
	var vp := SubViewport.new()
	vp.size = size
	vp.transparent_bg = transparent
	vp.disable_3d = true
	vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	root.add_child(vp)
	return vp


func _bg(vp: SubViewport, c: Color) -> void:
	var b := ColorRect.new()
	b.color = c
	b.size = Vector2(vp.size)
	b.z_index = RenderingServer.CANVAS_ITEM_Z_MIN
	b.z_as_relative = false
	vp.add_child(b)


func _make(parent: Node, cls: String, mode: String = "mesh_bound_single") -> RiggedCharacter:
	var c: RiggedCharacter
	if cls == "mesh":
		c = MeshTestConfig.make_mesh_character(mode)
	else:
		c = RiggedCharacter.new()
	c.build_on_ready = false
	parent.add_child(c)
	c.load_definition(CDEF)
	c.build_character()
	return c


func _solo(c: RiggedCharacter, pid: String) -> void:
	for p: CharacterPart in c.parts.values():
		c.set_part_visibility(p.id, p.id == pid)


func _all_visible(c: RiggedCharacter) -> void:
	for p: CharacterPart in c.parts.values():
		c.set_part_visibility(p.id, true)


func _run() -> void:
	MeshTestConfig.init_from_args()
	CDEF = MeshTestConfig.cdef
	OUT = MeshTestConfig.results + "render/"
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(OUT))
	info = {"godot_version": Engine.get_version_info()["string"], "rendering_method": RenderingServer.get_current_rendering_method(),
		"rendering_driver": RenderingServer.get_current_rendering_driver_name(), "adapter": RenderingServer.get_video_adapter_name()}
	geo_mat = ShaderMaterial.new()
	var sh := Shader.new()
	sh.code = GEO_SHADER
	geo_mat.shader = sh

	# ---- M24 full rest render (hybrid: 7 Polygon2D bound single-bone + 3 Sprite2D) + static mesh_rest mode
	var vp := _vp(SRC, true)
	var mc := _make(vp, "mesh") as MeshCharacter
	mc.position = mc.definition.origin
	info["rest"] = {"renderer": mc.mesh_builder.validate_renderer(mc), "debug_children": mc.debug_root.get_child_count()}
	await _cap(vp, "mesh_rest_render.png")
	mc.set_render_mode("mesh_rest")
	await _cap(vp, "mesh_rest_render_static_mode.png")
	mc.set_render_mode("mesh_bound_single")
	# ---- M23 per-part, mesh vs rigid, same coordinates
	var rc := _make(vp, "rigid")
	rc.position = rc.definition.origin
	rc.visible = false
	for pid: String in mc.mesh_builder.definition.meshes.keys():
		mc.visible = true
		rc.visible = false
		_solo(mc, pid)
		await _cap(vp, "part_mesh_%s.png" % pid)
		mc.visible = false
		rc.visible = true
		_solo(rc, pid)
		await _cap(vp, "part_rigid_%s.png" % pid)
	_all_visible(mc)
	_all_visible(rc)
	# ---- M20 single-bone binding vs rigid sprite under a rotated bone (render)
	var m20 := {"upper_arm_near": ["arm_near", 0.5], "upper_arm_far": ["arm_far", -0.5], "thigh_near": ["leg_near", -0.6],
		"thigh_far": ["leg_far", 0.5], "chest": ["torso", 0.25], "pelvis": ["pelvis", 0.2], "neck": ["neck", 0.2]}
	for bid: String in m20.keys():
		var pid: String = m20[bid][0]
		for c: RiggedCharacter in [mc, rc]:
			c.reset_to_rest_pose()
			c.pose.set_bone_rotation_delta(bid, float(m20[bid][1]))
			_solo(c, pid)
		mc.visible = true
		rc.visible = false
		await _cap(vp, "m20_%s_mesh.png" % pid)
		mc.visible = false
		rc.visible = true
		await _cap(vp, "m20_%s_rigid.png" % pid)
	for c: RiggedCharacter in [mc, rc]:
		c.reset_to_rest_pose()
		_all_visible(c)
	rc.visible = false
	mc.visible = true
	# ---- M21 / M22 two-bone smoke deformation: textured + flat geometry render + CPU-skinned vertices
	mc.set_render_mode("mesh_smoke_two_bone")
	var cases := {"arm_near": "forearm_near", "leg_near": "shin_near", "arm_far": "forearm_far", "leg_far": "shin_far"}
	var skin := {}
	for pid: String in cases.keys():
		var bid: String = cases[pid]
		_solo(mc, pid)
		for ang: int in [0, 15, 30, 45, 60, 90]:
			mc.reset_to_rest_pose()             # also restores default part visibility -> solo AFTER the reset
			_solo(mc, pid)
			mc.pose.set_bone_rotation_delta(bid, deg_to_rad(ang) * mc.pose.anatomical_sign(bid))
			var pg := mc.mesh_builder.get_mesh_renderer(pid)
			pg.material = null
			await _cap(vp, "m2x_%s_%02d_tex.png" % [pid, ang])
			pg.material = geo_mat
			await _cap(vp, "m2x_%s_%02d_geo.png" % [pid, ang])
			pg.material = null
			var V := MeshDebugRenderer.deformed_character_vertices(mc, pg)
			var arr := []
			for v in V:
				arr.append([v.x + mc.definition.origin.x, v.y + mc.definition.origin.y])      # source/viewport space
			skin["%s_%02d" % [pid, ang]] = {"vertices_viewport": arr, "bone": bid, "angle_deg": ang,
				"wrist_or_ankle": _to_vp(mc, mc.pose.get_joint_character_position("wrist_near" if pid == "arm_near" else ("wrist_far" if pid == "arm_far" else ("ankle_near" if pid == "leg_near" else "ankle_far"))))}
		_all_visible(mc)
	mc.reset_to_rest_pose()
	mc.set_render_mode("mesh_bound_single")
	var fs := FileAccess.open(OUT + "m2x_cpu_skinning.json", FileAccess.WRITE)
	var tris := {}
	for pid: String in cases.keys():
		tris[pid] = mc.mesh_builder.definition.meshes[pid]["triangle_indices"]
	fs.store_string(JSON.stringify({"cases": skin, "triangles": tris}))
	fs.close()
	vp.queue_free()

	# ---- full character mesh + skeleton overlay (Godot debug renderers draw the live Polygon2D arrays)
	var ov := _vp(SRC, false)
	_bg(ov, Color(0.95, 0.95, 0.95))
	var oc := _make(ov, "mesh") as MeshCharacter
	oc.position = oc.definition.origin
	var mdr := MeshDebugRenderer.new()
	mdr.attach(oc)
	mdr.line_px = 1.0
	var sdr := SkeletonDebugRenderer.new()
	sdr.attach(oc)
	sdr.line_px = 3.0
	await _cap(ov, "full_character_mesh_overlay.png")
	oc.pose.apply_pose(SkeletonPoseProbes.to_pose(SkeletonPoseProbes.find("P14"), oc.pose))
	oc.set_render_mode("mesh_smoke_two_bone")
	oc.pose.apply_pose(SkeletonPoseProbes.to_pose(SkeletonPoseProbes.find("P14"), oc.pose))
	await _cap(ov, "full_character_mesh_overlay_P14_two_bone.png")
	ov.queue_free()

	# ---- gameplay scale: rigid (top) vs mesh (bottom)
	var gv := _vp(Vector2i(1000, 640), false)
	_bg(gv, Color(0.18, 0.52, 0.22))
	var x := 60.0
	for h: float in [64.0, 96.0, 128.0, 192.0, 256.0]:
		var r1 := _make(gv, "rigid")
		r1.set_visual_height(h)
		r1.position = Vector2(x + h * 0.25, 300)
		var m1 := _make(gv, "mesh")
		m1.set_visual_height(h)
		m1.position = Vector2(x + h * 0.25, 610)
		x += h * 0.5 + 60.0
	await _cap(gv, "mesh_gameplay_scale_preview.png")
	gv.queue_free()

	# ---- 22 instances: rigid vs mesh (same poses), build + frame time on THIS adapter
	for cls: String in ["rigid", "mesh"]:
		var mv := _vp(Vector2i(1200, 560), false)
		_bg(mv, Color(0.18, 0.52, 0.22))
		var sorter := CharacterDepthSorter.new()
		sorter.auto_sort = false
		mv.add_child(sorter)
		var t0 := Time.get_ticks_usec()
		var crowd: Array[RiggedCharacter] = []
		for i in 22:
			var c := _make(sorter, cls, "mesh_smoke_two_bone")
			c.set_visual_height(96.0)
			c.position = Vector2(60 + (i % 11) * 105, 200 + int(i / 11.0) * 240 + (i % 2) * 30)
			crowd.append(c)
		var build_ms := (Time.get_ticks_usec() - t0) / 1000.0
		var ids := ["P00", "P13", "P14", "P05", "P09", "P01", "P12"]
		for i in crowd.size():
			crowd[i].pose.apply_pose(SkeletonPoseProbes.to_pose(SkeletonPoseProbes.find(ids[i % ids.size()]), crowd[i].pose))
		sorter.sort_now()
		await _cap(mv, "%s_multi_instance_preview.png" % cls)
		var samples: Array[float] = []
		var last := Time.get_ticks_usec()
		for f in 120:
			for i in crowd.size():
				var ph := f * 0.2 + i
				crowd[i].pose.set_bone_rotation_delta("forearm_near", -0.6 - 0.5 * sin(ph))
				crowd[i].pose.set_bone_rotation_delta("shin_near", 0.6 + 0.5 * sin(ph))
				crowd[i].pose.set_bone_rotation_delta("thigh_far", 0.3 * sin(ph))
			sorter.sort_now()
			await process_frame
			var now := Time.get_ticks_usec()
			samples.append((now - last) / 1000.0)
			last = now
		samples.sort()
		var verts := 0
		var nodes := 0
		for c: RiggedCharacter in crowd:
			nodes += c.find_children("*", "", true, false).size() + 1
			if c is MeshCharacter:
				verts += (c as MeshCharacter).mesh_builder.get_vertex_count()
		info["multi_%s" % cls] = {"instances": 22, "build_ms": build_ms, "frame_ms_median": samples[samples.size() / 2],
			"frame_ms_p95": samples[int(samples.size() * 0.95)], "mesh_vertices": verts, "nodes": nodes,
			"draw_calls_2d": RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TOTAL_DRAW_CALLS_IN_FRAME),
			"video_mem_bytes": RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_VIDEO_MEM_USED)}
		mv.queue_free()
	info["note"] = "frame times / draw calls measured on the adapter above (llvmpipe = software GL); not an Android/iOS number"
	var f2 := FileAccess.open(OUT + "mesh_render_info.json", FileAccess.WRITE)
	f2.store_string(JSON.stringify(info, "  "))
	f2.close()
	print(JSON.stringify(info).left(1500))
	quit(0)


func _to_vp(c: RiggedCharacter, char_p: Vector2) -> Array:
	return [char_p.x + c.definition.origin.x, char_p.y + c.definition.origin.y]
