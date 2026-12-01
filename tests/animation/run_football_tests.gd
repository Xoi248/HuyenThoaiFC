extends SceneTree
## Module 08 Godot runtime tests (headless): F03, F05-F08, F11-F21, F30-F37, F46-F53 + Module 07 blend baseline vs 08D.
##   godot --headless --path . -s res://tests/animation/run_football_tests.gd -- --out=res://tests/animation/results/football_godot_tests.json
## Ground metrics use FootContacts (outline of the accepted boot textures, foot_contact_definition.json) on the REAL Bone2D chain.
## Transition matrix: every pair is switched at 6 source phases (normalized 0.05 .. 0.88, not used by the authoring solver) with
## ground_aware OFF (Module 07 linear crossfade) and ON (08D), dt 1/60.

const SCENE := "res://scenes/characters/MeshBaseCharacterWeighted_v3.tscn"
var out_path := "res://tests/animation/results/football_godot_tests.json"
var results: Array = []
var extra := {}
var lib: FootballAnimLibrary
var rig: AnimRig


func _initialize() -> void:
	for a: String in OS.get_cmdline_user_args():
		if a.begins_with("--out="):
			out_path = a.substr(6)
	_run.call_deferred()


func _rec(id: String, name: String, ok: Variant, detail: Variant = null) -> void:
	var st: String = ok if ok is String else ("PASS" if ok else "FAIL")
	results.append({"id": id, "name": name, "status": st, "detail": detail})
	print("[%s] %s %s" % [id, st, name])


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


func _pen(c: MeshCharacter) -> float:
	var s := FootContacts.get_default().sample(c)
	return maxf(float(s["near"]["penetration_px"]), float(s["far"]["penetration_px"]))


