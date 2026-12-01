extends SceneTree
## Module 07 render suite (rendering context, NOT --headless):
##   xvfb-run -a godot --path . --rendering-driver opengl3 -s res://tests/animation/render_suite.gd -- --out=/abs/dir
## Godot draws every character pixel (production scene MeshBaseCharacterWeighted_v3.tscn, accepted rig, corrective off).
## Python (tools/animation_authoring/review_images.py) only composes / labels / overlays these frames using the joint and
## IK-target coordinates written to <out>/render_meta.json (viewport pixels).
## Jobs: fk, ik_arm, ik_leg, interp, probes (contact sheet), gameplay_scale, rest regression, GIF frame sequences
## (arm_ik, leg_ik, idle, run_cycle, kick, blend_transition, multi_instance).

const SCENE := "res://scenes/characters/MeshBaseCharacterWeighted_v3.tscn"
const POSES := "res://assets/animations/poses/"
const PROBES := "res://assets/animations/probes/"
var OUT := "/tmp/m7/render"
var rig: AnimRig
var meta := {"jobs": {}}


func _initialize() -> void:
	for a: String in OS.get_cmdline_user_args():
		if a.begins_with("--out="):
			OUT = a.substr(6)
	_run.call_deferred()


func _vp(w: int, h: int, bg: Variant) -> SubViewport:
	var vp := SubViewport.new()
	vp.size = Vector2i(w, h)
	vp.disable_3d = true
	vp.transparent_bg = bg == null
	vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	root.add_child(vp)
	if bg != null:
		var r := ColorRect.new()
		r.color = bg
		r.size = Vector2(w, h)
		r.z_index = RenderingServer.CANVAS_ITEM_Z_MIN
		r.z_as_relative = false
		vp.add_child(r)
	return vp


func _char(parent: Node, sc: float, pos: Vector2) -> MeshCharacter:
	var c: MeshCharacter = (load(SCENE) as PackedScene).instantiate()
	parent.add_child(c)
	if c.pose == null:
		c.build_character()
	c.scale = Vector2.ONE * sc
	c.position = pos
	return c


func _player(parent: Node, c: MeshCharacter) -> AnimPlayer:
	var p := AnimPlayer.new()
	p.auto_process = false
	parent.add_child(p)
	p.setup(c, rig)
	return p


func _pose_clip(rot: Dictionary, root_px: Variant = null) -> AnimClip:
	var tr := {}
	for b: Variant in rot.keys():
		tr[String(b)] = {"rotation_delta_degrees": [{"time_seconds": 0.0, "value": float(rot[b])}]}
	if root_px != null:
		tr["root"] = {"position_delta_px": [{"time_seconds": 0.0, "value": [float(root_px[0]), float(root_px[1])]}]}
	return AnimClip.from_dict({"schema": "huyen_thoai_fc.animation_clip", "schema_version": 1, "animation_id": "pose", "rig_family_id": rig.rig_family_id(),
		"duration_seconds": 1.0, "authoring_fps": 30, "loop_mode": "once", "tracks": tr, "events": []})


func _show(p: AnimPlayer, rot: Dictionary, root_px: Variant = null) -> void:
	p.play(_pose_clip(rot, root_px))
	p.pause()
	p.seek(0.0)


func _xf(c: MeshCharacter) -> Transform2D:
	return c.visual_root.get_global_transform() if c.visual_root != null else c.get_global_transform()


func _joints(c: MeshCharacter, rot: Dictionary, pos: Dictionary) -> Dictionary:
	var g := rig.joint_positions(rot, pos)
	var xf := _xf(c)
	var o := {}
	for b: String in rig.bones:
		var s: Vector2 = xf * (g[b]["start"] as Vector2)
		var e: Vector2 = xf * (g[b]["end"] as Vector2)
		o[b] = [s.x, s.y, e.x, e.y]
	return o


func _cap(vp: SubViewport, file: String) -> void:
	for i in 2:
		await process_frame
	await RenderingServer.frame_post_draw
	DirAccess.make_dir_recursive_absolute((OUT + "/" + file).get_base_dir())
	vp.get_texture().get_image().save_png(OUT + "/" + file)


func _v2(v: Vector2) -> Array:
	return [v.x, v.y]


