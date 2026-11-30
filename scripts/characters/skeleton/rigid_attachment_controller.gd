class_name RigidAttachmentController
extends RefCounted
## Module 04 temporary binding: each part Sprite2D is re-parented under ONE Bone2D with
##   bind_offset = bone_rest_character^-1 * sprite_rest_character
## so at rest the sprite stays exactly where Module 03 put it, and afterwards Godot's hierarchy gives
##   sprite_current = bone_current * bind_offset   (no per-frame script, no second binding mechanism).
## Module 05 replaces the Sprite2D with a skinned Polygon2D; nothing else depends on the parent node.
## Limitation (expected): rotating an elbow/knee moves child bones only — the one-piece arm/leg texture does not bend.

var bindings: Dictionary = {}     # part id -> {"bone": id, "bind": Transform2D}


func bind_parts(assembler: CharacterAssembler, registry: BoneRegistry, attachments: Array) -> PackedStringArray:
	var errs := PackedStringArray()
	bindings.clear()
	for a: Dictionary in attachments:
		var pid := String(a["part_id"])
		var bid := String(a["bone_id"])
		if not assembler.parts.has(pid):
			errs.append("attachment: unknown part %s" % pid)
			continue
		if not registry.has_bone(bid):
			errs.append("attachment: unknown bone %s" % bid)
			continue
		var part: CharacterPart = assembler.parts[pid]
		var bone := registry.get_bone(bid)
		# both in character space; must be computed at rest
		var sprite_rest: Transform2D = part.group_node.transform * part.rest_transform
		var bone_rest: Transform2D = registry.character_transform(bid)
		var bind: Transform2D = bone_rest.affine_inverse() * sprite_rest
		part.node.get_parent().remove_child(part.node)
		bone.add_child(part.node)
		part.node.transform = bind
		part.rest_transform = bind
		part.group_node = bone
		part.parent_group = bid
		bindings[pid] = {"bone": bid, "bind": bind}
	return errs


func get_bone_for_part(part_id: String) -> String:
	return String((bindings.get(part_id, {}) as Dictionary).get("bone", ""))
