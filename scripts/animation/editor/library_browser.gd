class_name LibraryBrowser
extends VBoxContainer
## Module 08 Animation Library Browser - an extension panel of the Module 07 AnimationEditor (not a new editor).
## Reads the ONE registry through FootballAnimLibrary. Category -> clip list -> opens the canonical clip in the editor.
## Shows: phases, contact intervals, ball contact, validation + visual review status, live ground-contact state per foot,
## worst-frame jump (per-clip gate report), and a runtime transition preview (AnimPlayer + transition profile) to another clip.
## Ball proxy / contact markers are drawn by the editor overlay (draw_library_overlay) - preview only, never part of the character.

const GATE_DIR := "res://tests/animation/results/football/"
var editor: AnimationEditor
var lib: FootballAnimLibrary
var cat_select: OptionButton
var lib_clip_select: OptionButton
var trans_select: OptionButton
var info: Label
var ground_label: Label
var show_ball := true
var show_contacts := true
var current_id := ""
var _preview: AnimPlayer = null
var _preview_t := 0.0


func setup(e: AnimationEditor) -> void:
	editor = e
	lib = FootballAnimLibrary.get_default()
	var t := Label.new()
	t.text = "Animation Library (registry)"
	add_child(t)
	cat_select = OptionButton.new()
	add_child(cat_select)
	lib_clip_select = OptionButton.new()
	add_child(lib_clip_select)
	var cats := {}
	for id: Variant in lib.ids():
		cats[String(lib.entries[id]["category"])] = true
	var cl := cats.keys()
	cl.sort()
	for c: String in cl:
		cat_select.add_item(c)
	cat_select.item_selected.connect(func(_i: int) -> void: _fill_clips())
	lib_clip_select.item_selected.connect(func(i: int) -> void: open_animation(String(lib_clip_select.get_item_metadata(i))))
	var row := HBoxContainer.new()
	add_child(row)
	var b1 := Button.new()
	b1.text = "Worst frame"
	b1.pressed.connect(func() -> void: jump_to_worst())
	row.add_child(b1)
	var cb := CheckBox.new()
	cb.text = "ball"
	cb.button_pressed = true
	cb.toggled.connect(func(on: bool) -> void:
		show_ball = on
		editor.overlay.queue_redraw())
	row.add_child(cb)
	var cc := CheckBox.new()
	cc.text = "contacts"
	cc.button_pressed = true
	cc.toggled.connect(func(on: bool) -> void:
		show_contacts = on
		editor.overlay.queue_redraw())
	row.add_child(cc)
	var row2 := HBoxContainer.new()
	add_child(row2)
	trans_select = OptionButton.new()
	var ids := lib.ids()
	ids.sort()
	for id: String in ids:
		trans_select.add_item(id)
	row2.add_child(trans_select)
	var b2 := Button.new()
	b2.text = "Preview transition"
	b2.pressed.connect(func() -> void: preview_transition(trans_select.get_item_text(trans_select.selected)))
	row2.add_child(b2)
	info = Label.new()
	info.autowrap_mode = TextServer.AUTOWRAP_WORD
	add_child(info)
	ground_label = Label.new()
	add_child(ground_label)
	_fill_clips()


func _fill_clips() -> void:
	lib_clip_select.clear()
	var cat := cat_select.get_item_text(cat_select.selected) if cat_select.item_count > 0 else ""
	var ids := lib.ids()
	ids.sort()
	for id: String in ids:
		if String(lib.entries[id]["category"]) == cat:
			lib_clip_select.add_item(id)
			lib_clip_select.set_item_metadata(lib_clip_select.item_count - 1, id)


func select_category(cat: String) -> void:
	for i in cat_select.item_count:
		if cat_select.get_item_text(i) == cat:
			cat_select.select(i)
			_fill_clips()


func open_animation(id: String) -> bool:
	if not lib.entries.has(id):
		return false
	current_id = id
	var ok := editor.open_clip("res://" + String(lib.entries[id]["source_clip"]))
	_update_info()
	editor.overlay.queue_redraw()
	editor.timeline.queue_redraw()
	return ok


func gate(id: String) -> Dictionary:
	var f := FileAccess.open(GATE_DIR + id + ".final.json", FileAccess.READ)
	if f == null:
		return {}
	var d: Variant = JSON.parse_string(f.get_as_text())
	return d if d is Dictionary else {}


