class_name FootballShowcase
extends Control
## Module 08 Football Animation Showcase (development scene, NOT match simulation).
## Clip selection by category, play / pause / replay / loop / speed / scale, skeleton + ground-contact + ball-proxy overlays,
## event timestamps, validation status, and comparison modes (2-3 production characters side by side, each with its own AnimPlayer).

const SCENE := "res://scenes/characters/MeshBaseCharacterWeighted_v3.tscn"
const COMPARE := {
	"single": [],
	"walk_run_sprint": ["walk", "run", "sprint"],
	"run_vs_dribble": ["run", "dribble_run"],
	"short_vs_long_pass": ["short_pass", "long_pass"],
	"normal_vs_power_shot": ["normal_shot", "power_shot"],
	"kick_probe_m07_vs_shot_m08": ["@res://assets/animations/probes/kick_probe.json", "normal_shot"],
	"blend_m07_vs_ground_aware_m08": ["#linear", "#ground_aware"],
}
var lib: FootballAnimLibrary
var rig: AnimRig
var stage: Node2D
var overlay: Node2D
var chars: Array[MeshCharacter] = []
var players: Array[AnimPlayer] = []
var labels: Array[String] = []
var clip_select: OptionButton
var cat_select: OptionButton
var mode_select: OptionButton
var info: RichTextLabel
var playing := true
var loop := true
var speed := 1.0
var scale_px := 300.0
var show_skeleton := false
var show_ground := true
var show_ball := true
var mode := "single"
var current := "idle"
var _blend_t := 0.0
var event_log: Array = []


func _ready() -> void:
	lib = FootballAnimLibrary.get_default()
	rig = AnimRig.get_default()
	_build_ui()
	set_mode("single")


func _btn(p: Node, t: String, cb: Callable) -> void:
	var b := Button.new()
	b.text = t
	b.pressed.connect(cb)
	p.add_child(b)


func _build_ui() -> void:
	set_anchors_preset(Control.PRESET_FULL_RECT)
	var bg := ColorRect.new()
	bg.color = Color(0.2, 0.42, 0.22)
	bg.set_anchors_preset(Control.PRESET_FULL_RECT)
	add_child(bg)
	stage = Node2D.new()
	add_child(stage)
	overlay = Node2D.new()
	overlay.z_index = 400
	overlay.draw.connect(_draw_overlay)
	add_child(overlay)
	var bar := HBoxContainer.new()
	bar.position = Vector2(8, 8)
	add_child(bar)
	cat_select = OptionButton.new()
	var cats := {}
	for id: Variant in lib.ids():
		cats[String(lib.entries[id]["category"])] = true
	var cl := cats.keys()
	cl.sort()
	for c: String in cl:
		cat_select.add_item(c)
	cat_select.item_selected.connect(func(_i: int) -> void: _fill())
	bar.add_child(cat_select)
	clip_select = OptionButton.new()
	clip_select.item_selected.connect(func(i: int) -> void: select_clip(clip_select.get_item_text(i)))
	bar.add_child(clip_select)
	_btn(bar, "Play/Pause", func() -> void: playing = not playing)
	_btn(bar, "Replay", func() -> void: replay())
	var lp := CheckBox.new()
	lp.text = "Loop"
	lp.button_pressed = true
	lp.toggled.connect(func(on: bool) -> void: loop = on)
	bar.add_child(lp)
	var sp := OptionButton.new()
	for s: float in [0.25, 0.5, 1.0, 1.5, 2.0]:
		sp.add_item("%.2fx" % s)
	sp.select(2)
	sp.item_selected.connect(func(i: int) -> void: set_speed([0.25, 0.5, 1.0, 1.5, 2.0][i]))
	bar.add_child(sp)
	var sc := OptionButton.new()
	for s: int in [64, 96, 128, 192, 256, 300, 420]:
		sc.add_item("%d px" % s)
	sc.select(5)
	sc.item_selected.connect(func(i: int) -> void: set_scale_px([64, 96, 128, 192, 256, 300, 420][i]))
	bar.add_child(sc)
	for k: String in ["skeleton", "ground", "ball"]:
		var cb := CheckBox.new()
		cb.text = k
		cb.button_pressed = k != "skeleton"
		cb.toggled.connect(func(on: bool) -> void: set_overlay(k, on))
		bar.add_child(cb)
	mode_select = OptionButton.new()
	for m: String in COMPARE.keys():
		mode_select.add_item(m)
	mode_select.item_selected.connect(func(i: int) -> void: set_mode(mode_select.get_item_text(i)))
	bar.add_child(mode_select)
	info = RichTextLabel.new()
	info.position = Vector2(8, 48)
	info.size = Vector2(430, 420)
	info.add_theme_font_size_override("normal_font_size", 13)
	info.scroll_active = false
	add_child(info)
	_fill()


