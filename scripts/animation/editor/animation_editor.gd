class_name AnimationEditor
extends Control
## Module 07 - Animation Editor (development scene, scenes/tools/animation_editor/AnimationEditor.tscn).
## UI ONLY: displays, receives input and drives AnimAuthoring (all clip logic lives there, shared with the headless API).
## The character is the accepted production renderer (MeshBaseCharacterWeighted_v3.tscn); overlays are drawn on a separate
## node and never appear in exported / runtime animation.
## Layout: top toolbar | left skeleton hierarchy (+search) | center viewport | right bone inspector | bottom timeline | validation.
## Keyboard: Space play/pause, Left/Right prev/next frame, K add key (selected bone), Ctrl+Z / Ctrl+Y undo / redo, Del delete key.

const CHAR_SCENE := "res://scenes/characters/MeshBaseCharacterWeighted_v3.tscn"
const PROBES_DIR := "res://assets/animations/probes/"
const POSES_DIR := "res://assets/animations/poses/"
const PREVIEW_SIZES := [0, 64, 96, 128, 192, 256]      # 0 = free zoom
const SPEEDS := [0.25, 0.5, 1.0, 2.0]
const CHAR_HEIGHT_PX := 1170.0                          # character_definition_v4 height_above_ground_px (ground -> top of head)

var authoring: AnimAuthoring = null
var rig: AnimRig = null
var player: AnimPlayer = null
var character: MeshCharacter = null
var onion: Array = []                    # [MeshCharacter prev, MeshCharacter next] (independent preview poses)
var selected_bone := ""
var mode_ik := false
var ik_chain := "arm_near"
var ik_target := Vector2.ZERO
var playing := false
var speed := 1.0
var loop_preview := true
var current_path := ""
var overlays := {"texture": true, "skeleton": true, "wireframe": false, "labels": false, "bbox": false, "limits": true, "onion": false}
var selected_keys: Array = []            # [{bone, track, time_seconds}]
var status_text := ""
var last_validation: Dictionary = {}
var _dragging_gizmo := false
var _dragging_key := {}
var _panning := false
var _syncing := false

# ui nodes
var world: Node2D
var overlay: Node2D
var vp: SubViewport
var vpc: SubViewportContainer
var tree: Tree
var search: LineEdit
var insp: Dictionary = {}
var timeline: Control
var time_label: Label
var clip_select: OptionButton
var val_list: ItemList
var status_label: Label
var auto_key_btn: CheckButton
var mode_btn: OptionButton
var size_btn: OptionButton
var dur_spin: SpinBox
var fps_btn: OptionButton
var file_dialog: FileDialog
var library: LibraryBrowser = null       # Module 08 Animation Library Browser panel


func _ready() -> void:
	rig = AnimRig.get_default()
	authoring = AnimAuthoring.new(rig)
	_build_ui()
	_build_viewport()
	authoring.clip_changed.connect(_on_clip_changed)
	authoring.pose_changed.connect(_on_pose_changed)
	_load_clip_list()
	_rebuild_tree()
	select_bone("forearm_near")
	_on_clip_changed()


# =============================================================================================== UI construction
func _btn(parent: Node, text: String, cb: Callable, tip: String = "") -> Button:
	var b := Button.new()
	b.text = text
	b.tooltip_text = tip
	b.pressed.connect(cb)
	parent.add_child(b)
	return b


