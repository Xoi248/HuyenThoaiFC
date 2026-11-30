extends SceneTree
## Module 04 Godot runtime tests S01-S22, S24, S25 (headless OK).
##   godot --headless --path . -s res://tests/auto_skeleton/run_skeleton_tests.gd
## Writes res://tests/auto_skeleton/results/godot_skeleton_test_results.json; exit 0 = all pass.

const CDEF := "res://assets/characters/base/metadata/character_definition.json"
const SDEF := "res://assets/characters/base/metadata/skeleton_definition.json"
const OUT := "res://tests/auto_skeleton/results/godot_skeleton_test_results.json"
const POS_TOL := 0.01        # px (float32 at |coord| ~1200 px)
const ROT_TOL := 0.0001      # rad

var results: Array = []
var fails := 0


func _initialize() -> void:
	_run.call_deferred()


func _rec(id: String, name: String, ok: bool, details: Variant) -> void:
	results.append({"id": id, "name": name, "status": "PASS" if ok else "FAIL", "details": details})
	if not ok:
		fails += 1
	print("[%s] %s %s" % ["PASS" if ok else "FAIL", id, name])
	if not ok:
		print("      ", JSON.stringify(details).left(1500))


func _new_rig(parent: Node = null) -> RiggedCharacter:
	var r := RiggedCharacter.new()
	r.build_on_ready = false
	(parent if parent != null else root).add_child(r)
	r.load_definition(CDEF)
	r.build_character()
	return r


func _free(n: Node) -> void:
	n.get_parent().remove_child(n)
	n.free()


func _snapshot(r: RiggedCharacter) -> Dictionary:
	## character-space globals + locals of every bone and sprite
	var reg := r.get_registry()
	var out := {"bones": {}, "locals": {}, "sprites": {}}
	for id: String in reg.order:
		out["bones"][id] = reg.character_transform(id)
		out["locals"][id] = reg.get_bone(id).transform
	for p: CharacterPart in r.parts.values():
		out["sprites"][p.id] = r.get_skeleton().get_global_transform().affine_inverse() * p.node.get_global_transform()
	return out


func _xf_close(a: Transform2D, b: Transform2D, pos_tol: float = POS_TOL) -> bool:
	return a.origin.distance_to(b.origin) <= pos_tol and a.x.distance_to(b.x) <= 1e-4 and a.y.distance_to(b.y) <= 1e-4


func _fk_check(r: RiggedCharacter, bone_id: String, rot: float, pos: Vector2 = Vector2.ZERO) -> Dictionary:
	## apply a delta to bone_id; subtree must follow rigidly, everything else and every other local must not change
	r.reset_to_rest_pose()
	var reg := r.get_registry()
	var before := _snapshot(r)
	r.pose.set_bone_pose(bone_id, {"rotation": rot, "position": pos})
	var after := _snapshot(r)
	var sub := reg.get_subtree(bone_id)
	var g_old: Transform2D = before["bones"][bone_id]
	var g_new: Transform2D = after["bones"][bone_id]
	var delta: Transform2D = g_new * g_old.affine_inverse()
	var errs: Array = []
	var moved_children := 0
	for id: String in reg.order:
		var exp: Transform2D = (delta * (before["bones"][id] as Transform2D)) if sub.has(id) else before["bones"][id]
		if not _xf_close(after["bones"][id], exp):
			errs.append("bone %s does not follow FK" % id)
		if id != bone_id and not _xf_close(after["locals"][id], before["locals"][id], 1e-5):
			errs.append("local transform of %s changed" % id)
		if sub.has(id) and id != bone_id and (after["bones"][id] as Transform2D).origin.distance_to((before["bones"][id] as Transform2D).origin) > 0.5:
			moved_children += 1
		var e: BoneRegistry.Entry = reg.entries[id]
		if e.parent_id != "":
			var d0 := (before["bones"][id] as Transform2D).origin.distance_to((before["bones"][e.parent_id] as Transform2D).origin)
			var d1 := (after["bones"][id] as Transform2D).origin.distance_to((after["bones"][e.parent_id] as Transform2D).origin)
			if absf(d0 - d1) > POS_TOL and not (id == bone_id and pos != Vector2.ZERO):
				errs.append("joint distance %s-%s changed %.4f" % [e.parent_id, id, d1 - d0])
	for p: CharacterPart in r.parts.values():
		var bid := r.attachments.get_bone_for_part(p.id)
		var exp_s: Transform2D = (delta * (before["sprites"][p.id] as Transform2D)) if sub.has(bid) else before["sprites"][p.id]
		if not _xf_close(after["sprites"][p.id], exp_s):
			errs.append("sprite %s (bone %s) wrong" % [p.id, bid])
	r.reset_to_rest_pose()
	var sub_ids := []
	for s: String in sub:
		sub_ids.append(s)
	return {"ok": errs.is_empty() and (sub.size() == 1 or moved_children > 0), "errors": errs, "subtree": sub_ids, "moved_children": moved_children}


