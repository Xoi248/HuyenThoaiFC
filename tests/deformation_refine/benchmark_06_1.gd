extends SceneTree
## Module 06.1 performance benchmark (rendering context, NOT --headless):
##   godot --path . --rendering-driver opengl3 -s res://tests/deformation_refine/benchmark_06_1.gd [-- --out=res://.../benchmark.json]
## Variants: m06 (mesh v1_1 + skin v1, Module 06 production) | v12_w2 (mesh v1_2 + skin v2, Module 06.1)
##           | v12_w2_corrective (+ angle-blend corrective, EXPERIMENTAL, rejected for production - cost only)
## Counts 1 / 11 / 22; scenarios rest (static), animated (run cycle), combined (run + arms + neck + spine, per-instance phase).
## Builds: cold = first build after clearing the shared caches (parse + validation), warm = following builds (cache hits).
## llvmpipe numbers rank the variants on THIS machine only - never a mobile FPS estimate.

const CDEF := "res://assets/characters/base/metadata/character_definition_v3.json"
const MD := "res://assets/characters/base/metadata/"
const FRAMES := 90
var VARIANTS := {
	"m06": {"mdef": "mesh_definition_v1_1.json", "smoke": "mesh_smoke_test_weights_v1_1.json", "weights": "skin_weights_definition_v1.json", "corrective": ""},
	"v12_w2": {"mdef": "mesh_definition_v1_2.json", "smoke": "mesh_smoke_test_weights_v1_2.json", "weights": "skin_weights_definition_v2.json", "corrective": ""},
	"v12_w2_corrective": {"mdef": "mesh_definition_v1_2.json", "smoke": "mesh_smoke_test_weights_v1_2.json", "weights": "skin_weights_definition_v2.json",
		"corrective": "corrective_shapes_definition_v1.json"},
}
var out_path := "res://tests/deformation_refine/results/benchmark.json"


func _initialize() -> void:
	for a: String in OS.get_cmdline_user_args():
		if a.begins_with("--out="):
			out_path = a.substr(6)
		elif a == "--module=06.2":
			# Module 06.2: Module 06 / 06.1 / 06.2 final candidate (character_definition_v4 for v13); corrective not benchmarked (not default)
			VARIANTS = {"m06": VARIANTS["m06"], "v12_w2": VARIANTS["v12_w2"],
				"v13": {"mdef": "mesh_definition_v1_3.json", "smoke": "mesh_smoke_test_weights_v1_3.json", "weights": "skin_weights_definition_v3.json",
					"corrective": "", "cdef": "character_definition_v4.json"}}
	_run.call_deferred()


func _make(parent: Node, v: Dictionary) -> MeshCharacter:
	var m := MeshCharacter.new()
	m.render_mode = "mesh_bound_production"
	m.mesh_definition_path = MD + String(v["mdef"])
	m.smoke_weights_path = MD + String(v["smoke"])
	m.skin_weights_path = MD + String(v["weights"])
	m.corrective_path = (MD + String(v["corrective"])) if String(v["corrective"]) != "" else ""
	m.build_on_ready = false
	parent.add_child(m)
	m.load_definition((MD + String(v["cdef"])) if v.has("cdef") else CDEF)
	if not m.build_character():
		push_error("build failed %s" % [m.mesh_errors])
	return m


func _pct(a: Array, q: float) -> float:
	if a.is_empty():
		return 0.0
	var s := a.duplicate()
	s.sort()
	return float(s[clampi(int(round(q * (s.size() - 1))), 0, s.size() - 1)])


func _pose(c: RiggedCharacter, t: float, phase: float, combined: bool) -> void:
	var s := sin(TAU * (t + phase))
	var k := 0.5 - 0.5 * cos(TAU * (t + phase))
	var p := c.pose
	var d := {
		"thigh_near": {"rotation": deg_to_rad(29.0 * s) * p.anatomical_sign("thigh_near")},
		"shin_near": {"rotation": deg_to_rad(15.0 + 75.0 * k) * p.anatomical_sign("shin_near")},
		"thigh_far": {"rotation": deg_to_rad(-29.0 * s) * p.anatomical_sign("thigh_far")},
		"shin_far": {"rotation": deg_to_rad(15.0 + 75.0 * (1.0 - k)) * p.anatomical_sign("shin_far")},
		"upper_arm_near": {"rotation": deg_to_rad(-28.0 * s) * p.anatomical_sign("upper_arm_near")},
		"forearm_near": {"rotation": deg_to_rad(75.0) * p.anatomical_sign("forearm_near")},
		"upper_arm_far": {"rotation": deg_to_rad(28.0 * s) * p.anatomical_sign("upper_arm_far")},
		"forearm_far": {"rotation": deg_to_rad(75.0) * p.anatomical_sign("forearm_far")},
		"spine": {"rotation": deg_to_rad(8.0)}}
	if combined:
		d["forearm_near"] = {"rotation": deg_to_rad(20.0 + 70.0 * k) * p.anatomical_sign("forearm_near")}
		d["forearm_far"] = {"rotation": deg_to_rad(20.0 + 70.0 * (1.0 - k)) * p.anatomical_sign("forearm_far")}
		d["neck"] = {"rotation": deg_to_rad(-5.0 * s) * p.anatomical_sign("neck")}
		d["head"] = {"rotation": deg_to_rad(8.0 * s) * p.anatomical_sign("head")}
		d["spine"] = {"rotation": deg_to_rad(8.0 + 6.0 * s)}
	c.pose.apply_pose(d)


