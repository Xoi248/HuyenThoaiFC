class_name AnimClip
extends RefCounted
## Module 07 - canonical animation clip (JSON, schema huyen_thoai_fc.animation_clip v1) + compiled evaluation data.
## `data` is the canonical Dictionary (what is saved). compile() builds packed arrays once; evaluate() never parses JSON.
## Interpolation (per segment, taken from the LEFT key): step | linear | smooth (cubic Hermite with zero tangents:
## monotonic, never overshoots the two key values). Before the first / after the last key the value is held.
## Missing tracks evaluate to the rest-relative identity (0 deg / Vector2.ZERO) - never the previous frame's value.

const SCHEMA_ID := "huyen_thoai_fc.animation_clip"
const SCHEMA_VERSION := 1
const TOP_FIELDS := ["schema", "schema_version", "animation_id", "animation_name", "category", "rig_family_id", "compatible_rig_version",
	"rig_signature", "duration_seconds", "authoring_fps", "loop_mode", "root_motion_mode", "quality_status", "tracks", "events", "metadata"]
const INTERP := {"step": 0, "linear": 1, "smooth": 2}
const EPS_T := 1e-6

var data: Dictionary = {}
var source_path: String = ""
# compiled (immutable after compile)
var duration: float = 0.0
var fps: int = 30
var looping: bool = false
var animation_id: String = ""
var rot_tracks: Array = []        # [{bone, times: PackedFloat64Array, values: PackedFloat64Array, interp: PackedByteArray}]
var pos_tracks: Array = []        # [{bone, times, values: PackedVector2Array, interp}]
var events: Array = []            # [{event_id, time_seconds, payload, bone_id}] sorted by time
var compiled := false


static func create(id: String, duration_s: float, fps_: int = 30, loop: bool = true, rig: AnimRig = null) -> AnimClip:
	var r := rig if rig != null else AnimRig.get_default()
	var c := AnimClip.new()
	c.data = {"schema": SCHEMA_ID, "schema_version": SCHEMA_VERSION, "animation_id": id, "animation_name": id, "category": "probe",
		"rig_family_id": r.rig_family_id(), "compatible_rig_version": "06.2", "rig_signature": r.signature,
		"duration_seconds": duration_s, "authoring_fps": fps_, "loop_mode": "loop" if loop else "once", "root_motion_mode": "in_place",
		"quality_status": "DRAFT", "tracks": {}, "events": [], "metadata": {}}
	c.compile()
	return c


static func from_dict(d: Dictionary) -> AnimClip:
	var c := AnimClip.new()
	c.data = d.duplicate(true)
	c.compile()
	return c


## returns null when the file is unreadable / not a JSON object (use AnimValidator for content errors)
static func load_file(path: String) -> AnimClip:
	var f := FileAccess.open(path, FileAccess.READ)
	if f == null:
		return null
	var v: Variant = JSON.parse_string(f.get_as_text())
	if typeof(v) != TYPE_DICTIONARY:
		return null
	var c := from_dict(v)
	c.source_path = path
	return c


func save(path: String) -> Error:
	var f := FileAccess.open(path, FileAccess.WRITE)
	if f == null:
		return FileAccess.get_open_error()
	f.store_string(to_json())
	f.close()
	source_path = path
	return OK


func to_json() -> String:
	return JSON.stringify(canonical(data), " ", false, true) + "\n"


