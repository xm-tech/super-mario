extends Node
## Checks power-up form, brick breaking and a spawned mushroom.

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


func _wait(seconds: float) -> void:
	await get_tree().create_timer(seconds).timeout


func _run() -> void:
	GameState.level_index = 1
	var level_scene := load("res://scenes/levels/level.tscn") as PackedScene
	var level: Node = level_scene.instantiate()
	add_child(level)
	await get_tree().process_frame
	await get_tree().process_frame
	var player: Player = level.get("player")
	_check("player_ready", player != null)
	var before := GameState.score

	player.grow()
	_check("grow_big", player.is_big)
	_check("grow_score", GameState.score - before == 1000, str(GameState.score - before))

	var brick = null
	for child in level.get_node("Entities").get_children():
		if child is StaticBody2D and child.has_method("hit_from_below") and not (child is ItemBlock):
			brick = child
			break
	_check("brick_found", brick != null)
	if brick != null:
		var score_before := GameState.score
		brick.hit_from_below(player)
		await _wait(0.1)
		_check("brick_break", not is_instance_valid(brick) or brick.broken)
		_check("brick_score", GameState.score - score_before == 50, str(GameState.score - score_before))

	await _wait(1.4)
	player.hurt(player.global_position + Vector2(120, 0))
	_check("hurt_shrink", not player.is_big)
	_check("hurt_state", player.state == Player.State.HURT, str(player.state))
	await _wait(0.5)

	var block: ItemBlock = null
	for child in level.get_node("Entities").get_children():
		if child is ItemBlock and child.content == "mushroom":
			block = child
			break
	_check("mushroom_block_found", block != null)
	if block != null:
		var score_before := GameState.score
		block.hit_from_below(player)
		await _wait(1.6)
		var mushroom: Node2D = null
		for child in level.get_node("Entities").get_children():
			if child is CharacterBody2D and child.has_method("emerge"):
				mushroom = child
				break
		_check("mushroom_spawned", mushroom != null)
		if mushroom != null:
			player.global_position = mushroom.global_position + Vector2(0, -20)
			await _wait(0.5)
			_check("mushroom_grow", player.is_big)
			_check("mushroom_score", GameState.score - score_before >= 1000, str(GameState.score - score_before))

	print("ITEM_TEST failures=%d" % failures)
	get_tree().quit(0 if failures == 0 else 1)
