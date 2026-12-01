extends SceneTree
## Module 07 - headless Animation CLI (Godot side). Called by tools/animation_authoring/animation_tool.py, usable directly:
##   godot --headless --path . -s res://tools/animation_authoring/godot/anim_cli.gd -- --cmd=validate --clip=<path> --out=<json>
## Commands
##   validate  schema/limits/continuity (AnimValidator) + per-sample GEOMETRY of the real accepted rig (Godot skinning, CPU
##             mirror) + ground contact from the real Bone2D nodes. --subframes=N (default 2)
##   evaluate  per authoring frame: canonical evaluator vs AnimPlayer-driven Bone2D transforms vs pure AnimRig FK (parity)
##   export    Godot Animation resource (.tres) + playback parity of the exported resource (AnimationPlayer) vs AnimPlayer
##   render    PNG frames of the accepted rig playing the clip (needs a display: xvfb-run, not --headless)
##             --frames=N (evenly over the duration, default 48) --size=WxH --scale=s --bg=r,g,b --view=body|ground
##   batch     --manifest=<json {"jobs":[{"cmd":..., "clip":..., "out":...}]}>
## Exit code: 0 = command ran and the result is not REJECTED / not FAIL, 1 = validation failure, 2 = usage / IO error.

const SCENE := "res://scenes/characters/MeshBaseCharacterWeighted_v3.tscn"

var args := {}
var exit_code := 0


func _initialize() -> void:
	for a: String in OS.get_cmdline_user_args():
		if a.begins_with("--") and "=" in a:
			args[a.substr(2, a.find("=") - 2)] = a.substr(a.find("=") + 1)
		elif a.begins_with("--"):
			args[a.substr(2)] = "true"
	_run.call_deferred()


func _abs(p: String) -> String:
	return ProjectSettings.globalize_path(p) if p.begins_with("res://") or p.begins_with("user://") else p


func _res(p: String) -> String:
	## accept absolute paths inside the project too
	var proj := ProjectSettings.globalize_path("res://")
	if p.begins_with(proj):
		return "res://" + p.substr(proj.length())
	return p


func _write(path: String, d: Variant) -> void:
	var ap := _abs(path)
	DirAccess.make_dir_recursive_absolute(ap.get_base_dir())
	var f := FileAccess.open(ap, FileAccess.WRITE)
	f.store_string(JSON.stringify(d, " ", false, true) + "\n")
	f.close()


func _make_character(parent: Node) -> MeshCharacter:
	var c: MeshCharacter = (load(SCENE) as PackedScene).instantiate()
	parent.add_child(c)
	if c.pose == null:
		c.build_character()
	return c


func _run() -> void:
	var cmd := String(args.get("cmd", ""))
	var res := {}
	match cmd:
		"validate":
			res = await cmd_validate(_res(String(args.get("clip", ""))), int(args.get("subframes", "2")))
		"evaluate":
			res = await cmd_evaluate(_res(String(args.get("clip", ""))))
		"export":
			res = await cmd_export(_res(String(args.get("clip", ""))), _res(String(args.get("resource", ""))))
		"render":
			res = await cmd_render(_res(String(args.get("clip", ""))), String(args.get("out_dir", "")))
		"batch":
			res = await cmd_batch(_abs(String(args.get("manifest", ""))))
		_:
			printerr("usage: --cmd=validate|evaluate|export|render|batch ...")
			quit(2)
			return
	if args.has("out"):
		_write(String(args["out"]), res)
	print(JSON.stringify({"cmd": cmd, "status": res.get("status", "?"), "out": args.get("out", "")}))
	quit(exit_code)


func _load(path: String) -> AnimClip:
	var c := AnimClip.load_file(path)
	if c == null:
		exit_code = 2
	return c


