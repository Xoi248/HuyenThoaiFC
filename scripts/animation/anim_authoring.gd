class_name AnimAuthoring
extends RefCounted
## Module 07 - Animation Authoring Layer (UI-independent). Used by the Animation Editor UI AND by the headless AI API
## (tools/animation_authoring/godot/anim_cli.gd). Every clip-changing command pushes an undo snapshot; preview / scrub
## (set_time, set_pose_bone without auto-key) never changes the clip.
## Units: rotation delta degrees (rest-relative, raw - same as joint_limits), position px (character space), time seconds.

signal clip_changed
signal pose_changed
signal time_changed(t: float)

const MAX_UNDO := 200
const ROT := "rotation_delta_degrees"
const POS := "position_delta_px"

var rig: AnimRig = null
var clip: AnimClip = null
var time := 0.0
var auto_key := false
var default_interpolation := "linear"
var pose_rot: Dictionary = {}       # current editing pose (delta degrees)
var pose_pos: Dictionary = {}       # bone -> Vector2
var clipboard: Dictionary = {}       # {"keys": [{bone, track, dt, value, interpolation}]} or {"bone_transform": {...}}
var last_error := ""
var _undo: Array = []
var _redo: Array = []


func _init(r: AnimRig = null) -> void:
	rig = r if r != null else AnimRig.get_default()
	new_clip("untitled", 1.0, 30, true)


# ---------------------------------------------------------------- clip lifecycle
func new_clip(id: String, duration: float, fps: int = 30, loop: bool = true) -> void:
	clip = AnimClip.create(id, duration, fps, loop, rig)
	_undo.clear()
	_redo.clear()
	time = 0.0
	_sync_pose()
	clip_changed.emit()


func load_clip(path: String) -> Dictionary:
	var c := AnimClip.load_file(path)
	if c == null:
		last_error = "cannot read clip JSON: %s" % path
		return {"ok": false, "error": last_error}
	var rep := AnimValidator.validate(c.data, rig)
	if rep["status"] == "REJECTED":
		last_error = "invalid clip %s: %s" % [path, (rep["errors"] as Array).slice(0, 3)]
		return {"ok": false, "error": last_error, "report": rep}
	clip = c
	_undo.clear()
	_redo.clear()
	time = 0.0
	_sync_pose()
	clip_changed.emit()
	return {"ok": true, "report": rep}


func save_clip(path: String) -> Error:
	return clip.save(path)


func _snapshot() -> void:
	_undo.append(clip.data.duplicate(true))
	if _undo.size() > MAX_UNDO:
		_undo.pop_front()
	_redo.clear()


func _commit() -> void:
	clip.compile()
	_sync_pose()
	clip_changed.emit()


func can_undo() -> bool:
	return not _undo.is_empty()


func can_redo() -> bool:
	return not _redo.is_empty()


func undo() -> bool:
	if _undo.is_empty():
		return false
	_redo.append(clip.data.duplicate(true))
	clip.data = _undo.pop_back()
	_commit()
	return true


func redo() -> bool:
	if _redo.is_empty():
		return false
	_undo.append(clip.data.duplicate(true))
	clip.data = _redo.pop_back()
	_commit()
	return true


# ---------------------------------------------------------------- clip settings
func set_duration(d: float) -> bool:
	if not (is_finite(d) and d > 0.0 and d <= 60.0):
		last_error = "duration must be in (0, 60] s"
		return false
	_snapshot()
	clip.data["duration_seconds"] = d
	_commit()
	return true


func set_loop_mode(mode: String) -> bool:
	if not mode in AnimValidator.LOOP_MODES:
		last_error = "loop mode must be loop|once"
		return false
	_snapshot()
	clip.data["loop_mode"] = mode
	_commit()
	return true


func set_fps(fps: int) -> bool:
	if not fps in [24, 30, 60]:
		last_error = "authoring fps must be 24, 30 or 60"
		return false
	_snapshot()
	clip.data["authoring_fps"] = fps
	_commit()
	return true


func set_root_motion_mode(mode: String) -> bool:
	if not mode in AnimValidator.ROOT_MODES:
		last_error = "root motion mode must be in_place (Module 07)"
		return false
	_snapshot()
	clip.data["root_motion_mode"] = mode
	_commit()
	return true


# ---------------------------------------------------------------- pose (preview state, not the clip)
func set_time(t: float) -> void:
	time = clampf(t, 0.0, clip.duration)
	_sync_pose()
	time_changed.emit(time)


func frame() -> int:
	return int(round(time * float(clip.fps)))


func set_frame(f: int) -> void:
	set_time(float(f) / float(clip.fps))


func _sync_pose() -> void:
	var ev := clip.evaluate(time)
	pose_rot = ev["rotation"]
	pose_pos = ev["position"]
	pose_changed.emit()


