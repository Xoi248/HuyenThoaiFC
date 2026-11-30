class_name SkeletonPoseProbes
extends RefCounted
## Test poses P00-P14 (NOT an animation library). Values are ANATOMICAL degrees (+ = the bone's positive
## anatomical motion from joint_limits.json: elbow/knee flexion, thigh lift, arm raise, dorsiflexion, lean forward).
## They are converted to signed rotation deltas with BonePoseController.anatomical_sign().
## Head tilt P01/P02 use raw screen rotation (-10 / +10 deg) as specified.

const POSES := [
	{"id": "P00", "name": "Rest", "anat": {}, "raw": {}},
	{"id": "P01", "name": "Head Tilt Left", "anat": {}, "raw": {"head": -10.0}},
	{"id": "P02", "name": "Head Tilt Right", "anat": {}, "raw": {"head": 10.0}},
	{"id": "P03", "name": "Upper Arm Near +30", "anat": {"upper_arm_near": 30.0}, "raw": {}},
	{"id": "P04", "name": "Upper Arm Far +30", "anat": {"upper_arm_far": 30.0}, "raw": {}},
	{"id": "P05", "name": "Elbow Bend Near 45", "anat": {"forearm_near": 45.0}, "raw": {}},
	{"id": "P06", "name": "Elbow Bend Far 45", "anat": {"forearm_far": 45.0}, "raw": {}},
	{"id": "P07", "name": "Thigh Lift Near", "anat": {"thigh_near": 30.0}, "raw": {}},
	{"id": "P08", "name": "Thigh Lift Far", "anat": {"thigh_far": 30.0}, "raw": {}},
	{"id": "P09", "name": "Knee Bend Near 60", "anat": {"shin_near": 60.0}, "raw": {}},
	{"id": "P10", "name": "Knee Bend Far 60", "anat": {"shin_far": 60.0}, "raw": {}},
	{"id": "P11", "name": "Ankle Rotation", "anat": {"foot_near": 20.0, "foot_far": -15.0}, "raw": {}},
	{"id": "P12", "name": "Spine Bend", "anat": {"spine": 12.0, "chest": 8.0}, "raw": {}},
	{"id": "P13", "name": "Run (skeleton test)", "anat": {
		"pelvis": 4.0, "spine": 8.0, "chest": 4.0, "head": -6.0,
		"thigh_near": 40.0, "shin_near": 70.0, "foot_near": 10.0,
		"thigh_far": -25.0, "shin_far": 55.0, "foot_far": -10.0,
		"upper_arm_near": -30.0, "forearm_near": 70.0, "upper_arm_far": 35.0, "forearm_far": 80.0}, "raw": {}},
	{"id": "P14", "name": "Shoot (skeleton test)", "anat": {
		"pelvis": -4.0, "spine": -10.0, "chest": -6.0, "head": 6.0,
		"thigh_near": 55.0, "shin_near": 20.0, "foot_near": -15.0,
		"thigh_far": -8.0, "shin_far": 25.0,
		"upper_arm_near": -40.0, "forearm_near": 30.0, "upper_arm_far": 40.0, "forearm_far": 40.0}, "raw": {}},
]


static func to_pose(probe: Dictionary, pc: BonePoseController) -> Dictionary:
	var out := {}
	var anat: Dictionary = probe["anat"]
	for id: String in anat.keys():
		out[id] = {"rotation": deg_to_rad(float(anat[id])) * pc.anatomical_sign(id), "position": Vector2.ZERO}
	var raw: Dictionary = probe["raw"]
	for id: String in raw.keys():
		out[id] = {"rotation": deg_to_rad(float(raw[id])), "position": Vector2.ZERO}
	return out


static func find(probe_id: String) -> Dictionary:
	for p: Dictionary in POSES:
		if String(p["id"]) == probe_id:
			return p
	return {}


static func blend(a: Dictionary, b: Dictionary, t: float) -> Dictionary:
	var out := {}
	var keys := {}
	for k: String in a.keys():
		keys[k] = true
	for k: String in b.keys():
		keys[k] = true
	for k: String in keys.keys():
		var ra := float((a.get(k, {"rotation": 0.0}) as Dictionary)["rotation"])
		var rb := float((b.get(k, {"rotation": 0.0}) as Dictionary)["rotation"])
		out[k] = {"rotation": lerpf(ra, rb, t), "position": Vector2.ZERO}
	return out
