extends Node
## Headless regression test for the code-driven goomba / koopa animation.
## Run: Godot --headless --fixed-fps 60 --path . tests/enemy_anim_test.tscn
##
## For both a goomba and a koopa spawned into level 1:
##  * while walking, the sprite's bottom edge stays on the body's feet (<= 1 px);
##  * the walk cycle is driven by game time: its phase advances by exactly one
##    physics step per frame, it freezes while the tree is paused and resumes
##    without a phase jump;
##  * sprite.flip_h matches the movement direction at spawn, while walking and
##    after a ledge turn-around (both art files face right natively);
##  * during the stomp squash (sampled every physics frame until freed) the
##    squashed sprite's bottom edge stays on the ground.

const GOOMBA_SCENE := preload("res://scenes/entities/goomba.tscn")
const KOOPA_SCENE := preload("res://scenes/entities/koopa.tscn")
const MAX_FEET_ERROR := 1.0
const STEP := 1.0 / 60.0

var failures := 0
var level: Node2D
var entities: Node2D
var player: Player


func _ready() -> void:
	call_deferred("_run")


func _run() -> void:
	GameState.level_index = 1
	level = load("res://scenes/levels/level.tscn").instantiate()
	add_child(level)
	await get_tree().physics_frame
	await get_tree().physics_frame
	entities = level.get_node("Entities")
	player = level.get("player")
	if player == null:
		print("FAIL player_missing")
		get_tree().quit(1)
		return
	# Park the map's own enemies so only the instances spawned here are measured.
	for child in entities.get_children():
		if child.has_method("player_contact"):
			child.set("move_speed", 0.0)
	# Keep the player out of the way of the walk tests.
	player.global_position = Vector2(120, 880)
	player.velocity = Vector2.ZERO

	await _test_walk(GOOMBA_SCENE, "goomba", Vector2(700, 960))
	await _test_walk(KOOPA_SCENE, "koopa", Vector2(1000, 960))
	await _test_walk_advances_with_game_time(GOOMBA_SCENE, "goomba")
	await _test_walk_advances_with_game_time(KOOPA_SCENE, "koopa")
	await _test_turn_around(GOOMBA_SCENE, "goomba", Vector2(1850, 960))
	await _test_turn_around(KOOPA_SCENE, "koopa", Vector2(1870, 960))
	await _test_stomp(GOOMBA_SCENE, "goomba")
	await _test_stomp(KOOPA_SCENE, "koopa")

	print("ENEMY_ANIM_TEST failures=%d" % failures)
	get_tree().quit(0 if failures == 0 else 1)


func _check(label: String, ok: bool, detail: String = "") -> void:
	if ok:
		print("PASS %s %s" % [label, detail])
	else:
		failures += 1
		print("FAIL %s %s" % [label, detail])


func _sprite_of(enemy: Node) -> Sprite2D:
	return enemy.get_node("Sprite") as Sprite2D


## World-space y of the sprite's bottom edge, taking its scale and rotation into account.
func _sprite_bottom(enemy: Node2D) -> float:
	var s := _sprite_of(enemy)
	var half := s.texture.get_height() * 0.5
	var offset := Vector2(0.0, half * s.scale.y).rotated(s.rotation)
	return enemy.global_position.y + s.position.y + offset.y


func _feet_error(enemy: Node2D) -> float:
	return absf(_sprite_bottom(enemy) - enemy.global_position.y)


func _spawn(scene: PackedScene, at: Vector2, direction: int = -1) -> Node2D:
	var enemy: Node2D = scene.instantiate()
	enemy.set("direction", direction)
	entities.add_child(enemy)
	enemy.global_position = at
	return enemy


