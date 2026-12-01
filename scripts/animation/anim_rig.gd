class_name AnimRig
extends RefCounted
## Module 07 - the accepted rig (Module 06.2) as seen by the animation system. Read-only.
## Units: rotation = degrees, DELTA relative to the Bone2D rest rotation (same unit as skeleton_definition.joint_limits;
## Bone2D.rotation = rest_rotation + deg_to_rad(delta)); position = character-local px; +X right, +Y down; origin = ground anchor.
## Pure FK mirrors BonePoseController: local = Transform2D(rest_rot + delta, rest_origin + pos_delta), global = parent * local.

const SKELETON_PATH := "res://assets/characters/base/metadata/skeleton_definition.json"
const PROFILE_PATH := "res://assets/animations/rig/base_body_v2_rig_profile.json"
const IK_CHAINS := {"arm_near": ["upper_arm_near", "forearm_near", "hand_near"], "arm_far": ["upper_arm_far", "forearm_far", "hand_far"],
	"leg_near": ["thigh_near", "shin_near", "foot_near"], "leg_far": ["thigh_far", "shin_far", "foot_far"]}

static var _default: AnimRig = null

var bones: PackedStringArray = []
var parent: Dictionary = {}          # id -> parent id ("" for root)
var index: Dictionary = {}
var rest_rot: Dictionary = {}        # id -> float (rad)
var rest_pos: Dictionary = {}        # id -> Vector2
var end_local: Dictionary = {}       # id -> Vector2 (bone end in bone-local space)
var limits: Dictionary = {}          # id -> joint_limits entry
var motion_sign: Dictionary = {}            # id -> anatomical_motion_sign
var profile: Dictionary = {}
var signature: String = ""
var errors: PackedStringArray = []


static func get_default() -> AnimRig:
	if _default == null:
		_default = AnimRig.new()
		_default.load_from(SKELETON_PATH, PROFILE_PATH)
	return _default


static func _read_json(path: String) -> Variant:
	var f := FileAccess.open(path, FileAccess.READ)
	if f == null:
		return null
	return JSON.parse_string(f.get_as_text())


func load_from(skel_path: String, profile_path: String) -> bool:
	errors = PackedStringArray()
	var sd: Variant = _read_json(skel_path)
	if typeof(sd) != TYPE_DICTIONARY:
		errors.append("cannot read %s" % skel_path)
		return false
	var parts := PackedStringArray()
	for b: Dictionary in sd["bones"]:
		var id := String(b["id"])
		bones.append(id)
		index[id] = bones.size() - 1
		parent[id] = "" if b["parent_id"] == null else String(b["parent_id"])
		rest_rot[id] = float(b["local_rotation_rad"])
		rest_pos[id] = Vector2(float(b["local_position"][0]), float(b["local_position"][1]))
		parts.append("%s:%s:%s:%s,%s" % [id, "None" if b["parent_id"] == null else String(b["parent_id"]),
			_fmt(float(b["local_rotation_rad"]), 9), _fmt(float(b["local_position"][0]), 6), _fmt(float(b["local_position"][1]), 6)])
	signature = "|".join(parts).sha256_text()
	limits = sd["joint_limits"]["bones"]
	for id: String in bones:
		motion_sign[id] = int((limits.get(id, {}) as Dictionary).get("anatomical_motion_sign", 1))
	var g := globals({}, {})
	for b: Dictionary in sd["bones"]:
		var ce := Vector2(float(b["character_end"][0]), float(b["character_end"][1]))
		end_local[String(b["id"])] = (g[String(b["id"])] as Transform2D).affine_inverse() * ce
	var pr: Variant = _read_json(profile_path)
	if typeof(pr) != TYPE_DICTIONARY:
		errors.append("cannot read rig profile %s" % profile_path)
		return false
	profile = pr
	if String(profile.get("rig_signature", "")) != signature:
		errors.append("rig profile signature %s != skeleton signature %s" % [profile.get("rig_signature"), signature])
	var pb: Array = profile.get("bones", [])
	if pb.size() != bones.size():
		errors.append("rig profile bone count %d != %d" % [pb.size(), bones.size()])
	else:
		for i in pb.size():
			var e: Dictionary = pb[i]
			if String(e["id"]) != bones[i] or ("" if e["parent_id"] == null else String(e["parent_id"])) != String(parent[bones[i]]):
				errors.append("rig profile bone %d mismatch" % i)
	return errors.is_empty()


