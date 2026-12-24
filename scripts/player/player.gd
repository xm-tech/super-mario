class_name Player
extends CharacterBody2D
## Mario-style platformer hero. Origin is at the feet.

signal died
signal jumped

enum State { NORMAL, HURT, DEAD, WIN }

const WALK_SPEED := 330.0
const RUN_SPEED := 520.0
const GROUND_ACCEL := 2600.0
const AIR_ACCEL := 1800.0
const FRICTION := 3200.0
const JUMP_VELOCITY := -1280.0
const JUMP_CUT := -420.0
const GRAVITY := 3400.0
const MAX_FALL := 1500.0
const COYOTE_TIME := 0.1
const JUMP_BUFFER := 0.12
const HURT_TIME := 0.35
const INVINCIBLE_TIME := 1.8
const STAR_TIME := 8.0
const DEATH_DELAY := 1.6
const BIG_SCALE := 1.34
const WALK_FRAMES := 8
const RUN_FRAMES := 8
const WALK_ANIM_FPS := 14.0
## The run sheet is 8 frames of a 16-source-frame @24fps cycle (0.667 s/cycle),
## so 12fps replays the clip at its own pace (1.5 cycles/s). 16fps (2 cycles/s)
## was reported as too quick; the original 30fps read as flicker. Readability
## beats foot slide here: matching the 520px/s ground travel would need ~37fps.
## 12fps also divides a 60Hz tick evenly (5 render frames per sprite frame).
## See ART_SPEC.md "Hero run".
const RUN_ANIM_FPS := 12.0
## Enter the run cycle above RUN_ANIM_ENTER, keep it above RUN_ANIM_EXIT
## (hysteresis so a speed hovering near the threshold does not flicker).
## RUN_ANIM_EXIT must sit above WALK_SPEED so releasing run drops back to walk.
const RUN_ANIM_ENTER := 380.0
const RUN_ANIM_EXIT := 350.0
const SMALL_HEIGHT := 100.0
const BIG_HEIGHT := 148.0
const BODY_WIDTH := 40.0
const HURT_WIDTH := 44.0
const SPRITE_BASE_Y := -56.0

var state: State = State.NORMAL
var is_big := false
var facing := 1
## True while star power is active: immune to damage and defeats enemies on contact.
var star_active := false

var _coyote := 0.0
var _jump_buffer := 0.0
var _jumped_this_frame := false
var _hurt_timer := 0.0
var _invincible_timer := 0.0
var _star_timer := 0.0
var _death_timer := 0.0
var _death_emitted := false
var _form_tween: Tween

@onready var sprite: AnimatedSprite2D = $Sprite
@onready var body_shape: CollisionShape2D = $CollisionShape2D
@onready var hurtbox: Area2D = $Hurtbox


func _ready() -> void:
	add_to_group("player")
	_make_shapes_local()
	_build_animations()
	sprite.play("idle")
	hurtbox.area_entered.connect(_on_hurtbox_area_entered)
	_debug_log_walk_asset()
	_resize_for_form(true)


func _make_shapes_local() -> void:
	# The .tscn sub-resources are shared by every instance of the scene, so
	# resizing one player's shape for BIG would leak into every later life.
	# Give this instance its own copies before any form is applied.
	if body_shape.shape != null:
		body_shape.shape = body_shape.shape.duplicate()
	var hurt_shape := hurtbox.get_child(0) as CollisionShape2D
	if hurt_shape != null and hurt_shape.shape != null:
		hurt_shape.shape = hurt_shape.shape.duplicate()


func _debug_log_walk_asset() -> void:
	if not OS.is_debug_build():
		return
	var walk := ResourceLoader.load("res://assets/sprites/player_walk.png") as Texture2D
	if walk == null:
		print("WALK ASSET missing")
		return
	var image := walk.get_image()
	print("WALK ASSET ", walk.resource_path, " ", image.get_size(), " hash=", hash(image.get_data()))


