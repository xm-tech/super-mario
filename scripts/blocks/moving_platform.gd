class_name MovingPlatform
extends AnimatableBody2D
## Back-and-forth moving platform. Origin sits at the bottom-centre of the
## start cell; the 64x16 collision is centred in the cell. The end point is
## position + target_offset (pixels). Travels linearly at SPEED px/s and rests
## PAUSE_TIME seconds at each end. Being an AnimatableBody2D it carries a
## CharacterBody2D standing on it.

@export var target_offset: Vector2 = Vector2.ZERO

const SPEED := 96.0
const PAUSE_TIME := 0.4

var _start := Vector2.ZERO
var _travel := Vector2.ZERO
var _length := 0.0
var _distance := 0.0
var _direction := 1.0
var _pause := 0.0
var _initialized := false


func _physics_process(delta: float) -> void:
	# The level assigns position after add_child(), so the start point is
	# captured on the first physics frame instead of in _ready().
	if not _initialized:
		_initialized = true
		_start = position
		_travel = target_offset
		_length = _travel.length()
		if _length <= 0.001:
			return
	if _length <= 0.001:
		return
	if _pause > 0.0:
		_pause -= delta
		return
	_distance += _direction * SPEED * delta
	if _distance >= _length:
		_distance = _length
		_direction = -1.0
		_pause = PAUSE_TIME
	elif _distance <= 0.0:
		_distance = 0.0
		_direction = 1.0
		_pause = PAUSE_TIME
	position = _start + _travel * (_distance / _length)