## change one bone of the editing pose; with auto_key on, a key is written at the current time (one undo step)
func set_pose_bone(bone: String, deg: float) -> bool:
	if not rig.has_bone(bone) or not is_finite(deg):
		last_error = "unknown bone or non-finite value"
		return false
	pose_rot[bone] = deg
	if auto_key:
		return add_key(bone, time, deg)
	pose_changed.emit()
	return true


func set_pose_position(bone: String, offset: Vector2) -> bool:
	if rig.translation_policy(bone) == null:
		last_error = "translation not allowed for '%s'" % bone
		return false
	pose_pos[bone] = offset
	if auto_key:
		return add_position_key(bone, time, offset)
	pose_changed.emit()
	return true


func reset_bone(bone: String) -> void:
	set_pose_bone(bone, 0.0)


func reset_chain(bone: String) -> void:
	for b: String in rig.subtree(bone):
		pose_rot[b] = 0.0
	pose_changed.emit()


func reset_pose() -> void:
	pose_rot = {}
	pose_pos = {}
	pose_changed.emit()


# ---------------------------------------------------------------- keyframes
func _keys(bone: String, track: String, create: bool) -> Array:
	var tr: Dictionary = clip.data["tracks"]
	if not tr.has(bone):
		if not create:
			return []
		tr[bone] = {}
	var bt: Dictionary = tr[bone]
	if not bt.has(track):
		if not create:
			return []
		bt[track] = []
	return bt[track]


func _set_key_raw(bone: String, track: String, t: float, value: Variant, interp: String) -> void:
	var keys := _keys(bone, track, true)
	for k: Dictionary in keys:
		if absf(float(k["time_seconds"]) - t) <= AnimClip.EPS_T:
			k["value"] = value
			k["interpolation"] = interp
			return
	keys.append({"time_seconds": t, "value": value, "interpolation": interp})
	keys.sort_custom(func(a: Dictionary, b: Dictionary) -> bool: return float(a["time_seconds"]) < float(b["time_seconds"]))


func _check_time(t: float) -> bool:
	if not is_finite(t) or t < 0.0 or t > clip.duration + AnimClip.EPS_T:
		last_error = "time %s outside [0, %s]" % [t, clip.duration]
		return false
	return true


func add_key(bone: String, t: float, deg: float, interp: String = "") -> bool:
	if not rig.has_bone(bone) or not is_finite(deg) or not _check_time(t):
		last_error = last_error if last_error != "" else "invalid key"
		return false
	_snapshot()
	_set_key_raw(bone, ROT, t, deg, interp if interp != "" else default_interpolation)
	_commit()
	return true


func add_position_key(bone: String, t: float, offset: Vector2, interp: String = "") -> bool:
	if rig.translation_policy(bone) == null or not _check_time(t):
		last_error = "translation not allowed for '%s' or bad time" % bone
		return false
	_snapshot()
	_set_key_raw(bone, POS, t, [offset.x, offset.y], interp if interp != "" else default_interpolation)
	_commit()
	return true


func update_key(bone: String, t: float, value: Variant = null, interp: String = "", track: String = ROT) -> bool:
	var keys := _keys(bone, track, false)
	for k: Dictionary in keys:
		if absf(float(k["time_seconds"]) - t) <= AnimClip.EPS_T:
			_snapshot()
			if value != null:
				k["value"] = value
			if interp != "":
				k["interpolation"] = interp
			_commit()
			return true
	last_error = "no key at %s on %s.%s" % [t, bone, track]
	return false


func remove_key(bone: String, t: float, track: String = ROT) -> bool:
	var keys := _keys(bone, track, false)
	for i in keys.size():
		if absf(float(keys[i]["time_seconds"]) - t) <= AnimClip.EPS_T:
			_snapshot()
			keys.remove_at(i)
			_prune(bone)
			_commit()
			return true
	last_error = "no key at %s on %s.%s" % [t, bone, track]
	return false


func _prune(bone: String) -> void:
	var tr: Dictionary = clip.data["tracks"]
	if not tr.has(bone):
		return
	var bt: Dictionary = tr[bone]
	for k: Variant in bt.keys():
		if (bt[k] as Array).is_empty():
			bt.erase(k)
	if bt.is_empty():
		tr.erase(bone)


func move_key(bone: String, t_from: float, t_to: float, track: String = ROT) -> bool:
	if not _check_time(t_to):
		return false
	var keys := _keys(bone, track, false)
	var src: Dictionary = {}
	for k: Dictionary in keys:
		if absf(float(k["time_seconds"]) - t_from) <= AnimClip.EPS_T:
			src = k
	if src.is_empty():
		last_error = "no key at %s" % t_from
		return false
	for k: Dictionary in keys:
		if k != src and absf(float(k["time_seconds"]) - t_to) <= AnimClip.EPS_T:
			last_error = "a key already exists at %s (move would create a duplicate)" % t_to
			return false
	_snapshot()
	src["time_seconds"] = t_to
	keys.sort_custom(func(a: Dictionary, b: Dictionary) -> bool: return float(a["time_seconds"]) < float(b["time_seconds"]))
	_commit()
	return true