func _fill() -> void:
	clip_select.clear()
	var cat := cat_select.get_item_text(cat_select.selected)
	var ids := lib.ids()
	ids.sort()
	for id: String in ids:
		if String(lib.entries[id]["category"]) == cat:
			clip_select.add_item(id)


func _clear() -> void:
	for p: AnimPlayer in players:
		p.queue_free()
	for c: MeshCharacter in chars:
		c.queue_free()
	players.clear()
	chars.clear()
	labels.clear()


func _spawn(x: float) -> AnimPlayer:
	var c: MeshCharacter = (load(SCENE) as PackedScene).instantiate()
	stage.add_child(c)
	if c.pose == null:
		c.build_character()
	c.set_visual_height(scale_px)
	c.position = Vector2(x, 690)
	chars.append(c)
	var p := AnimPlayer.new()
	p.auto_process = false
	add_child(p)
	p.setup(c, rig)
	p.anim_event.connect(func(eid: String, t: float, _pl: Dictionary, _b: Variant) -> void:
		event_log.push_front("%s  %.3f s  (%s)" % [eid, t, p.clip.animation_id if p.clip != null else ""])
		event_log.resize(mini(event_log.size(), 10)))
	players.append(p)
	return p


func set_mode(m: String) -> void:
	mode = m
	_clear()
	var list: Array = COMPARE.get(m, [])
	if list.is_empty():
		var p := _spawn(820)
		labels.append(current)
		lib.play(p, current, true)
	else:
		var n := list.size()
		for i in n:
			var p := _spawn(560.0 + i * (900.0 / maxf(n - 1, 1)) if n > 1 else 820.0)
			var id: String = list[i]
			if id.begins_with("@"):
				p.play(AnimClipLibrary.get_clip(id.substr(1)))
				labels.append(id.get_file().get_basename() + " (Module 07)")
			elif id.begins_with("#"):
				labels.append("Module 07 linear crossfade" if id == "#linear" else "Module 08 ground-aware crossfade")
				p.play(lib.clip("run"))
			else:
				lib.play(p, id, true)
				labels.append(id)
	_blend_t = 0.0
	overlay.queue_redraw()


func select_clip(id: String) -> void:
	current = id
	set_mode("single")


func replay() -> void:
	set_mode(mode)


func set_speed(s: float) -> void:
	speed = s
	for p: AnimPlayer in players:
		p.set_speed(s)


func set_scale_px(px: float) -> void:
	scale_px = px
	for c: MeshCharacter in chars:
		c.set_visual_height(px)


func set_overlay(k: String, on: bool) -> void:
	match k:
		"skeleton":
			show_skeleton = on
		"ground":
			show_ground = on
		"ball":
			show_ball = on
	overlay.queue_redraw()


