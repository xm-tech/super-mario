extends Node
## Headless regression test for the goomba / koopa walk-cycle animation.
## Run: Godot --headless --fixed-fps 60 --path . tests/enemy_anim_test.tscn
##
## For both a goomba and a koopa spawned into level 1:
##  * the walk sheet exists, has 8 frames and the frame canvas matches
##    sheet width / 8, and drives a looping AnimatedSprite2D "walk" animation;
##  * the sprite's bottom edge stays on the body's feet (<= 1 px) at spawn,
##    while walking, after a ledge turn-around and on every frame of the stomp;
##  * the visible walk frame advances over time and visits all 8 frames;
##  * the walk cycle freezes while the tree is paused and resumes afterwards;
##  * sprite.flip_h matches the movement direction at spawn, while walking and
##    after a ledge turn-around (both art files face right natively);
##  * during the stomp squash (sampled every physics frame until freed) the
##    squashed sprite's bottom edge stays on the ground.

const GOOMBA_SCENE := preload("res://scenes/entities/goomba.tscn")
const KOOPA_SCENE := preload("res://scenes/entities/koopa.tscn")
const MAX_FEET_ERROR := 1.0
const WALK_FRAMES := 8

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

	await _test_sheet(GOOMBA_SCENE, "goomba")
	await _test_sheet(KOOPA_SCENE, "koopa")
	await _test_walk(GOOMBA_SCENE, "goomba", Vector2(700, 960))
	await _test_walk(KOOPA_SCENE, "koopa", Vector2(1000, 960))
	await _test_walk_advances_and_pause(GOOMBA_SCENE, "goomba")
	await _test_walk_advances_and_pause(KOOPA_SCENE, "koopa")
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


func _sprite_of(enemy: Node) -> AnimatedSprite2D:
	return enemy.get_node("Sprite") as AnimatedSprite2D


## Height in pixels of the frame currently shown by the AnimatedSprite2D.
func _frame_height(s: AnimatedSprite2D) -> float:
	if s.sprite_frames == null:
		return 0.0
	var anim := s.animation
	if not s.sprite_frames.has_animation(anim):
		anim = &"walk"
	if not s.sprite_frames.has_animation(anim):
		return 0.0
	var count := s.sprite_frames.get_frame_count(anim)
	if count <= 0:
		return 0.0
	var tex := s.sprite_frames.get_frame_texture(anim, clampi(s.frame, 0, count - 1))
	if tex == null:
		return 0.0
	return tex.get_height()


## World-space y of the sprite's bottom edge, taking its scale and rotation into account.
func _sprite_bottom(enemy: Node2D) -> float:
	var s := _sprite_of(enemy)
	var half := _frame_height(s) * 0.5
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


func _test_sheet(scene: PackedScene, label: String) -> void:
	var enemy := _spawn(scene, Vector2(1250, 960))
	var path: String = str(enemy.get("walk_sheet_path"))
	var exists := path != "" and ResourceLoader.exists(path)
	_check("%s_sheet_exists" % label, exists, "path=%s" % path)
	if not exists:
		enemy.queue_free()
		await get_tree().physics_frame
		return
	var sheet := load(path) as Texture2D
	_check("%s_sheet_loads" % label, sheet != null, "path=%s" % path)
	if sheet == null:
		enemy.queue_free()
		await get_tree().physics_frame
		return
	var s := _sprite_of(enemy)
	var sf := s.sprite_frames
	var has_walk := sf != null and sf.has_animation("walk")
	_check("%s_walk_anim_exists" % label, has_walk, "animation=%s" % s.animation)
	if not has_walk:
		enemy.queue_free()
		await get_tree().physics_frame
		return
	var sheet_w := sheet.get_width()
	var sheet_h := sheet.get_height()
	var frame_w := sheet_w / WALK_FRAMES
	_check("%s_sheet_divisible_by_8" % label, sheet_w % WALK_FRAMES == 0,
			"sheet=%dx%d frame_w=%d" % [sheet_w, sheet_h, frame_w])
	var frame_count := sf.get_frame_count("walk")
	_check("%s_walk_frame_count" % label, frame_count == WALK_FRAMES,
			"count=%d expected=%d" % [frame_count, WALK_FRAMES])
	var canvas_ok := frame_count > 0
	var canvas_detail := "frame=(%d, %d) sheet=(%d, %d)" % [frame_w, sheet_h, sheet_w, sheet_h]
	for i in frame_count:
		var tex := sf.get_frame_texture("walk", i)
		var size := tex.get_size() if tex != null else Vector2.ZERO
		if tex == null or int(size.x) != frame_w or int(size.y) != sheet_h:
			canvas_ok = false
			canvas_detail = "frame %d size=%s expected=(%d, %d)" % [i, size, frame_w, sheet_h]
			break
	_check("%s_frame_canvas_matches_sheet" % label, canvas_ok, canvas_detail)
	var fps: float = sf.get_animation_speed("walk")
	var wanted_fps: float = float(enemy.get("walk_fps"))
	_check("%s_walk_fps_wired" % label,
			wanted_fps > 0.0 and is_equal_approx(fps, wanted_fps) and sf.get_animation_loop("walk"),
			"fps=%.2f wanted=%.2f loop=%s" % [fps, wanted_fps, sf.get_animation_loop("walk")])
	_check("%s_walk_playing" % label, s.is_playing() and s.animation == &"walk",
			"playing=%s animation=%s frame=%d" % [s.is_playing(), s.animation, s.frame])
	enemy.queue_free()
	await get_tree().physics_frame


