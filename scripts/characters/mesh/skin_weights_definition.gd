class_name SkinWeightsDefinition
extends RefCounted
## Module 06 production skin weights (metadata/skin_weights_definition_v1.json). Read-only and shared between
## instances through load_cached(): every MeshCharacter gets its own Polygon2D/Skeleton2D, only this parsed data is
## shared. Validation: schema, mesh set id, file hashes of the mesh / skeleton definitions, per-mesh vertex counts,
## dense array lengths, finite / non-negative / normalised weights, <= 4 influences, bones inside candidate_bone_ids.

const SCHEMA := "1.0.0"
const MAX_INFLUENCES := 4

static var _cache: Dictionary = {}
## Module 06.1J: validation result cache. Key = weights path + sha256 of weights / mesh / skeleton files, so any file
## change invalidates it. Hits/misses are counted for the benchmark (cache_metrics).
static var _validated: Dictionary = {}
static var cache_hits := 0
static var cache_misses := 0

var path: String = ""
var data: Dictionary = {}
var meshes: Dictionary = {}
var packed: Dictionary = {}          # part_id -> {bone_id: PackedFloat32Array}
var errors: PackedStringArray = []


static func load_cached(p: String) -> SkinWeightsDefinition:
	if _cache.has(p):
		return _cache[p]
	var d := SkinWeightsDefinition.load_from_file(p)
	if d.errors.is_empty():
		_cache[p] = d
	return d


static func clear_cache() -> void:
	_cache.clear()
	_validated.clear()
	cache_hits = 0
	cache_misses = 0


func validate_cached(mdef: MeshDefinition, mesh_path: String, skeleton_path: String, bone_ids: PackedStringArray) -> PackedStringArray:
	var key := "%s|%s|%s|%s|%s" % [path, FileAccess.get_sha256(path), FileAccess.get_sha256(mesh_path),
		FileAccess.get_sha256(skeleton_path) if skeleton_path != "" else "", ",".join(bone_ids)]
	if _validated.has(key):
		cache_hits += 1
		return _validated[key]
	cache_misses += 1
	var errs := validate_against(mdef, mesh_path, skeleton_path, bone_ids)
	_validated[key] = errs
	return errs


static func load_from_file(p: String) -> SkinWeightsDefinition:
	var d := SkinWeightsDefinition.new()
	d.path = p
	if not FileAccess.file_exists(p):
		d.errors.append("skin weights not found: %s" % p)
		return d
	var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(p))
	if typeof(parsed) != TYPE_DICTIONARY:
		d.errors.append("skin weights: invalid JSON")
		return d
	d.data = parsed
	d.meshes = d.data.get("meshes", {})
	for pid: String in d.meshes.keys():
		var m: Dictionary = d.meshes[pid]
		var pk := {}
		for bid: String in (m.get("dense_weights", {}) as Dictionary).keys():
			pk[bid] = PackedFloat32Array(m["dense_weights"][bid])
		d.packed[pid] = pk
	d.validate_schema()
	return d


func validate_schema() -> void:
	if String(data.get("schema_version", "")) != SCHEMA:
		errors.append("schema_version %s != %s" % [data.get("schema_version"), SCHEMA])
	for k: String in ["weight_set_id", "mesh_set_id", "mesh_definition_hash", "skeleton_definition_hash", "meshes"]:
		if not data.has(k):
			errors.append("missing key %s" % k)
	for pid: String in meshes.keys():
		var m: Dictionary = meshes[pid]
		for k: String in ["vertex_count", "candidate_bone_ids", "dense_weights", "per_vertex", "mesh_definition_hash", "texture_hash"]:
			if not m.has(k):
				errors.append("%s: missing %s" % [pid, k])


func validate_against(mdef: MeshDefinition, mesh_path: String, skeleton_path: String, bone_ids: PackedStringArray) -> PackedStringArray:
	var errs := PackedStringArray()
	if String(data.get("mesh_set_id", "")) != String(mdef.data.get("mesh_set_id", "")):
		errs.append("mesh_set_id %s != %s" % [data.get("mesh_set_id"), mdef.data.get("mesh_set_id")])
	if FileAccess.get_sha256(mesh_path) != String(data.get("mesh_definition_hash", "")):
		errs.append("mesh definition hash mismatch")
	if skeleton_path != "" and FileAccess.get_sha256(skeleton_path) != String(data.get("skeleton_definition_hash", "")):
		errs.append("skeleton definition hash mismatch")
	for pid: String in mdef.meshes.keys():
		if not meshes.has(pid):
			errs.append("no weights for mesh %s" % pid)
			continue
		var m: Dictionary = meshes[pid]
		var n := int((mdef.meshes[pid] as Dictionary)["vertex_count"])
		if int(m["vertex_count"]) != n:
			errs.append("%s: vertex_count %d != %d" % [pid, int(m["vertex_count"]), n])
		if String(m["texture_hash"]) != String((mdef.meshes[pid] as Dictionary)["texture_hash"]):
			errs.append("%s: texture hash differs from mesh definition" % pid)
		var cands: Array = m["candidate_bone_ids"]
		var pk: Dictionary = packed[pid]
		var sums := PackedFloat32Array()
		sums.resize(n)
		var counts := PackedInt32Array()
		counts.resize(n)
		for bid: String in pk.keys():
			if not cands.has(bid):
				errs.append("%s: bone %s not in candidate_bone_ids" % [pid, bid])
			if not bone_ids.has(bid):
				errs.append("%s: bone %s not in skeleton" % [pid, bid])
			var w: PackedFloat32Array = pk[bid]
			if w.size() != n:
				errs.append("%s/%s: %d weights for %d vertices" % [pid, bid, w.size(), n])
				continue
			for i in n:
				var v := w[i]
				if is_nan(v) or is_inf(v) or v < 0.0 or v > 1.000001:
					errs.append("%s/%s: invalid weight %f at %d" % [pid, bid, v, i])
					break
				sums[i] += v
				if v > 0.0:
					counts[i] += 1
		for i in n:
			if absf(sums[i] - 1.0) > 1e-4:
				errs.append("%s: vertex %d weight sum %f" % [pid, i, sums[i]])
				break
			if counts[i] < 1 or counts[i] > MAX_INFLUENCES:
				errs.append("%s: vertex %d has %d influences" % [pid, i, counts[i]])
				break
	return errs


func weights_for(part_id: String) -> Dictionary:
	return packed.get(part_id, {})
