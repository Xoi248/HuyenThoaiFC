class_name FootContacts
extends RefCounted
## Module 08B - Ground Contact System, runtime side (mirror of tools/animation_authoring/contacts.py).
## Contact points come from assets/animations/rig/foot_contact_definition.json: the ground-facing outline of the accepted boot
## textures in the local space of the bone each boot is rigidly bound to (foot_near / foot_far). Character local space, +Y down;
## one ground line per side (rest bottom of that boot: near 0.0, far -10.0 in the 3/4 view). Read-only: never edits the rig.

const DEF_PATH := "res://assets/animations/rig/foot_contact_definition.json"
const SIDES := ["near", "far"]
static var _def: FootContacts = null

var sides := {}            # side -> {bone, ground_y, rest_heel_y, rest_toe_y, outline: PackedVector2Array, heel: PVA, toe: PVA, named: {}}
var contact_tol := 4.0
var penetration_tol := 2.0
var char_height := 1170.0


static func get_default() -> FootContacts:
	if _def == null:
		_def = FootContacts.new()
		_def._load(DEF_PATH)
	return _def


static func _pva(a: Array) -> PackedVector2Array:
	var o := PackedVector2Array()
	for q: Variant in a:
		o.append(Vector2(float(q[0]), float(q[1])))
	return o


func _load(path: String) -> void:
	var d: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(path))
	contact_tol = float(d["contact_tolerance_px"])
	penetration_tol = float(d["penetration_tolerance_px"])
	char_height = float(d["character_height_px"])
	for s: String in SIDES:
		var sd: Dictionary = d["sides"][s]
		var named := {}
		for k: String in (sd["points"] as Dictionary).keys():
			named[k] = Vector2(float(sd["points"][k]["local"][0]), float(sd["points"][k]["local"][1]))
		sides[s] = {"bone": String(sd["bone"]), "ground_y": float(sd["ground_y"]), "rest_heel_y": float(sd["rest_heel_y"]),
			"rest_toe_y": float(sd["rest_toe_y"]), "outline": _pva(sd["outline_local"]), "heel": _pva(sd["heel_zone_local"]),
			"toe": _pva(sd["toe_zone_local"]), "named": named}


static func _max_y(xf: Transform2D, pts: PackedVector2Array) -> float:
	var m := -1e20
	for p: Vector2 in pts:
		m = maxf(m, (xf * p).y)
	return m


## per side: {lowest_y, penetration_px, clearance_px, heel_gap, toe_gap, state_raw} for the character's CURRENT bone pose
func sample(ch: RiggedCharacter) -> Dictionary:
	var out := {}
	var reg := ch.get_registry()
	for s: String in SIDES:
		var sd: Dictionary = sides[s]
		var xf := reg.character_transform(String(sd["bone"]))
		var low := _max_y(xf, sd["outline"])
		var hg := float(sd["rest_heel_y"]) - _max_y(xf, sd["heel"])
		var tg := float(sd["rest_toe_y"]) - _max_y(xf, sd["toe"])
		out[s] = {"lowest_y": low, "penetration_px": maxf(0.0, low - float(sd["ground_y"])), "clearance_px": maxf(0.0, float(sd["ground_y"]) - low),
			"heel_gap": hg, "toe_gap": tg}
	var down := false
	for s: String in SIDES:
		var h: bool = float(out[s]["heel_gap"]) <= contact_tol
		var t: bool = float(out[s]["toe_gap"]) <= contact_tol
		out[s]["state"] = "PLANTED" if h and t else ("TOE_CONTACT" if t else ("HEEL_CONTACT" if h else "OFF"))
		down = down or out[s]["state"] != "OFF"
	for s: String in SIDES:
		if out[s]["state"] == "OFF":
			out[s]["state"] = "SWING" if down else "AIRBORNE"
	return out


## Module 08.2: deepest penetration (px, >= 0) of a POSE (no character node needed): rig globals x boot outline per side
func pose_penetration(rig: AnimRig, rot_deg: Dictionary, pos_px: Dictionary) -> float:
	var g := rig.globals(rot_deg, pos_px)
	var pen := 0.0
	for s: String in SIDES:
		var sd: Dictionary = sides[s]
		pen = maxf(pen, _max_y(g[String(sd["bone"])], sd["outline"]) - float(sd["ground_y"]))
	return maxf(pen, 0.0)


## world (character-space) position of a named contact point (heel, sole, toe, toe_tip, foot_pivot, ball_of_foot)
## Module 08.3: per-side penetration of a pose given as rest-relative deltas (no character needed) - bridge ground IK
func side_penetration(rig: AnimRig, rot_deg: Dictionary, pos_px: Dictionary, g: Dictionary = {}) -> Dictionary:
	if g.is_empty():
		g = rig.globals(rot_deg, pos_px)
	var out := {}
	for s: String in SIDES:
		var sd: Dictionary = sides[s]
		out[s] = maxf(0.0, _max_y(g[String(sd["bone"])], sd["outline"]) - float(sd["ground_y"]))
	return out


func point(ch: RiggedCharacter, side: String, name: String) -> Vector2:
	var sd: Dictionary = sides[side]
	return ch.get_registry().character_transform(String(sd["bone"])) * (sd["named"][name] as Vector2)


## declared contact type of a side at time t from clip metadata.contacts ("" = no declared contact)
static func declared(clip: AnimClip, side: String, t: float) -> String:
	if clip == null:
		return ""
	var md: Dictionary = clip.data.get("metadata", {})
	for c: Variant in md.get("contacts", []):
		var cd: Dictionary = c
		if String(cd["side"]) == side and t >= float(cd["from"]) - 1e-6 and t <= float(cd["to"]) + 1e-6:
			return String(cd.get("type", "PLANTED"))
	return ""
