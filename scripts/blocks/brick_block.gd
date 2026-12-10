extends StaticBody2D
## Breakable brick block. Big player smashes it; small player just bumps it.

const DEBRIS_SCENE := preload("res://scenes/effects/brick_debris.tscn")

var broken := false

@onready var sprite: Sprite2D = $Sprite


func hit_from_below(player: Player) -> void:
	if broken:
		return
	if player.is_big:
		_break()
	else:
		AudioManager.play_sfx("bump")
		_bump()


func _break() -> void:
	broken = true
	GameState.add_score(50)
	AudioManager.play_sfx("break")
	var debris := DEBRIS_SCENE.instantiate()
	get_parent().add_child(debris)
	debris.global_position = global_position + Vector2(0, -32)
	queue_free()


func _bump() -> void:
	var base_y := sprite.position.y
	var tween := create_tween()
	tween.tween_property(sprite, "position:y", base_y - 10.0, 0.07)
	tween.tween_property(sprite, "position:y", base_y, 0.09)
