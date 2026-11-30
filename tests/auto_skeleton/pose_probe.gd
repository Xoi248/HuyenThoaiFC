extends SceneTree
## Pose probes P00-P14 and motion probes, rendered by Godot (needs a rendering context, NOT --headless):
##   godot --path . --rendering-driver opengl3 -s res://tests/auto_skeleton/pose_probe.gd
## Writes PNG tiles/frames into res://tests/auto_skeleton/results/pose_probe/ ; Python only packs sheets/GIFs.
## Textures are RIGID (no mesh until Module 05): elbows/knees move the child bones, the one-piece arm/leg texture does not bend.

const CDEF := "res://assets/characters/base/metadata/character_definition.json"
const OUT := "res://tests/auto_skeleton/results/pose_probe/"
const TILE := Vector2i(420, 640)
const HEIGHT := 560.0
const FRAMES := 48

var vp: SubViewport
var rig: RiggedCharacter
var dr: SkeletonDebugRenderer
var manifest := {"poses": [], "motions": {}}


func _initialize() -> void:
	_run.call_deferred()


func _cap(file: String) -> void:
	for i in 2:
		await process_frame
	await RenderingServer.frame_post_draw
	vp.get_texture().get_image().save_png(OUT + file)


func _mode(m: String) -> void:
	rig.visual_root.visible = m != "skeleton"
	dr.visible = m != "rigid"
	dr.veil_alpha = 0.55 if m == "overlay" else 0.0


func _anat(bone: String, deg: float) -> Dictionary:
	return {"rotation": deg_to_rad(deg) * rig.pose.anatomical_sign(bone), "position": Vector2.ZERO}


func _run() -> void:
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
	rig = RiggedCharacter.new()
	rig.build_on_ready = false
	vp.add_child(rig)
	rig.load_definition(CDEF)
	rig.build_character()
	rig.set_visual_height(HEIGHT)
	rig.position = Vector2(TILE.x * 0.52, TILE.y - 40)
	dr = SkeletonDebugRenderer.new()
	dr.attach(rig)
	dr.line_px = 3.0
	dr.show_origin = true

	for p: Dictionary in SkeletonPoseProbes.POSES:
		rig.pose.apply_pose(SkeletonPoseProbes.to_pose(p, rig.pose))
		for m: String in ["skeleton", "overlay", "rigid"]:
			_mode(m)
			await _cap("%s_%s.png" % [p["id"], m])
		var joints := {}
		for j: String in ["hand_near_end", "hand_far_end", "toe_near_end", "toe_far_end", "head_centre"]:
			joints[j] = rig.pose.get_joint_character_position(j)
		manifest["poses"].append({"id": p["id"], "name": p["name"], "deltas_deg": _deg(rig.pose.capture_pose()), "joint_positions_character": joints})
	rig.reset_to_rest_pose()

	var p00 := SkeletonPoseProbes.to_pose(SkeletonPoseProbes.find("P00"), rig.pose)
	var p12 := SkeletonPoseProbes.to_pose(SkeletonPoseProbes.find("P12"), rig.pose)
	var p13 := SkeletonPoseProbes.to_pose(SkeletonPoseProbes.find("P13"), rig.pose)
	var p14 := SkeletonPoseProbes.to_pose(SkeletonPoseProbes.find("P14"), rig.pose)
	var motions := ["head_tilt", "arm_bend", "leg_bend", "full_pose_transition"]
	_mode("overlay")
	for mo: String in motions:
		var hashes := {}
		for f in FRAMES:
			var t := float(f) / float(FRAMES)
			var s := sin(TAU * t)
			var c := 0.5 - 0.5 * cos(TAU * t)
			var pose := {}
			match mo:
				"head_tilt":
					pose = {"head": {"rotation": deg_to_rad(12.0 * s), "position": Vector2.ZERO}, "neck": {"rotation": deg_to_rad(5.0 * s), "position": Vector2.ZERO}}
				"arm_bend":
					pose = {"shoulder_near": _anat("shoulder_near", 8.0 * c), "upper_arm_near": _anat("upper_arm_near", 30.0 * s),
						"forearm_near": _anat("forearm_near", 85.0 * c), "hand_near": _anat("hand_near", 15.0 * s),
						"upper_arm_far": _anat("upper_arm_far", -30.0 * s), "forearm_far": _anat("forearm_far", 85.0 * c)}
				"leg_bend":
					pose = {"thigh_near": _anat("thigh_near", 35.0 * s), "shin_near": _anat("shin_near", 70.0 * c),
						"foot_near": _anat("foot_near", 18.0 * s), "toe_near": _anat("toe_near", 12.0 * c),
						"thigh_far": _anat("thigh_far", -30.0 * s), "shin_far": _anat("shin_far", 50.0 * c), "foot_far": _anat("foot_far", -15.0 * s)}
				"full_pose_transition":
					var seq := [p00, p12, p13, p14, p00]
					var k := t * 4.0
					var i := mini(int(k), 3)
					pose = SkeletonPoseProbes.blend(seq[i], seq[i + 1], smoothstep(0.0, 1.0, k - i))
			rig.pose.apply_pose(pose)
			var file := "%s_f%02d.png" % [mo, f]
			await _cap(file)
			hashes[hash(rig.pose.capture_pose())] = true
		manifest["motions"][mo] = {"frames": FRAMES, "distinct_pose_states": hashes.size(), "mode": "overlay (skeleton over rigid textures)"}
	rig.reset_to_rest_pose()
	manifest["godot_version"] = Engine.get_version_info()["string"]
	manifest["adapter"] = RenderingServer.get_video_adapter_name()
	manifest["note"] = "textures are rigid; no mesh skinning in Module 04"
	var fo := FileAccess.open(OUT + "pose_probe_manifest.json", FileAccess.WRITE)
	fo.store_string(JSON.stringify(manifest, "  "))
	fo.close()
	print("pose probes written")
	quit(0)


func _deg(pose: Dictionary) -> Dictionary:
	var out := {}
	for k: String in pose.keys():
		out[k] = snappedf(rad_to_deg(float((pose[k] as Dictionary)["rotation"])), 0.01)
	return out
