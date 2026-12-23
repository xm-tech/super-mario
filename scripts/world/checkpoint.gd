extends Area2D
## Mid-level checkpoint flag. Saves the respawn x position for this level.

var activated := false

@onready var flag: Sprite2D = $Flag


func _ready() -> void:
	body_entered.connect(_on_body_entered)
	# every checkpoint at or behind the saved one has already been used
	if GameState.checkpoint_active and global_position.x <= GameState.checkpoint_x + 2.0:
		activated = true
		set_deferred("monitoring", false)
		flag.modulate = Color(0.55, 1.0, 0.6, 1.0)


func _on_body_entered(body: Node2D) -> void:
	if activated or not body is Player:
		return
	activated = true
	GameState.set_checkpoint(global_position.x)
	GameState.add_score(500)
	AudioManager.play_sfx("checkpoint")
	set_deferred("monitoring", false)
	flag.modulate = Color(0.55, 1.0, 0.6, 1.0)
	var tween := create_tween()
	tween.tween_property(flag, "scale", Vector2(1.25, 1.25), 0.12)
	tween.tween_property(flag, "scale", Vector2(1.0, 1.0), 0.12)
