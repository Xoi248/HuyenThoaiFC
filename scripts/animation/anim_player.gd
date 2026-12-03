class_name AnimPlayer
extends Node
## Module 07 - lightweight runtime animation player for one character (RiggedCharacter / MeshCharacter).
## Uses shared immutable AnimClip data (AnimClipLibrary); all mutable state (time, speed, state, loop count, blend,
## event cursor) is per player. Never parses JSON per frame, never rebuilds the Skeleton2D, mesh or textures.
## Drives the accepted rig only through BonePoseController (rest-relative deltas), so root motion is visual-only:
## the character node position (gameplay / CharacterDepthSorter ground position) is never touched.
##
## Event dispatch policy:
##   * forward playback fires every event with t_prev < t_event <= t_now (and t_event == 0 when playback starts at 0
##     or when a loop wraps) -> exactly once per pass, in time order, at any playback speed (several per frame if needed)
##   * pause / stop / reset / seek(dispatch=false) never fire events; seek(dispatch=true) fires the events skipped forward
##   * during a blend only the TARGET clip fires events; the source clip is silent
##   * loop: an event at 0.0 fires at every cycle start; events exactly at duration are rejected by the validator

signal anim_event(event_id: String, time_seconds: float, payload: Dictionary, bone_id: Variant)
## Module 08: gameplay-equivalent events (ball / tackle / block / header / catch / save contact) are emitted at most ONCE per
## play instance (play_serial), even across seek(dispatch) / loops / blends; presentation events keep the Module 07 policy.
signal gameplay_event(event_id: String, payload: Dictionary, play_serial: int)
signal finished(animation_id: String)
signal looped(animation_id: String, cycle: int)

enum State { STOPPED, PLAYING, PAUSED, FINISHED }

var character: RiggedCharacter = null
var clip: AnimClip = null
var time := 0.0
var speed := 1.0
var state: State = State.STOPPED
var loop_override := -1                 # -1 = clip loop_mode, 0 = force once, 1 = force loop
var auto_process := true                # false = tests / benchmark drive advance() manually
var cycles := 0
# blend (crossfade) state
var from_clip: AnimClip = null
var from_time := 0.0
var blend_duration := 0.0
var blend_elapsed := 0.0
var _touched: Dictionary = {}           # bones this player has set (reset to rest when no longer driven)
var _rig: AnimRig = null
var dispatched: Array = []              # optional log for tests (enable record_events)
var record_events := false
# ---- Module 08: transitions / ground-aware blending / event ownership / interrupt policy
const GAMEPLAY_EVENTS := ["ball_contact", "tackle_contact", "block_contact", "header_contact", "catch_contact", "save_contact"]
var ground_aware := false               # current transition corrects ground contact (08D)
var contact_priority := true            # keep a foot planted when BOTH clips declare it PLANTED
var ground_dy := 0.0                    # visual root correction applied this frame (px, character space; negative = up)
var ground_dy_max := 0.0                # largest |correction| during the current transition (diagnostics)
var play_serial := 0
var _gameplay_fired := {}               # event_id -> true for the current play_serial
var correction_us := 0                  # cost of the last ground correction (benchmark)


func setup(c: RiggedCharacter, rig: AnimRig = null) -> void:
	character = c
	_rig = rig if rig != null else AnimRig.get_default()


func is_looping() -> bool:
	if clip == null:
		return false
	return clip.looping if loop_override < 0 else loop_override == 1


func play(c: AnimClip, from_start: bool = true, blend_seconds: float = 0.0) -> void:
	if c == null:
		return
	if blend_seconds > 0.0 and clip != null and state in [State.PLAYING, State.PAUSED, State.FINISHED]:
		from_clip = clip
		from_time = time
		blend_duration = blend_seconds
		blend_elapsed = 0.0
	else:
		from_clip = null
		blend_duration = 0.0
	clip = c
	cycles = 0
	play_serial += 1
	_gameplay_fired.clear()
	ground_dy_max = 0.0
	if from_start:
		time = 0.0
	state = State.PLAYING
	if from_start:
		_fire_range(-1.0, 0.0)        # events at t == 0
	_apply()


## Module 08 transition entry point. profile: {blend_seconds, ground_aware, contact_priority, phase_match, start_time}
## phase_match (loop -> loop): the target starts at the source's normalized cycle phase, aligned on metadata.locomotion.contact_phase_near
func play_with_profile(c: AnimClip, profile: Dictionary) -> void:
	if c == null:
		return
	var start := float(profile.get("start_time", 0.0))
	if bool(profile.get("phase_match", false)) and clip != null and clip.looping and c.looping:
		var ps: float = (time / clip.duration) - float(((clip.data.get("metadata", {}) as Dictionary).get("locomotion", {}) as Dictionary).get("contact_phase_near", 0.0))
		var pt: float = float(((c.data.get("metadata", {}) as Dictionary).get("locomotion", {}) as Dictionary).get("contact_phase_near", 0.0))
		start = fposmod(ps + pt, 1.0) * c.duration
	ground_aware = bool(profile.get("ground_aware", false))
	contact_priority = bool(profile.get("contact_priority", true))
	play(c, start <= 0.0, float(profile.get("blend_seconds", 0.0)))
	if start > 0.0:
		time = start                # no events fire for the skipped part (phase-matched entry)
		_apply()


