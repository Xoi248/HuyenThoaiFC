extends SceneTree
## Module 07 runtime animation benchmark (rendering context, NOT --headless):
##   xvfb-run -a godot --path . --rendering-driver opengl3 -s res://tests/animation/benchmark_07.gd -- --out=res://.../benchmark_07.json
## Production scene MeshBaseCharacterWeighted_v3.tscn (accepted 06.2 rig, corrective off), 1280x720 viewport, 150 px characters
## (same framing / frame count as the Module 06.2 benchmark so the numbers are comparable on this machine).
## Instances 1 / 11 / 22 x scenarios:
##   rest              no animation system ticking (static accepted rest)
##   procedural_06_2   the Module 06.2 benchmark motion (direct BonePoseController.apply_pose each frame) - in-run baseline
##   one_animation     every instance plays run_cycle_probe, same phase
##   independent       7 different clips, random phase + speed 0.8-1.25 per instance
##   loop              run_cycle at speed 3 (many loop wraps per sample) + event_marker events dispatched
##   blending          crossfade (0.3 s) to another clip every 0.4 s per instance, staggered
## Measures: cold build, clip load (parse+validate+compile, cold vs cached), AnimClip.evaluate cost, bone update
## (AnimPlayer.advance = evaluate + BonePoseController), frame time median / P95, draw calls, nodes, static + video memory.
## llvmpipe (software rasteriser): relative numbers on THIS machine only - never a mobile FPS estimate.

const SCENE := "res://scenes/characters/MeshBaseCharacterWeighted_v3.tscn"
const PROBES := "res://assets/animations/probes/"
const FRAMES := 90
const CLIPS := ["idle_probe", "run_cycle_probe", "kick_probe", "shoulder_swing_probe", "neck_tilt_probe", "knee_bend_probe", "elbow_bend_probe"]
var out_path := "res://tests/animation/results/benchmark_07.json"


func _initialize() -> void:
	for a: String in OS.get_cmdline_user_args():
		if a.begins_with("--out="):
			out_path = a.substr(6)
	_run.call_deferred()


func _pct(a: Array, q: float) -> float:
	if a.is_empty():
		return 0.0
	var s := a.duplicate()
	s.sort()
	return float(s[clampi(int(round(q * (s.size() - 1))), 0, s.size() - 1)])


func _make(parent: Node) -> MeshCharacter:
	var c: MeshCharacter = (load(SCENE) as PackedScene).instantiate()
	parent.add_child(c)
	if c.pose == null:
		c.build_character()
	return c