func _run() -> void:
	rig = AnimRig.get_default()
	DirAccess.make_dir_recursive_absolute(OUT)
	await _fk()
	await _ik("arm", ["arm_near", "arm_far"], {"upper_arm_near": -10.0, "forearm_near": -70.0}, {"upper_arm_far": -25.0, "forearm_far": -60.0})
	await _ik("leg", ["leg_near", "leg_far"], {"thigh_near": -25.0, "shin_near": 60.0}, {"thigh_far": 20.0, "shin_far": 40.0})
	await _interp()
	await _probes()
	await _gameplay_scale()
	await _rest()
	await _gif_ik("arm_ik", "arm_near")
	await _gif_ik("leg_ik", "leg_far")
	for pid: String in ["idle_probe", "run_cycle_probe", "kick_probe"]:
		await _gif_clip(pid)
	await _gif_blend()
	await _gif_multi()
	var f := FileAccess.open(OUT + "/render_meta.json", FileAccess.WRITE)
	f.store_string(JSON.stringify(meta, " "))
	f.close()
	print("render suite done -> ", OUT)
	quit(0)


func _fk() -> void:
	var vp := _vp(360, 520, Color(0.16, 0.17, 0.19))
	var c := _char(vp, 0.36, Vector2(180, 495))
	var p := _player(vp, c)
	var out := []
	for pid: String in ["rest", "arm_bend", "knee_bend", "running_anticipation", "running_stride", "shooting_anticipation"]:
		var pf := AnimAuthoring.read_pose(POSES + pid + ".json")
		var rot: Dictionary = pf.get("rotation_delta_degrees", {})
		var pos: Dictionary = pf.get("position_delta_px", {})
		_show(p, rot, pos.get("root"))
		await _cap(vp, "fk/%s.png" % pid)
		var cls := rig.classify_pose(rot)
		out.append({"pose": pid, "file": "fk/%s.png" % pid, "joints": _joints(c, rot, pos), "rotation": rot, "classification": cls})
	meta["jobs"]["fk"] = out
	vp.queue_free()


func _ik(kind: String, chains: Array, near_pose: Dictionary, far_pose: Dictionary) -> void:
	## per chain: reachable natural / reachable reverse / unreachable (straightened, no stretch) / clamped to production limits
	var zoom := 0.55
	var vp := _vp(420, 460, Color(0.16, 0.17, 0.19))
	var c := _char(vp, zoom, Vector2.ZERO)
	var p := _player(vp, c)
	var out := []
	for ch: String in chains:
		var src: Dictionary = near_pose if ch.ends_with("near") else far_pose
		var ids: Array = AnimRig.IK_CHAINS[ch]
		var en := String(ids[2])
		var up := String(ids[0])
		var rest_g := rig.joint_positions({}, {})
		var anchor: Vector2 = rest_g[up]["start"]
		c.position = Vector2(210, 215 if kind == "arm" else 90) - anchor * zoom
		var tgt: Vector2 = rig.joint_positions(src, {})[en]["start"]
		var reach: float = (rest_g[up]["start"] as Vector2).distance_to(rest_g[String(ids[1])]["start"]) + (rest_g[String(ids[1])]["start"] as Vector2).distance_to(rest_g[en]["start"])
		var far_t: Vector2 = anchor + (tgt - anchor).normalized() * reach * 1.35
		var cases := [["reachable_natural", tgt, "natural", true], ["reachable_reverse", tgt, "reverse", false],
			["unreachable", far_t, "natural", true], ["clamped_limits", anchor + (tgt - anchor).rotated(1.2 if kind == "arm" else -0.9), "natural", true]]
		for cs: Array in cases:
			var r := TwoBoneIK.solve(rig, ch, cs[1], {}, {}, String(cs[2]), bool(cs[3]))
			_show(p, r["rotation"])
			var name := "ik_%s/%s__%s.png" % [kind, ch, cs[0]]
			await _cap(vp, name)
			out.append({"chain": ch, "case": cs[0], "file": name, "target_screen": _v2(_xf(c) * (cs[1] as Vector2)),
				"effector_screen": _v2(_xf(c) * (r["effector"] as Vector2)), "reachable": r["reachable"], "error_px": r["error_px"],
				"clamped": r["clamped"], "bend": cs[2], "rotation": r["rotation"], "joints": _joints(c, r["rotation"], {})})
	meta["jobs"]["ik_" + kind] = out
	vp.queue_free()


