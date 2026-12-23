extends Node
## Behaviour smoke test for the new level elements (legend v2): spring, spike,
## moving platform, hidden block, multi-coin brick, 1UP block, star, flyer and
## hopper. Every case builds its own throwaway arena in code (a floor and the
## element under test), so the shipped level scenes and map files are never
## loaded or edited.
## Run: godot --headless --path . tests/elements_test.tscn

const TILE := 64.0
const FLOOR_Y := 960.0
const WALK_FRAMES := 60

const PLAYER_SCENE := "res://scenes/entities/player.tscn"
const GOOMBA_SCENE := "res://scenes/entities/goomba.tscn"
const ITEM_BLOCK_SCENE := "res://scenes/blocks/item_block.tscn"
const SPRING_SCENE := "res://scenes/blocks/spring.tscn"
const SPRING_SCRIPT := "res://scripts/blocks/spring.gd"
const SPIKE_SCENE := "res://scenes/blocks/spike.tscn"
const MOVING_PLATFORM_SCENE := "res://scenes/blocks/moving_platform.tscn"
const COIN_BRICK_SCENE := "res://scenes/blocks/coin_brick.tscn"
const FLYER_SCENE := "res://scenes/entities/flyer.tscn"
const HOPPER_SCENE := "res://scenes/entities/hopper.tscn"

const FALLBACK_SPRING_VELOCITY := -1900.0

var checks := 0
var failures := 0


func _ready() -> void:
	_release_input()
	await _test_new_scenes_load()
	await _test_spring()
	await _test_spike()
	await _test_moving_platform()
	await _test_hidden_block()
	await _test_coin_brick()
	await _test_one_up_block()
	await _test_star()
	await _test_flyer()
	await _test_hopper()
	print("ELEMENTS_TEST checks=%d failures=%d" % [checks, failures])
	get_tree().quit(0 if failures == 0 else 1)


# --- helpers -----------------------------------------------------------------

func _check(label: String, condition: bool, detail: String = "") -> void:
	checks += 1
	if condition:
		print("PASS %s %s" % [label, detail])
	else:
		failures += 1
		print("FAIL %s %s" % [label, detail])


func _wait(seconds: float) -> void:
	await get_tree().create_timer(seconds).timeout


func _frames(count: int) -> void:
	for _i in count:
		await get_tree().physics_frame


func _release_input() -> void:
	for action in ["move_left", "move_right", "jump", "run"]:
		Input.action_release(action)


func _has_property(object: Object, property_name: String) -> bool:
	for info in object.get_property_list():
		if String(info.get("name", "")) == property_name:
			return true
	return false


func _script_constant(path: String, constant_name: String) -> Variant:
	if not ResourceLoader.exists(path):
		return null
	var script := load(path) as Script
	if script == null:
		return null
	var constants: Dictionary = script.get_script_constant_map()
	return constants.get(constant_name)


func _load_scene(path: String) -> PackedScene:
	if not ResourceLoader.exists(path):
		_check("scene_exists_%s" % path.get_file(), false, path)
		return null
	var packed := load(path) as PackedScene
	_check("scene_loads_%s" % path.get_file(), packed != null, path)
	return packed


## A throwaway arena: a Node2D with a wide solid floor whose top is at FLOOR_Y.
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


func _spawn_enemy(scene_path: String, arena: Node2D, pos: Vector2) -> Node2D:
	if not ResourceLoader.exists(scene_path):
		return null
	var packed := load(scene_path) as PackedScene
	if packed == null:
		return null
	var enemy := packed.instantiate() as Node2D
	arena.add_child(enemy)
	enemy.global_position = pos
	return enemy


func _cell_bottom(cell_x: int, cell_y: int) -> Vector2:
	return Vector2(cell_x * TILE + TILE * 0.5, (cell_y + 1) * TILE)


func _descendant_ids(root: Node) -> Dictionary:
	var ids := {}
	for child in root.get_children():
		_collect_ids(child, ids)
	return ids


func _collect_ids(node: Node, ids: Dictionary) -> void:
	ids[node.get_instance_id()] = true
	for child in node.get_children():
		_collect_ids(child, ids)


func _item_priority(node: Node2D) -> int:
	var lower := String(node.name).to_lower()
	if lower.contains("star") or lower.contains("1up") or lower.contains("one_up") or lower.contains("life") or lower.contains("mushroom"):
		return 3
	if node.is_in_group("items") or node.has_method("emerge"):
		return 2
	if node is CharacterBody2D or node is Area2D:
		return 1
	return 0


