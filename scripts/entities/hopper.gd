class_name Hopper
extends EnemyBase
## Hopping enemy. Walks the ground like a Goomba, turns at walls/ledges and
## jumps about once every JUMP_INTERVAL seconds. Can be stomped.

const JUMP_INTERVAL := 1.2
const JUMP_VELOCITY := -900.0
const KILL_Y := 1800.0

var _jump_timer := JUMP_INTERVAL


func _physics_process(delta: float) -> void:
	if not alive:
		return
	_jump_timer -= delta
	velocity.y = minf(velocity.y + GRAVITY * delta, MAX_FALL)
	velocity.x = direction * move_speed
	if is_on_floor() and _jump_timer <= 0.0:
		velocity.y = JUMP_VELOCITY
		_jump_timer = JUMP_INTERVAL
	move_and_slide()
	if is_on_wall():
		_turn_around()
	if edge_turn and is_on_floor() and _ledge_ahead():
		_turn_around()
	if global_position.y > KILL_Y:
		queue_free()
		return
	sprite.flip_h = direction < 0