func _interp() -> void:
	var vp := _vp(300, 300, Color(0.16, 0.17, 0.19))
	var c := _char(vp, 0.6, Vector2.ZERO)
	var anchor: Vector2 = rig.joint_positions({}, {})["upper_arm_near"]["start"]
	c.position = Vector2(170, 90) - anchor * 0.6
	var p := _player(vp, c)
	var out := {"times": [], "rows": {}, "curves": {}}
	for mode: String in ["step", "linear", "smooth"]:
		var clip := AnimClip.from_dict({"schema": "huyen_thoai_fc.animation_clip", "schema_version": 1, "animation_id": "interp_" + mode,
			"rig_family_id": rig.rig_family_id(), "duration_seconds": 1.0, "authoring_fps": 30, "loop_mode": "once", "events": [],
			"tracks": {"forearm_near": {"rotation_delta_degrees": [{"time_seconds": 0.0, "value": 0.0, "interpolation": mode},
				{"time_seconds": 0.5, "value": -90.0, "interpolation": mode}, {"time_seconds": 1.0, "value": -20.0, "interpolation": mode}]}}})
		p.play(clip)
		p.pause()
		var files := []
		for i in 9:
			var t := float(i) / 8.0
			p.seek(t)
			var name := "interp/%s_%d.png" % [mode, i]
			await _cap(vp, name)
			files.append(name)
			if mode == "step":
				out["times"].append(t)
		out["rows"][mode] = files
		var cv := []
		for i in 201:
			cv.append(float((clip.evaluate(float(i) / 200.0)["rotation"] as Dictionary).get("forearm_near", 0.0)))
		out["curves"][mode] = cv
	meta["jobs"]["interp"] = out
	vp.queue_free()


func _probes() -> void:
	var vp := _vp(220, 330, Color(0.16, 0.17, 0.19))
	var c := _char(vp, 0.24, Vector2(110, 312))
	var gl := Line2D.new()
	gl.points = PackedVector2Array([Vector2(0, 312), Vector2(220, 312)])
	gl.width = 1.0
	gl.default_color = Color(1, 1, 1, 0.4)
	vp.add_child(gl)
	var p := _player(vp, c)
	var out := {}
	var files := DirAccess.get_files_at(PROBES)
	files.sort()
	for f: String in files:
		if not f.ends_with(".json"):
			continue
		var clip := AnimClip.load_file(PROBES + f)
		p.play(clip)
		p.pause()
		var row := []
		for i in 6:
			var t := clip.duration * float(i) / (6.0 if clip.looping else 5.0)
			p.seek(t)
			var name := "probes/%s_%d.png" % [clip.animation_id, i]
			await _cap(vp, name)
			row.append({"file": name, "t": t})
		out[clip.animation_id] = {"frames": row, "duration": clip.duration, "loop": clip.looping, "quality_status": clip.data.get("quality_status", "")}
	meta["jobs"]["probes"] = out
	vp.queue_free()


func _gameplay_scale() -> void:
	## character heights 220 / 140 / 96 / 64 px on a pitch-green background, running different probes (gameplay readability)
	var vp := _vp(1000, 300, Color(0.20, 0.42, 0.22))
	var clips := ["idle_probe", "run_cycle_probe", "kick_probe", "shoulder_swing_probe"]
	var heights := [220.0, 140.0, 96.0, 64.0]
	var xs := [130.0, 380.0, 600.0, 800.0]
	var players := []
	var out := []
	for i in 4:
		var sc: float = heights[i] / 1170.0
		var c := _char(vp, sc, Vector2(xs[i], 270))
		var p := _player(vp, c)
		var clip := AnimClip.load_file(PROBES + clips[i] + ".json")
		p.play(clip)
		p.pause()
		p.seek(clip.duration * 0.3)
		players.append(p)
		out.append({"height_px": heights[i], "x": xs[i], "clip": clips[i]})
		var c2 := _char(vp, sc, Vector2(xs[i] + heights[i] * 0.45, 270))
		var p2 := _player(vp, c2)
		var clip2 := AnimClip.load_file(PROBES + "run_cycle_probe.json")
		p2.play(clip2)
		p2.pause()
		p2.seek(0.5)
	await _cap(vp, "gameplay_scale.png")
	meta["jobs"]["gameplay_scale"] = out
	vp.queue_free()


