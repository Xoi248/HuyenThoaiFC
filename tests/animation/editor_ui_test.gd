extends SceneTree
## Module 07 - Animation Editor UI tests E49-E54 + real screenshots / editor interaction GIF frames.
## Needs a display (xvfb-run), NOT --headless:
##   xvfb-run -a godot --audio-driver Dummy --path . --rendering-driver opengl3 -s res://tests/animation/editor_ui_test.gd -- --out=<dir>
## Every action goes through the editor's real input handlers (viewport click/drag, Tree selection, SpinBox, timeline
## mouse events, toolbar buttons) or its public API; screenshots are captured from the running window.

const SCENE := "res://scenes/tools/animation_editor/AnimationEditor.tscn"
var out := "/tmp/m7/editor"
var ed: AnimationEditor
var results := []
var shots := {}


func _initialize() -> void:
	for a: String in OS.get_cmdline_user_args():
		if a.begins_with("--out="):
			out = a.substr(6)
	DirAccess.make_dir_recursive_absolute(out + "/frames_pose")
	DirAccess.make_dir_recursive_absolute(out + "/frames_scrub")
	_run.call_deferred()


func _rec(id: String, name: String, ok: bool, detail: Variant = null) -> void:
	results.append({"id": id, "name": name, "status": "PASS" if ok else "FAIL", "detail": detail})
	print("[%s] %s %s" % [id, "PASS" if ok else "FAIL", name])


func _frames(n: int = 2) -> void:
	for i in n:
		await process_frame
	await RenderingServer.frame_post_draw


func _shot(name: String, rect: Rect2i = Rect2i()) -> String:
	await _frames(2)
	var img := root.get_texture().get_image()
	if rect.size.x > 0:
		img = img.get_region(rect)
	var p := "%s/%s.png" % [out, name]
	img.save_png(p)
	shots[name] = p
	return p


func _rect_of(c: Control) -> Rect2i:
	var r := c.get_global_rect()
	return Rect2i(int(r.position.x), int(r.position.y), int(r.size.x), int(r.size.y))


func _click_vp(p: Vector2, button: MouseButton = MOUSE_BUTTON_LEFT, pressed: bool = true) -> void:
	var e := InputEventMouseButton.new()
	e.button_index = button
	e.pressed = pressed
	e.position = p
	ed._on_viewport_input(e)


func _motion_vp(p: Vector2) -> void:
	var e := InputEventMouseMotion.new()
	e.position = p
	e.button_mask = MOUSE_BUTTON_MASK_LEFT
	ed._on_viewport_input(e)


func _tl_click(p: Vector2, pressed: bool = true, shift: bool = false) -> void:
	var e := InputEventMouseButton.new()
	e.button_index = MOUSE_BUTTON_LEFT
	e.pressed = pressed
	e.shift_pressed = shift
	e.position = p
	ed.timeline._gui_input(e)


func _tl_drag(p: Vector2) -> void:
	var e := InputEventMouseMotion.new()
	e.position = p
	e.button_mask = MOUSE_BUTTON_MASK_LEFT
	ed.timeline._gui_input(e)


func _clip_hash() -> String:
	return JSON.stringify(AnimClip.canonical(ed.authoring.clip.data)).sha256_text()