func _build_ui() -> void:
	set_anchors_preset(Control.PRESET_FULL_RECT)
	var bg := ColorRect.new()
	bg.color = Color(0.12, 0.13, 0.15)
	bg.set_anchors_preset(Control.PRESET_FULL_RECT)
	add_child(bg)
	var root_v := VBoxContainer.new()
	root_v.set_anchors_preset(Control.PRESET_FULL_RECT)
	add_child(root_v)
	# ---- toolbar
	var tb := HBoxContainer.new()
	root_v.add_child(tb)
	_btn(tb, "New", func() -> void: new_clip("new_clip", 1.0, 30, true))
	_btn(tb, "Open", func() -> void: _file("open"))
	_btn(tb, "Save", func() -> void: save_clip(current_path if current_path != "" else "user://untitled.json"))
	_btn(tb, "Save As", func() -> void: _file("save"))
	_btn(tb, "Import", func() -> void: _file("open"), "import a canonical clip JSON (validated)")
	_btn(tb, "Export", func() -> void: export_clip(), "Godot Animation resource (.tres) next to the clip")
	_btn(tb, "Undo", func() -> void: undo())
	_btn(tb, "Redo", func() -> void: redo())
	_btn(tb, "Validate", func() -> void: run_validation())
	_btn(tb, "Reset Pose", func() -> void: authoring.reset_pose())
	auto_key_btn = CheckButton.new()
	auto_key_btn.text = "Auto key"
	auto_key_btn.toggled.connect(func(on: bool) -> void: authoring.auto_key = on)
	tb.add_child(auto_key_btn)
	mode_btn = OptionButton.new()
	mode_btn.add_item("FK")
	mode_btn.add_item("IK")
	mode_btn.item_selected.connect(func(i: int) -> void: set_ik_mode(i == 1))
	tb.add_child(mode_btn)
	var tb2 := HBoxContainer.new()
	root_v.add_child(tb2)
	var vl0 := Label.new()
	vl0.text = "view:"
	tb2.add_child(vl0)
	tb = tb2
	for k: String in ["texture", "skeleton", "wireframe", "labels", "bbox", "limits", "onion"]:
		var cb := CheckBox.new()
		cb.text = k
		cb.button_pressed = bool(overlays[k])
		cb.toggled.connect(func(on: bool) -> void: set_overlay(k, on))
		tb.add_child(cb)
	size_btn = OptionButton.new()
	for s: int in PREVIEW_SIZES:
		size_btn.add_item("free zoom" if s == 0 else "%d px" % s)
	size_btn.item_selected.connect(func(i: int) -> void: set_preview_size(int(PREVIEW_SIZES[i])))
	tb.add_child(size_btn)
	# ---- middle
	var mid := HSplitContainer.new()
	mid.size_flags_vertical = Control.SIZE_EXPAND_FILL
	root_v.add_child(mid)
	var left := VBoxContainer.new()
	left.custom_minimum_size = Vector2(210, 0)
	mid.add_child(left)
	var lt := Label.new()
	lt.text = "Skeleton hierarchy"
	left.add_child(lt)
	search = LineEdit.new()
	search.placeholder_text = "search bone..."
	search.text_changed.connect(func(_t: String) -> void: _rebuild_tree())
	left.add_child(search)
	tree = Tree.new()
	tree.size_flags_vertical = Control.SIZE_EXPAND_FILL
	tree.hide_root = true
	tree.item_selected.connect(func() -> void:
		var it := tree.get_selected()
		if it != null and not _syncing:
			select_bone(String(it.get_metadata(0))))
	left.add_child(tree)
	var center_right := HSplitContainer.new()
	center_right.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	mid.add_child(center_right)
	vpc = SubViewportContainer.new()
	vpc.stretch = true
	vpc.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	vpc.size_flags_vertical = Control.SIZE_EXPAND_FILL
	vpc.gui_input.connect(_on_viewport_input)
	center_right.add_child(vpc)
	vp = SubViewport.new()
	vp.disable_3d = true
	vp.handle_input_locally = false
	vpc.add_child(vp)
	var right_scroll := ScrollContainer.new()          # Module 08: inspector + library panel scroll instead of pushing the timeline off-screen
	right_scroll.custom_minimum_size = Vector2(330, 0)
	right_scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	center_right.add_child(right_scroll)
	var right := VBoxContainer.new()
	right.custom_minimum_size = Vector2(310, 0)
	right.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	right_scroll.add_child(right)
	_build_inspector(right)
	# ---- bottom: timeline + validation
	var bottom := HSplitContainer.new()
	bottom.custom_minimum_size = Vector2(0, 250)
	root_v.add_child(bottom)
	var tl_box := VBoxContainer.new()
	tl_box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	bottom.add_child(tl_box)
	var tlbar := HBoxContainer.new()
	tl_box.add_child(tlbar)
	clip_select = OptionButton.new()
	clip_select.item_selected.connect(func(i: int) -> void: open_clip(String(clip_select.get_item_metadata(i))))
	tlbar.add_child(clip_select)
	_btn(tlbar, "Play/Pause", func() -> void: toggle_play())
	_btn(tlbar, "Stop", func() -> void: stop())
	_btn(tlbar, "<", func() -> void: step_frame(-1), "previous frame")
	_btn(tlbar, ">", func() -> void: step_frame(1), "next frame")
	var lp := CheckBox.new()
	lp.text = "Loop"
	lp.button_pressed = true
	lp.toggled.connect(func(on: bool) -> void: loop_preview = on)
	tlbar.add_child(lp)
	var sp := OptionButton.new()
	for s: float in SPEEDS:
		sp.add_item("%sx" % s)
	sp.select(2)
	sp.item_selected.connect(func(i: int) -> void: speed = float(SPEEDS[i]))
	tlbar.add_child(sp)
	time_label = Label.new()
	time_label.custom_minimum_size = Vector2(330, 0)
	tlbar.add_child(time_label)
	var dl := Label.new()
	dl.text = "duration"
	tlbar.add_child(dl)
	dur_spin = SpinBox.new()
	dur_spin.min_value = 0.05
	dur_spin.max_value = 60.0
	dur_spin.step = 0.05
	dur_spin.value_changed.connect(func(v: float) -> void:
		if not _syncing:
			authoring.set_duration(v))
	tlbar.add_child(dur_spin)
	fps_btn = OptionButton.new()
	for f: int in [24, 30, 60]:
		fps_btn.add_item("%d fps" % f)
	fps_btn.item_selected.connect(func(i: int) -> void:
		if not _syncing:
			authoring.set_fps([24, 30, 60][i]))
	tlbar.add_child(fps_btn)
	tlbar = HBoxContainer.new()
	tl_box.add_child(tlbar)
	_btn(tlbar, "Key", func() -> void: add_key_selected(), "add key: selected bone at the playhead (K)")
	_btn(tlbar, "Key chain", func() -> void: authoring.insert_pose_keys("chain", selected_bone))
	_btn(tlbar, "Key all", func() -> void: authoring.insert_pose_keys("full"))
	_btn(tlbar, "Del key", func() -> void: delete_selected_keys())
	_btn(tlbar, "Dup key", func() -> void: duplicate_selected_keys())
	_btn(tlbar, "Copy", func() -> void: authoring.copy_keys(selected_keys))
	_btn(tlbar, "Paste", func() -> void: authoring.paste_keys(authoring.time))
	timeline = TimelineView.new()
	timeline.editor = self
	timeline.size_flags_vertical = Control.SIZE_EXPAND_FILL
	timeline.custom_minimum_size = Vector2(600, 200)
	tl_box.add_child(timeline)
	var vbox := VBoxContainer.new()
	vbox.custom_minimum_size = Vector2(420, 0)
	bottom.add_child(vbox)
	var vl := Label.new()
	vl.text = "Validation (double-click = jump to frame)"
	vbox.add_child(vl)
	val_list = ItemList.new()
	val_list.size_flags_vertical = Control.SIZE_EXPAND_FILL
	val_list.item_activated.connect(func(i: int) -> void:
		var md: Variant = val_list.get_item_metadata(i)
		if typeof(md) == TYPE_FLOAT and float(md) >= 0.0:
			seek(float(md)))
	vbox.add_child(val_list)
	var cmd := Label.new()
	cmd.text = "full validation: python3 tools/animation_authoring/animation_tool.py validate --clip <file>"
	cmd.autowrap_mode = TextServer.AUTOWRAP_WORD
	vbox.add_child(cmd)
	status_label = Label.new()
	root_v.add_child(status_label)
	file_dialog = FileDialog.new()
	file_dialog.access = FileDialog.ACCESS_RESOURCES
	file_dialog.filters = PackedStringArray(["*.json ; animation clip"])
	file_dialog.file_selected.connect(func(p: String) -> void:
		if file_dialog.file_mode == FileDialog.FILE_MODE_SAVE_FILE:
			save_clip(p)
		else:
			open_clip(p))
	add_child(file_dialog)