static func _fmt(x: float, decimals: int) -> String:
	## same text as Python f"{x:.Nf}" (including "-0.000000" for negative values that round to zero)
	var s := String.num(absf(x), decimals)
	if not "." in s:
		s += "."
	var dot := s.find(".")
	while s.length() - dot - 1 < decimals:
		s += "0"
	if x < 0.0 or (x == 0.0 and 1.0 / x < 0.0):
		s = "-" + s
	return s


func has_bone(id: String) -> bool:
	return index.has(id)


func rig_family_id() -> String:
	return String(profile.get("rig_family_id", ""))


func translation_policy(id: String) -> Variant:
	return (profile.get("translation_policy", {}) as Dictionary).get(id, null)


## rot_deg: id -> float (delta degrees); pos_px: id -> Vector2 (delta px). Returns id -> Transform2D (character space).
func globals(rot_deg: Dictionary, pos_px: Dictionary) -> Dictionary:
	var out := {}
	for id: String in bones:
		var o: Vector2 = rest_pos[id]
		if pos_px.has(id):
			o += pos_px[id] as Vector2
		var loc := Transform2D(float(rest_rot[id]) + deg_to_rad(float(rot_deg.get(id, 0.0))), o)
		var p: String = parent[id]
		out[id] = loc if p == "" else (out[p] as Transform2D) * loc
	return out


func joint_positions(rot_deg: Dictionary, pos_px: Dictionary) -> Dictionary:
	var g := globals(rot_deg, pos_px)
	var out := {}
	for id: String in bones:
		var t: Transform2D = g[id]
		out[id] = {"start": t.origin, "end": t * (end_local[id] as Vector2)}
	return out


func classify_bone(id: String, deg: float) -> String:
	var lim: Dictionary = limits.get(id, {})
	if String(lim.get("type", "")) == "unlimited" or not lim.has("soft_deg"):
		return "PRODUCTION"
	var s: Array = lim["soft_deg"]
	var st: Array = lim["stress_deg"]
	if deg >= float(s[0]) - 1e-6 and deg <= float(s[1]) + 1e-6:
		return "PRODUCTION"
	if deg >= float(st[0]) - 1e-6 and deg <= float(st[1]) + 1e-6:
		return "STRESS"
	return "INVALID"


## -> {"class": worst, "bones": {id: class}} for every non-production bone
func classify_pose(rot_deg: Dictionary) -> Dictionary:
	var order := {"PRODUCTION": 0, "STRESS": 1, "INVALID": 2}
	var worst := "PRODUCTION"
	var bad := {}
	for id: String in rot_deg.keys():
		var c := classify_bone(id, float(rot_deg[id]))
		if c != "PRODUCTION":
			bad[id] = c
		if int(order[c]) > int(order[worst]):
			worst = c
	return {"class": worst, "bones": bad}


func soft_range(id: String) -> Array:
	return (limits.get(id, {}) as Dictionary).get("soft_deg", [])


func stress_range(id: String) -> Array:
	return (limits.get(id, {}) as Dictionary).get("stress_deg", [])


func anat_to_raw(id: String, anat_deg: float) -> float:
	return anat_deg * float(motion_sign.get(id, 1))


func raw_to_anat(id: String, raw_deg: float) -> float:
	return raw_deg * float(motion_sign.get(id, 1))


func children_of(id: String) -> PackedStringArray:
	var out := PackedStringArray()
	for b: String in bones:
		if parent[b] == id:
			out.append(b)
	return out


func subtree(id: String) -> PackedStringArray:
	var out := PackedStringArray([id])
	var i := 0
	while i < out.size():
		out.append_array(children_of(out[i]))
		i += 1
	return out
