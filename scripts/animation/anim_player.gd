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
	if from_start:
		time = 0.0
	state = State.PLAYING
	if from_start:
		_fire_range(-1.0, 0.0)        # events at t == 0
	_apply()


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
			if record_events:
				dispatched.append({"event_id": e["event_id"], "time_seconds": te, "cycle": cycles})
			anim_event.emit(String(e["event_id"]), te, e["payload"], e["bone_id"])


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


func state_name() -> String:
	return ["STOPPED", "PLAYING", "PAUSED", "FINISHED"][state]
