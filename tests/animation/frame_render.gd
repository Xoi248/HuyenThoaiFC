extends SceneTree
## Module 08 generic frame renderer (rendering context, NOT --headless). Godot draws every character pixel with the production
## scene (accepted 06.2 rig, corrective off); Python only composes / labels (tools/animation_authoring/review_08.py).
##   xvfb-run -a godot --path . --rendering-driver opengl3 -s res://tests/animation/frame_render.gd -- --jobs=/abs/jobs.json
## jobs.json: {"out_dir": abs, "views": [{"name", "w", "h", "bg": [r,g,b] | null, "frames": N (default 1), "dt": s,
##   "chars": [{"x", "y", "scale", "mirror": bool, "modulate": [r,g,b],
##              "clip": res path, "t0": s, "speed": 1, "loop_override": -1|0|1        (sampled clip, seek per frame)
##              | "pose": {bone: deg}, "pos": {"root": [x, y]}                         (static pose)
##              | "actions": [{"frame": k, "play": res path, "blend": s, "ground_aware": bool}]  (runtime AnimPlayer, advance dt)
##                 (Module 08.3: "transition": true -> FootballAnimLibrary.transition = the Golden bridge for the 15 tabled pairs)
##   }]}]}
## Writes <out_dir>/<name>.png (frames == 1) or <out_dir>/<name>/NNN.png, and <out_dir>/render_meta.json with the
## character -> viewport transform of every character and the runtime state of player-driven characters per frame.

const SCENE := "res://scenes/characters/MeshBaseCharacterWeighted_v3.tscn"
var jobs_path := ""
var meta := {"views": {}}


func _initialize() -> void:
	for a: String in OS.get_cmdline_user_args():
		if a.begins_with("--jobs="):
			jobs_path = a.substr(7)
	_run.call_deferred()


func _clip_of(cache: Dictionary, p: String) -> AnimClip:
	if not cache.has(p):
		cache[p] = AnimClip.load_file(p)
	return cache[p]


func _pose_clip(rot: Dictionary, pos: Dictionary) -> AnimClip:
	var tr := {}
	for b: Variant in rot.keys():
		tr[String(b)] = {"rotation_delta_degrees": [{"time_seconds": 0.0, "value": float(rot[b])}]}
	if pos.has("root"):
		tr["root"] = {"position_delta_px": [{"time_seconds": 0.0, "value": [float(pos["root"][0]), float(pos["root"][1])]}]}
	return AnimClip.from_dict({"schema": "huyen_thoai_fc.animation_clip", "schema_version": 1, "animation_id": "pose", "rig_family_id": "base_body_v2",
		"duration_seconds": 1.0, "authoring_fps": 30, "loop_mode": "once", "tracks": tr, "events": []})


