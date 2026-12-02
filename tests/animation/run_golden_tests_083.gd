extends SceneTree
## Module 08.3 Golden transition test: run_golden_tests_082.gd with the transition driven by FootballAnimLibrary.transition()
## (contact-aware bridge for the 15 required pairs, --no-bridge = the Module 08.2 profiles) - metric V2 formula unchanged.
## Window of a bridged transition = wait + bridge duration + 0.12 s (08.2: blend + 0.12 s); destination-alone reference = the destination
## clip evaluated at the PLAYER's destination clock (identical to 08.2 when that clock runs at 1x; a "hold" bridge freezes it).
## Extra per case: request time, wait, bridge start, action start, ball-contact time (transition-plus-action timeline), latency.
## Original 08.2 header: Module 08.2 Golden transition test (G16-G21 + the other required Golden transitions). Same transition metric V2 as Module 08.1
## (tests/animation/run_football_tests_081.gd, unchanged formula) + Golden additions:
##   excess_step  = step_blend - max(step_source_alone, step_destination_alone) per 1/60 s tick, 4 points (ankles, pelvis, head)
##   root_pop     = |ground_dy(k) - ground_dy(k-1)| (visual root correction step between ticks)
##   planted_drift_excess = excess step of an ankle whose side is declared PLANTED by BOTH clips at that tick (support-foot drift)
##   joint_limit_violations = blended samples outside the production (soft) range; logical position = character node position
##   events: gameplay-equivalent events counted per play serial up to 0.05 s after the destination's ball contact (must be exactly 1)
##   godot -s res://tests/animation/run_golden_tests_082.gd -- --out=res://...json [--football-registry=v2|v3] [--profiles=res://x.json]
## --profiles: {"a->b": {profile entry}} overrides the library profile for that pair (experiments only; the reported run uses none).

const SCENE := "res://scenes/characters/MeshBaseCharacterWeighted_v3.tscn"
const POINTS := ["foot_near", "foot_far", "pelvis", "head"]
const MATRIX := [["idle", "walk"], ["walk", "idle"], ["walk", "run"], ["run", "walk"], ["run", "sprint"], ["sprint", "run"], ["run", "idle"],
	["idle", "short_pass"], ["run", "short_pass"], ["short_pass", "idle"], ["short_pass", "run"], ["idle", "normal_shot"],
	["run", "normal_shot"], ["normal_shot", "idle"], ["normal_shot", "run"]]
var out_path := "res://tests/animation/results/m083/golden_transitions.json"
var use_bridge := true
var phases_arg := []
var speed_arg := 1.0
var trace_phase := 0.37
var only := []
var override := {}
var lib: FootballAnimLibrary
var rig: AnimRig
var _bone_cache := {}


func _initialize() -> void:
	for a: String in OS.get_cmdline_user_args():
		if a.begins_with("--out="):
			out_path = a.substr(6)
		if a.begins_with("--only="):
			only = Array(a.substr(7).split(","))
		if a == "--no-bridge":
			use_bridge = false
		if a.begins_with("--phases="):
			for x: String in a.substr(9).split(","):
				phases_arg.append(float(x))
		if a.begins_with("--speed="):
			speed_arg = float(a.substr(8))
		if a.begins_with("--profiles="):
			var f := FileAccess.open(a.substr(11), FileAccess.READ)
			override = JSON.parse_string(f.get_as_text())
	_run.call_deferred()


func _char(parent: Node) -> MeshCharacter:
	var c: MeshCharacter = (load(SCENE) as PackedScene).instantiate()
	parent.add_child(c)
	if c.pose == null:
		c.build_character()
	return c


func _player(parent: Node, c: MeshCharacter) -> AnimPlayer:
	var p := AnimPlayer.new()
	p.auto_process = false
	parent.add_child(p)
	p.setup(c, rig)
	return p