func _physics_process(delta: float) -> void:
	if state == State.DEAD:
		_physics_dead(delta)
		return
	if state == State.WIN:
		velocity.x = move_toward(velocity.x, 0.0, FRICTION * delta)
		velocity.y = minf(velocity.y + GRAVITY * delta, MAX_FALL)
		move_and_slide()
		sprite.speed_scale = 1.0
		_play_anim("idle")
		return

	var input_dir := Input.get_axis("move_left", "move_right")

	if state == State.HURT:
		_hurt_timer -= delta
		if _hurt_timer <= 0.0:
			state = State.NORMAL
	else:
		_apply_horizontal(input_dir, delta)
		_handle_jump(delta)

	velocity.y = minf(velocity.y + GRAVITY * delta, MAX_FALL)

	# is_on_floor() still reports the previous move_and_slide() here, so a frame
	# that just started a jump would refill the coyote window and allow a second
	# jump in mid-air. _jumped_this_frame keeps the window closed for that frame.
	if _jumped_this_frame:
		_coyote = 0.0
	elif is_on_floor():
		_coyote = COYOTE_TIME
	else:
		_coyote = maxf(0.0, _coyote - delta)
	_jumped_this_frame = false
	_jump_buffer = maxf(0.0, _jump_buffer - delta)

	var was_on_floor := is_on_floor()
	move_and_slide()
	if not was_on_floor and is_on_floor():
		_invincible_timer = maxf(_invincible_timer, 0.0)

	_handle_head_bumps()
	_update_animation(input_dir)
	_update_invincibility(delta)
	_update_star(delta)


func _apply_horizontal(input_dir: float, delta: float) -> void:
	var running := Input.is_action_pressed("run")
	var target_speed := (RUN_SPEED if running else WALK_SPEED) * input_dir
	var accel := GROUND_ACCEL if is_on_floor() else AIR_ACCEL
	if absf(input_dir) > 0.01:
		velocity.x = move_toward(velocity.x, target_speed, accel * delta)
		facing = 1 if input_dir > 0.0 else -1
		sprite.flip_h = facing < 0
	else:
		var decel := FRICTION if is_on_floor() else AIR_ACCEL * 0.6
		velocity.x = move_toward(velocity.x, 0.0, decel * delta)


func _handle_jump(delta: float) -> void:
	if Input.is_action_just_pressed("jump"):
		_jump_buffer = JUMP_BUFFER
	if _jump_buffer > 0.0 and _coyote > 0.0:
		velocity.y = JUMP_VELOCITY
		_jump_buffer = 0.0
		_coyote = 0.0
		_jumped_this_frame = true
		AudioManager.play_sfx("jump", randf_range(0.95, 1.06))
		jumped.emit()
	if Input.is_action_just_released("jump") and velocity.y < JUMP_CUT:
		velocity.y = JUMP_CUT


func _handle_head_bumps() -> void:
	for i in get_slide_collision_count():
		var collision := get_slide_collision(i)
		if collision == null:
			continue
		if collision.get_normal().y > 0.55:
			var collider := collision.get_collider()
			if collider != null and collider.has_method("hit_from_below"):
				collider.hit_from_below(self)


func _update_animation(input_dir: float) -> void:
	if state == State.HURT:
		sprite.speed_scale = 1.0
		_play_anim("hurt")
		return
	if not is_on_floor():
		sprite.speed_scale = 1.0
		_play_anim("jump")
		return
	var ground_speed := absf(velocity.x)
	if _wants_run_anim(ground_speed):
		_play_anim("run")
		sprite.speed_scale = clampf(ground_speed / RUN_SPEED, 0.6, 1.2)
	elif ground_speed > 25.0:
		_play_anim("walk")
		sprite.speed_scale = clampf(ground_speed / WALK_SPEED, 0.8, 1.9)
	else:
		_play_anim("idle")
		if absf(input_dir) < 0.01:
			sprite.speed_scale = 1.0


