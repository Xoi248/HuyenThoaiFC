class_name TransitionBridge
extends RefCounted
## Module 08.3 - contact-aware transition bridge (runtime side; the tables are baked offline by
## tools/animation_authoring/transition_bridge.py and shared immutable data - no optimizer, no JSON parsing per frame).
##
## Table (transition_bridges_v1.json, one per required Golden transition): entries on a source-time grid; each entry = planned entry
## source time, destination start time, destination mode ("play" = destination clock 1x / "hold" = the destination's anticipation pose
## is a static target until the weight reaches 1), per-tick (tick_hz) crossfade weight w and visual root lift.
## lookup(): the FIRST grid source time >= the actual source time whose entry is FEASIBLE AND planned at that grid time (entry wait 0;
## an entry with wait > 0 points to a later grid time, whose own entry is used), cyclic for loops, wait = difference
## (continuous: the bridge starts exactly at the planned source time). No feasible entry within max_wait -> nearest entry, wait 0.
## bridge_pose(): joint-space crossfade of the body, CARTESIAN crossfade of both ankles by analytic two-bone IK (foot global angle
## crossfaded too), then ground IK of a foot that would still go below its ground line (thigh + shin, foot keeps its global angle).
## Mirrors transition_sim.py (bridge_pose / ground_ik / table_entry) - parity is tested (T05).

const LEG := {"near": ["thigh_near", "shin_near", "foot_near"], "far": ["thigh_far", "shin_far", "foot_far"]}
static var _anc_cache := {}


static func lookup(table: Dictionary, t_src: float) -> Dictionary:
	var g := float(table["grid_seconds"])
	var ents: Array = table["entries"]
	var n := ents.size()
	var loop := bool(table["source_loop"])
	var mw := float((table["planner"] as Dictionary)["max_wait_s"])
	var i0 := int(ceil(t_src / g - 1e-9))
	for j in n:
		var i := i0 + j
		var ii := i
		if loop:
			ii = posmod(i, n)
		elif i >= n:
			break
		var wait := float(i) * g - t_src
		if wait > mw + 1e-9:
			break
		if String((ents[ii] as Dictionary)["status"]) == "FEASIBLE" and float((ents[ii] as Dictionary)["wait"]) <= 1e-9:   # planned AT this grid time
			return {"entry": ents[ii], "wait": maxf(wait, 0.0), "index": ii}
	var k := int(round(t_src / g))
	k = posmod(k, n) if loop else clampi(k, 0, n - 1)
	return {"entry": ents[k], "wait": 0.0, "index": k}


static func entry_arrays(table: Dictionary, e: Dictionary) -> Dictionary:
	if e.has("_w_pfa"):
		return {"w": e["_w_pfa"], "lift": e["_l_pfa"], "hz": float((table["planner"] as Dictionary)["tick_hz"]), "n": (e["_w_pfa"] as PackedFloat32Array).size() - 1,
			"hold": String(e.get("dest_mode", "play")) == "hold", "start_time": float(e["start_time"])}
	var w := PackedFloat32Array(e["w"])
	var l := PackedFloat32Array(e["lift"])
	e["_w_pfa"] = w             # converted once, cached on the shared entry (immutable afterwards)
	e["_l_pfa"] = l
	return {"w": w, "lift": l, "hz": float((table["planner"] as Dictionary)["tick_hz"]), "n": w.size() - 1,
		"hold": String(e.get("dest_mode", "play")) == "hold", "start_time": float(e["start_time"])}


static func _ancestors(rig: AnimRig, b: String) -> PackedStringArray:
	if _anc_cache.has(b):
		return _anc_cache[b]
	var out := PackedStringArray()
	var p := String(rig.parent[b])
	while p != "":
		out.append(p)
		p = String(rig.parent[p])
	_anc_cache[b] = out
	return out


static func _foot_global_deg(rig: AnimRig, rot: Dictionary, side: String) -> float:
	var ft := String(LEG[side][2])
	var s := float(rot.get(ft, 0.0))
	for a: String in _ancestors(rig, ft):
		s += float(rot.get(a, 0.0))
	return s


static func _set_leg(rig: AnimRig, rot: Dictionary, pos: Dictionary, side: String, target: Vector2, foot_global: float) -> void:
	var ch: Array = LEG[side]
	var res := TwoBoneIK.solve(rig, "leg_" + side, target, rot, pos)
	var nr: Dictionary = res["rotation"]
	rot[ch[0]] = float(nr[ch[0]])
	rot[ch[1]] = float(nr[ch[1]])
	var anc := 0.0
	for a: String in _ancestors(rig, String(ch[2])):
		anc += float(rot.get(a, 0.0))
	var v := foot_global - anc
	var lim := rig.soft_range(String(ch[2]))
	rot[ch[2]] = clampf(v, float(lim[0]), float(lim[1])) if lim.size() == 2 else v


static func ground_ik(rig: AnimRig, rot: Dictionary, pos: Dictionary) -> void:
	var fc := FootContacts.get_default()
	var pen := fc.side_penetration(rig, rot, pos)
	for side: String in ["near", "far"]:
		var p := float(pen[side])
		if p <= 0.0:
			continue
		var ank: Vector2 = (rig.globals(rot, pos)[String(LEG[side][2])] as Transform2D).origin
		_set_leg(rig, rot, pos, side, ank - Vector2(0.0, p), _foot_global_deg(rig, rot, side))


static func bridge_pose(rig: AnimRig, a: Dictionary, b: Dictionary, w: float) -> Dictionary:
	var p := AnimPlayer.blend_pose(a, b, w)
	if w <= 0.0 or w >= 1.0:
		return p
	var rot: Dictionary = p["rotation"]
	var pos: Dictionary = p["position"]
	var ga := rig.globals(a["rotation"], a["position"])
	var gb := rig.globals(b["rotation"], b["position"])
	for side: String in ["near", "far"]:
		var ft := String(LEG[side][2])
		var tgt := (ga[ft] as Transform2D).origin.lerp((gb[ft] as Transform2D).origin, w)
		var fg := lerpf(_foot_global_deg(rig, a["rotation"], side), _foot_global_deg(rig, b["rotation"], side), w)
		_set_leg(rig, rot, pos, side, tgt, fg)
	ground_ik(rig, rot, pos)
	return {"rotation": rot, "position": pos}