func _test_walk(scene: PackedScene, label: String, at: Vector2) -> void:
	var enemy := _spawn(scene, at)
	var spawn_err := _feet_error(enemy)
	var s := _sprite_of(enemy)
	# Let it settle onto the floor.
	for i in 20:
		await get_tree().physics_frame
	var max_err := 0.0
	var flip_errors := 0
	var frames := 150
	var scale_changes := 0
	var min_sy := 1.0
	var max_sy := 1.0
	var prev_scale := s.scale
	var prev_phase = enemy.get("walk_phase")
	var phase_frames_ok := prev_phase != null
	var wall0 := Time.get_ticks_msec()
	for i in frames:
		await get_tree().physics_frame
		if not is_instance_valid(enemy):
			break
		max_err = maxf(max_err, _feet_error(enemy))
		var direction: int = enemy.get("direction")
		if s.flip_h != (direction < 0):
			flip_errors += 1
		if s.scale != prev_scale:
			scale_changes += 1
		prev_scale = s.scale
		min_sy = minf(min_sy, s.scale.y)
		max_sy = maxf(max_sy, s.scale.y)
		var phase = enemy.get("walk_phase")
		if phase == null or prev_phase == null:
			phase_frames_ok = false
		else:
			var step: float = float(phase) - float(prev_phase)
			if absf(step - STEP) > 0.001:
				phase_frames_ok = false
		prev_phase = phase
	var wall_ms := Time.get_ticks_msec() - wall0
	_check("%s_spawn_feet_on_origin" % label, spawn_err <= MAX_FEET_ERROR, "err=%.2f px" % spawn_err)
	_check("%s_walk_feet_planted" % label, max_err <= MAX_FEET_ERROR,
			"max_err=%.2f px over %d frames (ground_y=%.1f)" % [max_err, frames, at.y])
	_check("%s_walk_facing" % label, flip_errors == 0, "flip_errors=%d" % flip_errors)
	_check("%s_walk_anim_moves" % label, scale_changes >= frames - 1 and max_sy - min_sy >= 0.05,
			"scale_changes=%d/%d sy_range=%.3f" % [scale_changes, frames, max_sy - min_sy])
	_check("%s_walk_gametime_phase" % label, phase_frames_ok,
			"expected=%.4f per frame wall_ms=%d" % [frames * STEP, wall_ms])
	enemy.queue_free()
	await get_tree().physics_frame


func _test_walk_advances_with_game_time(scene: PackedScene, label: String) -> void:
	var enemy := _spawn(scene, Vector2(1250, 960))
	for i in 20:
		await get_tree().physics_frame
	var s := _sprite_of(enemy)
	var phase0 = enemy.get("walk_phase")
	if phase0 == null:
		_check("%s_anim_phase_exists" % label, false, "walk_phase missing")
		enemy.queue_free()
		await get_tree().physics_frame
		return
	_check("%s_anim_phase_exists" % label, true)
	# 30 physics frames while measuring wall time: with --fixed-fps 60 the phase
	# must advance by exactly 30/60 s of game time, whatever the wall time was.
	var wall0 := Time.get_ticks_msec()
	for i in 30:
		await get_tree().physics_frame
	var wall_ms := Time.get_ticks_msec() - wall0
	var delta1: float = float(enemy.get("walk_phase")) - float(phase0)
	_check("%s_anim_game_time" % label, absf(delta1 - 30.0 * STEP) <= 0.005,
			"phase_delta=%.4f expected=%.4f wall_ms=%d" % [delta1, 30.0 * STEP, wall_ms])

	# Pause: the walk cycle must freeze with the tree and resume without a jump.
	get_tree().paused = true
	await get_tree().physics_frame
	var paused_phase0 = enemy.get("walk_phase")
	var paused_scale0 := s.scale
	for i in 10:
		await get_tree().physics_frame
	var paused_phase1 = enemy.get("walk_phase")
	_check("%s_anim_paused_frozen" % label,
			paused_phase0 == paused_phase1 and s.scale == paused_scale0,
			"phase %.4f -> %.4f" % [float(paused_phase0), float(paused_phase1)])
	get_tree().paused = false
	await get_tree().physics_frame
	var resume_step: float = float(enemy.get("walk_phase")) - float(paused_phase1)
	_check("%s_anim_resume_no_jump" % label, resume_step >= 0.0 and resume_step <= 1.5 * STEP,
			"resume_step=%.4f" % resume_step)
	enemy.queue_free()
	await get_tree().physics_frame


