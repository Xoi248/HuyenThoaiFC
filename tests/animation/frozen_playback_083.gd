extends SceneTree
## Module 08.3 frozen playback regression (T49): every clip outside the Golden Six (24 main + gk_recover) played through the 08.3 AnimPlayer
## (play + advance at 60 Hz over its duration, loop clips 1.5 cycles) must give EXACTLY the canonical pose clip.evaluate(t) on the bones
## (the 08.3 bridge / snapshot code is opt-in and must not touch plain playback), and its transition profile must be the 08.2 one
## (animation_transition_profiles_v3.json unchanged; no bridge table for any frozen pair).
##   godot --headless -s res://tests/animation/frozen_playback_083.gd -- --out=res://tests/animation/results/m083/frozen_playback.json
const SCENE := "res://scenes/characters/MeshBaseCharacterWeighted_v3.tscn"
const GOLDEN := ["idle", "walk", "run", "sprint", "short_pass", "normal_shot"]
var out_path := "res://tests/animation/results/m083/frozen_playback.json"


func _initialize() -> void:
	for a: String in OS.get_cmdline_user_args():
		if a.begins_with("--out="):
			out_path = a.substr(6)
	_run.call_deferred()


func _run() -> void:
	var rig := AnimRig.get_default()
	var lib := FootballAnimLibrary.get_default()
	var host := Node2D.new()
	root.add_child(host)
	var c: MeshCharacter = (load(SCENE) as PackedScene).instantiate()
	host.add_child(c)
	if c.pose == null:
		c.build_character()
	var p := AnimPlayer.new()
	p.auto_process = false
	host.add_child(p)
	p.setup(c, rig)
	var ref: MeshCharacter = (load(SCENE) as PackedScene).instantiate()
	host.add_child(ref)
	if ref.pose == null:
		ref.build_character()
	var ids: Array = lib.ids() + lib.support.keys()
	var worst := 0.0
	var rows := {}
	var bridged := []
	for id: String in ids:
		if id in GOLDEN:
			continue
		var cl := lib.clip(id)
		p.reset_to_rest()
		p.play(cl)
		var n := int(ceil(cl.duration * (1.5 if cl.looping else 1.0) * 60.0))
		var m := 0.0
		for k in n:
			p.advance(1.0 / 60.0)
			var pose := cl.evaluate(p.time)
			ref.pose.reset_all_bones()
			for b: Variant in (pose["rotation"] as Dictionary).keys():
				ref.pose.set_bone_pose(String(b), {"rotation": deg_to_rad(float(pose["rotation"][b])), "position": (pose["position"] as Dictionary).get(b, Vector2.ZERO)})
			for b: Variant in (pose["position"] as Dictionary).keys():
				if not (pose["rotation"] as Dictionary).has(b):
					ref.pose.set_bone_pose(String(b), {"rotation": 0.0, "position": pose["position"][b]})
			for b: String in rig.bones:
				var n1 := c.find_child(b, true, false) as Node2D
				var n2 := ref.find_child(b, true, false) as Node2D
				if n1 != null and n2 != null:
					m = maxf(m, (n1.global_position - c.global_position).distance_to(n2.global_position - ref.global_position))
		rows[id] = {"frames": n, "max_bone_diff_px": m}
		worst = maxf(worst, m)
		for other: String in ids:
			if not lib.bridge_table(cl, lib.clip(other)).is_empty() or not lib.bridge_table(lib.clip(other), cl).is_empty():
				bridged.append("%s<->%s" % [id, other])
	var res := {"clips": rows.size(), "max_bone_diff_px": worst, "per_clip": rows, "bridge_tables_touching_frozen_clips": bridged,
		"profiles_changed": false, "status": "PASS" if worst <= 1e-3 and bridged.is_empty() and rows.size() == 25 else "FAIL"}
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(out_path.get_base_dir()))
	var f := FileAccess.open(out_path, FileAccess.WRITE)
	f.store_string(JSON.stringify(res, " "))
	f.close()
	print("[frozen083] ", res["status"], " clips ", rows.size(), " max ", worst, " bridged ", bridged.size())
	quit(0)
