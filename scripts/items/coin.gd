extends Area2D
## Spinning coin pickup.

var _base_y := 0.0
var _phase := 0.0
var _taken := false
var _anchored := false


func _ready() -> void:
	body_entered.connect(_on_body_entered)
	_phase = randf() * TAU


func _process(delta: float) -> void:
	if not _anchored:
		# level.gd assigns the position right after add_child(), i.e. after
		# _ready(), so the first frame is the first moment the real row is known
		_base_y = position.y
		_anchored = true
	_phase += delta * 4.0
	position.y = _base_y + sin(_phase) * 5.0


func _on_body_entered(body: Node2D) -> void:
	if _taken or not body is Player:
		return
	_taken = true
	GameState.add_coin()
	var popup: Node = preload("res://scenes/effects/coin_popup.tscn").instantiate()
	get_parent().add_child(popup)
	popup.global_position = global_position + Vector2(0, -24)
	queue_free()
