extends SceneTree
## Two-way sync between the ASCII maps (resources/levels/level_<N>.txt) and the
## baked scenes (scenes/levels/level_<N>.tscn), driven by
## resources/levels/sync_state.json.
##
## Usage:
##   godot --headless --path . --script res://tools/sync_levels.gd [-- [options] [N...]]
## Options:
##   --verify          check only, never writes any file: export every scene in
##                     memory and compare with its map; non-zero on mismatch
##                     (tools/check_levels.sh step 1 uses this)
##   --prefer map      when both sides changed, the map wins (bake)
##   --prefer scene    when both sides changed, the scene wins (export)
## Positional positive integers limit the run to those levels. Levels are
## discovered by scanning both res://scenes/levels/level_<N>.tscn and
## res://resources/levels/level_<N>.txt (N a positive integer) and merging the
## two sets; there is no hardcoded level list.
##
## State file: { "<N>": { "map_sha256": "<hex>", "scene_sha256": "<hex>" }, ... }
## storing the sha256 of the file bytes on both sides as of the last sync.
##
## Per level:
##   neither side changed -> up-to-date, skipped
##   only the map changed -> bake (map overwrites scene)
##   only the scene changed -> export (scene overwrites map)
##   both changed -> conflict: diff summary, non-zero exit unless --prefer
##   no state record / missing state file -> map wins (ASCII is authoritative)
##   only a map -> bake; only a scene -> export

const LevelMapExportScript := preload("res://tools/level_map_export.gd")
const BakerScript := preload("res://tools/bake_level_from_map.gd")
const ExporterScript := preload("res://tools/export_level_map.gd")

const STATE_PATH := "res://resources/levels/sync_state.json"

var _state: Dictionary = {}
var _state_dirty := false


func _init() -> void:
	# In --script mode autoloads are registered after SceneTree._init(); the
	# bake/export helpers load scene scripts that reference them, so run on the
	# first deferred call instead.
	_run.call_deferred()


func _run() -> void:
	var parsed := _parse_args()
	if not bool(parsed["ok"]):
		quit(1)
		return
	var verify: bool = parsed["verify"]
	var prefer: String = parsed["prefer"]
	var indices: Array[int] = parsed["indices"]
	if indices.is_empty():
		indices = LevelMapExportScript.discover_level_indices()
		if indices.is_empty():
			printerr("sync_levels: no levels found under %s or %s" % [
				LevelMapExportScript.LEVEL_SCENE_DIR, LevelMapExportScript.LEVEL_MAP_DIR])
			quit(1)
			return

	if verify:
		var all_ok := true
		for index in indices:
			if not _verify_level(index):
				all_ok = false
		if not all_ok:
			printerr("sync_levels: verify FAILED (no files were written)")
			quit(1)
			return
		print("sync_levels: verify OK (%d level(s))" % indices.size())
		quit(0)
		return

	_load_state()
	for index in indices:
		if not _sync_level(index, prefer):
			_save_state()
			quit(1)
			return
	if not _save_state():
		quit(1)
		return
	quit(0)


func _parse_args() -> Dictionary:
	var verify := false
	var prefer := ""
	var indices: Array[int] = []
	var args := OS.get_cmdline_user_args()
	var i := 0
	while i < args.size():
		var arg: String = args[i]
		if arg == "--verify":
			verify = true
		elif arg == "--prefer":
			i += 1
			if i >= args.size() or (args[i] != "map" and args[i] != "scene"):
				printerr("sync_levels: --prefer expects 'map' or 'scene'")
				return {"ok": false, "verify": verify, "prefer": prefer, "indices": indices}
			prefer = args[i]
		elif arg.is_valid_int():
			var index := int(arg)
			if index <= 0:
				printerr("sync_levels: level number must be a positive integer, got '%s'" % arg)
				return {"ok": false, "verify": verify, "prefer": prefer, "indices": indices}
			if not indices.has(index):
				indices.append(index)
		else:
			printerr("sync_levels: unknown argument '%s' (usage: --script res://tools/sync_levels.gd [-- [--verify] [--prefer map|scene] [N...]])" % arg)
			return {"ok": false, "verify": verify, "prefer": prefer, "indices": indices}
		i += 1
	indices.sort()
	return {"ok": true, "verify": verify, "prefer": prefer, "indices": indices}