func _run() -> void:
	var doc: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(jobs_path))
	var out_dir := String(doc["out_dir"])
	DirAccess.make_dir_recursive_absolute(out_dir)
	var rig := AnimRig.get_default()
	var cache := {}
	for v: Dictionary in doc["views"]:
		var vp := SubViewport.new()
		vp.size = Vector2i(int(v["w"]), int(v["h"]))
		vp.disable_3d = true
		vp.transparent_bg = v.get("bg") == null
		vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS
		root.add_child(vp)
		if v.get("bg") != null:
			var r := ColorRect.new()
			r.color = Color(float(v["bg"][0]), float(v["bg"][1]), float(v["bg"][2]))
			r.size = Vector2(vp.size)
			r.z_index = RenderingServer.CANVAS_ITEM_Z_MIN
			r.z_as_relative = false
			vp.add_child(r)
		var chars := []
		var vm := {"chars": [], "frames": []}
		for cd: Dictionary in v["chars"]:
			var c: MeshCharacter = (load(SCENE) as PackedScene).instantiate()
			vp.add_child(c)
			if c.pose == null:
				c.build_character()
			var sc := float(cd.get("scale", 1.0))
			c.scale = Vector2(-sc if bool(cd.get("mirror", false)) else sc, sc)
			c.position = Vector2(float(cd["x"]), float(cd["y"]))
			if cd.has("modulate"):
				c.modulate = Color(float(cd["modulate"][0]), float(cd["modulate"][1]), float(cd["modulate"][2]))
			if cd.has("diag_textures"):           # Module 08.1: diagnostic texture pass (production files untouched): every Polygon2D /
				# Sprite2D whose texture resource_path is a key gets the diagnostic image (same size, same UVs) for this render only
				var dmap: Dictionary = cd["diag_textures"]
				for n: Node in c.find_children("*", "", true, false):
					var tex: Texture2D = null
					if n is Polygon2D:
						tex = (n as Polygon2D).texture
					elif n is Sprite2D:
						tex = (n as Sprite2D).texture
					var key := tex.resource_path.get_file() if tex != null else ""
					if tex != null and dmap.has(key):
						var img := Image.load_from_file(String(dmap[key]))
						var it := ImageTexture.create_from_image(img)
						if n is Polygon2D:
							(n as Polygon2D).texture = it
						else:
							(n as Sprite2D).texture = it
						(n as CanvasItem).texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
			if cd.has("visible_parts"):           # Module 08E: render only the joined parts of a joint (Module 06 seam-gap method)
				var keep: Array = cd["visible_parts"]
				for n: Node in c.find_children("*", "", true, false):
					if n is Polygon2D or n is Sprite2D:
						(n as CanvasItem).visible = String(n.name) in keep
			var p := AnimPlayer.new()
			p.auto_process = false
			vp.add_child(p)
			p.setup(c, rig)
			if cd.has("pose"):
				p.play(_pose_clip(cd["pose"], cd.get("pos", {})))
				p.pause()
				p.seek(0.0)
			elif cd.has("clip"):
				p.play(_clip_of(cache, String(cd["clip"])))
				p.loop_override = int(cd.get("loop_override", -1))
				p.pause()
			chars.append({"c": c, "p": p, "d": cd})
		await process_frame
		for e: Dictionary in chars:
			var xf: Transform2D = (e["c"] as MeshCharacter).visual_root.get_global_transform() if (e["c"] as MeshCharacter).visual_root != null else (e["c"] as Node2D).get_global_transform()
			vm["chars"].append({"xf": [xf.x.x, xf.x.y, xf.y.x, xf.y.y, xf.origin.x, xf.origin.y]})
		var n := int(v.get("frames", 1))
		var dt := float(v.get("dt", 1.0 / 30.0))
		for k in n:
			var fstate := []
			for e: Dictionary in chars:
				var cd: Dictionary = e["d"]
				var p: AnimPlayer = e["p"]
				if cd.has("clip") and not cd.has("actions"):
					var cl: AnimClip = p.clip
					var tt := float(cd.get("t0", 0.0)) + float(k) * dt * float(cd.get("speed", 1.0))
					if cl.looping:
						tt = fposmod(tt, cl.duration)
					p.seek(minf(tt, cl.duration))
					fstate.append({"t": tt})
				elif cd.has("actions"):
					for act: Dictionary in cd["actions"]:
						if int(act["frame"]) == k:
							var prof := {"blend_seconds": float(act.get("blend", 0.0)), "ground_aware": bool(act.get("ground_aware", false)),
								"phase_match": bool(act.get("phase_match", false))}
							if act.has("profile"):        # Module 08.2: a registry transition profile entry (Golden opt-in keys included)
								prof = FootballAnimLibrary.profile_args(act["profile"], p.clip != null)
							if act.has("seek"):
								p.play(_clip_of(cache, String(act["play"])))
								p.seek(float(act["seek"]))
								continue
							if bool(act.get("transition", false)):   # Module 08.3: FootballAnimLibrary.transition (Golden bridge when tabled)
								var lc := FootballAnimLibrary.get_default().clip(String(act["play"]).get_file().get_basename())
								FootballAnimLibrary.get_default().transition(p, lc if lc != null else _clip_of(cache, String(act["play"])))
								continue
							p.play_with_profile(_clip_of(cache, String(act["play"])), prof)
					fstate.append(p.debug_state())
					p.advance(dt)
			vm["frames"].append(fstate)
			for i in 2:
				await process_frame
			await RenderingServer.frame_post_draw
			var f := ("%s/%s.png" % [out_dir, v["name"]]) if n == 1 else ("%s/%s/%03d.png" % [out_dir, v["name"], k])
			DirAccess.make_dir_recursive_absolute(f.get_base_dir())
			vp.get_texture().get_image().save_png(f)
		meta["views"][String(v["name"])] = vm
		vp.queue_free()
		await process_frame
	var fo := FileAccess.open(out_dir + "/render_meta.json", FileAccess.WRITE)
	fo.store_string(JSON.stringify(meta))
	fo.close()
	quit(0)
