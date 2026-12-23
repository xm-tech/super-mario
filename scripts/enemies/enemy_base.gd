class_name EnemyBase
extends CharacterBody2D
## Shared walking-enemy behaviour (Goomba / Koopa). Origin is at the feet.

@export var move_speed := 80.0
@export var score_value := 100
@export var edge_turn := false
@export var stomp_strength := 820.0

var direction := -1
var alive := true
## Seconds of game time accumulated in _physics_process; drives the walk cycle.
var walk_phase := 0.0

const GRAVITY := 3400.0
const MAX_FALL := 1400.0
const WORLD_MASK := 1
## Walk cycle: ~2.4 steps per second: fast enough to read as a waddle.
const WALK_RATE := 15.0
## Feet-anchored wobble: the body squashes down and widens, the feet stay put.
const WALK_SQUASH := 0.06
const WALK_WIDEN := 0.04

@onready var sprite: Sprite2D = $Sprite
@onready var hurtbox: Area2D = $Hurtbox

# Sprite anchor authored in the scene (feet of the art at the body origin).
var _sprite_anchor := Vector2.ZERO
var _sprite_base_scale := Vector2.ONE
var _sprite_half_height := 0.0
# Local y of the art's bottom edge; every pose keeps the sprite bottom here.
var _feet_local_y := 0.0


func _ready() -> void:
	add_to_group("enemies")
	hurtbox.monitorable = true
	hurtbox.monitoring = false
	# Keep the anchor authored in the scene and only read where the texture's
	# bottom edge sits relative to it, so walk/squash poses stay planted.
	_sprite_anchor = sprite.position
	_sprite_base_scale = sprite.scale
	if sprite.texture != null:
		_sprite_half_height = sprite.texture.get_height() * 0.5
	_feet_local_y = _sprite_anchor.y + _sprite_half_height * _sprite_base_scale.y
	sprite.flip_h = direction < 0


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
	walk_phase += delta
	_update_walk_anim()


func _update_walk_anim() -> void:
	# Subtle feet-anchored waddle so single-frame art still reads as alive.
	var wobble := sin(walk_phase * WALK_RATE)
	_apply_sprite_shape(1.0 + WALK_WIDEN * wobble, 1.0 - WALK_SQUASH * wobble)


## Sets the sprite's scale relative to the authored scale while keeping the
## bottom edge of the art at the authored feet line.
func _apply_sprite_shape(scale_x: float, scale_y: float) -> void:
	sprite.scale = Vector2(_sprite_base_scale.x * scale_x, _sprite_base_scale.y * scale_y)
	sprite.position = Vector2(_sprite_anchor.x, _feet_local_y - _sprite_half_height * sprite.scale.y)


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
	var squash_pos := Vector2(_sprite_anchor.x, _feet_local_y - _sprite_half_height * squash_scale.y)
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