# ------------------------------------------------------------------------------------------------ validate
func cmd_validate(path: String, subframes: int) -> Dictionary:
	var clip := _load(path)
	if clip == null:
		return {"status": "REJECTED", "errors": [{"code": "E_READ", "message": "cannot read %s" % path}]}
	var rig := AnimRig.get_default()
	var rep := AnimValidator.validate(clip.data, rig, subframes)
	rep["clip"] = path
	rep["animation_id"] = clip.animation_id
	rep["rig_errors"] = rig.errors
	if rep["status"] == "REJECTED":
		exit_code = 1
		return rep
	var holder := Node2D.new()
	root.add_child(holder)
	var ch := _make_character(holder)
	var player := AnimPlayer.new()
	player.auto_process = false
	holder.add_child(player)
	player.setup(ch, rig)
	var cache := {}
	ch.pose.reset_all_bones()
	AnimValidator.geometry(ch, cache)          # rest reference triangles
	player.play(clip)
	player.pause()
	var ts := AnimValidator.sample_times(clip, subframes)
	var frames := []
	var worst := {"min_area_ratio": 1e9}
	var prod_violations := 0
	var stress_geo := 0
	var ground := _ground_setup(rig)
	for t: float in ts:
		player.seek(t)
		var ev := clip.evaluate(t)
		var cls := rig.classify_pose(ev["rotation"])
		var g := AnimValidator.geometry(ch, cache)
		var gc := _ground_sample(ch, ground)
		var row := {"time_seconds": snappedf(t, 0.000001), "frame": t * float(clip.fps), "class": cls["class"], "inverted": g["inverted"],
			"degenerate": g["degenerate"], "min_area_ratio": snappedf(float(g["min_area_ratio"]), 0.0001),
			"max_edge_stretch": snappedf(float(g["max_edge_stretch"]), 0.0001), "min_edge_stretch": snappedf(float(g["min_edge_stretch"]), 0.0001),
			"worst_triangle": g["worst_triangle"], "ground": gc}
		frames.append(row)
		if int(g["inverted"]) + int(g["degenerate"]) > 0:
			if String(cls["class"]) == "PRODUCTION":
				prod_violations += 1
			else:
				stress_geo += 1
		if float(g["min_area_ratio"]) < float(worst["min_area_ratio"]):
			worst = {"min_area_ratio": float(g["min_area_ratio"]), "time_seconds": t, "triangle": g["worst_triangle"]}
	var contact := _contact_summary(frames, ground)
	rep["geometry"] = {"samples": frames.size(), "production_samples_with_inversion_or_degenerate": prod_violations,
		"stress_samples_with_inversion_or_degenerate": stress_geo, "worst": worst,
		"max_edge_stretch": frames.map(func(f: Dictionary) -> float: return float(f["max_edge_stretch"])).max(),
		"min_area_ratio": float(worst["min_area_ratio"]), "frames": frames}
	rep["ground_contact"] = contact
	if prod_violations > 0:
		(rep["errors"] as Array).append({"code": "E_PRODUCTION_GEOMETRY", "message": "%d production samples with inverted/degenerate triangles" % prod_violations})
		rep["status"] = "REJECTED"
	if float(contact["max_penetration_px"]) > float(ground["penetration_tolerance_px"]):
		(rep["warnings"] as Array).append({"code": "W_GROUND_PENETRATION", "message": "foot below the ground line by %.1f px" % contact["max_penetration_px"]})
		if rep["status"] == "VALIDATED":
			rep["status"] = "NEEDS_REVIEW"
	if rep["status"] == "REJECTED":
		exit_code = 1
	holder.queue_free()
	return rep


func _ground_setup(rig: AnimRig) -> Dictionary:
	var g: Dictionary = rig.profile["ground"]
	var rest := rig.joint_positions({}, {})
	var sides := {}
	for side: String in (g["contact_points"] as Dictionary).keys():
		var low := -1e9
		for b: String in g["contact_points"][side]:
			low = maxf(low, maxf((rest[b]["start"] as Vector2).y, (rest[b]["end"] as Vector2).y))
		sides[side] = {"bones": g["contact_points"][side], "rest_low": low}
	return {"sides": sides, "contact_tolerance_px": float(g["contact_tolerance_px"]), "penetration_tolerance_px": float(g["penetration_tolerance_px"])}


