class_name AnimClipLibrary
extends RefCounted
## Module 07 - shared, immutable runtime clips. A clip file is parsed + validated + compiled ONCE per process and the
## same AnimClip object is shared by every AnimPlayer (22 players -> 1 copy of the data). Players never write to it.

static var _cache: Dictionary = {}      # path -> AnimClip
static var _reports: Dictionary = {}    # path -> validation report
static var loads := 0                   # number of real file parses (cache misses), for tests / benchmark


## returns null when the file is unreadable or the clip is REJECTED (see last_report(path))
static func get_clip(path: String, rig: AnimRig = null) -> AnimClip:
	if _cache.has(path):
		return _cache[path]
	var c := AnimClip.load_file(path)
	loads += 1
	if c == null:
		_reports[path] = {"status": "REJECTED", "errors": [{"code": "E_READ", "message": "cannot read %s" % path}]}
		return null
	var rep := AnimValidator.validate(c.data, rig, 0)
	_reports[path] = rep
	if rep["status"] == "REJECTED":
		return null
	_cache[path] = c
	return c


static func last_report(path: String) -> Dictionary:
	return _reports.get(path, {})


static func cached_count() -> int:
	return _cache.size()


static func clear() -> void:
	_cache.clear()
	_reports.clear()
