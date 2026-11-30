class_name SkeletonDebugRenderer
extends Node2D
## Draws the LIVE skeleton (current Bone2D transforms) under the character's DebugRoot.
## Never touches textures or VisualRoot. Line widths stay constant on screen when zooming.

const CORE_COLOR := Color(1.0, 0.62, 0.0)
const NEAR_COLOR := Color(0.95, 0.2, 0.2)
const FAR_COLOR := Color(0.2, 0.45, 1.0)
const JOINT_COLOR := Color(1.0, 1.0, 1.0)
const TEST_PIVOT_COLOR := Color(0.1, 0.8, 0.2)
const INFERRED_COLOR := Color(0.1, 0.75, 1.0)
const VISIBLE_LM_COLOR := Color(1.0, 0.9, 0.1)

var rig: RiggedCharacter = null
var show_bones: bool = true
var show_joints: bool = true
var show_ids: bool = false
var show_lengths: bool = false
var show_axes: bool = false
var show_landmarks: bool = false
var show_test_pivots: bool = false
var show_limits: bool = false
var show_origin: bool = true
var line_px: float = 3.0
var veil_alpha: float = 0.0          # >0: translucent veil over the character so bones read clearly (textures untouched)
var veil_color: Color = Color(0.93, 0.93, 0.93)
var font_px: float = 13.0


func attach(r: RiggedCharacter) -> void:
	rig = r
	if get_parent() != null:
		get_parent().remove_child(self)
	r.debug_root.add_child(self)


func _process(_d: float) -> void:
	if visible:
		queue_redraw()


func _screen_scale() -> float:
	var s := get_global_transform_with_canvas().get_scale().x
	return s if s > 0.0001 else 1.0


func bone_color(id: String) -> Color:
	if id.ends_with("_near"):
		return NEAR_COLOR
	if id.ends_with("_far"):
		return FAR_COLOR
	return CORE_COLOR


func _to_local(char_p: Vector2) -> Vector2:
	# character space -> this node (DebugRoot space = assembler space)
	return rig.visual_root.transform * char_p


func _draw() -> void:
	if rig == null or rig.get_registry() == null or rig.get_skeleton() == null:
		return
	var reg := rig.get_registry()
	var inv := 1.0 / _screen_scale()
	var w := line_px * inv
	var font := ThemeDB.fallback_font
	var fs := maxi(6, int(font_px * inv))
	if veil_alpha > 0.0:
		var vb := rig.get_character_bounds().grow(40.0)
		draw_rect(vb, Color(veil_color, veil_alpha), true)
	if show_origin:
		var o := _to_local(Vector2.ZERO)
		draw_line(o + Vector2(-14, 0) * inv, o + Vector2(14, 0) * inv, Color.RED, w)
		draw_line(o + Vector2(0, -14) * inv, o + Vector2(0, 14) * inv, Color.RED, w)
	for id: String in reg.order:
		var e: BoneRegistry.Entry = reg.entries[id]
		var g := reg.character_transform(id)
		var a := _to_local(g.origin)
		var b := _to_local(g * Vector2(e.length, 0.0))
		var col := bone_color(id)
		if show_limits:
			var lim: Dictionary = rig.skeleton_generator.definition.limits.get(id, {})
			if lim.has("soft_deg"):
				var rng: Array = lim["soft_deg"]
				var rest_ang := (reg.character_transform(e.parent_id) * e.rest_local).get_rotation() if e.parent_id != "" else e.rest_local.get_rotation()
				var rad := minf(e.length * rig.get_visual_scale() * 0.45, 60.0 * inv)
				draw_arc(a, rad, rest_ang + deg_to_rad(float(rng[0])), rest_ang + deg_to_rad(float(rng[1])), 24, Color(col, 0.55), w * 0.7)
		if show_bones:
			var nrm := (b - a).orthogonal().normalized() * minf(6.0 * inv, (b - a).length() * 0.12)
			if id == "root":
				draw_dashed_line(a, b, Color(col, 0.8), w * 0.6, 10.0 * inv)    # control bone (ground -> pelvis)
			else:
				draw_colored_polygon(PackedVector2Array([a + nrm, b, a - nrm]), Color(col, 0.35))
				draw_line(a, b, col, w)
		if show_axes:
			var ax := 22.0 * inv
			draw_line(a, a + g.x.normalized() * ax, Color.RED, w * 0.7)
			draw_line(a, a + g.y.normalized() * ax, Color.GREEN, w * 0.7)
		if show_joints:
			draw_circle(a, 4.5 * inv, Color.BLACK)
			draw_circle(a, 3.0 * inv, JOINT_COLOR)
		if show_ids or show_lengths:
			var label := id if show_ids else ""
			if show_lengths:
				label += (" " if label != "" else "") + "%.0f" % e.length
			draw_string(font, (a + b) * 0.5 + Vector2(5, -3) * inv, label, HORIZONTAL_ALIGNMENT_LEFT, -1, fs, col)
	if show_landmarks:
		for lid: String in rig.skeleton_generator.definition.landmarks.keys():
			var lm: Dictionary = rig.skeleton_generator.definition.landmarks[lid]
			if lm.get("attached_bone") == null:
				continue
			var p := _to_local(rig.pose.get_joint_character_position(lid))
			var c := VISIBLE_LM_COLOR if String(lm["visibility"]) == "visible" else INFERRED_COLOR
			draw_arc(p, 6.0 * inv, 0.0, TAU, 16, c, w * 0.8)
			if show_ids:
				draw_string(font, p + Vector2(7, 12) * inv, lid, HORIZONTAL_ALIGNMENT_LEFT, -1, maxi(6, fs - 2), c)
	if show_test_pivots:
		for j: Dictionary in rig.definition.data["joint_hints"]:
			var p := _to_local(CharacterDefinition.vec2(j["test_pivot_character"]))
			var s := 6.0 * inv
			draw_rect(Rect2(p - Vector2(s, s), Vector2(s, s) * 2.0), TEST_PIVOT_COLOR, false, w * 0.8)
