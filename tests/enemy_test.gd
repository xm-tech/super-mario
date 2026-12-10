extends Node

func _ready() -> void:
	GameState.level_index = 1
	var level: Node2D = load("res://scenes/levels/level.tscn").instantiate()
	add_child(level)
	await get_tree().physics_frame
	var player: Player = level.get("player")
	var goomba: Node2D = null
	for child in level.get_node("Entities").get_children():
		if child.has_method("player_contact"):
			goomba = child
			break
	if goomba == null:
		print("ENEMY_TEST no goomba")
		get_tree().quit(1)
		return
	goomba.set("move_speed", 0.0)
	player.global_position = goomba.global_position + Vector2(0, -320)
	player.velocity = Vector2.ZERO
	var score0 := GameState.score
	print("ENEMY_TEST start player=%s goomba=%s hp=%s" % [player.global_position, goomba.global_position, player.global_position.y - goomba.global_position.y])
	for i in 40:
		await get_tree().physics_frame
		if i % 5 == 0 or i == 39:
			var alive_text := "freed"
			if is_instance_valid(goomba):
				alive_text = str(goomba.get("alive"))
			print("ENEMY_TEST i=%d player=%s vy=%.1f state=%s overlaps=%s goomba_alive=%s score=%d" % [i, player.global_position, player.velocity.y, player.state, player.get_node("Hurtbox").get_overlapping_areas().size(), alive_text, GameState.score])
	var failures := 0
	if player.state != Player.State.NORMAL:
		failures += 1
		print("FAIL enemy_stomp_player_state")
	if GameState.score < score0 + 100:
		failures += 1
		print("FAIL enemy_stomp_score %d" % (GameState.score - score0))
	if is_instance_valid(goomba) and goomba.get("alive"):
		failures += 1
		print("FAIL goomba_still_alive")
	print("ENEMY_TEST failures=%d score_delta=%d" % [failures, GameState.score - score0])
	get_tree().quit(0 if failures == 0 else 1)
