extends SceneTree
## Exports the baked level scenes back to their canonical ASCII maps:
##   scenes/levels/level_N.tscn -> resources/levels/level_N.txt
## Run: godot --headless --path . --script res://tools/export_level_map.gd [-- 1 2]
##
## Levels are discovered by scanning res://scenes/levels/level_<N>.tscn and
## res://resources/levels/level_<N>.txt (N a positive integer, merged as a
## union); positional numbers limit the run to those levels. There is no
## hardcoded level list.
##
## A failing export prints every problem with its node path and cell, exits
## non-zero and leaves the existing map file untouched.

const LevelMapExportScript := preload("res://tools/level_map_export.gd")


func _init() -> void:
	# In --script mode autoloads are registered after SceneTree._init(); the
	# level scene's scripts reference them, so load the scene on the first
	# deferred call instead.
	_run.call_deferred()


func _run() -> void:
	var parsed := _parse_args()
	if not bool(parsed["ok"]):
		quit(1)
		return
	var explicit: bool = parsed["explicit"]
	var indices: Array[int] = parsed["indices"]
	if indices.is_empty():
		indices = LevelMapExportScript.discover_level_indices()
	var exported := 0
	for index in indices:
		var scene_path := LevelMapExportScript.scene_path(index)
		if not FileAccess.file_exists(scene_path):
			if explicit:
				printerr("export_level_map: level %d has no scene file %s" % [index, scene_path])
				quit(1)
				return
			print("export_level_map: level %d has no scene file, skipping (map only)" % index)
			continue
		if not export_level(index):
			quit(1)
			return
		exported += 1
	if exported == 0:
		printerr("export_level_map: no level scenes found under %s" % LevelMapExportScript.LEVEL_SCENE_DIR)
		quit(1)
		return
	quit(0)


func _parse_args() -> Dictionary:
	var indices: Array[int] = []
	for arg in OS.get_cmdline_user_args():
		if arg.is_valid_int():
			var index := int(arg)
			if index <= 0:
				printerr("export_level_map: level number must be a positive integer, got '%s'" % arg)
				return {"ok": false, "indices": indices, "explicit": false}
			if not indices.has(index):
				indices.append(index)
		else:
			printerr("export_level_map: unknown argument '%s' (usage: --script res://tools/export_level_map.gd [-- N...])" % arg)
			return {"ok": false, "indices": indices, "explicit": false}
	indices.sort()
	return {"ok": true, "indices": indices, "explicit": not indices.is_empty()}


## Exports one level scene to its map with an atomic replace. Returns false
## (and leaves the map untouched) when the scene cannot be expressed by the
## legend. Safe to call from tools/sync_levels.gd.
static func export_level(index: int) -> bool:
	var scene_path := LevelMapExportScript.scene_path(index)
	var map_path := LevelMapExportScript.map_path(index)

	if not FileAccess.file_exists(scene_path):
		printerr("export_level_map: level %d has no scene file %s" % [index, scene_path])
		return false
	var packed := load(scene_path) as PackedScene
	if packed == null:
		printerr("export_level_map: cannot load %s" % scene_path)
		return false

	# Instantiate without adding to the tree so _ready() has no side effects.
	var root := packed.instantiate()
	var result: Dictionary = LevelMapExportScript.build_text(root)
	root.free()

	if not bool(result.get("ok", false)):
		printerr("export_level_map: refusing to write %s from %s:" % [map_path, scene_path])
		for message in result.get("errors", PackedStringArray()):
			printerr("  " + String(message))
		return false

	var text := String(result.get("text", ""))
	if text.contains(" ") or text.contains("\t"):
		printerr("export_level_map: exported map for level %d contains whitespace; refusing to write" % index)
		return false

	# Write next to the destination first, verify it, then replace atomically.
	var tmp_path := map_path + ".tmp"
	var file := FileAccess.open(tmp_path, FileAccess.WRITE)
	if file == null:
		printerr("export_level_map: cannot open %s for writing (%s)" % [tmp_path, error_string(FileAccess.get_open_error())])
		return false
	file.store_string(text)
	file.close()

	var abs_tmp := ProjectSettings.globalize_path(tmp_path)
	if FileAccess.get_file_as_string(tmp_path) != text:
		DirAccess.remove_absolute(abs_tmp)
		printerr("export_level_map: read-back mismatch for %s; %s left untouched" % [tmp_path, map_path])
		return false

	var abs_dst := ProjectSettings.globalize_path(map_path)
	var rename_err := DirAccess.rename_absolute(abs_tmp, abs_dst)
	if rename_err != OK:
		DirAccess.remove_absolute(abs_tmp)
		printerr("export_level_map: cannot replace %s (%s)" % [map_path, error_string(rename_err)])
		return false

	if FileAccess.get_file_as_string(map_path) != text:
		printerr("export_level_map: %s does not match the exported text after replace" % map_path)
		return false

	print("export_level_map: wrote %s (%d bytes)" % [map_path, text.to_utf8_buffer().size()])
	return true
