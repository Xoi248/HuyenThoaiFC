class_name CharacterDebugRenderer
extends Node2D
## Debug overlay drawn under the assembler's DebugRoot (never into textures / VisualRoot).
## Draws in the assembler's local space, so it follows set_visual_height() and group transforms.

const PART_COLOR := Color(0.1, 0.8, 1.0, 0.9)
const ORIGIN_COLOR := Color(1.0, 0.2, 0.2, 1.0)
const GROUND_COLOR := Color(1.0, 0.85, 0.1, 0.9)
const PIVOT_COLOR := Color(1.0, 0.3, 1.0, 1.0)

var assembler: CharacterAssembler = null
var show_bounds: bool = false
var show_ids: bool = false
var show_origin: bool = true
var show_ground: bool = true
var show_pivots: bool = false
var show_layers: bool = false
var line_width: float = 1.0



func attach(a: CharacterAssembler) -> void:
	assembler = a
	if get_parent() != null:
		get_parent().remove_child(self)
	a.debug_root.add_child(self)
	queue_redraw()


func _process(_delta: float) -> void:
	if visible:
		queue_redraw()


func _part_xf(p: CharacterPart) -> Transform2D:
	return assembler.get_global_transform().affine_inverse() * p.node.get_global_transform()


func _draw() -> void:
	if assembler == null or assembler.definition == null or assembler.visual_root == null:
		return
	var s := assembler.get_visual_scale()
	var font := ThemeDB.fallback_font
	var fs := 14
	if show_ground:
		var b := assembler.get_character_bounds()
		draw_line(Vector2(b.position.x - 60.0, 0.0), Vector2(b.end.x + 60.0, 0.0), GROUND_COLOR, line_width)
	if show_origin:
		draw_line(Vector2(-10, 0), Vector2(10, 0), ORIGIN_COLOR, line_width * 2.0)
		draw_line(Vector2(0, -10), Vector2(0, 10), ORIGIN_COLOR, line_width * 2.0)
		draw_circle(Vector2.ZERO, 2.5, ORIGIN_COLOR)
	for p: CharacterPart in assembler.parts.values():
		if not p.node.is_visible_in_tree():
			continue
		var xf := _part_xf(p)
		if show_bounds:
			var r := Rect2(Vector2.ZERO, p.texture_size)
			var pts := PackedVector2Array([xf * r.position, xf * Vector2(r.end.x, r.position.y), xf * r.end,
				xf * Vector2(r.position.x, r.end.y), xf * r.position])
			draw_polyline(pts, PART_COLOR, line_width)
		if show_ids or show_layers:
			var label := ""
			if show_ids:
				label = p.id
			if show_layers:
				label += ("" if label == "" else " ") + "z%d" % p.layer_index
			draw_string(font, xf * Vector2(2, 14), label, HORIZONTAL_ALIGNMENT_LEFT, -1, fs, PART_COLOR)
		if show_pivots and p.test_pivot_hint != null:
			# test pivot (character space at rest) -> follows the part's group transform; NOT an anatomical joint
			var rest_in_root: Vector2 = p.test_pivot_hint
			var tex_pt := rest_in_root - p.rest_transform.origin
			var q := xf * tex_pt
			draw_circle(q, 4.0, PIVOT_COLOR)
			draw_string(font, q + Vector2(6, -4), "test pivot", HORIZONTAL_ALIGNMENT_LEFT, -1, 11, PIVOT_COLOR)
	if s != 1.0 and show_origin:
		draw_string(font, Vector2(12, 16), "scale %.4f" % s, HORIZONTAL_ALIGNMENT_LEFT, -1, 12, ORIGIN_COLOR)
