extends SceneTree
## Module 05 Godot runtime tests (headless): M01-M05, M09-M16 (runtime arrays), M18, M19, M25, M26, M27 and the
## data part of M20 (CPU skinning of a single-bone mesh == rigid sprite transform).
##   godot --headless --path . -s res://tests/auto_mesh/run_mesh_tests.gd

var CDEF := "res://assets/characters/base/metadata/character_definition.json"
const SDEF := "res://assets/characters/base/metadata/skeleton_definition.json"
var MDEF := "res://assets/characters/base/metadata/mesh_definition.json"
var OUT := "res://tests/auto_mesh/results/godot_mesh_test_results.json"
const TOL := 0.01

var results: Array = []
var fails := 0


func _initialize() -> void:
	_run.call_deferred()


func _rec(id: String, name: String, ok: bool, det: Variant) -> void:
	results.append({"id": id, "name": name, "status": "PASS" if ok else "FAIL", "details": det})
	if not ok:
		fails += 1
	print("[%s] %s %s" % ["PASS" if ok else "FAIL", id, name])
	if not ok:
		print("     ", JSON.stringify(det).left(1500))


func _mesh(parent: Node = null, mode: String = "mesh_bound_single") -> MeshCharacter:
	var c := MeshTestConfig.make_mesh_character(mode)
	c.build_on_ready = false
	(parent if parent != null else root).add_child(c)
	c.load_definition(CDEF)
	c.build_character()
	return c


func _free(n: Node) -> void:
	n.get_parent().remove_child(n)
	n.free()


func _deformed(c: MeshCharacter) -> Dictionary:
	var out := {}
	for pid: String in c.mesh_builder.definition.meshes.keys():
		out[pid] = MeshDebugRenderer.deformed_character_vertices(c, c.mesh_builder.get_mesh_renderer(pid))
	return out


func _max_diff(a: PackedVector2Array, b: PackedVector2Array) -> float:
	var m := 0.0
	for i in a.size():
		m = maxf(m, a[i].distance_to(b[i]))
	return m