func _wants_run_anim(ground_speed: float) -> bool:
	if sprite.sprite_frames == null or not sprite.sprite_frames.has_animation("run"):
		return false
	var threshold := RUN_ANIM_EXIT if sprite.animation == &"run" else RUN_ANIM_ENTER
	return ground_speed > threshold


func _play_anim(name: String) -> void:
	if sprite.animation != name and sprite.sprite_frames != null and sprite.sprite_frames.has_animation(name):
		sprite.play(name)


func _update_invincibility(delta: float) -> void:
	if _invincible_timer <= 0.0:
		return
	_invincible_timer -= delta
	if _invincible_timer <= 0.0:
		sprite.modulate.a = 1.0
	else:
		sprite.modulate.a = 0.35 if fmod(_invincible_timer, 0.16) < 0.08 else 1.0


func _update_star(delta: float) -> void:
	if _star_timer <= 0.0:
		return
	_star_touch_enemies()
	_star_timer -= delta
	if _star_timer <= 0.0:
		star_active = false
		sprite.modulate = Color(1, 1, 1, 1)
		return
	star_active = true
	sprite.modulate = Color.from_hsv(fmod(_star_timer * 2.5, 1.0), 0.65, 1.0, 1.0)


func _star_touch_enemies() -> void:
	for area in hurtbox.get_overlapping_areas():
		var source := area.get_parent()
		if source != null and source.has_method("_stomped"):
			source.call("_stomped", self)


func _physics_dead(delta: float) -> void:
	_death_timer += delta
	velocity.y = minf(velocity.y + GRAVITY * delta, MAX_FALL)
	global_position += velocity * delta
	if _death_timer >= DEATH_DELAY and not _death_emitted:
		_death_emitted = true
		died.emit()


func _on_hurtbox_area_entered(area: Area2D) -> void:
	if state == State.DEAD or state == State.WIN:
		return
	var source := area.get_parent()
	if source == null:
		return
	if _star_timer > 0.0:
		# Star power: enemy contact defeats the enemy; hazards are harmless.
		if source.has_method("_stomped"):
			source.call("_stomped", self)
		return
	if source.has_method("player_contact"):
		source.player_contact(self)


# --- public API used by pickups, enemies, blocks and the level ---------------

func reset_for_spawn() -> void:
	state = State.NORMAL
	is_big = false
	velocity = Vector2.ZERO
	_death_timer = 0.0
	_death_emitted = false
	_hurt_timer = 0.0
	_invincible_timer = 0.0
	_star_timer = 0.0
	star_active = false
	_coyote = 0.0
	_jump_buffer = 0.0
	_jumped_this_frame = false
	sprite.modulate = Color(1, 1, 1, 1)
	_resize_for_form(true)
	sprite.speed_scale = 1.0
	sprite.play("idle")


func bounce(strength: float = 820.0) -> void:
	velocity.y = -strength
	_coyote = 0.0


## Star power: immune to damage and defeats enemies on contact for `duration` s.
func start_star(duration: float = STAR_TIME) -> void:
	_star_timer = duration
	star_active = true
	_invincible_timer = 0.0


func grow() -> void:
	AudioManager.play_sfx("powerup")
	if is_big:
		return
	GameState.add_score(1000)
	is_big = true
	_resize_for_form()
	_invincible_timer = 1.2
	_level_up_effect()


func shrink() -> void:
	if not is_big:
		return
	is_big = false
	_resize_for_form()
	_invincible_timer = INVINCIBLE_TIME
	AudioManager.play_sfx("powerdown")


func hurt(from_position: Vector2) -> void:
	if state == State.DEAD or state == State.WIN or _invincible_timer > 0.0 or _star_timer > 0.0:
		return
	var direction := signf(global_position.x - from_position.x)
	if direction == 0.0:
		direction = 1.0
	if is_big:
		shrink()
		state = State.HURT
		_hurt_timer = HURT_TIME
		velocity = Vector2(direction * 320.0, -620.0)
		AudioManager.play_sfx("bump")
	else:
		die()