func _build_inspector(right: VBoxContainer) -> void:
	var t := Label.new()
	t.text = "Bone inspector"
	right.add_child(t)
	for k: String in ["id", "parent", "rest", "local", "delta", "anat", "position", "scale", "soft", "stress", "class", "warning"]:
		var l := Label.new()
		l.autowrap_mode = TextServer.AUTOWRAP_WORD
		right.add_child(l)
		insp[k] = l
	var h := HBoxContainer.new()
	right.add_child(h)
	var rl := Label.new()
	rl.text = "rotation delta (deg)"
	h.add_child(rl)
	var spin := SpinBox.new()
	spin.min_value = -180.0
	spin.max_value = 180.0
	spin.step = 0.1
	spin.value_changed.connect(func(v: float) -> void:
		if not _syncing and selected_bone != "":
			set_bone_rotation(selected_bone, v))
	h.add_child(spin)
	insp["spin"] = spin
	var h2 := HBoxContainer.new()
	right.add_child(h2)
	_btn(h2, "Reset bone", func() -> void: authoring.reset_bone(selected_bone))
	_btn(h2, "Reset chain", func() -> void: authoring.reset_chain(selected_bone))
	_btn(h2, "Add key", func() -> void: add_key_selected())
	var h3 := HBoxContainer.new()
	right.add_child(h3)
	_btn(h3, "Copy xf", func() -> void: authoring.copy_bone_transform(selected_bone))
	_btn(h3, "Paste xf", func() -> void: authoring.paste_bone_transform(selected_bone))
	var il := Label.new()
	il.text = "IK (arm/leg, baked into rotation keys)"
	right.add_child(il)
	var ik := OptionButton.new()
	for c: String in AnimRig.IK_CHAINS.keys():
		ik.add_item(c)
	ik.item_selected.connect(func(i: int) -> void:
		ik_chain = String(AnimRig.IK_CHAINS.keys()[i])
		_reset_ik_target())
	right.add_child(ik)
	_btn(right, "Solve IK at playhead (key it)", func() -> void: solve_ik_key())
	var pl := Label.new()
	pl.text = "Pose library"
	right.add_child(pl)
	var pose_opt := OptionButton.new()
	right.add_child(pose_opt)
	insp["pose_opt"] = pose_opt
	_btn(right, "Apply pose at playhead", func() -> void:
		if pose_opt.selected >= 0:
			authoring.apply_pose_file(String(pose_opt.get_item_metadata(pose_opt.selected)), authoring.time))
	_btn(right, "Save current pose", func() -> void:
		authoring.save_pose(POSES_DIR + "user_pose.json", "user_pose")
		_load_pose_list())
	_load_pose_list()
	library = LibraryBrowser.new()          # Module 08: registry browser (extension of this editor, not a new one)
	right.add_child(library)
	library.setup(self)


func _load_pose_list() -> void:
	var o: OptionButton = insp["pose_opt"]
	o.clear()
	var d := DirAccess.open(POSES_DIR)
	if d == null:
		return
	var files := Array(d.get_files()).filter(func(f: String) -> bool: return f.ends_with(".json"))
	files.sort()
	for f: String in files:
		o.add_item(f.get_basename())
		o.set_item_metadata(o.item_count - 1, POSES_DIR + f)


func _build_viewport() -> void:
	world = Node2D.new()
	vp.add_child(world)
	var bg := ColorRect.new()
	bg.color = Color(0.18, 0.19, 0.22)
	bg.size = Vector2(4000, 4000)
	bg.position = Vector2(-2000, -3000)
	world.add_child(bg)
	for i in 2:
		var o: MeshCharacter = (load(CHAR_SCENE) as PackedScene).instantiate()
		o.visible = false
		o.modulate = Color(0.55, 0.75, 1.0, 0.35) if i == 0 else Color(1.0, 0.6, 0.5, 0.35)
		world.add_child(o)
		onion.append(o)
	character = (load(CHAR_SCENE) as PackedScene).instantiate()
	world.add_child(character)
	overlay = OverlayView.new()
	overlay.editor = self
	overlay.z_index = 200          # above every part layer (parts use z 0..9 + CharacterDepthSorter bands)
	world.add_child(overlay)
	player = AnimPlayer.new()
	player.auto_process = false
	add_child(player)
	player.setup(character, rig)
	reset_camera()


# =============================================================================================== public API (used by UI + UI tests)
func new_clip(id: String, dur: float, fps: int, loop: bool) -> void:
	authoring.new_clip(id, dur, fps, loop)
	current_path = ""


