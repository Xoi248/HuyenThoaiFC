class_name MeshTestConfig
extends RefCounted
## Selects the mesh set under test from the command line: `-- --mesh-set=v1_1` (default v1 = accepted Module 05).

static var set_id: String = "v1"
static var cdef: String = "res://assets/characters/base/metadata/character_definition.json"
static var mdef: String = "res://assets/characters/base/metadata/mesh_definition.json"
static var smoke: String = "res://assets/characters/base/metadata/mesh_smoke_test_weights.json"
static var results: String = "res://tests/auto_mesh/results/"
static var skin: String = ""
static var force_mode: String = ""


static func init_from_args() -> void:
	for a: String in OS.get_cmdline_user_args():
		if a == "--mesh-set=v1_1":
			use("v1_1")
		elif a == "--mesh-set=v1_1_weighted":
			use("v1_1_weighted")
		elif a == "--mesh-set=v1_2":
			use("v1_2")
		elif a == "--mesh-set=v1_2_weighted":
			use("v1_2_weighted")
		elif a == "--mesh-set=v1_3":
			use("v1_3")
		elif a == "--mesh-set=v1_3_weighted":
			use("v1_3_weighted")


static func use(s: String) -> void:
	set_id = s
	skin = ""
	force_mode = ""
	if s == "v1_3" or s == "v1_3_weighted":
		# Module 06.2 final rig candidate (per-part hybrid, character definition v4 with neck_v3)
		cdef = "res://assets/characters/base/metadata/character_definition_v4.json"
		mdef = "res://assets/characters/base/metadata/mesh_definition_v1_3.json"
		smoke = "res://assets/characters/base/metadata/mesh_smoke_test_weights_v1_3.json"
		results = "res://tests/deformation_refine/results_06_2/mesh_tests_v1_3/" if s == "v1_3" else "res://tests/deformation_refine/results_06_2/weighted_v3/"
		if s == "v1_3_weighted":
			skin = "res://assets/characters/base/metadata/skin_weights_definition_v3.json"
			force_mode = "mesh_bound_production"
		return
	if s == "v1_2" or s == "v1_2_weighted":
		cdef = "res://assets/characters/base/metadata/character_definition_v3.json"
		mdef = "res://assets/characters/base/metadata/mesh_definition_v1_2.json"
		smoke = "res://assets/characters/base/metadata/mesh_smoke_test_weights_v1_2.json"
		results = "res://tests/deformation_refine/results/mesh_tests_v1_2/" if s == "v1_2" else "res://tests/deformation_refine/results/weighted_v2/"
		if s == "v1_2_weighted":
			skin = "res://assets/characters/base/metadata/skin_weights_definition_v2.json"
			force_mode = "mesh_bound_production"
		return
	if s == "v1_1_weighted":
		cdef = "res://assets/characters/base/metadata/character_definition_v3.json"
		mdef = "res://assets/characters/base/metadata/mesh_definition_v1_1.json"
		smoke = "res://assets/characters/base/metadata/mesh_smoke_test_weights_v1_1.json"
		skin = "res://assets/characters/base/metadata/skin_weights_definition_v1.json"
		force_mode = "mesh_bound_production"
		results = "res://tests/auto_weights/results/"
	elif s == "v1_1":
		cdef = "res://assets/characters/base/metadata/character_definition_v3.json"
		mdef = "res://assets/characters/base/metadata/mesh_definition_v1_1.json"
		smoke = "res://assets/characters/base/metadata/mesh_smoke_test_weights_v1_1.json"
		results = "res://tests/auto_mesh/results_v1_1/"
	else:
		cdef = "res://assets/characters/base/metadata/character_definition.json"
		mdef = "res://assets/characters/base/metadata/mesh_definition.json"
		smoke = "res://assets/characters/base/metadata/mesh_smoke_test_weights.json"
		results = "res://tests/auto_mesh/results/"


static func make_mesh_character(mode: String) -> MeshCharacter:
	var m := MeshCharacter.new()
	m.render_mode = mode if force_mode == "" else force_mode
	m.skin_weights_path = skin
	m.mesh_definition_path = mdef
	m.smoke_weights_path = smoke
	m.definition_path = cdef
	return m
