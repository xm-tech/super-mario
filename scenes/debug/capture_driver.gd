extends Node2D
## Debug-only driver that boots a level, simulates a short play session and
## saves screenshots for visual review. Run:
##   Godot --path . scenes/debug/capture.tscn -- 1

var level: Node2D
var player: Node2D
var level_index := 1
var shots := 0


func _ready() -> void:
	var args := OS.get_cmdline_user_args()
	if not args.is_empty():
		level_index = int(args[0])
	GameState.level_index = level_index
	level = load("res://scenes/levels/level.tscn").instantiate()
	add_child(level)
	await get_tree().create_timer(1.4).timeout
	player = level.get("player")
	if player == null:
		push_error("capture: no player")
		get_tree().quit(1)
		return
	player.set("_invincible_timer", 999.0)
	await _capture("l%d_start" % level_index)

	if level_index == 2:
		var map_data: LevelData = level.get("data")
		player.global_position = Vector2(96 * 64.0, 900.0)
		player.velocity = Vector2.ZERO
		await get_tree().create_timer(0.3).timeout

	Input.action_press("move_right")
	Input.action_press("run")
	await get_tree().create_timer(1.5).timeout
	Input.action_press("jump")
	await get_tree().create_timer(0.3).timeout
	await _capture("l%d_jump" % level_index)
	Input.action_release("jump")
	await get_tree().create_timer(1.1).timeout
	await _capture("l%d_run" % level_index)
	Input.action_release("run")
	Input.action_release("move_right")

	# Pause screen (called directly: synthetic action presses are unreliable in a windowed capture session).
	var pause_menu := level.get_node("PauseMenu")
	pause_menu.call("_open")
	await get_tree().create_timer(0.25).timeout
	await _capture("l%d_pause" % level_index)
	pause_menu.call("_resume")
	await get_tree().create_timer(0.1).timeout

	# Teleport near the flag for a look at the ending.
	var map_data = level.get("data")
	var flag_x := float(map_data.pixel_width()) - 1100.0 if level_index == 2 else float(map_data.pixel_width()) - 1300.0
	player.global_position = Vector2(flag_x, 700)
	player.velocity = Vector2.ZERO
	await get_tree().create_timer(0.9).timeout
	await _capture("l%d_goal_area" % level_index)

	print("FINAL player=%s camera=%s state=%s" % [player.global_position, level.get_node("Camera2D").global_position, player.get("state")])
	get_tree().quit(0)


func _capture(label: String) -> void:
	await RenderingServer.frame_post_draw
	var image := get_viewport().get_texture().get_image()
	var path := "res://art/captures/capture_%s.png" % label
	var result := image.save_png(path)
	shots += 1
	print("CAPTURE %s %s %s" % [label, image.get_size(), "ok" if result == OK else "failed"])
