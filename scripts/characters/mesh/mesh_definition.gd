class_name MeshDefinition
extends RefCounted
## Static mesh data (Module 05) from mesh_definition.json, shared read-only by every instance.
## Packed arrays are built once here; Polygon2D receives copy-on-write copies (per-instance mutation is safe).

const REQUIRED := ["schema_version", "mesh_set_id", "character_definition_path", "character_definition_hash",
	"skeleton_definition_path", "skeleton_definition_hash", "body_base_id", "source_image_size", "character_origin",
	"coordinate_system", "uv_convention", "triangulation_method", "deformable_parts", "rigid_parts", "meshes"]
const MESH_KEYS := ["part_id", "texture_path", "texture_hash", "texture_width", "texture_height", "source_offset",
	"vertices_texture_local", "uv_coordinates", "boundary_vertex_count", "internal_vertex_count", "triangle_indices",
	"candidate_bone_ids", "rigid_bone", "z_index"]

var path: String = ""
var data: Dictionary = {}
var errors: PackedStringArray = []
var origin: Vector2 = Vector2.ZERO
var meshes: Dictionary = {}          # part id -> Dictionary (json)
var packed: Dictionary = {}          # part id -> {"polygon", "uv", "polygons", "internal", "triangles"}

static var _cache: Dictionary = {}


static func load_cached(p: String) -> MeshDefinition:
	if _cache.has(p):
		return _cache[p]
	var d := MeshDefinition.load_from_file(p)
	if d.is_valid():
		_cache[p] = d
	return d


static func clear_cache() -> void:
	_cache.clear()


static func load_from_file(p: String) -> MeshDefinition:
	var d := MeshDefinition.new()
	d.path = p
	if not FileAccess.file_exists(p):
		d.errors.append("mesh definition not found: %s" % p)
		return d
	var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(p))
	if typeof(parsed) != TYPE_DICTIONARY:
		d.errors.append("mesh definition is not a JSON object")
		return d
	d.data = parsed
	d.validate()
	return d


func is_valid() -> bool:
	return errors.is_empty()


func validate() -> void:
	errors.clear()
	meshes.clear()
	packed.clear()
	for k: String in REQUIRED:
		if not data.has(k):
			errors.append("missing key '%s'" % k)
	if not errors.is_empty():
		return
	origin = CharacterDefinition.vec2(data["character_origin"])
	var all: Dictionary = data["meshes"]
	for pid: String in all.keys():
		var m: Dictionary = all[pid]
		for k: String in MESH_KEYS:
			if not m.has(k):
				errors.append("mesh %s: missing '%s'" % [pid, k])
		if not errors.is_empty():
			continue
		var verts: Array = m["vertices_texture_local"]
		var uvs: Array = m["uv_coordinates"]
		var tri: Array = m["triangle_indices"]
		var n := verts.size()
		if uvs.size() != n:
			errors.append("mesh %s: %d uv for %d vertices" % [pid, uvs.size(), n])
		if tri.size() % 3 != 0:
			errors.append("mesh %s: triangle index count %d not a multiple of 3" % [pid, tri.size()])
		if int(m["boundary_vertex_count"]) + int(m["internal_vertex_count"]) != n:
			errors.append("mesh %s: boundary + internal != vertex count" % pid)
		if uvs.size() != n or tri.size() % 3 != 0:
			continue        # do not pack inconsistent arrays
		var poly := PackedVector2Array()
		var uv := PackedVector2Array()
		for i in n:
			var v := CharacterDefinition.vec2(verts[i])
			if not v.is_finite():
				errors.append("mesh %s: NaN/inf vertex %d" % [pid, i])
			poly.append(v)
			uv.append(CharacterDefinition.vec2(uvs[i]))
		var polys: Array = []
		var t := 0
		while t + 2 < tri.size():
			var a := int(tri[t])
			var b := int(tri[t + 1])
			var c := int(tri[t + 2])
			if a < 0 or b < 0 or c < 0 or a >= n or b >= n or c >= n:
				errors.append("mesh %s: triangle %d has an index outside the vertex array" % [pid, t / 3])
				break
			polys.append(PackedInt32Array([a, b, c]))
			t += 3
		meshes[pid] = m
		packed[pid] = {"polygon": poly, "uv": uv, "polygons": polys, "internal": int(m["internal_vertex_count"]), "triangles": polys.size()}


func get_mesh(part_id: String) -> Dictionary:
	return meshes.get(part_id, {})
