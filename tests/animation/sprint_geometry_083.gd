extends SceneTree
## Module 08.3 - Sprint geometry localization (spec s35). Same metric as AnimValidator.geometry (signed area ratio deformed / rest,
## all triangles of the 7 skinned parts, rest cache taken at the rest pose) sampled at 240 Hz over one cycle of a clip.
## Records per sample the min ratio + worst triangle, and for the global worst triangle: vertex ids, rest / deformed positions, UVs,
## bone weights, the joint angles of the leg chain, so the Python side can classify it (visible texture / transparent padding).
##   godot --headless -s res://tests/animation/sprint_geometry_083.gd -- --clip=res://...json --out=res://...json [--hz=240]

const SCENE := "res://scenes/characters/MeshBaseCharacterWeighted_v3.tscn"
var clip_path := "res://assets/animations/football_v3/locomotion/sprint.json"
var out_path := "res://tests/animation/results/m083/sprint_geometry.json"
var hz := 240.0


func _initialize() -> void:
	for a: String in OS.get_cmdline_user_args():
		if a.begins_with("--clip="):
			clip_path = a.substr(7)
		elif a.begins_with("--out="):
			out_path = a.substr(6)
		elif a.begins_with("--hz="):
			hz = float(a.substr(5))
	_run.call_deferred()


func _run() -> void:
	var host := Node2D.new()
	root.add_child(host)
	var c: MeshCharacter = (load(SCENE) as PackedScene).instantiate()
	host.add_child(c)
	if c.pose == null:
		c.build_character()
	var rig := AnimRig.get_default()
	var p := AnimPlayer.new()
	p.auto_process = false
	host.add_child(p)
	p.setup(c, rig)
	var clip: AnimClip = AnimClipLibrary.get_clip(clip_path)
	var cache := {}
	c.pose.reset_all_bones()
	AnimValidator.geometry(c, cache)
	p.play(clip)
	var n := int(round(clip.duration * hz))
	var samples := []
	var worst := {"area_ratio": 1e9}
	var below := {}
	for k in n + 1:
		var t := minf(float(k) / hz, clip.duration)
		p.seek(t)
		var g := AnimValidator.geometry(c, cache)
		var wt: Dictionary = g["worst_triangle"]
		samples.append({"t": snappedf(t, 0.00001), "min_area_ratio": float(g["min_area_ratio"]), "inverted": int(g["inverted"]),
			"degenerate": int(g["degenerate"]), "part": wt.get("part", ""), "triangle": wt.get("triangle", -1)})
		# every triangle under 0.03 at this sample (part:index -> min ratio, first / last time)
		for part_id: String in ["neck", "torso", "arm_near", "arm_far", "pelvis", "leg_near", "leg_far"]:
			var pg: Polygon2D = c.mesh_builder.get_mesh_renderer(part_id)
			if pg == null:
				continue
			var v := MeshDebugRenderer.deformed_character_vertices(c, pg)
			var rv: PackedVector2Array = cache[part_id]["v"]
			var tri: PackedInt32Array = cache[part_id]["tri"]
			for i in range(0, tri.size(), 3):
				var a0 := (rv[tri[i + 1]] - rv[tri[i]]).cross(rv[tri[i + 2]] - rv[tri[i]])
				if absf(a0) <= 1e-9:
					continue
				var r := (v[tri[i + 1]] - v[tri[i]]).cross(v[tri[i + 2]] - v[tri[i]]) / a0
				if r < 0.03:
					var key := "%s:%d" % [part_id, i / 3]
					var e: Dictionary = below.get(key, {"min": 1e9, "first": t, "last": t, "samples": 0})
					e["min"] = minf(float(e["min"]), r)
					e["last"] = t
					e["samples"] = int(e["samples"]) + 1
					below[key] = e
		if float(g["min_area_ratio"]) < float(worst["area_ratio"]):
			worst = {"area_ratio": float(g["min_area_ratio"]), "t": t, "part": wt.get("part", ""), "triangle": int(wt.get("triangle", -1)),
				"rotation": clip.evaluate(t)["rotation"]}
	# details of the worst triangle at its worst time
	p.seek(float(worst["t"]))
	var pg: Polygon2D = c.mesh_builder.get_mesh_renderer(String(worst["part"]))
	var v := MeshDebugRenderer.deformed_character_vertices(c, pg)
	var tri: PackedInt32Array = cache[String(worst["part"])]["tri"]
	var ti := int(worst["triangle"]) * 3
	var ids := [tri[ti], tri[ti + 1], tri[ti + 2]]
	var verts := []
	for vid: int in ids:
		var bw := {}
		for b in pg.get_bone_count():
			var w := pg.get_bone_weights(b)[vid]
			if w > 0.0:
				bw[String(pg.get_bone_path(b)).get_file()] = snappedf(w, 0.0001)
		var rest: Vector2 = cache[String(worst["part"])]["v"][vid]
		verts.append({"id": vid, "rest": [rest.x, rest.y], "deformed": [v[vid].x, v[vid].y], "uv": [pg.uv[vid].x, pg.uv[vid].y], "bone_weights": bw})
	worst["vertices"] = verts
	worst["texture"] = pg.texture.resource_path if pg.texture != null else ""
	worst["texture_size"] = [pg.texture.get_width(), pg.texture.get_height()] if pg.texture != null else []
	var rot: Dictionary = worst["rotation"]
	worst["leg_angles_deg"] = {}
	for b: String in ["root", "pelvis", "thigh_near", "shin_near", "foot_near", "thigh_far", "shin_far", "foot_far"]:
		worst["leg_angles_deg"][b] = rot.get(b, 0.0)
	worst["production_class"] = String(rig.classify_pose(rot)["class"])
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(out_path.get_base_dir()))
	var f := FileAccess.open(out_path, FileAccess.WRITE)
	f.store_string(JSON.stringify({"clip": clip_path, "hz": hz, "metric": "AnimValidator.geometry (signed area ratio, all triangles of the 7 skinned parts, rest cache at the rest pose)",
		"worst": worst, "triangles_below_0_03": below, "samples": samples}, " "))
	f.close()
	print("[sprint_geometry] worst %.4f at t=%.4f %s#%d, triangles < 0.03: %d" % [worst["area_ratio"], worst["t"], worst["part"], worst["triangle"], below.size()])
	quit(0)
