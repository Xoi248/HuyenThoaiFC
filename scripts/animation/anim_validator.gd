class_name AnimValidator
extends RefCounted
## Module 07 - clip validation (same rules and codes as tools/animation_authoring/anim_core.py validate()).
## Never modifies the clip, never clamps. Status: REJECTED (errors) | NEEDS_REVIEW (warnings, e.g. STRESS samples) | VALIDATED.
## VALIDATED != APPROVED; APPROVED is only accepted with metadata.approval_record (owner decision) and is never set here.

const LOOP_MODES := ["loop", "once"]
const ROOT_MODES := ["in_place"]
const CATEGORIES := ["probe", "locomotion", "action", "idle", "transition", "test", "ball_control", "passing", "shooting", "defending", "aerial", "reaction", "goalkeeper"]
const QUALITY := ["DRAFT", "VALIDATED", "NEEDS_REVIEW", "REJECTED", "APPROVED"]
const TRACK_TYPES := ["rotation_delta_degrees", "position_delta_px", "scale"]
const REQUIRED := ["schema", "schema_version", "animation_id", "rig_family_id", "compatible_rig_version", "rig_signature", "duration_seconds",
	"authoring_fps", "loop_mode", "root_motion_mode", "tracks", "events"]


static func _e(lst: Array, code: String, msg: String, path: String = "", t: float = -1.0) -> void:
	var d := {"code": code, "message": msg, "path": path}
	if t >= 0.0:
		d["time_seconds"] = t
	lst.append(d)


static func _num(v: Variant) -> bool:
	return (typeof(v) == TYPE_FLOAT or typeof(v) == TYPE_INT) and is_finite(float(v))


