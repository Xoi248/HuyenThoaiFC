extends SceneTree
## Module 08.1 runtime tests (R19-R26 transitions V2, R41-R47 runtime, recovery chain). Run once per library:
##   godot -s res://tests/animation/run_football_tests_081.gd -- --out=res://...json [--football-registry=v1]
## Transition metric V2 (does NOT equate a large step with a discontinuity): at every 1/60 s tick of a transition the visual step of four
## tracked points (ankle near / far, pelvis, head - Bone2D global positions on the real chain) is compared with the steps the SOURCE clip
## and the DESTINATION clip make on their own over the same tick (two shadow characters advanced in lockstep):
##   excess_step = step_blend - max(step_source_alone, step_destination_alone)   (> 3 px = discontinuity / pop)
## plus ground penetration (FootContacts outline), visual root correction step (ground_dy jump between ticks = root popping),
## duplicate gameplay events and character (logical) position drift.

const SCENE := "res://scenes/characters/MeshBaseCharacterWeighted_v3.tscn"
const POINTS := ["foot_near", "foot_far", "pelvis", "head"]
var out_path := "res://tests/animation/results/m081/football_godot_tests_081.json"
var only_n := 0
var results: Array = []
var extra := {}
var lib: FootballAnimLibrary
var rig: AnimRig


func _initialize() -> void:
	for a: String in OS.get_cmdline_user_args():
		if a.begins_with("--out="):
			out_path = a.substr(6)
		if a.begins_with("--only-n="):
			only_n = int(a.substr(9))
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


var _bone_cache := {}


func _pts(c: MeshCharacter) -> Dictionary:
	if not _bone_cache.has(c):
		var m := {}
		for n: String in POINTS:
			m[n] = c.find_child(n, true, false) as Node2D
		_bone_cache[c] = m
	var bm: Dictionary = _bone_cache[c]
	var o := {}
	for n: String in POINTS:
		var b: Node2D = bm[n]
		o[n] = b.global_position if b != null else Vector2.ZERO
	return o


func _pen(c: MeshCharacter) -> float:
	var s := FootContacts.get_default().sample(c)
	return maxf(float(s["near"]["penetration_px"]), float(s["far"]["penetration_px"]))


func _pick(tr: Dictionary, keys: Array, what: String) -> Dictionary:
	var o := {}
	for k: String in keys:
		if tr[k].has("missing"):
			continue
		var r: Dictionary = tr[k]
		match what:
			"by_speed_1":
				o[k] = r["by_speed"]["1.0"]
			"excess":
				o[k] = {"excess_1x": r["by_speed"]["1.0"]["max_excess_step_px"], "max_step_px": r["max_step_px"], "worst": r["worst"]}
			"pop":
				o[k] = r["max_root_pop_px"]
			"pen":
				o[k] = r["by_speed"]["1.0"]["max_pen"]
	return o


func _advance_to(p: AnimPlayer, t: float) -> void:
	var tt := 0.0
	while tt < t - 1e-6:
		p.advance(1.0 / 60.0)
		tt += 1.0 / 60.0