## interrupt policy (presentation only - the match simulation always wins): returns {"allowed", "reason", "phase"}
## clip metadata.phases = [{name, from, to}] and metadata.interrupt = {phase_name: "interruptible" | "on_force" | "after_contact"}
func can_interrupt(force: bool = false) -> Dictionary:
	if clip == null or state != State.PLAYING:
		return {"allowed": true, "reason": "idle", "phase": ""}
	var md: Dictionary = clip.data.get("metadata", {})
	var ph := ""
	for p: Variant in md.get("phases", []):
		var pd: Dictionary = p
		if time >= float(pd["from"]) - 1e-6 and time < float(pd["to"]) - 1e-6:
			ph = String(pd["name"])
	var pol := String((md.get("interrupt", {}) as Dictionary).get(ph, "interruptible"))
	if pol == "interruptible" or force:
		return {"allowed": true, "reason": "forced by gameplay" if force and pol != "interruptible" else pol, "phase": ph}
	return {"allowed": false, "reason": pol, "phase": ph}


## jump the presentation to the start of a named phase (e.g. "recovery") without dispatching skipped events
func fast_forward_to(phase_name: String) -> bool:
	if clip == null:
		return false
	for p: Variant in (clip.data.get("metadata", {}) as Dictionary).get("phases", []):
		if String((p as Dictionary)["name"]) == phase_name:
			seek(float((p as Dictionary)["from"]))
			return true
	return false


func debug_state() -> Dictionary:
	return {"clip": clip.animation_id if clip != null else "", "t": time, "from": from_clip.animation_id if from_clip != null else "",
		"w": clampf(blend_elapsed / blend_duration, 0.0, 1.0) if from_clip != null and blend_duration > 0.0 else 1.0,
		"ground_dy": ground_dy, "state": state_name(), "serial": play_serial}


func pause() -> void:
	if state == State.PLAYING:
		state = State.PAUSED


func resume() -> void:
	if state == State.PAUSED:
		state = State.PLAYING


func stop() -> void:
	## back to the clip's first pose, no events
	time = 0.0
	cycles = 0
	from_clip = null
	state = State.STOPPED
	_apply()


func reset_to_rest() -> void:
	clip = null
	from_clip = null
	time = 0.0
	state = State.STOPPED
	for b: Variant in _touched.keys():
		character.pose.reset_bone_pose(String(b))
	_touched.clear()


func seek(t: float, dispatch: bool = false) -> void:
	if clip == null:
		return
	var nt := clampf(t, 0.0, clip.duration)
	if dispatch and nt > time:
		_fire_range(time, nt)
	time = nt
	if state == State.FINISHED and nt < clip.duration:
		state = State.PAUSED
	_apply()


func set_speed(s: float) -> void:
	speed = maxf(s, 0.0)        # reverse playback is not supported in Module 07


func _process(delta: float) -> void:
	if auto_process:
		advance(delta)


## advance by real time (seconds of wall time * speed); deterministic, independent of the render frame rate
func advance(delta: float) -> void:
	if clip == null or state != State.PLAYING:
		return
	var dt := delta * speed
	if from_clip != null:
		blend_elapsed += delta
		from_time = _wrap_or_clamp(from_clip, from_time + dt, from_clip.looping)
		if blend_elapsed >= blend_duration:
			from_clip = null
	var t1 := time + dt
	var dur := clip.duration
	if is_looping():
		while t1 >= dur and dur > 0.0:
			_fire_range(time, dur)
			t1 -= dur
			time = 0.0
			cycles += 1
			looped.emit(clip.animation_id, cycles)
			_fire_range(-1.0, 0.0)
		_fire_range(time, t1)
		time = t1
	else:
		if t1 >= dur:
			_fire_range(time, dur)
			time = dur
			state = State.FINISHED
			_apply()
			finished.emit(clip.animation_id)
			return
		_fire_range(time, t1)
		time = t1
	_apply()


static func _wrap_or_clamp(c: AnimClip, t: float, loop: bool) -> float:
	if loop and c.duration > 0.0:
		return fposmod(t, c.duration)
	return minf(t, c.duration)