## Returns true when the level is in sync afterwards. Prints the decision and
## either bakes, exports, skips, or reports a conflict (returning false).
func _sync_level(index: int, prefer: String) -> bool:
	var map_path := LevelMapExportScript.map_path(index)
	var scene_path := LevelMapExportScript.scene_path(index)
	var has_map := FileAccess.file_exists(map_path)
	var has_scene := FileAccess.file_exists(scene_path)

	if not has_map and not has_scene:
		printerr("sync_levels: level %d: neither %s nor %s exists" % [index, map_path, scene_path])
		return false
	if has_map and not has_scene:
		print("sync_levels: level %d: map only (no scene) -> baking" % index)
		if not BakerScript.bake_level(index):
			return false
		_record(index, map_path, scene_path)
		return true
	if has_scene and not has_map:
		print("sync_levels: level %d: scene only (no map) -> exporting" % index)
		if not ExporterScript.export_level(index):
			return false
		_record(index, map_path, scene_path)
		return true

	var map_sha := _sha256_file(map_path)
	var scene_sha := _sha256_file(scene_path)
	var entry := _state_entry(index)
	if entry.is_empty():
		print("sync_levels: level %d: no sync record in %s -> treating the map as changed (ASCII wins), baking" % [index, STATE_PATH])
		if not BakerScript.bake_level(index):
			return false
		_record(index, map_path, scene_path)
		return true

	var map_changed := map_sha != String(entry["map_sha256"])
	var scene_changed := scene_sha != String(entry["scene_sha256"])
	if not map_changed and not scene_changed:
		print("sync_levels: level %d: up-to-date" % index)
		return true
	if map_changed and not scene_changed:
		print("sync_levels: level %d: map changed -> baking" % index)
		if not BakerScript.bake_level(index):
			return false
		_record(index, map_path, scene_path)
		return true
	if scene_changed and not map_changed:
		print("sync_levels: level %d: scene changed -> exporting" % index)
		if not ExporterScript.export_level(index):
			return false
		_record(index, map_path, scene_path)
		return true

	if prefer == "map":
		print("sync_levels: level %d: both sides changed; --prefer map -> baking" % index)
		if not BakerScript.bake_level(index):
			return false
		_record(index, map_path, scene_path)
		return true
	if prefer == "scene":
		print("sync_levels: level %d: both sides changed; --prefer scene -> exporting" % index)
		if not ExporterScript.export_level(index):
			return false
		_record(index, map_path, scene_path)
		return true

	print("sync_levels: level %d: CONFLICT — both the map and the scene changed since the last sync" % index)
	print("  map   %s: sha256 %s -> %s" % [map_path, String(entry["map_sha256"]), map_sha])
	print("  scene %s: sha256 %s -> %s" % [scene_path, String(entry["scene_sha256"]), scene_sha])
	_print_conflict_diff(map_path, scene_path)
	printerr("sync_levels: level %d: resolve with --prefer map (bake) or --prefer scene (export)" % index)
	return false


func _record(index: int, map_path: String, scene_path: String) -> void:
	_state[str(index)] = {
		"map_sha256": _sha256_file(map_path),
		"scene_sha256": _sha256_file(scene_path),
	}
	_state_dirty = true


func _state_entry(index: int) -> Dictionary:
	var entry: Variant = _state.get(str(index))
	if not (entry is Dictionary):
		return {}
	var record: Dictionary = entry
	if not (record.get("map_sha256") is String) or not (record.get("scene_sha256") is String):
		return {}
	return record


func _load_state() -> void:
	_state = {}
	if not FileAccess.file_exists(STATE_PATH):
		print("sync_levels: no %s yet; every level is treated as map-changed (ASCII wins)" % STATE_PATH)
		return
	var raw := FileAccess.get_file_as_string(STATE_PATH)
	var parsed: Variant = JSON.parse_string(raw)
	if not (parsed is Dictionary):
		printerr("sync_levels: warning: %s is not readable JSON; treating every level as having no sync record" % STATE_PATH)
		return
	_state = parsed


func _save_state() -> bool:
	if not _state_dirty:
		return true
	var numbers: Array[int] = []
	for key in _state.keys():
		var key_text := String(key)
		if key_text.is_valid_int():
			numbers.append(int(key_text))
	numbers.sort()
	var ordered := {}
	for number in numbers:
		ordered[str(number)] = _state[str(number)]
	var text := JSON.stringify(ordered, "  ", false) + "\n"
	var tmp_path := STATE_PATH + ".tmp"
	var file := FileAccess.open(tmp_path, FileAccess.WRITE)
	if file == null:
		printerr("sync_levels: cannot open %s for writing (%s)" % [tmp_path, error_string(FileAccess.get_open_error())])
		return false
	file.store_string(text)
	file.close()
	var abs_tmp := ProjectSettings.globalize_path(tmp_path)
	if FileAccess.get_file_as_string(tmp_path) != text:
		DirAccess.remove_absolute(abs_tmp)
		printerr("sync_levels: read-back mismatch for %s" % tmp_path)
		return false
	var abs_dst := ProjectSettings.globalize_path(STATE_PATH)
	var rename_err := DirAccess.rename_absolute(abs_tmp, abs_dst)
	if rename_err != OK:
		DirAccess.remove_absolute(abs_tmp)
		printerr("sync_levels: cannot replace %s (%s)" % [STATE_PATH, error_string(rename_err)])
		return false
	_state_dirty = false
	print("sync_levels: wrote %s (%d level(s))" % [STATE_PATH, ordered.size()])
	return true


