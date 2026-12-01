extends SceneTree
## Module 07 - automated animation tests E00-E48 (+ runtime memory), run in the Godot runtime (headless):
##   godot --headless --audio-driver Dummy --path . -s res://tests/animation/run_animation_tests.gd -- --out=<dir>
## Editor UI tests E49-E54: tests/animation/editor_ui_test.gd (needs a display). Python-side tests: tests/animation/test_anim_core.py.
## Status per test: PASS | FAIL | NEEDS_REVIEW | NOT_TESTED | ACCEPTED_BASELINE_LIMITATION. A test is never PASS unless it ran.

const SCENE := "res://scenes/characters/MeshBaseCharacterWeighted_v3.tscn"
const PROBES := "res://assets/animations/probes/"
const PROBE_IDS := ["rest_probe", "idle_probe", "elbow_bend_probe", "knee_bend_probe", "shoulder_swing_probe", "neck_tilt_probe", "run_cycle_probe",
	"kick_probe", "blend_transition_probe", "ik_target_probe", "event_marker_probe"]
var out := "res://tests/animation/results/"
var results := []
var rig: AnimRig
var holder: Node2D
var extra := {}


func _initialize() -> void:
	for a: String in OS.get_cmdline_user_args():
		if a.begins_with("--out="):
			out = a.substr(6)
	_run.call_deferred()


func _rec(id: String, name: String, status: Variant, detail: Variant = null) -> void:
	var st: String = ("PASS" if status else "FAIL") if typeof(status) == TYPE_BOOL else String(status)
	results.append({"id": id, "name": name, "status": st, "detail": detail})
	print("[%s] %s %s" % [id, st, name])


func _char() -> MeshCharacter:
	var c: MeshCharacter = (load(SCENE) as PackedScene).instantiate()
	holder.add_child(c)
	return c


func _player(c: MeshCharacter) -> AnimPlayer:
	var p := AnimPlayer.new()
	p.auto_process = false
	c.add_child(p)
	p.setup(c, rig)
	return p


func _clip(id: String) -> AnimClip:
	return AnimClip.load_file(PROBES + id + ".json")


func _base() -> Dictionary:
	return AnimClip.create("neg", 1.0, 30, false, rig).data.duplicate(true)


func _codes(rep: Dictionary) -> Array:
	return (rep["errors"] as Array).map(func(e: Dictionary) -> String: return String(e["code"]))


func _bone_world(c: MeshCharacter, b: String) -> Transform2D:
	return c.get_registry().character_transform(b)


