class_name FootballAnimLibrary
extends RefCounted
## Module 08 runtime entry point for the Football Animation Library.
## Reads the ONE registry (assets/animations/registry/football_animation_registry.json), the action mapping and the transition
## profiles; clips come from the shared immutable AnimClipLibrary cache (parsed + validated + compiled once per process).
## Presentation only: gameplay asks for an ACTION id (or an animation id); this class never decides outcomes, positions or timing
## of the match - it only chooses the clip and HOW the switch looks (blend, ground policy, phase match).

## Module 08.1: the default is the versioned v2 registry (candidate); the Module 08 registry stays loadable for regression / comparison:
## command line user arg  --football-registry=v1  (or a res:// path)
## Module 08.2: the default is the v3 registry (Golden Six candidate on the frozen 08.1 library); --football-registry=v1 | v2 | v3 | res://...
const REGISTRY := "res://assets/animations/registry/football_animation_registry_v3.json"
const REGISTRY_V1 := "res://assets/animations/registry/football_animation_registry.json"
const REGISTRY_V2 := "res://assets/animations/registry/football_animation_registry_v2.json"
static var _default: FootballAnimLibrary = null
var support := {}            # supporting clips (v2: gk_recover) - resolvable by id, NOT part of the main library ids()

var registry := {}
var entries := {}            # animation_id -> registry entry
var action_map := {}         # ACTION_ID -> animation_id
var profiles: Array = []
var bridges := {}            # Module 08.3: "source->destination" -> baked bridge table (transition_bridges_v1.json, Golden pairs only)
var default_profile := {}
var errors: Array[String] = []


static func get_default() -> FootballAnimLibrary:
	if _default == null:
		_default = FootballAnimLibrary.new()
		var path := REGISTRY
		for a: String in OS.get_cmdline_user_args():
			if a.begins_with("--football-registry="):
				var v := a.get_slice("=", 1)
				path = REGISTRY_V1 if v == "v1" else (REGISTRY_V2 if v == "v2" else (REGISTRY if v == "v3" else v))
		_default.load_registry(path)
	return _default


static func _json(path: String) -> Variant:
	var f := FileAccess.open(path, FileAccess.READ)
	if f == null:
		return null
	return JSON.parse_string(f.get_as_text())


func load_registry(path: String) -> bool:
	var r: Variant = _json(path)
	if not r is Dictionary:
		errors.append("registry unreadable: " + path)
		return false
	registry = r
	for e: Variant in registry.get("animations", []):
		entries[String((e as Dictionary)["animation_id"])] = e
	for e: Variant in registry.get("supporting", []):
		support[String((e as Dictionary)["animation_id"])] = e
	var m: Variant = _json("res://" + String(registry.get("action_mapping", "")))
	if m is Dictionary:
		action_map = (m as Dictionary).get("mapping", {})
	var tp: Variant = _json("res://" + String(registry.get("transition_profiles", "")))
	if tp is Dictionary:
		profiles = (tp as Dictionary).get("profiles", [])
		default_profile = (tp as Dictionary).get("default", {})
	if registry.has("transition_bridges"):
		var tb: Variant = _json("res://" + String(registry["transition_bridges"]))
		if tb is Dictionary:
			bridges = (tb as Dictionary).get("transitions", {})
		else:
			errors.append("transition bridges unreadable: " + String(registry["transition_bridges"]))
	var rig := AnimRig.get_default()
	if String(registry.get("rig_signature", "")) != rig.signature:
		errors.append("registry rig_signature does not match the accepted rig")
	return errors.is_empty()


func ids() -> Array:
	return entries.keys()


func clip(animation_id: String) -> AnimClip:
	if entries.has(animation_id):
		return AnimClipLibrary.get_clip("res://" + String(entries[animation_id]["source_clip"]))
	if support.has(animation_id):
		return AnimClipLibrary.get_clip("res://" + String(support[animation_id]["source_clip"]))
	return null


func clip_for_action(action_id: String) -> AnimClip:
	return clip(String(action_map.get(action_id, "")))


static func _tok_match(tokens: String, c: AnimClip) -> bool:
	if c == null:
		return false
	var tp := String((c.data.get("metadata", {}) as Dictionary).get("transition_profile", ""))
	for t: String in tokens.split("|"):
		if t == "*" or t == c.animation_id or t == tp:
			return true
	return false


## transition profile for from -> to (first matching profile; default otherwise)
func profile_for(from_clip: AnimClip, to_clip: AnimClip) -> Dictionary:
	for p: Variant in profiles:
		var pd: Dictionary = p
		if (from_clip == null or _tok_match(String(pd["from"]), from_clip)) and _tok_match(String(pd["to"]), to_clip):
			return pd
	return default_profile


## start `animation_id` on `player` with the matching transition profile. Returns the profile used.
func play(player: AnimPlayer, animation_id: String, force := false) -> Dictionary:
	var c := clip(animation_id)
	if c == null:
		return {"error": "unknown animation " + animation_id}
	if not force and player.clip != null and not bool(player.can_interrupt(false)["allowed"]):
		return {"error": "interrupt refused by clip policy (pass force=true when the match simulation requires it)", "phase": player.can_interrupt(false)["phase"]}
	return transition(player, c)


## Module 08.3: a required Golden transition with a baked bridge table uses the contact-aware bridge (only when the player is not already
## inside a transition: an interrupted transition restarts from the actual pose through the profile crossfade); everything else keeps
## the versioned transition profile (frozen clips unchanged).
func transition(player: AnimPlayer, c: AnimClip) -> Dictionary:
	var src := player.clip if player.state != AnimPlayer.State.STOPPED else null
	var tab := bridge_table(src, c)
	if not tab.is_empty() and not player.is_transitioning() and player.state == AnimPlayer.State.PLAYING:
		var info := player.play_bridge(c, tab)
		return {"id": "golden_bridge_v1", "bridge": String(tab.get("transition_id", "")), "entry": info}
	var p := profile_for(src, c)
	var prof := profile_args(p, player.clip != null)
	player.play_with_profile(c, prof)
	return p


func bridge_table(from_clip: AnimClip, to_clip: AnimClip) -> Dictionary:
	if from_clip == null or to_clip == null:
		return {}
	return bridges.get("%s->%s" % [from_clip.animation_id, to_clip.animation_id], {})


## profile entry -> AnimPlayer.play_with_profile arguments. Module 08.2 opt-in keys (Golden transition profiles only): blend_curve,
## dest_window (destination start chosen inside [a, b] s by leg-pose match), ground_policy "ground_aware_v3" (continuous correction)
static func profile_args(p: Dictionary, has_source: bool) -> Dictionary:
	var gp := String(p.get("ground_policy", "ground_aware"))
	var o := {"blend_seconds": float(p.get("blend_seconds", 0.15)) if has_source else 0.0,
		"ground_aware": gp == "ground_aware" or gp == "ground_aware_v3", "phase_match": bool(p.get("phase_match", false))}
	if p.has("blend_curve"):
		o["blend_curve"] = String(p["blend_curve"])
	if p.has("dest_window"):
		o["dest_window"] = p["dest_window"]
	if gp == "ground_aware_v3":
		o["ground_v3"] = true
	if bool(p.get("phase_sync", false)):
		o["phase_sync"] = true
	return o


func play_action(player: AnimPlayer, action_id: String, force := false) -> Dictionary:
	return play(player, String(action_map.get(action_id, "")), force)
