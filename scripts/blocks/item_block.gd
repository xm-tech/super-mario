class_name ItemBlock
extends StaticBody2D
## Question block. Hit from below for a coin or a mushroom.

@export_enum("coin", "mushroom") var content: String = "coin"

const MUSHROOM_SCENE := preload("res://scenes/items/mushroom.tscn")
const COIN_POPUP := preload("res://scenes/effects/coin_popup.tscn")
const USED_TEXTURE := preload("res://assets/sprites/block_used.png")

var used := false

@onready var sprite: Sprite2D = $Sprite


func hit_from_below(_player: Player) -> void:
	if used:
		AudioManager.play_sfx("bump")
		return
	used = true
	AudioManager.play_sfx("bump")
	_bump()
	sprite.texture = USED_TEXTURE
	if content == "mushroom":
		var mushroom := MUSHROOM_SCENE.instantiate()
		get_parent().add_child(mushroom)
		mushroom.global_position = global_position + Vector2(0, -32)
		mushroom.emerge(global_position + Vector2(0, -64))
	else:
		GameState.add_coin()
		var popup := COIN_POPUP.instantiate()
		get_parent().add_child(popup)
		popup.global_position = global_position + Vector2(0, -72)


func _bump() -> void:
	var base_y := sprite.position.y
	var tween := create_tween()
	tween.tween_property(sprite, "position:y", base_y - 14.0, 0.08)
	tween.tween_property(sprite, "position:y", base_y, 0.1)