func open_clip(path: String) -> bool:
	var r := authoring.load_clip(path)
	if not bool(r["ok"]):
		_set_status("OPEN FAILED: %s" % r["error"], true)
		_show_report(r.get("report", {"errors": [{"code": "E_READ", "message": r["error"]}], "warnings": []}))
		return false
	current_path = path
	for i in clip_select.item_count:
		if String(clip_select.get_item_metadata(i)) == path:
			clip_select.select(i)
	_set_status("opened %s (%s)" % [path, r["report"]["status"]])
	_show_report(r["report"])
	return true


func save_clip(path: String) -> bool:
	var err := authoring.save_clip(path)
	if err != OK:
		_set_status("SAVE FAILED %s: %s" % [path, error_string(err)], true)
		return false
	current_path = path
	_set_status("saved %s" % path)
	return true


func export_clip() -> String:
	var out := (current_path.get_basename() if current_path != "" else "user://untitled") + ".tres"
	var err := AnimExporter.export_file(authoring.clip, character, out)
	_set_status("exported %s (%s)" % [out, error_string(err)], err != OK)
	return out if err == OK else ""


func undo() -> void:
	if not authoring.undo():
		_set_status("nothing to undo")


func redo() -> void:
	if not authoring.redo():
		_set_status("nothing to redo")


func select_bone(id: String) -> void:
	if not rig.has_bone(id):
		_set_status("unknown bone '%s'" % id, true)
		return
	selected_bone = id
	if mode_ik:
		_reset_ik_target()
	_sync_tree_selection()
	_update_inspector()
	overlay.queue_redraw()


func set_bone_rotation(id: String, deg: float) -> void:
	authoring.set_pose_bone(id, deg)
	var c := rig.classify_bone(id, deg)
	if c != "PRODUCTION":
		_set_status("WARNING %s %.1f deg is %s (soft %s, stress %s)" % [id, deg, c, rig.soft_range(id), rig.stress_range(id)], true)


func add_key_selected() -> void:
	if selected_bone == "":
		return
	authoring.add_key(selected_bone, authoring.time, float(authoring.pose_rot.get(selected_bone, 0.0)))


func set_ik_mode(on: bool) -> void:
	mode_ik = on
	if on:
		if not _bone_in_chain(selected_bone):
			select_bone(String(AnimRig.IK_CHAINS[ik_chain][1]))
		_reset_ik_target()
	mode_btn.select(1 if on else 0)
	overlay.queue_redraw()


func _bone_in_chain(b: String) -> bool:
	for c: String in AnimRig.IK_CHAINS.keys():
		if b in AnimRig.IK_CHAINS[c]:
			ik_chain = c
			return true
	return false


func _reset_ik_target() -> void:
	var jp := rig.joint_positions(authoring.pose_rot, authoring.pose_pos)
	ik_target = jp[String(AnimRig.IK_CHAINS[ik_chain][2])]["start"]


func move_ik_target(p: Vector2) -> Dictionary:
	ik_target = p
	var r := TwoBoneIK.solve(rig, ik_chain, p, authoring.pose_rot, authoring.pose_pos)
	if bool(r.get("ok", false)):
		for b: Variant in (r["rotation"] as Dictionary).keys():
			authoring.pose_rot[b] = float(r["rotation"][b])
		authoring.pose_changed.emit()
		var msg := "IK %s reachable=%s err=%.1f px" % [ik_chain, r["reachable"], r["error_px"]]
		if not (r["clamped"] as Dictionary).is_empty():
			msg += " CLAMPED %s" % [r["clamped"]]
		_set_status(msg, not bool(r["reachable"]) or not (r["clamped"] as Dictionary).is_empty())
	return r


func solve_ik_key() -> Dictionary:
	return authoring.solve_ik_at(authoring.time, ik_chain, ik_target)


func seek(t: float) -> void:
	authoring.set_time(t)
	_update_time()


func step_frame(d: int) -> void:
	playing = false
	authoring.set_frame(clampi(authoring.frame() + d, 0, authoring.clip.frame_count() - 1))
	_update_time()


func toggle_play() -> void:
	playing = not playing


func stop() -> void:
	playing = false
	seek(0.0)


func set_overlay(k: String, on: bool) -> void:
	overlays[k] = on
	if k == "texture":
		character.modulate.a = 1.0 if on else 0.0
	if k == "onion":
		for o: MeshCharacter in onion:
			o.visible = on
		_update_onion()
	overlay.queue_redraw()


func set_preview_size(px: int) -> void:
	if px <= 0:
		reset_camera()
		return
	var s := float(px) / CHAR_HEIGHT_PX
	world.scale = Vector2.ONE * s
	world.position = Vector2(vp.size.x * 0.5, vp.size.y * 0.5 + float(px) * 0.5)
	overlay.queue_redraw()


func reset_camera() -> void:
	var vs := Vector2(vp.size) if vp.size.x > 0 else Vector2(900, 640)
	var s := (vs.y * 0.86) / CHAR_HEIGHT_PX
	world.scale = Vector2.ONE * s
	world.position = Vector2(vs.x * 0.5, vs.y * 0.94)
	overlay.queue_redraw()


func zoom_at(screen: Vector2, factor: float) -> void:
	var before := world.get_global_transform().affine_inverse() * screen
	world.scale *= factor
	var after := world.get_global_transform() * before
	world.position += screen - after
	overlay.queue_redraw()


## screen (viewport) position -> character-space position
func to_char(p: Vector2) -> Vector2:
	return _char_xf().affine_inverse() * p


func to_screen(c: Vector2) -> Vector2:
	return _char_xf() * c


func _char_xf() -> Transform2D:
	## character space -> viewport pixels (world camera * character node * VisualRoot gameplay scale)
	return character.visual_root.get_global_transform() if character.visual_root != null else world.get_global_transform() * character.transform