func duplicate_key(bone: String, t_from: float, t_to: float, track: String = ROT) -> bool:
	var keys := _keys(bone, track, false)
	for k: Dictionary in keys:
		if absf(float(k["time_seconds"]) - t_from) <= AnimClip.EPS_T:
			if not _check_time(t_to):
				return false
			_snapshot()
			_set_key_raw(bone, track, t_to, (k["value"] as Variant) if typeof(k["value"]) != TYPE_ARRAY else (k["value"] as Array).duplicate(), String(k.get("interpolation", "linear")))
			_commit()
			return true
	last_error = "no key at %s" % t_from
	return false


## selection: [{bone, track, time_seconds}]
func copy_keys(selection: Array) -> int:
	var out := []
	var t0 := INF
	for s: Dictionary in selection:
		t0 = minf(t0, float(s["time_seconds"]))
	for s: Dictionary in selection:
		for k: Dictionary in _keys(String(s["bone"]), String(s.get("track", ROT)), false):
			if absf(float(k["time_seconds"]) - float(s["time_seconds"])) <= AnimClip.EPS_T:
				out.append({"bone": s["bone"], "track": s.get("track", ROT), "dt": float(k["time_seconds"]) - t0, "value": k["value"],
					"interpolation": k.get("interpolation", "linear")})
	clipboard = {"keys": out}
	return out.size()


func paste_keys(at_time: float) -> bool:
	var ks: Array = clipboard.get("keys", [])
	if ks.is_empty():
		last_error = "clipboard empty"
		return false
	for k: Dictionary in ks:
		if not _check_time(at_time + float(k["dt"])):
			return false
	_snapshot()
	for k: Dictionary in ks:
		var v: Variant = k["value"]
		_set_key_raw(String(k["bone"]), String(k["track"]), at_time + float(k["dt"]), (v as Array).duplicate() if typeof(v) == TYPE_ARRAY else v,
			String(k["interpolation"]))
	_commit()
	return true


func copy_bone_transform(bone: String) -> void:
	clipboard = {"bone_transform": {"rotation": float(pose_rot.get(bone, 0.0)), "position": pose_pos.get(bone, Vector2.ZERO)}}


func paste_bone_transform(bone: String) -> bool:
	var bt: Dictionary = clipboard.get("bone_transform", {})
	if bt.is_empty():
		return false
	return set_pose_bone(bone, float(bt["rotation"]))


## key the current editing pose: "bone" | "chain" | "full"
func insert_pose_keys(scope: String, bone: String = "") -> bool:
	var bones := PackedStringArray()
	if scope == "bone":
		bones = PackedStringArray([bone])
	elif scope == "chain":
		bones = rig.subtree(bone)
	else:
		bones = rig.bones
	_snapshot()
	for b: String in bones:
		if b == "root" and scope == "full" and not pose_rot.has("root"):
			continue
		_set_key_raw(b, ROT, time, float(pose_rot.get(b, 0.0)), default_interpolation)
	if scope == "full" and pose_pos.has("root"):
		var p: Vector2 = pose_pos["root"]
		_set_key_raw("root", POS, time, [p.x, p.y], default_interpolation)
	_commit()
	return true


## pose = {bone: deg, "root_offset_px": [x, y]}; partial poses only touch their bones
func apply_pose_at(t: float, pose: Dictionary, interp: String = "", anatomical: bool = false) -> bool:
	if not _check_time(t):
		return false
	for b: Variant in pose.keys():
		if String(b) != "root_offset_px" and not rig.has_bone(String(b)):
			last_error = "unknown bone '%s'" % b
			return false
	_snapshot()
	for b: Variant in pose.keys():
		if String(b) == "root_offset_px":
			var v: Array = pose[b]
			_set_key_raw("root", POS, t, [float(v[0]), float(v[1])], interp if interp != "" else default_interpolation)
		else:
			var d := float(pose[b])
			_set_key_raw(String(b), ROT, t, rig.anat_to_raw(String(b), d) if anatomical else d, interp if interp != "" else default_interpolation)
	_commit()
	return true


func solve_ik_at(t: float, chain: String, target: Vector2, bend: String = "natural", clamp_limits: bool = true) -> Dictionary:
	var ev := clip.evaluate(t)
	var r := TwoBoneIK.solve(rig, chain, target, ev["rotation"], ev["position"], bend, clamp_limits)
	if not bool(r.get("ok", false)):
		last_error = String(r.get("error", "IK failed"))
		return r
	apply_pose_at(t, r["rotation"])
	var md: Dictionary = clip.data.get("metadata", {})
	var bakes: Array = md.get("ik_bakes", [])
	bakes.append({"time_seconds": t, "chain": chain, "target": [target.x, target.y], "reachable": r["reachable"], "error_px": r["error_px"],
		"clamped": r["clamped"], "bend": bend})
	md["ik_bakes"] = bakes
	clip.data["metadata"] = md
	return r


