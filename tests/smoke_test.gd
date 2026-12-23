extends Node
## Headless gameplay smoke test: boots level 1, exercises player physics,
## coins, blocks, enemies, checkpoint and goal progression.
## Run: Godot --headless --path . tests/smoke_test.tscn

var level: Node2D
var player: Player
var score_start := 0


func _ready() -> void:
	var monitor := Node.new()
	monitor.set_script(load("res://tests/result_monitor.gd"))
	get_tree().root.add_child.call_deferred(monitor)
	GameState.level_index = 1
	level = load(GameState.level_scene_path(1)).instantiate()
	add_child(level)
	await get_tree().physics_frame
	player = level.get("player")
	if player == null:
		print("FAIL player missing")
		get_tree().quit(1)
		return
	var map_size: Vector2i = level.get("map_size")
	print("T1 map w=%d h=%d level_index=%d" % [map_size.x, map_size.y, GameState.level_index])
	var entities := level.get_node("Entities")
	print("T1 entities=%d" % entities.get_child_count())
	score_start = GameState.score
	await _test_movement()
	await _test_jump()
	await _test_coin()
	await _test_block()
	await _test_stomp()
	await _test_checkpoint()
	await _test_goal()
	print("TEST DRIVER DONE")


func _test_movement() -> void:
	var x0: float = player.global_position.x
	Input.action_press("move_right")
	await get_tree().create_timer(0.8).timeout
	Input.action_release("move_right")
	var dx: float = player.global_position.x - x0
	print("T2 move dx=%.1f pos=%s" % [dx, player.global_position])


func _test_jump() -> void:
	var y0: float = player.global_position.y
	Input.action_press("jump")
	await get_tree().create_timer(0.3).timeout
	var rise := y0 - player.global_position.y
	Input.action_release("jump")
	await get_tree().create_timer(0.8).timeout
	print("T3 jump rise=%.1f grounded=%s" % [rise, player.is_on_floor()])


func _test_coin() -> void:
	var coin := _find_entity("coin")
	if coin == null:
		print("T4 SKIP no coin")
		return
	var before := GameState.coins
	player.global_position = coin.global_position
	await get_tree().create_timer(0.4).timeout
	print("T4 coin before=%d after=%d score=%d" % [before, GameState.coins, GameState.score])


func _test_block() -> void:
	var block := _find_by_method("hit_from_below")
	if block == null:
		print("T5 SKIP no item block")
		return
	var before := GameState.score
	player.global_position = block.global_position + Vector2(0, 150)
	await get_tree().create_timer(0.4).timeout
	Input.action_press("jump")
	await get_tree().create_timer(0.5).timeout
	Input.action_release("jump")
	await get_tree().create_timer(0.5).timeout
	print("T5 block used=%s score_delta=%d pos=%s" % [block.get("used"), GameState.score - before, player.global_position])


func _test_stomp() -> void:
	var goomba := _find_entity("goomba")
	if goomba == null:
		print("T6 SKIP no goomba")
		return
	var before := GameState.score
	var saved_speed: float = goomba.get("move_speed")
	goomba.set("move_speed", 0.0)
	# flat, empty ground in 1-1 (column 20) so the stomp is not blocked by a prop
	goomba.global_position = Vector2(1312, 960)
	player.set("_invincible_timer", 0.0)
	player.global_position = Vector2(1312, 640)
	player.velocity = Vector2(0, 0)
	await get_tree().create_timer(1.0).timeout
	if is_instance_valid(goomba):
		goomba.set("move_speed", saved_speed)
	print("T6 stomp score_delta=%d goomba_valid=%s player_big=%s state=%s" % [GameState.score - before, is_instance_valid(goomba), player.is_big, player.state])


func _test_checkpoint() -> void:
	var checkpoint := _find_entity("checkpoint")
	if checkpoint == null:
		print("T7 SKIP no checkpoint")
		return
	player.set("_invincible_timer", 999.0)
	player.global_position = checkpoint.global_position
	await get_tree().create_timer(0.5).timeout
	print("T7 checkpoint active=%s x=%.1f cp_activated=%s monitoring=%s cp_pos=%s player_pos=%s state=%s layer=%d" % [GameState.checkpoint_active, GameState.checkpoint_x, checkpoint.get("activated"), checkpoint.get("monitoring"), checkpoint.global_position, player.global_position, player.state, player.collision_layer])


func _test_goal() -> void:
	var goal := _find_entity("goal")
	if goal == null:
		print("T8 SKIP no goal")
		return
	player.global_position = goal.global_position + Vector2(-120, -4)
	await get_tree().create_timer(0.3).timeout
	Input.action_press("move_right")
	await get_tree().create_timer(0.6).timeout
	Input.action_release("move_right")
	await get_tree().create_timer(0.6).timeout
	print("T8 goal finished=%s level_index=%d score=%d player_pos=%s state=%s layer=%d" % [level.get("_finished"), GameState.level_index, GameState.score, player.global_position, player.state, player.collision_layer])


func _find_by_method(method: String) -> Node2D:
	for child in level.get_node("Entities").get_children():
		if child.has_method(method):
			return child
	return null


func _find_entity(prefix: String) -> Node2D:
	for child in level.get_node("Entities").get_children():
		if String(child.name).to_lower().begins_with(prefix):
			return child
	return null
