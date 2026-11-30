extends SceneTree
## Module 06.1 Godot runtime tests (headless):  godot --headless --path . -s res://tests/deformation_refine/run_refine_tests.gd
##  D01 skin_weights_definition_v2 loads + validates against mesh v1_2 / skeleton (schema, hashes, counts, normalised, <= 4)
##  D02 Godot-side weights: per vertex sum == 1 (unorm16 exact path), <= 4 influences, non-negative, bones bound
##  D03 runtime validation cache: 2nd character build = cache hit, file change key (sha256) used
##  D04 corrective OFF by default (no corrective_path) -> no CorrectiveDeformer, polygon == rest under any pose
##  D05 corrective (experimental) rest exactness: enabled + rest pose -> polygon bit-identical to the mesh definition
##  D06 corrective toggle: posed -> offsets applied; corrective_enabled=false -> exact rest polygon; per-joint toggle
##  D07 corrective runtime cache: unchanged pose -> no polygon rewrite
##  D08 22 instances (v2) independent: posing one never changes another's Polygon2D / bones
##  D09 skeleton untouched: 22 bones, rest transforms == skeleton_definition, hierarchy unchanged
##  D10 head / boots stay rigid Sprite2D in mesh_bound_production with v2

const OUT := "res://tests/deformation_refine/results/"
const MD := "res://assets/characters/base/metadata/"
var CDEF := MD + "character_definition_v3.json"
var MDEF := MD + "mesh_definition_v1_2.json"
var SMOKE := MD + "mesh_smoke_test_weights_v1_2.json"
var W2 := MD + "skin_weights_definition_v2.json"
var OUTF := "godot_refine_tests.json"
var DUMPF := "d11_godot_vertices_v2.json"
const CORR := MD + "corrective_shapes_definition_v1.json"
var results: Array = []


func _initialize() -> void:
	# Module 06.2: -- --set=v1_3 runs the same D01-D11 suite on the final rig candidate (character_definition_v4, mesh v1_3, skin v3)
	for a: String in OS.get_cmdline_user_args():
		if a == "--set=v1_3":
			CDEF = MD + "character_definition_v4.json"
			MDEF = MD + "mesh_definition_v1_3.json"
			SMOKE = MD + "mesh_smoke_test_weights_v1_3.json"
			W2 = MD + "skin_weights_definition_v3.json"
			OUTF = "../results_06_2/godot_refine_tests_v1_3.json"
			DUMPF = "../results_06_2/d11_godot_vertices_v1_3.json"
	_run.call_deferred()


func _rec(id: String, name: String, ok: bool, details: Dictionary = {}) -> void:
	results.append({"id": id, "name": name, "status": "PASS" if ok else "FAIL", "details": details})
	print("[%s] %s %s" % ["PASS" if ok else "FAIL", id, name])


func _make(corr: String = "") -> MeshCharacter:
	var m := MeshCharacter.new()
	m.build_on_ready = false
	m.render_mode = "mesh_bound_production"
	m.mesh_definition_path = MDEF
	m.smoke_weights_path = SMOKE
	m.skin_weights_path = W2
	m.corrective_path = corr
	root.add_child(m)
	m.load_definition(CDEF)
	m.build_character()
	return m


func _pose(c: MeshCharacter, d: Dictionary) -> void:
	var p := {}
	for b: String in d.keys():
		p[b] = {"rotation": deg_to_rad(float(d[b])) * c.pose.anatomical_sign(b)}
	c.pose.apply_pose(p)
	c.apply_corrective()


func _polys(c: MeshCharacter) -> Dictionary:
	var o := {}
	for pid: String in c.mesh_builder.definition.meshes.keys():
		o[pid] = c.mesh_builder.get_mesh_renderer(pid).polygon.duplicate()
	return o


func _rest_def() -> Dictionary:
	var md := MeshDefinition.load_cached(MDEF)
	var o := {}
	for pid: String in md.meshes.keys():
		o[pid] = md.packed[pid]["polygon"]
	return o


