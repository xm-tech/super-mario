extends Node
## Drives the global run state through deaths, game over and the win screen.

var failures := 0


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	call_deferred("_run")


func _check(label: String, condition: bool, detail: String = "") -> void:
	if condition:
		print("PASS %s %s" % [label, detail])
	else:
		failures += 1
		print("FAIL %s %s" % [label, detail])


func _wait(seconds: float = 1.0) -> void:
	await get_tree().create_timer(seconds).timeout


func _scene_name() -> String:
	var scene := get_tree().current_scene
	return scene.name if scene != null else "<none>"


func _run() -> void:
	GameState.start_new_game()
	await _wait(1.2)
	_check("start_scene", _scene_name() == "Level", _scene_name())
	_check("start_lives", GameState.lives == 3, str(GameState.lives))

	GameState.player_died()
	await _wait(1.2)
	_check("death1_lives", GameState.lives == 2, str(GameState.lives))
	_check("death1_scene", _scene_name() == "Level", _scene_name())

	GameState.player_died()
	await _wait(1.2)
	_check("death2_lives", GameState.lives == 1, str(GameState.lives))

	GameState.player_died()
	await _wait(1.2)
	_check("death3_lives", GameState.lives == 0, str(GameState.lives))
	_check("game_over_scene", _scene_name() == "GameOver", _scene_name())

	GameState.start_new_game()
	await _wait(1.2)
	_check("restart_lives", GameState.lives == 3, str(GameState.lives))
	_check("restart_level", GameState.level_index == 1, str(GameState.level_index))

	var level := get_tree().current_scene
	level.set("_time_left", 0.2)
	await _wait(3.6)
	_check("timeup_lives", GameState.lives == 2, str(GameState.lives))
	_check("timeup_scene", _scene_name() == "Level", _scene_name())

	GameState.level_index = GameState.LEVEL_COUNT
	GameState.score = 4321
	GameState.level_complete()
	await _wait(1.2)
	_check("win_scene", _scene_name() == "WinScreen", _scene_name())
	print("DEATH_FLOW failures=%d" % failures)
	get_tree().quit(0 if failures == 0 else 1)
