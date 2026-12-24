extends Node
## Regression for the reported "ate a mushroom in 1-2 but did not grow" bug.
##
## Root cause: the 1UP block reused the mushroom scene with a green tint and
## only granted a life, so the player mistook it for a growth mushroom. These
## checks pin down both halves of the contract:
##   1. In 1-2 the `1` block grants exactly one life, never grows the player,
##      shows a distinct one_up sprite and a "1UP" popup.
##   2. The real `M` mushroom always grows the player: on first pickup in 1-2
##      and in an arena while HURT, just after taking damage, during the
##      invincibility blink, during star power and when already big.
##
## Run: Godot --headless --fixed-fps 60 --path . tests/powerup_test.tscn

const PLAYER_SCENE := "res://scenes/entities/player.tscn"
const ITEM_BLOCK_SCENE := "res://scenes/blocks/item_block.tscn"
const FLOOR_Y := 960.0
const BLOCK_POS := Vector2(672.0, 704.0)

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


func _frames(count: int) -> void:
	for _i in count:
		await get_tree().physics_frame


func _ids(root: Node) -> Dictionary:
	var out := {}
	for child in root.get_children():
		out[child.get_instance_id()] = true
	return out


func _wait_for_item(root: Node, before: Dictionary, max_seconds: float) -> Node2D:
	var frames := int(round(max_seconds * 60.0))
	for _i in frames:
		await get_tree().physics_frame
		for child in root.get_children():
			if before.has(child.get_instance_id()):
				continue
			if child is Node2D and (child as Node2D).has_method("emerge"):
				return child
	return null


## Follows the spawned item with the player until it is picked up.
func _touch(player: Player, item: Node2D, max_seconds: float = 1.5) -> void:
	var frames := int(round(max_seconds * 60.0))
	for _i in frames:
		if not is_instance_valid(item) or item.is_queued_for_deletion():
			return
		player.global_position = Vector2(item.global_position.x, item.global_position.y - 1.0)
		player.velocity = Vector2.ZERO
		await get_tree().physics_frame


func _find_label_text(root: Node, text: String) -> bool:
	if root is Label and (root as Label).text == text:
		return true
	for child in root.get_children():
		if _find_label_text(child, text):
			return true
	return false


func _make_arena(arena_name: String) -> Node2D:
	var arena := Node2D.new()
	arena.name = arena_name
	add_child(arena)
	var floor_body := StaticBody2D.new()
	floor_body.name = "Floor"
	floor_body.collision_layer = 1
	floor_body.collision_mask = 0
	var shape := RectangleShape2D.new()
	shape.size = Vector2(4096, 64)
	var collision := CollisionShape2D.new()
	collision.name = "CollisionShape2D"
	collision.shape = shape
	collision.position = Vector2(800, FLOOR_Y + 32.0)
	floor_body.add_child(collision)
	arena.add_child(floor_body)
	return arena


func _free_arena(arena: Node) -> void:
	if is_instance_valid(arena):
		arena.queue_free()
	await get_tree().process_frame
	await get_tree().physics_frame


func _spawn_player(arena: Node2D, pos: Vector2) -> Player:
	var packed := load(PLAYER_SCENE) as PackedScene
	var player := packed.instantiate() as Player
	arena.add_child(player)
	player.global_position = pos
	player.reset_for_spawn()
	player.velocity = Vector2.ZERO
	return player


func _run() -> void:
	await _test_level2_one_up_and_mushroom()
	await _test_mushroom_states()
	print("POWERUP_TEST failures=%d" % failures)
	get_tree().quit(0 if failures == 0 else 1)


# --- 1-2: real 1UP block and real mushroom block ------------------------------

func _test_level2_one_up_and_mushroom() -> void:
	print("--- level 1-2 blocks ---")
	GameState.level_index = 2
	GameState.checkpoint_active = false
	GameState.lives = 3
	GameState.score = 0
	var level_scene := load(GameState.level_scene_path(2)) as PackedScene
	var level: Node = level_scene.instantiate()
	add_child(level)
	await get_tree().process_frame
	await get_tree().process_frame
	await get_tree().physics_frame

	var player: Player = level.get("player")
	_check("level2_player_ready", player != null)
	if player == null:
		level.queue_free()
		return
	player.set_physics_process(false)
	player.global_position = Vector2(100, 300)

	var one_up_block: ItemBlock = null
	var mushroom_block: ItemBlock = null
	for child in level.get_node("Entities").get_children():
		if not (child is ItemBlock):
			continue
		if child.content == "one_up":
			one_up_block = child
		elif child.content == "mushroom":
			mushroom_block = child
	_check("level2_has_one_up_block", one_up_block != null)
	_check("level2_has_mushroom_block", mushroom_block != null)
	if one_up_block == null or mushroom_block == null:
		level.queue_free()
		await get_tree().process_frame
		return

	# `1` block: adds exactly one life, never grows, has its own sprite/popup.
	var entities := level.get_node("Entities")
	var lives_before := GameState.lives
	var score_before := GameState.score
	var before := _ids(entities)
	one_up_block.hit_from_below(player)
	var one_up_item := await _wait_for_item(entities, before, 1.5)
	_check("level2_one_up_spawned", one_up_item != null)
	if one_up_item != null:
		var sprite := one_up_item.get_node_or_null("Sprite") as Sprite2D
		var tex_path := ""
		if sprite != null and sprite.texture != null:
			tex_path = sprite.texture.resource_path
		_check("one_up_uses_dedicated_sprite",
			tex_path.ends_with("one_up.png") and not tex_path.ends_with("mushroom.png"), tex_path)
		_check("one_up_has_one_up_pickup", one_up_item.get_node_or_null("OneUpPickup") != null)
		await _frames(40)
		await _touch(player, one_up_item, 1.5)
		_check("level2_one_up_grants_life", GameState.lives == lives_before + 1,
			"lives %d->%d" % [lives_before, GameState.lives])
		_check("level2_one_up_does_not_grow", not player.is_big, "is_big=%s" % str(player.is_big))
		_check("level2_one_up_does_not_score", GameState.score == score_before,
			"score=%d" % GameState.score)
		_check("one_up_shows_popup", _find_label_text(entities, "1UP"))

	# `M` block: grows a normal, small player and scores 1000.
	lives_before = GameState.lives
	score_before = GameState.score
	before = _ids(entities)
	mushroom_block.hit_from_below(player)
	var mushroom_item := await _wait_for_item(entities, before, 1.5)
	_check("level2_mushroom_spawned", mushroom_item != null)
	if mushroom_item != null:
		await _frames(40)
		await _touch(player, mushroom_item, 1.5)
		_check("level2_mushroom_grows", player.is_big, "is_big=%s" % str(player.is_big))
		_check("level2_mushroom_scores", GameState.score - score_before == 1000,
			"delta=%d" % (GameState.score - score_before))
		_check("level2_mushroom_does_not_grant_life", GameState.lives == lives_before,
			"lives=%d" % GameState.lives)

	level.queue_free()
	await get_tree().process_frame
	await get_tree().process_frame


