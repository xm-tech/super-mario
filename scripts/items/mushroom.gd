extends CharacterBody2D
## Super mushroom power-up: emerges from a block, then walks along the ground.

const GRAVITY := 3400.0
const MAX_FALL := 1400.0
const SPEED := 150.0
const WORLD_MASK := 1
const KILL_Y := 1800.0

## Landing prediction runs at the physics step so it matches the real body.
const SIM_STEP := 1.0 / 60.0
const SIM_MAX_STEPS := 240
const SUPPORT_PROBE := 2.0
const WALL_PROBE_LIFT := 2.0

var active := false
var direction := 1
var _emerging := false

@onready var pickup: Area2D = $Pickup
@onready var _sprite: Sprite2D = $Sprite
@onready var _body_shape: CollisionShape2D = $CollisionShape2D


func _ready() -> void:
	pickup.body_entered.connect(_on_pickup)


func emerge(target: Vector2) -> void:
	if _emerging:
		return
	_emerging = true
	var tween := create_tween()
	tween.tween_property(self, "global_position", target, 0.45)
	await tween.finished
	_emerging = false
	active = true
	velocity.x = direction * SPEED


func _physics_process(delta: float) -> void:
	if not active:
		return
	velocity.y = minf(velocity.y + GRAVITY * delta, MAX_FALL)
	velocity.x = direction * SPEED
	move_and_slide()
	if is_on_wall():
		_turn_around()
	if is_on_floor() and _ledge_ahead():
		_turn_around()
	if global_position.y > KILL_Y:
		queue_free()


func _turn_around() -> void:
	direction *= -1
	_sprite.flip_h = direction < 0


func _ledge_ahead() -> bool:
	# The mushroom must not walk itself into a bottomless pit. Look straight
	# down from the leading edge all the way to the kill line: if there is no
	# solid ground anywhere below it, that is a genuine pit and it turns around.
	# A lower platform below the leading edge is a legal drop; when the ground
	# drops, also check that the fall actually lands on it instead of sailing
	# past a narrow ledge into the pit beyond.
	var from := global_position + Vector2(direction * _body_half_width(), -1.0)
	var hit := _ray_down(from)
	if hit.is_empty():
		return true
	if hit.position.y <= global_position.y + 2.0:
		return false
	return not _drop_lands_safely()


func _ray_down(from: Vector2) -> Dictionary:
	var query := PhysicsRayQueryParameters2D.create(from, Vector2(from.x, KILL_Y), WORLD_MASK)
	return get_world_2d().direct_space_state.intersect_ray(query)


func _body_half_width() -> float:
	var rect := _body_shape.shape as RectangleShape2D
	return rect.size.x * 0.5 if rect != null else 26.0


func _drop_lands_safely() -> bool:
	# Follow the body along its actual ballistic path (same speed, gravity and
	# body rectangle) one frame at a time. Walking off a ledge is safe as long
	# as a solid surface catches the body before it falls past the kill line.
	var pos := global_position
	var vy := 0.0
	var on_floor := true
	var step_x := float(direction) * SPEED * SIM_STEP
	for step in SIM_MAX_STEPS:
		var nx := pos.x + step_x
		if on_floor:
			# A wall stops the walker (it turns around there): not a pit.
			if _body_hits(Vector2(nx, pos.y), -WALL_PROBE_LIFT):
				return true
			if _body_supported_at(Vector2(nx, pos.y)):
				pos.x = nx
				continue
			# Walked past the ledge: begin to fall from here.
			pos.x = nx
			on_floor = false
			vy = 0.0
		else:
			# Slide down a wall instead of passing through it.
			if not _body_hits(Vector2(nx, pos.y), -WALL_PROBE_LIFT):
				pos.x = nx
			vy = minf(vy + GRAVITY * SIM_STEP, MAX_FALL)
			var ny := pos.y + vy * SIM_STEP
			if _body_hits(Vector2(pos.x, ny), 0.0):
				# Resolve the contact: highest free y between old and new.
				var lo := pos.y
				var hi := ny
				for i in 10:
					var mid := (lo + hi) * 0.5
					if _body_hits(Vector2(pos.x, mid), 0.0):
						hi = mid
					else:
						lo = mid
				pos.y = lo
				if _body_supported_at(pos):
					return true
				vy = 0.0
			else:
				pos.y = ny
		if pos.y > KILL_Y:
			return false
	return false


func _body_supported_at(feet: Vector2) -> bool:
	return _body_hits(feet, SUPPORT_PROBE)


func _body_hits(feet: Vector2, vertical_shift: float) -> bool:
	var params := PhysicsShapeQueryParameters2D.new()
	params.shape = _body_shape.shape
	params.transform = Transform2D(0.0, feet + _body_shape.position + Vector2(0.0, vertical_shift))
	params.collision_mask = WORLD_MASK
	params.collide_with_bodies = true
	params.collide_with_areas = false
	params.exclude = [get_rid()]
	return not get_world_2d().direct_space_state.intersect_shape(params, 1).is_empty()


func _on_pickup(body: Node2D) -> void:
	if not body is Player:
		return
	var player := body as Player
	player.grow()
	queue_free()
