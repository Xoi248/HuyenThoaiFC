extends SceneTree
## Module 05 deformation smoke renders (Godot runtime, NOT --headless):
##   godot --path . --rendering-driver opengl3 -s res://tests/auto_mesh/deformation_smoke_test.gd
## Probe tiles (rigid Module 04 vs mesh two-bone TEMPORARY weights at 0/15/30/45/60/90 deg) and 48-frame motion
## frames for arm_near, leg_near and torso: panels rigid | mesh | mesh + skeleton overlay. Python only packs them.

var CDEF := "res://assets/characters/base/metadata/character_definition.json"
var OUT := "res://tests/auto_mesh/results/deform/"
const TILE := Vector2i(460, 460)
const HEIGHT := 900.0
const FRAMES := 48

var vp: SubViewport
var rig: RiggedCharacter
var mesh: MeshCharacter
var sdr: SkeletonDebugRenderer
var manifest := {"probes": {}, "motions": {}}


func _initialize() -> void:
	_run.call_deferred()


func _cap(file: String) -> void:
	for i in 2:
		await process_frame
	await RenderingServer.frame_post_draw
	vp.get_texture().get_image().save_png(OUT + file)


func _make(cls: String) -> RiggedCharacter:
	var c: RiggedCharacter
	if cls == "mesh":
		c = MeshTestConfig.make_mesh_character("mesh_smoke_two_bone")
	else:
		c = RiggedCharacter.new()
	c.build_on_ready = false
	vp.add_child(c)
	c.load_definition(CDEF)
	c.build_character()
	c.set_visual_height(HEIGHT)
	return c


func _frame_on(joint: String) -> void:
	# put the joint (rest position) at the tile centre, both characters
	for c: RiggedCharacter in [rig, mesh]:
		var j := CharacterDefinition.vec2(c.skeleton_generator.definition.landmarks[joint]["character"])
		c.position = Vector2(TILE) * 0.5 - j * c.get_visual_scale()


func _show(which: String) -> void:
	rig.visible = which == "rigid"
	mesh.visible = which != "rigid"
	sdr.visible = which == "mesh_skeleton"


func _pose_both(pose: Dictionary) -> void:
	rig.pose.apply_pose(pose)
	mesh.pose.apply_pose(pose)


func _anat(bone: String, deg: float) -> Dictionary:
	return {"rotation": deg_to_rad(deg) * mesh.pose.anatomical_sign(bone), "position": Vector2.ZERO}


func _run() -> void:
	MeshTestConfig.init_from_args()
	CDEF = MeshTestConfig.cdef
	OUT = MeshTestConfig.results + "deform/"
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(OUT))
	vp = SubViewport.new()
	vp.size = TILE
	vp.disable_3d = true
	vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	root.add_child(vp)
	var bg := ColorRect.new()
	bg.color = Color(0.93, 0.93, 0.93)
	bg.size = Vector2(TILE)
	bg.z_index = RenderingServer.CANVAS_ITEM_Z_MIN
	bg.z_as_relative = false
	vp.add_child(bg)
	rig = _make("rigid")
	mesh = _make("mesh") as MeshCharacter
	sdr = SkeletonDebugRenderer.new()
	sdr.attach(mesh)
	sdr.line_px = 2.5
	sdr.show_origin = false

	# ---- probe tiles
	var probes := {"arm_near": ["elbow_near", "forearm_near"], "leg_near": ["knee_near", "shin_near"],
		"arm_far": ["elbow_far", "forearm_far"], "leg_far": ["knee_far", "shin_far"], "torso": ["abdomen", "chest"]}
	for pid: String in probes.keys():
		var joint: String = probes[pid][0]
		var bone: String = probes[pid][1]
		_frame_on(joint)
		for ang: int in [0, 15, 30, 45, 60, 90]:
			var a := float(ang) if pid != "torso" else float(ang) / 3.0     # torso: 0..30 deg chest lean
			_pose_both({bone: _anat(bone, a)})
			for which: String in ["rigid", "mesh"]:
				_show(which)
				await _cap("probe_%s_%02d_%s.png" % [pid, ang, which])
		manifest["probes"][pid] = {"joint": joint, "bone": bone, "angles": [0, 15, 30, 45, 60, 90], "torso_angle_scale": 1.0 / 3.0 if pid == "torso" else 1.0}
	_pose_both({})

	# ---- motion frames (one full cycle each)
	var motions := {"arm_near": "elbow_near", "leg_near": "knee_near", "torso": "abdomen"}
	for mo: String in motions.keys():
		_frame_on(motions[mo])
		for f in FRAMES:
			var t := float(f) / float(FRAMES)
			var s := sin(TAU * t)
			var c := 0.5 - 0.5 * cos(TAU * t)
			var pose := {}
			match mo:
				"arm_near":
					pose = {"upper_arm_near": _anat("upper_arm_near", 20.0 * s), "forearm_near": _anat("forearm_near", 85.0 * c)}
				"leg_near":
					pose = {"thigh_near": _anat("thigh_near", 25.0 * s), "shin_near": _anat("shin_near", 85.0 * c), "foot_near": _anat("foot_near", 10.0 * s)}
				"torso":
					pose = {"spine": _anat("spine", 8.0 * s), "chest": _anat("chest", 18.0 * s)}
			_pose_both(pose)
			for which: String in ["rigid", "mesh", "mesh_skeleton"]:
				_show(which)
				await _cap("motion_%s_f%02d_%s.png" % [mo, f, which])
		manifest["motions"][mo] = {"frames": FRAMES, "focus_joint": motions[mo], "panels": ["rigid (Module 04)", "mesh two-bone (Module 05 temporary weights)", "mesh + skeleton"]}
	_pose_both({})
	manifest["godot_version"] = Engine.get_version_info()["string"]
	manifest["adapter"] = RenderingServer.get_video_adapter_name()
	manifest["note"] = "TEMPORARY smoke-test weights (mesh_smoke_test_weights.json); not production skinning"
	var fo := FileAccess.open(OUT + "deform_manifest.json", FileAccess.WRITE)
	fo.store_string(JSON.stringify(manifest, "  "))
	fo.close()
	print("deformation smoke renders written")
	quit(0)