## deterministic stepping (used by tests / review captures and by _process)
func step(dt: float) -> void:
	if mode == "blend_m07_vs_ground_aware_m08":
		_blend_t += dt
		var k := int(round(_blend_t * 60.0))
		if k == 30 or k == 90:
			var to := "short_pass" if k == 30 else "idle"
			for i in players.size():
				var prof := lib.profile_for(players[i].clip, lib.clip(to))
				players[i].play_with_profile(lib.clip(to), {"blend_seconds": maxf(0.3, float(prof.get("blend_seconds", 0.15))), "ground_aware": i == 1})
	for p: AnimPlayer in players:
		p.advance(dt)
		if loop and p.state == AnimPlayer.State.FINISHED:
			p.play(p.clip)
	if loop and mode == "blend_m07_vs_ground_aware_m08" and _blend_t > 2.2:
		set_mode(mode)
	overlay.queue_redraw()
	_update_info()


func _process(delta: float) -> void:
	if playing:
		step(delta * 1.0)


func _update_info() -> void:
	if players.is_empty():
		return
	var p := players[0]
	var lines := ["[b]%s[/b]  mode %s" % [labels[0] if not labels.is_empty() else "", mode]]
	if p.clip != null:
		lines.append("t = %.3f / %.3f s  speed %.2fx  state %s" % [p.time, p.clip.duration, p.speed, p.state_name()])
		var e: Dictionary = lib.entries.get(p.clip.animation_id, {})
		if not e.is_empty():
			lines.append("validation %s · visual review %s" % [e.get("validation_status", "?"), e.get("visual_review_status", "?")])
			var evs := []
			for ev: Variant in e.get("events", []):
				evs.append("%s@%.2f" % [(ev as Dictionary)["event_id"], float((ev as Dictionary)["time_seconds"])])
			lines.append("events: " + ", ".join(evs))
	lines.append("[i]last events:[/i]")
	lines.append_array(event_log.slice(0, 6))
	info.text = "\n".join(lines)


func _draw_overlay() -> void:
	var fc := FootContacts.get_default()
	var font := ThemeDB.fallback_font
	for i in chars.size():
		var c := chars[i]
		var xf := c.visual_root.get_global_transform() if c.visual_root != null else c.get_global_transform()
		var mp := func(q: Vector2) -> Vector2: return xf * q
		if i < labels.size():
			overlay.draw_string(font, c.position + Vector2(-90, 40), labels[i], HORIZONTAL_ALIGNMENT_LEFT, 260, 15, Color.WHITE)
		if show_ground:
			var s := fc.sample(c)
			for side: String in FootContacts.SIDES:
				var gy := float(fc.sides[side]["ground_y"])
				overlay.draw_line(mp.call(Vector2(-300, gy)), mp.call(Vector2(300, gy)), Color(1, 1, 1, 0.35), 1.0)
				var col := Color(0.3, 1, 0.4) if String(s[side]["state"]) == "PLANTED" else (Color(1, 0.25, 0.25) if float(s[side]["penetration_px"]) > 2.0 else Color(1, 0.95, 0.3))
				overlay.draw_circle(mp.call(fc.point(c, side, "foot_pivot")), 4.0, col)
		if show_skeleton:
			var g := rig.joint_positions(players[i].current_pose()["rotation"] if i < players.size() else {}, {})
			for b: String in rig.bones:
				overlay.draw_line(mp.call(g[b]["start"]), mp.call(g[b]["end"]), Color(0.3, 0.8, 1.0), 2.0)
		if show_ball and i < players.size() and players[i].clip != null:
			var bc: Variant = (players[i].clip.data.get("metadata", {}) as Dictionary).get("ball_contact")
			if bc is Dictionary and (bc as Dictionary).has("contact_position"):
				var cp: Array = (bc as Dictionary)["contact_position"]
				var p0 := Vector2(float(cp[0]), float(cp[1]))
				var c0: Vector2 = mp.call(p0)
				overlay.draw_arc(c0, (mp.call(p0 + Vector2(40, 0)) as Vector2).distance_to(c0), 0, TAU, 32, Color.WHITE, 2.0)