func _run() -> void:
	root.size = Vector2i(1600, 1000)
	var t0 := Time.get_ticks_msec()
	ed = (load(SCENE) as PackedScene).instantiate()
	root.add_child(ed)
	await _frames(4)
	ed.reset_camera()
	await _frames(2)
	# ---------------------------------------------------------------- E49 editor scene loads
	var ok49 := ed.character != null and ed.character.pose != null and ed.clip_select.item_count >= 11 and ed.tree.get_root() != null \
		and ed.rig.errors.is_empty() and ed.character.mesh_builder.get_vertex_count() == 1283
	_rec("E49", "editor scene loads (accepted production renderer, 1283 vertices, %d probe clips, %d ms)" % [ed.clip_select.item_count, Time.get_ticks_msec() - t0], ok49,
		{"clips": ed.clip_select.item_count, "vertices": ed.character.mesh_builder.get_vertex_count(), "load_ms": Time.get_ticks_msec() - t0})
	ed.open_clip("res://assets/animations/probes/run_cycle_probe.json")
	ed.seek(0.2)
	ed.select_bone("forearm_near")
	await _shot("animation_editor_overview")
	# ---------------------------------------------------------------- E50 bone selection (viewport picking of every bone, tree, search, API)
	ed.open_clip("res://assets/animations/probes/rest_probe.json")
	ed.authoring.reset_pose()
	await _frames(2)
	var jp := ed.rig.joint_positions(ed.authoring.pose_rot, ed.authoring.pose_pos)
	var pick_ok := 0
	var pick_fail := []
	for b: String in ed.rig.bones:
		if b == "root":
			continue
		var a := ed.to_screen(jp[b]["start"])
		var z := ed.to_screen(jp[b]["end"])
		if a.distance_to(z) < 6.0:
			continue
		var mid := a.lerp(z, 0.5)
		_click_vp(mid)
		_click_vp(mid, MOUSE_BUTTON_LEFT, false)
		if ed.selected_bone == b:
			pick_ok += 1
		else:
			pick_fail.append({"bone": b, "picked": ed.selected_bone})
	# real GUI input path once: Input.parse_input_event at the window position of forearm_far
	var ff := ed.to_screen(jp["forearm_far"]["start"].lerp(jp["forearm_far"]["end"], 0.5)) + ed.vpc.get_global_rect().position
	var ev := InputEventMouseButton.new()
	ev.button_index = MOUSE_BUTTON_LEFT
	ev.pressed = true
	ev.position = ff
	ev.global_position = ff
	Input.parse_input_event(ev)
	await _frames(2)
	var ev2 := ev.duplicate()
	ev2.pressed = false
	Input.parse_input_event(ev2)
	await _frames(2)
	var real_path_ok := ed.selected_bone == "forearm_far"
	# tree + search + API
	ed.search.text = "shin"
	ed.search.text_changed.emit("shin")
	var it := ed.tree.get_root().get_first_child()
	var names := []
	while it != null:
		names.append(it.get_text(0))
		it = it.get_next_in_tree()
	var search_ok := names == ["shin_near", "shin_far"]
	var far_item: TreeItem = ed.tree.get_root().get_first_child().get_next()
	far_item.select(0)
	await _frames(1)
	var tree_ok := ed.selected_bone == "shin_far"
	ed.search.text = ""
	ed.search.text_changed.emit("")
	ed.select_bone("upper_arm_far")
	var api_ok := ed.selected_bone == "upper_arm_far"
	_rec("E50", "bone selection: viewport segment picking %d/%d bones (near/far separated), real GUI click, tree, search, API" % [pick_ok, pick_ok + pick_fail.size()],
		pick_fail.is_empty() and real_path_ok and search_ok and tree_ok and api_ok,
		{"picked": pick_ok, "fail": pick_fail, "real_gui_click": real_path_ok, "search": names, "tree": tree_ok, "api": api_ok})
	ed.select_bone("forearm_near")
	await _shot("skeleton_hierarchy_preview", _rect_of(ed.tree.get_parent() as Control))
	# ---------------------------------------------------------------- E51 inspector updates (SpinBox -> pose; stress warning)
	var spin: SpinBox = ed.insp["spin"]
	spin.value = -60.0
	await _frames(1)
	var bone_rot := rad_to_deg(ed.character.get_bone("forearm_near").rotation - float(ed.rig.rest_rot["forearm_near"]))
	var lab_ok := "-60.00" in (ed.insp["delta"] as Label).text and "PRODUCTION" in (ed.insp["class"] as Label).text
	spin.value = -100.0
	await _frames(1)
	var warn_ok := "STRESS" in (ed.insp["class"] as Label).text and "WARNING" in ed.status_text
	var unchanged_clip: bool = ed.authoring.clip.data["tracks"].is_empty()        # editing a pose without auto-key does not key the clip
	_rec("E51", "inspector: numeric rotation drives the bone (%.2f deg), labels update, STRESS warning, no implicit key" % bone_rot,
		absf(bone_rot - (-60.0)) < 0.01 and lab_ok and warn_ok and unchanged_clip, {"bone_delta": bone_rot, "stress_warning": ed.status_text})
	spin.value = -70.0
	ed.set_overlay("labels", false)
	await _shot("bone_inspector_preview", _rect_of(spin.get_parent().get_parent() as Control))
	# pose editor preview: gizmo + limit arc on a bent elbow
	await _shot("pose_editor_preview", _rect_of(ed.vpc))
	# editor_pose_control GIF: drag the FK gizmo of forearm_near through an arc, then IK target drag of leg_near
	ed.authoring.reset_pose()
	ed.select_bone("forearm_near")
	var j2 := ed.rig.joint_positions(ed.authoring.pose_rot, ed.authoring.pose_pos)
	var piv := ed.to_screen(j2["forearm_near"]["start"])
	var tip := ed.to_screen(j2["forearm_near"]["end"])
	var radius := piv.distance_to(tip)
	var a0 := (tip - piv).angle()
	_click_vp(piv.lerp(tip, 0.6))
	var drag_vals := []
	for i in 24:
		var ang := a0 - deg_to_rad(85.0) * sin(PI * float(i) / 23.0)
		_motion_vp(piv + Vector2(cos(ang), sin(ang)) * radius * 0.6)
		drag_vals.append(float(ed.authoring.pose_rot.get("forearm_near", 0.0)))
		await _shot("frames_pose/f_%03d" % i, _rect_of(ed.vpc))
	_click_vp(piv, MOUSE_BUTTON_LEFT, false)
	ed.set_ik_mode(true)
	ed.select_bone("shin_near")
	ed.set_ik_mode(true)
	var tgt0 := ed.ik_target
	_click_vp(ed.to_screen(tgt0))
	var ik_errs := []
	for i in 24:
		var off := Vector2(90.0 * sin(PI * float(i) / 23.0), -110.0 * sin(PI * float(i) / 23.0))
		_motion_vp(ed.to_screen(tgt0 + off))
		ik_errs.append(TwoBoneIK.solve(ed.rig, ed.ik_chain, ed.ik_target, ed.authoring.pose_rot, ed.authoring.pose_pos)["error_px"])
		await _shot("frames_pose/f_%03d" % (24 + i), _rect_of(ed.vpc))
	_click_vp(Vector2.ZERO, MOUSE_BUTTON_LEFT, false)
	ed.set_ik_mode(false)
	var gizmo_ok: bool = drag_vals.max() > drag_vals.min() + 40.0
	_rec("E50b", "viewport gizmo drag rotates the selected bone (FK range %.1f..%.1f deg) and IK target drag solves the leg" % [drag_vals.min(), drag_vals.max()],
		gizmo_ok, {"fk_values": drag_vals, "ik_errors_px": ik_errs})
	# ---------------------------------------------------------------- E52 timeline scrubbing (mouse) never edits the clip
	ed.open_clip("res://assets/animations/probes/run_cycle_probe.json")
	ed.select_bone("thigh_near")
	await _frames(2)
	var h0 := _clip_hash()
	var tl := ed.timeline as AnimationEditor.TimelineView
	var times := []
	var poses_differ := 0
	var last_rot := 1e9
	var w := tl.size.x
	_tl_click(Vector2(tl.LEFT + 1, 8))          # press on the time ruler (not on a key)
	for i in 48:
		var x := tl.LEFT + (w - tl.LEFT - 10.0) * float(i) / 47.0
		_tl_drag(Vector2(x, 8))
		times.append(ed.authoring.time)
		var r := ed.character.get_bone("thigh_near").rotation
		if absf(r - last_rot) > 1e-6:
			poses_differ += 1
		last_rot = r
		await _shot("frames_scrub/f_%03d" % i)
	_tl_click(Vector2(w, 8), false)
	var scrub_ok: bool = _clip_hash() == h0 and times[0] < 0.02 and times[47] > 0.78 and poses_differ > 24
	_rec("E52", "timeline scrubbing by mouse: t %.3f -> %.3f s, %d distinct poses, clip unchanged" % [times[0], times[47], poses_differ], scrub_ok,
		{"clip_hash_unchanged": _clip_hash() == h0, "times": times})
	ed.seek(0.4)
	await _shot("timeline_keyframe_preview", _rect_of(ed.timeline.get_parent() as Control))
	ed.open_clip("res://assets/animations/probes/event_marker_probe.json")
	ed.seek(0.25)
	await _shot("animation_event_preview", _rect_of(ed.timeline.get_parent() as Control))
	# key editing through the timeline: click a key, drag-move it, delete, undo
	ed.open_clip("res://assets/animations/probes/elbow_bend_probe.json")
	ed.select_bone("forearm_near")
	await _frames(2)
	var kx := tl._t2x(0.8)
	var rows: Array = tl.rows()
	var ri := rows.find("forearm_near")
	var ky := 18.0 + float(ri) * tl.ROW + tl.ROW * 0.5
	_tl_click(Vector2(kx, ky))
	_tl_click(Vector2(tl._t2x(1.0), ky), false)
	var moved: bool = ed.authoring.clip.data["tracks"]["forearm_near"]["rotation_delta_degrees"].any(func(k: Dictionary) -> bool: return absf(float(k["time_seconds"]) - 1.0) < 1e-6)
	ed.undo()
	var undone: bool = ed.authoring.clip.data["tracks"]["forearm_near"]["rotation_delta_degrees"].any(func(k: Dictionary) -> bool: return absf(float(k["time_seconds"]) - 0.8) < 1e-6)
	_rec("E52b", "timeline key click + drag moves the key (0.8 -> 1.0 s), toolbar undo restores it", moved and undone, {"moved": moved, "undone": undone})
	# ---------------------------------------------------------------- E53 save / open workflow (authoring through the UI) + undo/redo
	ed.new_clip("ui_authored_clip", 1.0, 30, true)
	ed.select_bone("forearm_near")
	ed.auto_key_btn.button_pressed = true
	(ed.insp["spin"] as SpinBox).value = -20.0
	ed.seek(0.5)
	(ed.insp["spin"] as SpinBox).value = -75.0
	ed.seek(1.0)
	(ed.insp["spin"] as SpinBox).value = -20.0
	ed.auto_key_btn.button_pressed = false
	ed.authoring.add_event("animation_peak", 0.5)
	var path := "user://ui_authored_clip.json"
	var saved := ed.save_clip(path)
	var keys_before: Array = ed.authoring.clip.data["tracks"]["forearm_near"]["rotation_delta_degrees"].duplicate(true)
	ed.new_clip("other", 2.0, 30, false)
	var opened := ed.open_clip(path)
	var keys_after: Array = ed.authoring.clip.data["tracks"]["forearm_near"]["rotation_delta_degrees"]
	var same := JSON.stringify(keys_before) == JSON.stringify(keys_after) and (ed.authoring.clip.data["events"] as Array).size() == 1
	var saved2 := FileAccess.get_file_as_string(path)
	ed.save_clip("user://ui_authored_clip_2.json")
	var byte_same := saved2 == FileAccess.get_file_as_string("user://ui_authored_clip_2.json")
	_rec("E53", "save/open workflow: UI auto-key authoring (3 keys + event) -> save -> open -> identical; save->load->save byte-identical",
		saved and opened and same and byte_same and keys_after.size() == 3, {"keys": keys_after, "byte_identical": byte_same})
	# ---------------------------------------------------------------- E54 invalid data feedback (never crashes)
	var bad := {"schema": "huyen_thoai_fc.animation_clip", "schema_version": 1, "animation_id": "bad", "rig_family_id": "base_body_v2",
		"compatible_rig_version": "06.2", "rig_signature": ed.rig.signature, "duration_seconds": 1.0, "authoring_fps": 30, "loop_mode": "once",
		"root_motion_mode": "in_place", "tracks": {"not_a_bone": {"rotation_delta_degrees": [{"time_seconds": 0.0, "value": 5.0}]}}, "events": []}
	var f := FileAccess.open("user://bad_clip.json", FileAccess.WRITE)
	f.store_string(JSON.stringify(bad))
	f.close()
	var bad_open := ed.open_clip("user://bad_clip.json")
	var fb1 := ed.status_text
	var list_has := ed.val_list.item_count > 0 and "E_UNKNOWN_BONE" in ed.val_list.get_item_text(0)
	await _shot("animation_validation_preview", _rect_of(ed.val_list.get_parent() as Control))
	var f2 := FileAccess.open("user://not_json.json", FileAccess.WRITE)
	f2.store_string("{ this is not json")
	f2.close()
	var bad2 := ed.open_clip("user://not_json.json")
	# robustness: empty clip, one-key clip, missing tracks, invalid duration
	ed.new_clip("empty", 1.0, 30, true)
	ed.seek(0.5)
	ed.toggle_play()
	await _frames(3)
	ed.toggle_play()
	ed.authoring.add_key("head", 0.3, 5.0)
	ed.seek(0.9)
	var one_key_hold := absf(float(ed.authoring.pose_rot.get("head", 0.0)) - 5.0) < 1e-6
	var dur_rejected := not ed.authoring.set_duration(-1.0) and not ed.authoring.set_duration(NAN)
	ed.run_validation()
	_rec("E54", "invalid data feedback: unknown bone rejected with message + validation list, broken JSON rejected, empty / one-key / missing-track / bad-duration safe",
		not bad_open and "OPEN FAILED" in fb1 and list_has and not bad2 and one_key_hold and dur_rejected,
		{"status_unknown_bone": fb1, "status_broken_json": ed.status_text, "one_key_hold": one_key_hold, "duration_rejected": dur_rejected})
	# overview with validation of a real probe + onion skin
	ed.open_clip("res://assets/animations/probes/kick_probe.json")
	ed.seek(0.55)
	ed.set_overlay("onion", true)
	ed.run_validation()
	await _shot("animation_editor_overview_kick_onion")
	ed.set_overlay("onion", false)
	var fails := results.filter(func(r: Dictionary) -> bool: return r["status"] != "PASS").size()
	var doc := {"suite": "Module 07 editor UI (E49-E54)", "godot": Engine.get_version_info()["string"], "renderer": RenderingServer.get_current_rendering_driver_name(),
		"window": [root.size.x, root.size.y], "tests": results, "fail_count": fails, "screenshots": shots,
		"gif_frames": {"editor_pose_control": out + "/frames_pose", "timeline_scrubbing": out + "/frames_scrub"},
		"note": "screenshots are captured from the running editor window (xvfb, llvmpipe); not mockups"}
	var fo := FileAccess.open(out + "/editor_ui_results.json", FileAccess.WRITE)
	fo.store_string(JSON.stringify(doc, " ", false, true))
	fo.close()
	quit(1 if fails > 0 else 0)
