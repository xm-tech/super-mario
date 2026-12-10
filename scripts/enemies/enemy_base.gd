class_name EnemyBase
extends CharacterBody2D
## Shared walking-enemy behaviour (Goomba / Koopa). Origin is at the feet.

@export var move_speed := 80.0
@export var score_value := 100
@export var edge_turn := false
@export var stomp_strength := 820.0

var direction := -1
var alive := true

const GRAVITY := 3400.0
const MAX_FALL := 1400.0
const WORLD_MASK := 1

@onready var sprite: Sprite2D = $Sprite
@onready var hurtbox: Area2D = $Hurtbox


func _ready() -> void:
	add_to_group("enemies")
	hurtbox.monitorable = true
	hurtbox.monitoring = false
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

	# subtle walk bob so single-frame art still reads as alive
	var bob := sin(Time.get_ticks_msec() * 0.012) * 1.5
	sprite.position.y = sprite_base_y() + bob


func sprite_base_y() -> float:
	return -sprite.texture.get_height() * 0.5 if sprite.texture != null else 0.0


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
	var tween := create_tween()
	tween.set_parallel(true)
	tween.tween_property(sprite, "scale", Vector2(1.25, 0.2), 0.16)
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
