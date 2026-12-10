extends Sprite2D
## Small coin that pops out of a block and fades upward.


func _ready() -> void:
	var tween := create_tween()
	tween.set_parallel(true)
	tween.tween_property(self, "position:y", position.y - 90.0, 0.55)
	tween.tween_property(self, "modulate:a", 0.0, 0.55)
	tween.chain().tween_callback(queue_free)