static func validate(d: Variant, rig: AnimRig = null, subframes: int = 2) -> Dictionary:
	var r := rig if rig != null else AnimRig.get_default()
	var E := []
	var W := []
	if typeof(d) != TYPE_DICTIONARY:
		_e(E, "E_NOT_OBJECT", "clip must be a JSON object")
		return {"status": "REJECTED", "errors": E, "warnings": W, "samples": {}}
	var c: Dictionary = d
	for k: String in REQUIRED:
		if not c.has(k):
			_e(E, "E_MISSING_FIELD", "missing field '%s'" % k, k)
	for k: Variant in c.keys():
		if not String(k) in AnimClip.TOP_FIELDS:
			_e(W, "W_UNKNOWN_FIELD", "unknown top-level field '%s' (kept, ignored)" % k, String(k))
	if c.has("schema") and String(c["schema"]) != AnimClip.SCHEMA_ID:
		_e(E, "E_SCHEMA", "schema must be '%s'" % AnimClip.SCHEMA_ID, "schema")
	if c.has("schema_version") and not (_num(c["schema_version"]) and float(c["schema_version"]) == float(AnimClip.SCHEMA_VERSION)):
		_e(E, "E_SCHEMA_VERSION", "unsupported schema_version %s (supported: %d)" % [c["schema_version"], AnimClip.SCHEMA_VERSION], "schema_version")
	if c.has("rig_family_id") and String(c["rig_family_id"]) != r.rig_family_id():
		_e(E, "E_RIG_FAMILY", "rig_family_id %s != %s" % [c["rig_family_id"], r.rig_family_id()], "rig_family_id")
	if c.has("rig_signature") and String(c["rig_signature"]) != r.signature:
		_e(E, "E_RIG_SIGNATURE", "rig_signature does not match the accepted rig (bones / parents / rest transforms changed)", "rig_signature")
	var dur := -1.0
	if c.has("duration_seconds"):
		if not _num(c["duration_seconds"]) or float(c["duration_seconds"]) <= 0.0 or float(c["duration_seconds"]) > 60.0:
			_e(E, "E_DURATION", "duration_seconds must be finite, > 0 and <= 60 (got %s)" % [c["duration_seconds"]], "duration_seconds")
		else:
			dur = float(c["duration_seconds"])
	if c.has("authoring_fps") and not (_num(c["authoring_fps"]) and float(c["authoring_fps"]) in [24.0, 30.0, 60.0]):
		_e(E, "E_FPS", "authoring_fps must be 24, 30 or 60 (got %s)" % [c["authoring_fps"]], "authoring_fps")
	if c.has("loop_mode") and not String(c["loop_mode"]) in LOOP_MODES:
		_e(E, "E_LOOP_MODE", "loop_mode must be one of %s" % [LOOP_MODES], "loop_mode")
	if c.has("root_motion_mode") and not String(c["root_motion_mode"]) in ROOT_MODES:
		_e(E, "E_ROOT_MODE", "root_motion_mode must be one of %s in Module 07" % [ROOT_MODES], "root_motion_mode")
	if c.has("quality_status") and not String(c["quality_status"]) in QUALITY:
		_e(E, "E_QUALITY", "quality_status must be one of %s" % [QUALITY], "quality_status")
	if String(c.get("quality_status", "")) == "APPROVED":
		var md: Variant = c.get("metadata", {})
		if typeof(md) != TYPE_DICTIONARY or not (md as Dictionary).get("approval_record", null):
			_e(E, "E_APPROVED_WITHOUT_RECORD", "APPROVED requires metadata.approval_record (owner acceptance); validators never set it", "quality_status")
	if c.has("category") and not String(c["category"]) in CATEGORIES:
		_e(W, "W_CATEGORY", "unknown category %s" % c["category"], "category")
	var tracks: Variant = c.get("tracks", {})
	if typeof(tracks) != TYPE_DICTIONARY:
		_e(E, "E_TRACKS", "tracks must be an object {bone_id: {track_type: [keys]}}", "tracks")
		tracks = {}
	for b: Variant in (tracks as Dictionary).keys():
		var bid := String(b)
		if not r.has_bone(bid):
			_e(E, "E_UNKNOWN_BONE", "unknown bone '%s'" % bid, "tracks.%s" % bid)
			continue
		var tr: Variant = tracks[b]
		if typeof(tr) != TYPE_DICTIONARY:
			_e(E, "E_TRACK_TYPE", "bone track must be an object", "tracks.%s" % bid)
			continue
		for tt: Variant in (tr as Dictionary).keys():
			var p := "tracks.%s.%s" % [bid, tt]
			if not String(tt) in TRACK_TYPES:
				_e(E, "E_TRACK_TYPE", "invalid track type '%s'" % tt, p)
				continue
			if String(tt) == "scale":
				_e(E, "E_SCALE_NOT_ALLOWED", "scale tracks are not allowed for '%s' (rig proportions are fixed)" % bid, p)
				continue
			var pol: Variant = null
			if String(tt) == "position_delta_px":
				pol = r.translation_policy(bid)
				if pol == null:
					_e(E, "E_TRANSLATION_NOT_ALLOWED", "translation is not allowed for '%s'" % bid, p)
					continue
			var keys: Variant = tr[tt]
			if typeof(keys) != TYPE_ARRAY or (keys as Array).is_empty():
				_e(E, "E_EMPTY_TRACK", "track must be a non-empty list of keys", p)
				continue
			var seen := {}
			var good: Array = []
			for i in (keys as Array).size():
				var k: Variant = keys[i]
				var kp := "%s[%d]" % [p, i]
				if typeof(k) != TYPE_DICTIONARY or not (k as Dictionary).has("time_seconds") or not (k as Dictionary).has("value"):
					_e(E, "E_KEY", "key must be {time_seconds, value, interpolation}", kp)
					continue
				var ts: Variant = k["time_seconds"]
				var v: Variant = k["value"]
				if not _num(ts):
					_e(E, "E_NONFINITE", "time_seconds is not a finite number", kp)
					continue
				var tf := float(ts)
				if tf < 0.0:
					_e(E, "E_NEG_TIME", "negative time %s" % tf, kp)
				if dur > 0.0 and tf > dur + AnimClip.EPS_T:
					_e(E, "E_TIME_OUT_OF_RANGE", "time %s > duration %s" % [tf, dur], kp)
				var tk := snappedf(tf, 0.000001)
				if seen.has(tk):
					_e(E, "E_DUPLICATE_KEY", "duplicate key at t=%s" % tf, kp)
				seen[tk] = true
				if not String((k as Dictionary).get("interpolation", "linear")) in AnimClip.INTERP:
					_e(E, "E_BAD_INTERP", "interpolation %s not in %s" % [(k as Dictionary).get("interpolation"), AnimClip.INTERP.keys()], kp)
				if String(tt) == "rotation_delta_degrees":
					if not _num(v):
						_e(E, "E_NONFINITE", "rotation value must be a finite number (degrees)", kp)
						continue
					var cls := r.classify_bone(bid, float(v))
					if cls == "INVALID":
						_e(E, "E_LIMIT_INVALID", "%s %.2f deg is beyond the stress limit %s" % [bid, float(v), r.stress_range(bid)], kp)
					elif cls == "STRESS":
						_e(W, "W_LIMIT_STRESS", "%s %.2f deg is in the STRESS range (soft %s)" % [bid, float(v), r.soft_range(bid)], kp)
					good.append(k)
				else:
					if not (typeof(v) == TYPE_ARRAY and (v as Array).size() == 2 and _num(v[0]) and _num(v[1])):
						_e(E, "E_NONFINITE", "position value must be [x, y] finite px", kp)
						continue
					var px: Array = pol["x_px"]
					var py: Array = pol["y_px"]
					if float(v[0]) < float(px[0]) or float(v[0]) > float(px[1]) or float(v[1]) < float(py[0]) or float(v[1]) > float(py[1]):
						_e(E, "E_TRANSLATION_RANGE", "%s offset %s outside %sx%s px" % [bid, v, px, py], kp)
			if String(tt) == "rotation_delta_degrees":
				good.sort_custom(func(a: Dictionary, b2: Dictionary) -> bool: return float(a["time_seconds"]) < float(b2["time_seconds"]))
				for i in range(1, good.size()):
					if absf(float(good[i]["value"]) - float(good[i - 1]["value"])) > 180.0:
						_e(W, "W_LONG_ROTATION", "%s: %s -> %s deg rotates more than 180 deg between keys" % [bid, good[i - 1]["value"], good[i]["value"]], p)
	var evs: Variant = c.get("events", [])
	if typeof(evs) != TYPE_ARRAY:
		_e(E, "E_EVENT", "events must be a list", "events")
		evs = []
	var seen_ev := {}
	for i in (evs as Array).size():
		var e: Variant = evs[i]
		var p := "events[%d]" % i
		if typeof(e) != TYPE_DICTIONARY or typeof((e as Dictionary).get("event_id", null)) != TYPE_STRING or String(e["event_id"]) == "":
			_e(E, "E_EVENT", "event needs a non-empty string event_id", p)
			continue
		var t: Variant = (e as Dictionary).get("time_seconds", null)
		if not _num(t) or float(t) < 0.0 or (dur > 0.0 and float(t) > dur + AnimClip.EPS_T):
			_e(E, "E_EVENT_TIME", "event time %s outside [0, duration]" % [t], p)
			continue
		var bone: Variant = (e as Dictionary).get("bone_id", null)
		if bone != null and not r.has_bone(String(bone)):
			_e(E, "E_EVENT_BONE", "event bone '%s' unknown" % bone, p)
		if (e as Dictionary).has("payload") and typeof(e["payload"]) != TYPE_DICTIONARY:
			_e(E, "E_EVENT_PAYLOAD", "payload must be an object", p)
		var key := "%s@%s" % [e["event_id"], snappedf(float(t), 0.000001)]
		if seen_ev.has(key):
			_e(E, "E_EVENT_DUPLICATE", "duplicate event %s at %s" % [e["event_id"], t], p)
		seen_ev[key] = true
		if String(c.get("loop_mode", "")) == "loop" and dur > 0.0 and absf(float(t) - dur) <= AnimClip.EPS_T:
			_e(E, "E_EVENT_LOOP_END", "loop clip: put the event at 0.0, not at duration (would fire twice per cycle boundary)", p)
	var samples := {}
	if E.is_empty() and dur > 0.0:
		var clip := AnimClip.from_dict(c)
		samples = continuity(clip, r, subframes)
		E.append_array(samples["errors"])
		W.append_array(samples["warnings"])
		samples.erase("errors")
		samples.erase("warnings")
	var status := "REJECTED" if not E.is_empty() else ("NEEDS_REVIEW" if not W.is_empty() else "VALIDATED")
	return {"status": status, "errors": E, "warnings": W, "samples": samples}


