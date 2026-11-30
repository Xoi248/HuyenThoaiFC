extends SceneTree
## Module 03 automated tests 01–11 inside Godot (headless OK; no rendering needed).
## Run (after one import pass):
##   godot --headless --path . --import
##   godot --headless --path . -s res://tests/character_assembly/run_assembly_tests.gd
## Writes res://tests/character_assembly/results/godot_test_results.json and exits with code 0 (all pass) / 1.

const DEF := "res://assets/characters/base/metadata/character_definition.json"
const OUT := "res://tests/character_assembly/results/godot_test_results.json"
const EPS := 0.001

var results: Array = []
var fail_count := 0


func _initialize() -> void:
	_run.call_deferred()


func _record(id: String, name: String, passed: bool, details: Variant) -> void:
	results.append({"id": id, "name": name, "status": "PASS" if passed else "FAIL", "details": details})
	if not passed:
		fail_count += 1
	print("[%s] %s %s" % ["PASS" if passed else "FAIL", id, name])
	if not passed:
		print("       ", details)


func _new_assembler() -> CharacterAssembler:
	var a := CharacterAssembler.new()
	a.build_on_ready = false
	root.add_child(a)
	a.load_definition(DEF)
	a.build_character()
	return a


func _free(a: CharacterAssembler) -> void:
	root.remove_child(a)
	a.free()


func _rel(a: CharacterAssembler, n: Node2D) -> Transform2D:
	return a.get_global_transform().affine_inverse() * n.get_global_transform()


func _effective_z(n: CanvasItem) -> int:
	var z := 0
	var c: Node = n
	while c != null and c is CanvasItem:
		var ci := c as CanvasItem
		z += ci.z_index
		if not ci.z_as_relative:
			break
		c = c.get_parent()
	return z


