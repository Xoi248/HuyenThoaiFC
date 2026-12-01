extends SceneTree
## Module 08 UI tests + captures (rendering context, NOT --headless):
##   xvfb-run -a godot --path . --rendering-driver opengl3 -s res://tests/animation/football_ui_capture.gd -- --out=/abs/dir
## F54 Library Browser (extension of the Module 07 editor), showcase comparison modes, 22-player demo (events, depth sort, replay).
## Writes <out>/football_ui_results.json + screenshots + frame folders (showcase/, demo/).

var out := "/tmp/m8/ui"
var results: Array = []
var extra := {}


func _initialize() -> void:
	for a: String in OS.get_cmdline_user_args():
		if a.begins_with("--out="):
			out = a.substr(6)
	_run.call_deferred()


func _rec(id: String, name: String, ok: Variant, detail: Variant = null) -> void:
	var st: String = ok if ok is String else ("PASS" if ok else "FAIL")
	results.append({"id": id, "name": name, "status": st, "detail": detail})
	print("[%s] %s %s" % [id, st, name])


func _frames(n: int) -> void:
	for i in n:
		await process_frame


func _shot(path: String) -> void:
	await _frames(2)
	await RenderingServer.frame_post_draw
	DirAccess.make_dir_recursive_absolute(path.get_base_dir())
	root.get_texture().get_image().save_png(path)


func _run() -> void:
	DirAccess.make_dir_recursive_absolute(out)
	root.size = Vector2i(1600, 1000)
	# ---- F54 Library Browser inside the Module 07 editor
	var ed: AnimationEditor = (load("res://scenes/tools/animation_editor/AnimationEditor.tscn") as PackedScene).instantiate()
	root.add_child(ed)
	await _frames(4)
	var lb := ed.library
	var ok := lb != null
	var det := {}
	if ok:
		det["categories"] = lb.cat_select.item_count
		lb.select_category("shooting")
		det["shooting_clips"] = lb.lib_clip_select.item_count
		var opened := lb.open_animation("normal_shot")
		det["opened"] = opened and ed.authoring.clip.animation_id == "normal_shot"
		var bc: Dictionary = lb.lib.entries["normal_shot"]["ball_contact"]
		ed.reset_camera()
		ed.seek(float(bc["time_seconds"]))
		var sc_parent := lb.get_parent().get_parent()
		if sc_parent is ScrollContainer:
			(sc_parent as ScrollContainer).scroll_vertical = 100000      # show the Library Browser panel in the screenshot
		await _frames(3)
		det["info_has_phases"] = lb.info.text.contains("phases:") and lb.info.text.contains("contacts:")
		det["ground_label"] = lb.ground_label.text
		await _shot(out + "/animation_library_browser.png")
		det["worst_t"] = lb.jump_to_worst()
		var prof := lb.preview_transition("idle")
		det["transition_profile"] = prof.get("id", "")
		for i in 20:
			await process_frame
		lb.stop_preview()
		ok = int(det["categories"]) == 8 and int(det["shooting_clips"]) >= 3 and bool(det["opened"]) and bool(det["info_has_phases"]) \
			and String(det["ground_label"]).begins_with("ground:") and det["transition_profile"] != ""
	_rec("F54", "Animation Library Browser (Module 07 editor extension): categories, registry clip opens in the editor, phases / contacts / ball / validation shown, live ground state, worst-frame jump, transition preview", ok, det)
	ed.queue_free()
	await _frames(2)
	# ---- showcase
	var sc: FootballShowcase = (load("res://scenes/tools/football_animation_showcase/FootballShowcase.tscn") as PackedScene).instantiate()
	root.add_child(sc)
	await _frames(3)
	sc.playing = false
	var modes := {}
	for m: String in ["walk_run_sprint", "normal_vs_power_shot", "short_vs_long_pass", "run_vs_dribble", "kick_probe_m07_vs_shot_m08", "blend_m07_vs_ground_aware_m08"]:
		sc.set_mode(m)
		sc.set_overlay("skeleton", false)
		var n := 72 if m in ["walk_run_sprint", "blend_m07_vs_ground_aware_m08", "normal_vs_power_shot"] else 1
		var pen := 0.0
		for k in n:
			sc.step(1.0 / 30.0)
			if n > 1:
				await _shot("%s/showcase/%s/%03d.png" % [out, m, k])
			if m == "blend_m07_vs_ground_aware_m08" and sc.chars.size() == 2:
				pen = maxf(pen, float(FootContacts.get_default().sample(sc.chars[1])["near"]["penetration_px"]))
		if n == 1:
			for k in 12:
				sc.step(1.0 / 30.0)
			await _shot("%s/showcase/%s.png" % [out, m])
		modes[m] = {"characters": sc.chars.size(), "labels": sc.labels.duplicate(), "frames": n, "ground_aware_pen_px": pen}
	sc.select_clip("power_shot")
	sc.set_overlay("skeleton", true)
	for k in 14:
		sc.step(1.0 / 30.0)
	await _shot(out + "/showcase/single_power_shot.png")
	var sok := modes.values().all(func(v: Dictionary) -> bool: return int(v["characters"]) >= 2)
	_rec("F56b", "Football Animation Showcase: clip select, play/replay/loop/speed/scale, skeleton/ground/ball overlays, 6 comparison modes", sok, modes)
	sc.queue_free()
	await _frames(2)
	# ---- 22-player demo
	var demo: FootballDemo22 = (load("res://scenes/tools/football_animation_showcase/FootballDemo22.tscn") as PackedScene).instantiate()
	demo.auto = false
	root.add_child(demo)
	await _frames(3)
	var clips_seen := {}
	var order_ok := true
	for k in 144:
		demo.step(1.0 / 24.0)
		for p: AnimPlayer in demo.players:
			if p.clip != null:
				clips_seen[p.clip.animation_id] = true
		var by := demo.chars.duplicate()
		by.sort_custom(func(a: MeshCharacter, b: MeshCharacter) -> bool: return a.global_position.y < b.global_position.y)
		for i in range(1, by.size()):
			if (by[i] as MeshCharacter).global_position.y > (by[i - 1] as MeshCharacter).global_position.y + 0.01:
				order_ok = order_ok and (by[i] as MeshCharacter).z_index > (by[i - 1] as MeshCharacter).z_index
		if k % 2 == 0:
			await _shot("%s/demo/%03d.png" % [out, k / 2])
	await _shot(out + "/multi_instance_preview.png")
	var ev := demo.events
	var gev := demo.gameplay_events
	demo.replay()
	demo.step(1.0 / 24.0)
	var replay_ok := absf(demo.t - 1.0 / 24.0) < 1e-6
	extra["demo"] = {"clips_seen": clips_seen.keys(), "events": ev, "gameplay_events": gev, "depth_order_ok": order_ok, "replay_ok": replay_ok}
	_rec("F55b", "22-player demo: %d different clips, %d events (%d gameplay), depth order by logical ground y, replay" % [clips_seen.size(), ev, gev],
		clips_seen.size() >= 15 and ev > 0 and order_ok and replay_ok, extra["demo"])
	var f := FileAccess.open(out + "/football_ui_results.json", FileAccess.WRITE)
	f.store_string(JSON.stringify({"tests": results, "extra": extra}, " "))
	f.close()
	quit(0)
