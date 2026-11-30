extends SceneTree
## S23 + skeleton previews. Needs a rendering context (NOT --headless):
##   godot --path . --rendering-driver opengl3 -s res://tests/auto_skeleton/render_validation.gd
## Same setup as Module 03.1 render_validation.gd: viewport = source size (1254x1254), transparent, scale 1,
## Character Origin at its source pixel, project import settings, VisualRoot filter linear_with_mipmaps, debug off.

const CDEF := "res://assets/characters/base/metadata/character_definition.json"
const OUT := "res://tests/auto_skeleton/results/"


func _initialize() -> void:
	_run.call_deferred()


func _capture(vp: SubViewport, file: String) -> Vector2i:
	for i in 3:
		await process_frame
	await RenderingServer.frame_post_draw
	var img := vp.get_texture().get_image()
	img.save_png(OUT + file)
	print("saved ", file, " ", img.get_size())
	return img.get_size()


func _vp(size: Vector2i, transparent: bool) -> SubViewport:
	var vp := SubViewport.new()
	vp.size = size
	vp.transparent_bg = transparent
	vp.disable_3d = true
	vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	root.add_child(vp)
	return vp


func _rig(parent: Node) -> RiggedCharacter:
	var r := RiggedCharacter.new()
	r.build_on_ready = false
	parent.add_child(r)
	r.load_definition(CDEF)
	r.build_character()
	return r


func _bg(vp: SubViewport, c: Color) -> void:
	var b := ColorRect.new()
	b.color = c
	b.size = Vector2(vp.size)
	b.z_index = RenderingServer.CANVAS_ITEM_Z_MIN
	b.z_as_relative = false
	vp.add_child(b)


func _run() -> void:
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(OUT))
	var info := {"godot_version": Engine.get_version_info()["string"], "rendering_method": RenderingServer.get_current_rendering_method(),
		"rendering_driver": RenderingServer.get_current_rendering_driver_name(), "adapter": RenderingServer.get_video_adapter_name()}
	var src_size := Vector2i(1254, 1254)

	# ---- S23: rigged rest pose, identical setup to Module 03.1 godot_idle_render.png
	var vp := _vp(src_size, true)
	var r := _rig(vp)
	r.position = r.definition.origin
	info["rest_render"] = {"debug_children": r.debug_root.get_child_count(), "validate_skeleton": r.skeleton_generator.validate_skeleton()["passed"],
		"validate_assembly": r.validate_assembly()["passed"], "size": await _capture(vp, "skeleton_idle_render.png")}

	# ---- skeleton previews on the same 1254 canvas (opaque light background)
	vp.transparent_bg = false
	_bg(vp, Color(0.93, 0.93, 0.93))
	var dr := SkeletonDebugRenderer.new()
	dr.attach(r)
	dr.line_px = 4.0
	dr.font_px = 15.0
	dr.veil_alpha = 0.55
	await _capture(vp, "skeleton_overlay.png")
	dr.veil_alpha = 0.0
	r.visual_root.visible = false
	await _capture(vp, "skeleton_only.png")
	dr.show_ids = true
	dr.show_lengths = true
	await _capture(vp, "skeleton_bone_ids.png")
	dr.show_ids = false
	dr.show_lengths = false
	dr.show_axes = true
	dr.show_joints = true
	await _capture(vp, "bone_local_axes.png")
	dr.show_axes = false
	dr.show_landmarks = true
	dr.show_test_pivots = true
	dr.show_ids = true
	r.visual_root.visible = true
	dr.veil_alpha = 0.55
	await _capture(vp, "skeleton_landmarks_runtime.png")
	dr.show_landmarks = false
	dr.show_test_pivots = false
	dr.show_ids = false
	dr.show_limits = true
	await _capture(vp, "skeleton_joint_limits.png")
	vp.queue_free()

	# ---- 22 rigged instances at 96 px, varied poses, CharacterDepthSorter
	var mvp := _vp(Vector2i(1200, 560), false)
	_bg(mvp, Color(0.18, 0.52, 0.22))
	var sorter := CharacterDepthSorter.new()
	sorter.auto_sort = false
	mvp.add_child(sorter)
	var t0 := Time.get_ticks_usec()
	var crowd: Array[RiggedCharacter] = []
	for i in 22:
		var c := _rig(sorter)
		c.set_visual_height(96.0)
		c.position = Vector2(60 + (i % 11) * 105, 200 + int(i / 11.0) * 240 + (i % 2) * 30)
		crowd.append(c)
	var build_ms := (Time.get_ticks_usec() - t0) / 1000.0
	var probe_ids := ["P00", "P13", "P14", "P05", "P09", "P01", "P12"]
	for i in crowd.size():
		var pc := crowd[i].pose
		pc.apply_pose(SkeletonPoseProbes.to_pose(SkeletonPoseProbes.find(probe_ids[i % probe_ids.size()]), pc))
	sorter.sort_now()
	info["multi_instance"] = {"instances": 22, "build_22_ms": build_ms, "size": await _capture(mvp, "skeleton_multi_instance_preview.png")}
	# frame time with all 22 animating (sine on 3 bones each) -- adapter-specific, not a mobile number
	var samples: Array[float] = []
	var last := Time.get_ticks_usec()
	for f in 120:
		for i in crowd.size():
			var ph := f * 0.2 + i
			crowd[i].pose.set_bone_rotation_delta("head", sin(ph) * 0.1)
			crowd[i].pose.set_bone_rotation_delta("thigh_near", sin(ph) * 0.3)
			crowd[i].pose.set_bone_rotation_delta("thigh_far", -sin(ph) * 0.3)
		sorter.sort_now()
		await process_frame
		var now := Time.get_ticks_usec()
		samples.append((now - last) / 1000.0)
		last = now
	samples.sort()
	info["multi_instance_frame_ms"] = {"frames": samples.size(), "median": samples[samples.size() / 2], "p95": samples[int(samples.size() * 0.95)],
		"note": "measured on the adapter above (llvmpipe = software GL); NOT an Android/iOS number"}
	mvp.queue_free()
	var f2 := FileAccess.open(OUT + "skeleton_render_info.json", FileAccess.WRITE)
	f2.store_string(JSON.stringify(info, "  "))
	f2.close()
	print(JSON.stringify(info))
	quit(0)