func _new_item_nodes(root: Node, before: Dictionary) -> Array[Node2D]:
	var found: Array[Node2D] = []
	_scan_new_items(root, before, found)
	return found


func _scan_new_items(node: Node, before: Dictionary, found: Array[Node2D]) -> void:
	for child in node.get_children():
		if not before.has(child.get_instance_id()) and child is Node2D:
			var candidate := child as Node2D
			if _item_priority(candidate) > 0:
				found.append(candidate)
		_scan_new_items(child, before, found)


func _wait_for_new_item(arena: Node2D, before: Dictionary, max_seconds: float) -> Node2D:
	var frames := int(round(max_seconds * WALK_FRAMES))
	for _i in frames:
		await get_tree().physics_frame
		var best: Node2D = null
		var best_priority := 0
		for candidate in _new_item_nodes(arena, before):
			if not is_instance_valid(candidate):
				continue
			var priority := _item_priority(candidate)
			if priority > best_priority:
				best = candidate
				best_priority = priority
		if best != null:
			return best
	return null


## Follows a spawned pickup with the player until it is gone (picked up).
func _collect_item(item: Node2D, player: Player, max_seconds: float) -> bool:
	var frames := int(round(max_seconds * WALK_FRAMES))
	for _i in frames:
		if not is_instance_valid(item) or item.is_queued_for_deletion():
			return true
		player.global_position = Vector2(item.global_position.x, minf(item.global_position.y, FLOOR_Y - 1.0))
		player.velocity = Vector2.ZERO
		await get_tree().physics_frame
	return not is_instance_valid(item) or item.is_queued_for_deletion()


func _block_revealed(block: Node) -> bool:
	if _has_property(block, "revealed"):
		return bool(block.get("revealed"))
	if _has_property(block, "hidden"):
		return not bool(block.get("hidden"))
	return false


func _find_shape(node: Node) -> CollisionShape2D:
	if node is CollisionShape2D and (node as CollisionShape2D).shape != null:
		return node as CollisionShape2D
	for child in node.get_children():
		var found := _find_shape(child)
		if found != null:
			return found
	return null


func _platform_top(platform: Node2D) -> float:
	var shape_node := _find_shape(platform)
	if shape_node != null:
		var rect := shape_node.shape as RectangleShape2D
		var half := 8.0
		if rect != null:
			half = rect.size.y * 0.5
		return shape_node.global_position.y - half
	return platform.global_position.y - 8.0


## Untyped on purpose: the caller passes enemies that may already be freed, and
## a typed parameter raises a script error when the value is a freed instance.
func _enemy_dead(enemy: Variant) -> bool:
	if not is_instance_valid(enemy):
		return true
	return not bool(enemy.get("alive"))


# --- 0. every new scene loads and runs _ready cleanly --------------------------

func _test_new_scenes_load() -> void:
	print("--- new scenes load ---")
	var paths := [SPRING_SCENE, SPIKE_SCENE, MOVING_PLATFORM_SCENE, COIN_BRICK_SCENE, FLYER_SCENE, HOPPER_SCENE]
	var arena := _make_arena("LoadArena")
	for path: String in paths:
		var packed := _load_scene(path)
		if packed == null:
			continue
		var node := packed.instantiate()
		_check("instantiate_%s" % path.get_file(), node != null, path)
		if node == null:
			continue
		arena.add_child(node)
		await get_tree().physics_frame
		_check("ready_%s" % path.get_file(), node.is_inside_tree() and node.get_script() != null, path)
		node.queue_free()
		await get_tree().process_frame

	var item_packed := _load_scene(ITEM_BLOCK_SCENE)
	if item_packed != null:
		var block := item_packed.instantiate()
		arena.add_child(block)
		await get_tree().physics_frame
		_check("item_block_has_hidden_property", _has_property(block, "hidden"))
		for content in ["one_up", "star"]:
			block.set("content", content)
			_check("item_block_accepts_content_%s" % content, String(block.get("content")) == content)
		block.queue_free()
		await get_tree().process_frame

	var spring_velocity: Variant = _script_constant(SPRING_SCRIPT, "SPRING_VELOCITY")
	_check("spring_script_exposes_SPRING_VELOCITY", spring_velocity != null, str(spring_velocity))
	await _free_arena(arena)


# --- 1. spring ----------------------------------------------------------------