func _sha256_file(path: String) -> String:
	if not FileAccess.file_exists(path):
		return ""
	var bytes := FileAccess.get_file_as_bytes(path)
	var context := HashingContext.new()
	context.start(HashingContext.HASH_SHA256)
	context.update(bytes)
	return context.finish().hex_encode()


## Read-only parity check: the scene exported in memory must equal the map file
## byte for byte. Never writes anything.
func _verify_level(index: int) -> bool:
	var map_path := LevelMapExportScript.map_path(index)
	var scene_path := LevelMapExportScript.scene_path(index)
	if not FileAccess.file_exists(map_path):
		printerr("sync_levels: verify: level %d: missing map %s (a scene-only level must be exported first)" % [index, map_path])
		return false
	if not FileAccess.file_exists(scene_path):
		printerr("sync_levels: verify: level %d: missing scene %s (a map-only level must be baked first)" % [index, scene_path])
		return false
	var exported := _export_scene_text(scene_path)
	if not bool(exported["ok"]):
		printerr("sync_levels: verify: level %d: %s does not export:" % [index, scene_path])
		for message in exported["errors"]:
			printerr("  " + String(message))
		return false
	var map_text := FileAccess.get_file_as_string(map_path)
	var scene_text := String(exported["text"])
	if scene_text != map_text:
		printerr("sync_levels: verify: level %d: %s and %s are out of sync:" % [index, map_path, scene_path])
		_print_text_diff(map_text, scene_text)
		return false
	print("sync_levels: verify: level %d: OK" % index)
	return true


func _export_scene_text(scene_path: String) -> Dictionary:
	if not FileAccess.file_exists(scene_path):
		return {"ok": false, "text": "", "errors": PackedStringArray(["missing scene %s" % scene_path])}
	var packed := load(scene_path) as PackedScene
	if packed == null:
		return {"ok": false, "text": "", "errors": PackedStringArray(["cannot load %s" % scene_path])}
	# Instantiate without adding it to the tree: _ready() must not run.
	var root := packed.instantiate()
	var result: Dictionary = LevelMapExportScript.build_text(root)
	root.free()
	return result


func _print_conflict_diff(map_path: String, scene_path: String) -> void:
	var map_text := FileAccess.get_file_as_string(map_path)
	var exported := _export_scene_text(scene_path)
	if not bool(exported["ok"]):
		var errors: PackedStringArray = exported["errors"]
		var first := errors[0] if errors.size() > 0 else ""
		print("  current scene cannot be exported (%d error(s)); first: %s" % [errors.size(), first])
		return
	var scene_text := String(exported["text"])
	if scene_text == map_text:
		print("  current scene already exports to the exact map text; only %s is stale" % STATE_PATH)
		return
	_print_text_diff(map_text, scene_text)


## Summary of how the map text differs from the text the scene currently
## exports: differing row/cell counts plus the first ten differing cells.
func _print_text_diff(map_text: String, scene_text: String) -> void:
	var map_lines := _split_lines(map_text)
	var scene_lines := _split_lines(scene_text)
	var row_count := maxi(map_lines.size(), scene_lines.size())
	var diff_rows := 0
	var diff_cells := 0
	var shown := 0
	for y in row_count:
		var map_line: String = map_lines[y] if y < map_lines.size() else ""
		var scene_line: String = scene_lines[y] if y < scene_lines.size() else ""
		if map_line == scene_line:
			continue
		diff_rows += 1
		var width := maxi(map_line.length(), scene_line.length())
		for x in width:
			var map_char: String = map_line[x] if x < map_line.length() else ""
			var scene_char: String = scene_line[x] if x < scene_line.length() else ""
			if map_char == scene_char:
				continue
			diff_cells += 1
			if shown < 10:
				print("  row %d col %d: map '%s' vs scene '%s'" % [y, x, _show_char(map_char), _show_char(scene_char)])
				shown += 1
	print("  map vs scene export: %d differing row(s), %d differing cell(s)" % [diff_rows, diff_cells])
	if diff_cells > shown:
		print("  ... %d more differing cell(s) not shown" % (diff_cells - shown))


func _split_lines(text: String) -> PackedStringArray:
	var lines := text.split("\n")
	while not lines.is_empty() and lines[lines.size() - 1] == "":
		lines.remove_at(lines.size() - 1)
	return lines


func _show_char(ch: String) -> String:
	return ch if ch != "" else "<end>"
