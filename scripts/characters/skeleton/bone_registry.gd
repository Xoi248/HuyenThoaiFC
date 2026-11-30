class_name BoneRegistry
extends RefCounted
## Per-instance registry: bone id -> Bone2D + rest data. Bone ids are the official keys;
## Skeleton2D bone indices are runtime data only (re-read after every rebuild).


class Entry:
	extends RefCounted
	var id: String = ""
	var parent_id: String = ""
	var bone: Bone2D = null
	var rest_local: Transform2D = Transform2D.IDENTITY
	var rest_global: Transform2D = Transform2D.IDENTITY      # character space (Skeleton2D space)
	var length: float = 0.0
	var definition: Dictionary = {}


var skeleton: Skeleton2D = null
var entries: Dictionary = {}           # id -> Entry
var order: PackedStringArray = []      # parent-before-child


func clear() -> void:
	entries.clear()
	order.clear()
	skeleton = null


func has_bone(bone_id: String) -> bool:
	return entries.has(bone_id)


func get_entry(bone_id: String) -> Entry:
	if not entries.has(bone_id):
		push_error("[BoneRegistry] unknown bone '%s'" % bone_id)
		return null
	return entries[bone_id]


func get_bone(bone_id: String) -> Bone2D:
	var e := get_entry(bone_id)
	return e.bone if e != null else null


func get_bone_index(bone_id: String) -> int:
	var b := get_bone(bone_id)
	return b.get_index_in_skeleton() if b != null else -1


func character_transform(bone_id: String) -> Transform2D:
	## Current bone transform in character space (Skeleton2D local space), independent of gameplay scale/placement.
	var b := get_bone(bone_id)
	if b == null or skeleton == null:
		return Transform2D.IDENTITY
	return skeleton.get_global_transform().affine_inverse() * b.get_global_transform()


func get_children_of(bone_id: String) -> PackedStringArray:
	var out := PackedStringArray()
	for id: String in order:
		if (entries[id] as Entry).parent_id == bone_id:
			out.append(id)
	return out


func get_subtree(bone_id: String) -> PackedStringArray:
	var out := PackedStringArray([bone_id])
	var i := 0
	while i < out.size():
		for c: String in get_children_of(out[i]):
			out.append(c)
		i += 1
	return out