func _pts(c: MeshCharacter) -> Dictionary:
	if not _bone_cache.has(c):
		var m := {}
		for n: String in POINTS:
			m[n] = c.find_child(n, true, false) as Node2D
		_bone_cache[c] = m
	var o := {}
	for n: String in POINTS:
		o[n] = (_bone_cache[c][n] as Node2D).global_position
	return o


func _pen(c: MeshCharacter) -> float:
	var s := FootContacts.get_default().sample(c)
	return maxf(float(s["near"]["penetration_px"]), float(s["far"]["penetration_px"]))


func _limit_violations(p: AnimPlayer) -> int:
	var n := 0
	var rot: Dictionary = p.current_pose()["rotation"]
	for b: Variant in rot.keys():
		var sr := rig.soft_range(String(b))
		if sr.size() == 2 and (float(rot[b]) < float(sr[0]) - 1e-3 or float(rot[b]) > float(sr[1]) + 1e-3):
			n += 1
	return n


func _pose_dump(p: AnimPlayer, t: float) -> Dictionary:
	var cp := p.current_pose()
	var rot := {}
	for k: Variant in (cp["rotation"] as Dictionary).keys():
		rot[k] = snappedf(float(cp["rotation"][k]), 0.0001)
	var pos := {}
	for k: Variant in (cp["position"] as Dictionary).keys():
		var v: Vector2 = cp["position"][k]
		pos[k] = [snappedf(v.x, 0.001), snappedf(v.y, 0.001)]
	return {"t": t, "clip": p.clip.animation_id if p.clip != null else "", "rot": rot, "pos": pos, "dy": snappedf(p.ground_dy, 0.001),
		"bridging": p.is_bridging()}