func _pose_06_2(c: RiggedCharacter, t: float, phase: float) -> void:
	## identical to benchmark_06_1.gd "animated" scenario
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
	var rig := AnimRig.get_default()
	var vp := SubViewport.new()
	vp.size = Vector2i(1280, 720)
	vp.disable_3d = true
	vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	root.add_child(vp)
	var res := {"godot_version": Engine.get_version_info()["string"], "adapter": RenderingServer.get_video_adapter_name(),
		"driver": RenderingServer.get_current_rendering_driver_name(), "frames_per_sample": FRAMES, "cpu_count": OS.get_processor_count(),
		"note": "llvmpipe (software rasteriser): relative numbers on this machine only; NOT a mobile FPS estimate. Windows / mobile: NOT_TESTED",
		"runs": [], "build": {}, "clip_load": {}, "evaluate": {}}
	for i in 30:
		await process_frame
	# ---- build
	var hb := Node2D.new()
	vp.add_child(hb)
	var bt: Array = []
	for i in 6:
		var t0 := Time.get_ticks_usec()
		_make(hb)
		bt.append((Time.get_ticks_usec() - t0) / 1000.0)
	res["build"] = {"first_build_ms": snappedf(bt[0], 0.01), "following_builds_ms_median": snappedf(_pct(bt.slice(1), 0.5), 0.01)}
	hb.queue_free()
	await process_frame
	# ---- clip load: cold (parse + validate + compile) vs cached
	AnimClipLibrary.clear()
	var cold: Array = []
	var t1 := Time.get_ticks_usec()
	for f: String in DirAccess.get_files_at(PROBES):
		if f.ends_with(".json"):
			var ta := Time.get_ticks_usec()
			AnimClipLibrary.get_clip(PROBES + f, rig)
			cold.append({"clip": f, "ms": snappedf((Time.get_ticks_usec() - ta) / 1000.0, 0.001)})
	var cold_total := (Time.get_ticks_usec() - t1) / 1000.0
	var t2 := Time.get_ticks_usec()
	for k in 22:
		for f: String in DirAccess.get_files_at(PROBES):
			if f.ends_with(".json"):
				AnimClipLibrary.get_clip(PROBES + f, rig)
	res["clip_load"] = {"cold_total_ms_11_clips": snappedf(cold_total, 0.01), "per_clip": cold,
		"cached_lookup_ms_per_get": snappedf((Time.get_ticks_usec() - t2) / 1000.0 / (22.0 * 11.0), 0.0001),
		"file_parses": AnimClipLibrary.loads, "cache_entries": AnimClipLibrary.cached_count()}
	# ---- pure evaluation cost (no Bone2D writes)
	var clips: Array[AnimClip] = []
	for cid: String in CLIPS:
		clips.append(AnimClipLibrary.get_clip(PROBES + cid + ".json", rig))
	var te := Time.get_ticks_usec()
	var n_eval := 0
	for k in 2000:
		for c: AnimClip in clips:
			c.evaluate(fmod(float(k) * 0.0137, c.duration))
			n_eval += 1
	res["evaluate"] = {"evaluations": n_eval, "us_per_evaluate": snappedf((Time.get_ticks_usec() - te) / float(n_eval), 0.01)}
	# ---- crowd scenarios
	for n: int in [1, 11, 22]:
		var holder := Node2D.new()
		vp.add_child(holder)
		var nodes0 := Performance.get_monitor(Performance.OBJECT_NODE_COUNT)
		var mem0 := Performance.get_monitor(Performance.MEMORY_STATIC)
		var t0 := Time.get_ticks_usec()
		var crowd: Array[MeshCharacter] = []
		var players: Array[AnimPlayer] = []
		for i in n:
			var c := _make(holder)
			c.set_visual_height(150.0)
			c.position = Vector2(60 + (i % 11) * 112, 260 + int(i / 11.0) * 330)
			crowd.append(c)
			var p := AnimPlayer.new()
			p.auto_process = false
			holder.add_child(p)
			p.setup(c, rig)
			players.append(p)
		var build_ms := (Time.get_ticks_usec() - t0) / 1000.0
		var nodes := Performance.get_monitor(Performance.OBJECT_NODE_COUNT) - nodes0
		var mem_mb := (Performance.get_monitor(Performance.MEMORY_STATIC) - mem0) / 1048576.0
		var rng := RandomNumberGenerator.new()
		for scen: String in ["rest", "procedural_06_2", "one_animation", "independent", "loop", "blending"]:
			rng.seed = 11
			var events := [0]
			for i in n:
				var p := players[i]
				p.reset_to_rest()
				p.stop()
				match scen:
					"one_animation":
						p.play(clips[1])
					"independent", "blending":
						p.play(clips[i % clips.size()])
						p.set_speed(rng.randf_range(0.8, 1.25))
						p.seek(rng.randf() * p.clip.duration)
					"loop":
						p.play(AnimClipLibrary.get_clip(PROBES + "event_marker_probe.json", rig) if i % 2 == 1 else clips[1])
						p.set_speed(3.0)
			var cb := func(_id: String, _t: float, _pl: Variant, _b: Variant) -> void: events[0] += 1
			if scen == "loop":
				for p: AnimPlayer in players:
					p.anim_event.connect(cb)
			for i in 8:
				await process_frame
			var ft: Array = []
			var upd: Array = []
			var draws: Array = []
			var last := Time.get_ticks_usec()
			for f in FRAMES:
				var ta := Time.get_ticks_usec()
				if scen == "procedural_06_2":
					for i in n:
						_pose_06_2(crowd[i], float(f) / 48.0, float(i) / 22.0)
				elif scen != "rest":
					for i in n:
						var p := players[i]
						if scen == "blending" and (f + i * 3) % 12 == 0:
							p.play(clips[(f / 12 + i) % clips.size()], true, 0.3)
						p.advance(1.0 / 30.0)
						if p.state == AnimPlayer.State.FINISHED:
							p.play(p.clip)
				upd.append((Time.get_ticks_usec() - ta) / 1000.0)
				await RenderingServer.frame_post_draw
				var now := Time.get_ticks_usec()
				ft.append((now - last) / 1000.0)
				last = now
				draws.append(Performance.get_monitor(Performance.RENDER_TOTAL_DRAW_CALLS_IN_FRAME))
			if scen == "loop":
				for p: AnimPlayer in players:
					p.anim_event.disconnect(cb)
			res["runs"].append({"instances": n, "scenario": scen, "build_ms": snappedf(build_ms, 0.01),
				"frame_ms_median": snappedf(_pct(ft, 0.5), 0.001), "frame_ms_p95": snappedf(_pct(ft, 0.95), 0.001),
				"bone_update_ms_median": snappedf(_pct(upd, 0.5), 0.001), "bone_update_ms_p95": snappedf(_pct(upd, 0.95), 0.001),
				"draw_calls_median": _pct(draws, 0.5), "node_count": nodes, "static_mem_delta_mb": snappedf(mem_mb, 0.01),
				"video_mem_mb": snappedf(Performance.get_monitor(Performance.RENDER_VIDEO_MEM_USED) / 1048576.0, 0.01),
				"events_dispatched": events[0] if scen == "loop" else null})
			print("n=", n, " ", scen, " frame ", _pct(ft, 0.5), " upd ", _pct(upd, 0.5))
		holder.queue_free()
		await process_frame
	res["static_memory_mb_end"] = snappedf(Performance.get_monitor(Performance.MEMORY_STATIC) / 1048576.0, 0.01)
	var f := FileAccess.open(out_path, FileAccess.WRITE)
	f.store_string(JSON.stringify(res, " "))
	f.close()
	quit(0)
