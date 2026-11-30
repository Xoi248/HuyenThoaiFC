extends SceneTree
## Module 06 performance benchmark (rendering context, NOT --headless):
##   godot --path . --rendering-driver opengl3 -s res://tests/auto_weights/benchmark.gd
## Renderers: rigid (Module 04) | mesh_bound_single (Module 05) | mesh_smoke_hip_coordinated (05.1 temporary) |
## mesh_bound_production (Module 06). Counts 1 / 11 / 22, static pose and continuous motion (run cycle).
## llvmpipe numbers are CPU-rasteriser numbers: they rank the renderers on THIS machine only, never mobile FPS.

const OUT := "res://tests/auto_weights/results/"
const CDEF := "res://assets/characters/base/metadata/character_definition_v3.json"
const MDEF := "res://assets/characters/base/metadata/mesh_definition_v1_1.json"
const SMOKE := "res://assets/characters/base/metadata/mesh_smoke_test_weights_v1_1.json"
const PROD := "res://assets/characters/base/metadata/skin_weights_definition_v1.json"
const FRAMES := 90


func _initialize() -> void:
	_run.call_deferred()


func _make(parent: Node, mode: String) -> RiggedCharacter:
	var c: RiggedCharacter
	if mode == "rigid":
		c = RiggedCharacter.new()
	else:
		var m := MeshCharacter.new()
		m.render_mode = mode
		m.mesh_definition_path = MDEF
		m.smoke_weights_path = SMOKE
		m.skin_weights_path = PROD if mode == "mesh_bound_production" else ""
		c = m
	c.build_on_ready = false
	parent.add_child(c)
	c.load_definition(CDEF)
	c.build_character()
	return c


func _pct(a: Array, q: float) -> float:
	var s := a.duplicate()
	s.sort()
	return float(s[clampi(int(round(q * (s.size() - 1))), 0, s.size() - 1)])


func _run_pose(c: RiggedCharacter, t: float, phase: float) -> void:
	var s := sin(TAU * (t + phase))
	var k := 0.5 - 0.5 * cos(TAU * (t + phase))
	var p := c.pose
	c.pose.apply_pose({
		"thigh_near": {"rotation": deg_to_rad(29.0 * s) * p.anatomical_sign("thigh_near")},
		"shin_near": {"rotation": deg_to_rad(15.0 + 75.0 * k) * p.anatomical_sign("shin_near")},
		"thigh_far": {"rotation": deg_to_rad(-29.0 * s) * p.anatomical_sign("thigh_far")},
		"shin_far": {"rotation": deg_to_rad(15.0 + 75.0 * (1.0 - k)) * p.anatomical_sign("shin_far")},
		"upper_arm_near": {"rotation": deg_to_rad(-28.0 * s) * p.anatomical_sign("upper_arm_near")},
		"forearm_near": {"rotation": deg_to_rad(75.0) * p.anatomical_sign("forearm_near")},
		"upper_arm_far": {"rotation": deg_to_rad(28.0 * s) * p.anatomical_sign("upper_arm_far")},
		"forearm_far": {"rotation": deg_to_rad(75.0) * p.anatomical_sign("forearm_far")},
		"spine": {"rotation": deg_to_rad(8.0)}})


func _run() -> void:
	var vp := SubViewport.new()
	vp.size = Vector2i(1280, 720)
	vp.disable_3d = true
	vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	root.add_child(vp)
	var res := {"godot_version": Engine.get_version_info()["string"], "adapter": RenderingServer.get_video_adapter_name(),
		"driver": RenderingServer.get_current_rendering_driver_name(), "frames_per_sample": FRAMES,
		"note": "llvmpipe (software rasteriser): relative ranking on this machine only; NOT a mobile FPS estimate", "runs": []}
	for i in 30:                              # warm-up (shader compile, texture upload)
		await process_frame
	for mode: String in ["rigid", "mesh_bound_single", "mesh_smoke_hip_coordinated", "mesh_bound_production"]:
		for n: int in [1, 11, 22]:
			var holder := Node2D.new()
			vp.add_child(holder)
			var nodes0 := Performance.get_monitor(Performance.OBJECT_NODE_COUNT)
			var t0 := Time.get_ticks_usec()
			var crowd: Array[RiggedCharacter] = []
			for i in n:
				var c := _make(holder, mode)
				c.set_visual_height(150.0)
				c.position = Vector2(60 + (i % 11) * 112, 260 + int(i / 11.0) * 330)
				crowd.append(c)
			var build_ms := (Time.get_ticks_usec() - t0) / 1000.0
			var nodes := Performance.get_monitor(Performance.OBJECT_NODE_COUNT) - nodes0
			var verts := 0
			var infl := 0
			var polys := 0
			if mode != "rigid":
				for c: RiggedCharacter in crowd:
					var mc := c as MeshCharacter
					for pid: String in mc.mesh_builder.definition.meshes.keys():
						var pg := mc.mesh_builder.get_mesh_renderer(pid)
						verts += pg.polygon.size()
						polys += 1
						for b in pg.get_bone_count():
							for w in pg.get_bone_weights(b):
								if w > 0.0:
									infl += 1
			for motion: bool in [false, true]:
				for i in 8:
					await process_frame
				var ft: Array = []
				var anim: Array = []
				var draws: Array = []
				var last := Time.get_ticks_usec()
				for f in FRAMES:
					if motion:
						var ta := Time.get_ticks_usec()
						for i in crowd.size():
							_run_pose(crowd[i], float(f) / 48.0, float(i) / 22.0)
						anim.append((Time.get_ticks_usec() - ta) / 1000.0)
					await RenderingServer.frame_post_draw
					var now := Time.get_ticks_usec()
					ft.append((now - last) / 1000.0)
					last = now
					draws.append(Performance.get_monitor(Performance.RENDER_TOTAL_DRAW_CALLS_IN_FRAME))
				res["runs"].append({"renderer": mode, "instances": n, "motion": motion, "build_ms": snappedf(build_ms, 0.01),
					"frame_ms_median": snappedf(_pct(ft, 0.5), 0.001), "frame_ms_p95": snappedf(_pct(ft, 0.95), 0.001),
					"draw_calls_median": _pct(draws, 0.5), "node_count": nodes, "mesh_vertices": verts, "polygon_nodes": polys,
					"active_bone_influences": infl, "animation_update_ms_median": snappedf(_pct(anim, 0.5), 0.001) if motion else 0.0,
					"video_mem_mb": snappedf(Performance.get_monitor(Performance.RENDER_VIDEO_MEM_USED) / 1048576.0, 0.01)})
				print(mode, " n=", n, " motion=", motion, " median ", _pct(ft, 0.5))
			holder.queue_free()
			await process_frame
	var f := FileAccess.open(OUT + "benchmark.json", FileAccess.WRITE)
	f.store_string(JSON.stringify(res, " "))
	f.close()
	quit(0)
