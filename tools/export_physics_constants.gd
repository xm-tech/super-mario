extends SceneTree
## Exports the runtime physics/geometry constants to JSON so tools/analyze_level.py
## models exactly what the game runs. spring_velocity mirrors
## const SPRING_VELOCITY in scripts/blocks/spring.gd.
## Run: godot --headless --path . --script res://tools/export_physics_constants.gd

const OUTPUT_PATH := "res://resources/levels/physics_constants.json"

const PLAYER_SCRIPT := "res://scripts/player/player.gd"
const LEVEL_DATA_SCRIPT := "res://scripts/resources/level_data.gd"
const LEVEL_SCRIPT := "res://scripts/levels/level.gd"
const SPRING_SCRIPT := "res://scripts/blocks/spring.gd"


func _init() -> void:
	# In --script mode autoloads are registered after SceneTree._init(), and the
	# scripts below reference them; load them on the first deferred call instead.
	_run.call_deferred()


func _run() -> void:
	if not ResourceLoader.exists(SPRING_SCRIPT):
		printerr("export_physics_constants: missing %s, which must define const SPRING_VELOCITY (needed for key 'spring_velocity')" % SPRING_SCRIPT)
		quit(1)
		return
	var player_script := load(PLAYER_SCRIPT) as Script
	var data_script := load(LEVEL_DATA_SCRIPT) as Script
	var level_script := load(LEVEL_SCRIPT) as Script
	var spring_script := load(SPRING_SCRIPT) as Script
	if player_script == null or data_script == null or level_script == null:
		printerr("export_physics_constants: cannot load runtime scripts")
		quit(1)
		return
	if spring_script == null:
		printerr("export_physics_constants: cannot load %s (needed for const SPRING_VELOCITY)" % SPRING_SCRIPT)
		quit(1)
		return
	var player_consts: Dictionary = player_script.get_script_constant_map()
	var data_consts: Dictionary = data_script.get_script_constant_map()
	var level_consts: Dictionary = level_script.get_script_constant_map()
	var spring_consts: Dictionary = spring_script.get_script_constant_map()
	if not spring_consts.has("SPRING_VELOCITY"):
		printerr("export_physics_constants: %s does not define const SPRING_VELOCITY (needed for key 'spring_velocity')" % SPRING_SCRIPT)
		quit(1)
		return
	var spring_velocity: Variant = spring_consts.get("SPRING_VELOCITY")
	if not (spring_velocity is float or spring_velocity is int):
		printerr("export_physics_constants: SPRING_VELOCITY in %s must be a number, got %s" % [SPRING_SCRIPT, str(spring_velocity)])
		quit(1)
		return

	var constants := {
		"walk_speed": player_consts.get("WALK_SPEED"),
		"run_speed": player_consts.get("RUN_SPEED"),
		"ground_accel": player_consts.get("GROUND_ACCEL"),
		"air_accel": player_consts.get("AIR_ACCEL"),
		"friction": player_consts.get("FRICTION"),
		"jump_velocity": player_consts.get("JUMP_VELOCITY"),
		"gravity": player_consts.get("GRAVITY"),
		"max_fall": player_consts.get("MAX_FALL"),
		"coyote_time": player_consts.get("COYOTE_TIME"),
		"jump_buffer": player_consts.get("JUMP_BUFFER"),
		"body_width": player_consts.get("BODY_WIDTH"),
		"body_height_small": player_consts.get("SMALL_HEIGHT"),
		"body_height_big": player_consts.get("BIG_HEIGHT"),
		"tile": data_consts.get("TILE_SIZE"),
		"ground_row": data_consts.get("GROUND_ROW"),
		"death_y": level_consts.get("DEATH_Y"),
		"spring_velocity": spring_velocity,
	}
	for key: String in constants.keys():
		if constants[key] == null:
			printerr("export_physics_constants: missing runtime constant for '%s'" % key)
			quit(1)
			return

	var text := JSON.stringify(constants, "  ") + "\n"
	var tmp_path := OUTPUT_PATH + ".tmp"
	var file := FileAccess.open(tmp_path, FileAccess.WRITE)
	if file == null:
		printerr("export_physics_constants: cannot open %s (%s)" % [tmp_path, error_string(FileAccess.get_open_error())])
		quit(1)
		return
	file.store_string(text)
	file.close()

	var abs_tmp := ProjectSettings.globalize_path(tmp_path)
	if FileAccess.get_file_as_string(tmp_path) != text:
		DirAccess.remove_absolute(abs_tmp)
		printerr("export_physics_constants: read-back mismatch for %s" % tmp_path)
		quit(1)
		return

	var abs_dst := ProjectSettings.globalize_path(OUTPUT_PATH)
	var rename_err := DirAccess.rename_absolute(abs_tmp, abs_dst)
	if rename_err != OK:
		DirAccess.remove_absolute(abs_tmp)
		printerr("export_physics_constants: cannot replace %s (%s)" % [OUTPUT_PATH, error_string(rename_err)])
		quit(1)
		return
	print("export_physics_constants: wrote %s (%d keys)" % [OUTPUT_PATH, constants.size()])
	quit(0)