## Pick the bone under a viewport position: the bone whose SEGMENT (start -> end) is closest in screen space
## (not the closest joint), within max_px. Near/far bones that share joints are separated by their segment direction.
func pick_at(p: Vector2, max_px: float = 14.0) -> String:
	var jp := rig.joint_positions(authoring.pose_rot, authoring.pose_pos)
	var best := ""
	var best_d := max_px
	for b: String in rig.bones:
		if b == "root":
			continue
		var a := to_screen(jp[b]["start"])
		var e := to_screen(jp[b]["end"])
		var d := _seg_dist(p, a, e)
		if d < best_d - 0.01:
			best_d = d
			best = b
	if best != "":
		select_bone(best)
	return best


static func _seg_dist(p: Vector2, a: Vector2, b: Vector2) -> float:
	var ab := b - a
	var l2 := ab.length_squared()
	if l2 < 1e-9:
		return p.distance_to(a)
	var t := clampf((p - a).dot(ab) / l2, 0.0, 1.0)
	return p.distance_to(a + ab * t)


## rotate the selected bone so its direction points at the screen position (FK gizmo drag)
func drag_gizmo(p: Vector2) -> float:
	if selected_bone == "" or selected_bone == "root":
		return 0.0
	var g := rig.globals(authoring.pose_rot, authoring.pose_pos)
	var bt: Transform2D = g[selected_bone]
	var target := to_char(p)
	var cur_dir := (bt * (rig.end_local[selected_bone] as Vector2)) - bt.origin
	var want := target - bt.origin
	var d := rad_to_deg(wrapf(want.angle() - cur_dir.angle(), -PI, PI))
	var nv := float(authoring.pose_rot.get(selected_bone, 0.0)) + d
	set_bone_rotation(selected_bone, snappedf(nv, 0.1))
	return nv


func run_validation() -> Dictionary:
	last_validation = authoring.validate()
	_show_report(last_validation)
	_set_status("validation: %s (%d errors, %d warnings)" % [last_validation["status"], (last_validation["errors"] as Array).size(),
		(last_validation["warnings"] as Array).size()], last_validation["status"] != "VALIDATED")
	return last_validation


func import_invalid_feedback() -> String:
	return status_text


# =============================================================================================== internal updates
func _process(delta: float) -> void:
	if playing:
		var t := authoring.time + delta * speed
		if t >= authoring.clip.duration:
			if loop_preview and authoring.clip.duration > 0.0:
				t = fposmod(t, authoring.clip.duration)
			else:
				t = authoring.clip.duration
				playing = false
		seek(t)


func _on_clip_changed() -> void:
	_syncing = true
	dur_spin.value = authoring.clip.duration
	fps_btn.select([24, 30, 60].find(authoring.clip.fps))
	_syncing = false
	_on_pose_changed()
	timeline.queue_redraw()
	_update_time()


func _on_pose_changed() -> void:
	# preview pose = authoring pose (clip evaluation at the playhead + unkeyed edits); the clip is not modified here
	var pc: BonePoseController = character.pose
	if pc == null:
		return
	var pose := {}
	for b: Variant in authoring.pose_rot.keys():
		pose[b] = {"rotation": deg_to_rad(float(authoring.pose_rot[b])), "position": authoring.pose_pos.get(b, Vector2.ZERO)}
	for b: Variant in authoring.pose_pos.keys():
		if not pose.has(b):
			pose[b] = {"rotation": 0.0, "position": authoring.pose_pos[b]}
	pc.apply_pose(pose)
	_update_onion()
	_update_inspector()
	overlay.queue_redraw()
	timeline.queue_redraw()


func _update_onion() -> void:
	if not bool(overlays["onion"]):
		return
	var step := 3.0 / float(authoring.clip.fps)
	for i in 2:
		var o: MeshCharacter = onion[i]
		if o.pose == null:
			continue
		var t := clampf(authoring.time + (-step if i == 0 else step), 0.0, authoring.clip.duration)
		var ev := authoring.clip.evaluate(t)
		var pose := {}
		for b: Variant in (ev["rotation"] as Dictionary).keys():
			pose[b] = {"rotation": deg_to_rad(float(ev["rotation"][b])), "position": (ev["position"] as Dictionary).get(b, Vector2.ZERO)}
		o.pose.apply_pose(pose)


func _update_time() -> void:
	time_label.text = "t %.3f s | frame %d / %d | %s" % [authoring.time, authoring.frame(), authoring.clip.frame_count() - 1, authoring.clip.animation_id]
	timeline.queue_redraw()


func _update_inspector() -> void:
	if selected_bone == "" or insp.is_empty():
		return
	var b := selected_bone
	var bone := character.get_bone(b)
	var d := float(authoring.pose_rot.get(b, 0.0))
	var cls := rig.classify_bone(b, d)
	(insp["id"] as Label).text = "bone: %s   (stable id)" % b
	(insp["parent"] as Label).text = "parent: %s" % (rig.parent[b] if rig.parent[b] != "" else "-")
	(insp["rest"] as Label).text = "rest local rotation: %.3f deg" % rad_to_deg(float(rig.rest_rot[b]))
	(insp["local"] as Label).text = "current local rotation: %.3f deg" % (rad_to_deg(bone.rotation) if bone != null else 0.0)
	(insp["delta"] as Label).text = "rotation delta: %.2f deg (raw, rest-relative)" % d
	(insp["anat"] as Label).text = "anatomical: %.2f deg (%s)" % [rig.raw_to_anat(b, d), String((rig.limits.get(b, {}) as Dictionary).get("positive_anatomical_motion", "-"))]
	(insp["position"] as Label).text = "position offset: %s px%s" % [authoring.pose_pos.get(b, Vector2.ZERO), "" if rig.translation_policy(b) != null else " (translation not allowed)"]
	(insp["scale"] as Label).text = "scale: 1.0 (scale tracks not allowed)"
	(insp["soft"] as Label).text = "production (soft) range: %s" % [rig.soft_range(b)]
	(insp["stress"] as Label).text = "stress range: %s" % [rig.stress_range(b)]
	(insp["class"] as Label).text = "class: %s" % cls
	(insp["warning"] as Label).text = "" if cls == "PRODUCTION" else "WARNING: %s range - not production" % cls
	(insp["warning"] as Label).add_theme_color_override("font_color", Color(1, 0.45, 0.3))
	_syncing = true
	(insp["spin"] as SpinBox).value = d
	_syncing = false