func die() -> void:
	if state == State.DEAD:
		return
	state = State.DEAD
	_death_timer = 0.0
	_death_emitted = false
	_star_timer = 0.0
	star_active = false
	hurtbox.set_deferred("monitoring", false)
	collision_layer = 0
	collision_mask = 0
	velocity = Vector2(0.0, -980.0)
	sprite.modulate = Color(1, 1, 1, 1)
	sprite.speed_scale = 1.0
	_play_anim("hurt")
	AudioManager.play_sfx("death")


func freeze_for_win() -> void:
	state = State.WIN
	velocity.x = 0.0
	sprite.speed_scale = 1.0
	_play_anim("idle")


func _resize_for_form(instant: bool = false) -> void:
	var height := BIG_HEIGHT if is_big else SMALL_HEIGHT
	var rect := body_shape.shape as RectangleShape2D
	if rect != null:
		rect.size = Vector2(BODY_WIDTH, height)
	body_shape.position = Vector2(0.0, -height * 0.5)
	var hurt_shape := hurtbox.get_child(0) as CollisionShape2D
	if hurt_shape != null:
		var hurt_rect := hurt_shape.shape as RectangleShape2D
		if hurt_rect != null:
			hurt_rect.size = Vector2(HURT_WIDTH, height + 4.0)
		hurt_shape.position = Vector2(0.0, -height * 0.5)
	var scale_factor := BIG_SCALE if is_big else 1.0
	var target_scale := Vector2(scale_factor, scale_factor)
	if _form_tween != null and _form_tween.is_valid():
		_form_tween.kill()
	_form_tween = null
	sprite.position = Vector2(0.0, SPRITE_BASE_Y * scale_factor)
	if instant:
		sprite.scale = target_scale
		return
	_form_tween = create_tween()
	_form_tween.tween_property(sprite, "scale", target_scale, 0.12)


func _level_up_effect() -> void:
	var tween := create_tween()
	tween.tween_property(sprite, "modulate", Color(1.6, 1.6, 0.7, 1.0), 0.08)
	tween.tween_property(sprite, "modulate", Color(1.0, 1.0, 1.0, 1.0), 0.18)


func _build_animations() -> void:
	var frames := SpriteFrames.new()
	if frames.has_animation("default"):
		frames.remove_animation("default")
	_add_single(frames, "idle", "res://assets/sprites/player_idle.png")
	_add_single(frames, "jump", "res://assets/sprites/player_jump.png")
	_add_single(frames, "hurt", "res://assets/sprites/player_hurt.png")
	_add_sheet(frames, "walk", "res://assets/sprites/player_walk.png", WALK_FRAMES, WALK_ANIM_FPS)
	_add_sheet(frames, "run", "res://assets/sprites/player_run.png", RUN_FRAMES, RUN_ANIM_FPS)
	sprite.sprite_frames = frames


func _add_sheet(frames: SpriteFrames, anim: String, path: String, count: int, fps: float) -> void:
	if count <= 0 or not ResourceLoader.exists(path):
		return
	var sheet := load(path) as Texture2D
	if sheet == null:
		return
	frames.add_animation(anim)
	frames.set_animation_speed(anim, fps)
	frames.set_animation_loop(anim, true)
	var frame_height := sheet.get_height()
	var frame_width := sheet.get_width() / count
	for i in count:
		var atlas := AtlasTexture.new()
		atlas.atlas = sheet
		atlas.region = Rect2(i * frame_width, 0, frame_width, frame_height)
		frames.add_frame(anim, atlas)


func _add_single(frames: SpriteFrames, anim: String, path: String) -> void:
	if not ResourceLoader.exists(path):
		return
	var texture := load(path) as Texture2D
	if texture == null:
		return
	frames.add_animation(anim)
	frames.set_animation_loop(anim, false)
	frames.set_animation_speed(anim, 10.0)
	frames.add_frame(anim, texture)