func _ground_sample(ch: MeshCharacter, ground: Dictionary) -> Dictionary:
	var out := {}
	var rig := AnimRig.get_default()
	for side: String in (ground["sides"] as Dictionary).keys():
		var low := Vector2(0, -1e9)
		for b: String in ground["sides"][side]["bones"]:
			var t := ch.get_registry().character_transform(b)
			for p: Vector2 in [t.origin, t * (rig.end_local[b] as Vector2)]:
				if p.y > low.y:
					low = p
		var rl := float(ground["sides"][side]["rest_low"])
		# slide is measured at the ankle (foot bone start): the lowest point can jump between heel and toe
		var ankle := ch.get_registry().character_transform(String(ground["sides"][side]["bones"][0])).origin
		out[side] = {"x": snappedf(ankle.x, 0.001), "y": snappedf(low.y, 0.001), "contact": low.y >= rl - float(ground["contact_tolerance_px"]),
			"penetration_px": snappedf(maxf(0.0, low.y - rl), 0.001), "lift_px": snappedf(maxf(0.0, rl - low.y), 0.001)}
	return out


func _contact_summary(frames: Array, ground: Dictionary) -> Dictionary:
	var out := {"max_penetration_px": 0.0}
	for side: String in (ground["sides"] as Dictionary).keys():
		var contact := 0
		var slide := 0.0
		var run_x := NAN
		var lift := 0.0
		for f: Dictionary in frames:
			var s: Dictionary = f["ground"][side]
			out["max_penetration_px"] = maxf(float(out["max_penetration_px"]), float(s["penetration_px"]))
			lift = maxf(lift, float(s["lift_px"]))
			if bool(s["contact"]):
				contact += 1
				if is_nan(run_x):
					run_x = float(s["x"])
				else:
					slide = maxf(slide, absf(float(s["x"]) - run_x))
			else:
				run_x = NAN
		out[side] = {"contact_samples": contact, "lift_samples": frames.size() - contact, "max_slide_in_contact_px": slide, "max_lift_px": lift}
	return out


# ------------------------------------------------------------------------------------------------ evaluate / parity
func cmd_evaluate(path: String) -> Dictionary:
	var clip := _load(path)
	if clip == null:
		return {"status": "FAIL", "error": "cannot read %s" % path}
	var rig := AnimRig.get_default()
	var holder := Node2D.new()
	root.add_child(holder)
	var ch := _make_character(holder)
	var player := AnimPlayer.new()
	player.auto_process = false
	holder.add_child(player)
	player.setup(ch, rig)
	player.play(clip)
	player.pause()
	var frames := []
	var max_fk := 0.0
	var max_rot := 0.0
	for i in clip.frame_count():
		var t := minf(float(i) / float(clip.fps), clip.duration)
		player.seek(t)
		var ev := clip.evaluate(t)
		var fk := rig.globals(ev["rotation"], ev["position"])
		var bones := {}
		for b: String in rig.bones:
			var bt := ch.get_registry().character_transform(b)
			var ft: Transform2D = fk[b]
			max_fk = maxf(max_fk, maxf(bt.origin.distance_to(ft.origin), (bt * Vector2(100, 0)).distance_to(ft * Vector2(100, 0))))
			var local_delta := rad_to_deg(wrapf(ch.get_bone(b).rotation - float(rig.rest_rot[b]), -PI, PI))
			max_rot = maxf(max_rot, absf(local_delta - float((ev["rotation"] as Dictionary).get(b, 0.0))))
			bones[b] = {"delta_deg": snappedf(float((ev["rotation"] as Dictionary).get(b, 0.0)), 0.000001), "x": snappedf(bt.origin.x, 0.0001),
				"y": snappedf(bt.origin.y, 0.0001), "angle_rad": snappedf(bt.get_rotation(), 0.0000001)}
		frames.append({"frame": i, "time_seconds": t, "bones": bones})
	holder.queue_free()
	var ok := max_fk < 1e-3 and max_rot < 1e-4
	if not ok:
		exit_code = 1
	return {"status": "PASS" if ok else "FAIL", "clip": path, "frames": frames, "max_runtime_vs_fk_px": max_fk, "max_runtime_vs_canonical_deg": max_rot,
		"tolerance": {"px": 1e-3, "deg": 1e-4, "reason": "float32 Transform2D in Bone2D vs float64 evaluation"}}


