class_name MeshDebugRenderer
extends Node2D
## Draws the geometry the Polygon2D nodes actually hold (polygon/polygons arrays). For skinned polygons the
## deformed positions are computed with the Polygon2D's own bone paths + weights (CPU linear blend skinning:
## v' = sum_i w_i * (G_i_current * G_i_rest^-1) v, character space) - the tests compare this with the GPU render.

var ch: MeshCharacter = null
var show_wire: bool = true
var show_vertices: bool = false
var vertex_filter: String = "all"          # all | boundary | internal
var show_quality: bool = false
var show_joint_regions: bool = false
var show_influence: bool = false
var show_reconstruction: bool = false
var only_part: String = ""                 # "" = all deformable parts
var line_px: float = 1.2
var veil_alpha: float = 0.0


func attach(c: MeshCharacter) -> void:
	ch = c
	if get_parent() != null:
		get_parent().remove_child(self)
	c.debug_root.add_child(self)


func _process(_d: float) -> void:
	if visible:
		queue_redraw()


static func deformed_character_vertices(c: MeshCharacter, pg: Polygon2D) -> PackedVector2Array:
	var out := PackedVector2Array()
	var base := pg.position
	var n := pg.polygon.size()
	out.resize(n)
	if pg.get_bone_count() == 0 or pg.skeleton.is_empty():
		for i in n:
			out[i] = base + pg.polygon[i]
		return out
	var sk := c.get_skeleton()
	var mats: Array[Transform2D] = []
	var ws: Array[PackedFloat32Array] = []
	for b in pg.get_bone_count():
		var bone := sk.get_node(pg.get_bone_path(b)) as Bone2D
		var e := c.get_registry().get_entry(String(bone.name))
		mats.append(c.get_registry().character_transform(e.id) * e.rest_global.affine_inverse())
		ws.append(pg.get_bone_weights(b))
	for i in n:
		var v := base + pg.polygon[i]
		var acc := Vector2.ZERO
		var wsum := 0.0
		for b in mats.size():
			var w := ws[b][i]
			if w != 0.0:
				acc += (mats[b] * v) * w
				wsum += w
		out[i] = acc / wsum if wsum > 0.0 else v
	return out


func _to_local(p: Vector2) -> Vector2:
	return ch.visual_root.transform * p


func _draw() -> void:
	if ch == null or ch.mesh_builder == null:
		return
	var inv := 1.0 / maxf(get_global_transform_with_canvas().get_scale().x, 0.0001)
	var w := line_px * inv
	if veil_alpha > 0.0:
		draw_rect(ch.get_character_bounds().grow(30.0), Color(0.93, 0.93, 0.93, veil_alpha), true)
	var defs := ch.mesh_builder.definition
	for pid: String in defs.meshes.keys():
		if only_part != "" and pid != only_part:
			continue
		var pg := ch.mesh_builder.get_mesh_renderer(pid)
		if pg == null:
			continue
		var m: Dictionary = defs.meshes[pid]
		var V := deformed_character_vertices(ch, pg)
		var L := PackedVector2Array()
		for v in V:
			L.append(_to_local(v))
		if show_quality:
			var mins: Array = m["triangle_min_angles"]
			for t in pg.polygons.size():
				var tri: PackedInt32Array = pg.polygons[t]
				var a := float(mins[t])
				var col := Color(0.86, 0, 0, 0.6) if a < 15.0 else (Color(1, 0.6, 0, 0.5) if a < 20.0 else (Color(1, 0.9, 0, 0.35) if a < 30.0 else Color(0, 0.75, 0.3, 0.3)))
				draw_colored_polygon(PackedVector2Array([L[tri[0]], L[tri[1]], L[tri[2]]]), col)
		if show_influence:
			var labels: Array = m["region_labels"]
			for t in pg.polygons.size():
				var tri: PackedInt32Array = pg.polygons[t]
				var lab := String((labels[tri[0]] as Array)[0])
				draw_colored_polygon(PackedVector2Array([L[tri[0]], L[tri[1]], L[tri[2]]]), Color.from_hsv(float(lab.hash() % 997) / 997.0, 0.6, 1.0, 0.35))
		if show_reconstruction:
			for i: int in (m["reconstructed_region_vertex_ids"] as Array):
				draw_circle(L[i], 2.5 * inv, Color(1, 0, 1, 0.8))
		if show_wire:
			for tri: PackedInt32Array in pg.polygons:
				draw_polyline(PackedVector2Array([L[tri[0]], L[tri[1]], L[tri[2]], L[tri[0]]]), Color(0.05, 0.3, 1.0, 0.85), w)
		if show_vertices:
			var B := int(m["boundary_vertex_count"])
			for i in L.size():
				if vertex_filter == "boundary" and i >= B:
					continue
				if vertex_filter == "internal" and i < B:
					continue
				draw_circle(L[i], 2.2 * inv, Color(0.9, 0.1, 0.1) if i < B else Color(0.1, 0.7, 0.2))
		if show_joint_regions:
			for r: Dictionary in (m["joint_regions"] as Array):
				var c := _to_local(pg.position + CharacterDefinition.vec2(r["centre_texture_local"]))
				draw_arc(c, float(r["deformation_radius_px"]) * ch.get_visual_scale(), 0.0, TAU, 40, Color(1, 0, 0.8, 0.9), w * 1.5)