func _test_walk(scene: PackedScene, label: String, at: Vector2) -> void:
	var enemy := _spawn(scene, at)
	var spawn_err := _feet_error(enemy)
	var s := _sprite_of(enemy)
	var spawn_direction: int = enemy.get("direction")
	var spawn_flip_ok := s.flip_h == (spawn_direction < 0)
	# Let it settle onto the floor.
	for i in 20:
		await get_tree().physics_frame
	var max_err := 0.0
	var flip_errors := 0
	var frames := 150
	var seen := {}
	var frame_changes := 0
	var prev_frame := s.frame
	var anim_ok := s.is_playing() and s.animation == &"walk"
	for i in frames:
		await get_tree().physics_frame
		if not is_instance_valid(enemy):
			break
		max_err = maxf(max_err, _feet_error(enemy))
		var direction: int = enemy.get("direction")
		if s.flip_h != (direction < 0):
			flip_errors += 1
		if s.frame != prev_frame:
			frame_changes += 1
		prev_frame = s.frame
		seen[s.frame] = true
		if not s.is_playing() or s.animation != &"walk":
			anim_ok = false
	_check("%s_spawn_feet_on_origin" % label, spawn_err <= MAX_FEET_ERROR, "err=%.2f px" % spawn_err)
	_check("%s_spawn_facing" % label, spawn_flip_ok,
			"flip_h=%s direction=%d" % [s.flip_h, spawn_direction])
	_check("%s_walk_feet_planted" % label, max_err <= MAX_FEET_ERROR,
			"max_err=%.2f px over %d frames (ground_y=%.1f)" % [max_err, frames, at.y])
	_check("%s_walk_facing" % label, flip_errors == 0, "flip_errors=%d" % flip_errors)
	_check("%s_walk_anim_playing" % label, anim_ok, "animation=%s" % s.animation)
	_check("%s_walk_anim_advances" % label, frame_changes >= WALK_FRAMES - 1,
			"frame_changes=%d over %d frames" % [frame_changes, frames])
	_check("%s_walk_full_cycle" % label, seen.size() == WALK_FRAMES,
			"seen_frames=%d/%d" % [seen.size(), WALK_FRAMES])
	enemy.queue_free()
	await get_tree().physics_frame


func _test_walk_advances_and_pause(scene: PackedScene, label: String) -> void:
	var enemy := _spawn(scene, Vector2(1250, 960))
	for i in 20:
		await get_tree().physics_frame
	var s := _sprite_of(enemy)
	if s.sprite_frames == null or not s.sprite_frames.has_animation("walk"):
		_check("%s_anim_exists" % label, false, "walk animation missing")
		enemy.queue_free()
		await get_tree().physics_frame
		return
	_check("%s_anim_exists" % label, true)

	# Unpaused: the visible frame must advance within one second.
	var frame0 := s.frame
	var advanced := false
	for i in 60:
		await get_tree().physics_frame
		if s.frame != frame0:
			advanced = true
			break
	_check("%s_anim_advances_unpaused" % label, advanced, "frame %d -> %d" % [frame0, s.frame])

	# Pause: the walk cycle must freeze with the tree.
	get_tree().paused = true
	await get_tree().physics_frame
	var paused_frame := s.frame
	var paused_pos := enemy.global_position
	for i in 12:
		await get_tree().physics_frame
	_check("%s_anim_paused_frozen" % label,
			s.frame == paused_frame and enemy.global_position == paused_pos,
			"frame %d -> %d" % [paused_frame, s.frame])
	get_tree().paused = false
	await get_tree().physics_frame

	# Resume: the visible frame must start advancing again.
	var resumed := false
	for i in 60:
		await get_tree().physics_frame
		if s.frame != paused_frame:
			resumed = true
			break
	_check("%s_anim_resumes_after_pause" % label, resumed,
			"frame %d -> %d playing=%s" % [paused_frame, s.frame, s.is_playing()])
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