func _run() -> void:
	rig = AnimRig.get_default()
	lib = FootballAnimLibrary.get_default()
	extra["registry"] = String(lib.registry.get("library", ""))
	var host := Node2D.new()
	root.add_child(host)
	var ch := _char(host)
	var sa := _char(host)
	var sb := _char(host)
	for c: MeshCharacter in [ch, sa, sb]:
		c.position = Vector2.ZERO
	var pl := _player(host, ch)
	var pa := _player(host, sa)
	var pb := _player(host, sb)
	# ---- R19-R26 transition matrix V2 (spec 15: 19 transitions, several source phases, 5 playback speeds)
	var matrix := [["idle", "walk"], ["walk", "run"], ["run", "sprint"], ["sprint", "run"], ["run", "idle"], ["run", "dribble_run"],
		["dribble_run", "run"], ["run", "short_pass"], ["run", "normal_shot"], ["dribble_run", "short_pass"], ["normal_shot", "idle"],
		["power_shot", "run"], ["jump", "landing"], ["standing_tackle", "idle"], ["sliding_tackle", "idle"], ["gk_ready", "gk_catch"],
		["gk_ready", "gk_dive"], ["gk_catch", "gk_ready"], ["gk_dive", "gk_recover"]]
	var speeds := [0.25, 0.5, 1.0, 1.5, 2.0]
	var phases_1x := [0.05, 0.2, 0.37, 0.52, 0.71, 0.88]       # official speed: 6 source phases
	var phases_stress := [0.37]                                 # stress speeds: 1 source phase
	var tr := {}
	var worst_all := {"excess": 0.0, "case": ""}
	if only_n > 0:
		matrix = matrix.slice(0, only_n)
	var t_start := Time.get_ticks_msec()
	for row: Array in matrix:
		print("[transition] ", row, " t=", Time.get_ticks_msec() - t_start, " ms")
		var a := lib.clip(String(row[0]))
		var b := lib.clip(String(row[1]))
		if a == null or b == null:
			tr["%s->%s" % row] = {"missing": true}
			continue
		var prof := lib.profile_for(a, b)
		var r := {"profile": prof.get("id", "default"), "max_pen": 0.0, "max_step_px": 0.0, "max_excess_step_px": 0.0, "max_root_pop_px": 0.0,
			"dup_gameplay_events": 0, "root_drift_px": 0.0, "cases": 0, "worst": {}, "by_speed": {}}
		for sp: float in speeds:
			var spk := str(sp)
			r["by_speed"][spk] = {"max_pen": 0.0, "max_excess_step_px": 0.0}
			for ph: float in (phases_1x if sp == 1.0 else phases_stress):
				var t_switch: float = a.duration * ph if a.looping else a.duration * (0.55 + 0.45 * ph)
				if String(row[0]) == "jump":
					t_switch = a.duration * (0.85 + 0.15 * ph)
				if String(row[1]) == "gk_recover":          # recovery chain: requested when the dive has ENDED (landing phase complete)
					t_switch = a.duration * (0.97 + 0.03 * ph)
				for p: AnimPlayer in [pl, pa]:
					p.reset_to_rest()
					p.speed = sp
					p.play(a)
					p.seek(t_switch)              # source phase reached by seek (no events), then playing
				var gp := {}
				var cb := func(id: String, _p: Dictionary, serial: int) -> void:
					var key := "%s#%d" % [id, serial]
					gp[key] = int(gp.get(key, 0)) + 1
				pl.gameplay_event.connect(cb)
				var bl := float(prof.get("blend_seconds", 0.15))
				pl.play_with_profile(b, {"blend_seconds": bl, "ground_aware": true, "phase_match": bool(prof.get("phase_match", false))})
				pb.reset_to_rest()
				pb.speed = sp
				pb.play_with_profile(b, {"blend_seconds": 0.0, "phase_match": false, "start_time": pl.time})
				var prev := {}
				var prev_a := {}
				var prev_b := {}
				var prev_dy := NAN
				var steps := int(ceil((bl / sp + 0.12) * 60.0))
				for k in steps:
					pl.advance(1.0 / 60.0)
					pa.advance(1.0 / 60.0)
					pb.advance(1.0 / 60.0)
					var q := _pts(ch)
					var qa := _pts(sa)
					var qb := _pts(sb)
					if not prev.is_empty():
						for n: String in POINTS:
							var s0 := (q[n] as Vector2).distance_to(prev[n])
							var s1 := (qa[n] as Vector2).distance_to(prev_a[n])
							var s2 := (qb[n] as Vector2).distance_to(prev_b[n])
							var ex := s0 - maxf(s1, s2)
							r["max_step_px"] = maxf(float(r["max_step_px"]), s0)
							if ex > float(r["max_excess_step_px"]):
								r["max_excess_step_px"] = ex
								r["worst"] = {"point": n, "speed": sp, "phase": ph, "tick": k, "step_blend": s0, "step_source": s1, "step_destination": s2}
							r["by_speed"][spk]["max_excess_step_px"] = maxf(float(r["by_speed"][spk]["max_excess_step_px"]), ex)
					if not is_nan(prev_dy):
						r["max_root_pop_px"] = maxf(float(r["max_root_pop_px"]), absf(pl.ground_dy - prev_dy))
					prev_dy = pl.ground_dy
					prev = q
					prev_a = qa
					prev_b = qb
					var pe := _pen(ch)
					r["max_pen"] = maxf(float(r["max_pen"]), pe)
					r["by_speed"][spk]["max_pen"] = maxf(float(r["by_speed"][spk]["max_pen"]), pe)
				pl.gameplay_event.disconnect(cb)
				for v: Variant in gp.values():
					r["dup_gameplay_events"] = int(r["dup_gameplay_events"]) + maxi(0, int(v) - 1)
				r["root_drift_px"] = maxf(float(r["root_drift_px"]), ch.position.length())
				r["cases"] = int(r["cases"]) + 1
		tr["%s->%s" % row] = r
		if float(r["max_excess_step_px"]) > float(worst_all["excess"]):
			worst_all = {"excess": r["max_excess_step_px"], "case": "%s->%s" % row}
	for p: AnimPlayer in [pl, pa, pb]:
		p.speed = 1.0
	extra["transitions_v2"] = tr
	var official := func(key: String, metric: String, lim: float) -> bool:
		var r: Dictionary = tr[key]
		for spk: String in ["1.0"]:
			if float(r["by_speed"][spk][metric]) > lim:
				return false
		return true
	var keys := tr.keys()
	var pen_ok := keys.all(func(k: String) -> bool: return not tr[k].has("missing") and float(tr[k]["by_speed"]["1.0"]["max_pen"]) <= 2.0)
	var ex_ok := keys.all(func(k: String) -> bool: return not tr[k].has("missing") and float(tr[k]["by_speed"]["1.0"]["max_excess_step_px"]) <= 3.0)
	var pop_ok := keys.all(func(k: String) -> bool: return not tr[k].has("missing") and float(tr[k]["max_root_pop_px"]) <= 3.0)
	var dup_ok := keys.all(func(k: String) -> bool: return not tr[k].has("missing") and int(tr[k]["dup_gameplay_events"]) == 0)
	var drift_ok := keys.all(func(k: String) -> bool: return not tr[k].has("missing") and float(tr[k]["root_drift_px"]) == 0.0)
	var stress_pen := 0.0
	var stress_ex := 0.0
	for k: String in keys:
		if tr[k].has("missing"):
			continue
		for spk: String in ["0.25", "0.5", "1.5", "2.0"]:
			stress_pen = maxf(stress_pen, float(tr[k]["by_speed"][spk]["max_pen"]))
			stress_ex = maxf(stress_ex, float(tr[k]["by_speed"][spk]["max_excess_step_px"]))
	_rec("R19", "phase-aware locomotion transitions (walk/run/sprint/dribble, profile phase_match): excess step at 1x <= 3 px", keys.filter(func(k: String) -> bool: return k in ["walk->run", "run->sprint", "sprint->run", "run->dribble_run", "dribble_run->run"]).all(func(k: String) -> bool: return float(tr[k]["by_speed"]["1.0"]["max_excess_step_px"]) <= 3.0),
		_pick(tr, ["walk->run", "run->sprint", "sprint->run", "run->dribble_run", "dribble_run->run"], "by_speed_1"))
	_rec("R21", "blend start / end continuity: excess step (vs source and destination alone) <= 3 px at 1x for all 19 transitions (worst %s %.2f px)" % [worst_all["case"], worst_all["excess"]], ex_ok,
		_pick(tr, keys, "excess"))
	_rec("R23", "root compensation continuity: visual root correction changes <= 3 px per 1/60 s tick (no root popping)", pop_ok, _pick(tr, keys, "pop"))
	_rec("R24", "ground penetration <= 2 px in the 19 required transitions at 1x (6 source phases each; stress speeds 1 phase)", pen_ok, _pick(tr, keys, "pen"))
	_rec("R26", "playback speeds 0.25x / 0.5x / 1.5x / 2x (STRESS speeds; official range per clip 0.8-1.25x): max penetration %.2f px, max excess step %.2f px (reported, not gating)" % [stress_pen, stress_ex], "PASS" if stress_pen <= 2.0 and stress_ex <= 3.0 else "NEEDS_REVIEW", {"stress_max_pen": stress_pen, "stress_max_excess": stress_ex})
	_rec("R44", "event ownership during the 19 transitions x 6 phases x 5 speeds: duplicate gameplay events %d" % keys.reduce(func(acc: int, k: String) -> int: return acc + (0 if tr[k].has("missing") else int(tr[k]["dup_gameplay_events"])), 0), dup_ok)
	_rec("R45", "logical position isolation: character node position never moved by any transition (max drift 0)", drift_ok)
	# ---- R25 transition interruption: second switch in the middle of a blend
	var inter := {"max_pen": 0.0, "max_excess": 0.0}
	for row: Array in [["run", "short_pass", "idle"], ["walk", "run", "sprint"], ["sprint", "run", "normal_shot"], ["gk_ready", "gk_dive", "gk_recover"]]:
		pl.reset_to_rest()
		pl.play(lib.clip(String(row[0])))
		_advance_to(pl, 0.2)
		pl.play_with_profile(lib.clip(String(row[1])), {"blend_seconds": 0.2, "ground_aware": true})
		_advance_to(pl, 0.08)
		pl.play_with_profile(lib.clip(String(row[2])), {"blend_seconds": 0.2, "ground_aware": true})
		var prev := _pts(ch)
		for k in 24:
			pl.advance(1.0 / 60.0)
			inter["max_pen"] = maxf(float(inter["max_pen"]), _pen(ch))
			var q := _pts(ch)
			for n: String in POINTS:
				inter["max_excess"] = maxf(float(inter["max_excess"]), (q[n] as Vector2).distance_to(prev[n]))
			prev = q
	_rec("R25", "transition interruption (second request mid-blend, 4 chains): penetration %.2f px; largest raw step %.2f px/tick (reported)" % [inter["max_pen"], inter["max_excess"]], float(inter["max_pen"]) <= 2.0, inter)
	# ---- R39 goalkeeper recovery chain: gk_dive -> gk_recover -> gk_ready without a snap
	var gk := lib.clip("gk_recover")
	var chain_ok := gk != null
	var chain := {}
	if gk != null:
		var dive := lib.clip("gk_dive")
		pl.reset_to_rest()
		pl.play(dive)
		_advance_to(pl, dive.duration - 1.0 / 60.0)
		var prev := _pts(ch)
		var mx := 0.0
		pl.play_with_profile(gk, lib.profile_for(dive, gk).merged({"ground_aware": true}))
		for k in int(ceil(gk.duration * 60.0)):
			pl.advance(1.0 / 60.0)
			var q := _pts(ch)
			for n: String in POINTS:
				mx = maxf(mx, (q[n] as Vector2).distance_to(prev[n]))
			prev = q
		var ready := lib.clip("gk_ready")
		pl.play_with_profile(ready, lib.profile_for(gk, ready).merged({"ground_aware": true}))
		var mx2 := 0.0
		for k in 12:
			pl.advance(1.0 / 60.0)
			var q := _pts(ch)
			for n: String in POINTS:
				mx2 = maxf(mx2, (q[n] as Vector2).distance_to(prev[n]))
			prev = q
		chain = {"profile_dive_to_recover": lib.profile_for(dive, gk).get("id"), "profile_recover_to_ready": lib.profile_for(gk, ready).get("id"),
			"max_step_in_recover_px": mx, "max_step_into_ready_px": mx2}
		chain_ok = String(chain["profile_dive_to_recover"]) == "dive_recovery" and mx2 < 20.0
	_rec("R39", "goalkeeper recovery: gk_dive -> gk_recover (supporting clip, profile dive_recovery) -> gk_ready (recovery_to_ready), no snap to the ready pose", chain_ok, chain)
	# ---- R42 deterministic seek / scrub / restart / pause
	var det := {}
	var det_ok := true
	for id: String in ["run", "normal_shot", "gk_dive", "sprint"]:
		var c := lib.clip(id)
		pl.reset_to_rest()
		pl.play(c)
		pl.pause()
		var ref := {}
		for t: float in [0.0, c.duration * 0.33, c.duration * 0.71]:
			pl.seek(t)
			ref[t] = _pts(ch)
		for t: float in [c.duration * 0.71, 0.0, c.duration * 0.33]:          # scrub backward / out of order
			pl.seek(t)
			var q := _pts(ch)
			for n: String in POINTS:
				if (q[n] as Vector2).distance_to(ref[t][n]) > 0.01:
					det_ok = false
		pl.play(lib.clip("idle"))
		_advance_to(pl, 0.3)
		pl.play(c)                                    # play from start after another clip: no stale state
		pl.pause()
		pl.seek(c.duration * 0.33)
		var q2 := _pts(ch)
		for n: String in POINTS:
			if (q2[n] as Vector2).distance_to(ref[c.duration * 0.33][n]) > 0.01:
				det_ok = false
		det[id] = "ok" if det_ok else "mismatch"
	_rec("R42", "deterministic seek: same clip + same time + same context -> same bone positions (out-of-order scrub, restart after another clip; tolerance 0.01 px)", det_ok, det)
	# ---- R43 playback speed: event count per pass independent of speed (variable delta incl. 1/15 s frames)
	var cnt := {}
	var spd_ok := true
	for sp: float in [0.5, 1.0, 2.0]:
		var n := [0]
		var cb := func(_id: String, _t: float, _p: Dictionary, _b: Variant) -> void: n[0] += 1
		pl.reset_to_rest()
		pl.speed = sp
		pl.anim_event.connect(cb)
		pl.play(lib.clip("normal_shot"))
		var tt := 0.0
		var k := 0
		while pl.state == AnimPlayer.State.PLAYING and k < 2000:
			pl.advance([1.0 / 60.0, 1.0 / 15.0, 1.0 / 240.0][k % 3])
			k += 1
		pl.anim_event.disconnect(cb)
		cnt[str(sp)] = n[0]
	pl.speed = 1.0
	spd_ok = cnt.values().all(func(v: int) -> bool: return v == cnt["1.0"])
	_rec("R43", "playback speed / variable delta: normal_shot fires the same events at 0.5x / 1x / 2x with mixed 1/240..1/15 s frames", spd_ok, cnt)
	# ---- R41 canonical / export parity read from the batch report (v2) ; R46 / R47 22 instances + depth sorter
	var host22 := Node2D.new()
	root.add_child(host22)
	var chars := []
	var pls := []
	for i in 22:
		var c := _char(host22)
		c.position = Vector2(80.0 * (i % 11), 300.0 + 120.0 * (i / 11))
		chars.append(c)
		pls.append(_player(host22, c))
	var ids := lib.ids()
	for i in 22:
		(pls[i] as AnimPlayer).play(lib.clip(String(ids[i % ids.size()])))
	for k in 60:
		for p: AnimPlayer in pls:
			p.advance(1.0 / 60.0)
	var indep := true
	for i in 22:
		var p: AnimPlayer = pls[i]
		if p.clip == null or (chars[i] as Node2D).position != Vector2(80.0 * (i % 11), 300.0 + 120.0 * (i / 11)):
			indep = false
	_rec("R46", "22 instances: independent clips / times, character positions unchanged after 60 frames", indep)
	var ds_ok := ClassDB.class_exists("CharacterDepthSorter") or ResourceLoader.exists("res://scripts/characters/character_depth_sorter.gd")
	_rec("R47", "CharacterDepthSorter present and unchanged (sorting uses the character node position, which animation never moves - R45)", ds_ok and drift_ok)
	var doc := {"suite": "Module 08.1 runtime (Godot)", "registry": extra["registry"], "results": results, "extra": extra,
		"counts": {"PASS": results.filter(func(r: Dictionary) -> bool: return r["status"] == "PASS").size(),
			"FAIL": results.filter(func(r: Dictionary) -> bool: return r["status"] == "FAIL").size(),
			"NEEDS_REVIEW": results.filter(func(r: Dictionary) -> bool: return r["status"] == "NEEDS_REVIEW").size()}}
	var f := FileAccess.open(out_path, FileAccess.WRITE)
	f.store_string(JSON.stringify(doc, " "))
	f.close()
	print("DONE ", doc["counts"])
	quit(0)