func _test_spring() -> void:
	print("--- spring ---")
	var packed := _load_scene(SPRING_SCENE)
	if packed == null:
		return
	var spring_velocity := FALLBACK_SPRING_VELOCITY
	var spring_value: Variant = _script_constant(SPRING_SCRIPT, "SPRING_VELOCITY")
	if spring_value == null:
		print("SKIP SPRING_VELOCITY missing in %s; assuming %.1f" % [SPRING_SCRIPT, FALLBACK_SPRING_VELOCITY])
	else:
		spring_velocity = float(spring_value)
	var launch_speed := absf(spring_velocity)
	var gravity := Player.GRAVITY
	var expected_rise := launch_speed * launch_speed / (2.0 * gravity)
	var normal_rise := Player.JUMP_VELOCITY * Player.JUMP_VELOCITY / (2.0 * gravity)

	var arena := _make_arena("SpringArena")
	var spring := packed.instantiate() as Node2D
	arena.add_child(spring)
	spring.position = _cell_bottom(10, 14)
	await get_tree().physics_frame
	var player := _spawn_player(arena, Vector2(spring.position.x, FLOOR_Y - 360.0))
	_release_input()

	var bounced := false
	var bounce_y := 0.0
	var bounce_vy := 0.0
	var peak_y := 1e9
	for _frame in 240:
		await get_tree().physics_frame
		var pos := player.global_position
		var vy := player.velocity.y
		if not bounced:
			if vy < -launch_speed * 0.5:
				bounced = true
				bounce_y = pos.y
				peak_y = pos.y
				bounce_vy = vy
		else:
			peak_y = minf(peak_y, pos.y)
			if vy >= 0.0:
				break
	var rise := (bounce_y - peak_y) if bounced else 0.0
	_check("spring_bounces_player", bounced, "vy=%.1f" % bounce_vy)
	_check("spring_launch_speed", absf(bounce_vy) > launch_speed * 0.85,
		"vy=%.1f expected≈%.1f" % [bounce_vy, spring_velocity])
	_check("spring_rise_above_normal_jump", rise > normal_rise * 1.4,
		"rise=%.1f normal_jump≈%.1f" % [rise, normal_rise])
	_check("spring_rise_matches_velocity", absf(rise - expected_rise) < expected_rise * 0.25,
		"rise=%.1f expected≈%.1f" % [rise, expected_rise])
	await _free_arena(arena)


# --- 2. spike -----------------------------------------------------------------

func _test_spike() -> void:
	print("--- spike ---")
	var packed := _load_scene(SPIKE_SCENE)
	if packed == null:
		return
	var arena := _make_arena("SpikeArena")
	var spike := packed.instantiate() as Node2D
	arena.add_child(spike)
	spike.position = _cell_bottom(10, 14)
	await get_tree().physics_frame
	var player := _spawn_player(arena, Vector2(spike.position.x, FLOOR_Y - 1.0))
	player.grow()
	player.set("_invincible_timer", 0.0)
	player.global_position = Vector2(spike.position.x, FLOOR_Y - 1.0)
	player.velocity = Vector2.ZERO
	await _wait(0.4)
	_check("spike_big_shrinks", not player.is_big,
		"is_big=%s state=%s" % [str(player.is_big), str(player.state)])
	_check("spike_big_survives", player.state != Player.State.DEAD, "state=%s" % str(player.state))

	player.reset_for_spawn()
	player.global_position = Vector2(spike.position.x, FLOOR_Y - 1.0)
	player.velocity = Vector2.ZERO
	await _wait(0.4)
	_check("spike_small_dies", player.state == Player.State.DEAD, "state=%s" % str(player.state))
	await _free_arena(arena)


# --- 3. moving platform -------------------------------------------------------