func _run() -> void:
	var vp := SubViewport.new()
	vp.size = Vector2i(1280, 720)
	vp.disable_3d = true
	vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	root.add_child(vp)
	var res := {"godot_version": Engine.get_version_info()["string"], "adapter": RenderingServer.get_video_adapter_name(),
		"driver": RenderingServer.get_current_rendering_driver_name(), "frames_per_sample": FRAMES,
		"note": "llvmpipe (software rasteriser): relative ranking on this machine only; NOT a mobile FPS estimate", "runs": [], "builds": []}
	for i in 30:
		await process_frame
	for vn: String in VARIANTS.keys():
		var v: Dictionary = VARIANTS[vn]
		# cold vs warm build (shared parse/validation caches cleared first)
		SkinWeightsDefinition.clear_cache()
		MeshDefinition.clear_cache()
		CorrectiveDeformer._def_cache.clear()
		var hb := Node2D.new()
		vp.add_child(hb)
		var times: Array = []
		for i in 6:
			var t0 := Time.get_ticks_usec()
			_make(hb, v)
			times.append((Time.get_ticks_usec() - t0) / 1000.0)
		res["builds"].append({"variant": vn, "cold_build_ms": snappedf(times[0], 0.01), "warm_build_ms_median": snappedf(_pct(times.slice(1), 0.5), 0.01),
			"validation_cache_hits": SkinWeightsDefinition.cache_hits, "validation_cache_misses": SkinWeightsDefinition.cache_misses})
		hb.queue_free()
		await process_frame
		for n: int in [1, 11, 22]:
			var holder := Node2D.new()
			vp.add_child(holder)
			var nodes0 := Performance.get_monitor(Performance.OBJECT_NODE_COUNT)
			var t0 := Time.get_ticks_usec()
			var crowd: Array[MeshCharacter] = []
			for i in n:
				var c := _make(holder, v)
				c.set_visual_height(150.0)
				c.position = Vector2(60 + (i % 11) * 112, 260 + int(i / 11.0) * 330)
				crowd.append(c)
			var build_ms := (Time.get_ticks_usec() - t0) / 1000.0
			var nodes := Performance.get_monitor(Performance.OBJECT_NODE_COUNT) - nodes0
			var verts := 0
			for c: MeshCharacter in crowd:
				for pid: String in c.mesh_builder.definition.meshes.keys():
					verts += c.mesh_builder.get_mesh_renderer(pid).polygon.size()
			for scen: String in ["rest", "animated", "combined"]:
				for c: MeshCharacter in crowd:
					c.reset_to_rest_pose()
				for i in 8:
					await process_frame
				var ft: Array = []
				var anim: Array = []
				var corr: Array = []
				var draws: Array = []
				var last := Time.get_ticks_usec()
				for f in FRAMES:
					if scen != "rest":
						var ta := Time.get_ticks_usec()
						for i in crowd.size():
							_pose(crowd[i], float(f) / 48.0, float(i) / 22.0, scen == "combined")
						var tb := Time.get_ticks_usec()
						for c: MeshCharacter in crowd:
							c.apply_corrective()
						anim.append((tb - ta) / 1000.0)
						corr.append((Time.get_ticks_usec() - tb) / 1000.0)
					await RenderingServer.frame_post_draw
					var now := Time.get_ticks_usec()
					ft.append((now - last) / 1000.0)
					last = now
					draws.append(Performance.get_monitor(Performance.RENDER_TOTAL_DRAW_CALLS_IN_FRAME))
				res["runs"].append({"variant": vn, "instances": n, "scenario": scen, "build_ms": snappedf(build_ms, 0.01),
					"frame_ms_median": snappedf(_pct(ft, 0.5), 0.001), "frame_ms_p95": snappedf(_pct(ft, 0.95), 0.001),
					"draw_calls_median": _pct(draws, 0.5), "node_count": nodes, "mesh_vertices": verts,
					"pose_update_ms_median": snappedf(_pct(anim, 0.5), 0.001), "corrective_update_ms_median": snappedf(_pct(corr, 0.5), 0.001),
					"video_mem_mb": snappedf(Performance.get_monitor(Performance.RENDER_VIDEO_MEM_USED) / 1048576.0, 0.01)})
				print(vn, " n=", n, " ", scen, " median ", _pct(ft, 0.5))
			holder.queue_free()
			await process_frame
	var f := FileAccess.open(out_path, FileAccess.WRITE)
	f.store_string(JSON.stringify(res, " "))
	f.close()
	quit(0)