# ------------------------------------------------------------------------------------------------ export + parity
class EventSink extends Node:
	var got: Array = []
	func on_anim_event(id: Variant, t: Variant, _payload: Variant, _bone: Variant) -> void:
		got.append({"event_id": String(id), "time_seconds": float(t)})


func cmd_export(path: String, out_res: String) -> Dictionary:
	var clip := _load(path)
	if clip == null:
		return {"status": "FAIL", "error": "cannot read %s" % path}
	var rig := AnimRig.get_default()
	var holder := Node2D.new()
	root.add_child(holder)
	var a := _make_character(holder)          # canonical runtime (AnimPlayer)
	var b := _make_character(holder)          # exported resource (AnimationPlayer)
	var pa := AnimPlayer.new()
	pa.auto_process = false
	pa.record_events = true
	holder.add_child(pa)
	pa.setup(a, rig)
	if out_res == "":
		out_res = "res://assets/animations/runtime/%s.tres" % clip.animation_id
	DirAccess.make_dir_recursive_absolute(_abs(out_res).get_base_dir())
	var anim := AnimExporter.to_animation(clip, b)
	var err := ResourceSaver.save(anim, out_res)
	var loaded := ResourceLoader.load(out_res, "", ResourceLoader.CACHE_MODE_IGNORE) as Animation
	var sink := EventSink.new()
	sink.name = AnimExporter.SINK
	b.add_child(sink)
	var ap := AnimationPlayer.new()
	b.add_child(ap)
	ap.root_node = ap.get_path_to(b)
	var lib := AnimationLibrary.new()
	lib.add_animation("clip", loaded)
	ap.add_animation_library("", lib)
	ap.callback_mode_process = AnimationMixer.ANIMATION_CALLBACK_MODE_PROCESS_MANUAL
	ap.callback_mode_method = AnimationMixer.ANIMATION_CALLBACK_MODE_METHOD_IMMEDIATE
	pa.play(clip)
	ap.play("clip")
	ap.seek(0.0, true)
	var max_rot := 0.0
	var max_px := 0.0
	var worst := {}
	var n := clip.frame_count() * 4
	var dt := clip.duration / float(n)
	for i in n + 1:
		var t := minf(float(i) * dt, clip.duration)
		pa.seek(t)
		ap.seek(t, true)
		for bn: String in rig.bones:
			var r1 := a.get_bone(bn).rotation
			var r2 := b.get_bone(bn).rotation
			var d := absf(rad_to_deg(wrapf(r1 - r2, -PI, PI)))
			var p1 := a.get_registry().character_transform(bn) * (rig.end_local[bn] as Vector2)
			var p2 := b.get_registry().character_transform(bn) * (rig.end_local[bn] as Vector2)
			if d > max_rot:
				max_rot = d
				worst = {"bone": bn, "time_seconds": t, "deg": d}
			max_px = maxf(max_px, p1.distance_to(p2))
	# event parity: play both in real time for one pass (+ one loop for loop clips)
	pa.dispatched.clear()
	pa.stop()
	pa.play(clip)
	ap.stop()
	ap.play("clip")
	sink.got.clear()
	var steps := int(ceil((clip.duration * (2.0 if clip.looping else 1.0)) / (1.0 / 60.0)))
	for i in steps:
		pa.advance(1.0 / 60.0)
		ap.advance(1.0 / 60.0)
	var ev_a := pa.dispatched.map(func(e: Dictionary) -> String: return String(e["event_id"]))
	var ev_b := sink.got.map(func(e: Dictionary) -> String: return String(e["event_id"]))
	holder.queue_free()
	var events_match := ev_a == ev_b
	var ok := err == OK and loaded != null and max_rot < 0.5 and max_px < 2.0 and events_match
	if not ok:
		exit_code = 1
	return {"status": "PASS" if ok else "FAIL", "clip": path, "resource": out_res, "events_match": events_match, "save_error": err, "tracks": anim.get_track_count(),
		"bake_fps": 120, "samples": n + 1, "max_rotation_diff_deg": max_rot, "max_bone_end_diff_px": max_px, "worst": worst,
		"tolerance": {"deg": 0.5, "px": 2.0, "reason": "baked linear 120 Hz + key-adjacent samples; smooth segments are curves between samples"},
		"events_animplayer": ev_a, "events_exported": ev_b,
		"events_note": "AnimationPlayer method tracks follow Godot's own dispatch rules (looping wrap included); compare counts per pass"}


