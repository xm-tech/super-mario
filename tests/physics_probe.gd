extends Node
## Headless physics probe: measures the real jump envelope of the player scene and
## checks the facts level design depends on.
## Run: godot --headless --path . tests/physics_probe.tscn

const PLAYER := preload("res://scenes/entities/player.tscn")
const TILE := 64.0
const GROUND_Y := 960.0

var player: Player
var _base_floor: StaticBody2D
var _extra: Array[StaticBody2D] = []


func _ready() -> void:
	_base_floor = _make_rect(-4000.0, GROUND_Y, 8000.0, 400.0)
	player = PLAYER.instantiate()
	add_child(player)
	await _settle()
	await _measure_jump()
	await _measure_second_jump()
	await _measure_coyote()
	for tiles in [3, 4]:
		await _measure_wall(tiles)
	for tiles in [3, 4, 5, 6]:
		await _measure_pit(tiles)
	_dump_level_columns()
	get_tree().quit()


func _make_rect(x: float, y: float, w: float, h: float) -> StaticBody2D:
	var body := StaticBody2D.new()
	var shape_node := CollisionShape2D.new()
	var rect := RectangleShape2D.new()
	rect.size = Vector2(w, h)
	shape_node.shape = rect
	body.add_child(shape_node)
	body.position = Vector2(x + w * 0.5, y + h * 0.5)
	add_child(body)
	return body


func _clear_extra() -> void:
	for body in _extra:
		body.queue_free()
	_extra.clear()
	_base_floor.collision_layer = 1
	await _settle()


func _reset_player(x: float, y: float = GROUND_Y - 1.0) -> void:
	player.global_position = Vector2(x, y)
	player.velocity = Vector2.ZERO
	player.call("reset_for_spawn")
	await _settle()


func _settle() -> void:
	for i in 20:
		await get_tree().physics_frame


func _release_all() -> void:
	for action in ["move_left", "move_right", "jump", "run"]:
		Input.action_release(action)


func _measure_jump() -> void:
	await _reset_player(0.0)
	var y0 := player.global_position.y
	var min_y := y0
	Input.action_press("jump")
	for i in 120:
		await get_tree().physics_frame
		min_y = minf(min_y, player.global_position.y)
		if i == 45:
			Input.action_release("jump")
	var rise := y0 - min_y
	print("JUMP full-hold rise=%.1f px (%.2f tiles)" % [rise, rise / TILE])
	_release_all()


func _measure_second_jump() -> void:
	# player.gd refreshes coyote time on the frame it starts a jump, so a second
	# press inside that window can give a second full jump while airborne.
	await _reset_player(0.0)
	var y0 := player.global_position.y
	Input.action_press("jump")
	await get_tree().physics_frame
	await get_tree().physics_frame
	Input.action_release("jump")
	await get_tree().physics_frame
	await get_tree().physics_frame
	var airborne := not player.is_on_floor()
	var coyote_left: float = player.get("_coyote")
	var vy_before := player.velocity.y
	Input.action_press("jump")
	var min_vy := 0.0
	for i in 4:
		await get_tree().physics_frame
		min_vy = minf(min_vy, player.velocity.y)
	Input.action_release("jump")
	print("AIR_JUMP airborne=%s coyote_left=%.3f vy %.0f -> min %.0f second_jump=%s" % [
		airborne, coyote_left, vy_before, min_vy, min_vy < -1000.0])
	var min_y := player.global_position.y
	for i in 90:
		await get_tree().physics_frame
		min_y = minf(min_y, player.global_position.y)
	print("AIR_JUMP total rise=%.1f px (%.2f tiles)" % [y0 - min_y, (y0 - min_y) / TILE])
	_release_all()


func _measure_coyote() -> void:
	# a floating ledge the player walks off; the jump must still work inside the
	# coyote window, and must NOT work after it has expired
	_extra.append(_make_rect(-600.0, 700.0, 400.0, 40.0))
	var results: Array[String] = []
	for delay in [1, 3, 5, 8, 12]:
		await _reset_player(-400.0, 699.0)
		Input.action_press("move_right")
		var left := false
		var frames_off := 0
		var vy_after := 0.0
		var pressed := false
		for i in 200:
			await get_tree().physics_frame
			if not left and not player.is_on_floor():
				left = true
			if left:
				frames_off += 1
				if frames_off == delay:
					Input.action_press("jump")
					pressed = true
				if pressed and frames_off == delay + 2:
					vy_after = player.velocity.y
					break
		results.append("%d frames: %s" % [delay, "JUMPED" if vy_after < -1000.0 else "no jump"])
		_release_all()
	print("COYOTE after walking off a ledge -> " + ", ".join(results))
	await _clear_extra()


func _measure_wall(tiles: int) -> void:
	_clear_extra()
	var wall_x := 400.0
	_extra.append(_make_rect(wall_x, GROUND_Y - tiles * TILE, TILE, tiles * TILE))
	var cleared := false
	for jump_at in [0.12, 0.26, 0.32, 0.38, 0.45]:
		await _reset_player(0.0)
		Input.action_press("move_right")
		Input.action_press("run")
		var jumped := false
		var t := 0.0
		for i in 150:
			await get_tree().physics_frame
			t += 1.0 / 60.0
			if not jumped and t >= jump_at:
				Input.action_press("jump")
				jumped = true
			if jumped and player.velocity.y > 0.0:
				Input.action_release("jump")
			if player.global_position.x > wall_x + TILE + 40.0:
				break
		if player.global_position.x > wall_x + TILE:
			cleared = true
			print("WALL %d tiles: CLEARED (take-off %.2fs, x=%.0f)" % [tiles, jump_at, player.global_position.x])
			break
		_release_all()
	if not cleared:
		print("WALL %d tiles: cannot be cleared (best x=%.0f, wall at %.0f)" % [tiles, player.global_position.x, wall_x])
	_release_all()
	await _clear_extra()


func _measure_pit(tiles: int) -> void:
	_clear_extra()
	_base_floor.collision_layer = 0
	_extra.append(_make_rect(-4000.0, GROUND_Y, 4000.0, 400.0))
	_extra.append(_make_rect(tiles * TILE, GROUND_Y, 4000.0, 400.0))
	for run in [false, true]:
		var best := ""
		var cleared := false
		for delay in [0, 8, 16, 24]:
			await _reset_player(-200.0)
			Input.action_press("move_right")
			if run:
				Input.action_press("run")
			var jumped := false
			for i in 140:
				await get_tree().physics_frame
				if not jumped and player.global_position.x >= -20.0 - delay:
					Input.action_press("jump")
					jumped = true
				if jumped and player.velocity.y > 0.0:
					Input.action_release("jump")
				if player.global_position.y > GROUND_Y + 300.0:
					break
				if jumped and player.is_on_floor() and player.global_position.x > 20.0:
					cleared = true
					break
			_release_all()
			if cleared:
				best = "take-off %d px before the edge" % delay
				break
		print("PIT %d tiles: %s jump %s %s" % [tiles, "run" if run else "walk", "cleared" if cleared else "CANNOT clear", best])
	await _clear_extra()


func _dump_level_columns() -> void:
	for index in [1, 2]:
		var data := LevelData.new()
		if data.load_level(index) != OK:
			print("MAP %d failed to load" % index)
			continue
		var coins: Array[int] = []
		for x in data.width:
			if data.char_at(x, 8) == "C":
				coins.append(x)
		print("MAP %d row8 coin columns=%s (height=%d width=%d)" % [index, coins, data.height, data.width])
