extends SceneTree
## Module 08.3 runtime tests of the Golden transition bridges (spec s28, s29, s51, s57, s59, s71):
##   sequence     Idle -> Walk -> Run -> Sprint -> Run -> Short Pass -> Run -> Normal Shot -> Idle on ONE character, never reset between
##                transitions: per-tick max point step, root drift of the character node, accumulated visual root offset, events
##   interrupts   bridge interrupted by another request (actual pose kept), interrupt before / after ball contact, restart action,
##                replace destination, pause / resume inside a bridge, fast-forward (recovery) after the contact
##   events       per case: gameplay-equivalent events counted per play serial, ball_contact owner, contact time on the request timeline
##   ball         at the ball_contact event: bridge finished (w = 1) and the pose equals the canonical destination pose at its contact time
##   multi        22 characters with independent sources / phases / speeds / requests, compared bone by bone with the same schedule played
##                alone (independence), logical position (node position) unchanged
##   determinism  the same bridged transition played twice -> identical bone transforms
##   godot -s res://tests/animation/run_transition_runtime_083.gd -- --out=res://tests/animation/results/m083/transition_runtime.json

const SCENE := "res://scenes/characters/MeshBaseCharacterWeighted_v3.tscn"
const POINTS := ["foot_near", "foot_far", "pelvis", "head", "hand_near", "hand_far"]
var out_path := "res://tests/animation/results/m083/transition_runtime.json"
var lib: FootballAnimLibrary
var rig: AnimRig
var host: Node2D
var _bc := {}


func _initialize() -> void:
	for a: String in OS.get_cmdline_user_args():
		if a.begins_with("--out="):
			out_path = a.substr(6)
	_run.call_deferred()


func _char(x := 0.0) -> MeshCharacter:
	var c: MeshCharacter = (load(SCENE) as PackedScene).instantiate()
	host.add_child(c)
	if c.pose == null:
		c.build_character()
	c.position = Vector2(x, 0)
	return c


func _player(c: MeshCharacter) -> AnimPlayer:
	var p := AnimPlayer.new()
	p.auto_process = false
	host.add_child(p)
	p.setup(c, rig)
	p.record_events = true
	return p


func _pts(c: MeshCharacter) -> Dictionary:
	if not _bc.has(c):
		var m := {}
		for n: String in POINTS:
			m[n] = c.find_child(n, true, false) as Node2D
		_bc[c] = m
	var o := {}
	for n: String in POINTS:
		o[n] = (_bc[c][n] as Node2D).global_position - c.global_position
	return o


func _bones(c: MeshCharacter) -> Dictionary:
	var o := {}
	for b: String in rig.bones:
		var n := c.find_child(b, true, false) as Node2D
		if n != null:
			o[b] = n.global_position - c.global_position
	return o


func _maxdiff(a: Dictionary, b: Dictionary) -> float:
	var m := 0.0
	for k: Variant in a.keys():
		m = maxf(m, (a[k] as Vector2).distance_to(b[k]))
	return m


func _pen(c: MeshCharacter) -> float:
	var s := FootContacts.get_default().sample(c)
	return maxf(float(s["near"]["penetration_px"]), float(s["far"]["penetration_px"]))


## advance one player + character for `secs` at `dt`; returns per-tick worst step / penetration and collects events
func _play_for(p: AnimPlayer, c: MeshCharacter, secs: float, dt: float, acc: Dictionary) -> void:
	var n := int(ceil(secs / dt - 1e-9))
	for k in n:
		var prev: Dictionary = acc.get("prev", {})
		p.advance(dt)
		acc["t"] = float(acc.get("t", 0.0)) + dt
		var q := _pts(c)
		if not prev.is_empty():
			var st := 0.0
			for nm: String in POINTS:
				st = maxf(st, (q[nm] as Vector2).distance_to(prev[nm]))
			acc["max_step_px"] = maxf(float(acc.get("max_step_px", 0.0)), st)
			if p.is_bridging():
				acc["max_step_bridge_px"] = maxf(float(acc.get("max_step_bridge_px", 0.0)), st)
		acc["prev"] = q
		acc["max_pen"] = maxf(float(acc.get("max_pen", 0.0)), _pen(c))
		acc["max_root_offset_px"] = maxf(float(acc.get("max_root_offset_px", 0.0)), absf(p.ground_dy))
		acc["node_drift_px"] = maxf(float(acc.get("node_drift_px", 0.0)), c.position.distance_to(acc.get("node0", c.position)))