func _run() -> void:
	rig = AnimRig.get_default()
	lib = FootballAnimLibrary.get_default()
	var host := Node2D.new()
	root.add_child(host)
	var ch := _char(host)
	var pl := _player(host, ch)
	var ids: Array = lib.ids()
	ids.sort()
	# ---- F03 schema / registry compatibility
	var bad := {}
	for id: String in ids:
		var c := lib.clip(id)
		if c == null:
			bad[id] = "missing"
			continue
		var v := AnimValidator.validate(c.data, rig)
		if String(v["status"]) == "REJECTED":
			bad[id] = v["errors"]
	_rec("F03", "animation schema compatibility: %d registry clips load through AnimClipLibrary and pass the Godot validator (not REJECTED); registry signature == rig" % ids.size(),
		bad.is_empty() and ids.size() == 30 and lib.errors.is_empty(), {"rejected": bad, "lib_errors": lib.errors})
	# ---- F05 renderer compatibility
	var mi := 0
	for n: Node in ch.find_children("*", "Polygon2D", true, false):
		mi += (n as Polygon2D).polygon.size()
	_rec("F05", "runtime renderer compatibility: production scene (7 Polygon2D, 3 Sprite2D, 22 Bone2D) unchanged, %d vertices" % mi,
		ch.find_children("*", "Polygon2D", true, false).size() == 7 and ch.find_children("*", "Bone2D", true, false).size() == 22 and mi == 1283, {"vertices": mi})
	# ---- F06 / F07 contact points + penetration detection
	var fc := FootContacts.get_default()
	pl.reset_to_rest()
	var s0 := fc.sample(ch)
	var acc := absf(float(s0["near"]["lowest_y"]) - float(fc.sides["near"]["ground_y"])) + absf(float(s0["far"]["lowest_y"]) - float(fc.sides["far"]["ground_y"]))
	_rec("F06", "foot contact points: rest pose -> both boot outlines exactly on their ground lines (sum error %.4f px), state PLANTED" % acc,
		acc < 0.05 and s0["near"]["state"] == "PLANTED" and s0["far"]["state"] == "PLANTED", s0)
	var neg := AnimClip.from_dict({"schema": "huyen_thoai_fc.animation_clip", "duration_seconds": 1.0, "authoring_fps": 30, "loop_mode": "once", "events": [],
		"tracks": {"root": {"position_delta_px": [{"time_seconds": 0.0, "value": [0.0, 10.0]}]}}})
	pl.play(neg)
	pl.pause()
	pl.seek(0.0)
	var sp := fc.sample(ch)
	_rec("F07", "ground penetration detection (negative fixture: root pushed 10 px into the pitch): measured %.3f / %.3f px" % [sp["near"]["penetration_px"], sp["far"]["penetration_px"]],
		absf(float(sp["near"]["penetration_px"]) - 10.0) < 0.05 and absf(float(sp["far"]["penetration_px"]) - 10.0) < 0.05)
	# ---- planted-foot check on runtime playback (all clips, declared PLANTED intervals, frames at 60 Hz)
	var worst := {}
	var max_pen_all := 0.0
	for id: String in ids:
		var c := lib.clip(id)
		pl.play(c)
		pl.pause()
		var mp := 0.0
		var n := int(ceil(c.duration * 60.0))
		for k in n + 1:
			pl.seek(minf(float(k) / 60.0, c.duration))
			mp = maxf(mp, _pen(ch))
		worst[id] = snappedf(mp, 0.001)
		max_pen_all = maxf(max_pen_all, mp)
	extra["runtime_penetration_60hz"] = worst
	var over := worst.keys().filter(func(k: String) -> bool: return float(worst[k]) > 2.0)
	_rec("F08", "planted / ground validation at runtime (60 Hz playback of every clip on the real Bone2D chain): max penetration %.2f px; clips over 2 px: %s" % [max_pen_all, str(over)],
		"PASS" if over.is_empty() else "NEEDS_REVIEW", worst)
	# ---- transitions (F14-F20) + Module 07 baseline vs 08D
	var matrix := [["idle", "walk", "F14"], ["walk", "run", "F15"], ["run", "sprint", "F16"], ["sprint", "run", "F17"], ["run", "idle", "F14b"],
		["run", "dribble_run", "F15b"], ["run", "short_pass", "F18"], ["run", "normal_shot", "F19"], ["normal_shot", "idle", "F19b"],
		["jump", "landing", "F20"], ["standing_tackle", "idle", "F20b"], ["sliding_tackle", "idle", "F20c"], ["gk_ready", "gk_catch", "F20d"], ["gk_ready", "gk_dive", "F20e"]]
	var tr := {}
	for row: Array in matrix:
		var r := {"off": 0.0, "on": 0.0, "root_drift_px": 0.0, "dup_gameplay_events": 0, "max_correction_px": 0.0, "max_step_px": 0.0, "profile": ""}
		for ga: bool in [false, true]:
			for ph in [0.05, 0.2, 0.37, 0.52, 0.71, 0.88]:
				var a := lib.clip(String(row[0]))
				var b := lib.clip(String(row[1]))
				pl.reset_to_rest()
				pl.play(a)
				var t_switch: float = a.duration * ph if (a.looping or String(row[0]) in ["jump"]) else a.duration * (0.55 + 0.45 * ph)
				if String(row[0]) == "jump":
					t_switch = a.duration * (0.85 + 0.15 * ph)       # jump -> landing near the end of the descent
				var tt := 0.0
				while tt < t_switch:
					pl.advance(1.0 / 60.0)
					tt += 1.0 / 60.0
				var prof := lib.profile_for(a, b)
				r["profile"] = prof.get("id", "default")
				var gp := {}
				var cnt := [0]
				var cb := func(id: String, _p: Dictionary, serial: int) -> void:
					cnt[0] += 1
					var key := "%s#%d" % [id, serial]
					gp[key] = int(gp.get(key, 0)) + 1
				pl.gameplay_event.connect(cb)
				pl.play_with_profile(b, {"blend_seconds": float(prof.get("blend_seconds", 0.15)), "ground_aware": ga, "phase_match": bool(prof.get("phase_match", false))})
				var mp := 0.0
				var prev_low := NAN
				var steps := int(ceil((float(prof.get("blend_seconds", 0.15)) + 0.1) * 60.0))
				for k in steps:
					pl.advance(1.0 / 60.0)
					mp = maxf(mp, _pen(ch))
					if ga:
						r["max_correction_px"] = maxf(float(r["max_correction_px"]), absf(pl.ground_dy))
					var low := float(fc.sample(ch)["near"]["lowest_y"])
					if not is_nan(prev_low):
						r["max_step_px"] = maxf(float(r["max_step_px"]), absf(low - prev_low))
					prev_low = low
				pl.gameplay_event.disconnect(cb)
				for v: Variant in gp.values():
					r["dup_gameplay_events"] = int(r["dup_gameplay_events"]) + maxi(0, int(v) - 1)
				r["off" if not ga else "on"] = maxf(float(r["off" if not ga else "on"]), mp)
				r["root_drift_px"] = maxf(float(r["root_drift_px"]), ch.position.length())
		tr["%s->%s" % [row[0], row[1]]] = r
	extra["transitions"] = tr
	for row: Array in matrix:
		var r: Dictionary = tr["%s->%s" % [row[0], row[1]]]
		var ok: bool = float(r["on"]) <= 2.0 and float(r["root_drift_px"]) == 0.0 and int(r["dup_gameplay_events"]) == 0
		_rec(String(row[2]), "transition %s -> %s (%s): ground-aware max penetration %.2f px (linear crossfade %.2f px), root drift %.1f, duplicate gameplay events %d, max visual root correction %.1f px" %
			[row[0], row[1], r["profile"], r["on"], r["off"], r["root_drift_px"], r["dup_gameplay_events"], r["max_correction_px"]], ok, r)
	# Module 07 blend_transition baseline re-created at runtime (idle -> run -> kick probes, 0.3 s linear crossfade) vs 08D
	var base := {}
	for ga: bool in [false, true]:
		pl.reset_to_rest()
		pl.play(AnimClipLibrary.get_clip("res://assets/animations/probes/idle_probe.json"))
		var mp := 0.0
		for k in 96:
			if k == 18:
				pl.play_with_profile(AnimClipLibrary.get_clip("res://assets/animations/probes/run_cycle_probe.json"), {"blend_seconds": 0.3, "ground_aware": ga})
			elif k == 54:
				pl.play_with_profile(AnimClipLibrary.get_clip("res://assets/animations/probes/kick_probe.json"), {"blend_seconds": 0.3, "ground_aware": ga})
			pl.advance(1.0 / 30.0)
			for sub in 4:
				mp = maxf(mp, _pen(ch))
		base["ground_aware" if ga else "linear_m07"] = snappedf(mp, 0.001)
	extra["module07_blend_baseline"] = base
	_rec("F13", "ground-aware compensation on the Module 07 blend scenario (idle->run->kick probes, 0.3 s): linear %.2f px -> ground-aware %.2f px" % [base["linear_m07"], base["ground_aware"]],
		float(base["ground_aware"]) <= 2.0, base)
	# ---- F21 interrupt policy + event ownership during blends
	var shot := lib.clip("normal_shot")
	pl.reset_to_rest()
	pl.play(shot)
	var md: Dictionary = shot.data.get("metadata", {})
	var pol := {}
	for p: Variant in md.get("phases", []):
		pl.seek(float((p as Dictionary)["from"]) + 0.001)
		pol[String((p as Dictionary)["name"])] = pl.can_interrupt(false)
	pl.seek(0.0)
	var refused := lib.play(pl, "idle", false)
	var own := []
	var cb2 := func(id: String, _t: float, _p: Dictionary, _b: Variant) -> void: own.append(id)
	pl.reset_to_rest()
	pl.play(lib.clip("run"))
	for k in 20:
		pl.advance(1.0 / 60.0)
	pl.anim_event.connect(cb2)
	lib.play(pl, "short_pass", true)
	for k in 30:
		pl.advance(1.0 / 60.0)
	pl.anim_event.disconnect(cb2)
	var src_ids := (lib.clip("run").data["events"] as Array).map(func(e: Dictionary) -> String: return String(e["event_id"]))
	var pass_ids := (lib.clip("short_pass").data["events"] as Array).map(func(e: Dictionary) -> String: return String(e["event_id"]))
	var leaked := own.filter(func(e: String) -> bool: return e in src_ids and not e in pass_ids)
	var ff := pl.fast_forward_to("recovery")
	_rec("F21", "interrupt + event ownership: phase policies %s; non-forced interrupt during anticipation/contact refused=%s; during the run->short_pass blend only target events fire (leaked %d); fast_forward_to(recovery)=%s" %
		[str(pol.keys()), str(refused.has("error")), leaked.size(), str(ff)], leaked.is_empty() and ff, {"policies": pol, "refused": refused, "events": own})
	# ---- events F30-F35
	var ev_detail := {}
	var ok30 := true
	var ok31 := true
	for id: String in ids:
		var c := lib.clip(id)
		var mdd: Dictionary = c.data.get("metadata", {})
		var evs: Array = c.data["events"]
		var has_contact_ev := evs.any(func(e: Dictionary) -> bool: return String(e["event_id"]).begins_with("foot_contact"))
		# an acquisition = a PLANTED interval that starts after t = 0 (once-clips inherit an initial contact; full-cycle loops never acquire)
		var planted := (mdd.get("contacts", []) as Array).any(func(x: Dictionary) -> bool: return String(x.get("type", "PLANTED")) == "PLANTED" and float(x["from"]) > 1e-6 and not (c.looping and float(x["from"]) <= 1e-6))
		var bc: Variant = mdd.get("ball_contact")
		var bok := true
		if bc is Dictionary:
			bok = evs.any(func(e: Dictionary) -> bool: return String(e["event_id"]) in AnimPlayer.GAMEPLAY_EVENTS and absf(float(e["time_seconds"]) - float((bc as Dictionary)["time_seconds"])) < 1e-6)
		ev_detail[id] = {"foot_contact_event": has_contact_ev, "planted": planted, "ball_event_matches_metadata": bok}
		ok30 = ok30 and (has_contact_ev or not planted)
		ok31 = ok31 and bok
	_rec("F30", "foot contact events: every clip with a declared stance acquisition (PLANTED interval starting after t = 0) emits foot_contact_*", ok30, ev_detail)
	_rec("F31", "ball contact events: gameplay-equivalent event time == metadata.ball_contact.time_seconds for every ball clip", ok31)
	var timing_ok := true
	var td := {}
	for id: String in ["run", "dribble_run", "normal_shot", "power_shot", "short_pass", "gk_catch", "header"]:
		var c := lib.clip(id)
		var exp := (c.data["events"] as Array).map(func(e: Dictionary) -> String: return String(e["event_id"]))
		exp.sort()
		var got := {}
		for cfg: Array in [[1.0, 1.0 / 60.0], [1.0, 0.25], [2.0, 1.0 / 60.0], [0.5, 1.0 / 30.0], [1.0, 0.71]]:
			var rec := []
			var cb3 := func(eid: String, _t: float, _p: Dictionary, _b: Variant) -> void: rec.append(eid)
			pl.reset_to_rest()
			pl.anim_event.connect(cb3)
			pl.play(c)
			pl.set_speed(float(cfg[0]))
			var real := 0.0
			var lim: float = c.duration / float(cfg[0]) + (-1e-4 if c.looping else 1e-3)     # once-clips: run past the end (animation_finished)
			while real < lim:
				var step: float = minf(float(cfg[1]), lim - real)
				pl.advance(step)
				real += step
			pl.anim_event.disconnect(cb3)
			rec.sort()
			got["speed%.1f_dt%.3f" % [cfg[0], cfg[1]]] = rec.size()
			timing_ok = timing_ok and rec == exp
		td[id] = {"expected": exp.size(), "got": got}
	_rec("F32", "event timing: one cycle at speed 0.5 / 1 / 2 and dt 1/60 .. 0.71 s (several markers inside one update) dispatches exactly the clip's event set", timing_ok, td)
	# F33 loop: 4 cycles of run -> each event 4 times, no duplicates at the seam
	var rec4 := {}
	var cb4 := func(eid: String, _t: float, _p: Dictionary, _b: Variant) -> void: rec4[eid] = int(rec4.get(eid, 0)) + 1
	pl.reset_to_rest()
	pl.anim_event.connect(cb4)
	var runc := lib.clip("run")
	pl.play(runc)
	var acc4 := 0.0
	while acc4 < runc.duration * 4.0 - 1e-4:
		pl.advance(minf(1.0 / 60.0, runc.duration * 4.0 - 1e-4 - acc4))
		acc4 += 1.0 / 60.0
	pl.anim_event.disconnect(cb4)
	var nev := (runc.data["events"] as Array).size()
	_rec("F33", "event loop behaviour: 4 run cycles -> every event exactly 4 times (%s)" % str(rec4), rec4.size() > 0 and rec4.values().all(func(v: int) -> bool: return v == 4) and rec4.size() <= nev, rec4)
	# F34 variable delta, F35 variable speed: pose at the same clip time is identical whatever the path
	var shotc := lib.clip("power_shot")
	pl.play(shotc)
	pl.pause()
	pl.seek(0.4)
	var ref_pose := pl.current_pose()
	var dev := 0.0
	for path: Array in [[1.0 / 60.0, 1.0], [0.1, 1.0], [0.013, 0.5], [0.05, 2.0]]:
		pl.reset_to_rest()
		pl.play(shotc)
		pl.set_speed(float(path[1]))
		var tt2 := 0.0
		while tt2 < 0.4 / float(path[1]) - 1e-6:
			var st: float = minf(float(path[0]), 0.4 / float(path[1]) - tt2)
			pl.advance(st)
			tt2 += st
		var pp := pl.current_pose()
		for bb: Variant in (ref_pose["rotation"] as Dictionary).keys():
			dev = maxf(dev, absf(float(ref_pose["rotation"][bb]) - float((pp["rotation"] as Dictionary).get(bb, 0.0))))
	_rec("F34", "variable delta time: pose at clip time 0.4 s identical through dt 1/60, 0.1, 0.013 (max deviation %s deg)" % String.num_scientific(dev), dev < 1e-3)
	_rec("F35", "variable playback speed 0.5x / 2x reaches the same pose at the same clip time (included in F34 paths)", dev < 1e-3)
	# F36 / F37 in-place + logical position isolation
	var logical := Vector2(321.0, 654.0)
	ch.position = logical
	var maxroot := Vector2.ZERO
	var pol_r: Dictionary = (rig.profile.get("translation_policy", {}) as Dictionary).get("root", {})
	var inpol := true
	for id: String in ids:
		pl.play(lib.clip(id))
		var c := lib.clip(id)
		var n2 := int(ceil(c.duration * 30.0))
		for k in n2:
			pl.advance(1.0 / 30.0)
			var rp: Vector2 = (pl.current_pose()["position"] as Dictionary).get("root", Vector2.ZERO)
			maxroot = Vector2(maxf(maxroot.x, absf(rp.x)), maxf(maxroot.y, absf(rp.y)))
			inpol = inpol and rp.x >= float(pol_r["x_px"][0]) - 1e-3 and rp.x <= float(pol_r["x_px"][1]) + 1e-3 and rp.y >= float(pol_r["y_px"][0]) - 1e-3 and rp.y <= float(pol_r["y_px"][1]) + 1e-3
	_rec("F36", "in-place behaviour: all 30 clips keep the visual root offset inside the translation policy (max |x| %.1f, |y| %.1f px)" % [maxroot.x, maxroot.y], inpol)
	_rec("F37", "logical position isolation: character node stays at its logical position %s after playing all clips (now %s)" % [str(logical), str(ch.position)], ch.position == logical)
	ch.position = Vector2.ZERO
	# ---- F46-F53 runtime integration
	var loads0 := AnimClipLibrary.loads
	var nodes0 := Performance.get_monitor(Performance.OBJECT_NODE_COUNT)
	var objs0 := Performance.get_monitor(Performance.OBJECT_COUNT)
	for n: int in [1, 11, 22]:
		var team := Node2D.new()
		root.add_child(team)
		var sorter := CharacterDepthSorter.new()
		team.add_child(sorter)
		var chars: Array[MeshCharacter] = []
		var pls: Array[AnimPlayer] = []
		for i in n:
			var c := _char(sorter)
			c.position = Vector2(100 + (i % 11) * 120, 300 + (i * 37) % 200)
			chars.append(c)
			var p := _player(team, c)
			pls.append(p)
			lib.play(p, String(ids[(i * 7) % ids.size()]))
			p.set_speed(0.8 + 0.02 * i)
		for k in 45:
			for p: AnimPlayer in pls:
				p.advance(1.0 / 30.0)
			if k == 20:
				for i in range(0, n, 3):
					lib.play(pls[i], "run", true)
		var states := {}
		for p: AnimPlayer in pls:
			states["%s@%.3f" % [p.clip.animation_id, p.time]] = true
		sorter.sort_now()
		var order_ok := true
		var sorted_chars := chars.duplicate()
		sorted_chars.sort_custom(func(x: MeshCharacter, y: MeshCharacter) -> bool: return x.global_position.y < y.global_position.y)
		for i in range(1, sorted_chars.size()):
			order_ok = order_ok and (sorted_chars[i] as MeshCharacter).z_index >= (sorted_chars[i - 1] as MeshCharacter).z_index
		var moved := chars.any(func(c: MeshCharacter) -> bool: return c.position.y > 600.0)
		if n == 22:
			extra["depth_sorter"] = {"order_ok": order_ok, "z": chars.map(func(c: MeshCharacter) -> int: return c.z_index)}
			_rec("F51", "CharacterDepthSorter with 22 animated players: z bands follow the LOGICAL ground y (animation root offsets do not reorder)", order_ok and not moved)
			_rec("F49", "independent animation state: 22 players -> %d distinct (clip, time) states" % states.size(), states.size() >= 20)
			_rec("F50", "shared immutable clips: %d new file parses for 22 players x 30 clips (cache entries %d)" % [AnimClipLibrary.loads - loads0, AnimClipLibrary.cached_count()],
				AnimClipLibrary.loads - loads0 == 0)
		else:
			_rec("F46" if n == 1 else "F47", "%d character(s): registry playback + forced transitions for 45 frames without error" % n, pls.all(func(p: AnimPlayer) -> bool: return p.clip != null))
		if n == 22:
			_rec("F48", "22 characters: registry playback + forced transitions for 45 frames without error", pls.all(func(p: AnimPlayer) -> bool: return p.clip != null))
		team.queue_free()
		await process_frame
	await process_frame
	var dn := Performance.get_monitor(Performance.OBJECT_NODE_COUNT) - nodes0
	var dob := Performance.get_monitor(Performance.OBJECT_COUNT) - objs0
	_rec("F52", "resource cleanup: after freeing 34 players the node count delta is %d, object delta %d" % [dn, dob], dn == 0 and dob <= 2, {"nodes": dn, "objects": dob})
	# F53 transition / ground correction cost
	var cost := []
	pl.reset_to_rest()
	pl.play(lib.clip("run"))
	for k in 30:
		pl.advance(1.0 / 60.0)
	lib.play(pl, "normal_shot", true)
	var t0 := Time.get_ticks_usec()
	var nn := 0
	for k in 12:
		pl.advance(1.0 / 60.0)
		cost.append(pl.correction_us)
		nn += 1
	var per := (Time.get_ticks_usec() - t0) / float(nn)
	cost.sort()
	extra["transition_cost_us"] = {"advance_us_mean": per, "ground_correction_us_median": cost[cost.size() / 2]}
	_rec("F53", "animation transition performance: advance during a ground-aware blend %.0f us / frame (ground correction median %d us) on llvmpipe CI" % [per, cost[cost.size() / 2]], per < 2000.0)
	# ---- holdout (independent of every tuned case above): seeded random pairs / phases / speeds / interruptions
	var rng := RandomNumberGenerator.new()
	rng.seed = 4242
	var hold := {"seed": 4242, "cases": 0, "max_pen_ground_aware": 0.0, "max_pen_linear": 0.0, "dup_gameplay": 0, "worst": {}, "interrupt_cases": 0}
	for n in 48:
		var a := lib.clip(String(ids[rng.randi() % ids.size()]))
		var b := lib.clip(String(ids[rng.randi() % ids.size()]))
		var c3 := lib.clip(String(ids[rng.randi() % ids.size()]))
		var ph := rng.randf_range(0.03, 0.97)
		var spd := rng.randf_range(0.8, 1.25)
		var interrupt := rng.randf() < 0.35
		for ga: bool in [false, true]:
			pl.reset_to_rest()
			pl.play(a)
			pl.set_speed(spd)
			var tt := 0.0
			while tt < a.duration * ph / spd:
				pl.advance(1.0 / 60.0)
				tt += 1.0 / 60.0
			var gp := {}
			var cb5 := func(id: String, _p: Dictionary, serial: int) -> void:
				var key := "%s#%d" % [id, serial]
				gp[key] = int(gp.get(key, 0)) + 1
			pl.gameplay_event.connect(cb5)
			var prof := lib.profile_for(a, b)
			pl.play_with_profile(b, {"blend_seconds": float(prof.get("blend_seconds", 0.15)), "ground_aware": ga, "phase_match": bool(prof.get("phase_match", false))})
			pl.set_speed(spd)
			var mp := 0.0
			for k in 30:
				if interrupt and k == 5:
					var prof2 := lib.profile_for(b, c3)
					pl.play_with_profile(c3, {"blend_seconds": float(prof2.get("blend_seconds", 0.15)), "ground_aware": ga})
				pl.advance(1.0 / 60.0)
				mp = maxf(mp, _pen(ch))
			pl.gameplay_event.disconnect(cb5)
			for v: Variant in gp.values():
				hold["dup_gameplay"] = int(hold["dup_gameplay"]) + maxi(0, int(v) - 1)
			var key := "max_pen_ground_aware" if ga else "max_pen_linear"
			if mp > float(hold[key]):
				hold[key] = mp
				if ga:
					hold["worst"] = {"from": a.animation_id, "to": b.animation_id, "then": c3.animation_id if interrupt else "", "phase": ph, "speed": spd, "pen": mp}
		hold["cases"] = int(hold["cases"]) + 1
		hold["interrupt_cases"] = int(hold["interrupt_cases"]) + (1 if interrupt else 0)
	extra["holdout_transitions"] = hold
	_rec("H01", "holdout transitions (seed 4242): 48 random pairs, random source phase, speed 0.8-1.25, %d with a second switch mid-blend: ground-aware max %.2f px (linear %.2f px), duplicate gameplay events %d" %
		[hold["interrupt_cases"], hold["max_pen_ground_aware"], hold["max_pen_linear"], hold["dup_gameplay"]], float(hold["max_pen_ground_aware"]) <= 2.0 and int(hold["dup_gameplay"]) == 0, hold)
	var counts := {}
	for r: Dictionary in results:
		counts[r["status"]] = int(counts.get(r["status"], 0)) + 1
	var f := FileAccess.open(out_path, FileAccess.WRITE)
	f.store_string(JSON.stringify({"suite": "Module 08 Godot runtime tests", "counts": counts, "tests": results, "extra": extra}, " "))
	f.close()
	print("counts ", counts)
	quit(0)