func _same(a: Dictionary, b: Dictionary) -> bool:
	for k: String in a.keys():
		if a[k] != b[k]:
			return false
	return true


func _run() -> void:
	SkinWeightsDefinition.clear_cache()
	# D01
	var md := MeshDefinition.load_cached(MDEF)
	var sw := SkinWeightsDefinition.load_from_file(W2)
	var ids := PackedStringArray()
	var sd: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(MD + "skeleton_definition.json"))
	for b: Dictionary in sd["bones"]:
		ids.append(String(b["id"]))
	var errs := sw.validate_against(md, MDEF, MD + "skeleton_definition.json", ids)
	_rec("D01", "skin weights v2 validate against mesh v1_2 + skeleton", sw.errors.is_empty() and errs.is_empty(), {"errors": sw.errors + errs})
	# D02 + D03
	var c1 := _make()
	var c2 := _make()
	var worst := 0.0
	var maxinf := 0
	var neg := 0
	for pid: String in c1.mesh_builder.definition.meshes.keys():
		var pg := c1.mesh_builder.get_mesh_renderer(pid)
		var n := pg.polygon.size()
		var sums := PackedFloat64Array()
		sums.resize(n)
		var cnt := PackedInt32Array()
		cnt.resize(n)
		for b in pg.get_bone_count():
			var w := pg.get_bone_weights(b)
			for i in n:
				sums[i] += w[i]
				if w[i] > 0.0:
					cnt[i] += 1
				if w[i] < 0.0:
					neg += 1
		for i in n:
			worst = maxf(worst, absf(sums[i] - 1.0))
			maxinf = maxi(maxinf, cnt[i])
	_rec("D02", "Godot weights normalised / <= 4 influences / non-negative", worst < 1e-6 and maxinf <= 4 and neg == 0,
		{"max_abs_sum_error": worst, "max_influences": maxinf, "negative": neg})
	_rec("D03", "runtime validation cache (2nd build is a hit)", SkinWeightsDefinition.cache_hits >= 1 and SkinWeightsDefinition.cache_misses == 1,
		{"hits": SkinWeightsDefinition.cache_hits, "misses": SkinWeightsDefinition.cache_misses})
	# D04 production default: no corrective
	var rest := _rest_def()
	_pose(c1, {"forearm_far": 90, "shin_far": 75, "neck": -10})
	_rec("D04", "production default has no corrective (polygon stays the rest polygon, Godot skins it)", c1.corrective == null and _same(_polys(c1), rest), {})
	# D05 - D07 corrective (experimental)
	if MDEF.ends_with("mesh_definition_v1_3.json"):
		# Module 06.2: corrective_shapes_definition_v1 was authored for mesh v1_2 topology; on v1_3 it must refuse to bind
		var cx := _make(CORR)
		_pose(cx, {})
		var refused := cx.corrective == null and _same(_polys(cx), rest)
		for did in ["D05", "D06", "D07"]:
			_rec(did, "corrective N/A on v1_3 (bound to mesh v1_2, rejected; rest unchanged)", refused, {"not_applicable": true, "corrective_loaded": cx.corrective != null})
	else:
		var c3 := _make(CORR)
		_pose(c3, {})
		var ok5 := c3.corrective != null and _same(_polys(c3), rest)
		_rec("D05", "experimental corrective: rest polygon bit-identical", ok5, {"loaded": c3.corrective != null})
		_pose(c3, {"forearm_far": 90, "shin_far": 75})
		var posed := _polys(c3)
		var moved := not _same(posed, rest)
		c3.corrective_enabled = false
		var off_rest := _same(_polys(c3), rest)
		c3.corrective_enabled = true
		c3.corrective.joint_enabled["elbow_far"] = false
		c3.apply_corrective()
		var arm_far_rest: bool = (c3.mesh_builder.get_mesh_renderer("arm_far").polygon == rest["arm_far"]) and (c3.mesh_builder.get_mesh_renderer("leg_far").polygon != rest["leg_far"])
		c3.corrective.joint_enabled["elbow_far"] = true
		_rec("D06", "corrective toggle (global + per joint)", moved and off_rest and arm_far_rest, {"posed_moved": moved, "disabled_exact_rest": off_rest, "per_joint": arm_far_rest})
		c3.apply_corrective()
		var u0 := c3.corrective.updates
		c3.apply_corrective()
		c3.apply_corrective()
		_rec("D07", "corrective runtime cache (no rewrite without pose change)", c3.corrective.updates == u0, {"updates_before": u0, "after": c3.corrective.updates})
	# D08
	var crowd: Array = []
	for i in 22:
		crowd.append(_make())
	var before := _polys(crowd[5])
	var bone_before: float = (crowd[5] as MeshCharacter).get_bone("forearm_far").rotation
	_pose(crowd[4], {"forearm_far": 90, "shin_near": 100, "neck": -10})
	var indep: bool = _same(_polys(crowd[5]), before) and is_equal_approx((crowd[5] as MeshCharacter).get_bone("forearm_far").rotation, bone_before) \
		and (crowd[4] as MeshCharacter).get_bone("forearm_far").rotation != bone_before
	_rec("D08", "22 instances independent (v2)", indep, {})
	# D09
	var nb := 0
	var rest_ok := true
	for b: Dictionary in sd["bones"]:
		var bn := c2.get_bone(String(b["id"]))
		if bn == null:
			rest_ok = false
			continue
		nb += 1
		var x := SkeletonDefinition.xf(b["rest_transform"])
		if not bn.rest.is_equal_approx(x):
			rest_ok = false
		var par := String(b["parent_id"]) if b["parent_id"] != null else ""
		if par != "" and (bn.get_parent() as Bone2D) != null and String((bn.get_parent() as Bone2D).name) != String(c2.get_bone(par).name):
			rest_ok = false
	_rec("D09", "skeleton unchanged (22 bones, rest, hierarchy)", nb == 22 and rest_ok, {"bones": nb})
	# D10
	var rig := 0
	for pid: String in ["head", "boot_near", "boot_far"]:
		if c2.get_part(pid).node is Sprite2D:
			rig += 1
	_rec("D10", "head / boots rigid Sprite2D", rig == 3, {"rigid": rig})
	# D11 dump (CPU/GPU consistency, same poses as Module 06 W21): Godot bone transforms x bound v2 weights -> vertices
	var jobs: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://tests/auto_weights/render_jobs.json"))
	var w21: Dictionary = jobs["w21_poses"]
	var dump := {}
	for k: String in w21.keys():
		var p := {}
		for b: String in (w21[k] as Dictionary).keys():
			p[b] = {"rotation": float(w21[k][b]), "position": Vector2.ZERO}
		c2.pose.apply_pose(p)
		var dk := {}
		for pid: String in c2.mesh_builder.definition.meshes.keys():
			var arr := []
			for v: Vector2 in MeshDebugRenderer.deformed_character_vertices(c2, c2.mesh_builder.get_mesh_renderer(pid)):
				arr.append([v.x, v.y])
			dk[pid] = arr
		dump[k] = dk
	c2.pose.apply_pose({})
	var fo := FileAccess.open(OUT + DUMPF, FileAccess.WRITE)
	fo.store_string(JSON.stringify(dump))
	fo.close()
	results.append({"id": "D11-dump", "name": "CPU/Godot deformation dump (v2)", "status": "DUMPED", "details": {"poses": w21.size()}})
	var fails := 0
	for r: Dictionary in results:
		if r["status"] == "FAIL":
			fails += 1
	var f := FileAccess.open(OUT + OUTF, FileAccess.WRITE)
	f.store_string(JSON.stringify({"godot_version": Engine.get_version_info()["string"], "fail_count": fails, "tests": results}, " "))
	f.close()
	print("06.1 runtime tests fails=", fails)
	quit(0 if fails == 0 else 1)