static func sample_times(clip: AnimClip, subframes: int = 2) -> PackedFloat64Array:
	var d := clip.duration
	var f := float(clip.fps)
	var tset := {}
	var n := int(floor(d * f + 1e-9))
	for i in n + 1:
		tset[snappedf(float(i) / f, 0.000001)] = true
	tset[snappedf(d, 0.000001)] = true
	for trk: Dictionary in clip.rot_tracks + clip.pos_tracks:
		for t: float in (trk["times"] as PackedFloat64Array):
			if t >= 0.0 and t <= d:
				tset[snappedf(t, 0.000001)] = true
	var base: Array = tset.keys()
	base.sort()
	for i in range(1, base.size()):
		for s in range(1, subframes + 1):
			tset[snappedf(float(base[i - 1]) + (float(base[i]) - float(base[i - 1])) * float(s) / float(subframes + 1), 0.000001)] = true
	var all: Array = tset.keys()
	all.sort()
	return PackedFloat64Array(all)


static func continuity(clip: AnimClip, r: AnimRig, subframes: int = 2) -> Dictionary:
	var E := []
	var W := []
	var ts := sample_times(clip, subframes)
	var counts := {"PRODUCTION": 0, "STRESS": 0, "INVALID": 0}
	var bad := []
	for t: float in ts:
		var ev := clip.evaluate(t)
		var cp := r.classify_pose(ev["rotation"])
		counts[cp["class"]] = int(counts[cp["class"]]) + 1
		if String(cp["class"]) != "PRODUCTION":
			bad.append({"time_seconds": snappedf(t, 0.000001), "class": cp["class"], "bones": cp["bones"]})
	if int(counts["INVALID"]) > 0:
		var f: Dictionary = bad.filter(func(x: Dictionary) -> bool: return x["class"] == "INVALID")[0]
		_e(E, "E_SAMPLE_INVALID", "%d samples beyond stress limits (first t=%s %s)" % [counts["INVALID"], f["time_seconds"], f["bones"]], "samples", f["time_seconds"])
	if int(counts["STRESS"]) > 0:
		var f: Dictionary = bad.filter(func(x: Dictionary) -> bool: return x["class"] == "STRESS")[0]
		_e(W, "W_SAMPLE_STRESS", "%d samples in the STRESS range (first t=%s %s) - not production" % [counts["STRESS"], f["time_seconds"], f["bones"]], "samples", f["time_seconds"])
	var a := clip.evaluate(0.0)
	var b := clip.evaluate(clip.duration)
	var loop_rot := 0.0
	var ra: Dictionary = a["rotation"]
	var rb: Dictionary = b["rotation"]
	for k: Variant in ra.keys() + rb.keys():
		loop_rot = maxf(loop_rot, absf(float(ra.get(k, 0.0)) - float(rb.get(k, 0.0))))
	var loop_pos := 0.0
	var pa: Dictionary = a["position"]
	var pb: Dictionary = b["position"]
	for k: Variant in pa.keys() + pb.keys():
		var dv: Vector2 = (pa.get(k, Vector2.ZERO) as Vector2) - (pb.get(k, Vector2.ZERO) as Vector2)
		loop_pos = maxf(loop_pos, maxf(absf(dv.x), absf(dv.y)))
	var h := 1.0 / float(maxi(clip.fps, 1))
	var v0: Dictionary = clip.evaluate(minf(h, clip.duration))["rotation"]
	var v1: Dictionary = clip.evaluate(maxf(clip.duration - h, 0.0))["rotation"]
	var seam := 0.0
	for k: Variant in v0.keys() + v1.keys():
		seam = maxf(seam, absf((float(v0.get(k, 0.0)) - float(ra.get(k, 0.0))) / h - (float(rb.get(k, 0.0)) - float(v1.get(k, 0.0))) / h))
	var drift: Vector2 = (pb.get("root", Vector2.ZERO) as Vector2) - (pa.get("root", Vector2.ZERO) as Vector2)
	if clip.looping:
		if loop_rot > 0.01 or loop_pos > 0.01:
			_e(E, "E_LOOP_DISCONTINUITY", "loop clip: first/last pose differ (rotation %.3f deg, position %.3f px)" % [loop_rot, loop_pos], "tracks")
		if seam > 360.0:
			_e(W, "W_LOOP_VELOCITY", "velocity jump at the loop seam %.0f deg/s" % seam, "tracks")
		if String(clip.data.get("root_motion_mode", "")) == "in_place" and maxf(absf(drift.x), absf(drift.y)) > 0.01:
			_e(E, "E_ROOT_DRIFT", "in-place loop accumulates root displacement %s px per cycle" % drift, "tracks.root")
	return {"errors": E, "warnings": W, "sample_count": ts.size(), "classes": counts, "non_production_samples": bad.slice(0, 50),
		"loop": {"pose_delta_deg": loop_rot, "position_delta_px": loop_pos, "seam_velocity_jump_deg_s": seam},
		"root": {"end_minus_start_px": [drift.x, drift.y]}}


