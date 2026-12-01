class_name AnimExporter
extends RefCounted
## Module 07 - export a canonical clip to a Godot Animation resource (generated artefact, never edited by hand:
## the canonical JSON stays the single editable source).
## Representation: one value track per Bone2D (ALL 22 bones, so undeclared tracks are explicit rest values)
## on property "rotation" = rest_rotation + delta (absolute, radians); root "position" = rest_origin + offset.
## Godot value tracks cannot express "smooth" (zero-tangent cubic) or "step then jump" exactly with one key per
## canonical key, so tracks are BAKED: every canonical key time + a uniform grid of bake_fps samples, linear
## interpolation between samples. Playback parity vs the canonical evaluator is measured by the tests (E41).
## Events: one method track PER EVENT on node "AnimEventSink" calling on_anim_event(event_id, time_seconds, payload, bone_id)
## (a track holds one key per time and several events may share a time).

const SINK := "AnimEventSink"


static func to_animation(clip: AnimClip, ch: RiggedCharacter, bake_fps: int = 120) -> Animation:
	var rig := AnimRig.get_default()
	var a := Animation.new()
	a.length = clip.duration
	a.loop_mode = Animation.LOOP_LINEAR if clip.looping else Animation.LOOP_NONE
	var times := {}
	var n := int(ceil(clip.duration * float(bake_fps) - 1e-9))
	for i in n + 1:
		times[minf(float(i) / float(bake_fps), clip.duration)] = true
	for trk: Dictionary in clip.rot_tracks + clip.pos_tracks:
		for t: float in (trk["times"] as PackedFloat64Array):
			if t >= 0.0 and t <= clip.duration:
				times[t] = true
				if t > 2e-4:
					times[t - 1e-4] = true      # sample just before every key: step segments hold their value until the jump
	var ts: Array = times.keys()
	ts.sort()
	for b: String in rig.bones:
		var bone := ch.get_bone(b)
		var path := NodePath(String(ch.get_path_to(bone)) + ":rotation")
		var ti := a.add_track(Animation.TYPE_VALUE)
		a.track_set_path(ti, path)
		a.value_track_set_update_mode(ti, Animation.UPDATE_CONTINUOUS)
		a.track_set_interpolation_type(ti, Animation.INTERPOLATION_LINEAR)
		var trk := _find(clip.rot_tracks, b)
		for t: float in ts:
			var d := AnimClip.eval_scalar(trk, t) if not trk.is_empty() else 0.0
			a.track_insert_key(ti, t, float(rig.rest_rot[b]) + deg_to_rad(d))
	for trk: Dictionary in clip.pos_tracks:
		var b := String(trk["bone"])
		var bone := ch.get_bone(b)
		var ti := a.add_track(Animation.TYPE_VALUE)
		a.track_set_path(ti, NodePath(String(ch.get_path_to(bone)) + ":position"))
		a.value_track_set_update_mode(ti, Animation.UPDATE_CONTINUOUS)
		a.track_set_interpolation_type(ti, Animation.INTERPOLATION_LINEAR)
		for t: float in ts:
			a.track_insert_key(ti, t, (rig.rest_pos[b] as Vector2) + AnimClip.eval_vec(trk, t))
	# one method track per event: a Godot track keeps a single key per time, and several events may share a time
	for e: Dictionary in clip.events:
		var mi := a.add_track(Animation.TYPE_METHOD)
		a.track_set_path(mi, NodePath(SINK))
		a.track_insert_key(mi, float(e["time_seconds"]), {"method": "on_anim_event",
			"args": [e["event_id"], float(e["time_seconds"]), e["payload"], e["bone_id"]]})
	a.set_meta("source_animation_id", clip.animation_id)
	a.set_meta("source_rig_signature", String(clip.data.get("rig_signature", "")))
	a.set_meta("bake_fps", bake_fps)
	a.set_meta("generated", "AnimExporter - do not edit; regenerate from the canonical JSON")
	return a


static func _find(tracks: Array, bone: String) -> Dictionary:
	for t: Dictionary in tracks:
		if String(t["bone"]) == bone:
			return t
	return {}


static func export_file(clip: AnimClip, ch: RiggedCharacter, out_path: String, bake_fps: int = 120) -> Error:
	var a := to_animation(clip, ch, bake_fps)
	return ResourceSaver.save(a, out_path)