func _fire_range(t0: float, t1: float) -> void:
	## events with t0 < te <= t1 (t0 = -1 selects te == 0 only when t1 == 0)
	for e: Dictionary in clip.events:
		var te := float(e["time_seconds"])
		if te > t0 + 1e-9 and te <= t1 + 1e-9:
			var eid := String(e["event_id"])
			if record_events:
				dispatched.append({"event_id": eid, "time_seconds": te, "cycle": cycles, "serial": play_serial})
			anim_event.emit(eid, te, e["payload"], e["bone_id"])
			if eid in GAMEPLAY_EVENTS:
				var key := "%s@%d" % [eid, cycles if is_looping() else 0]
				if not _gameplay_fired.has(key):
					_gameplay_fired[key] = true
					gameplay_event.emit(eid, e["payload"], play_serial)


func current_pose() -> Dictionary:
	if clip == null:
		return {"rotation": {}, "position": {}}
	var p := clip.evaluate(time)
	if from_clip != null and blend_duration > 0.0:
		var w := clampf(blend_elapsed / blend_duration, 0.0, 1.0)
		var a := from_clip.evaluate(from_time)
		p = blend_pose(a, p, w)
	return p


## linear blend of two rest-relative poses (bones missing on one side are rest = 0): no wrap, no accumulation
static func blend_pose(a: Dictionary, b: Dictionary, w: float) -> Dictionary:
	var rot := {}
	var pos := {}
	var ra: Dictionary = a["rotation"]
	var rb: Dictionary = b["rotation"]
	for k: Variant in ra.keys() + rb.keys():
		rot[k] = lerpf(float(ra.get(k, 0.0)), float(rb.get(k, 0.0)), w)
	var pa: Dictionary = a["position"]
	var pb: Dictionary = b["position"]
	for k: Variant in pa.keys() + pb.keys():
		pos[k] = (pa.get(k, Vector2.ZERO) as Vector2).lerp(pb.get(k, Vector2.ZERO) as Vector2, w)
	return {"rotation": rot, "position": pos}


func _apply() -> void:
	if character == null or character.pose == null:
		return
	var p := current_pose()
	var rot: Dictionary = p["rotation"]
	var pos: Dictionary = p["position"]
	var pc: BonePoseController = character.pose
	for b: Variant in _touched.keys():
		if not rot.has(b) and not pos.has(b):
			pc.reset_bone_pose(String(b))
	_touched.clear()
	for b: Variant in rot.keys():
		_touched[b] = true
	for b: Variant in pos.keys():
		_touched[b] = true
	for b: Variant in _touched.keys():
		pc.set_bone_pose(String(b), {"rotation": deg_to_rad(float(rot.get(b, 0.0))), "position": pos.get(b, Vector2.ZERO)})
	ground_dy = 0.0
	if ground_aware and from_clip != null:
		_ground_correct(rot, pos)


## 08D ground-aware blending: the blended pose is corrected ONLY through the visual root offset, ONLY while a crossfade runs.
## 1) no foot may penetrate its ground line (raise by the deepest penetration);
## 2) contact priority: a side that BOTH clips declare PLANTED at their current times is brought back down to the ground if the
##    blend left it floating, as long as no other foot would penetrate. The correction is a continuous function of the blended
##    pose, so it is 0 at w = 0 / w = 1 for ground-valid clips (no snap) and never accumulates (recomputed from scratch every frame).
func _ground_correct(rot: Dictionary, pos: Dictionary) -> void:
	var t0 := Time.get_ticks_usec()
	var fc := FootContacts.get_default()
	var smp := fc.sample(character)
	var pen := 0.0
	var clear_min := 1e20
	for s: String in FootContacts.SIDES:
		pen = maxf(pen, float(smp[s]["penetration_px"]))
		clear_min = minf(clear_min, float(smp[s]["clearance_px"]))
	var dy := -pen
	if pen <= 0.0 and contact_priority:
		var want := 1e20
		for s: String in FootContacts.SIDES:
			if FootContacts.declared(clip, s, time) == "PLANTED" and FootContacts.declared(from_clip, s, from_time) == "PLANTED":
				want = minf(want, float(smp[s]["clearance_px"]))
		if want < 1e19 and want > 0.0:
			dy = minf(want, clear_min)
	if absf(dy) > 1e-6:
		var pol: Dictionary = (_rig.profile.get("translation_policy", {}) as Dictionary).get("root", {})
		var r0: Vector2 = pos.get("root", Vector2.ZERO)
		var ny := r0.y + dy
		if pol.has("y_px"):
			ny = clampf(ny, float(pol["y_px"][0]), float(pol["y_px"][1]))
		ground_dy = ny - r0.y
		_touched["root"] = true
		character.pose.set_bone_pose("root", {"rotation": deg_to_rad(float(rot.get("root", 0.0))), "position": Vector2(r0.x, ny)})
		ground_dy_max = maxf(ground_dy_max, absf(ground_dy))
	correction_us = Time.get_ticks_usec() - t0


func state_name() -> String:
	return ["STOPPED", "PLAYING", "PAUSED", "FINISHED"][state]