func _test_turn_around(scene: PackedScene, label: String, at: Vector2) -> void:
	# Spawned walking RIGHT toward the ledge at x = 1920 (solid ground is cols 0..29).
	var enemy := _spawn(scene, at, 1)
	await get_tree().physics_frame
	var s := _sprite_of(enemy)
	_check("%s_spawn_facing_right" % label, not s.flip_h,
			"flip_h=%s direction=%s" % [s.flip_h, enemy.get("direction")])
	var flip_errors := 0
	var max_err := 0.0
	var turned := false
	var turned_frame := -1
	for i in 150:
		await get_tree().physics_frame
		max_err = maxf(max_err, _feet_error(enemy))
		var direction: int = enemy.get("direction")
		if s.flip_h != (direction < 0):
			flip_errors += 1
		if direction < 0 and not turned:
			turned = true
			turned_frame = i
		if turned and i >= turned_frame + 20:
			break
	_check("%s_ledge_turn" % label, turned, "turned_frame=%d" % turned_frame)
	_check("%s_turn_facing" % label, flip_errors == 0, "flip_errors=%d" % flip_errors)
	_check("%s_turn_feet_planted" % label, max_err <= MAX_FEET_ERROR, "max_err=%.2f px" % max_err)
	enemy.queue_free()
	await get_tree().physics_frame


func _test_stomp(scene: PackedScene, label: String) -> void:
	# Park the player well clear of the spawn spot before the enemy appears.
	player.global_position = Vector2(300, 880)
	player.velocity = Vector2.ZERO
	await get_tree().physics_frame
	await get_tree().physics_frame
	var enemy := _spawn(scene, Vector2(1312, 960))
	enemy.set("move_speed", 0.0)
	for i in 15:
		await get_tree().physics_frame
	var s := _sprite_of(enemy)
	player.set("_invincible_timer", 0.0)
	player.global_position = enemy.global_position + Vector2(0, -320)
	player.velocity = Vector2.ZERO
	var max_err_alive := 0.0
	var max_err_dying := 0.0
	var dying_frames := 0
	var min_scale_y := 1.0
	var max_scale_x := 1.0
	var stomped := false
	var freed := false
	for i in 180:
		await get_tree().physics_frame
		if not is_instance_valid(enemy):
			freed = true
			break
		var err := _feet_error(enemy)
		if bool(enemy.get("alive")):
			max_err_alive = maxf(max_err_alive, err)
		else:
			stomped = true
			dying_frames += 1
			max_err_dying = maxf(max_err_dying, err)
			min_scale_y = minf(min_scale_y, s.scale.y)
			max_scale_x = maxf(max_scale_x, s.scale.x)
	_check("%s_stomp_triggered" % label, stomped,
			"dying_frames=%d player_state=%d" % [dying_frames, int(player.state)])
	_check("%s_stomp_freed" % label, freed, "freed=%s" % freed)
	_check("%s_stomp_squash_ran" % label, min_scale_y <= 0.25 and max_scale_x >= 1.2,
			"min_sy=%.3f max_sx=%.3f" % [min_scale_y, max_scale_x])
	_check("%s_stomp_walk_feet_planted" % label, max_err_alive <= MAX_FEET_ERROR,
			"max_err=%.2f px" % max_err_alive)
	_check("%s_stomp_feet_planted" % label, dying_frames > 0 and max_err_dying <= MAX_FEET_ERROR,
			"max_err_while_dying=%.2f px over %d frames" % [max_err_dying, dying_frames])
