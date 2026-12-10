extends Camera2D
## Smoothed follow camera with horizontal look-ahead and a clamped vertical band.

@export var y_min := 460.0
@export var y_max := 620.0
@export var y_offset := -100.0
@export var look_ahead_gain := 0.22
@export var look_ahead_max := 150.0

var target: Node2D


func _ready() -> void:
	position_smoothing_enabled = true
	position_smoothing_speed = 7.0
	process_callback = Camera2D.CAMERA2D_PROCESS_PHYSICS


func follow(node: Node2D) -> void:
	target = node
	global_position = _desired_position()
	reset_smoothing()


func set_level_bounds(width_px: float, height_px: float) -> void:
	limit_left = 0
	limit_top = 0
	limit_right = int(width_px)
	limit_bottom = int(height_px)


func _physics_process(delta: float) -> void:
	if target == null or not is_instance_valid(target):
		return
	global_position = global_position.lerp(_desired_position(), clampf(delta * 8.0, 0.0, 1.0))


func _desired_position() -> Vector2:
	if target == null:
		return global_position
	var velocity := Vector2.ZERO
	if target is CharacterBody2D:
		velocity = (target as CharacterBody2D).velocity
	var look := clampf(velocity.x * look_ahead_gain, -look_ahead_max, look_ahead_max)
	var desired := target.global_position + Vector2(look, y_offset)
	desired.y = clampf(desired.y, y_min, y_max)
	return desired
