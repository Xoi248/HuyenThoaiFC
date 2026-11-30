extends SceneTree
## Test 12 — actual Godot rendering. Needs a real rendering context (NOT --headless):
##   godot --path . --rendering-driver opengl3 -s res://tests/character_assembly/render_validation.gd
## (Linux CI: wrap with `xvfb-run -s "-screen 0 1920x1400x24"`.)
## Outputs (res://tests/character_assembly/results/):
##   godot_idle_render.png            rest pose, scale 1, viewport = source size, transparent bg
##   godot_idle_render_nearest.png    same with nearest filtering (isolates filtering from placement)
##   godot_gameplay_scale_preview.png 64/96/128/192/256 px on pitch green
##   godot_multi_instance_preview.png 22 instances @ 96 px
##   godot_render_info.json           renderer / adapter / frame timings (measured, labelled with the adapter)
## Then compare with: python3 tools/character_factory/character_assembly/validate_render.py

const DEF := "res://assets/characters/base/metadata/character_definition.json"
const OUT_DIR := "res://tests/character_assembly/results/"


func _initialize() -> void:
	_run.call_deferred()


func _frames(n: int) -> void:
	for i in n:
		await process_frame


func _capture(vp: SubViewport, file: String) -> Vector2i:
	await _frames(3)
	await RenderingServer.frame_post_draw
	var img := vp.get_texture().get_image()
	img.save_png(OUT_DIR + file)
	print("saved ", OUT_DIR + file, " ", img.get_size(), " format=", img.get_format())
	return img.get_size()


func _make_vp(size: Vector2i, transparent: bool) -> SubViewport:
	var vp := SubViewport.new()
	vp.size = size
	vp.transparent_bg = transparent
	vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	vp.disable_3d = true
	root.add_child(vp)
	return vp


func _run() -> void:
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(OUT_DIR))
	var d := CharacterDefinition.load_from_file(DEF)
	if not d.is_valid():
		push_error("definition invalid: %s" % [d.errors])
		quit(1)
		return
	var info := {"godot_version": Engine.get_version_info()["string"],
		"rendering_method": RenderingServer.get_current_rendering_method(),
		"rendering_driver": RenderingServer.get_current_rendering_driver_name(),
		"adapter": RenderingServer.get_video_adapter_name(), "vendor": RenderingServer.get_video_adapter_vendor()}

	# --- 1. rest pose @ scale 1, viewport = source size, transparent
	for mode: Array in [["godot_idle_render.png", CanvasItem.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS],
			["godot_idle_render_nearest.png", CanvasItem.TEXTURE_FILTER_NEAREST]]:
		var vp := _make_vp(Vector2i(d.source_size), true)
		var a := CharacterAssembler.new()
		a.build_on_ready = false
		a.texture_filter_mode = mode[1]
		vp.add_child(a)
		a.load_definition(DEF)
		a.build_character()
		a.position = d.origin            # Character Origin -> its source pixel, so parts land on source pixels
		var cap_size: Vector2i = await _capture(vp, mode[0])
		info[mode[0]] = {"size": cap_size, "validate_assembly": a.validate_assembly()["passed"]}
		vp.queue_free()

	# --- 2. gameplay sizes on pitch green
	var heights: Array[float] = [64.0, 96.0, 128.0, 192.0, 256.0]
	var gvp := _make_vp(Vector2i(1000, 340), false)
	var bg := ColorRect.new()
	bg.color = Color(0.18, 0.52, 0.22)
	bg.size = Vector2(1000, 340)
	gvp.add_child(bg)
	var x := 60.0
	for h: float in heights:
		var g := CharacterAssembler.new()
		g.build_on_ready = false
		gvp.add_child(g)
		g.load_definition(DEF)
		g.build_character()
		g.set_visual_height(h)
		g.position = Vector2(x + h * 0.25, 300)
		x += h * 0.5 + 60.0
	var g_size: Vector2i = await _capture(gvp, "godot_gameplay_scale_preview.png")
	info["gameplay_scale_preview"] = {"heights": heights, "size": g_size}
	gvp.queue_free()

	# --- 3. 22 instances @ 96 px + measured frame times (labelled with the adapter; llvmpipe numbers are NOT device numbers)
	var mvp := _make_vp(Vector2i(1200, 560), false)
	var bg2 := ColorRect.new()
	bg2.color = Color(0.18, 0.52, 0.22)
	bg2.size = Vector2(1200, 560)
	mvp.add_child(bg2)
	var sorter := CharacterDepthSorter.new()
	mvp.add_child(sorter)
	var t0 := Time.get_ticks_usec()
	for i in 22:
		var m := CharacterAssembler.new()
		m.build_on_ready = false
		sorter.add_child(m)
		m.load_definition(DEF)
		m.build_character()
		m.set_visual_height(96.0)
		m.position = Vector2(60 + (i % 11) * 105, 200 + int(i / 11.0) * 240 + (i % 2) * 30)
	var build_ms := (Time.get_ticks_usec() - t0) / 1000.0
	sorter.sort_now()
	var m_size: Vector2i = await _capture(mvp, "godot_multi_instance_preview.png")
	info["multi_instance_preview"] = {"instances": 22, "build_all_ms": build_ms,
		"texture_cache_entries": CharacterAssembler.texture_cache_size(), "size": m_size}
	var samples: Array[float] = []
	var last := Time.get_ticks_usec()
	for i in 120:
		await process_frame
		var now := Time.get_ticks_usec()
		samples.append((now - last) / 1000.0)
		last = now
	samples.sort()
	info["multi_instance_frame_ms"] = {"frames": samples.size(), "median": samples[samples.size() / 2],
		"p95": samples[int(samples.size() * 0.95)],
		"note": "frame time of this test process incl. vsync; only meaningful for the reported adapter"}
	mvp.queue_free()

	var f := FileAccess.open(OUT_DIR + "godot_render_info.json", FileAccess.WRITE)
	f.store_string(JSON.stringify(info, "  "))
	f.close()
	print(JSON.stringify(info))
	quit(0)