func _run() -> void:
	var t_start := Time.get_ticks_usec()
	print("Godot ", Engine.get_version_info()["string"])
	# S00 new scenes load + instantiate in the real SceneTree
	var scene_res := {}
	var scenes_ok := true
	for sp: String in ["res://scenes/characters/RiggedBaseCharacter.tscn", "res://scenes/characters/AutoSkeletonPreview.tscn",
			"res://scenes/characters/SkeletonMultiInstanceTest.tscn"]:
		var ps := load(sp) as PackedScene
		var info := {"loaded": ps != null}
		if ps != null:
			var inst := ps.instantiate()
			root.add_child(inst)
			await process_frame
			var rigs := inst.find_children("*", "RiggedCharacter", true, false)
			if inst is RiggedCharacter:
				rigs.append(inst)
			info["rigged_characters"] = rigs.size()
			var valid := 0
			for rc: Node in rigs:
				(rc as RiggedCharacter).reset_to_rest_pose()      # SkeletonMultiInstanceTest animates in _process
				if (rc as RiggedCharacter).get_skeleton() != null and (rc as RiggedCharacter).skeleton_generator.validate_skeleton()["passed"]:
					valid += 1
			info["valid_skeletons"] = valid
			scenes_ok = scenes_ok and rigs.size() > 0 and valid == rigs.size()
			root.remove_child(inst)
			inst.free()
		else:
			scenes_ok = false
		scene_res[sp.get_file()] = info
	_rec("S00", "Module 04 scenes load and build", scenes_ok, scene_res)
	SkeletonDefinition.clear_cache()
	var sd := SkeletonDefinition.load_from_file(SDEF)
	var cd := CharacterDefinition.load_from_file(CDEF)

	# S01 definition validation (+ negative cases)
	var neg := {}
	var dup := SkeletonDefinition.new()
	dup.data = sd.data.duplicate(true)
	(dup.data["bones"] as Array).append((dup.data["bones"] as Array)[3].duplicate(true))
	dup.validate()
	neg["duplicate_rejected"] = not dup.is_valid()
	var orphan := SkeletonDefinition.new()
	orphan.data = sd.data.duplicate(true)
	((orphan.data["bones"] as Array)[5] as Dictionary)["parent_id"] = "no_such_bone"
	orphan.validate()
	neg["missing_parent_rejected"] = not orphan.is_valid()
	var cyc := SkeletonDefinition.new()
	cyc.data = sd.data.duplicate(true)
	((cyc.data["bones"] as Array)[1] as Dictionary)["parent_id"] = "head"     # pelvis <- head <- ... <- pelvis
	cyc.validate()
	neg["cycle_rejected"] = not cyc.is_valid()
	var nanb := SkeletonDefinition.new()
	nanb.data = sd.data.duplicate(true)
	((nanb.data["bones"] as Array)[7] as Dictionary)["length"] = NAN
	nanb.validate()
	neg["nan_length_rejected"] = not nanb.is_valid()
	var zero := SkeletonDefinition.new()
	zero.data = sd.data.duplicate(true)
	((zero.data["bones"] as Array)[7] as Dictionary)["length"] = 0.0
	zero.validate()
	neg["zero_length_rejected"] = not zero.is_valid()
	var hash_ok := FileAccess.get_sha256(CDEF) == String(sd.data["character_definition_hash"])
	var all_neg := true
	for v: bool in neg.values():
		all_neg = all_neg and v
	_rec("S01", "Skeleton definition validation", sd.is_valid() and all_neg and hash_ok and cd.is_valid(),
		{"errors": sd.errors, "negative_cases": neg, "character_definition_hash_matches": hash_ok})

	# S02 unique ids
	var ids := {}
	for b: Dictionary in sd.bones:
		ids[String(b["id"])] = true
	_rec("S02", "Unique bone IDs", ids.size() == sd.bones.size() and ids.size() == 22, {"bones": ids.size()})

	# build one rig in the real SceneTree
	var r := _new_rig()
	var reg := r.get_registry()
	var vs := r.skeleton_generator.validate_skeleton()

	# S03 parent hierarchy (nodes)
	var par_err: Array = []
	for id: String in reg.order:
		var e: BoneRegistry.Entry = reg.entries[id]
		var expected: Node = r.get_skeleton() if e.parent_id == "" else reg.get_bone(e.parent_id)
		if e.bone.get_parent() != expected or String(e.bone.name) != id:
			par_err.append(id)
	_rec("S03", "Valid parent hierarchy", par_err.is_empty() and r.get_skeleton().get_parent() == r.visual_root,
		{"wrong": par_err, "skeleton_parent": String(r.get_skeleton().get_parent().name)})

	# S04 no circular refs (walk up from every bone reaches Skeleton2D within 22 steps)
	var circ: Array = []
	for id: String in reg.order:
		var n: Node = reg.get_bone(id)
		var steps := 0
		while n is Bone2D and steps < 30:
			n = n.get_parent()
			steps += 1
		if n != r.get_skeleton():
			circ.append(id)
	_rec("S04", "No circular references", circ.is_empty(), {"bad": circ})

	# S05 Skeleton2D bone count / indices
	var idx := {}
	for id: String in reg.order:
		idx[id] = reg.get_bone_index(id)
	var uniq := {}
	for v: int in idx.values():
		uniq[v] = true
	_rec("S05", "Skeleton2D bone count", int(vs["bone_count"]) == 22 and uniq.size() == 22 and not uniq.has(-1) and vs["passed"],
		{"skeleton2d_bone_count": vs["bone_count"], "validate_skeleton": vs["errors"], "runtime_indices": idx})

	# S06 registry lookup by id
	var look_ok := true
	for id: String in reg.order:
		if r.get_bone(id) == null or r.get_bone(id).get_meta("bone_id") != id or r.skeleton_generator.get_bone(id) != reg.get_bone(id):
			look_ok = false
	var unknown_null := reg.entries.has("no_such_bone") == false
	_rec("S06", "Bone Registry lookup", look_ok and unknown_null and r.get_bone("upper_arm_near") is Bone2D, {})

	# S07 coordinate conversion: landmark character = source - origin ; joint positions at rest = landmark
	var cc_err := 0.0
	var jp_err := 0.0
	for lid: String in sd.landmarks.keys():
		var lm: Dictionary = sd.landmarks[lid]
		var c := CharacterDefinition.vec2(lm["character"])
		var s := CharacterDefinition.vec2(lm["source"])
		cc_err = maxf(cc_err, CoordinateConverter.source_to_character(s, sd.origin).distance_to(c))
		if lm.get("attached_bone") != null:
			jp_err = maxf(jp_err, r.pose.get_joint_character_position(lid).distance_to(c))
	_rec("S07", "Coordinate conversion", cc_err < 0.001 and jp_err < POS_TOL and sd.origin.is_equal_approx(cd.origin),
		{"source_to_character_max_err": cc_err, "joint_rest_vs_landmark_max_err": jp_err, "origin": sd.origin})

	# S08 local/global rest consistency (nodes) + Bone2D.rest == local
	var lg_err := 0.0
	var rest_err := 0.0
	for id: String in reg.order:
		var e: BoneRegistry.Entry = reg.entries[id]
		var parent_g: Transform2D = Transform2D.IDENTITY if e.parent_id == "" else reg.character_transform(e.parent_id)
		lg_err = maxf(lg_err, (parent_g * e.bone.transform).origin.distance_to(reg.character_transform(id).origin))
		lg_err = maxf(lg_err, reg.character_transform(id).origin.distance_to(e.rest_global.origin))
		rest_err = maxf(rest_err, e.bone.rest.origin.distance_to(e.rest_local.origin) + absf(angle_difference(e.bone.rest.get_rotation(), e.rest_local.get_rotation())))
	_rec("S08", "Local/global rest transform consistency", lg_err < POS_TOL and rest_err < 1e-4, {"max_pos_err": lg_err, "bone_rest_err": rest_err})

	# S09 anatomical landmark consistency (runtime)
	var a := {}
	var P := func(id: String) -> Vector2: return r.pose.get_joint_character_position(id)
	for side: String in ["near", "far"]:
		a["hip_%s_above_crotch" % side] = (P.call("hip_" + side) as Vector2).y < (P.call("crotch") as Vector2).y
		a["hip_%s_below_waist" % side] = (P.call("hip_" + side) as Vector2).y > (P.call("spine_base") as Vector2).y
		a["knee_%s_between" % side] = (P.call("hip_" + side) as Vector2).y < (P.call("knee_" + side) as Vector2).y and (P.call("knee_" + side) as Vector2).y < (P.call("ankle_" + side) as Vector2).y
		a["elbow_%s_distinct" % side] = (P.call("elbow_" + side) as Vector2).distance_to(P.call("shoulder_" + side)) > 20.0 and (P.call("elbow_" + side) as Vector2).distance_to(P.call("wrist_" + side)) > 20.0
	a["hips_distinct"] = (P.call("hip_near") as Vector2).distance_to(P.call("hip_far")) > 30.0
	a["head_pivot_not_head_centre"] = (P.call("head_pivot") as Vector2).distance_to(P.call("head_centre")) > 100.0
	var near_hip_test: Vector2 = Vector2.ZERO
	for j: Dictionary in cd.data["joint_hints"]:
		if String(j["id"]) == "pelvis_leg_near":
			near_hip_test = CharacterDefinition.vec2(j["test_pivot_character"])
	a["near_hip_not_test_pivot"] = (P.call("hip_near") as Vector2).distance_to(near_hip_test) > 20.0
	var all_a := true
	for v: bool in a.values():
		all_a = all_a and v
	_rec("S09", "Anatomical landmark consistency", all_a, a)

	# S10 orientation: +X axis points to end landmark; bone_angle 0; no negative/non-uniform scale
	var or_err := 0.0
	var scale_bad: Array = []
	for id: String in reg.order:
		var e: BoneRegistry.Entry = reg.entries[id]
		var g := reg.character_transform(id)
		or_err = maxf(or_err, (g * Vector2(e.length, 0)).distance_to(CharacterDefinition.vec2(e.definition["character_end"])))
		var sc := e.bone.transform.get_scale()
		if absf(sc.x - 1.0) > 1e-5 or absf(sc.y - 1.0) > 1e-5 or e.bone.get_bone_angle() != 0.0 or e.bone.transform.determinant() < 0.0:
			scale_bad.append(id)
	_rec("S10", "Bone orientation", or_err < POS_TOL and scale_bad.is_empty(), {"end_point_max_err": or_err, "bad_scale_or_angle": scale_bad})

	# S11 lengths
	var len_bad: Array = []
	var lens := {}
	for id: String in reg.order:
		var e: BoneRegistry.Entry = reg.entries[id]
		lens[id] = snappedf(e.bone.get_length(), 0.01)
		if not is_finite(e.length) or e.length < 4.0 or absf(e.bone.get_length() - e.length) > 0.001 or e.bone.get_autocalculate_length_and_angle():
			len_bad.append(id)
	_rec("S11", "Bone length validity", len_bad.is_empty(), {"bad": len_bad, "lengths": lens})

	# S12-S19 forward kinematics
	var fk := {
		"S12": ["Forward kinematics root", [["root", 0.3, Vector2(40, -25)], ["root", -0.2, Vector2.ZERO]]],
		"S13": ["Forward kinematics pelvis", [["pelvis", 0.25, Vector2.ZERO]]],
		"S14": ["Forward kinematics chest", [["chest", 0.3, Vector2.ZERO]]],
		"S15": ["Forward kinematics arms (shoulder + upper arm)", [["shoulder_near", 0.2, Vector2.ZERO], ["shoulder_far", -0.2, Vector2.ZERO],
			["upper_arm_near", 0.5, Vector2.ZERO], ["upper_arm_far", -0.5, Vector2.ZERO]]],
		"S16": ["Forward kinematics elbows", [["forearm_near", -0.8, Vector2.ZERO], ["forearm_far", -0.8, Vector2.ZERO]]],
		"S17": ["Forward kinematics hips", [["thigh_near", -0.5, Vector2.ZERO], ["thigh_far", 0.5, Vector2.ZERO]]],
		"S18": ["Forward kinematics knees", [["shin_near", 1.0, Vector2.ZERO], ["shin_far", 1.0, Vector2.ZERO]]],
		"S19": ["Forward kinematics ankles", [["foot_near", -0.3, Vector2.ZERO], ["foot_far", 0.3, Vector2.ZERO]]],
	}
	var expect_sub := {
		"pelvis": ["spine", "chest", "neck", "head", "thigh_near", "toe_far"],
		"chest": ["neck", "head", "shoulder_near", "hand_near", "shoulder_far", "hand_far"],
		"shoulder_near": ["upper_arm_near", "forearm_near", "hand_near"],
		"forearm_near": ["hand_near"], "thigh_near": ["shin_near", "foot_near", "toe_near"],
		"shin_near": ["foot_near", "toe_near"], "foot_near": ["toe_near"],
	}
	var expect_not := {
		"chest": ["thigh_near", "thigh_far", "shin_near", "pelvis", "spine"],
		"shoulder_near": ["upper_arm_far", "hand_far", "head"], "thigh_near": ["thigh_far", "shin_far", "spine"],
		"forearm_near": ["upper_arm_near"], "foot_near": ["shin_near"],
	}
	for sid: String in fk.keys():
		var spec: Array = fk[sid]
		var det := {}
		var ok := true
		for c: Array in spec[1]:
			var res := _fk_check(r, String(c[0]), float(c[1]), c[2])
			for must: String in expect_sub.get(String(c[0]), []):
				if not (res["subtree"] as Array).has(must):
					res["errors"].append("%s should follow %s" % [must, c[0]])
					res["ok"] = false
			for mustnt: String in expect_not.get(String(c[0]), []):
				if (res["subtree"] as Array).has(mustnt):
					res["errors"].append("%s must not follow %s" % [mustnt, c[0]])
					res["ok"] = false
			det[String(c[0])] = {"ok": res["ok"], "errors": res["errors"], "moved_children": res["moved_children"], "subtree_size": (res["subtree"] as Array).size()}
			ok = ok and bool(res["ok"])
		if sid == "S12":
			det["character_origin_unchanged"] = r.definition.origin.is_equal_approx(cd.origin) and sd.origin.is_equal_approx(cd.origin)
			det["node_position_unchanged"] = r.position == Vector2.ZERO
			ok = ok and det["character_origin_unchanged"] and det["node_position_unchanged"]
		_rec(sid, String(spec[0]), ok, det)

	# S20 rest pose reset (random poses on all 22 bones, 200 cycles, also gameplay scale)
	var rng := RandomNumberGenerator.new()
	rng.seed = 404
	var rest_snap := _snapshot(r)
	for cyc_i in 200:
		for id: String in reg.order:
			r.pose.set_bone_pose(id, {"rotation": rng.randf_range(-1.2, 1.2), "position": Vector2(rng.randf_range(-15, 15), rng.randf_range(-15, 15))})
		r.set_visual_height(rng.randf_range(48, 300))
		r.reset_to_rest_pose()
		r.set_native_size()
	var drift := 0.0
	var now := _snapshot(r)
	for id: String in reg.order:
		drift = maxf(drift, (now["locals"][id] as Transform2D).origin.distance_to((rest_snap["locals"][id] as Transform2D).origin))
		drift = maxf(drift, absf(angle_difference((now["locals"][id] as Transform2D).get_rotation(), (rest_snap["locals"][id] as Transform2D).get_rotation())))
	for pid: String in now["sprites"].keys():
		drift = maxf(drift, (now["sprites"][pid] as Transform2D).origin.distance_to((rest_snap["sprites"][pid] as Transform2D).origin))
	_rec("S20", "Rest Pose reset", drift == 0.0 and r.validate_assembly()["passed"], {"max_drift": drift, "cycles": 200})

	# S21 repeated application is idempotent (absolute delta, not accumulated)
	r.pose.set_bone_rotation_delta("head", 0.2)
	var once: Transform2D = r.get_bone("head").transform
	for i in 100:
		r.pose.set_bone_rotation_delta("head", 0.2)
	var hundred: Transform2D = r.get_bone("head").transform
	var pose_a := SkeletonPoseProbes.to_pose(SkeletonPoseProbes.find("P13"), r.pose)
	r.pose.apply_pose(pose_a)
	var snap_a := _snapshot(r)
	for i in 100:
		r.pose.apply_pose(pose_a)
	var snap_b := _snapshot(r)
	var rep := 0.0
	for id: String in reg.order:
		rep = maxf(rep, (snap_a["bones"][id] as Transform2D).origin.distance_to((snap_b["bones"][id] as Transform2D).origin))
	var head_delta_ok := absf(angle_difference(once.get_rotation() - reg.get_entry("head").rest_local.get_rotation(), 0.2)) < 1e-5
	var cap := r.pose.capture_pose()
	r.reset_to_rest_pose()
	r.pose.apply_pose(cap)
	var snap_c := _snapshot(r)
	var cap_err := 0.0
	for id: String in reg.order:
		cap_err = maxf(cap_err, (snap_a["bones"][id] as Transform2D).origin.distance_to((snap_c["bones"][id] as Transform2D).origin))
	r.reset_to_rest_pose()
	_rec("S21", "Repeated pose application without drift", once == hundred and rep == 0.0 and head_delta_ok and cap_err < 1e-4,
		{"head_once_equals_100x": once == hundred, "head_delta_rad_ok": head_delta_ok, "P13_x100_max_px": rep, "capture_apply_roundtrip_px": cap_err})

	# S22 rigid attachment bind
	var bind_err := 0.0
	var wrong_parent: Array = []
	var exp_bone := {"head": "head", "neck": "neck", "torso": "chest", "arm_near": "upper_arm_near", "arm_far": "upper_arm_far",
		"pelvis": "pelvis", "leg_near": "thigh_near", "leg_far": "thigh_far", "boot_near": "foot_near", "boot_far": "foot_far"}
	for p: CharacterPart in r.parts.values():
		var exp_pos := CoordinateConverter.texture_to_character(Vector2.ZERO, p.source_offset, cd.origin)
		var cur := (r.get_skeleton().get_global_transform().affine_inverse() * p.node.get_global_transform()).origin
		bind_err = maxf(bind_err, cur.distance_to(exp_pos))
		if p.node.get_parent() != r.get_bone(String(exp_bone[p.id])) or not p.node.z_as_relative or p.node.z_index != p.layer_index:
			wrong_parent.append(p.id)
		# effective z (sum up the relative chain) must still be character z + layer index
		var ez := 0
		var n: Node = p.node
		while n != null and n is CanvasItem:
			ez += (n as CanvasItem).z_index
			if not (n as CanvasItem).z_as_relative:
				break
			n = n.get_parent()
		if ez != r.z_index + p.layer_index:
			wrong_parent.append("%s effective z %d" % [p.id, ez])
	# sprite_current == bone_current * bind under a pose
	r.pose.apply_pose(SkeletonPoseProbes.to_pose(SkeletonPoseProbes.find("P14"), r.pose))
	var pose_err := 0.0
	for pid: String in r.attachments.bindings.keys():
		var bnd: Dictionary = r.attachments.bindings[pid]
		var expected: Transform2D = reg.character_transform(String(bnd["bone"])) * (bnd["bind"] as Transform2D)
		var actual: Transform2D = r.get_skeleton().get_global_transform().affine_inverse() * (r.parts[pid] as CharacterPart).node.get_global_transform()
		pose_err = maxf(pose_err, actual.origin.distance_to(expected.origin))
	r.reset_to_rest_pose()
	var single_binding := true
	for p: CharacterPart in r.parts.values():
		if p.node.get_parent() is Node2D and r.groups.values().has(p.node.get_parent()):
			single_binding = false
	_rec("S22", "Rigid attachment bind transform", bind_err < POS_TOL and pose_err < POS_TOL and wrong_parent.is_empty() and single_binding,
		{"rest_position_max_err_px": bind_err, "posed_bone_times_bind_max_err_px": pose_err, "wrong_parent_or_z": wrong_parent,
		"sprites_only_under_bones": single_binding})

	# S24 rebuild skeleton without duplicates (20 full rebuilds + 5 skeleton-only rebuilds)
	var rb_ok := true
	var rb_info := {}
	var old_ids: Array = []
	for i in 20:
		for id: String in reg.order:
			old_ids.append(reg.get_bone(id).get_instance_id())
		r.build_character()
		reg = r.get_registry()
		var sk_count := r.find_children("*", "Skeleton2D", true, false).size()
		var bone_count := r.find_children("*", "Bone2D", true, false).size()
		var spr := r.find_children("*", "Sprite2D", true, false).size()
		var v2 := r.skeleton_generator.validate_skeleton()
		rb_info = {"skeleton2d": sk_count, "bone2d": bone_count, "sprites": spr, "validate": v2["passed"], "rig_errors": r.rig_errors.size()}
		if sk_count != 1 or bone_count != 22 or spr != 10 or not v2["passed"] or not r.rig_errors.is_empty():
			rb_ok = false
	for i in 5:
		r.rebuild_skeleton_only()
		var v3 := r.skeleton_generator.validate_skeleton()
		if r.find_children("*", "Skeleton2D", true, false).size() != 1 or r.find_children("*", "Bone2D", true, false).size() != 22 or not v3["passed"] or not r.validate_assembly()["passed"]:
			rb_ok = false
	var freed := 0
	for oid: int in old_ids:
		if not is_instance_id_valid(oid):
			freed += 1
	_rec("S24", "Rebuild skeleton without duplicate nodes", rb_ok and freed == old_ids.size(),
		{"last_cycle": rb_info, "old_bones_freed": "%d/%d" % [freed, old_ids.size()], "full_rebuilds": 20, "skeleton_only_rebuilds": 5})
	_free(r)

	# S25 22-instance independence
	var holder := CharacterDepthSorter.new()
	root.add_child(holder)
	var t0 := Time.get_ticks_usec()
	var crowd: Array[RiggedCharacter] = []
	for i in 22:
		var c := _new_rig(holder)
		c.position = Vector2(i * 120, 0)
		crowd.append(c)
	var build_ms := (Time.get_ticks_usec() - t0) / 1000.0
	var A := crowd[0]
	var B := crowd[1]
	var C := crowd[2]
	A.pose.set_bone_rotation_delta("head", 0.3)
	B.pose.set_bone_rotation_delta("shin_near", 1.0)
	C.pose.set_bone_rotation_delta("chest", 0.4)
	C.reset_to_rest_pose()
	var at_rest := func(x: RiggedCharacter) -> bool:
		for id: String in x.get_registry().order:
			var e: BoneRegistry.Entry = x.get_registry().entries[id]
			if not _xf_close(e.bone.transform, e.rest_local, 1e-5):
				return false
		return true
	var res25 := {}
	res25["A_head_changed"] = not _xf_close(A.get_bone("head").transform, A.get_registry().get_entry("head").rest_local, 1e-5)
	res25["B_knee_changed"] = not _xf_close(B.get_bone("shin_near").transform, B.get_registry().get_entry("shin_near").rest_local, 1e-5)
	res25["A_only_head"] = true
	for id: String in A.get_registry().order:
		if id != "head" and not _xf_close(A.get_bone(id).transform, A.get_registry().get_entry(id).rest_local, 1e-5):
			res25["A_only_head"] = false
	res25["C_reset_did_not_reset_A_B"] = res25["A_head_changed"] and res25["B_knee_changed"]
	var others_rest := true
	for i in range(2, 22):
		if not at_rest.call(crowd[i]):
			others_rest = false
	res25["others_at_rest"] = others_rest
	# rebuild instance 7 -> others keep their pose, 7 is valid
	crowd[7].build_character()
	res25["rebuilt_valid"] = crowd[7].skeleton_generator.validate_skeleton()["passed"]
	res25["A_still_posed_after_rebuild_of_7"] = not _xf_close(A.get_bone("head").transform, A.get_registry().get_entry("head").rest_local, 1e-5)
	var skels := {}
	var shared_tex := true
	for c: RiggedCharacter in crowd:
		skels[c.get_skeleton().get_instance_id()] = true
		for pid: String in c.parts.keys():
			if (c.parts[pid] as CharacterPart).texture != (A.parts[pid] as CharacterPart).texture:
				shared_tex = false
	res25["distinct_skeleton2d"] = skels.size()
	res25["textures_shared"] = shared_tex
	res25["skeleton_definition_shared"] = A.skeleton_generator.definition == B.skeleton_generator.definition
	res25["build_22_ms"] = build_ms
	var ok25 := true
	for k: String in ["A_head_changed", "B_knee_changed", "A_only_head", "C_reset_did_not_reset_A_B", "others_at_rest", "rebuilt_valid", "A_still_posed_after_rebuild_of_7", "textures_shared", "skeleton_definition_shared"]:
		ok25 = ok25 and bool(res25[k])
	ok25 = ok25 and int(res25["distinct_skeleton2d"]) == 22
	holder.sort_now()
	var zs := {}
	for c: RiggedCharacter in crowd:
		zs[c.z_index] = true
	res25["depth_sorter_distinct_bands"] = zs.size()
	ok25 = ok25 and zs.size() == 22
	_rec("S25", "22-instance pose independence", ok25, res25)
	_free(holder)

	results.append({"id": "S23", "name": "Actual Godot Rest Pose rendering", "status": "SEE tests/auto_skeleton/render_validation.gd"})
	var out := {"godot_version": Engine.get_version_info()["string"], "renderer": RenderingServer.get_current_rendering_method(),
		"passed": fails == 0, "fail_count": fails, "elapsed_ms": (Time.get_ticks_usec() - t_start) / 1000.0, "tests": results}
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path("res://tests/auto_skeleton/results"))
	var f := FileAccess.open(OUT, FileAccess.WRITE)
	f.store_string(JSON.stringify(out, "  "))
	f.close()
	print("wrote ", OUT, " fails=", fails)
	quit(0 if fails == 0 else 1)