func _update_info() -> void:
	if current_id == "":
		info.text = ""
		return
	var e: Dictionary = lib.entries[current_id]
	var lines := ["%s  [%s, %s]" % [current_id, e["category"], e.get("priority", "")],
		"%.2f s  %s  fps %d" % [float(e["duration_seconds"]), e["loop_mode"], int(e["authoring_fps"])],
		"validation: %s   visual review: %s   quality: %s" % [e.get("validation_status", "?"), e.get("visual_review_status", "?"), e.get("quality_status", "?")]]
	var ph := []
	for p: Variant in e.get("action_phases", []):
		ph.append("%s %.2f-%.2f" % [(p as Dictionary)["name"], float((p as Dictionary)["from"]), float((p as Dictionary)["to"])])
	lines.append("phases: " + ", ".join(ph))
	var cs := []
	for c: Variant in e.get("contact_intervals", []):
		cs.append("%s %s %.2f-%.2f" % [(c as Dictionary)["side"], (c as Dictionary).get("type", "PLANTED"), float((c as Dictionary)["from"]), float((c as Dictionary)["to"])])
	lines.append("contacts: " + ", ".join(cs))
	var bc: Variant = e.get("ball_contact")
	if bc is Dictionary:
		lines.append("ball: %s @ %.3f s socket %s" % [(bc as Dictionary).get("contact_type", ""), float((bc as Dictionary)["time_seconds"]), (bc as Dictionary).get("socket", "")])
	var g := gate(current_id)
	if not g.is_empty():
		lines.append("gate: %s  worst t=%.3f (%s)" % [g.get("final_status", "?"), float(g.get("worst_t", 0.0)), g.get("worst_reason", "")])
	info.text = "\n".join(lines)


func jump_to_worst() -> float:
	var g := gate(current_id)
	var t := float(g.get("worst_t", 0.0))
	editor.seek(t)
	return t


func _process(delta: float) -> void:
	if editor == null or editor.character == null:
		return
	var s := FootContacts.get_default().sample(editor.character)
	ground_label.text = "ground: near %s (%.1f px)  far %s (%.1f px)" % [s["near"]["state"], float(s["near"]["clearance_px"]) - float(s["near"]["penetration_px"]),
		s["far"]["state"], float(s["far"]["clearance_px"]) - float(s["far"]["penetration_px"])]
	if _preview != null:
		_preview.advance(delta)
		_preview_t += delta
		editor.overlay.queue_redraw()
		if _preview_t > 1.6:
			stop_preview()


## runtime transition preview: the CURRENT clip plays from the editor playhead, then switches to `to_id` with the registry profile
func preview_transition(to_id: String) -> Dictionary:
	stop_preview()
	if current_id == "" or not lib.entries.has(to_id):
		return {}
	_preview = AnimPlayer.new()
	_preview.auto_process = false
	add_child(_preview)
	_preview.setup(editor.character, editor.rig)
	_preview.play(lib.clip(current_id))
	_preview.seek(editor.authoring.time)
	_preview_t = 0.0
	return lib.play(_preview, to_id, true)


func stop_preview() -> void:
	if _preview != null:
		_preview.reset_to_rest()
		_preview.queue_free()
		_preview = null
		editor.seek(editor.authoring.time)


## overlay drawing (called by AnimationEditor.OverlayView._draw with the editor's char->overlay mapping)
func draw_overlay(ov: Node2D, xf: Callable, px: float) -> void:
	if current_id == "" or editor.character == null:
		return
	var fc := FootContacts.get_default()
	if show_contacts:
		var s := fc.sample(editor.character)
		for side: String in FootContacts.SIDES:
			var gy := float(fc.sides[side]["ground_y"])
			ov.draw_line(xf.call(Vector2(-260, gy)), xf.call(Vector2(260, gy)), Color(0.4, 0.8, 1.0, 0.5) if side == "near" else Color(1.0, 0.7, 0.3, 0.5), 1.5 * px)
			var low := fc.point(editor.character, side, "foot_pivot")
			var col := Color(0.3, 1, 0.4) if String(s[side]["state"]) == "PLANTED" else (Color(1, 0.3, 0.3) if float(s[side]["penetration_px"]) > 2.0 else Color(1, 1, 0.4))
			ov.draw_circle(xf.call(low), 6.0 * px, col)
	var bc: Variant = lib.entries[current_id].get("ball_contact")
	if show_ball and bc is Dictionary and (bc as Dictionary).has("contact_position"):
		var cp: Array = (bc as Dictionary)["contact_position"]
		var r := 40.0       # ball_contact_definition.ball_preview_radius_px
		var p0 := Vector2(float(cp[0]), float(cp[1]))
		var c: Vector2 = xf.call(p0)
		var rr := (xf.call(p0 + Vector2(r, 0)) as Vector2).distance_to(c)
		ov.draw_arc(c, rr, 0, TAU, 40, Color(1, 1, 1, 0.9), 2.0 * px)