func _rest() -> void:
	## the 06.2 rest framing (1254x1254, transparent, character at definition origin, scale 1):
	##   direct = freshly built production character, no animation system
	##   runtime = AnimPlayer: run_cycle 1.37 s -> kick -> rest_probe (seek 0) -> stop
	##   reset = AnimPlayer.reset_to_rest() after a kick pose
	var vp := _vp(1254, 1254, null)
	var c := _char(vp, 1.0, Vector2.ZERO)
	c.position = c.definition.origin
	await _cap(vp, "rest/direct.png")
	var p := _player(vp, c)
	p.play(AnimClip.load_file(PROBES + "run_cycle_probe.json"))
	for i in 41:
		p.advance(1.0 / 30.0)
	p.play(AnimClip.load_file(PROBES + "kick_probe.json"), true, 0.2)
	for i in 20:
		p.advance(1.0 / 30.0)
	p.play(AnimClip.load_file(PROBES + "rest_probe.json"))
	p.pause()
	p.seek(0.0)
	await _cap(vp, "rest/runtime_rest_probe.png")
	p.play(AnimClip.load_file(PROBES + "kick_probe.json"))
	for i in 15:
		p.advance(1.0 / 30.0)
	p.reset_to_rest()
	await _cap(vp, "rest/runtime_reset.png")
	meta["jobs"]["rest"] = {"files": ["rest/direct.png", "rest/runtime_rest_probe.png", "rest/runtime_reset.png"],
		"reference_06_2": "tests/deformation_refine/results/rest_render/rest__v13__tex.png", "origin": _v2(c.definition.origin)}
	vp.queue_free()


func _gif_ik(name: String, ch: String) -> void:
	## live IK each frame: target moves on a closed path (part of it beyond reach), natural bend, production clamp on
	var arm := ch.begins_with("arm")
	var zoom := 0.55
	var vp := _vp(400, 440, Color(0.16, 0.17, 0.19))
	var c := _char(vp, zoom, Vector2.ZERO)
	var ids: Array = AnimRig.IK_CHAINS[ch]
	var g0 := rig.joint_positions({}, {})
	var anchor: Vector2 = g0[String(ids[0])]["start"]
	c.position = Vector2(200, 200 if arm else 80) - anchor * zoom
	var p := _player(vp, c)
	var reach: float = (g0[String(ids[0])]["start"] as Vector2).distance_to(g0[String(ids[1])]["start"]) + (g0[String(ids[1])]["start"] as Vector2).distance_to(g0[String(ids[2])]["start"])
	var frames := []
	var prev := {}
	for i in 48:
		var a := TAU * float(i) / 48.0
		# target = FK end of a smooth production-range pose loop (always reachable by construction); frames 10-14 push it
		# 12 % beyond the chain reach along the shoulder/hip ray -> reachable=false, chain straightens, no stretching
		var src := {String(ids[0]): -10.0 + 18.0 * sin(a), String(ids[1]): -50.0 - 35.0 * cos(a)} if arm else \
			{String(ids[0]): -5.0 - 22.0 * sin(a), String(ids[1]): 45.0 + 40.0 * cos(a)}
		var tgt: Vector2 = rig.joint_positions(src, {})[String(ids[2])]["start"]
		if i >= 10 and i <= 14:
			tgt = anchor + (tgt - anchor).normalized() * reach * 1.12
		var r := TwoBoneIK.solve(rig, ch, tgt, {}, {}, "natural", true)
		_show(p, r["rotation"])
		var fn := "gif/%s/%03d.png" % [name, i]
		await _cap(vp, fn)
		var jump := 0.0
		for b: Variant in (r["rotation"] as Dictionary).keys():
			if prev.has(b):
				jump = maxf(jump, absf(float(r["rotation"][b]) - float(prev[b])))
		prev = r["rotation"]
		frames.append({"file": fn, "target": _v2(_xf(c) * tgt), "effector": _v2(_xf(c) * (r["effector"] as Vector2)), "reachable": r["reachable"],
			"clamped": r["clamped"], "error_px": r["error_px"], "max_step_deg": jump, "joints": _joints(c, r["rotation"], {})})
	meta["jobs"]["gif_" + name] = {"chain": ch, "frames": frames, "fps": 24}
	vp.queue_free()


