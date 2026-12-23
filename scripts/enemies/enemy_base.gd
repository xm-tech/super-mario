class_name EnemyBase
extends CharacterBody2D
## Shared walking-enemy behaviour (Goomba / Koopa). Origin is at the feet.

@export var move_speed := 80.0
@export var score_value := 100
@export var edge_turn := false
@export var stomp_strength := 820.0
## Horizontal 8-frame walk sheet. Empty or missing falls back to fallback_texture.
@export var walk_sheet_path := ""
## Single-frame art used when the walk sheet is unavailable.
@export var fallback_texture: Texture2D
## Frames per second of the 8-frame walk cycle.
@export var walk_fps := 8.0

var direction := -1
var alive := true

const GRAVITY := 3400.0
const MAX_FALL := 1400.0
const WORLD_MASK := 1
const WALK_FRAMES := 8

@onready var sprite: AnimatedSprite2D = $Sprite
@onready var hurtbox: Area2D = $Hurtbox

# Feet-anchored sprite state derived from the loaded frame.
var _sprite_center_x := 0.0
var _sprite_base_scale := Vector2.ONE
var _sprite_half_height := 0.0
# Local y of the art's bottom edge; every pose keeps the sprite bottom here.
var _feet_local_y := 0.0


func _ready() -> void:
	add_to_group("enemies")
	hurtbox.monitorable = true
	hurtbox.monitoring = false
	_build_animations()
	sprite.flip_h = direction < 0
	sprite.play("walk")


func _build_animations() -> void:
	var frames := SpriteFrames.new()
	if frames.has_animation("default"):
		frames.remove_animation("default")
	frames.add_animation("walk")
	frames.set_animation_speed("walk", walk_fps)
	frames.set_animation_loop("walk", true)
	var sheet: Texture2D = null
	if walk_sheet_path != "" and ResourceLoader.exists(walk_sheet_path):
		sheet = load(walk_sheet_path) as Texture2D
	var frame_height := 0.0
	if sheet != null:
		var frame_width := sheet.get_width() / WALK_FRAMES
		frame_height = float(sheet.get_height())
		for i in WALK_FRAMES:
			var atlas := AtlasTexture.new()
			atlas.atlas = sheet
			atlas.region = Rect2(i * frame_width, 0, frame_width, frame_height)
			frames.add_frame("walk", atlas)
	elif fallback_texture != null:
		# Sheet missing: keep the old single-frame art so the game still runs.
		frame_height = float(fallback_texture.get_height())
		frames.add_frame("walk", fallback_texture)
	sprite.sprite_frames = frames
	_sprite_base_scale = sprite.scale
	_sprite_center_x = sprite.position.x
	_feet_local_y = 0.0
	_sprite_half_height = frame_height * 0.5
	_apply_sprite_shape(1.0, 1.0)


func _physics_process(delta: float) -> void:
	if not alive:
		return
	velocity.y = minf(velocity.y + GRAVITY * delta, MAX_FALL)
	velocity.x = direction * move_speed
	move_and_slide()

	if is_on_wall():
		_turn_around()
	if edge_turn and is_on_floor() and _ledge_ahead():
		_turn_around()
	if global_position.y > 1800.0:
		queue_free()
		return

	sprite.flip_h = direction < 0


## Sets the sprite's scale relative to the authored scale while keeping the
## bottom edge of the art at the authored feet line.
func _apply_sprite_shape(scale_x: float, scale_y: float) -> void:
	sprite.scale = Vector2(_sprite_base_scale.x * scale_x, _sprite_base_scale.y * scale_y)
	sprite.position = Vector2(_sprite_center_x, _feet_local_y - _sprite_half_height * sprite.scale.y)


func player_contact(player: Player) -> void:
	if not alive:
		return
	var stomping := player.velocity.y > 60.0 and player.global_position.y < global_position.y - 16.0
	if stomping:
		_stomped(player)
	else:
		player.hurt(global_position)


func _stomped(player: Player) -> void:
	if not alive:
		return
	alive = false
	GameState.add_score(score_value)
	AudioManager.play_sfx("stomp")
	player.bounce(stomp_strength)
	hurtbox.set_deferred("monitorable", false)
	collision_layer = 0
	collision_mask = 0
	# Squash about the feet: tween scale and position together so the bottom
	# edge stays on the ground instead of shrinking around the sprite centre.
	var squash_scale := Vector2(_sprite_base_scale.x * 1.25, _sprite_base_scale.y * 0.2)
	var squash_pos := Vector2(_sprite_center_x, _feet_local_y - _sprite_half_height * squash_scale.y)
	var tween := create_tween()
	tween.set_parallel(true)
	tween.tween_property(sprite, "scale", squash_scale, 0.16)
	tween.tween_property(sprite, "position", squash_pos, 0.16)
	tween.tween_property(sprite, "modulate:a", 0.0, 0.25)
	await tween.finished
	queue_free()


func _turn_around() -> void:
	direction *= -1
	sprite.flip_h = direction < 0


func _ledge_ahead() -> bool:
	var from := global_position + Vector2(direction * 20.0, -6.0)
	var to := from + Vector2(0.0, 56.0)
	var query := PhysicsRayQueryParameters2D.create(from, to, WORLD_MASK)
	var result := get_world_2d().direct_space_state.intersect_ray(query)
	return result.is_empty()