func _run() -> void:
	rig = AnimRig.get_default()
	lib = FootballAnimLibrary.get_default()
	var host := Node2D.new()
	root.add_child(host)
	var ch := _char(host)
	var sa := _char(host)
	var sb := _char(host)
	var pl := _player(host, ch)
	var pa := _player(host, sa)
	var pb := _player(host, sb)
	var phases := [0.05, 0.2, 0.37, 0.52, 0.71, 0.88] if phases_arg.is_empty() else phases_arg
	var geo_cache := {}
	ch.pose.reset_all_bones()
	AnimValidator.geometry(ch, geo_cache)
	pl.record_events = true
	var res := {}
	for row: Array in MATRIX:
		var key := "%s->%s" % row
		if not only.is_empty() and not (key in only):
			continue
		var a := lib.clip(String(row[0]))
		var b := lib.clip(String(row[1]))
		var prof: Dictionary = override.get(key, lib.profile_for(a, b))
		var args := FootballAnimLibrary.profile_args(prof, true)
		var r := {"profile": prof.get("id", "default"), "args": args, "max_pen": 0.0, "max_step_px": 0.0, "max_excess_step_px": 0.0,
			"max_root_pop_px": 0.0, "planted_drift_excess_px": 0.0, "joint_limit_violations": 0, "dup_gameplay_events": 0,
			"ball_contact_events": [], "root_drift_px": 0.0, "dest_start_s": [], "cases": 0, "worst": {}, "by_phase": {}, "trace": [],
			"method": "", "timing": [], "pose_trace": [], "geometry": {"min_area_ratio": 1e9, "inverted": 0, "degenerate": 0, "worst": {}}}
		for ph: float in phases:
			var t_switch: float = a.duration * ph if a.looping else a.duration * (0.55 + 0.45 * ph)
			for p: AnimPlayer in [pl, pa]:
				p.reset_to_rest()
				p.speed = speed_arg
				p.play(a)
				p.seek(t_switch)
			var gp := {}
			var ev_t := {}
			var clock := [0.0]
			var cb := func(id: String, _p: Dictionary, serial: int) -> void:
				var k2 := "%s#%d" % [id, serial]
				gp[k2] = int(gp.get(k2, 0)) + 1
				if not ev_t.has(id):
					ev_t[id] = clock[0]
			pl.gameplay_event.connect(cb)
			var info := {}
			var bl := float(args.get("blend_seconds", 0.15))
			var wait := 0.0
			if use_bridge and not lib.bridge_table(a, b).is_empty():
				info = lib.transition(pl, b)
				wait = float(info["entry"]["wait"])
				var e: Dictionary = lib.bridge_table(a, b)
				var lk := TransitionBridge.lookup(e, t_switch)
				bl = wait + float((lk["entry"] as Dictionary)["ticks"]) / 60.0
				r["method"] = "golden_bridge_v1 (%s)" % String(e.get("bridge_type", ""))
			else:
				pl.play_with_profile(b, args)
				r["method"] = "profile " + String(prof.get("id", "default"))
			r["dest_start_s"].append(snappedf(pl.time, 0.0001))
			pb.reset_to_rest()
			pb.speed = speed_arg
			pb.play_with_profile(b, {"blend_seconds": 0.0, "phase_match": false, "start_time": pl.time})
			var bridged := use_bridge and not info.is_empty()
			if absf(ph - trace_phase) < 1e-6:
				r["pose_trace"].append(_pose_dump(pa, 0.0))
			var prev := {}
			var prev_a := {}
			var prev_b := {}
			var prev_dy := NAN
			var bc := b.data.get("metadata", {}).get("ball_contact", {}) as Dictionary
			var t_end := bl + 0.12
			if not bc.is_empty():
				var lat := float(info["entry"]["latency_s"]) if bridged else float(bc.get("time_seconds", 0.0)) - pl.time
				t_end = maxf(t_end, lat + 0.08)
			var steps := int(ceil(t_end * 60.0 / maxf(speed_arg, 0.01)))
			var pr := {"max_excess": 0.0, "max_pop": 0.0, "max_pen": 0.0}
			var dest_started := not bridged or wait <= 1e-9
			var bridge_start := 0.0 if dest_started else -1.0
			var dest_clock_ref := bridged
			for k in steps:
				clock[0] = float(k + 1) / 60.0
				var was_started := dest_started
				pl.advance(1.0 / 60.0)
				pa.advance(1.0 / 60.0)
				if not dest_started and pl.clip == b:
					dest_started = true
					bridge_start = clock[0]
				if dest_clock_ref:
					if dest_started:
						pb.seek(pl.time)
				else:
					pb.advance(1.0 / 60.0)
				var q := _pts(ch)
				var qa := _pts(sa)
				var qb := _pts(sb)
				if absf(ph - trace_phase) < 1e-6:
					r["pose_trace"].append(_pose_dump(pl, clock[0]))
				var in_blend := k * (1.0 / 60.0) * speed_arg <= bl + 0.12
				if not prev.is_empty() and in_blend:
					for n: String in POINTS:
						var s0 := (q[n] as Vector2).distance_to(prev[n])
						var s1 := (qa[n] as Vector2).distance_to(prev_a[n])
						var s2 := (qb[n] as Vector2).distance_to(prev_b[n]) if was_started else 0.0
						var ex := s0 - maxf(s1, s2)
						r["max_step_px"] = maxf(float(r["max_step_px"]), s0)
						pr["max_excess"] = maxf(float(pr["max_excess"]), ex)
						if ex > float(r["max_excess_step_px"]):
							r["max_excess_step_px"] = ex
							r["worst"] = {"point": n, "phase": ph, "tick": k, "step_blend": s0, "step_source": s1, "step_destination": s2}
						if n.begins_with("foot_"):
							var side := n.substr(5)
							if pl.from_clip != null and FootContacts.declared(pl.clip, side, pl.time) == "PLANTED" \
									and FootContacts.declared(pl.from_clip, side, pl.from_time) == "PLANTED":
								r["planted_drift_excess_px"] = maxf(float(r["planted_drift_excess_px"]), ex)
				if in_blend:
					if not is_nan(prev_dy):
						var pop := absf(pl.ground_dy - prev_dy)
						r["max_root_pop_px"] = maxf(float(r["max_root_pop_px"]), pop)
						pr["max_pop"] = maxf(float(pr["max_pop"]), pop)
					prev_dy = pl.ground_dy
					var gg := AnimValidator.geometry(ch, geo_cache)
					if float(gg["min_area_ratio"]) < float(r["geometry"]["min_area_ratio"]):
						r["geometry"]["min_area_ratio"] = float(gg["min_area_ratio"])
						r["geometry"]["worst"] = {"phase": ph, "tick": k, "triangle": gg["worst_triangle"]}
					r["geometry"]["inverted"] = int(r["geometry"]["inverted"]) + int(gg["inverted"])
					r["geometry"]["degenerate"] = int(r["geometry"]["degenerate"]) + int(gg["degenerate"])
					var pe := _pen(ch)
					r["max_pen"] = maxf(float(r["max_pen"]), pe)
					pr["max_pen"] = maxf(float(pr["max_pen"]), pe)
					r["joint_limit_violations"] = int(r["joint_limit_violations"]) + _limit_violations(pl)
					if ph == 0.37:
						r["trace"].append({"k": k, "w": pl.debug_state()["w"], "ground_dy": snappedf(pl.ground_dy, 0.001),
							"foot_near": [snappedf((q["foot_near"] as Vector2).x, 0.01), snappedf((q["foot_near"] as Vector2).y, 0.01)],
							"foot_far": [snappedf((q["foot_far"] as Vector2).x, 0.01), snappedf((q["foot_far"] as Vector2).y, 0.01)],
							"pelvis": [snappedf((q["pelvis"] as Vector2).x, 0.01), snappedf((q["pelvis"] as Vector2).y, 0.01)]})
				prev = q
				prev_a = qa
				prev_b = qb
			pl.gameplay_event.disconnect(cb)
			if bridged or not bc.is_empty():
				r["timing"].append({"phase": ph, "request_s": 0.0, "wait_s": snappedf(wait, 0.0001), "bridge_start_s": snappedf(bridge_start, 0.0001),
					"destination_start_time": snappedf(float(info["entry"]["start_time"]) if bridged else float(r["dest_start_s"][-1]), 0.0001),
					"mode": String(info["entry"]["mode"]) if bridged else "crossfade", "bridge_seconds": snappedf(bl - wait, 0.0001),
					"ball_contact_s": snappedf(float(ev_t.get("ball_contact", -1.0)), 0.0001),
					"planned_latency_s": float(info["entry"]["latency_s"]) if bridged else null})
			var nbc := 0
			for k2: Variant in gp.keys():
				r["dup_gameplay_events"] = int(r["dup_gameplay_events"]) + maxi(0, int(gp[k2]) - 1)
				if String(k2).begins_with("ball_contact"):
					nbc += int(gp[k2])
			if not bc.is_empty():
				r["ball_contact_events"].append(nbc)
			r["root_drift_px"] = maxf(float(r["root_drift_px"]), ch.position.length())
			r["by_phase"][str(ph)] = pr
			r["cases"] = int(r["cases"]) + 1
		res[key] = r
		print("[golden] %s excess %.2f pop %.2f pen %.2f planted %.2f lim %d" % [key, r["max_excess_step_px"], r["max_root_pop_px"], r["max_pen"],
			r["planted_drift_excess_px"], r["joint_limit_violations"]])
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(out_path.get_base_dir()))
	var f := FileAccess.open(out_path, FileAccess.WRITE)
	f.store_string(JSON.stringify({"registry": String(lib.registry.get("library", "")), "transitions": res,
		"metric": "transition metric V2 (Module 08.1, unchanged) + planted drift / joint limits / ball-contact events (Module 08.2) + bridge timing (Module 08.3)",
		"bridge": use_bridge, "speed": speed_arg}, " "))
	f.close()
	quit(0)
