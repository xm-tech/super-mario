extends Node
## Verifies that a fresh life and each checkpoint respawn land on solid ground.

var failures := 0


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	call_deferred("_run")


func _check(label: String, cond: bool, detail: String = "") -> void:
	if cond:
		print("PASS ", label, " ", detail)
	else:
		failures += 1
		print("FAIL ", label, " ", detail)


func _wait(seconds: float) -> void:
	await get_tree().create_timer(seconds).timeout


func _player() -> Node2D:
	var scene := get_tree().current_scene
	if scene == null:
		return null
	return scene.get("player") as Node2D


func _assert_ground(label: String) -> void:
	var p := _player()
	_check(label + "_player", p != null)
	if p == null:
		return
	await _wait(0.8)
	_check(label + "_floor", p.is_on_floor(), str(p.global_position))
	_check(label + "_feet", absf(p.global_position.y - 959.0) < 3.0, str(p.global_position.y))


func _run() -> void:
	GameState.start_new_game()
	await _wait(1.4)
	await _assert_ground("start")

	var level := get_tree().current_scene
	# The level runtime no longer carries its map; read the checkpoint cells
	# from the map file the same way physics_probe._dump_level_columns() does.
	var data := LevelData.new()
	if level == null or data.load_level(GameState.level_index) != OK:
		print("FAIL level_data")
		get_tree().quit(1)
		return
	for cell in data.find_all("H"):
		GameState.checkpoint_active = false
		GameState.set_checkpoint(float(cell.x * 64 + 32))
		GameState.player_died()
		await _wait(1.4)
		await _assert_ground("cp_%d" % cell.x)

	print("RESPAWN failures=%d" % failures)
	get_tree().quit(0 if failures == 0 else 1)