func _test_moving_platform() -> void:
	print("--- moving_platform ---")
	var packed := _load_scene(MOVING_PLATFORM_SCENE)
	if packed == null:
		return
	var arena := _make_arena("PlatformArena")
	var platform := packed.instantiate() as Node2D
	if not _has_property(platform, "target_offset"):
		_check("moving_platform_has_target_offset", false)
		platform.free()
		await _free_arena(arena)
		return
	_check("moving_platform_has_target_offset", true)
	arena.add_child(platform)
	var base_pos := Vector2(400, 700)
	var offset := Vector2(128, 0)
	platform.position = base_pos
	platform.set("target_offset", offset)
	await get_tree().physics_frame
	var top_y := _platform_top(platform)
	var player := _spawn_player(arena, Vector2(base_pos.x, top_y - 1.0))
	await _frames(8)
	_check("moving_platform_player_lands",
		player.is_on_floor() and absf(player.global_position.y - (top_y - 1.0)) < 12.0,
		"player=%s top=%.1f" % [str(player.global_position), top_y])

	var end_pos := base_pos + offset
	var platform_x0 := platform.global_position.x
	var player_x0 := player.global_position.x

	var reached := false
	for _frame in 420:
		await get_tree().physics_frame
		if (platform.global_position - end_pos).length() < 1.5:
			reached = true
			break
	_check("moving_platform_reaches_end", reached,
		"pos=%s end=%s" % [str(platform.global_position), str(end_pos)])
	var platform_dx := platform.global_position.x - platform_x0
	var player_dx := player.global_position.x - player_x0
	_check("moving_platform_carries_player", player_dx > 60.0 and absf(player_dx - platform_dx) < 30.0,
		"player_dx=%.1f platform_dx=%.1f" % [player_dx, platform_dx])
	_check("moving_platform_player_stays_on",
		absf(player.global_position.y - (top_y - 1.0)) < 16.0,
		"player_y=%.1f expected=%.1f" % [player.global_position.y, top_y - 1.0])

	await _wait(0.15)
	_check("moving_platform_pauses_at_end", (platform.global_position - end_pos).length() < 2.0,
		"pos=%s end=%s" % [str(platform.global_position), str(end_pos)])

	var returned := false
	for _frame in 420:
		await get_tree().physics_frame
		if (platform.global_position - base_pos).length() < 1.5:
			returned = true
			break
	_check("moving_platform_returns_to_start", returned,
		"pos=%s start=%s" % [str(platform.global_position), str(base_pos)])
	await _wait(0.15)
	_check("moving_platform_pauses_at_start", (platform.global_position - base_pos).length() < 2.0,
		"pos=%s start=%s" % [str(platform.global_position), str(base_pos)])
	await _free_arena(arena)


# --- 4. hidden block ----------------------------------------------------------

func _test_hidden_block() -> void:
	print("--- hidden_block ---")
	var packed := _load_scene(ITEM_BLOCK_SCENE)
	if packed == null:
		return
	var arena := _make_arena("HiddenBlockArena")
	var block := packed.instantiate() as Node2D
	_check("hidden_block_has_hidden_property", _has_property(block, "hidden"))
	block.set("content", "coin")
	block.set("hidden", true)
	arena.add_child(block)
	var block_pos := _cell_bottom(10, 12)
	block.position = block_pos
	await get_tree().physics_frame
	GameState.coins = 0
	var block_x := block_pos.x

	# falling onto it from above must pass straight through: no collision, no
	# standing surface, and it stays hidden because it was not bumped from below
	var player := _spawn_player(arena, Vector2(block_x, 500.0))
	await _wait(0.7)
	_check("hidden_block_no_collision_before_reveal",
		player.is_on_floor() and player.global_position.y > FLOOR_Y - 8.0,
		"player_y=%.1f" % player.global_position.y)
	_check("hidden_block_stays_hidden_from_above",
		not _block_revealed(block) and not bool(block.get("used")) and GameState.coins == 0,
		"revealed=%s used=%s coins=%d" % [
			str(_block_revealed(block)), str(block.get("used")), GameState.coins])

	# jump into it from below: it appears and releases its coin
	player.global_position = Vector2(block_x, FLOOR_Y - 1.0)
	player.velocity = Vector2.ZERO
	await _frames(6)
	_check("hidden_block_player_ready_on_floor", player.is_on_floor(), str(player.global_position))
	Input.action_press("jump")
	await _frames(18)
	Input.action_release("jump")
	await _wait(0.5)
	_check("hidden_block_revealed_by_bump",
		_block_revealed(block) and bool(block.get("used")),
		"revealed=%s used=%s" % [str(_block_revealed(block)), str(block.get("used"))])
	_check("hidden_block_gives_coin", GameState.coins == 1, "coins=%d" % GameState.coins)

	# once revealed it is a solid block the player can stand on
	player.global_position = Vector2(block_x, block_pos.y - TILE - 32.0)
	player.velocity = Vector2.ZERO
	await _wait(0.5)
	var expected_stand_y := block_pos.y - TILE - 1.0
	_check("hidden_block_solid_after_reveal",
		player.is_on_floor() and absf(player.global_position.y - expected_stand_y) < 10.0,
		"player_y=%.1f expected≈%.1f" % [player.global_position.y, expected_stand_y])
	await _free_arena(arena)


