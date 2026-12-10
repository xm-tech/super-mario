extends Node2D
## Little "+N" score label that floats up and fades.

var _label: Label


func _ready() -> void:
	_label = $Label


func setup(text: String, world_position: Vector2, color: Color = Color(1, 1, 1)) -> void:
	global_position = world_position
	if _label == null:
		_label = $Label
	_label.text = text
	_label.modulate = color
	var tween := create_tween()
	tween.set_parallel(true)
	tween.tween_property(self, "position:y", position.y - 80.0, 0.9)
	tween.tween_property(_label, "modulate:a", 0.0, 0.9)
	tween.chain().tween_callback(queue_free)