func _run() -> void:
	print("Godot ", Engine.get_version_info()["string"])
	# ---- 00 scenes load + instantiate inside the real SceneTree
	var scene_res := {}
	for sp: String in ["res://scenes/characters/BaseCharacter.tscn", "res://scenes/characters/CharacterAssemblyPreview.tscn",
			"res://scenes/characters/CharacterMultiInstanceTest.tscn"]:
		var ps := load(sp) as PackedScene
		var r := {"loaded": ps != null}
		if ps != null:
			var inst := ps.instantiate()
			r["instantiated"] = inst != null
			if inst != null:
				root.add_child(inst)
				await process_frame
				var asm := inst as CharacterAssembler
				if asm == null:
					var found := inst.find_children("*", "CharacterAssembler", true, false)
					r["assemblers_found"] = found.size()
					if not found.is_empty():
						asm = found[0] as CharacterAssembler
				if asm != null:
					r["parts_built"] = asm.parts.size()
					r["validate_assembly"] = asm.validate_assembly()["passed"]
				root.remove_child(inst)
				inst.free()
		scene_res[sp.get_file()] = r
	var scenes_ok := true
	for r: Dictionary in scene_res.values():
		if not r.get("instantiated", false) or r.get("parts_built", 10) != 10 or not r.get("validate_assembly", true):
			scenes_ok = false
	_record("T00", "Scenes load and instantiate", scenes_ok, scene_res)
	CharacterAssembler.clear_texture_cache()

	var d := CharacterDefinition.load_from_file(DEF)

	# ---- 01 definition validation (+ negative cases)
	var neg := {}
	var missing := CharacterDefinition.load_from_file("res://does/not/exist.json")
	neg["missing_file_rejected"] = not missing.is_valid()
	var bad := CharacterDefinition.new()
	bad.data = d.data.duplicate(true)
	(bad.data["parts"] as Array).append((bad.data["parts"] as Array)[0].duplicate(true))
	bad._validate_and_cache()
	neg["duplicate_id_rejected"] = not bad.is_valid()
	var bad2 := CharacterDefinition.new()
	bad2.data = d.data.duplicate(true)
	bad2.data.erase("character_origin")
	bad2._validate_and_cache()
	neg["missing_key_rejected"] = not bad2.is_valid()
	_record("T01", "Definition validation", d.is_valid() and neg.values().all(func(v: bool) -> bool: return v),
		{"errors": d.errors, "negative_cases": neg, "parts": d.parts.size()})

	# ---- 02 texture existence
	var missing_tex: Array = []
	for p: Dictionary in d.parts:
		if CharacterAssembler._load_texture(String(p["texture_path"])) == null:
			missing_tex.append(p["texture_path"])
	_record("T02", "Texture existence", missing_tex.is_empty(), {"missing": missing_tex,
		"imported": d.parts.all(func(p: Dictionary) -> bool: return ResourceLoader.exists(String(p["texture_path"])))})

	# ---- 03 dimensions
	var dim_err: Array = []
	for p: Dictionary in d.parts:
		var t := CharacterAssembler._load_texture(String(p["texture_path"]))
		if t != null and Vector2(t.get_width(), t.get_height()) != CharacterDefinition.vec2(p["texture_size"]):
			dim_err.append([p["id"], t.get_size(), p["texture_size"]])
	_record("T03", "Texture dimensions", dim_err.is_empty(), {"mismatch": dim_err})

	# ---- 04 coordinate conversion
	var rng := RandomNumberGenerator.new()
	rng.seed = 3
	var max_err := 0.0
	for i in 1000:
		var o := Vector2(rng.randf_range(0, 1254), rng.randf_range(0, 1254))
		var off := Vector2(rng.randf_range(0, 1254), rng.randf_range(0, 1254))
		var pt := Vector2(rng.randf_range(-2000, 2000), rng.randf_range(-2000, 2000)) + Vector2(0.37, 0.61)
		max_err = maxf(max_err, CoordinateConverter.character_to_source(CoordinateConverter.source_to_character(pt, o), o).distance_to(pt))
		max_err = maxf(max_err, CoordinateConverter.source_to_texture(CoordinateConverter.texture_to_source(pt, off), off).distance_to(pt))
		max_err = maxf(max_err, CoordinateConverter.character_to_texture(CoordinateConverter.texture_to_character(pt, off, o), off, o).distance_to(pt))
	var origin_ok := CoordinateConverter.source_to_character(d.origin, d.origin) == Vector2.ZERO
	_record("T04", "Coordinate conversion", max_err < 0.01 and origin_ok,
		{"max_round_trip_error_px": max_err, "note": "Vector2 is float32 in Godot; Python float64 test max err < 1e-9"})

	# ---- 05 assembly position
	var a := _new_assembler()
	var pos_err: Array = []
	for p: CharacterPart in a.parts.values():
		var expected := CoordinateConverter.texture_to_character(Vector2.ZERO, p.source_offset, d.origin)
		var got := _rel(a, p.node).origin
		if got.distance_to(expected) > EPS:
			pos_err.append([p.id, got, expected])
	var va := a.validate_assembly()
	_record("T05", "Assembly position", pos_err.is_empty() and va["passed"] and a.parts.size() == 10,
		{"errors": pos_err, "validate_assembly": va["errors"], "built_errors": a.last_errors})

	# ---- 06 layer order
	var eff: Array = []
	for p: CharacterPart in a.parts.values():
		eff.append([_effective_z(p.node), p.id])
	eff.sort_custom(func(x: Array, y: Array) -> bool: return x[0] < y[0])
	var eff_order := PackedStringArray()
	var zs := {}
	for e: Array in eff:
		eff_order.append(e[1])
		zs[e[0]] = true
	_record("T06", "Layer order", eff_order == d.layer_order and zs.size() == 10,
		{"effective_order": eff_order, "definition": d.layer_order})

	# ---- 07 rest pose reset (no drift after 200 random pose/reset cycles)
	var drift := 0.0
	for cycle in 200:
		for p: CharacterPart in a.parts.values():
			a.set_part_transform(p.id, Transform2D(rng.randf_range(-1, 1), Vector2(rng.randf_range(0.5, 2), rng.randf_range(0.5, 2)),
				0.0, Vector2(rng.randf_range(-50, 50), rng.randf_range(-50, 50))) * p.node.transform)
		for gid: String in a.groups.keys():
			if gid != "VisualRoot":
				a.set_group_transform(gid, Transform2D(rng.randf_range(-0.6, 0.6), Vector2(rng.randf_range(0.7, 1.4), rng.randf_range(0.7, 1.4)),
					0.0, Vector2(rng.randf_range(-20, 20), rng.randf_range(-20, 20))))
		a.set_visual_height(rng.randf_range(32, 512))
		a.reset_to_rest_pose()
		a.set_native_size()
	for p: CharacterPart in a.parts.values():
		drift = maxf(drift, p.node.transform.origin.distance_to(p.rest_transform.origin))
		drift = maxf(drift, (p.node.transform.x - p.rest_transform.x).length() + (p.node.transform.y - p.rest_transform.y).length())
	var groups_identity := true
	for gid: String in a.groups.keys():
		if gid != "VisualRoot" and (a.groups[gid] as Node2D).transform != Transform2D.IDENTITY:
			groups_identity = false
	_record("T07", "Rest pose reset", drift == 0.0 and groups_identity and a.validate_assembly()["passed"],
		{"max_drift": drift, "groups_identity": groups_identity})

	# ---- 08 rebuild: 20 build/clear cycles, node counts, duplicates, dangling references
	var rebuild_ok := true
	var info: Array = []
	var old_ids: Array = []
	for i in 20:
		for p: CharacterPart in a.parts.values():
			old_ids.append(p.node.get_instance_id())
		a.clear_character()
		if a.get_child_count() != 0 or not a.parts.is_empty() or not a.groups.is_empty():
			rebuild_ok = false
		a.build_character()
		var vr := 0
		for c: Node in a.get_children():
			if c.name == "VisualRoot":
				vr += 1
		var sprites := a.find_children("*", "Sprite2D", true, false).size()
		var nodes := a.find_children("*", "", true, false).size()
		var names := {}
		var dup := false
		for n: Node in a.find_children("*", "", true, false):
			if names.has(n.get_path()):
				dup = true
			names[n.get_path()] = true
		var invalid_refs := 0
		for p: CharacterPart in a.parts.values():
			if not is_instance_valid(p.node) or not p.node.is_inside_tree() or p.texture == null:
				invalid_refs += 1
		var cycle := {"visual_roots": vr, "sprites": sprites, "nodes": nodes, "parts": a.parts.size(),
			"duplicate_paths": dup, "invalid_refs": invalid_refs, "last_errors": a.last_errors.size()}
		info.append(cycle)
		# 1 VisualRoot + 1 DebugRoot + 7 groups + 10 sprites = 19 nodes below the root
		if vr != 1 or sprites != 10 or nodes != 19 or a.parts.size() != 10 or dup or invalid_refs > 0 or not a.last_errors.is_empty():
			rebuild_ok = false
	var freed_old := 0
	for oid: int in old_ids:
		if not is_instance_id_valid(oid):
			freed_old += 1
	_record("T08", "Rebuild character (20 cycles)", rebuild_ok and freed_old == old_ids.size() and a.validate_assembly()["passed"],
		{"cycles": info.size(), "last_cycle": info[-1], "all_cycles_ok": rebuild_ok,
		"old_sprites_freed": "%d/%d" % [freed_old, old_ids.size()], "texture_cache_entries": CharacterAssembler.texture_cache_size()})

	# ---- 09 group transforms
	var before := {}
	for p: CharacterPart in a.parts.values():
		before[p.id] = _rel(a, p.node).origin
	var expect_move := {
		"UpperBodyGroup": ["head", "neck", "torso", "arm_near", "arm_far"],
		"HeadGroup": ["head"],
		"NearLegGroup": ["leg_near", "boot_near"],
		"FarLegGroup": ["leg_far", "boot_far"],
		"PelvisGroup": ["pelvis"],
		"NearArmGroup": ["arm_near"],
		"FarArmGroup": ["arm_far"],
	}
	var group_err: Array = []
	var follow_err: Array = []
	var probes: Array = [Transform2D(0.0, Vector2(0, 10)), Transform2D(0.35, Vector2(1.25, 0.8), 0.0, Vector2(-7, 4))]
	for gid: String in expect_move.keys():
		for gt: Transform2D in probes:
			a.reset_to_rest_pose()
			a.set_group_transform(gid, gt)
			for p: CharacterPart in a.parts.values():
				var now := _rel(a, p.node).origin
				var moved := now.distance_to(before[p.id]) > EPS
				if moved != ((expect_move[gid] as Array).has(p.id)):
					group_err.append([gid, p.id, "moved" if moved else "not moved"])
				if (expect_move[gid] as Array).has(p.id):
					# child must follow exactly: group transform applied once to its rest position (no second source_offset)
					# all other groups are identity and VisualRoot scale is 1 here -> expected = group * rest
					var expected: Vector2 = gt * p.rest_transform.origin
					if now.distance_to(expected) > EPS:
						follow_err.append([gid, p.id, now, expected])
	a.reset_to_rest_pose()
	var back := true
	for p: CharacterPart in a.parts.values():
		if _rel(a, p.node).origin.distance_to(before[p.id]) > EPS:
			back = false
	_record("T09", "Group transform", group_err.is_empty() and follow_err.is_empty() and back,
		{"unexpected": group_err, "follow_errors": follow_err, "reset_back_to_rest": back, "probes": probes.size()})

	# ---- 10 instance independence: 22 instances, change one, others must stay at rest
	var crowd: Array[CharacterAssembler] = []
	for i in 22:
		crowd.append(_new_assembler())
	var victim := crowd[5]
	victim.set_part_transform("head", Transform2D(0.5, Vector2(1.5, 1.5), 0.0, Vector2(30, 30)))
	victim.set_part_visibility("arm_near", false)
	victim.set_group_transform("UpperBodyGroup", Transform2D(0.2, Vector2(0, 12)))
	victim.set_visual_height(96.0)
	victim.position = Vector2(300, 0)
	var changed_others: Array = []
	var shared := true
	for i in crowd.size():
		var c := crowd[i]
		if c == victim:
			continue
		var ok: bool = c.get_visual_scale() == 1.0 and c.position == Vector2.ZERO and c.validate_assembly()["passed"]
		for p: CharacterPart in c.parts.values():
			if not p.is_at_rest() or not p.node.visible:
				ok = false
			if p.texture != victim.get_part(p.id).texture:
				shared = false
		for gid: String in c.groups.keys():
			if gid != "VisualRoot" and (c.groups[gid] as Node2D).transform != Transform2D.IDENTITY:
				ok = false
		if not ok:
			changed_others.append(i)
	var victim_changed := not victim.get_part("head").is_at_rest() and not victim.get_part("arm_near").node.visible
	var tex_cache := CharacterAssembler.texture_cache_size()
	for c: CharacterAssembler in crowd:
		_free(c)
	_record("T10", "Instance independence (22 instances)", changed_others.is_empty() and victim_changed and shared and tex_cache == 10,
		{"instances": 22, "others_changed": changed_others, "victim_changed": victim_changed,
		"textures_shared_same_object": shared, "texture_cache_entries": tex_cache})

	# ---- 11 gameplay scaling
	var scale_err: Array = []
	for h: float in [64.0, 96.0, 128.0, 192.0, 256.0]:
		a.set_visual_height(h)
		var bb := a.get_character_bounds()
		var top := -bb.position.y      # texture rect bounds include transparent padding -> use definition bounds
		var s := a.get_visual_scale()
		var top_def := d.height_above_ground * s
		var root_ok := a.get_part("boot_near") != null and a.position == Vector2.ZERO
		if absf(top_def - h) > 1e-3 or not root_ok or absf(a.visual_root.scale.x - a.visual_root.scale.y) > 0.0:
			scale_err.append([h, top_def, top])
	a.set_native_size()
	_record("T11", "Gameplay scaling", scale_err.is_empty(),
		{"errors": scale_err, "note": "origin stays (0,0) -> feet on ground; height measured with definition silhouette (alpha) bounds"})

	results.append({"id": "T12", "name": "Actual Godot rendering validation", "status": "SEE render_validation.gd",
		"details": "needs a rendering context: run tests/character_assembly/render_validation.gd (not --headless)"})
	_free(a)

	var out := {"godot_version": Engine.get_version_info()["string"], "renderer": RenderingServer.get_current_rendering_method(),
		"passed": fail_count == 0, "fail_count": fail_count, "tests": results}
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path("res://tests/character_assembly/results"))
	var f := FileAccess.open(OUT, FileAccess.WRITE)
	f.store_string(JSON.stringify(out, "  "))
	f.close()
	print("wrote ", OUT, "  fails=", fail_count)
	quit(0 if fail_count == 0 else 1)