# ------------------------------------------------------------------------------------------------ render
func cmd_render(path: String, out_dir: String) -> Dictionary:
	var clip := _load(path)
	if clip == null:
		return {"status": "FAIL", "error": "cannot read %s" % path}
	var rig := AnimRig.get_default()
	var n := int(args.get("frames", "48"))
	var size := String(args.get("size", "300x430")).split("x")
	var sc := float(args.get("scale", "0.33"))
	var bgs := String(args.get("bg", "0.16,0.17,0.19")).split(",")
	var vp := SubViewport.new()
	vp.size = Vector2i(int(size[0]), int(size[1]))
	vp.disable_3d = true
	vp.transparent_bg = false
	vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	root.add_child(vp)
	var bg := ColorRect.new()
	bg.color = Color(float(bgs[0]), float(bgs[1]), float(bgs[2]))
	bg.size = Vector2(vp.size)
	vp.add_child(bg)
	var ch := _make_character(vp)
	ch.scale = Vector2.ONE * sc
	ch.position = Vector2(float(vp.size.x) * 0.5, float(vp.size.y) - 18.0)
	if args.has("ground_line"):
		var gl := Line2D.new()
		gl.points = PackedVector2Array([Vector2(0, ch.position.y), Vector2(vp.size.x, ch.position.y)])
		gl.width = 1.0
		gl.default_color = Color(1, 1, 1, 0.35)
		vp.add_child(gl)
	var player := AnimPlayer.new()
	player.auto_process = false
	vp.add_child(player)
	player.setup(ch, rig)
	player.play(clip)
	player.pause()
	var od := _abs(out_dir)
	DirAccess.make_dir_recursive_absolute(od)
	var files := []
	for i in n:
		var t := clip.duration * float(i) / float(n if clip.looping else maxi(n - 1, 1))
		player.seek(minf(t, clip.duration))
		for k in 2:
			await process_frame
		await RenderingServer.frame_post_draw
		var f := "%s/%s_%03d.png" % [od, clip.animation_id, i]
		vp.get_texture().get_image().save_png(f)
		files.append(f)
	vp.queue_free()
	return {"status": "PASS", "clip": path, "frames": n, "files": files, "size": [vp.size.x, vp.size.y], "scale": sc,
		"sampling": "t = duration * i / frames (loop) or / (frames-1) (once)"}


func cmd_batch(manifest_path: String) -> Dictionary:
	var f := FileAccess.open(manifest_path, FileAccess.READ)
	if f == null:
		exit_code = 2
		return {"status": "FAIL", "error": "cannot read manifest"}
	var m: Dictionary = JSON.parse_string(f.get_as_text())
	var results := []
	var fails := 0
	for j: Dictionary in m["jobs"]:
		var r := {}
		var c := String(j["cmd"])
		var clip := _res(String(j.get("clip", "")))
		if c == "validate":
			r = await cmd_validate(clip, int(j.get("subframes", 2)))
		elif c == "evaluate":
			r = await cmd_evaluate(clip)
		elif c == "export":
			r = await cmd_export(clip, _res(String(j.get("resource", ""))))
		if j.has("out"):
			_write(String(j["out"]), r)
		var st := String(r.get("status", "FAIL"))
		if st in ["REJECTED", "FAIL"]:
			fails += 1
		results.append({"cmd": c, "clip": clip, "status": st, "out": j.get("out", "")})
	exit_code = 1 if fails > 0 else 0
	return {"status": "PASS" if fails == 0 else "FAIL", "jobs": results, "failures": fails}
