extends Node2D
## MeshMultiInstanceTest — 1 / 11 / 22 hybrid mesh players (7 Polygon2D + 3 Sprite2D each), own Skeleton2D each.
## Keys: 1/2/3 = count, R = rebuild all, S = toggle sine motion test, F = info label.
## Draw order: CharacterDepthSorter (unchanged from Module 03.1).

const COUNTS := [1, 11, 22]

@export var gameplay_height: float = 96.0
@export var instance_count: int = 22
@export var animate: bool = true

var sorter: CharacterDepthSorter
var players: Array[MeshCharacter] = []
var label: Label
var t: float = 0.0


func _ready() -> void:
	var cam := Camera2D.new()
	cam.position = Vector2(580, 300)
	add_child(cam)
	var bg := ColorRect.new()
	bg.color = Color(0.18, 0.52, 0.22)
	bg.position = Vector2(-200, -200)
	bg.size = Vector2(1700, 1100)
	bg.z_index = RenderingServer.CANVAS_ITEM_Z_MIN
	bg.z_as_relative = false
	add_child(bg)
	var ui := CanvasLayer.new()
	add_child(ui)
	label = Label.new()
	label.position = Vector2(10, 10)
	ui.add_child(label)
	sorter = CharacterDepthSorter.new()
	sorter.name = "Players"
	add_child(sorter)
	spawn(instance_count)


func spawn(count: int) -> void:
	for p: MeshCharacter in players:
		sorter.remove_child(p)
		p.free()
	players.clear()
	for i in count:
		var r := MeshCharacter.new()
		r.render_mode = "mesh_smoke_two_bone"
		r.name = "Player%02d" % i
		r.build_on_ready = false
		sorter.add_child(r)
		if r.load_definition("res://assets/characters/base/metadata/character_definition.json"):
			r.build_character()
			r.set_visual_height(gameplay_height)
		r.position = Vector2(60 + (i % 11) * 105, 160 + int(i / 11.0) * 230 + (i % 2) * 35)
		players.append(r)
	instance_count = count


func _process(delta: float) -> void:
	t += delta
	if animate:
		for i in players.size():
			var p := players[i]
			if p.pose == null:
				continue
			var ph := t * 3.0 + i * 0.7
			p.pose.set_bone_rotation_delta("head", sin(ph) * 0.12)
			p.pose.set_bone_rotation_delta("thigh_near", sin(ph) * 0.35 * p.pose.anatomical_sign("thigh_near"))
			p.pose.set_bone_rotation_delta("thigh_far", -sin(ph) * 0.35 * p.pose.anatomical_sign("thigh_far"))
			p.pose.set_bone_rotation_delta("shin_near", (0.6 + 0.5 * sin(ph)) * p.pose.anatomical_sign("shin_near"))
			p.pose.set_bone_rotation_delta("forearm_near", (0.6 + 0.5 * sin(ph)) * p.pose.anatomical_sign("forearm_near"))
	if label.visible:
		label.text = "mesh players=%d  height=%.0fpx  FPS(live)=%d  [1/2/3, R rebuild, S motion]" % [
			players.size(), gameplay_height, Engine.get_frames_per_second()]


func _unhandled_input(event: InputEvent) -> void:
	if event is InputEventKey and (event as InputEventKey).pressed:
		var k := (event as InputEventKey).keycode
		if k == KEY_1:
			spawn(COUNTS[0])
		elif k == KEY_2:
			spawn(COUNTS[1])
		elif k == KEY_3:
			spawn(COUNTS[2])
		elif k == KEY_R:
			for p: MeshCharacter in players:
				p.build_character()
				p.set_visual_height(gameplay_height)
		elif k == KEY_S:
			animate = not animate
			if not animate:
				for p: MeshCharacter in players:
					p.reset_to_rest_pose()
		elif k == KEY_F:
			label.visible = not label.visible