# --- 5. multi-coin brick ------------------------------------------------------

func _test_coin_brick() -> void:
	print("--- coin_brick ---")
	var packed := _load_scene(COIN_BRICK_SCENE)
	if packed == null:
		return
	var arena := _make_arena("CoinBrickArena")
	var block := packed.instantiate() as Node2D
	arena.add_child(block)
	block.position = _cell_bottom(10, 8)
	await get_tree().physics_frame
	var player := _spawn_player(arena, Vector2(10.0 * TILE + TILE * 0.5, FLOOR_Y - 1.0))
	_check("coin_brick_has_hit_from_below", block.has_method("hit_from_below"))
	if not block.has_method("hit_from_below"):
		await _free_arena(arena)
		return
	GameState.coins = 0
	GameState.score = 0
	for _i in 10:
		block.call("hit_from_below", player)
		await _wait(0.12)
	var after_ten := GameState.coins
	_check("coin_brick_gives_ten_coins", after_ten == 10, "coins=%d" % after_ten)
	for _i in 4:
		block.call("hit_from_below", player)
		await _wait(0.12)
	_check("coin_brick_stops_after_ten", GameState.coins == after_ten, "coins=%d" % GameState.coins)
	await _free_arena(arena)


# --- 6. 1UP block -------------------------------------------------------------

func _test_one_up_block() -> void:
	print("--- one_up_block ---")
	var packed := _load_scene(ITEM_BLOCK_SCENE)
	if packed == null:
		return
	var arena := _make_arena("OneUpArena")
	var block := packed.instantiate() as Node2D
	block.set("content", "one_up")
	arena.add_child(block)
	block.position = _cell_bottom(10, 10)
	await get_tree().physics_frame
	var player := _spawn_player(arena, Vector2(block.position.x, FLOOR_Y - 1.0))
	_check("one_up_block_has_hit_from_below", block.has_method("hit_from_below"))
	if not block.has_method("hit_from_below"):
		await _free_arena(arena)
		return
	GameState.lives = 3
	GameState.coins = 0
	var before := _descendant_ids(arena)
	block.call("hit_from_below", player)
	var item: Node2D = await _wait_for_new_item(arena, before, 1.5)
	var item_name := ""
	if item != null:
		item_name = String(item.name)
	_check("one_up_spawns_item", item != null, item_name)
	if item != null:
		await _wait(0.6)
		var collected: bool = await _collect_item(item, player, 1.2)
		_check("one_up_item_collected", collected)
		_check("one_up_grants_life", GameState.lives == 4, "lives=%d" % GameState.lives)
	await _free_arena(arena)


# --- 7. star ------------------------------------------------------------------

func _test_star() -> void:
	print("--- star ---")
	var packed := _load_scene(ITEM_BLOCK_SCENE)
	if packed == null:
		return
	var arena := _make_arena("StarArena")
	var block := packed.instantiate() as Node2D
	block.set("content", "star")
	arena.add_child(block)
	block.position = _cell_bottom(10, 10)
	await get_tree().physics_frame
	var player := _spawn_player(arena, Vector2(block.position.x, FLOOR_Y - 1.0))
	GameState.score = 0
	GameState.lives = 3
	_check("star_block_has_hit_from_below", block.has_method("hit_from_below"))
	if not block.has_method("hit_from_below"):
		await _free_arena(arena)
		return
	var before := _descendant_ids(arena)
	block.call("hit_from_below", player)
	var item: Node2D = await _wait_for_new_item(arena, before, 1.5)
	var item_name := ""
	if item != null:
		item_name = String(item.name)
	_check("star_spawns_item", item != null, item_name)
	if item == null:
		await _free_arena(arena)
		return
	# let the star finish emerging before touching it
	await _wait(0.55)
	var collected: bool = await _collect_item(item, player, 1.2)
	_check("star_item_collected", collected)

	# side contact with a goomba must not hurt a star-powered player
	var goomba_a := _spawn_enemy(GOOMBA_SCENE, arena, Vector2(1000.0, FLOOR_Y))
	_check("star_goomba_a_spawned", goomba_a != null)
	if goomba_a != null:
		if _has_property(goomba_a, "move_speed"):
			goomba_a.set("move_speed", 0.0)
		player.global_position = Vector2(goomba_a.global_position.x, FLOOR_Y - 1.0)
		player.velocity = Vector2.ZERO
		await _wait(0.35)
		_check("star_side_contact_no_damage",
			player.state == Player.State.NORMAL and not player.is_big,
			"state=%s big=%s" % [str(player.state), str(player.is_big)])
		_check("star_side_contact_defeats_enemy", _enemy_dead(goomba_a))
		if is_instance_valid(goomba_a) and bool(goomba_a.get("alive")):
			goomba_a.queue_free()
			await get_tree().process_frame

	# a star-powered player still stomps enemies
	var goomba_b := _spawn_enemy(GOOMBA_SCENE, arena, Vector2(1100.0, FLOOR_Y))
	_check("star_goomba_b_spawned", goomba_b != null)
	if goomba_b != null:
		if _has_property(goomba_b, "move_speed"):
			goomba_b.set("move_speed", 0.0)
		await _frames(2)
		player.global_position = goomba_b.global_position + Vector2(0.0, -180.0)
		player.velocity = Vector2(0.0, 100.0)
		await _wait(0.9)
		_check("star_stomp_kills_enemy", _enemy_dead(goomba_b))
		_check("star_stomp_player_safe", player.state == Player.State.NORMAL,
			"state=%s" % str(player.state))
	await _free_arena(arena)


