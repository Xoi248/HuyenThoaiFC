class_name FootballDemo22
extends Node2D
## Module 08 multi-character football demo: 22 production characters on a simple pitch, each with its own AnimPlayer driven through
## FootballAnimLibrary (registry + transition profiles). A DEMO CONTROLLER (this script) moves the characters for the preview and
## requests actions on a fixed, seeded timeline - it is not match AI, applies no football rules and decides no outcome.
## Groups: idle, run, dribble, pass, shoot, reaction (+ goalkeepers). CharacterDepthSorter orders the players by logical ground y.

const SCENE := "res://scenes/characters/MeshBaseCharacterWeighted_v3.tscn"
const HEIGHT := 120.0
var lib: FootballAnimLibrary
var rig: AnimRig
var sorter: CharacterDepthSorter
var chars: Array[MeshCharacter] = []
var players: Array[AnimPlayer] = []
var plan: Array = []                    # per player: {group, base, vx, actions: [[t, id]]}
var t := 0.0
var events := 0
var gameplay_events := 0
var auto := true


func _ready() -> void:
	lib = FootballAnimLibrary.get_default()
	rig = AnimRig.get_default()
	var pitch := ColorRect.new()
	pitch.color = Color(0.2, 0.44, 0.22)
	pitch.size = Vector2(1600, 900)
	pitch.z_index = -100
	add_child(pitch)
	for x: int in [0, 800, 1599]:
		var l := Line2D.new()
		l.points = PackedVector2Array([Vector2(x, 0), Vector2(x, 900)])
		l.default_color = Color(1, 1, 1, 0.5)
		l.width = 3
		l.z_index = -99
		add_child(l)
	sorter = CharacterDepthSorter.new()
	add_child(sorter)
	var groups := ["idle", "run", "dribble", "pass", "shoot", "reaction"]
	for i in 22:
		var team := 0 if i < 11 else 1
		var c: MeshCharacter = (load(SCENE) as PackedScene).instantiate()
		sorter.add_child(c)
		if c.pose == null:
			c.build_character()
		c.set_visual_height(HEIGHT)
		var gk := (i % 11) == 0
		var row := (i % 11) / 4
		var base := Vector2(170 + team * 1260 if gk else 300 + team * 560 + ((i % 11) % 4) * 120, 450 if gk else 230 + row * 230 + ((i * 37) % 60))
		c.position = base
		if team == 1:
			c.modulate = Color(0.85, 0.9, 1.15)
		chars.append(c)
		var p := AnimPlayer.new()
		p.auto_process = false
		add_child(p)
		p.setup(c, rig)
		p.anim_event.connect(func(_e: String, _tt: float, _pl: Dictionary, _b: Variant) -> void: events += 1)
		p.gameplay_event.connect(func(_e: String, _pl: Dictionary, _s: int) -> void: gameplay_events += 1)
		players.append(p)
		var g: String = "goalkeeper" if gk else groups[i % groups.size()]
		var acts := []
		match g:
			"idle":
				acts = [[0.0, "idle"], [2.5, "walk"], [4.5, "idle"]]
			"run":
				acts = [[0.0, "run"], [2.0, "sprint"], [3.6, "run"], [5.0, "run_stop"], [5.5, "idle"]]
			"dribble":
				acts = [[0.0, "dribble_run"], [2.4, "turn_with_ball"], [3.0, "dribble_walk"], [5.0, "idle"]]
			"pass":
				acts = [[0.0, "run"], [1.2, "short_pass"], [2.2, "idle"], [3.4, "long_pass"], [4.6, "idle"]]
			"shoot":
				acts = [[0.0, "run"], [1.5, "normal_shot"], [2.6, "idle"], [3.6, "power_shot"], [4.9, "celebration"]]
			"reaction":
				acts = [[0.0, "idle"], [1.0, "jump"], [1.6, "landing"], [2.2, "standing_tackle"], [3.0, "hit_reaction"], [3.8, "disappointed"]]
			"goalkeeper":
				acts = [[0.0, "gk_ready"], [2.0, "gk_catch"], [3.0, "gk_ready"], [4.2, "gk_dive"]]
		plan.append({"group": g, "base": base, "vx": 0.0, "actions": acts, "next": 0, "dir": -1.0 if team == 1 else 1.0})
		if team == 1:
			c.scale.x = -absf(c.scale.x)            # mirrored 3/4 preview (whole visual flipped, ground anchor kept)


func replay() -> void:
	t = 0.0
	for i in players.size():
		plan[i]["next"] = 0
		chars[i].position = plan[i]["base"]
		players[i].stop()
		players[i].reset_to_rest()


## deterministic step (tests and captures); the demo controller moves characters for locomotion clips only (preview speed from
## clip metadata.locomotion.virtual_speed_px_s scaled to the character height) - this is presentation, not gameplay movement
func step(dt: float) -> void:
	t += dt
	for i in players.size():
		var pl: Dictionary = plan[i]
		var acts: Array = pl["actions"]
		while int(pl["next"]) < acts.size() and float(acts[int(pl["next"])][0]) <= t:
			lib.play(players[i], String(acts[int(pl["next"])][1]), true)
			pl["next"] = int(pl["next"]) + 1
		var p := players[i]
		p.advance(dt)
		if p.state == AnimPlayer.State.FINISHED and p.clip != null and p.clip.looping:
			p.play(p.clip)
		var v := 0.0
		if p.clip != null:
			var loc: Variant = (p.clip.data.get("metadata", {}) as Dictionary).get("locomotion")
			if loc is Dictionary:
				v = float((loc as Dictionary).get("virtual_speed_px_s", 0.0)) * HEIGHT / 1170.0
		var c := chars[i]
		c.position.x += v * dt * float(pl["dir"])
		if c.position.x > 1500 or c.position.x < 100:
			pl["dir"] = -float(pl["dir"])
			c.scale.x = -c.scale.x
	sorter.sort_now()
	if auto and t > 6.0:
		replay()


func _process(delta: float) -> void:
	if auto:
		step(delta)