## Interactive validation (editor feedback, cheap): limit class of one pose (no rendering).
static func quick_pose(rot_deg: Dictionary, rig: AnimRig = null) -> Dictionary:
	var r := rig if rig != null else AnimRig.get_default()
	return r.classify_pose(rot_deg)


## Geometry of the accepted Godot skinning at the current pose of a built MeshCharacter (CPU mirror of the Polygon2D
## skinning, MeshDebugRenderer.deformed_character_vertices): inverted / degenerate triangles, max edge stretch, min area ratio.
static func geometry(c: MeshCharacter, rest_cache: Dictionary) -> Dictionary:
	var inv := 0
	var deg := 0
	var worst_tri := {}
	var min_ratio := 1e9
	var max_stretch := 0.0
	var min_stretch := 1e9
	for part_id: String in ["neck", "torso", "arm_near", "arm_far", "pelvis", "leg_near", "leg_far"]:
		var pg: Polygon2D = c.mesh_builder.get_mesh_renderer(part_id)
		if pg == null:
			continue
		var v := MeshDebugRenderer.deformed_character_vertices(c, pg)
		if not rest_cache.has(part_id):
			rest_cache[part_id] = {"v": v, "tri": _tris(pg)}
		var rv: PackedVector2Array = rest_cache[part_id]["v"]
		var tri: PackedInt32Array = rest_cache[part_id]["tri"]
		for i in range(0, tri.size(), 3):
			var a := tri[i]
			var b := tri[i + 1]
			var cc := tri[i + 2]
			var a0 := (rv[b] - rv[a]).cross(rv[cc] - rv[a])
			var a1 := (v[b] - v[a]).cross(v[cc] - v[a])
			var ratio := a1 / a0 if absf(a0) > 1e-9 else 1.0
			if ratio <= 0.0:
				inv += 1
			elif ratio < 0.01:
				deg += 1
			if ratio < min_ratio:
				min_ratio = ratio
				worst_tri = {"part": part_id, "triangle": i / 3, "area_ratio": ratio}
			for e: Array in [[a, b], [b, cc], [cc, a]]:
				var l0 := rv[e[0]].distance_to(rv[e[1]])
				if l0 > 1e-6:
					var s := v[e[0]].distance_to(v[e[1]]) / l0
					max_stretch = maxf(max_stretch, s)
					min_stretch = minf(min_stretch, s)
	return {"inverted": inv, "degenerate": deg, "min_area_ratio": min_ratio, "max_edge_stretch": max_stretch, "min_edge_stretch": min_stretch,
		"worst_triangle": worst_tri}


static func _tris(pg: Polygon2D) -> PackedInt32Array:
	var out := PackedInt32Array()
	for poly: Variant in pg.polygons:
		var p := PackedInt32Array(poly)
		for i in range(1, p.size() - 1):
			out.append(p[0])
			out.append(p[i])
			out.append(p[i + 1])
	return out