func _rebuild_tree() -> void:
	tree.clear()
	var root_item := tree.create_item()
	var items := {}
	var filt := search.text.strip_edges().to_lower() if search != null else ""
	for b: String in rig.bones:
		if filt != "" and not filt in b:
			continue
		var p: String = rig.parent[b]
		var parent_item: TreeItem = items.get(p, root_item) if filt == "" else root_item
		var it := tree.create_item(parent_item)
		it.set_text(0, b)
		it.set_metadata(0, b)
		items[b] = it
	_sync_tree_selection()


func _sync_tree_selection() -> void:
	var it := tree.get_root()
	_syncing = true
	while it != null:
		if str(it.get_metadata(0)) == selected_bone:
			it.select(0)
			tree.scroll_to_item(it)
			break
		it = it.get_next_in_tree()
	_syncing = false


func _load_clip_list() -> void:
	clip_select.clear()
	var d := DirAccess.open(PROBES_DIR)
	if d == null:
		return
	var files := Array(d.get_files()).filter(func(f: String) -> bool: return f.ends_with(".json"))
	files.sort()
	for f: String in files:
		clip_select.add_item(f.get_basename())
		clip_select.set_item_metadata(clip_select.item_count - 1, PROBES_DIR + f)


func _show_report(r: Dictionary) -> void:
	val_list.clear()
	for e: Dictionary in r.get("errors", []):
		val_list.add_item("ERROR %s %s %s" % [e.get("code"), e.get("path", ""), e.get("message")])
		val_list.set_item_metadata(val_list.item_count - 1, float(e.get("time_seconds", -1.0)))
		val_list.set_item_custom_fg_color(val_list.item_count - 1, Color(1, 0.4, 0.35))
	for w: Dictionary in r.get("warnings", []):
		val_list.add_item("WARN %s %s" % [w.get("code"), w.get("message")])
		val_list.set_item_metadata(val_list.item_count - 1, float(w.get("time_seconds", -1.0)))
		val_list.set_item_custom_fg_color(val_list.item_count - 1, Color(1, 0.8, 0.3))
	if (r.get("errors", []) as Array).is_empty() and (r.get("warnings", []) as Array).is_empty():
		val_list.add_item("OK - %s" % r.get("status", "?"))


func _set_status(t: String, warn: bool = false) -> void:
	status_text = t
	if status_label != null:
		status_label.text = t
		status_label.add_theme_color_override("font_color", Color(1, 0.6, 0.3) if warn else Color(0.8, 0.9, 0.8))


func _file(kind: String) -> void:
	file_dialog.file_mode = FileDialog.FILE_MODE_SAVE_FILE if kind == "save" else FileDialog.FILE_MODE_OPEN_FILE
	file_dialog.current_dir = PROBES_DIR
	file_dialog.popup_centered(Vector2i(800, 500))


func delete_selected_keys() -> void:
	for k: Dictionary in selected_keys:
		authoring.remove_key(String(k["bone"]), float(k["time_seconds"]), String(k.get("track", "rotation_delta_degrees")))
	selected_keys.clear()


func duplicate_selected_keys() -> void:
	for k: Dictionary in selected_keys:
		authoring.duplicate_key(String(k["bone"]), float(k["time_seconds"]), authoring.time, String(k.get("track", "rotation_delta_degrees")))


# =============================================================================================== input
func _on_viewport_input(ev: InputEvent) -> void:
	if ev is InputEventMouseButton:
		var mb := ev as InputEventMouseButton
		if mb.button_index == MOUSE_BUTTON_WHEEL_UP and mb.pressed:
			zoom_at(mb.position, 1.1)
		elif mb.button_index == MOUSE_BUTTON_WHEEL_DOWN and mb.pressed:
			zoom_at(mb.position, 1.0 / 1.1)
		elif mb.button_index == MOUSE_BUTTON_MIDDLE:
			_panning = mb.pressed
		elif mb.button_index == MOUSE_BUTTON_LEFT:
			if mb.pressed:
				if mode_ik and to_screen(ik_target).distance_to(mb.position) < 16.0:
					_dragging_gizmo = true
				elif pick_at(mb.position) != "":
					_dragging_gizmo = true
			else:
				_dragging_gizmo = false
	elif ev is InputEventMouseMotion:
		var mm := ev as InputEventMouseMotion
		if _panning:
			world.position += mm.relative
			overlay.queue_redraw()
		elif _dragging_gizmo:
			if mode_ik:
				move_ik_target(to_char(mm.position))
			else:
				drag_gizmo(mm.position)


func _unhandled_key_input(ev: InputEvent) -> void:
	var k := ev as InputEventKey
	if k == null or not k.pressed:
		return
	if k.keycode == KEY_SPACE:
		toggle_play()
	elif k.keycode == KEY_LEFT:
		step_frame(-1)
	elif k.keycode == KEY_RIGHT:
		step_frame(1)
	elif k.keycode == KEY_K:
		add_key_selected()
	elif k.keycode == KEY_Z and k.ctrl_pressed:
		undo()
	elif k.keycode == KEY_Y and k.ctrl_pressed:
		redo()
	elif k.keycode == KEY_DELETE:
		delete_selected_keys()