func add_event(event_id: String, t: float, payload: Dictionary = {}, bone_id: String = "") -> bool:
	if event_id == "" or not _check_time(t):
		last_error = "invalid event"
		return false
	_snapshot()
	var e := {"event_id": event_id, "time_seconds": t}
	if not payload.is_empty():
		e["payload"] = payload
	if bone_id != "":
		e["bone_id"] = bone_id
	(clip.data["events"] as Array).append(e)
	_commit()
	return true


func remove_event(event_id: String, t: float) -> bool:
	var ev: Array = clip.data["events"]
	for i in ev.size():
		if String(ev[i]["event_id"]) == event_id and absf(float(ev[i]["time_seconds"]) - t) <= AnimClip.EPS_T:
			_snapshot()
			ev.remove_at(i)
			_commit()
			return true
	last_error = "no event %s at %s" % [event_id, t]
	return false


func validate() -> Dictionary:
	return AnimValidator.validate(clip.data, rig)


func key_times() -> PackedFloat64Array:
	var s := {}
	for trk: Dictionary in clip.rot_tracks + clip.pos_tracks:
		for t: float in (trk["times"] as PackedFloat64Array):
			s[t] = true
	var a: Array = s.keys()
	a.sort()
	return PackedFloat64Array(a)


# ---------------------------------------------------------------- pose library (JSON files, schema huyen_thoai_fc.animation_pose v1)
func save_pose(path: String, pose_id: String, bones: PackedStringArray = PackedStringArray(), description: String = "") -> Error:
	var rot := {}
	var use := bones if not bones.is_empty() else PackedStringArray(pose_rot.keys())
	for b: String in use:
		rot[b] = float(pose_rot.get(b, 0.0))
	var d := {"schema": "huyen_thoai_fc.animation_pose", "schema_version": 1, "pose_id": pose_id, "description": description,
		"rig_family_id": rig.rig_family_id(), "rig_signature": rig.signature, "partial": not bones.is_empty(),
		"rotation_delta_degrees": AnimClip._sorted_dict(rot), "position_delta_px": {}}
	if pose_pos.has("root") and bones.is_empty():
		d["position_delta_px"] = {"root": [(pose_pos["root"] as Vector2).x, (pose_pos["root"] as Vector2).y]}
	var f := FileAccess.open(path, FileAccess.WRITE)
	if f == null:
		return FileAccess.get_open_error()
	f.store_string(JSON.stringify(d, " ", false, true) + "\n")
	return OK


static func read_pose(path: String) -> Dictionary:
	var f := FileAccess.open(path, FileAccess.READ)
	if f == null:
		return {}
	var v: Variant = JSON.parse_string(f.get_as_text())
	return v if typeof(v) == TYPE_DICTIONARY else {}


## -> flat pose {bone: deg, root_offset_px: [x, y]} or {} when invalid (last_error explains)
func load_pose(path: String) -> Dictionary:
	var p := read_pose(path)
	if p.is_empty() or String(p.get("schema", "")) != "huyen_thoai_fc.animation_pose" or String(p.get("rig_signature", "")) != rig.signature:
		last_error = "invalid pose file or rig mismatch: %s" % path
		return {}
	var out: Dictionary = (p.get("rotation_delta_degrees", {}) as Dictionary).duplicate()
	for b: Variant in out.keys():
		if not rig.has_bone(String(b)) or rig.classify_bone(String(b), float(out[b])) == "INVALID":
			last_error = "pose %s: bone %s unknown or beyond stress limits" % [path, b]
			return {}
	var pp: Dictionary = p.get("position_delta_px", {})
	if pp.has("root"):
		out["root_offset_px"] = pp["root"]
	return out


func apply_pose_file(path: String, t: float) -> bool:
	var p := load_pose(path)
	if p.is_empty():
		return false
	return apply_pose_at(t, p)


static func rename_pose(path: String, new_id: String, new_path: String) -> bool:
	var p := read_pose(path)
	if p.is_empty():
		return false
	p["pose_id"] = new_id
	var f := FileAccess.open(new_path, FileAccess.WRITE)
	if f == null:
		return false
	f.store_string(JSON.stringify(p, " ", false, true) + "\n")
	f.close()
	if new_path != path:
		DirAccess.remove_absolute(ProjectSettings.globalize_path(path))
	return true


static func delete_pose(path: String) -> bool:
	return DirAccess.remove_absolute(ProjectSettings.globalize_path(path)) == OK
