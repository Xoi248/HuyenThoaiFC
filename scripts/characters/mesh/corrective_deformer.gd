class_name CorrectiveDeformer
extends RefCounted
## Module 06.1H - runtime "angle-blend crease corrective" (see tools/character_factory/deformation_refine/corrective.py).
## Before Godot's Polygon2D skinning, a vertex shared ONLY by a parent bone p and its direct child c gets a rest-space offset
##   D = (v - o) * (exp(i wc d) / (wp + wc exp(i d)) - 1)       o = joint pivot (rest), d = child rotation delta (raw)
## so that LBS(v + D) = arc around the joint (no inner-crease collapse, no outer volume loss).
## d == 0 -> D == 0 exactly: the rest polygon is restored bit-for-bit (rest render pixel-identical).
## Runtime cache: a mesh is rewritten only when one of its driving joint angles changed by more than ANGLE_EPS.

const ANGLE_EPS := 1e-5

var definition: Dictionary = {}
var enabled: bool = true
var joint_enabled: Dictionary = {}      # joint id -> bool (per-joint toggle)
var updates: int = 0                    # polygon rewrites (benchmark / cache metrics)
var skipped: int = 0                    # update calls with no angle change
var _rest: Dictionary = {}              # part -> PackedVector2Array (texture-local rest polygon)
var _joints: Array = []                 # [{id, child: Bone2D, rest_rot, pivot (character space)}]
var _entries: Dictionary = {}           # part -> {ji: PackedInt32Array, vi: PackedInt32Array, wc: PackedFloat32Array}
var _last: Dictionary = {}              # part -> PackedFloat32Array of last angles per joint


static var _def_cache: Dictionary = {}   # path|sha256 -> parsed definition (shared, read-only)


static func load_definition(path: String) -> Dictionary:
	if not FileAccess.file_exists(path):
		return {}
	var key := path + "|" + FileAccess.get_sha256(path)
	if _def_cache.has(key):
		return _def_cache[key]
	var d: Variant = JSON.parse_string(FileAccess.get_file_as_string(path))
	if d is Dictionary:
		_def_cache[key] = d
		return d
	return {}


func setup(ch: RiggedCharacter, def: Dictionary, polygons: Dictionary, mesh_def: Dictionary) -> PackedStringArray:
	## polygons: part -> Polygon2D (bound, rest polygon set); mesh_def: MeshDefinition.meshes (for the source offsets)
	var errs := PackedStringArray()
	definition = def
	_joints.clear()
	for j: Dictionary in def.get("joints", []):
		var b: Bone2D = ch.get_bone(String(j["child_bone"]))
		if b == null:
			errs.append("corrective: missing bone %s" % j["child_bone"])
			continue
		joint_enabled[String(j["joint"])] = bool(j.get("enabled", true))
		_joints.append({"id": String(j["joint"]), "child": b, "rest_rot": b.get_rest().get_rotation(),
				"pivot": Vector2(float(j["pivot_character"][0]), float(j["pivot_character"][1]))})
	for pid: String in (def.get("meshes", {}) as Dictionary).keys():
		if not polygons.has(pid):
			continue
		var pg: Polygon2D = polygons[pid]
		var m: Dictionary = def["meshes"][pid]
		if pg.polygon.size() != int(m["vertex_count"]):
			errs.append("corrective: %s vertex count %d != %d" % [pid, pg.polygon.size(), int(m["vertex_count"])])
			continue
		var ji := PackedInt32Array()
		var vi := PackedInt32Array()
		var wc := PackedFloat32Array()
		var zs := PackedVector2Array()
		for e: Array in m["entries"]:
			ji.append(int(e[0]))
			vi.append(int(e[1]))
			wc.append(float(e[2]))
			# z = v - o in character space == (polygon + Polygon2D.position) - o
			zs.append(pg.polygon[int(e[1])] + pg.position - (_joints[int(e[0])]["pivot"] as Vector2))
		_rest[pid] = pg.polygon.duplicate()
		_entries[pid] = {"ji": ji, "vi": vi, "wc": wc, "z": zs, "pg": pg}
		var la := PackedFloat32Array()
		la.resize(_joints.size())
		la.fill(0.0)
		_last[pid] = la
	return errs


func _angle(ji: int) -> float:
	var j: Dictionary = _joints[ji]
	if not enabled or not bool(joint_enabled.get(j["id"], true)):
		return 0.0
	return wrapf((j["child"] as Bone2D).rotation - float(j["rest_rot"]), -PI, PI)


func apply() -> void:
	## call after the pose is applied (MeshCharacter does it in _process; renderers call it explicitly)
	var ang := PackedFloat32Array()
	ang.resize(_joints.size())
	for i in _joints.size():
		ang[i] = _angle(i)
	for pid: String in _entries.keys():
		var last: PackedFloat32Array = _last[pid]
		var changed := false
		for i in ang.size():
			if absf(ang[i] - last[i]) > ANGLE_EPS:
				changed = true
				break
		if not changed:
			skipped += 1
			continue
		_last[pid] = ang.duplicate()
		var e: Dictionary = _entries[pid]
		var poly: PackedVector2Array = (_rest[pid] as PackedVector2Array).duplicate()
		var ji: PackedInt32Array = e["ji"]
		var vi: PackedInt32Array = e["vi"]
		var wc: PackedFloat32Array = e["wc"]
		var zs: PackedVector2Array = e["z"]
		for k in vi.size():
			var d := ang[ji[k]]
			if d == 0.0:
				continue
			var w := wc[k]
			# q = exp(i w d) / ((1 - w) + w exp(i d)) - 1   (complex)
			var den := Vector2((1.0 - w) + w * cos(d), w * sin(d))
			var num := Vector2(cos(w * d), sin(w * d))
			var dd := den.x * den.x + den.y * den.y
			var q := Vector2((num.x * den.x + num.y * den.y) / dd - 1.0, (num.y * den.x - num.x * den.y) / dd)
			var z := zs[k]
			poly[vi[k]] += Vector2(z.x * q.x - z.y * q.y, z.x * q.y + z.y * q.x)
		(e["pg"] as Polygon2D).polygon = poly
		updates += 1


func restore_rest() -> void:
	for pid: String in _entries.keys():
		(_entries[pid]["pg"] as Polygon2D).polygon = _rest[pid]
		(_last[pid] as PackedFloat32Array).fill(0.0)