# =============================================================================================== overlay
class OverlayView extends Node2D:
	var editor: AnimationEditor

	func _draw() -> void:
		var e := editor
		if e == null or e.character == null:
			return
		var inv := e.world.get_global_transform().affine_inverse()
		var xf := func(c: Vector2) -> Vector2: return inv * e.to_screen(c)
		var px := 1.0 / maxf(e.world.scale.x, 0.0001)
		# ground line + character origin (ground anchor)
		draw_line(xf.call(Vector2(-700, 0)), xf.call(Vector2(700, 0)), Color(0.5, 0.9, 0.5, 0.7), 2.0 * px)
		var o: Vector2 = xf.call(Vector2.ZERO)
		draw_line(o + Vector2(-12, 0) * px, o + Vector2(12, 0) * px, Color(1, 1, 0), 2.0 * px)
		draw_line(o + Vector2(0, -12) * px, o + Vector2(0, 12) * px, Color(1, 1, 0), 2.0 * px)
		if bool(e.overlays["bbox"]):
			var r: Rect2 = e.character.get_character_bounds()
			draw_rect(Rect2(xf.call(r.position), r.size), Color(0.3, 0.8, 1, 0.8), false, 1.5 * px)
		if bool(e.overlays["wireframe"]):
			for pid: String in ["neck", "torso", "arm_near", "arm_far", "pelvis", "leg_near", "leg_far"]:
				var pg: Polygon2D = e.character.mesh_builder.get_mesh_renderer(pid)
				if pg == null:
					continue
				var v := MeshDebugRenderer.deformed_character_vertices(e.character, pg)
				for poly: Variant in pg.polygons:
					var pp := PackedInt32Array(poly)
					for i in pp.size():
						draw_line(xf.call(v[pp[i]]), xf.call(v[pp[(i + 1) % pp.size()]]), Color(0.4, 0.6, 1, 0.35), 0.8 * px)
		if not bool(e.overlays["skeleton"]):
			return
		var jp := e.rig.joint_positions(e.authoring.pose_rot, e.authoring.pose_pos)
		var font := ThemeDB.fallback_font
		for b: String in e.rig.bones:
			if b == "root":
				continue
			var a: Vector2 = xf.call(jp[b]["start"])
			var z: Vector2 = xf.call(jp[b]["end"])
			var sel := b == e.selected_bone
			var col := Color(1, 0.85, 0.2) if sel else (Color(0.35, 0.95, 1.0, 0.85) if "_far" in b else Color(1.0, 0.45, 0.85, 0.85))
			var cls := e.rig.classify_bone(b, float(e.authoring.pose_rot.get(b, 0.0)))
			if cls != "PRODUCTION":
				col = Color(1, 0.2, 0.1)
			draw_line(a, z, col, (4.0 if sel else 2.0) * px)
			draw_circle(a, (6.0 if sel else 4.0) * px, col)
			if bool(e.overlays["labels"]):
				draw_string(font, a + Vector2(6, -6) * px, b, HORIZONTAL_ALIGNMENT_LEFT, -1, int(13 * px), Color(1, 1, 1, 0.9))
		if e.selected_bone != "" and e.selected_bone != "root":
			var c: Vector2 = xf.call(jp[e.selected_bone]["start"])
			var rad := 46.0 * px
			draw_arc(c, rad, 0, TAU, 48, Color(1, 0.85, 0.2, 0.7), 2.0 * px)       # rotation gizmo
			if bool(e.overlays["limits"]):
				var lim := e.rig.soft_range(e.selected_bone)
				var g := e.rig.globals(e.authoring.pose_rot, e.authoring.pose_pos)
				var p: String = e.rig.parent[e.selected_bone]
				if lim.size() == 2 and p != "":
					var base := ((g[p] as Transform2D).get_rotation() + float(e.rig.rest_rot[e.selected_bone])) + (e.rig.end_local[e.selected_bone] as Vector2).angle()
					draw_arc(c, rad * 1.25, base + deg_to_rad(float(lim[0])), base + deg_to_rad(float(lim[1])), 32, Color(0.3, 1, 0.4, 0.8), 3.0 * px)
		if e.mode_ik:
			var t: Vector2 = xf.call(e.ik_target)
			draw_circle(t, 7.0 * px, Color(0.2, 1, 0.3))
			draw_arc(t, 12.0 * px, 0, TAU, 24, Color(0.2, 1, 0.3), 2.0 * px)
		if e.library != null:
			e.library.draw_overlay(self, xf, px)