func _gp_counter(p: AnimPlayer, store: Dictionary, clock: Dictionary) -> Callable:
	var cb := func(id: String, _pl: Dictionary, serial: int) -> void:
		var k := "%s#%d" % [id, serial]
		store[k] = int(store.get(k, 0)) + 1
		if id == "ball_contact":
			if not store.has("_ball"):
				store["_ball"] = []
			(store["_ball"] as Array).append({"t": clock.get("t", 0.0), "clip": p.clip.animation_id, "clip_time": p.time, "bridging": p.is_bridging(),
				"from": p.from_clip.animation_id if p.from_clip != null else ""})
	p.gameplay_event.connect(cb)
	return cb


func _run() -> void:
	rig = AnimRig.get_default()
	lib = FootballAnimLibrary.get_default()
	host = Node2D.new()
	root.add_child(host)
	var res := {"library": String(lib.registry.get("library", "")), "bridges": lib.bridges.keys()}
	# ------------------------------------------------------------------ sequence
	var c := _char()
	var p := _player(c)
	var ev := {}
	var acc := {"node0": c.position}
	var cb := _gp_counter(p, ev, acc)
	var seq := [["idle", 1.0], ["walk", 1.6], ["run", 1.4], ["sprint", 1.2], ["run", 1.0], ["short_pass", 0.0], ["run", 1.1], ["normal_shot", 0.0], ["idle", 1.5]]
	var dt := 1.0 / 60.0
	var steps := []
	p.play(lib.clip("idle"))
	_play_for(p, c, 1.0, dt, acc)
	for i in range(1, seq.size()):
		var nid := String(seq[i][0])
		var nc := lib.clip(nid)
		var before := acc.duplicate()
		var t_req := float(acc["t"])
		var info := lib.transition(p, nc)
		var hold := float(seq[i][1])
		if nc.looping:
			_play_for(p, c, hold, dt, acc)
		else:
			var guard := 0
			while p.state == AnimPlayer.State.PLAYING and (p.clip != nc or p.state != AnimPlayer.State.FINISHED) and guard < 600:
				_play_for(p, c, dt, dt, acc)
				guard += 1
				if p.clip == nc and p.time >= nc.duration - 1e-6:
					break
		steps.append({"request": nid, "request_t": snappedf(t_req, 0.0001), "method": String(info.get("id", "")), "entry": info.get("entry", {}),
			"bridging_after_hold": p.is_bridging()})
	p.gameplay_event.disconnect(cb)
	var balls: Array = ev.get("_ball", [])
	var dup := 0
	for k: Variant in ev.keys():
		if String(k) != "_ball":
			dup += maxi(0, int(ev[k]) - 1)
	res["sequence"] = {"steps": steps, "max_step_px": acc.get("max_step_px", 0.0), "max_step_bridge_px": acc.get("max_step_bridge_px", 0.0),
		"max_penetration_px": acc.get("max_pen", 0.0), "max_visual_root_offset_px": acc.get("max_root_offset_px", 0.0),
		"node_drift_px": acc.get("node_drift_px", 0.0), "ball_contacts": balls, "duplicate_gameplay_events": dup,
		"final_clip": p.clip.animation_id, "final_bridging": p.is_bridging(), "final_ground_dy": p.ground_dy, "bridge_log": p.bridge_log}
	res["sequence"]["status"] = "PASS" if balls.size() == 2 and dup == 0 and float(acc.get("node_drift_px", 0.0)) == 0.0 and not p.is_bridging() \
		and float(acc.get("max_pen", 0.0)) <= 2.0 and absf(p.ground_dy) < 1e-6 else "FAIL"
	# ------------------------------------------------------------------ interrupts
	var ints := {}
	var cases := [
		["bridge_interrupted_by_run", "run", 0.3, "normal_shot", 0.10, "run"],
		["replace_destination", "run", 0.1, "short_pass", 0.05, "normal_shot"],
		["interrupt_before_contact", "idle", 0.5, "normal_shot", 0.25, "run"],
		["interrupt_after_contact", "idle", 0.5, "normal_shot", 0.45, "idle"],
		["restart_action", "idle", 0.5, "short_pass", 0.30, "short_pass"],
		["walk_bridge_to_sprint", "walk", 0.4, "run", 0.10, "sprint"]]
	for cs: Array in cases:
		var ci := _char()
		var pi := _player(ci)
		var evi := {}
		var ai := {"node0": ci.position}
		var cbi := _gp_counter(pi, evi, ai)
		pi.play(lib.clip(String(cs[1])))
		_play_for(pi, ci, float(cs[2]), dt, ai)
		lib.transition(pi, lib.clip(String(cs[3])))
		_play_for(pi, ci, float(cs[4]), dt, ai)
		var pose_before := _pts(ci)
		var was_bridging := pi.is_bridging()
		var r2 := lib.transition(pi, lib.clip(String(cs[5])))
		pi.advance(0.0)
		var jump0 := _maxdiff(pose_before, _pts(ci))
		ai.erase("prev")
		ai["prev"] = pose_before
		_play_for(pi, ci, 1.2, dt, ai)
		pi.gameplay_event.disconnect(cbi)
		var nb := 0
		var dupi := 0
		for k: Variant in evi.keys():
			if String(k) == "_ball":
				continue
			dupi += maxi(0, int(evi[k]) - 1)
			if String(k).begins_with("ball_contact"):
				nb += int(evi[k])
		ints[String(cs[0])] = {"source": cs[1], "first": cs[3], "interrupt_after_s": cs[4], "second": cs[5], "was_bridging": was_bridging,
			"second_method": String(r2.get("id", "")), "pose_jump_at_interrupt_px": jump0, "max_step_after_px": ai.get("max_step_px", 0.0),
			"max_penetration_px": ai.get("max_pen", 0.0), "ball_contact_events": nb, "duplicate_events": dupi, "balls": evi.get("_ball", []),
			"final_clip": pi.clip.animation_id, "final_bridging": pi.is_bridging(), "stale_root_offset_px": absf(pi.ground_dy)}
	# pause / resume inside a bridge
	var cp := _char()
	var pp := _player(cp)
	pp.play(lib.clip("run"))
	_play_for(pp, cp, 0.4, dt, {})
	lib.transition(pp, lib.clip("idle"))
	_play_for(pp, cp, 0.1, dt, {})
	var bp := _bones(cp)
	pp.pause()
	pp.advance(0.5)
	var paused_same := _maxdiff(bp, _bones(cp)) < 1e-4
	pp.resume()
	var a3 := {"prev": _pts(cp)}
	_play_for(pp, cp, 1.6, dt, a3)
	ints["pause_resume_in_bridge"] = {"pose_frozen_while_paused": paused_same, "max_step_after_resume_px": a3.get("max_step_px", 0.0), "final_bridging": pp.is_bridging()}
	# fast-forward after contact
	var cf := _char()
	var pf := _player(cf)
	var evf := {}
	var af := {"node0": cf.position}
	var cbf := _gp_counter(pf, evf, af)
	pf.play(lib.clip("run"))
	_play_for(pf, cf, 0.3, dt, af)
	lib.transition(pf, lib.clip("short_pass"))
	var guard2 := 0
	while not evf.has("_ball") and guard2 < 200:
		_play_for(pf, cf, dt, dt, af)
		guard2 += 1
	var ff := pf.fast_forward_to("recovery")
	_play_for(pf, cf, 0.5, dt, af)
	pf.gameplay_event.disconnect(cbf)
	ints["fast_forward_after_contact"] = {"fast_forward_ok": ff, "ball_contacts": (evf.get("_ball", []) as Array).size(), "final_state": pf.state_name()}
	res["interrupts"] = ints
	# ------------------------------------------------------------------ ball contact after transition (pose at the event)
	var bres := {}
	for pair: Array in [["idle", "short_pass"], ["run", "short_pass"], ["idle", "normal_shot"], ["run", "normal_shot"]]:
		var worst := 0.0
		var times := []
		var bridging_at := false
		var n_ok := 0
		for ph: float in [0.05, 0.2, 0.37, 0.52, 0.71, 0.88]:
			var cb2 := _char()
			var pb2 := _player(cb2)
			var src := lib.clip(String(pair[0]))
			var dst := lib.clip(String(pair[1]))
			pb2.play(src)
			pb2.seek(src.duration * ph)
			var t_req := 0.0
			var hit := {}
			var clock := {"t": 0.0}
			var cb3 := func(id: String, _pl: Dictionary, _s: int) -> void:
				if id == "ball_contact" and hit.is_empty():
					hit["t"] = clock["t"]
					hit["clip_time"] = pb2.time
					hit["bridging"] = pb2.is_bridging()
					hit["w1"] = pb2.from_clip == null
			pb2.gameplay_event.connect(cb3)
			lib.transition(pb2, dst)
			var k := 0
			while hit.is_empty() and k < 480:
				pb2.advance(1.0 / 240.0)
				clock["t"] = float(k + 1) / 240.0
				k += 1
			pb2.gameplay_event.disconnect(cb3)
			if hit.is_empty():
				continue
			n_ok += 1
			# pose at the event vs canonical destination pose at the contact time
			var bt := float((dst.data.get("metadata", {}) as Dictionary).get("ball_contact", {}).get("time_seconds", 0.0))
			var now := _bones(cb2)
			var ref_c := _char()
			var ref_p := _player(ref_c)
			ref_p.play(dst)
			ref_p.seek(pb2.time)
			var d := _maxdiff(now, _bones(ref_c))
			worst = maxf(worst, d)
			bridging_at = bridging_at or bool(hit["bridging"])
			times.append({"phase": ph, "request_to_contact_s": snappedf(float(hit["t"]), 0.0001), "clip_time_at_event": snappedf(float(hit["clip_time"]), 0.0001),
				"canonical_contact_time": bt, "pose_diff_vs_canonical_px": d})
			ref_c.queue_free()
			ref_p.queue_free()
		bres["%s->%s" % pair] = {"cases": n_ok, "bridge_active_at_contact": bridging_at, "max_pose_diff_px": worst, "timeline": times,
			"status": "PASS" if n_ok == 6 and not bridging_at and worst <= 0.05 else "FAIL"}
	res["ball_contact_after_transition"] = bres
	# ------------------------------------------------------------------ 22 characters independence + logical position
	var N := 22
	var chars := []
	var pls := []
	var ids := ["idle", "walk", "run", "sprint", "short_pass", "normal_shot"]
	var rnd := RandomNumberGenerator.new()
	rnd.seed = 8303
	var sched := []
	for i in N:
		var ch := _char(float(i) * 400.0)
		var pl := _player(ch)
		chars.append(ch)
		pls.append(pl)
		var s0: String = ids[rnd.randi_range(0, 3)]
		var s1: String = ids[rnd.randi_range(0, 5)]
		var s2: String = ids[rnd.randi_range(0, 3)]
		sched.append({"a": s0, "b": s1, "c": s2, "t0": rnd.randf_range(0.0, 0.6), "t1": rnd.randf_range(0.2, 0.9), "t2": rnd.randf_range(0.1, 0.5),
			"speed": [0.8, 1.0, 1.25][rnd.randi_range(0, 2)]})
	for i in N:
		var sd: Dictionary = sched[i]
		var pl: AnimPlayer = pls[i]
		pl.speed = float(sd["speed"])
		pl.play(lib.clip(String(sd["a"])))
		pl.seek(float(sd["t0"]) * lib.clip(String(sd["a"])).duration)
	var tt := 0.0
	var fired := []
	for i in N:
		fired.append([false, false])
	for k in 150:
		tt += 1.0 / 60.0
		for i in N:
			var sd: Dictionary = sched[i]
			if not fired[i][0] and tt >= float(sd["t1"]):
				fired[i][0] = true
				lib.transition(pls[i], lib.clip(String(sd["b"])))
			if not fired[i][1] and tt >= float(sd["t1"]) + float(sd["t2"]):
				fired[i][1] = true
				lib.transition(pls[i], lib.clip(String(sd["c"])))
			(pls[i] as AnimPlayer).advance(1.0 / 60.0)
	var indep := 0.0
	var logical := 0.0
	for i in N:
		var sd: Dictionary = sched[i]
		var c1 := _char(0.0)
		var p1 := _player(c1)
		p1.speed = float(sd["speed"])
		p1.play(lib.clip(String(sd["a"])))
		p1.seek(float(sd["t0"]) * lib.clip(String(sd["a"])).duration)
		var t2 := 0.0
		var f2 := [false, false]
		for k in 150:
			t2 += 1.0 / 60.0
			if not f2[0] and t2 >= float(sd["t1"]):
				f2[0] = true
				lib.transition(p1, lib.clip(String(sd["b"])))
			if not f2[1] and t2 >= float(sd["t1"]) + float(sd["t2"]):
				f2[1] = true
				lib.transition(p1, lib.clip(String(sd["c"])))
			p1.advance(1.0 / 60.0)
		indep = maxf(indep, _maxdiff(_bones(chars[i]), _bones(c1)))
		logical = maxf(logical, (chars[i] as MeshCharacter).position.distance_to(Vector2(float(i) * 400.0, 0.0)))
		c1.queue_free()
		p1.queue_free()
	res["multi_22"] = {"characters": N, "seed": 8303, "max_bone_diff_vs_solo_px": indep, "logical_position_change_px": logical,
		"schedules": sched, "status": "PASS" if indep <= 1e-3 and logical == 0.0 else "FAIL"}
	# ------------------------------------------------------------------ variable delta time: same request, same total time -> same pose
	var vdt := {}
	var rv := RandomNumberGenerator.new()
	rv.seed = 8307
	var pairs15 := [["idle", "walk"], ["walk", "idle"], ["walk", "run"], ["run", "walk"], ["run", "sprint"], ["sprint", "run"], ["run", "idle"],
		["idle", "short_pass"], ["run", "short_pass"], ["short_pass", "idle"], ["short_pass", "run"], ["idle", "normal_shot"],
		["run", "normal_shot"], ["normal_shot", "idle"], ["normal_shot", "run"]]
	for pr: Array in pairs15:
		var src := lib.clip(String(pr[0]))
		var t0s := src.duration * rv.randf_range(0.0, 0.95) if src.looping else src.duration * rv.randf_range(0.55, 0.95)
		var total := 0.9
		var out2 := []
		for mode in 2:
			var cv := _char()
			var pv := _player(cv)
			pv.play(src)
			pv.seek(t0s)
			lib.transition(pv, lib.clip(String(pr[1])))
			var tv := 0.0
			var maxstep := 0.0
			var prevq := _pts(cv)
			while tv < total - 1e-9:
				var dtv := 1.0 / 60.0 if mode == 0 else rv.randf_range(1.0 / 240.0, 1.0 / 15.0)
				dtv = minf(dtv, total - tv)
				pv.advance(dtv)
				tv += dtv
				var q := _pts(cv)
				for nm: String in POINTS:
					maxstep = maxf(maxstep, (q[nm] as Vector2).distance_to(prevq[nm]) / dtv)
				prevq = q
			out2.append({"bones": _bones(cv), "max_point_speed_px_s": maxstep})
			cv.queue_free()
			pv.queue_free()
		vdt["%s->%s" % pr] = {"source_time": t0s, "max_bone_diff_fixed_vs_variable_dt_px": _maxdiff(out2[0]["bones"], out2[1]["bones"]),
			"max_point_speed_fixed_px_s": out2[0]["max_point_speed_px_s"], "max_point_speed_variable_px_s": out2[1]["max_point_speed_px_s"]}
	res["variable_dt"] = vdt
	# ------------------------------------------------------------------ determinism
	var dres := []
	for rep in 2:
		var cd := _char()
		var pd := _player(cd)
		pd.play(lib.clip("run"))
		pd.seek(0.23)
		lib.transition(pd, lib.clip("normal_shot"))
		for k in 30:
			pd.advance(1.0 / 60.0)
		dres.append(_bones(cd))
	res["determinism"] = {"max_bone_diff_px": _maxdiff(dres[0], dres[1])}
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(out_path.get_base_dir()))
	var f := FileAccess.open(out_path, FileAccess.WRITE)
	f.store_string(JSON.stringify(res, " "))
	f.close()
	print("[runtime083] sequence ", res["sequence"]["status"], " multi ", res["multi_22"]["status"], " det ", res["determinism"]["max_bone_diff_px"])
	for k: String in bres.keys():
		print("[runtime083] ball ", k, " ", bres[k]["status"], " ", bres[k]["max_pose_diff_px"])
	for k: String in ints.keys():
		print("[runtime083] interrupt ", k, " ", JSON.stringify(ints[k]).substr(0, 300))
	quit(0)
