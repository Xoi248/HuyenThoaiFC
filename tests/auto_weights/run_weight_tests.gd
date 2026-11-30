extends SceneTree
## Module 06 Godot runtime tests (headless OK):
##   godot --headless --path . -s res://tests/auto_weights/run_weight_tests.gd
## W00 baseline integrity, W01 schema, W02 mesh hash, W03 skeleton hash, W04 array length, W05 normalisation,
## W06 finite/non-negative, W07 max influences, W08 candidate restriction, W09 near/far isolation (as loaded by Godot),
## W20 production binding (skeleton path, bone paths, weights read back from Polygon2D == file, vertex order/count,
## uv, position, internal vertex count, no duplicate render root), W21 dump (Godot bone transforms x bound weights ->
## deformed vertices; Python compares with its own LBS), W26 22-instance independence, W28 rebuild consistency.
## Results: res://tests/auto_weights/results/godot_weight_test_results.json (+ w21_godot_vertices.json)

const OUT := "res://tests/auto_weights/results/"
const CDEF := "res://assets/characters/base/metadata/character_definition_v3.json"
const SDEF := "res://assets/characters/base/metadata/skeleton_definition.json"
const MDEF := "res://assets/characters/base/metadata/mesh_definition_v1_1.json"
const SMOKE := "res://assets/characters/base/metadata/mesh_smoke_test_weights_v1_1.json"
const PROD := "res://assets/characters/base/metadata/skin_weights_definition_v1.json"
const JOBS := "res://tests/auto_weights/render_jobs.json"
const BASELINE := {  # accepted Module 05.1 baseline files (W00)
	"character_definition_v3.json": "res://assets/characters/base/metadata/character_definition_v3.json",
	"skeleton_definition.json": "res://assets/characters/base/metadata/skeleton_definition.json",
	"mesh_definition_v1_1.json": "res://assets/characters/base/metadata/mesh_definition_v1_1.json",
	"leg_near_v3.png": "res://assets/characters/base/parts_completed_v3/leg_near_v3.png"}

var results: Array = []
var fails := 0


func _initialize() -> void:
	_run.call_deferred()


func _rec(id: String, name: String, ok: bool, details: Variant) -> void:
	results.append({"id": id, "name": name, "status": "PASS" if ok else "FAIL", "details": details})
	if not ok:
		fails += 1
	print("%s %s: %s" % [id, name, "PASS" if ok else "FAIL"])


func _make(parent: Node, mode: String = "mesh_bound_production", weights: String = PROD) -> MeshCharacter:
	var m := MeshCharacter.new()
	m.build_on_ready = false
	m.render_mode = mode
	m.mesh_definition_path = MDEF
	m.smoke_weights_path = SMOKE
	m.skin_weights_path = weights
	parent.add_child(m)
	m.load_definition(CDEF)
	m.build_character()
	return m


func _pose_of(raw: Dictionary) -> Dictionary:
	var p := {}
	for b: String in raw.keys():
		p[b] = {"rotation": float(raw[b]), "position": Vector2.ZERO}
	return p


func _verts(c: MeshCharacter) -> Dictionary:
	var out := {}
	for pid: String in c.mesh_builder.definition.meshes.keys():
		out[pid] = MeshDebugRenderer.deformed_character_vertices(c, c.mesh_builder.get_mesh_renderer(pid))
	return out


func _max_diff(a: Dictionary, b: Dictionary) -> float:
	var m := 0.0
	for pid: String in a.keys():
		var pa: PackedVector2Array = a[pid]
		var pb: PackedVector2Array = b[pid]
		for i in pa.size():
			m = maxf(m, pa[i].distance_to(pb[i]))
	return m


