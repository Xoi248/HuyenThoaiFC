extends Node2D
## CharacterMultiInstanceTest — 1 / 11 / 22 instances at gameplay size; keys 1/2/3 switch the count,
## R rebuilds all instances, F toggles FPS label. FPS shown is Engine.get_frames_per_second() measured live;
## nothing is written to reports from here (see tests/character_assembly/run_assembly_tests.gd).

const DEFINITION_PATH := "res://assets/characters/base/metadata/character_definition.json"
const COUNTS := [1, 11, 22]

@export var gameplay_height: float = 96.0
@export var instance_count: int = 22

var instances: Array[CharacterAssembler] = []
var sorter: CharacterDepthSorter
var label: Label


func _ready() -> void:
	var cam := Camera2D.new()
	cam.position = Vector2(560, 300)
	add_child(cam)
	var bg := ColorRect.new()
	bg.color = Color(0.18, 0.52, 0.22)
	bg.position = Vector2(-200, -200)
	bg.size = Vector2(1600, 1100)
	bg.z_index = -10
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
	for a: CharacterAssembler in instances:
		sorter.remove_child(a)
		a.free()
	instances.clear()
	for i in count:
		var a := CharacterAssembler.new()
		a.name = "Player%02d" % i
		a.build_on_ready = false
		sorter.add_child(a)
		if a.load_definition(DEFINITION_PATH):
			a.build_character()
			a.set_visual_height(gameplay_height)
		# 11 per row; draw order comes from CharacterDepthSorter (ground Y), see TD-09
		a.position = Vector2(60 + (i % 11) * 100, 140 + int(i / 11.0) * 220 + (i % 2) * 40)
		instances.append(a)
	instance_count = count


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
			for a: CharacterAssembler in instances:
				a.build_character()
				a.set_visual_height(gameplay_height)
		elif k == KEY_F:
			label.visible = not label.visible


func _process(_delta: float) -> void:
	if label.visible:
		label.text = "instances=%d  height=%.0fpx  FPS(live)=%d  textures cached=%d  [1/2/3 count, R rebuild]" % [
			instances.size(), gameplay_height, Engine.get_frames_per_second(), CharacterAssembler.texture_cache_size()]