## stable ordering: TOP_FIELDS order, tracks in rig bone order, track types sorted, keys by time, events by (time, id)
static func canonical(d: Dictionary) -> Dictionary:
	var out := {}
	for k: String in TOP_FIELDS:
		if d.has(k):
			out[k] = d[k]
	for k: String in ["schema_version", "authoring_fps"]:       # integral fields stay integers (JSON.parse_string returns floats)
		if out.has(k) and typeof(out[k]) == TYPE_FLOAT and float(out[k]) == floorf(float(out[k])):
			out[k] = int(out[k])
	var extra := []
	for k: Variant in d.keys():
		if not String(k) in TOP_FIELDS:
			extra.append(String(k))
	extra.sort()
	for k: String in extra:
		out[k] = d[k]
	if typeof(out.get("tracks")) == TYPE_DICTIONARY:
		var rig := AnimRig.get_default()
		var tr: Dictionary = out["tracks"]
		var names := tr.keys()
		names.sort_custom(func(a: Variant, b: Variant) -> bool:
			var ia: int = rig.index.get(String(a), 999)
			var ib: int = rig.index.get(String(b), 999)
			return ia < ib if ia != ib else String(a) < String(b))
		var nt := {}
		for b: Variant in names:
			var bt: Variant = tr[b]
			if typeof(bt) != TYPE_DICTIONARY:
				nt[b] = bt
				continue
			var types: Array = (bt as Dictionary).keys()
			types.sort()
			var nb := {}
			for t: Variant in types:
				var keys: Variant = bt[t]
				if typeof(keys) == TYPE_ARRAY:
					var ks: Array = (keys as Array).duplicate(true)
					ks.sort_custom(func(a: Variant, b2: Variant) -> bool:
						return float((a as Dictionary).get("time_seconds", 0.0)) < float((b2 as Dictionary).get("time_seconds", 0.0)))
					var nks := []
					for k: Variant in ks:
						nks.append(_sorted_dict(k) if typeof(k) == TYPE_DICTIONARY else k)
					nb[t] = nks
				else:
					nb[t] = keys
			nt[b] = nb
		out["tracks"] = nt
	if typeof(out.get("events")) == TYPE_ARRAY:
		var ev: Array = (out["events"] as Array).duplicate(true)
		ev.sort_custom(func(a: Variant, b: Variant) -> bool:
			var ta := float((a as Dictionary).get("time_seconds", 0.0))
			var tb := float((b as Dictionary).get("time_seconds", 0.0))
			return ta < tb if ta != tb else String((a as Dictionary).get("event_id", "")) < String((b as Dictionary).get("event_id", "")))
		var ne := []
		for e: Variant in ev:
			ne.append(_sorted_dict(e) if typeof(e) == TYPE_DICTIONARY else e)
		out["events"] = ne
	if typeof(out.get("metadata")) == TYPE_DICTIONARY:
		out["metadata"] = _sorted_dict(out["metadata"])
	return out


static func _sorted_dict(d: Dictionary) -> Dictionary:
	var ks := d.keys()
	ks.sort()
	var o := {}
	for k: Variant in ks:
		o[k] = d[k]
	return o


## Build packed evaluation data. Call after every edit (AnimAuthoring does it). Invalid entries are skipped here;
## AnimValidator reports them.
func compile() -> void:
	duration = maxf(float(data.get("duration_seconds", 0.0)), 0.0)
	fps = int(data.get("authoring_fps", 30))
	looping = String(data.get("loop_mode", "once")) == "loop"
	animation_id = String(data.get("animation_id", ""))
	rot_tracks = []
	pos_tracks = []
	var tr: Variant = data.get("tracks", {})
	if typeof(tr) == TYPE_DICTIONARY:
		for b: Variant in (tr as Dictionary).keys():
			var bt: Variant = tr[b]
			if typeof(bt) != TYPE_DICTIONARY:
				continue
			for tt: String in ["rotation_delta_degrees", "position_delta_px"]:
				var keys: Variant = (bt as Dictionary).get(tt, null)
				if typeof(keys) != TYPE_ARRAY or (keys as Array).is_empty():
					continue
				var ks: Array = []
				for k: Variant in keys:
					if typeof(k) == TYPE_DICTIONARY and (k as Dictionary).has("time_seconds") and (k as Dictionary).has("value"):
						ks.append(k)
				ks.sort_custom(func(a: Dictionary, b2: Dictionary) -> bool: return float(a["time_seconds"]) < float(b2["time_seconds"]))
				var times := PackedFloat64Array()
				var ip := PackedByteArray()
				if tt == "rotation_delta_degrees":
					var vals := PackedFloat64Array()
					for k: Dictionary in ks:
						if typeof(k["value"]) in [TYPE_FLOAT, TYPE_INT]:
							times.append(float(k["time_seconds"]))
							vals.append(float(k["value"]))
							ip.append(int(INTERP.get(String(k.get("interpolation", "linear")), 1)))
					if times.size() > 0:
						rot_tracks.append({"bone": String(b), "times": times, "values": vals, "interp": ip})
				else:
					var pv := PackedVector2Array()
					for k: Dictionary in ks:
						if typeof(k["value"]) == TYPE_ARRAY and (k["value"] as Array).size() == 2:
							times.append(float(k["time_seconds"]))
							pv.append(Vector2(float(k["value"][0]), float(k["value"][1])))
							ip.append(int(INTERP.get(String(k.get("interpolation", "linear")), 1)))
					if times.size() > 0:
						pos_tracks.append({"bone": String(b), "times": times, "values": pv, "interp": ip})
	events = []
	var ev: Variant = data.get("events", [])
	if typeof(ev) == TYPE_ARRAY:
		for e: Variant in ev:
			if typeof(e) == TYPE_DICTIONARY and (e as Dictionary).has("event_id") and (e as Dictionary).has("time_seconds"):
				events.append({"event_id": String(e["event_id"]), "time_seconds": float(e["time_seconds"]),
					"payload": (e as Dictionary).get("payload", {}), "bone_id": (e as Dictionary).get("bone_id", null)})
	events.sort_custom(func(a: Dictionary, b: Dictionary) -> bool:
		return float(a["time_seconds"]) < float(b["time_seconds"]) if float(a["time_seconds"]) != float(b["time_seconds"]) else String(a["event_id"]) < String(b["event_id"]))
	compiled = true