func _run() -> void:
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(OUT))
	var info := {"godot_version": Engine.get_version_info()["string"]}
	var skin := SkinWeightsDefinition.load_from_file(PROD)
	var mdef := MeshDefinition.load_from_file(MDEF)
	var data: Dictionary = skin.data
	# W00
	var hashes := {}
	for k: String in BASELINE.keys():
		hashes[k] = FileAccess.get_sha256(BASELINE[k])
	var w00: bool = mdef.is_valid() and String(mdef.data["mesh_set_id"]) == "base_body_v2_hybrid_mesh_v1_1" and \
		hashes["mesh_definition_v1_1.json"] == String(data.get("mesh_definition_hash")) and hashes["skeleton_definition.json"] == String(data.get("skeleton_definition_hash")) and \
		hashes["character_definition_v3.json"] == String(data.get("character_definition_hash"))
	var tot_v := 0
	var tot_t := 0
	for pid: String in mdef.meshes.keys():
		tot_v += int(mdef.meshes[pid]["vertex_count"])
		tot_t += int(mdef.meshes[pid]["triangle_count"])
	w00 = w00 and tot_v == 1228 and tot_t == 1971
	_rec("W00", "Baseline integrity", w00, {"sha256": hashes, "vertices": tot_v, "triangles": tot_t, "mesh_set_id": mdef.data.get("mesh_set_id")})
	# W01
	_rec("W01", "Weight schema validation", skin.errors.is_empty() and int(data.get("mesh_count", 0)) == 7, {"errors": skin.errors, "weight_set_id": data.get("weight_set_id"), "schema": data.get("schema_version")})
	# W02 / W03
	var w02: bool = hashes["mesh_definition_v1_1.json"] == String(data.get("mesh_definition_hash"))
	var tex_ok := true
	for pid: String in skin.meshes.keys():
		tex_ok = tex_ok and String(skin.meshes[pid]["texture_hash"]) == String(mdef.meshes[pid]["texture_hash"])
	_rec("W02", "Mesh hash consistency", w02 and tex_ok, {"file_sha256": hashes["mesh_definition_v1_1.json"], "recorded": data.get("mesh_definition_hash"), "texture_hashes_match": tex_ok})
	_rec("W03", "Skeleton hash consistency", hashes["skeleton_definition.json"] == String(data.get("skeleton_definition_hash")), {"file_sha256": hashes["skeleton_definition.json"], "recorded": data.get("skeleton_definition_hash")})
	# W04-W09 through the runtime validator + explicit counts
	var reg_ids := PackedStringArray()
	var probe := _make(root)
	reg_ids = probe.get_registry().order
	var verrs := skin.validate_against(mdef, MDEF, SDEF, reg_ids)
	var lens := {}
	var len_ok := true
	var sum_err := 0.0
	var neg := 0
	var nonfinite := 0
	var max_inf := 0
	var cand_bad := []
	var cross := []
	for pid: String in skin.meshes.keys():
		var n := int(mdef.meshes[pid]["vertex_count"])
		var pk: Dictionary = skin.packed[pid]
		var sums := PackedFloat64Array()
		sums.resize(n)
		var cnt := PackedInt32Array()
		cnt.resize(n)
		lens[pid] = {}
		for bid: String in pk.keys():
			var w: PackedFloat32Array = pk[bid]
			lens[pid][bid] = w.size()
			len_ok = len_ok and w.size() == n
			if not (skin.meshes[pid]["candidate_bone_ids"] as Array).has(bid):
				cand_bad.append("%s/%s" % [pid, bid])
			if (pid.ends_with("_near") and bid.ends_with("_far")) or (pid.ends_with("_far") and bid.ends_with("_near")):
				cross.append("%s/%s" % [pid, bid])
			for i in mini(n, w.size()):
				if is_nan(w[i]) or is_inf(w[i]):
					nonfinite += 1
				if w[i] < 0.0:
					neg += 1
				sums[i] += w[i]
				if w[i] > 0.0:
					cnt[i] += 1
		for i in n:
			sum_err = maxf(sum_err, absf(sums[i] - 1.0))
			max_inf = maxi(max_inf, cnt[i])
	_rec("W04", "Weight array length", len_ok, {"lengths": lens})
	_rec("W05", "Weight normalization", sum_err < 1e-4 and verrs.is_empty(), {"max_abs_sum_error_float32": sum_err, "runtime_validator_errors": verrs})
	_rec("W06", "Non-negative finite weights", neg == 0 and nonfinite == 0, {"negative": neg, "non_finite": nonfinite})
	_rec("W07", "Maximum influence count", max_inf <= 4 and max_inf >= 1, {"max_influences": max_inf})
	_rec("W08", "Candidate bone restrictions", cand_bad.is_empty(), {"violations": cand_bad})
	_rec("W09", "Near/far isolation", cross.is_empty(), {"cross_side_bindings": cross, "pelvis_exception": "pelvis binds thigh_near + thigh_far by design (inseam-gated)"})

	# W20 production binding
	var c := probe
	var w20 := {"mode": c.render_mode, "errors": c.mesh_errors, "parts": {}}
	var ok20: bool = c.mesh_errors.is_empty() and c.render_mode == "mesh_bound_production"
	var roots := 0
	for ch: Node in c.visual_root.get_children():
		if ch.name.begins_with(MeshRendererBuilder.ROOT_NAME):
			roots += 1
	ok20 = ok20 and roots == 1
	var sk := c.get_skeleton()
	for pid: String in mdef.meshes.keys():
		var pg := c.mesh_builder.get_mesh_renderer(pid)
		var m: Dictionary = mdef.meshes[pid]
		var pk: Dictionary = skin.packed[pid]
		var d := {"skeleton_path": String(pg.skeleton), "skeleton_resolves": pg.get_node_or_null(pg.skeleton) == sk, "bone_count": pg.get_bone_count(),
			"expected_bones": pk.size(), "vertex_count": pg.polygon.size(), "internal_vertex_count": pg.internal_vertex_count,
			"uv_equals_polygon": pg.uv == pg.polygon, "position": [pg.position.x, pg.position.y]}
		var max_w_err := 0.0
		var bones_ok := true
		for b in pg.get_bone_count():
			var path := pg.get_bone_path(b)
			var bone := sk.get_node_or_null(path) as Bone2D
			if bone == null or not pk.has(String(bone.name)):
				bones_ok = false
				continue
			var wf: PackedFloat32Array = pk[String(bone.name)]
			var wg := pg.get_bone_weights(b)
			for i in wg.size():
				max_w_err = maxf(max_w_err, absf(wg[i] - wf[i]))
		var exp_pos := CoordinateConverter.texture_to_character(Vector2.ZERO, CharacterDefinition.vec2(m["source_offset"]), c.definition.origin)
		d["bones_resolve_in_skeleton"] = bones_ok
		d["weights_readback_max_error"] = max_w_err
		d["position_ok"] = pg.position.is_equal_approx(exp_pos)
		var pok: bool = bool(d["skeleton_resolves"]) and bones_ok and pg.get_bone_count() == pk.size() and pg.polygon.size() == int(m["vertex_count"]) and \
			pg.internal_vertex_count == int(m["internal_vertex_count"]) and max_w_err == 0.0 and bool(d["uv_equals_polygon"]) and bool(d["position_ok"])
		d["ok"] = pok
		ok20 = ok20 and pok
		w20["parts"][pid] = d
	w20["render_roots"] = roots
	w20["renderer_validation"] = c.mesh_builder.validate_renderer(c)
	_rec("W20", "Godot production binding", ok20 and bool(w20["renderer_validation"]["passed"]), w20)

	# W21 dump: Godot-side deformation for the same poses Python evaluates
	var jobs: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(JOBS))
	var w21poses: Dictionary = jobs["w21_poses"]
	var dump := {}
	for k: String in w21poses.keys():
		c.pose.apply_pose(_pose_of(w21poses[k]))
		var vs := _verts(c)
		var dk := {}
		for pid: String in vs.keys():
			var arr := []
			for v: Vector2 in vs[pid]:
				arr.append([v.x, v.y])
			dk[pid] = arr
		dump[k] = dk
	c.pose.apply_pose({})
	var fo := FileAccess.open(OUT + "w21_godot_vertices.json", FileAccess.WRITE)
	fo.store_string(JSON.stringify(dump))
	fo.close()
	results.append({"id": "W21-dump", "name": "CPU/Godot deformation dump", "status": "DUMPED", "details": {"poses": w21poses.size(), "file": OUT + "w21_godot_vertices.json"}})

	# W26 22 instances: shared read-only data, independent skeletons / poses
	var crowd: Array[MeshCharacter] = []
	for i in 22:
		crowd.append(_make(root))
	var keys := w21poses.keys()
	for i in 22:
		crowd[i].pose.apply_pose(_pose_of(w21poses[keys[i % keys.size()]]))
	var ref := _make(root)
	var max_err := 0.0
	var shared := true
	var distinct_skel := {}
	for i in 22:
		ref.pose.apply_pose(_pose_of(w21poses[keys[i % keys.size()]]))
		max_err = maxf(max_err, _max_diff(_verts(crowd[i]), _verts(ref)))
		shared = shared and crowd[i].mesh_builder.skin == crowd[0].mesh_builder.skin
		distinct_skel[crowd[i].get_skeleton().get_instance_id()] = true
	# change one instance: the others must not move
	var before := _verts(crowd[1])
	crowd[0].pose.apply_pose(_pose_of({"forearm_near": -1.2, "shin_near": 1.4, "thigh_far": 0.5}))
	var leak := _max_diff(before, _verts(crowd[1]))
	var bound_ok := true
	for i in 22:
		bound_ok = bound_ok and crowd[i].mesh_errors.is_empty() and crowd[i].render_mode == "mesh_bound_production"
	_rec("W26", "22-instance independence", max_err < 1e-3 and leak == 0.0 and shared and distinct_skel.size() == 22 and bound_ok,
		{"max_vertex_error_vs_reference_px": max_err, "neighbour_moved_px_after_pose_change": leak, "skin_definition_shared_read_only": shared,
		 "distinct_skeletons": distinct_skel.size(), "all_bound": bound_ok})
	for x in crowd:
		x.queue_free()

	# W28 rebuild consistency
	var r := _make(root)
	var pose: Dictionary = _pose_of(w21poses[keys[3]])
	r.pose.apply_pose(pose)
	var v0 := _verts(r)
	var steps := []
	for mode: String in ["rigid", "mesh_bound_single", "mesh_smoke_hip_coordinated", "mesh_bound_production"]:
		r.set_render_mode(mode)
		steps.append({"mode": mode, "errors": r.mesh_errors})
	r.pose.apply_pose(pose)
	var v1 := _verts(r)
	r.rebuild_skeleton_only()
	r.pose.apply_pose(pose)
	var v2 := _verts(r)
	r.reset_to_rest_pose()
	var vr := _verts(r)
	var rest_drift := 0.0
	for pid: String in vr.keys():
		var pg := r.mesh_builder.get_mesh_renderer(pid)
		for i in vr[pid].size():
			rest_drift = maxf(rest_drift, (vr[pid][i] as Vector2).distance_to(pg.position + pg.polygon[i]))
	var nroots := 0
	for ch: Node in r.visual_root.get_children():
		if ch.name.begins_with(MeshRendererBuilder.ROOT_NAME):
			nroots += 1
	var d01 := _max_diff(v0, v1)
	var d02 := _max_diff(v0, v2)
	_rec("W28", "Renderer rebuild consistency", d01 < 1e-4 and d02 < 1e-4 and nroots == 1 and rest_drift < 1e-3 and r.render_mode == "mesh_bound_production",
		{"mode_cycle": steps, "vertex_diff_after_mode_cycle_px": d01, "vertex_diff_after_skeleton_rebuild_px": d02, "render_roots": nroots,
		 "rest_transform_drift_px": rest_drift, "final_mode": r.render_mode})

	var out := {"godot_version": info["godot_version"], "passed": fails == 0, "fails": fails, "tests": results}
	var f := FileAccess.open(OUT + "godot_weight_test_results.json", FileAccess.WRITE)
	f.store_string(JSON.stringify(out, " "))
	f.close()
	print("W tests done, fails ", fails)
	quit(0 if fails == 0 else 1)
