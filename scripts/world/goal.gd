extends Area2D
## End-of-level flagpole trigger.

signal reached

var _used := false


func _ready() -> void:
	body_entered.connect(_on_body_entered)


func _on_body_entered(body: Node2D) -> void:
	if _used or not body is Player:
		return
	_used = true
	set_deferred("monitoring", false)
	reached.emit()