static func seg_u(interp: int, u_in: float) -> float:
	var u := clampf(u_in, 0.0, 1.0)     # t within EPS before a key must not extrapolate the next segment
	if interp == 0:
		return 0.0
	if interp == 2:
		return u * u * (3.0 - 2.0 * u)
	return u


static func _seg_index(times: PackedFloat64Array, t: float) -> int:
	## index i of the segment [times[i], times[i+1]) containing t (binary search); -1 before, size-1 after
	if t <= times[0] + EPS_T:
		return -1
	var n := times.size()
	if t >= times[n - 1] - EPS_T:
		return n - 1
	var lo := 0
	var hi := n - 1
	while hi - lo > 1:
		var mid := (lo + hi) >> 1
		if times[mid] - EPS_T <= t:
			lo = mid
		else:
			hi = mid
	return lo


static func eval_scalar(trk: Dictionary, t: float) -> float:
	var times: PackedFloat64Array = trk["times"]
	var vals: PackedFloat64Array = trk["values"]
	var i := _seg_index(times, t)
	if i < 0:
		return vals[0]
	if i >= times.size() - 1:
		return vals[times.size() - 1]
	var span := times[i + 1] - times[i]
	var u := seg_u(int((trk["interp"] as PackedByteArray)[i]), (t - times[i]) / span if span > 0.0 else 0.0)
	return vals[i] + (vals[i + 1] - vals[i]) * u


static func eval_vec(trk: Dictionary, t: float) -> Vector2:
	var times: PackedFloat64Array = trk["times"]
	var vals: PackedVector2Array = trk["values"]
	var i := _seg_index(times, t)
	if i < 0:
		return vals[0]
	if i >= times.size() - 1:
		return vals[times.size() - 1]
	var span := times[i + 1] - times[i]
	var u := seg_u(int((trk["interp"] as PackedByteArray)[i]), (t - times[i]) / span if span > 0.0 else 0.0)
	return vals[i] + (vals[i + 1] - vals[i]) * u


## -> {"rotation": {bone: deg}, "position": {bone: Vector2}} at time t (clamped to [0, duration])
func evaluate(t: float) -> Dictionary:
	if not compiled:
		compile()
	var tc := clampf(t, 0.0, duration)
	var rot := {}
	var pos := {}
	for trk: Dictionary in rot_tracks:
		rot[trk["bone"]] = eval_scalar(trk, tc)
	for trk: Dictionary in pos_tracks:
		pos[trk["bone"]] = eval_vec(trk, tc)
	return {"rotation": rot, "position": pos}


func evaluate_frame(frame: int) -> Dictionary:
	return evaluate(float(frame) / float(maxi(fps, 1)))


func frame_count() -> int:
	return int(floor(duration * float(fps) + 1e-9)) + 1


func bones_used() -> PackedStringArray:
	var out := PackedStringArray()
	for trk: Dictionary in rot_tracks:
		if not String(trk["bone"]) in out:
			out.append(String(trk["bone"]))
	for trk: Dictionary in pos_tracks:
		if not String(trk["bone"]) in out:
			out.append(String(trk["bone"]))
	return out