func _run() -> void:
	print("Godot ", Engine.get_version_info()["string"])
	MeshTestConfig.init_from_args()
	CDEF = MeshTestConfig.cdef
	MDEF = MeshTestConfig.mdef
	OUT = MeshTestConfig.results + "godot_mesh_test_results.json"
	print("mesh set ", MeshTestConfig.set_id, " ", MDEF)
	# M00 new scenes load + build in the real SceneTree
	var sres := {}
	var sok := true
	var scene_list := ["res://scenes/characters/MeshBaseCharacter.tscn", "res://scenes/characters/AutoMeshPreview.tscn",
			"res://scenes/characters/MeshMultiInstanceTest.tscn"]
	if MeshTestConfig.set_id == "v1_1":
		scene_list.append("res://scenes/characters/MeshBaseCharacter_v1_1.tscn")
	if MeshTestConfig.set_id == "v1_2":
		scene_list.append("res://scenes/characters/MeshBaseCharacterWeighted_v2.tscn")
	if MeshTestConfig.set_id == "v1_3":
		scene_list.append("res://scenes/characters/MeshBaseCharacterWeighted_v3.tscn")
	for sp: String in scene_list:
		var ps := load(sp) as PackedScene
		var inf := {"loaded": ps != null}
		if ps != null:
			var inst := ps.instantiate()
			root.add_child(inst)
			await process_frame
			var chars := inst.find_children("*", "MeshCharacter", true, false)
			if inst is MeshCharacter:
				chars.append(inst)
			var valid := 0
			for mc: Node in chars:
				var m := mc as MeshCharacter
				if m.mesh_builder != null and m.mesh_builder.validate_renderer(m)["passed"] and int(m.mesh_builder.validate_renderer(m)["mesh_parts"]) == 7:
					valid += 1
			inf["mesh_characters"] = chars.size()
			inf["valid"] = valid
			sok = sok and chars.size() > 0 and valid == chars.size()
			root.remove_child(inst)
			inst.free()
		else:
			sok = false
		sres[sp.get_file()] = inf
	_rec("M00", "Module 05 scenes load and build", sok, sres)
	MeshDefinition.clear_cache()
	var md := MeshDefinition.load_from_file(MDEF)
	var cd := CharacterDefinition.load_from_file(CDEF)
	var sd := SkeletonDefinition.load_from_file(SDEF)

	# M01 definition validation (+ negative cases)
	var neg := {}
	var bad := MeshDefinition.new()
	bad.data = md.data.duplicate(true)
	var bm: Dictionary = (bad.data["meshes"] as Dictionary)["arm_near"]
	(bm["uv_coordinates"] as Array).pop_back()
	bad.validate()
	neg["uv_length_mismatch_rejected"] = not bad.is_valid()
	var bad2 := MeshDefinition.new()
	bad2.data = md.data.duplicate(true)
	var bm2: Dictionary = (bad2.data["meshes"] as Dictionary)["pelvis"]
	(bm2["triangle_indices"] as Array)[5] = 99999
	bad2.validate()
	neg["out_of_range_index_rejected"] = not bad2.is_valid()
	var bad3 := MeshDefinition.new()
	bad3.data = md.data.duplicate(true)
	bad3.data.erase("uv_convention")
	bad3.validate()
	neg["missing_key_rejected"] = not bad3.is_valid()
	var all_neg := true
	for v: bool in neg.values():
		all_neg = all_neg and v
	_rec("M01", "Mesh definition validation", md.is_valid() and all_neg, {"errors": md.errors, "negative_cases": neg, "meshes": md.meshes.size()})

	# M02 texture hash consistency (mesh definition vs character definition vs file on disk)
	var hash_err: Array = []
	for pid: String in md.meshes.keys():
		var m: Dictionary = md.meshes[pid]
		var on_disk := FileAccess.get_sha256(String(m["texture_path"]))
		var cdp: Dictionary = cd.get_part(pid)
		if on_disk != String(m["texture_hash"]) or on_disk != String(cdp["texture_sha256"]) or String(m["texture_path"]) != String(cdp["texture_path"]):
			hash_err.append(pid)
	_rec("M02", "Texture hash consistency", hash_err.is_empty(), {"mismatch": hash_err})

	# M03 origin ; M04 skeleton consistency
	var c_hash := FileAccess.get_sha256(CDEF) == String(md.data["character_definition_hash"])
	_rec("M03", "Character origin consistency", md.origin.is_equal_approx(cd.origin) and md.origin.is_equal_approx(sd.origin) and c_hash and
		cd.origin.is_equal_approx(Vector2(662.7815868764646, 1217.0)), {"mesh": md.origin, "character": cd.origin, "skeleton": sd.origin, "character_definition_hash_matches": c_hash})
	var s_hash := FileAccess.get_sha256(SDEF) == String(md.data["skeleton_definition_hash"])
	var c := _mesh()
	var vs := c.skeleton_generator.validate_skeleton()
	_rec("M04", "Skeleton definition consistency (22 bones, rest unchanged)", s_hash and vs["passed"] and int(vs["bone_count"]) == 22 and sd.bones.size() == 22,
		{"skeleton_hash_matches": s_hash, "validate_skeleton": vs["errors"]})

	# M05 renderer count
	var vr := c.mesh_builder.validate_renderer(c)
	var rigid_ids: Array = []
	for p: CharacterPart in c.parts.values():
		if p.node is Sprite2D:
			rigid_ids.append(p.id)
	rigid_ids.sort()
	_rec("M05", "Renderer count: 7 mesh, 3 rigid", int(vr["mesh_parts"]) == 7 and int(vr["rigid_parts"]) == 3 and rigid_ids == ["boot_far", "boot_near", "head"] and vr["passed"],
		{"validate_renderer": vr, "rigid": rigid_ids})

	# M09-M15 on the arrays the Polygon2D nodes actually hold
	var arr := {}
	var ok9 := true
	var ok10 := true
	var ok11 := true
	var ok12 := true
	var ok14 := true
	var ok15 := true
	for pid: String in md.meshes.keys():
		var pg := c.mesh_builder.get_mesh_renderer(pid)
		var m: Dictionary = md.meshes[pid]
		var n := pg.polygon.size()
		var seen := {}
		var signs := {}
		var min_area := INF
		for tri: PackedInt32Array in pg.polygons:
			if tri.size() != 3 or tri[0] >= n or tri[1] >= n or tri[2] >= n or tri[0] < 0 or tri[1] < 0 or tri[2] < 0:
				ok9 = false
				continue
			var a := pg.polygon[tri[0]]
			var b := pg.polygon[tri[1]]
			var cc := pg.polygon[tri[2]]
			var cr := (b - a).cross(cc - a)
			min_area = minf(min_area, absf(cr) * 0.5)
			signs[signf(cr)] = true
			var key := [tri[0], tri[1], tri[2]]
			key.sort()
			if seen.has(str(key)):
				ok11 = false
			seen[str(key)] = true
		if min_area < 0.0005:
			ok10 = false
		if signs.size() != 1:
			ok12 = false
		if pg.uv.size() != n:
			ok14 = false
		var uv_err := 0.0
		for i in n:
			uv_err = maxf(uv_err, pg.uv[i].distance_to(pg.polygon[i]))
			if pg.uv[i].x < -0.001 or pg.uv[i].y < -0.001 or pg.uv[i].x > float(m["texture_width"]) + 0.001 or pg.uv[i].y > float(m["texture_height"]) + 0.001:
				ok15 = false
		if uv_err > 1e-4 or pg.texture_offset != Vector2.ZERO or pg.texture_scale != Vector2.ONE or pg.texture_rotation != 0.0:
			ok15 = false
		arr[pid] = {"vertices": n, "triangles": pg.polygons.size(), "internal": pg.internal_vertex_count, "min_triangle_area": min_area, "uv_minus_vertex_max": uv_err}
	_rec("M09", "Triangle index validity (runtime Polygon2D.polygons)", ok9, arr)
	_rec("M10", "No degenerate triangles (runtime)", ok10, {})
	_rec("M11", "No duplicate triangles (runtime)", ok11, {})
	_rec("M12", "Triangle winding consistency (runtime)", ok12, {})
	_rec("M14", "UV array length (runtime)", ok14, {})
	_rec("M15", "UV coordinate correctness (runtime: uv == texture-local vertex, pixels, no texture transform)", ok15, {})

	# M18 actual runtime build: Polygon2D in tree, under DeformableRenderRoot, rest position, effective z
	var b_err: Array = []
	for pid: String in md.meshes.keys():
		var pg := c.mesh_builder.get_mesh_renderer(pid)
		var p: CharacterPart = c.parts[pid]
		var exp := CoordinateConverter.texture_to_character(Vector2.ZERO, p.source_offset, cd.origin)
		var rel: Transform2D = c.get_skeleton().get_global_transform().affine_inverse() * pg.get_global_transform()
		if not pg.is_inside_tree() or not pg.is_visible_in_tree() or rel.origin.distance_to(exp) > TOL or rel.x != Vector2.RIGHT or rel.y != Vector2.DOWN:
			b_err.append("%s placement" % pid)
		var ez := 0
		var nd: Node = pg
		while nd is CanvasItem:
			ez += (nd as CanvasItem).z_index
			if not (nd as CanvasItem).z_as_relative:
				break
			nd = nd.get_parent()
		if ez != c.z_index + p.layer_index:
			b_err.append("%s effective z %d" % [pid, ez])
	_rec("M18", "Polygon2D actual runtime build", b_err.is_empty() and c.validate_assembly()["passed"], {"errors": b_err, "assembly": c.validate_assembly()["errors"]})

	# M19 skeleton binding (paths, counts, weights)
	var bind_err: Array = []
	for mode: String in ["mesh_bound_single", "mesh_smoke_two_bone"]:
		c.set_render_mode(mode)
		for pid: String in md.meshes.keys():
			var pg := c.mesh_builder.get_mesh_renderer(pid)
			if pg.get_node_or_null(pg.skeleton) != c.get_skeleton():
				bind_err.append("%s %s: skeleton path does not resolve to this instance's Skeleton2D" % [mode, pid])
			var n := pg.polygon.size()
			var sums := PackedFloat32Array()
			sums.resize(n)
			for b in pg.get_bone_count():
				var bn := c.get_skeleton().get_node_or_null(pg.get_bone_path(b))
				if not (bn is Bone2D):
					bind_err.append("%s %s: bone path %s invalid" % [mode, pid, pg.get_bone_path(b)])
				var w := pg.get_bone_weights(b)
				if w.size() != n:
					bind_err.append("%s %s: weight length" % [mode, pid])
				for i in mini(n, w.size()):
					sums[i] += w[i]
			for i in n:
				if absf(sums[i] - 1.0) > 1e-4:
					bind_err.append("%s %s: weight sum %.4f at vertex %d" % [mode, pid, sums[i], i])
					break
	_rec("M19", "Skeleton binding smoke test (NodePaths, bone paths, weight arrays, sum = 1)", bind_err.is_empty(), {"errors": bind_err})

	# M20 (data): single-bone CPU skinning == rigid Sprite2D transform
	c.set_render_mode("mesh_bound_single")
	var probes := {"upper_arm_near": 0.5, "upper_arm_far": -0.5, "thigh_near": -0.6, "chest": 0.25, "neck": 0.2, "pelvis": 0.2, "thigh_far": 0.5}
	var single_err := {}
	for bid: String in probes.keys():
		c.reset_to_rest_pose()
		c.pose.set_bone_rotation_delta(bid, float(probes[bid]))
		var D := _deformed(c)
		for pid: String in md.meshes.keys():
			if String(md.meshes[pid]["rigid_bone"]) != bid and not c.get_registry().get_subtree(bid).has(String(md.meshes[pid]["rigid_bone"])):
				continue
			var e := c.mesh_builder.registry.get_entry(pid)
			# rigid: sprite_char = bone_current * bind ; texture point t -> sprite_char * t
			var spr: Transform2D = c.get_registry().character_transform(e.sprite_parent_bone) * e.sprite_bind
			var exp := PackedVector2Array()
			for v in c.mesh_builder.definition.packed[pid]["polygon"]:
				exp.append(spr * v)
			single_err["%s/%s" % [bid, pid]] = _max_diff(D[pid], exp)
	c.reset_to_rest_pose()
	var worst := 0.0
	for v: float in single_err.values():
		worst = maxf(worst, v)
	results.append({"id": "M20-data", "name": "Single-bone CPU skinning == rigid sprite transform", "status": "PASS" if worst < TOL else "FAIL",
		"details": {"max_px": worst, "cases": single_err.size()}})
	if worst >= TOL:
		fails += 1
	print("[%s] M20-data single-bone skinning vs rigid (max %.5f px over %d cases)" % ["PASS" if worst < TOL else "FAIL", worst, single_err.size()])

	# M25 rest pose reset: random poses on all bones in both skinned modes, then reset -> deformed == rest
	var rng := RandomNumberGenerator.new()
	rng.seed = 505
	var rest_def := _deformed(c)
	var drift := 0.0
	for mode: String in ["mesh_smoke_two_bone", "mesh_bound_single"]:
		c.set_render_mode(mode)
		for k in 50:
			for id: String in c.get_registry().order:
				c.pose.set_bone_rotation_delta(id, rng.randf_range(-0.8, 0.8))
			c.set_visual_height(rng.randf_range(64, 300))
			c.reset_to_rest_pose()
			c.set_native_size()
		var D := _deformed(c)
		for pid: String in D.keys():
			drift = maxf(drift, _max_diff(D[pid], rest_def[pid]))
	_rec("M25", "Rest Pose reset (mesh vertices back to rest, both skinned modes)", drift < 1e-3 and c.validate_assembly()["passed"], {"max_vertex_drift_px": drift})

	# M26 rebuild without duplicates
	var rb := {}
	var rb_ok := true
	for i in 10:
		c.build_character()
		var info := {"polygon2d": c.find_children("*", "Polygon2D", true, false).size(), "sprite2d": c.find_children("*", "Sprite2D", true, false).size(),
			"render_roots": c.find_children(MeshRendererBuilder.ROOT_NAME, "", true, false).size(), "skeleton2d": c.find_children("*", "Skeleton2D", true, false).size(),
			"bone2d": c.find_children("*", "Bone2D", true, false).size(), "renderer_valid": c.mesh_builder.validate_renderer(c)["passed"]}
		rb = info
		if info["polygon2d"] != 7 or info["sprite2d"] != 3 or info["render_roots"] != 1 or info["skeleton2d"] != 1 or info["bone2d"] != 22 or not info["renderer_valid"]:
			rb_ok = false
	for i in 5:
		c.set_render_mode("rigid")
		if c.find_children("*", "Polygon2D", true, false).size() != 0 or c.find_children("*", "Sprite2D", true, false).size() != 10:
			rb_ok = false
		c.set_render_mode("mesh_smoke_two_bone")
		if c.find_children("*", "Polygon2D", true, false).size() != 7 or c.find_children("*", "Sprite2D", true, false).size() != 3:
			rb_ok = false
	c.rebuild_skeleton_only()
	if c.find_children("*", "Polygon2D", true, false).size() != 7 or c.find_children(MeshRendererBuilder.ROOT_NAME, "", true, false).size() != 1 or not c.mesh_builder.validate_renderer(c)["passed"]:
		rb_ok = false
	_rec("M26", "Renderer rebuild without duplicates (10 rebuilds, 5 rigid<->mesh swaps, skeleton-only rebuild)", rb_ok, rb)
	_free(c)

	# M27 22-instance independence
	var holder := CharacterDepthSorter.new()
	holder.auto_sort = false
	root.add_child(holder)
	var t0 := Time.get_ticks_usec()
	var crowd: Array[MeshCharacter] = []
	for i in 22:
		var mc := _mesh(holder, "mesh_smoke_two_bone")
		mc.position = Vector2(i * 150, 0)
		crowd.append(mc)
	var build_ms := (Time.get_ticks_usec() - t0) / 1000.0
	var rest_all := []
	for mc: MeshCharacter in crowd:
		rest_all.append(_deformed(mc))
	crowd[0].pose.set_bone_rotation_delta("forearm_near", -1.2)
	crowd[1].pose.set_bone_rotation_delta("shin_near", 1.2)
	var poly_copy: PackedVector2Array = crowd[2].mesh_builder.get_mesh_renderer("torso").polygon
	poly_copy[0] = Vector2(-999, -999)
	crowd[2].mesh_builder.get_mesh_renderer("torso").polygon = poly_copy        # mutate ONE instance's vertex array
	var res := {"build_22_ms": build_ms}
	var others_changed: Array = []
	for i in range(3, 22):
		var D := _deformed(crowd[i])
		for pid: String in D.keys():
			if _max_diff(D[pid], rest_all[i][pid]) > 1e-4:
				others_changed.append(i)
				break
	res["others_unchanged"] = others_changed.is_empty()
	res["A_arm_bent"] = _max_diff(_deformed(crowd[0])["arm_near"], rest_all[0]["arm_near"]) > 20.0
	res["B_leg_bent"] = _max_diff(_deformed(crowd[1])["leg_near"], rest_all[1]["leg_near"]) > 20.0
	res["A_leg_untouched"] = _max_diff(_deformed(crowd[0])["leg_near"], rest_all[0]["leg_near"]) < 1e-4
	res["mutation_isolated"] = crowd[3].mesh_builder.get_mesh_renderer("torso").polygon[0] != Vector2(-999, -999) and \
		(md.packed["torso"]["polygon"] as PackedVector2Array)[0] != Vector2(-999, -999)
	var skels := {}
	var polys := {}
	var tex_shared := true
	for mc: MeshCharacter in crowd:
		skels[mc.get_skeleton().get_instance_id()] = true
		for pid: String in md.meshes.keys():
			polys[mc.mesh_builder.get_mesh_renderer(pid).get_instance_id()] = true
			if mc.mesh_builder.get_mesh_renderer(pid).texture != crowd[0].mesh_builder.get_mesh_renderer(pid).texture:
				tex_shared = false
	res["distinct_skeletons"] = skels.size()
	res["distinct_polygon2d"] = polys.size()
	res["textures_shared"] = tex_shared
	res["mesh_definition_shared"] = crowd[0].mesh_builder.definition == crowd[21].mesh_builder.definition
	var verts := 0
	var tris := 0
	var nodes := 0
	for mc: MeshCharacter in crowd:
		verts += mc.mesh_builder.get_vertex_count()
		tris += mc.mesh_builder.get_triangle_count()
		nodes += mc.find_children("*", "", true, false).size() + 1
	res["scene_vertices"] = verts
	res["scene_triangles"] = tris
	res["scene_nodes"] = nodes
	var ok27: bool = res["others_unchanged"] and res["A_arm_bent"] and res["B_leg_bent"] and res["A_leg_untouched"] and res["mutation_isolated"] \
		and int(res["distinct_skeletons"]) == 22 and int(res["distinct_polygon2d"]) == 154 and tex_shared and res["mesh_definition_shared"]
	_rec("M27", "22-instance independence", ok27, res)
	_free(holder)

	var out := {"mesh_set": MeshTestConfig.set_id, "mesh_definition": MDEF, "godot_version": Engine.get_version_info()["string"], "passed": fails == 0, "fail_count": fails, "tests": results}
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(MeshTestConfig.results))
	var f := FileAccess.open(OUT, FileAccess.WRITE)
	f.store_string(JSON.stringify(out, "  "))
	f.close()
	print("wrote ", OUT, " fails=", fails)
	quit(0 if fails == 0 else 1)