func _run() -> void:
	holder = Node2D.new()
	root.add_child(holder)
	rig = AnimRig.get_default()
	var t_all := Time.get_ticks_msec()
	# ============================================================ E00-E05 baseline & schema
	_rec("E00", "accepted rig loads unchanged: profile signature == skeleton signature, 22 bones, rig errors none",
		rig.errors.is_empty() and rig.bones.size() == 22, {"signature": rig.signature, "errors": rig.errors})
	var bad_sig := _base()
	bad_sig["rig_signature"] = "0000"
	var c01 := _codes(AnimValidator.validate(bad_sig, rig))
	var ch := _char()
	var reg_ok := true
	for b: String in rig.bones:
		var e := ch.get_registry().get_entry(b)
		if e == null or not e.rest_local.is_equal_approx(Transform2D(float(rig.rest_rot[b]), rig.rest_pos[b] as Vector2)):
			reg_ok = false
	_rec("E01", "skeleton compatibility: runtime Bone2D rest locals == AnimRig rest data for all 22 bones; foreign rig signature rejected",
		reg_ok and "E_RIG_SIGNATURE" in c01, {"rest_match": reg_ok, "codes": c01})
	var parsed := {}
	var all_ok := true
	for id: String in PROBE_IDS:
		var c := _clip(id)
		var r := AnimValidator.validate(c.data, rig) if c != null else {"status": "REJECTED"}
		parsed[id] = r["status"]
		all_ok = all_ok and c != null and r["status"] != "REJECTED"
	_rec("E02", "valid clip parsing: all 11 probes parse + validate (not REJECTED)", all_ok, parsed)
	# negative tests: each mutation must be REJECTED with the expected code
	var neg := {}
	var cases := {
		"E_UNKNOWN_BONE": func(d: Dictionary) -> void: d["tracks"]["not_a_bone"] = {"rotation_delta_degrees": [{"time_seconds": 0.0, "value": 1.0}]},
		"E_TRACK_TYPE": func(d: Dictionary) -> void: d["tracks"]["spine"] = {"rotation_euler": [{"time_seconds": 0.0, "value": 1.0}]},
		"E_NONFINITE": func(d: Dictionary) -> void: d["tracks"]["spine"] = {"rotation_delta_degrees": [{"time_seconds": 0.0, "value": INF}]},
		"E_NONFINITE#nan": func(d: Dictionary) -> void: d["tracks"]["spine"] = {"rotation_delta_degrees": [{"time_seconds": NAN, "value": 1.0}]},
		"E_NONFINITE#string": func(d: Dictionary) -> void: d["tracks"]["spine"] = {"rotation_delta_degrees": [{"time_seconds": 0.0, "value": "nan"}]},
		"E_NEG_TIME": func(d: Dictionary) -> void: d["tracks"]["spine"] = {"rotation_delta_degrees": [{"time_seconds": -0.1, "value": 1.0}]},
		"E_TIME_OUT_OF_RANGE": func(d: Dictionary) -> void: d["tracks"]["spine"] = {"rotation_delta_degrees": [{"time_seconds": 1.5, "value": 1.0}]},
		"E_DUPLICATE_KEY": func(d: Dictionary) -> void: d["tracks"]["spine"] = {"rotation_delta_degrees": [{"time_seconds": 0.5, "value": 1.0}, {"time_seconds": 0.5, "value": 2.0}]},
		"E_BAD_INTERP": func(d: Dictionary) -> void: d["tracks"]["spine"] = {"rotation_delta_degrees": [{"time_seconds": 0.0, "value": 1.0, "interpolation": "bezier"}]},
		"E_EVENT": func(d: Dictionary) -> void: d["events"] = [{"time_seconds": 0.2}],
		"E_EVENT_TIME": func(d: Dictionary) -> void: d["events"] = [{"event_id": "x", "time_seconds": 3.0}],
		"E_EVENT_DUPLICATE": func(d: Dictionary) -> void: d["events"] = [{"event_id": "x", "time_seconds": 0.2}, {"event_id": "x", "time_seconds": 0.2}],
		"E_EVENT_BONE": func(d: Dictionary) -> void: d["events"] = [{"event_id": "x", "time_seconds": 0.2, "bone_id": "nope"}],
		"E_EVENT_LOOP_END": func(d: Dictionary) -> void:
			d["loop_mode"] = "loop"
			d["events"] = [{"event_id": "x", "time_seconds": 1.0}],
		"E_TRANSLATION_NOT_ALLOWED": func(d: Dictionary) -> void: d["tracks"]["thigh_near"] = {"position_delta_px": [{"time_seconds": 0.0, "value": [5.0, 0.0]}]},
		"E_TRANSLATION_RANGE": func(d: Dictionary) -> void: d["tracks"]["root"] = {"position_delta_px": [{"time_seconds": 0.0, "value": [500.0, 0.0]}]},
		"E_SCALE_NOT_ALLOWED": func(d: Dictionary) -> void: d["tracks"]["forearm_near"] = {"scale": [{"time_seconds": 0.0, "value": [1.5, 1.5]}]},
		"E_SCHEMA_VERSION": func(d: Dictionary) -> void: d["schema_version"] = 2,
		"E_RIG_FAMILY": func(d: Dictionary) -> void: d["rig_family_id"] = "other_rig",
		"E_DURATION": func(d: Dictionary) -> void: d["duration_seconds"] = 0.0,
		"E_FPS": func(d: Dictionary) -> void: d["authoring_fps"] = 25,
		"E_LOOP_MODE": func(d: Dictionary) -> void: d["loop_mode"] = "pingpong",
		"E_ROOT_MODE": func(d: Dictionary) -> void: d["root_motion_mode"] = "root_motion",
		"E_LIMIT_INVALID": func(d: Dictionary) -> void: d["tracks"]["forearm_near"] = {"rotation_delta_degrees": [{"time_seconds": 0.0, "value": -150.0}]},
		"E_APPROVED_WITHOUT_RECORD": func(d: Dictionary) -> void: d["quality_status"] = "APPROVED",
		"E_MISSING_FIELD": func(d: Dictionary) -> void: d.erase("tracks"),
		"E_LOOP_DISCONTINUITY": func(d: Dictionary) -> void:
			d["loop_mode"] = "loop"
			d["tracks"]["spine"] = {"rotation_delta_degrees": [{"time_seconds": 0.0, "value": 0.0}, {"time_seconds": 1.0, "value": 10.0}]},
		"E_ROOT_DRIFT": func(d: Dictionary) -> void:
			d["loop_mode"] = "loop"
			d["tracks"]["root"] = {"position_delta_px": [{"time_seconds": 0.0, "value": [0.0, 0.0]}, {"time_seconds": 1.0, "value": [10.0, 0.0]}]},
	}
	var neg_ok := true
	for code: String in cases.keys():
		var d := _base()
		(cases[code] as Callable).call(d)
		var r := AnimValidator.validate(d, rig)
		var want := code.split("#")[0]
		var hit: bool = r["status"] == "REJECTED" and (want in _codes(r) or (want == "E_LOOP_DISCONTINUITY" and "E_LOOP_DISCONTINUITY" in _codes(r)))
		neg[code] = {"status": r["status"], "codes": _codes(r), "detected": hit}
		neg_ok = neg_ok and hit
	var stress_d := _base()
	stress_d["tracks"]["forearm_near"] = {"rotation_delta_degrees": [{"time_seconds": 0.0, "value": -100.0}]}
	var sr := AnimValidator.validate(stress_d, rig)
	var stress_flag: bool = sr["status"] == "NEEDS_REVIEW" and (sr["warnings"] as Array).any(func(w: Dictionary) -> bool: return w["code"] == "W_LIMIT_STRESS")
	_rec("E03", "invalid clip rejection: %d negative cases each REJECTED with its own code; STRESS -> NEEDS_REVIEW (not clamped)" % cases.size(),
		neg_ok and stress_flag, {"cases": neg, "stress": sr["status"]})
	extra["negative_tests"] = neg
	# E04 stable serialization
	var ser_ok := true
	var ser := {}
	for id: String in PROBE_IDS:
		var c := _clip(id)
		var p1 := "user://ser_%s_1.json" % id
		var p2 := "user://ser_%s_2.json" % id
		c.save(p1)
		var c2 := AnimClip.load_file(p1)
		c2.save(p2)
		var same := FileAccess.get_file_as_string(p1) == FileAccess.get_file_as_string(p2)
		var nk1 := 0
		var nk2 := 0
		for trk: Dictionary in c.rot_tracks + c.pos_tracks:
			nk1 += (trk["times"] as PackedFloat64Array).size()
		for trk: Dictionary in c2.rot_tracks + c2.pos_tracks:
			nk2 += (trk["times"] as PackedFloat64Array).size()
		ser[id] = {"save_load_save_identical": same, "keys": [nk1, nk2], "events": [c.events.size(), c2.events.size()]}
		ser_ok = ser_ok and same and nk1 == nk2 and c.events.size() == c2.events.size()
	_rec("E04", "stable serialization: save -> load -> save byte-identical for all probes, no lost keys / events", ser_ok, ser)
	# E05 round trip export/import
	var c05 := _clip("run_cycle_probe")
	var anim := AnimExporter.to_animation(c05, ch)
	var rp := "user://run_cycle_probe_e05.tres"
	var err := ResourceSaver.save(anim, rp)
	var loaded := ResourceLoader.load(rp, "", ResourceLoader.CACHE_MODE_IGNORE) as Animation
	var tracks_ok := loaded != null and loaded.get_track_count() == anim.get_track_count() and absf(loaded.length - c05.duration) < 1e-6 \
		and loaded.loop_mode == Animation.LOOP_LINEAR
	var max05 := 0.0
	if loaded != null:
		for ti in loaded.get_track_count():
			var path := String(loaded.track_get_path(ti))
			if path.ends_with(":rotation"):
				var bn := path.get_slice(":", 0).get_file()
				for k in 20:
					var t := c05.duration * float(k) / 19.0
					var v := float(loaded.value_track_interpolate(ti, t))
					var want := float(rig.rest_rot[bn]) + deg_to_rad(float((c05.evaluate(t)["rotation"] as Dictionary).get(bn, 0.0)))
					max05 = maxf(max05, absf(rad_to_deg(wrapf(v - want, -PI, PI))))
	_rec("E05", "round trip export/import: .tres saved + reloaded (tracks %d, loop, length) and sampled values match the canonical clip (max %.4f deg)" %
		[anim.get_track_count(), max05], err == OK and tracks_ok and max05 < 0.5, {"max_deg": max05, "tracks": anim.get_track_count()})
	# ============================================================ E06-E12 pose & transforms
	var p06 := _player(ch)
	var rng := RandomNumberGenerator.new()
	rng.seed = 707
	var max06 := 0.0
	for i in 40:
		var d := _base()
		for b: String in rig.bones:
			var lim := rig.soft_range(b)
			if lim.size() == 2:
				d["tracks"][b] = {"rotation_delta_degrees": [{"time_seconds": 0.0, "value": rng.randf_range(float(lim[0]), float(lim[1]))}]}
		var c := AnimClip.from_dict(d)
		p06.play(c)
		var fk := rig.globals(c.evaluate(0.0)["rotation"], {})
		for b: String in rig.bones:
			var bt := _bone_world(ch, b)
			max06 = maxf(max06, maxf(bt.origin.distance_to((fk[b] as Transform2D).origin), (bt * Vector2(100, 0)).distance_to((fk[b] as Transform2D) * Vector2(100, 0))))
	_rec("E06", "FK correctness: 40 random production poses, runtime Bone2D world transforms == AnimRig FK (max %.6f px)" % max06, max06 < 1e-3, {"max_px": max06})
	p06.reset_to_rest()
	var rest_exact := true
	var first := {}
	var max07 := 0.0
	for b: String in rig.bones:
		var e := ch.get_registry().get_entry(b)
		first[b] = e.bone.transform
		max07 = maxf(max07, (e.bone.transform.origin - e.rest_local.origin).length() + absf(e.bone.transform.get_rotation() - e.rest_local.get_rotation()))
	for k in 50:                    # pose -> reset again: the reset result must be identical every time (no accumulation)
		p06.play(AnimClip.from_dict({"schema": "huyen_thoai_fc.animation_clip", "duration_seconds": 1.0, "authoring_fps": 30, "loop_mode": "once",
			"tracks": {"forearm_near": {"rotation_delta_degrees": [{"time_seconds": 0.0, "value": -float(k)}]}, "thigh_far": {"rotation_delta_degrees": [{"time_seconds": 0.0, "value": float(k % 30)}]}}, "events": []}))
		p06.reset_to_rest()
	for b: String in rig.bones:
		rest_exact = rest_exact and ch.get_registry().get_entry(b).bone.transform == first[b]
	_rec("E07", "rest pose reset: equal to the accepted rest locals (max %s px+rad, BonePoseController rebuild) and bit-identical after 50 further pose/reset cycles (no drift)" % String.num_scientific(max07),
		rest_exact and max07 < 1e-5, {"max_diff": max07})
	var c08 := AnimClip.from_dict(_base())
	c08.data["tracks"]["forearm_far"] = {"rotation_delta_degrees": [{"time_seconds": 0.0, "value": -45.0}]}
	c08.data["tracks"]["root"] = {"position_delta_px": [{"time_seconds": 0.0, "value": [7.0, -12.0]}]}
	c08.compile()
	p06.play(c08)
	var b08 := ch.get_bone("forearm_far")
	var r08 := ch.get_bone("root")
	var conv_ok := absf(b08.rotation - (float(rig.rest_rot["forearm_far"]) + deg_to_rad(-45.0))) < 1e-6 and r08.position.is_equal_approx((rig.rest_pos["root"] as Vector2) + Vector2(7, -12))
	_rec("E08", "bone local transform convention: Bone2D.rotation = rest + deg_to_rad(delta), root.position = rest_origin + offset px (no double transform)",
		conv_ok, {"forearm_far_rotation": b08.rotation, "root_position": r08.position})
	p06.reset_to_rest()
	var before := {}
	for b: String in rig.bones:
		before[b] = _bone_world(ch, b)
	var c09 := AnimClip.from_dict(_base())
	c09.data["tracks"]["upper_arm_near"] = {"rotation_delta_degrees": [{"time_seconds": 0.0, "value": 20.0}]}
	c09.compile()
	p06.play(c09)
	var moved_children := 0
	var moved_others := []
	for b: String in rig.bones:
		var changed := not (_bone_world(ch, b) as Transform2D).is_equal_approx(before[b])
		var in_sub := b in rig.subtree("upper_arm_near")
		if in_sub and b != "upper_arm_near" and changed:
			moved_children += 1
		if not in_sub and changed:
			moved_others.append(b)
	var up_origin_same := _bone_world(ch, "upper_arm_near").origin.is_equal_approx((before["upper_arm_near"] as Transform2D).origin)
	c09.data["tracks"] = {"forearm_near": {"rotation_delta_degrees": [{"time_seconds": 0.0, "value": -40.0}]}}
	c09.compile()
	p06.play(c09)
	var parent_same := (_bone_world(ch, "upper_arm_near") as Transform2D).is_equal_approx(before["upper_arm_near"])
	_rec("E09", "parent-child propagation: upper_arm rotation moves its %d descendants only (pivot fixed); child rotation leaves the parent untouched" % moved_children,
		moved_children == 2 and moved_others.is_empty() and up_origin_same and parent_same, {"moved_children": moved_children, "moved_others": moved_others})
	var run := _clip("run_cycle_probe")
	p06.play(run)
	var ref := {}
	p06.seek(0.37)
	for b: String in rig.bones:
		ref[b] = ch.get_bone(b).transform
	for i in 2000:
		p06.advance(0.01 + 0.0003 * float(i % 7))
	p06.seek(0.37)
	var drift := 0.0
	for b: String in rig.bones:
		drift = maxf(drift, (ch.get_bone(b).transform.origin - (ref[b] as Transform2D).origin).length() + absf(ch.get_bone(b).transform.get_rotation() - (ref[b] as Transform2D).get_rotation()))
	_rec("E10", "repeated evaluation: 2000 irregular advances (%d loops) then seek(0.37) -> identical pose (drift %s)" % [p06.cycles, String.num_scientific(drift)], drift == 0.0,
		{"drift": drift, "cycles": p06.cycles})
	var lim_ok := true
	var lim_detail := {}
	for b: String in rig.bones:
		var s := rig.soft_range(b)
		if s.size() != 2:
			continue
		var st := rig.stress_range(b)
		var cs := [rig.classify_bone(b, float(s[1])), rig.classify_bone(b, float(s[1]) + 0.1), rig.classify_bone(b, float(st[1]) + 0.1),
			rig.classify_bone(b, float(s[0])), rig.classify_bone(b, float(s[0]) - 0.1)]
		var hi_exp := "STRESS" if float(s[1]) < float(st[1]) else "INVALID"      # forearm: soft upper == stress upper (5 deg)
		var lo_exp := "STRESS" if float(s[0]) > float(st[0]) else "INVALID"
		lim_detail[b] = cs
		lim_ok = lim_ok and cs[0] == "PRODUCTION" and cs[1] == hi_exp and cs[2] == "INVALID" and cs[3] == "PRODUCTION" and cs[4] == lo_exp
	var dclamp := _base()
	dclamp["tracks"]["forearm_near"] = {"rotation_delta_degrees": [{"time_seconds": 0.0, "value": -100.0}]}
	var snap := JSON.stringify(dclamp)
	AnimValidator.validate(dclamp, rig)
	_rec("E11", "joint limits from skeleton_definition: soft edge PRODUCTION, +0.1 STRESS, beyond stress INVALID for all 21 limited bones; validation never clamps the data",
		lim_ok and snap == JSON.stringify(dclamp), lim_detail)
	var au := AnimAuthoring.new(rig)
	var e12 := {"thigh_position_key": au.add_position_key("thigh_near", 0.0, Vector2(5, 0)), "root_position_key": au.add_position_key("root", 0.0, Vector2(0, -5)),
		"thigh_pose_position": au.set_pose_position("thigh_near", Vector2(1, 1)), "scale_rejected": "E_SCALE_NOT_ALLOWED" in neg["E_SCALE_NOT_ALLOWED"]["codes"],
		"translation_rejected": "E_TRANSLATION_NOT_ALLOWED" in neg["E_TRANSLATION_NOT_ALLOWED"]["codes"]}
	_rec("E12", "unauthorized transforms: thigh translation refused by API + validator, scale tracks refused, root offset allowed within policy",
		not bool(e12["thigh_position_key"]) and bool(e12["root_position_key"]) and not bool(e12["thigh_pose_position"]) and bool(e12["scale_rejected"]) and bool(e12["translation_rejected"]), e12)
	# ============================================================ E13-E18 IK
	var ik := {}
	for chain: String in ["arm_near", "arm_far", "leg_near", "leg_far"]:
		var names: Array = AnimRig.IK_CHAINS[chain]
		var up := String(names[0])
		var lo := String(names[1])
		var worst := 0.0
		var len_err := 0.0
		for i in 150:
			var su := rig.soft_range(up)
			var sl := rig.soft_range(lo)
			var pose := {up: rng.randf_range(float(su[0]), float(su[1])), lo: rng.randf_range(float(sl[0]), float(sl[1]))}
			var tgt: Vector2 = rig.joint_positions(pose, {})[String(names[2])]["start"]
			var r := TwoBoneIK.solve(rig, chain, tgt, {}, {})
			worst = maxf(worst, float(r["error_px"]))
			var jp := rig.joint_positions(r["rotation"], {})
			var jr := rig.joint_positions({}, {})
			for b: String in [up, lo]:
				var l0 := (jr[b]["start"] as Vector2).distance_to(jr[rig.children_of(b)[0]]["start"])
				var l1 := (jp[b]["start"] as Vector2).distance_to(jp[rig.children_of(b)[0]]["start"])
				len_err = maxf(len_err, absf(l1 - l0))
		var far_t := (rig.joint_positions({}, {})[String(names[0])]["start"] as Vector2) + Vector2(2000, 0)
		var ru := TwoBoneIK.solve(rig, chain, far_t, {}, {}, "natural", false)
		var reach := float((ru["lengths_px"] as Array)[0]) + float((ru["lengths_px"] as Array)[1])
		var dist := (rig.joint_positions({}, {})[up]["start"] as Vector2).distance_to(far_t)
		ik[chain] = {"reachable_max_error_px": worst, "bone_length_error_px": len_err, "unreachable_flag": not bool(ru["reachable"]),
			"unreachable_residual_px": ru["error_px"], "expected_residual_px": dist - reach}
	_rec("E13", "arm IK reachable: 300 production targets (near+far) solved, max error %s px" % String.num_scientific(maxf(ik["arm_near"]["reachable_max_error_px"], ik["arm_far"]["reachable_max_error_px"])),
		float(ik["arm_near"]["reachable_max_error_px"]) < 1e-3 and float(ik["arm_far"]["reachable_max_error_px"]) < 1e-3, {"arm_near": ik["arm_near"], "arm_far": ik["arm_far"]})
	_rec("E14", "arm IK unreachable: reachable=false, chain straightened toward the target, residual == distance - reach (no stretching)",
		bool(ik["arm_near"]["unreachable_flag"]) and absf(float(ik["arm_near"]["unreachable_residual_px"]) - float(ik["arm_near"]["expected_residual_px"])) < 0.01,
		{"arm_near": ik["arm_near"]})
	_rec("E15", "leg IK reachable: 300 production targets (near+far) solved, max error %s px" % String.num_scientific(maxf(ik["leg_near"]["reachable_max_error_px"], ik["leg_far"]["reachable_max_error_px"])),
		float(ik["leg_near"]["reachable_max_error_px"]) < 1e-3 and float(ik["leg_far"]["reachable_max_error_px"]) < 1e-3, {"leg_near": ik["leg_near"], "leg_far": ik["leg_far"]})
	_rec("E16", "leg IK unreachable: reachable=false, residual == distance - reach (lengths preserved)",
		bool(ik["leg_far"]["unreachable_flag"]) and absf(float(ik["leg_far"]["unreachable_residual_px"]) - float(ik["leg_far"]["expected_residual_px"])) < 0.01, {"leg_far": ik["leg_far"]})
	var base_pose := {"thigh_far": 10.0, "shin_far": 30.0, "forearm_far": -40.0, "spine": 5.0}
	var tgt17: Vector2 = rig.joint_positions({"upper_arm_near": 10.0, "forearm_near": -50.0}, {})["hand_near"]["start"]
	var r17 := TwoBoneIK.solve(rig, "arm_near", tgt17, base_pose, {})
	var only_near: bool = (r17["rotation"] as Dictionary).keys() == ["upper_arm_near", "forearm_near"]
	_rec("E17", "near/far independence: solving arm_near writes only upper_arm_near + forearm_near; far bones / other chains untouched", only_near, r17["rotation"])
	var len_ok := true
	for chain: String in ik.keys():
		len_ok = len_ok and float(ik[chain]["bone_length_error_px"]) < 1e-4
	# singularity + bend direction: target swept along the arm line across full reach
	var jr0 := rig.joint_positions({}, {})
	var sh: Vector2 = jr0["upper_arm_near"]["start"]
	var wr: Vector2 = jr0["hand_near"]["start"]
	var dirv := (wr - sh).normalized()
	var prev := NAN
	var max_jump := 0.0
	var monotonic := true
	for i in 201:
		var tt := sh + dirv * lerpf(80.0, 220.0, float(i) / 200.0)
		var r := TwoBoneIK.solve(rig, "arm_near", tt, {}, {}, "natural", false)
		var v := float(r["rotation"]["forearm_near"]) * float(rig.motion_sign["forearm_near"])     # anatomical flexion
		if not is_nan(prev):
			max_jump = maxf(max_jump, absf(v - prev))
			monotonic = monotonic and v <= prev + 1e-6          # flexion decreases while the target moves away: no flip
		prev = v
	var tb: Vector2 = rig.joint_positions({"upper_arm_near": 10.0, "forearm_near": -60.0}, {})["hand_near"]["start"]     # production target
	var rn := TwoBoneIK.solve(rig, "arm_near", tb, {}, {}, "natural", false)
	var rr := TwoBoneIK.solve(rig, "arm_near", tb, {}, {}, "reverse", false)
	var an_n := float(rn["rotation"]["forearm_near"]) * float(rig.motion_sign["forearm_near"])
	var an_r := float(rr["rotation"]["forearm_near"]) * float(rig.motion_sign["forearm_near"])
	var bend_ok := an_n > 10.0 and an_r < -10.0 and float(rn["error_px"]) < 1e-3 and float(rr["error_px"]) < 1e-3
	_rec("E18", "bone length preservation (max %s px) + singularity sweep through full reach (flexion monotonic, no flip; largest step %.2f deg at the singular point) + natural/reverse bend" %
		[String.num_scientific(ik.values().map(func(x: Dictionary) -> float: return float(x["bone_length_error_px"])).max()), max_jump], len_ok and monotonic and bend_ok,
		{"max_step_jump_deg": max_jump, "monotonic": monotonic, "natural": rn["rotation"], "reverse": rr["rotation"]})
	# ============================================================ E19-E25 timeline & keyframes (authoring layer)
	var a := AnimAuthoring.new(rig)
	a.new_clip("e19", 1.0, 30, false)
	var h0 := JSON.stringify(a.clip.data)
	var ok19 := a.add_key("spine", 0.0, 0.0) and a.add_key("spine", 0.5, 10.0) and a.update_key("spine", 0.5, 12.0) and a.remove_key("spine", 0.0)
	var keys19: Array = a.clip.data["tracks"]["spine"]["rotation_delta_degrees"]
	_rec("E19", "add / update / delete keyframe", ok19 and keys19.size() == 1 and float(keys19[0]["value"]) == 12.0, keys19)
	a.add_key("spine", 0.0, 0.0)
	var mv := a.move_key("spine", 0.5, 0.7)
	var dup_block := not a.move_key("spine", 0.7, 0.0)
	_rec("E20", "move keyframe (0.5 -> 0.7 s); moving onto an existing key is refused (no duplicate timestamps)", mv and dup_block and absf(a.clip.evaluate(0.7)["rotation"]["spine"] - 12.0) < 1e-9)
	a.add_key("chest", 0.2, 5.0)
	a.add_key("neck", 0.4, -3.0)
	a.add_position_key("root", 0.3, Vector2(0, -4))
	var ev21 := a.clip.evaluate(0.35)
	_rec("E21", "multiple tracks: spine/chest/neck rotation + root position evaluated together",
		(ev21["rotation"] as Dictionary).size() == 3 and (ev21["position"] as Dictionary).has("root"), {"tracks": a.clip.bones_used()})
	var ncopy := a.copy_keys([{"bone": "chest", "time_seconds": 0.2}, {"bone": "neck", "time_seconds": 0.4}])
	var pst := a.paste_keys(0.5)
	var ch_keys: Array = a.clip.data["tracks"]["chest"]["rotation_delta_degrees"]
	var nk_keys: Array = a.clip.data["tracks"]["neck"]["rotation_delta_degrees"]
	_rec("E22", "copy/paste keyframes keep relative timing (chest 0.2 -> 0.5, neck 0.4 -> 0.7)", ncopy == 2 and pst and ch_keys.size() == 2 and nk_keys.size() == 2
		and absf(float(nk_keys[1]["time_seconds"]) - 0.7) < 1e-9)
	var h_final := JSON.stringify(a.clip.data)
	var n_undo := 0
	while a.undo():
		n_undo += 1
	var back_to_start := JSON.stringify(a.clip.data) == h0
	var n_redo := 0
	while a.redo():
		n_redo += 1
	_rec("E23", "undo/redo: %d operations undone back to the empty clip and redone to the same final clip (no data loss)" % n_undo,
		back_to_start and n_redo == n_undo and JSON.stringify(a.clip.data) == h_final, {"undo": n_undo, "redo": n_redo})
	var hb := JSON.stringify(a.clip.data)
	a.auto_key = false
	a.set_time(0.6)
	a.set_pose_bone("head", 7.0)
	var unchanged_off := JSON.stringify(a.clip.data) == hb
	a.set_time(0.1)
	a.set_time(0.9)
	var unchanged_scrub := JSON.stringify(a.clip.data) == hb
	a.auto_key = true
	a.set_time(0.6)
	a.set_pose_bone("head", 7.0)
	var keyed := (a.clip.data["tracks"] as Dictionary).has("head")
	_rec("E24", "auto keyframe: OFF never writes the clip (edit + scrub), ON writes one key at the playhead", unchanged_off and unchanged_scrub and keyed)
	var cA := _clip("kick_probe")
	var cB := _clip("kick_probe")
	var det := true
	for i in 200:
		var t := cA.duration * float(i) / 199.0
		if JSON.stringify(cA.evaluate(t)) != JSON.stringify(cB.evaluate(t)) or JSON.stringify(cA.evaluate(t)) != JSON.stringify(cA.evaluate(t)):
			det = false
	_rec("E25", "deterministic evaluation: 200 samples identical across two independent loads and repeated calls", det)
	# ============================================================ E26-E31 interpolation & playback
	var ci := AnimClip.from_dict(_base())
	ci.data["tracks"] = {"spine": {"rotation_delta_degrees": [{"time_seconds": 0.0, "value": 0.0, "interpolation": "step"}, {"time_seconds": 1.0, "value": 10.0}]},
		"chest": {"rotation_delta_degrees": [{"time_seconds": 0.0, "value": 0.0, "interpolation": "linear"}, {"time_seconds": 1.0, "value": 10.0}]},
		"neck": {"rotation_delta_degrees": [{"time_seconds": 0.0, "value": 0.0, "interpolation": "smooth"}, {"time_seconds": 1.0, "value": 10.0}]}}
	ci.compile()
	var step_ok: bool = ci.evaluate(0.999)["rotation"]["spine"] == 0.0 and ci.evaluate(1.0)["rotation"]["spine"] == 10.0
	_rec("E26", "step interpolation holds the left key until the next key", step_ok)
	var lin_ok := absf(float(ci.evaluate(0.25)["rotation"]["chest"]) - 2.5) < 1e-9 and absf(float(ci.evaluate(0.5)["rotation"]["chest"]) - 5.0) < 1e-9
	_rec("E27", "linear interpolation exact (0.25 -> 2.5, 0.5 -> 5.0)", lin_ok)
	var sm_prev := -1.0
	var mono := true
	var inside := true
	for i in 1001:
		var v := float(ci.evaluate(float(i) / 1000.0)["rotation"]["neck"])
		mono = mono and v >= sm_prev - 1e-12
		inside = inside and v >= -1e-12 and v <= 10.0 + 1e-12
		sm_prev = v
	_rec("E28", "smooth interpolation: zero-tangent cubic, monotonic, never overshoots the keys (1001 samples), midpoint 5.0",
		mono and inside and absf(float(ci.evaluate(0.5)["rotation"]["neck"]) - 5.0) < 1e-9)
	var cr := _base()
	cr["tracks"]["spine"] = {"rotation_delta_degrees": [{"time_seconds": 0.0, "value": 170.0}, {"time_seconds": 1.0, "value": -170.0}]}
	var rr2 := AnimValidator.validate(cr, rig)
	var has_long: bool = (rr2["warnings"] as Array).any(func(w: Dictionary) -> bool: return w["code"] == "W_LONG_ROTATION")
	var cwrap := AnimClip.from_dict(cr)
	var mid := float(cwrap.evaluate(0.5)["rotation"]["spine"])
	_rec("E29", "rotation continuity: deltas are never wrapped (170 -> -170 passes through 0, mid %.1f) and a > 180 deg jump between keys is flagged" % mid,
		has_long and absf(mid) < 1e-9, {"codes": _codes(rr2), "warnings": (rr2["warnings"] as Array).map(func(w: Dictionary) -> String: return String(w["code"]))})
	var loops := {}
	var loop_ok := true
	for id: String in ["idle_probe", "run_cycle_probe", "shoulder_swing_probe", "neck_tilt_probe", "event_marker_probe"]:
		var c := _clip(id)
		var r := AnimValidator.continuity(c, rig)
		loops[id] = r["loop"]
		loop_ok = loop_ok and float(r["loop"]["pose_delta_deg"]) < 0.01 and float(r["loop"]["position_delta_px"]) < 0.01
	var broken: bool = "E_LOOP_DISCONTINUITY" in neg["E_LOOP_DISCONTINUITY"]["codes"]
	_rec("E30", "loop continuity: 5 loop probes first == last pose (rotation, root position), seam velocity measured; a broken loop is rejected", loop_ok and broken, loops)
	var spd := {}
	var spd_ok := true
	for s: float in [0.25, 0.5, 1.0, 2.0]:
		var c := _clip("run_cycle_probe")
		var pl := _player(ch)
		pl.speed = s
		pl.play(c)
		for i in 120:
			pl.advance(1.0 / 60.0)
		var expect := fposmod(2.0 * s, c.duration)
		spd[str(s)] = {"time": pl.time, "expected": expect, "cycles": pl.cycles}
		spd_ok = spd_ok and absf(float(pl.cycles) * c.duration + pl.time - 2.0 * s) < 1e-6      # total clip time == real time * speed
		pl.queue_free()
	_rec("E31", "playback speed 0.25/0.5/1/2x: after 2.0 s of real time, clip time = 2.0*speed mod duration and cycle counts exact (frame-rate independent)", spd_ok, spd)
	# ============================================================ E32-E36 root motion & events
	var c32 := _clip("run_cycle_probe")
	var p32 := _player(ch)
	ch.position = Vector2(321, 654)
	p32.play(c32)
	var root0 := ch.get_bone("root").position
	var node_pos_ok := true
	for i in 600:
		p32.advance(1.0 / 60.0)
		node_pos_ok = node_pos_ok and ch.position == Vector2(321, 654)
	p32.seek(0.0)
	var root_back := ch.get_bone("root").position.is_equal_approx(root0)
	var gb: Dictionary = c32.data["metadata"]["ground_bake"]
	_rec("E32", "in-place root: 600 frames (%d loops) never move the character node (gameplay position); root offset returns exactly to its start; drift rejected (E_ROOT_DRIFT)" % p32.cycles,
		node_pos_ok and root_back and "E_ROOT_DRIFT" in neg["E_ROOT_DRIFT"]["codes"], {"root_y_range": gb["root_y_range"], "cycles": p32.cycles})
	p32.reset_to_rest()
	var sorter := CharacterDepthSorter.new()
	holder.add_child(sorter)
	var cs: Array = []
	for i in 6:
		var c := _char()
		holder.remove_child(c)
		sorter.add_child(c)
		c.position = Vector2(100.0 * i, 500.0 - 30.0 * i)
		var pl := _player(c)
		pl.play(_clip("run_cycle_probe" if i % 2 == 0 else "kick_probe"))
		cs.append(pl)
	sorter.sort_now()
	var order0 := JSON.stringify(sorter.last_order)
	var stable := true
	var z0 := cs.map(func(pl: AnimPlayer) -> int: return pl.character.z_index)
	for f in 90:
		for pl: AnimPlayer in cs:
			pl.advance(1.0 / 60.0)
		sorter.sort_now()
		stable = stable and JSON.stringify(sorter.last_order) == order0 and cs.map(func(pl: AnimPlayer) -> int: return pl.character.z_index) == z0
	var rest_c := _clip("rest_probe")
	var p33 := _player(ch)
	p33.play(rest_c)
	var anchor_ok := ch.get_bone("root").position == (rig.rest_pos["root"] as Vector2)
	_rec("E33", "ground anchor stability: rest probe keeps root at the Character Origin; 6 animated characters with root bounce keep their CharacterDepthSorter order / z bands for 90 frames",
		stable and anchor_ok, {"order": sorter.last_order})
	# events
	var ce := _clip("event_marker_probe")
	var pe := _player(ch)
	pe.record_events = true
	pe.play(ce)
	for i in 59:
		pe.advance(1.0 / 60.0)
	var pass1: Array = pe.dispatched.map(func(e: Dictionary) -> String: return String(e["event_id"]))
	var want1 := ["foot_contact_near", "animation_peak", "foot_contact_far", "impact"]
	_rec("E34", "event dispatch: one pass fires each marker exactly once, in time order", pass1 == want1, pass1)
	pe.dispatched.clear()
	pe.play(ce)
	for i in 180:
		pe.advance(1.0 / 60.0)
	var counts := {}
	for e: Dictionary in pe.dispatched:
		counts[e["event_id"]] = int(counts.get(e["event_id"], 0)) + 1
	var loop_ev_ok := int(counts.get("foot_contact_near", 0)) == 4 and int(counts.get("impact", 0)) == 3 and int(counts.get("animation_peak", 0)) == 3
	var fast := _player(ch)
	fast.record_events = true
	fast.speed = 8.0
	fast.play(ce)
	for i in 30:
		fast.advance(1.0 / 60.0)
	var fast_seq: Array = fast.dispatched.map(func(e: Dictionary) -> String: return String(e["event_id"]))
	var order_ok := true
	for i in range(0, fast_seq.size() - 3, 4):
		order_ok = order_ok and fast_seq.slice(i, i + 4) == want1
	_rec("E35", "loop events: 3 s at 1x -> start marker x4 (t=0 at each cycle start, incl. the 4th start), others x3, never duplicated at the wrap; 8x speed keeps the order",
		loop_ev_ok and order_ok, {"counts_3s": counts, "fast_8x": fast_seq})
	pe.dispatched.clear()
	pe.play(ce)
	pe.pause()
	for i in 120:
		pe.advance(1.0 / 60.0)
	var paused_none := pe.dispatched.size() == 1         # only the t=0 marker at play()
	pe.dispatched.clear()
	pe.seek(0.6)
	var seek_silent := pe.dispatched.is_empty()
	pe.seek(0.1)
	pe.seek(0.8, true)
	var seek_disp: Array = pe.dispatched.map(func(e: Dictionary) -> String: return String(e["event_id"]))
	pe.dispatched.clear()
	pe.stop()
	pe.reset_to_rest()
	var stop_none := pe.dispatched.is_empty()
	_rec("E36", "seek / pause / stop policy: pause fires nothing, seek() silent, seek(dispatch=true) fires only the skipped markers, stop/reset fire nothing",
		paused_none and seek_silent and seek_disp == ["animation_peak", "foot_contact_far", "impact"] and stop_none, {"seek_dispatch": seek_disp})
	# ============================================================ E37-E42 import/export & AI API (Godot side)
	var ai := AnimAuthoring.new(rig)
	ai.new_clip("ai_generated_wave", 1.2, 30, true)
	for i in 7:
		var t := 1.2 * float(i) / 6.0
		ai.apply_pose_at(t, {"upper_arm_near": 25.0 * sin(TAU * float(i) / 6.0), "forearm_near": -45.0 - 30.0 * sin(TAU * float(i) / 6.0)}, "smooth")
	ai.add_event("animation_peak", 0.3)
	var aip := "user://ai_generated_wave.json"
	ai.save_clip(aip)
	var air := AnimValidator.validate(AnimClip.load_file(aip).data, rig)
	_rec("E37", "headless clip generation (Godot API, no UI): 7 programmatic poses + event -> saved -> %s" % air["status"], air["status"] == "VALIDATED", air)
	var pp := "user://pose_e38.json"
	ai.set_time(0.0)
	ai.reset_pose()
	ai.set_pose_bone("spine", 6.0)
	ai.set_pose_bone("forearm_far", -30.0)
	ai.save_pose(pp, "e38_pose")
	var lp := ai.load_pose(pp)
	var ren := AnimAuthoring.rename_pose(pp, "e38_renamed", "user://pose_e38_renamed.json")
	var lp2 := AnimAuthoring.read_pose("user://pose_e38_renamed.json")
	var applied := ai.apply_pose_file("user://pose_e38_renamed.json", 0.6)
	var del := AnimAuthoring.delete_pose("user://pose_e38_renamed.json")
	var lib_ok := true
	var lib_n := 0
	for f: String in DirAccess.get_files_at("res://assets/animations/poses/"):
		if f.ends_with(".json"):
			ai.last_error = ""
			var pz := ai.load_pose("res://assets/animations/poses/" + f)
			lib_ok = lib_ok and ai.last_error == "" and (not pz.is_empty() or f == "rest.json")       # the rest pose is valid and empty
			lib_n += 1
	lib_ok = lib_ok and lib_n == 6
	_rec("E38", "programmatic pose creation: save / load / rename / apply to timeline / delete + the 6 technical pose files load",
		lp.get("spine", 0.0) == 6.0 and ren and String(lp2.get("pose_id", "")) == "e38_renamed" and applied and del and lib_ok,
		{"pose": lp, "rename": ren, "renamed_id": lp2.get("pose_id", ""), "applied": applied, "deleted": del, "library_ok": lib_ok, "last_error": ai.last_error})
	var hv := {}
	var hv_ok := true
	for id: String in PROBE_IDS:
		var r := AnimValidator.validate(_clip(id).data, rig)
		hv[id] = {"status": r["status"], "samples": r["samples"].get("sample_count", 0), "warnings": (r["warnings"] as Array).map(func(w: Dictionary) -> String: return String(w["code"]))}
		hv_ok = hv_ok and r["status"] != "REJECTED"
	_rec("E39", "headless validation: all probes validated in the Godot runtime with continuous sampling", hv_ok, hv)
	var exp := {}
	var exp_ok := true
	var par := {}
	var par_ok := true
	var b2 := _char()
	var pa := _player(ch)
	for id: String in PROBE_IDS:
		var c := _clip(id)
		var res_path := "res://assets/animations/runtime/%s.tres" % id
		var an := ResourceLoader.load(res_path, "", ResourceLoader.CACHE_MODE_IGNORE) as Animation
		exp[id] = an != null and an.get_track_count() >= 22 and String(an.get_meta("source_animation_id", "")) == id and String(an.get_meta("source_rig_signature", "")) == rig.signature
		exp_ok = exp_ok and bool(exp[id])
		if an == null:
			continue
		var apl := AnimationPlayer.new()
		b2.add_child(apl)
		apl.root_node = apl.get_path_to(b2)
		var lib := AnimationLibrary.new()
		lib.add_animation("c", an)
		apl.add_animation_library("", lib)
		apl.callback_mode_process = AnimationMixer.ANIMATION_CALLBACK_MODE_PROCESS_MANUAL
		apl.callback_mode_method = AnimationMixer.ANIMATION_CALLBACK_MODE_METHOD_IMMEDIATE
		apl.play("c")
		pa.play(c)
		var md := 0.0
		var mp := 0.0
		for i in 97:
			var t := c.duration * float(i) / 96.0
			pa.seek(t)
			apl.seek(t, true)
			for b: String in rig.bones:
				md = maxf(md, absf(rad_to_deg(wrapf(ch.get_bone(b).rotation - b2.get_bone(b).rotation, -PI, PI))))
				mp = maxf(mp, (_bone_world(ch, b) * (rig.end_local[b] as Vector2)).distance_to(_bone_world(b2, b) * (rig.end_local[b] as Vector2)))
		par[id] = {"max_deg": md, "max_px": mp}
		par_ok = par_ok and md < 0.5 and mp < 2.0
		apl.queue_free()
	_rec("E40", "runtime resource export: 11 generated .tres resources load, carry source id + rig signature, >= 22 tracks", exp_ok, exp)
	_rec("E41", "runtime playback parity: exported Animation (AnimationPlayer) vs canonical AnimPlayer, 97 samples x 22 bones per probe, max %.3f deg / %.3f px (tolerance 0.5 deg / 2 px: 120 Hz bake)" %
		[par.values().map(func(x: Dictionary) -> float: return float(x["max_deg"])).max(), par.values().map(func(x: Dictionary) -> float: return float(x["max_px"])).max()], par_ok, par)
	_rec("E42", "batch processing: animation_tool.py batch (Python CLI driving the Godot runner) - result recorded by the Python suite", "NOT_TESTED",
		"run by tests/animation/test_anim_core.py / runner; see python_tests.json")
	# ============================================================ E43-E48 deformation & runtime integration
	var geo := {}
	var geo_ok := true
	var gch := _char()
	var gp := _player(gch)
	for id: String in PROBE_IDS:
		var c := _clip(id)
		var cache := {}
		gch.pose.reset_all_bones()
		AnimValidator.geometry(gch, cache)
		gp.play(c)
		var inv := 0
		var degn := 0
		var stress_inv := 0
		var min_r := 1e9
		var worst_t := 0.0
		var ts := AnimValidator.sample_times(c, 2)
		for t: float in ts:
			gp.seek(t)
			var g := AnimValidator.geometry(gch, cache)
			var cls := String(rig.classify_pose(c.evaluate(t)["rotation"])["class"])
			if cls == "PRODUCTION":
				inv += int(g["inverted"])
				degn += int(g["degenerate"])
			else:
				stress_inv += int(g["inverted"])
			if float(g["min_area_ratio"]) < min_r:
				min_r = float(g["min_area_ratio"])
				worst_t = t
		geo[id] = {"samples": ts.size(), "production_inverted": inv, "production_degenerate": degn, "stress_inverted": stress_inv, "min_area_ratio": min_r, "worst_time": worst_t}
		geo_ok = geo_ok and inv == 0 and degn == 0
	_rec("E43", "production deformation: every probe sample (frames + key boundaries + subframes) on the accepted Godot skinning - 0 inverted / 0 degenerate triangles",
		geo_ok, geo)
	extra["geometry"] = geo
	# continuous validator: a defect that exists only BETWEEN authoring frames is caught (kick: ground contact checked at subframes)
	var ck := _clip("kick_probe")
	var frames_only := AnimValidator.sample_times(ck, 0)
	var with_sub := AnimValidator.sample_times(ck, 2)
	var gprof: Dictionary = rig.profile["ground"]
	var rest_j := rig.joint_positions({}, {})
	var pen_of := func(times: PackedFloat64Array) -> Dictionary:
		var worst := {"penetration_px": 0.0, "time_seconds": -1.0, "bone": ""}
		for side: String in (gprof["contact_points"] as Dictionary).keys():
			var bones: Array = gprof["contact_points"][side]
			var rl := -1e9
			for bb: String in bones:
				rl = maxf(rl, maxf((rest_j[bb]["start"] as Vector2).y, (rest_j[bb]["end"] as Vector2).y))
			for tt: float in times:
				var ev := ck.evaluate(tt)
				var jp := rig.joint_positions(ev["rotation"], ev["position"])
				for bb: String in bones:
					for w: String in ["start", "end"]:
						var pen := (jp[bb][w] as Vector2).y - rl
						if pen > float(worst["penetration_px"]):
							worst = {"penetration_px": pen, "time_seconds": tt, "bone": "%s.%s" % [bb, w]}
		return worst
	var w_frames: Dictionary = pen_of.call(frames_only)
	var w_sub: Dictionary = pen_of.call(with_sub)
	var tol := float(gprof["penetration_tolerance_px"])
	var between: bool = float(w_frames["penetration_px"]) <= tol and float(w_sub["penetration_px"]) > tol and \
		absf(float(w_sub["time_seconds"]) * float(ck.fps) - roundf(float(w_sub["time_seconds"]) * float(ck.fps))) > 1e-3
	_rec("E44", "continuous motion validation: kick ground contact is within tolerance on all %d authoring-frame samples (max %.2f px) but the subframe sampling (%d samples) finds %.2f px at t=%.4f s (%s) BETWEEN frames" %
		[frames_only.size(), w_frames["penetration_px"], with_sub.size(), w_sub["penetration_px"], w_sub["time_seconds"], w_sub["bone"]],
		between, {"frames_only": w_frames, "with_subframes": w_sub, "tolerance_px": tol})
	# E45 blending: runtime crossfade vs baked reference clip
	var idle := _clip("idle_probe")
	var runc := _clip("run_cycle_probe")
	var kick := _clip("kick_probe")
	var refc := _clip("blend_transition_probe")
	var pb := _player(ch)
	pb.play(idle)
	var maxb := 0.0
	var snap_ok := true
	var lim_ok45 := true
	var t := 0.0
	var dt := 1.0 / 30.0
	var started_run := false
	var started_kick := false
	for i in 108:
		if not started_run and t >= 0.6 - 1e-9:
			var before_pose := pb.current_pose()
			pb.play(runc, true, 0.3)
			var after_pose := pb.current_pose()
			for bb: Variant in (before_pose["rotation"] as Dictionary).keys() + (after_pose["rotation"] as Dictionary).keys():
				snap_ok = snap_ok and absf(float((before_pose["rotation"] as Dictionary).get(bb, 0.0)) - float((after_pose["rotation"] as Dictionary).get(bb, 0.0))) < 1e-9
			started_run = true
		if not started_kick and t >= 2.2 - 1e-9:
			pb.play(kick, true, 0.3)
			started_kick = true
		var cur := pb.current_pose()
		var refp := refc.evaluate(t)
		for b: Variant in (refp["rotation"] as Dictionary).keys():
			maxb = maxf(maxb, absf(float(refp["rotation"][b]) - float((cur["rotation"] as Dictionary).get(b, 0.0))))
		if String(rig.classify_pose(cur["rotation"])["class"]) == "INVALID":
			lim_ok45 = false
		pb.advance(dt)
		t += dt
	var node_ok := ch.position == Vector2(321, 654)
	_rec("E45", "animation blending: runtime crossfade idle -> run -> kick (0.3 s) matches the baked reference clip at 108 frames (max %.4f deg), no snap at transition start, no INVALID intermediate pose, origin unchanged" % maxb,
		maxb < 0.01 and snap_ok and lim_ok45 and node_ok, {"max_deg": maxb, "no_snap": snap_ok})
	# E46 22 instances
	AnimClipLibrary.clear()
	var lib_loads0 := AnimClipLibrary.loads
	var players: Array = []
	var shared := []
	for i in 22:
		var c := _char()
		c.position = Vector2(60 + (i % 11) * 110, 300 + int(i / 11.0) * 300)
		var pl := _player(c)
		var clip_id := "run_cycle_probe" if i % 3 != 2 else "kick_probe"
		var cl := AnimClipLibrary.get_clip(PROBES + clip_id + ".json", rig)
		shared.append(cl)
		pl.speed = 0.5 + 0.1 * float(i % 5)
		pl.play(cl)
		pl.seek(fposmod(0.037 * float(i), cl.duration))
		players.append(pl)
	for f in 30:
		for pl: AnimPlayer in players:
			pl.advance(1.0 / 60.0)
	var snapshot := func() -> Array:
		return players.map(func(pl: AnimPlayer) -> String: return "%s|%.6f|%s" % [pl.state_name(), pl.time, JSON.stringify(pl.character.get_bone("thigh_near").transform)])
	var s0: Array = snapshot.call()
	(players[3] as AnimPlayer).pause()
	(players[7] as AnimPlayer).seek(0.11)
	(players[10] as AnimPlayer).speed = 3.0
	var s1: Array = snapshot.call()
	var others_same := true
	for i in 22:
		if i in [3, 7, 10]:
			continue
		others_same = others_same and s0[i] == s1[i]
	var same_objects := shared.filter(func(c: AnimClip) -> bool: return c == shared[0]).size() + shared.filter(func(c: AnimClip) -> bool: return c == shared[2]).size() == 22
	_rec("E46", "22 instances: shared immutable clips (%d file parses for 22 players), pause / seek / speed on one player leave the other 21 unchanged" % (AnimClipLibrary.loads - lib_loads0),
		others_same and same_objects and AnimClipLibrary.loads - lib_loads0 == 2, {"parses": AnimClipLibrary.loads - lib_loads0})
	_rec("E47", "CharacterDepthSorter regression with animation (order + z bands from the ground position only, root bounce ignored) - see E33; pixel-level overlap test runs in the regression suite",
		stable, {"order": sorter.last_order})
	p33.play(rest_c)
	var rest_bit := true
	for b: String in rig.bones:
		var e := ch.get_registry().get_entry(b)
		rest_bit = rest_bit and e.bone.transform.is_equal_approx(e.rest_local)
	_rec("E48", "accepted base rig: rest_probe through the runtime player leaves every Bone2D at its accepted rest transform (pixel-exact render comparison: render suite)", rest_bit)
	# ============================================================ runtime memory (section 44)
	await process_frame
	var mem := {}
	var o0 := Performance.get_monitor(Performance.OBJECT_COUNT)
	var n0 := Performance.get_monitor(Performance.OBJECT_NODE_COUNT)
	for k in 100:
		AnimClipLibrary.clear()
		AnimClipLibrary.get_clip(PROBES + "run_cycle_probe.json", rig)
	mem["clip_reload_100x_objects_delta"] = Performance.get_monitor(Performance.OBJECT_COUNT) - o0
	var pm := players[0] as AnimPlayer
	var ids := ["idle_probe", "run_cycle_probe", "kick_probe", "event_marker_probe"]
	for k in 400:
		pm.play(AnimClipLibrary.get_clip(PROBES + String(ids[k % 4]) + ".json", rig), true, 0.1 if k % 2 == 0 else 0.0)
		pm.advance(1.0 / 60.0)
	pm.play(AnimClipLibrary.get_clip(PROBES + "rest_probe.json", rig))
	var stale := false
	for b: String in rig.bones:
		var e := pm.character.get_registry().get_entry(b)
		stale = stale or not e.bone.transform.is_equal_approx(e.rest_local)
	mem["400_animation_changes_then_rest_stale_bones"] = stale
	var spawn := Node2D.new()
	root.add_child(spawn)
	await process_frame
	var o1 := Performance.get_monitor(Performance.OBJECT_COUNT)
	var n1 := Performance.get_monitor(Performance.OBJECT_NODE_COUNT)
	for cycle in 10:
		var batch := []
		for i in 22:
			var c: MeshCharacter = (load(SCENE) as PackedScene).instantiate()
			spawn.add_child(c)
			var pl := AnimPlayer.new()
			pl.auto_process = false
			c.add_child(pl)
			pl.setup(c, rig)
			pl.play(AnimClipLibrary.get_clip(PROBES + "run_cycle_probe.json", rig))
			pl.advance(0.1)
			batch.append(c)
		for c: Node in batch:
			c.free()
	await process_frame
	await process_frame
	mem["spawn_despawn_220_objects_delta"] = Performance.get_monitor(Performance.OBJECT_COUNT) - o1
	mem["spawn_despawn_220_nodes_delta"] = Performance.get_monitor(Performance.OBJECT_NODE_COUNT) - n1
	mem["shared_clip_cache_entries"] = AnimClipLibrary.cached_count()
	mem["static_memory_mb"] = Performance.get_monitor(Performance.MEMORY_STATIC) / 1048576.0
	var mem_ok := int(mem["spawn_despawn_220_nodes_delta"]) == 0 and int(mem["spawn_despawn_220_objects_delta"]) <= 0 and not stale \
		and int(mem["clip_reload_100x_objects_delta"]) <= 2
	_rec("M01", "runtime memory: 100 clip reloads, 400 animation changes (no stale bone state), 10 x spawn/despawn of 22 animated characters (object / node counts return)",
		mem_ok, mem)
	# ============================================================ report
	var counts_s := {}
	for r: Dictionary in results:
		counts_s[r["status"]] = int(counts_s.get(r["status"], 0)) + 1
	var doc := {"suite": "Module 07 animation tests (Godot runtime)", "godot": Engine.get_version_info()["string"], "seconds": (Time.get_ticks_msec() - t_all) / 1000.0,
		"tests": results, "counts": counts_s, "fail_count": int(counts_s.get("FAIL", 0)), "extra": extra}
	var od := ProjectSettings.globalize_path(out) if out.begins_with("res://") else out
	DirAccess.make_dir_recursive_absolute(od)
	var f := FileAccess.open(od.path_join("godot_animation_tests.json"), FileAccess.WRITE)
	f.store_string(JSON.stringify(doc, " ", false, true))
	f.close()
	print("counts ", counts_s)
	quit(1 if int(counts_s.get("FAIL", 0)) > 0 else 0)
