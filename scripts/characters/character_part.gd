class_name CharacterPart
extends RefCounted
## Registry entry for one body part. Later modules access parts ONLY through the part id
## (CharacterAssembler.get_part("arm_near")), never through node paths, so the renderer
## (Sprite2D today, mesh in Module 05) or the parent (bone in Module 04) can change freely.

var id: String = ""
var node: Node2D = null                 # current renderer node: Sprite2D (Module 03/04, rigid) or Polygon2D (Module 05 mesh)
var renderer_type: String = "Sprite2D"
var texture: Texture2D = null
var texture_path: String = ""
var texture_size: Vector2 = Vector2.ZERO
var source_offset: Vector2 = Vector2.ZERO   # source-image position of the texture top-left
var rest_transform: Transform2D = Transform2D.IDENTITY   # local transform inside its group at rest
var parent_group: String = ""
var group_node: Node2D = null
var layer_index: int = 0
var bounds_character: Rect2 = Rect2()   # rest-pose rect in character local space (scale 1)
var test_pivot_hint: Variant = null     # Vector2 in character space or null (debug only, NOT a joint)
var definition: Dictionary = {}


func get_sprite() -> Sprite2D:
	return node as Sprite2D


func get_polygon() -> Polygon2D:
	return node as Polygon2D


func is_mesh() -> bool:
	return node is Polygon2D


func get_renderer_texture() -> Texture2D:
	if node is Sprite2D:
		return (node as Sprite2D).texture
	if node is Polygon2D:
		return (node as Polygon2D).texture
	return null


func set_renderer_texture(tex: Texture2D) -> void:
	if node is Sprite2D:
		(node as Sprite2D).texture = tex
	elif node is Polygon2D:
		(node as Polygon2D).texture = tex


func get_mesh_data() -> Dictionary:
	## polygon / uv / triangle count of a mesh renderer, empty for Sprite2D
	if not (node is Polygon2D):
		return {}
	var pg := node as Polygon2D
	return {"vertices": pg.polygon.size(), "uv": pg.uv.size(), "triangles": pg.polygons.size(), "internal_vertex_count": pg.internal_vertex_count}


func get_current_transform() -> Transform2D:
	return node.transform if node != null else Transform2D.IDENTITY


func is_at_rest(tolerance: float = 0.0001) -> bool:
	if node == null:
		return false
	var t := node.transform
	return t.origin.distance_to(rest_transform.origin) <= tolerance \
		and t.x.distance_to(rest_transform.x) <= tolerance and t.y.distance_to(rest_transform.y) <= tolerance
