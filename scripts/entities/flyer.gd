class_name Flyer
extends EnemyBase
## Flying enemy. Patrols horizontally at its row height (no gravity), bobs on a
## small sine wave and turns around at walls or the level's left/right edges.
## Can be stomped like any other enemy.

const FLOAT_AMPLITUDE := 12.0
const FLOAT_SPEED := 3.2
const EDGE_MARGIN := 32.0
const KILL_Y := 1800.0

var _bob_origin_y := 0.0
var _bob_phase := 0.0
var _initialized := false
var _level_width := -1.0
var _bounds_checked := false


func _physics_process(delta: float) -> void:
	if not alive:
		return
	if not _initialized:
		_initialized = true
		_bob_origin_y = global_position.y
	if not _bounds_checked:
		_bounds_checked = true
		_level_width = _find_level_width()
	velocity.x = direction * move_speed
	velocity.y = 0.0
	move_and_slide()
	if is_on_wall():
		_turn_around()
	elif _at_level_edge():
		_turn_around()
	_bob_phase += delta * FLOAT_SPEED
	global_position.y = _bob_origin_y + sin(_bob_phase) * FLOAT_AMPLITUDE
	if global_position.y > KILL_Y:
		queue_free()
		return
	sprite.flip_h = direction < 0


func _at_level_edge() -> bool:
	if _level_width <= 0.0:
		return false
	if direction < 0.0 and global_position.x <= EDGE_MARGIN:
		return true
	if direction > 0.0 and global_position.x >= _level_width - EDGE_MARGIN:
		return true
	return false


## Walks up the ancestors for the baked Level's map_size so the flyer knows
## where the map's left/right edges are. Returns -1 when there is no level
## (e.g. a standalone test scene); walls still turn the flyer then.
func _find_level_width() -> float:
	var node := get_parent()
	while node != null:
		var size_value: Variant = node.get("map_size")
		if size_value is Vector2i and (size_value as Vector2i).x > 0:
			return float((size_value as Vector2i).x * 64)
		node = node.get_parent()
	return -1.0