func _gif_clip(pid: String) -> void:
	var clip := AnimClip.load_file(PROBES + pid + ".json")
	var vp := _vp(360, 500, Color(0.16, 0.17, 0.19))
	var gy := 478.0
	var c := _char(vp, 0.36, Vector2(180, gy))
	var gl := Line2D.new()
	gl.points = PackedVector2Array([Vector2(0, gy), Vector2(360, gy)])
	gl.width = 1.0
	gl.default_color = Color(1, 1, 1, 0.45)
	vp.add_child(gl)
	var p := _player(vp, c)
	p.record_events = true
	p.play(clip)
	var n := maxi(48, int(ceil(clip.duration * 30.0)) + (0 if clip.looping else 1))
	var frames := []
	var events := []
	p.anim_event.connect(func(id: String, t: float, _pl: Variant, _b: Variant) -> void: events.append({"frame": frames.size(), "event": id, "t": t}))
	p.pause()
	for i in n:
		var t := clip.duration * float(i) / (float(n) if clip.looping else float(n - 1))
		p.seek(t, true)
		var fn := "gif/%s/%03d.png" % [pid, i]
		await _cap(vp, fn)
		frames.append({"file": fn, "t": t})
	meta["jobs"]["gif_" + pid] = {"frames": frames, "fps": 30, "duration": clip.duration, "loop": clip.looping, "events": events}
	vp.queue_free()


func _gif_blend() -> void:
	## runtime crossfade, not the baked probe: idle -> (0.3 s blend) run -> (0.3 s blend) kick, fixed 1/30 s steps
	var vp := _vp(360, 500, Color(0.16, 0.17, 0.19))
	var gy := 478.0
	var c := _char(vp, 0.36, Vector2(180, gy))
	var gl := Line2D.new()
	gl.points = PackedVector2Array([Vector2(0, gy), Vector2(360, gy)])
	gl.width = 1.0
	gl.default_color = Color(1, 1, 1, 0.45)
	vp.add_child(gl)
	var p := _player(vp, c)
	var idle := AnimClip.load_file(PROBES + "idle_probe.json")
	var run := AnimClip.load_file(PROBES + "run_cycle_probe.json")
	var kick := AnimClip.load_file(PROBES + "kick_probe.json")
	p.play(idle)
	var frames := []
	for i in 96:
		if i == 18:
			p.play(run, true, 0.3)
		elif i == 54:
			p.play(kick, true, 0.3)
		var fn := "gif/blend_transition_probe/%03d.png" % i
		await _cap(vp, fn)
		frames.append({"file": fn, "state": p.state_name(), "clip": p.clip.animation_id if p.clip != null else "", "blend": (p.blend_elapsed / p.blend_duration) if p.from_clip != null and p.blend_duration > 0.0 else 1.0})
		p.advance(1.0 / 30.0)
	meta["jobs"]["gif_blend_transition_probe"] = {"frames": frames, "fps": 30, "switches": {"18": "run_cycle_probe (blend 0.3 s)", "54": "kick_probe (blend 0.3 s)"}}
	vp.queue_free()


func _gif_multi() -> void:
	## 22 instances (two 11-player teams), independent players, shared AnimClipLibrary cache, per-instance phase / speed
	var vp := _vp(960, 540, Color(0.20, 0.42, 0.22))
	var clips := ["idle_probe", "run_cycle_probe", "kick_probe", "shoulder_swing_probe", "neck_tilt_probe", "knee_bend_probe", "elbow_bend_probe"]
	var players := []
	var info := []
	var rng := RandomNumberGenerator.new()
	rng.seed = 7
	var sc := 120.0 / 1170.0
	for i in 22:
		var row := i / 6
		var col := i % 6
		var pos := Vector2(90.0 + col * 155.0 + (40.0 if row % 2 == 1 else 0.0), 150.0 + row * 120.0)
		var c := _char(vp, sc, pos)
		if i >= 11:
			c.modulate = Color(0.85, 0.9, 1.15)     # team B tint (visual grouping only)
		var p := _player(vp, c)
		var cid: String = clips[i % clips.size()]
		var clip := AnimClipLibrary.get_clip(PROBES + cid + ".json")
		p.play(clip)
		p.set_speed(rng.randf_range(0.8, 1.25))
		p.seek(rng.randf() * clip.duration)
		players.append(p)
		info.append({"i": i, "clip": cid, "pos": _v2(pos), "speed": p.speed, "team": "A" if i < 11 else "B"})
	var frames := []
	for k in 48:
		var fn := "gif/multi_instance/%03d.png" % k
		await _cap(vp, fn)
		frames.append(fn)
		for p: AnimPlayer in players:
			p.advance(1.0 / 24.0)
			if p.state_name() == "STOPPED" or p.state_name() == "FINISHED":
				p.play(p.clip)
	meta["jobs"]["gif_multi_instance"] = {"frames": frames, "fps": 24, "instances": info, "shared_cache_entries": AnimClipLibrary.cached_count(), "clip_loads": AnimClipLibrary.loads}
	vp.queue_free()
