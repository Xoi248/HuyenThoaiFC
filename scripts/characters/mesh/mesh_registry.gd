class_name MeshRegistry
extends RefCounted
## Per-instance renderer state for the hybrid character: part id -> current renderer + the detached rigid Sprite2D
## kept for restore_rigid_renderer(). Bone Registry / Part Registry stay the official lookups.


class Entry:
	extends RefCounted
	var part_id: String = ""
	var polygon: Polygon2D = null
	var sprite: Sprite2D = null            # detached while the mesh is active (never both visible)
	var sprite_parent_bone: String = ""
	var sprite_bind: Transform2D = Transform2D.IDENTITY
	var mode: String = "rigid"             # rigid | mesh_rest | mesh_bound_single | mesh_smoke_two_bone
	var bound_bones: PackedStringArray = []


var entries: Dictionary = {}


func get_entry(part_id: String) -> Entry:
	return entries.get(part_id, null)


func clear() -> void:
	for e: Entry in entries.values():
		if e.sprite != null and is_instance_valid(e.sprite) and not e.sprite.is_inside_tree():
			e.sprite.free()
		e.sprite = null
		e.polygon = null
	entries.clear()