# --- arena: real mushroom in awkward player states ---------------------------

func _test_mushroom_states() -> void:
	print("--- mushroom in player states ---")
	await _arena_mushroom_case("normal", Callable(), 1000)

	var hurt_setup := func(p: Player) -> void:
		p.set("state", Player.State.HURT)
		p.set("_hurt_timer", 0.3)
	var hurt_pre := func(p: Player) -> void:
		_check("hurt_state_precondition", p.state == Player.State.HURT, str(p.state))
	var hurt_post := func(p: Player) -> void:
		_check("hurt_state_still_hurt_at_pickup", p.state == Player.State.HURT, str(p.state))
	await _arena_mushroom_case("hurt_state", hurt_setup, 1000, hurt_pre, hurt_post)

	var damaged_setup := func(p: Player) -> void:
		p.is_big = true
		p.hurt(p.global_position + Vector2(100, 0))
	var damaged_pre := func(p: Player) -> void:
		_check("hurt_after_damage_shrank", not p.is_big and p.state == Player.State.HURT,
			"is_big=%s state=%s" % [str(p.is_big), str(p.state)])
	await _arena_mushroom_case("hurt_after_damage", damaged_setup, 1000, damaged_pre)

	var invincible_setup := func(p: Player) -> void:
		p.set("_invincible_timer", 1.5)
		p.sprite.modulate.a = 0.35
	var invincible_pre := func(p: Player) -> void:
		_check("invincible_precondition", float(p.get("_invincible_timer")) > 0.0)
	await _arena_mushroom_case("invincible", invincible_setup, 1000, invincible_pre)

	var star_setup := func(p: Player) -> void:
		p.start_star()
	var star_pre := func(p: Player) -> void:
		_check("star_precondition", p.star_active and float(p.get("_star_timer")) > 0.0)
	var star_post := func(p: Player) -> void:
		_check("star_still_active_at_pickup", p.star_active and float(p.get("_star_timer")) > 0.0)
	await _arena_mushroom_case("star_active", star_setup, 1000, star_pre, star_post)

	var big_setup := func(p: Player) -> void:
		p.grow()
		p.set("_invincible_timer", 0.0)
		p.sprite.modulate = Color(1, 1, 1, 1)
	var big_pre := func(p: Player) -> void:
		_check("already_big_precondition", p.is_big)
	await _arena_mushroom_case("already_big", big_setup, 0, big_pre)


func _arena_mushroom_case(
	label: String,
	setup: Callable,
	expected_score_delta: int,
	precondition: Callable = Callable(),
	postcondition: Callable = Callable()
) -> void:
	var arena := _make_arena("Arena_%s" % label)
	var player := _spawn_player(arena, Vector2(BLOCK_POS.x, FLOOR_Y - 1.0))
	player.set_physics_process(false)

	var packed := load(ITEM_BLOCK_SCENE) as PackedScene
	var block := packed.instantiate() as ItemBlock
	block.set("content", "mushroom")
	arena.add_child(block)
	block.position = BLOCK_POS
	await get_tree().physics_frame

	var before := _ids(arena)
	block.hit_from_below(player)
	var item := await _wait_for_item(arena, before, 1.5)
	_check("mushroom_%s_spawned" % label, item != null)
	if item == null:
		await _free_arena(arena)
		return

	# Let it emerge, then put the player into the tested state just before pickup.
	await _frames(30)
	if setup.is_valid():
		setup.call(player)
	if precondition.is_valid():
		precondition.call(player)
	await _frames(2)

	var lives_before := GameState.lives
	var score_before := GameState.score
	await _touch(player, item, 1.5)
	print("DETAIL mushroom[%s] is_big=%s state=%s lives=%d score_delta=%d invincible=%.2f star=%.2f" % [
		label, str(player.is_big), str(player.state), GameState.lives,
		GameState.score - score_before, float(player.get("_invincible_timer")),
		float(player.get("_star_timer"))])
	_check("mushroom_grows_%s" % label, player.is_big, "is_big=%s" % str(player.is_big))
	_check("mushroom_score_%s" % label,
		GameState.score - score_before == expected_score_delta,
		"delta=%d expected=%d" % [GameState.score - score_before, expected_score_delta])
	_check("mushroom_lives_unchanged_%s" % label, GameState.lives == lives_before,
		"lives=%d" % GameState.lives)
	if postcondition.is_valid():
		postcondition.call(player)
	await _free_arena(arena)