# =============================================================================================== timeline
class TimelineView extends Control:
	var editor: AnimationEditor
	const LEFT := 150.0
	const ROW := 18.0
	var zoom := 1.0
	var scroll := 0

	func _t2x(t: float) -> float:
		var d := maxf(editor.authoring.clip.duration, 0.001)
		return LEFT + (t / d) * (size.x - LEFT - 10.0) * zoom

	func _x2t(x: float) -> float:
		var d := maxf(editor.authoring.clip.duration, 0.001)
		return clampf((x - LEFT) / ((size.x - LEFT - 10.0) * zoom) * d, 0.0, d)

	func rows() -> Array:
		var out := ["(events)"]
		for b: String in editor.rig.bones:
			if b == editor.selected_bone or editor.authoring.clip.data["tracks"].has(b):
				out.append(b)
		return out

	func _draw() -> void:
		var e := editor
		if e == null:
			return
		var font := ThemeDB.fallback_font
		draw_rect(Rect2(Vector2.ZERO, size), Color(0.1, 0.1, 0.12))
		var clip := e.authoring.clip
		var fps := clip.fps
		var nf := clip.frame_count()
		for i in nf:
			var x := _t2x(float(i) / float(fps))
			var major := i % fps == 0
			draw_line(Vector2(x, 0), Vector2(x, 14 if major else 7), Color(0.6, 0.6, 0.6) if major else Color(0.35, 0.35, 0.35))
			if major:
				draw_string(font, Vector2(x + 2, 12), "%ds" % (i / fps), HORIZONTAL_ALIGNMENT_LEFT, -1, 11, Color(0.8, 0.8, 0.8))
		var y := 18.0
		var rs := rows()
		for ri in range(scroll, rs.size()):
			var b: String = rs[ri]
			var sel := b == e.selected_bone
			draw_rect(Rect2(0, y, size.x, ROW - 1), Color(0.18, 0.18, 0.22) if sel else Color(0.13, 0.13, 0.15))
			draw_string(font, Vector2(4, y + 13), b, HORIZONTAL_ALIGNMENT_LEFT, LEFT - 8, 12, Color(1, 0.85, 0.3) if sel else Color(0.85, 0.85, 0.85))
			if b == "(events)":
				for ev: Dictionary in clip.events:
					var x := _t2x(float(ev["time_seconds"]))
					draw_rect(Rect2(x - 3, y + 2, 6, ROW - 5), Color(0.4, 0.8, 1))
					draw_string(font, Vector2(x + 5, y + 13), String(ev["event_id"]), HORIZONTAL_ALIGNMENT_LEFT, 120, 10, Color(0.6, 0.85, 1))
			else:
				var bt: Dictionary = clip.data["tracks"].get(b, {})
				for tt: String in bt.keys():
					for k: Dictionary in bt[tt]:
						var x := _t2x(float(k["time_seconds"]))
						var c := Vector2(x, y + ROW * 0.5)
						var is_sel := e.selected_keys.any(func(s: Dictionary) -> bool: return String(s["bone"]) == b and absf(float(s["time_seconds"]) - float(k["time_seconds"])) < 1e-6)
						var col := Color(1, 1, 1) if is_sel else (Color(1, 0.75, 0.2) if tt == "rotation_delta_degrees" else Color(0.5, 1, 0.5))
						draw_colored_polygon(PackedVector2Array([c + Vector2(0, -6), c + Vector2(6, 0), c + Vector2(0, 6), c + Vector2(-6, 0)]), col)
			y += ROW
			if y > size.y:
				break
		var px := _t2x(e.authoring.time)
		draw_line(Vector2(px, 0), Vector2(px, size.y), Color(1, 0.3, 0.3), 2.0)

	func key_at(p: Vector2) -> Dictionary:
		var rs := rows()
		var ri := int((p.y - 18.0) / ROW) + scroll
		if ri < 0 or ri >= rs.size() or String(rs[ri]) == "(events)":
			return {}
		var b: String = rs[ri]
		var bt: Dictionary = editor.authoring.clip.data["tracks"].get(b, {})
		for tt: String in bt.keys():
			for k: Dictionary in bt[tt]:
				if absf(_t2x(float(k["time_seconds"])) - p.x) <= 6.0:
					return {"bone": b, "track": tt, "time_seconds": float(k["time_seconds"])}
		return {}

	func _gui_input(ev: InputEvent) -> void:
		var e := editor
		if ev is InputEventMouseButton:
			var mb := ev as InputEventMouseButton
			if mb.button_index == MOUSE_BUTTON_WHEEL_UP and mb.pressed and mb.ctrl_pressed:
				zoom = minf(zoom * 1.2, 20.0)
			elif mb.button_index == MOUSE_BUTTON_WHEEL_DOWN and mb.pressed and mb.ctrl_pressed:
				zoom = maxf(zoom / 1.2, 1.0)
			elif mb.button_index == MOUSE_BUTTON_WHEEL_UP and mb.pressed:
				scroll = maxi(scroll - 1, 0)
			elif mb.button_index == MOUSE_BUTTON_WHEEL_DOWN and mb.pressed:
				scroll = mini(scroll + 1, maxi(rows().size() - 1, 0))
			elif mb.button_index == MOUSE_BUTTON_LEFT and mb.pressed:
				var k := key_at(mb.position)
				if not k.is_empty():
					if not mb.shift_pressed:
						e.selected_keys.clear()
					e.selected_keys.append(k)
					e._dragging_key = k
					e.select_bone(String(k["bone"]))
				else:
					if not mb.shift_pressed:
						e.selected_keys.clear()
					e.seek(_x2t(mb.position.x))           # scrubbing never edits the clip
			elif mb.button_index == MOUSE_BUTTON_LEFT and not mb.pressed:
				if not e._dragging_key.is_empty():
					var k: Dictionary = e._dragging_key
					var nt := snappedf(_x2t(mb.position.x), 1.0 / float(e.authoring.clip.fps))
					if absf(nt - float(k["time_seconds"])) > 1e-6:
						e.authoring.move_key(String(k["bone"]), float(k["time_seconds"]), nt, String(k["track"]))
						e.selected_keys = [{"bone": k["bone"], "track": k["track"], "time_seconds": nt}]
				e._dragging_key = {}
			queue_redraw()
		elif ev is InputEventMouseMotion and (ev as InputEventMouseMotion).button_mask & MOUSE_BUTTON_MASK_LEFT and e._dragging_key.is_empty():
			e.seek(_x2t((ev as InputEventMouseMotion).position.x))
