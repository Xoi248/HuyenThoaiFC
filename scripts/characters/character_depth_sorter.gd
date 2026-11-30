class_name CharacterDepthSorter
extends Node2D
## Fix for TD-09 (parts of several players interleaving).
##
## Problem: each part has z_index 0..9 relative to its character. With every character at the same z,
## Godot sorts ALL canvas items of the layer by z first, so every z=9 part (near arm) of every player is drawn
## above every z=8 part (head) of every player -> body parts of different players interleave.
##
## Chosen solution: character-level z bands. Every frame the CharacterAssembler children are ranked by
## ground-contact Y (global_position.y = Character Origin, i.e. the feet); rank r gets z_index = r * band.
## Parts keep their relative 0..9, so a character is always drawn as one contiguous block.
## Equal Y -> stable tie-break by child order (no flicker).
##
## Why not the alternatives:
##  * y_sort_enabled alone: Y-sort only orders items with the SAME z; part z 0..9 still dominate -> still interleaves.
##  * CanvasGroup per character: correct, but an off-screen buffer per player (22 extra passes) and its own
##    alpha compositing of the AA rim; heavier on mobile for no gain here. Kept as fallback if per-character
##    transparency fades are needed later.
## Limit: z must stay within RenderingServer.CANVAS_ITEM_Z_MIN..MAX (-4096..4096).

@export var band: int = 16              # >= 10 part layers + DebugRoot (10)
@export var base_z: int = 0
@export var auto_sort: bool = true

var last_order: Array = []


func _process(_delta: float) -> void:
	if auto_sort:
		sort_now()


func max_characters() -> int:
	return int(float(RenderingServer.CANVAS_ITEM_Z_MAX - base_z - band) / float(band)) + 1


func sort_now() -> void:
	var chars: Array = []
	var idx := 0
	for c: Node in get_children():
		if c is CharacterAssembler:
			chars.append([(c as Node2D).global_position.y, idx, c])
			idx += 1
	chars.sort_custom(func(a: Array, b: Array) -> bool:
		return a[1] < b[1] if is_equal_approx(a[0], b[0]) else a[0] < b[0])
	if chars.size() > max_characters():
		push_error("[CharacterDepthSorter] %d characters exceed the z range (max %d with band %d)" % [chars.size(), max_characters(), band])
	last_order.clear()
	for r in chars.size():
		var ch: CharacterAssembler = chars[r][2]
		ch.z_as_relative = true
		ch.z_index = clampi(base_z + r * band, RenderingServer.CANVAS_ITEM_Z_MIN, RenderingServer.CANVAS_ITEM_Z_MAX - band)
		last_order.append(ch.name)