# --- 8. flyer -----------------------------------------------------------------

func _test_flyer() -> void:
	print("--- flyer ---")
	var packed := _load_scene(FLYER_SCENE)
	if packed == null:
		return
	var arena := _make_arena("FlyerArena")
	var flyer := packed.instantiate() as Node2D
	arena.add_child(flyer)
	flyer.position = Vector2(600, 500)
	await _frames(2)
	var start_position := flyer.global_position
	var min_x := start_position.x
	var max_x := start_position.x
	var min_y := start_position.y
	var max_y := start_position.y
	for _i in 90:
		await get_tree().physics_frame
		if not is_instance_valid(flyer):
			break
		min_x = minf(min_x, flyer.global_position.x)
		max_x = maxf(max_x, flyer.global_position.x)
		min_y = minf(min_y, flyer.global_position.y)
		max_y = maxf(max_y, flyer.global_position.y)
	_check("flyer_stays_aloft",
		is_instance_valid(flyer) and absf(flyer.global_position.y - start_position.y) < 20.0,
		"start_y=%.1f pos=%s" % [start_position.y, str(flyer.global_position)])
	_check("flyer_bob_small", (max_y - min_y) <= 30.0, "bob_range=%.1f" % (max_y - min_y))
	_check("flyer_patrols_horizontally", (max_x - min_x) > 30.0, "dx_range=%.1f" % (max_x - min_x))

	if _has_property(flyer, "move_speed"):
		flyer.set("move_speed", 0.0)
	await _frames(2)
	var player := _spawn_player(arena, flyer.global_position + Vector2(0.0, -180.0))
	await _wait(0.8)
	_check("flyer_stomp_kills", _enemy_dead(flyer))
	_check("flyer_stomp_player_safe", player.state == Player.State.NORMAL,
		"state=%s" % str(player.state))
	await _free_arena(arena)


# --- 9. hopper ----------------------------------------------------------------

func _test_hopper() -> void:
	print("--- hopper ---")
	var packed := _load_scene(HOPPER_SCENE)
	if packed == null:
		return
	var arena := _make_arena("HopperArena")
	var hopper := packed.instantiate() as Node2D
	arena.add_child(hopper)
	hopper.position = Vector2(600, FLOOR_Y)
	await _frames(2)
	var start_y := hopper.global_position.y
	var start_x := hopper.global_position.x
	var min_y := start_y
	var max_dx := 0.0
	for _i in 160:
		await get_tree().physics_frame
		if not is_instance_valid(hopper):
			break
		min_y = minf(min_y, hopper.global_position.y)
		max_dx = maxf(max_dx, absf(hopper.global_position.x - start_x))
	_check("hopper_jumps", start_y - min_y > 30.0, "jump_height=%.1f" % (start_y - min_y))
	_check("hopper_patrols", max_dx > 10.0, "dx=%.1f" % max_dx)

	if _has_property(hopper, "move_speed"):
		hopper.set("move_speed", 0.0)
	await _frames(2)
	var player := _spawn_player(arena, hopper.global_position + Vector2(0.0, -200.0))
	await _wait(0.8)
	_check("hopper_stomp_kills", _enemy_dead(hopper))
	_check("hopper_stomp_player_safe", player.state == Player.State.NORMAL,
		"state=%s" % str(player.state))
	await _free_arena(arena)
