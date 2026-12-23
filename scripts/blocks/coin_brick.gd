class_name CoinBrick
extends StaticBody2D
## Multi-coin brick. Gives one coin per hit from below, up to MAX_COINS times,
## then turns into an empty used block. Looks like a normal brick until spent.

const MAX_COINS := 10

const COIN_POPUP := preload("res://scenes/effects/coin_popup.tscn")
const USED_TEXTURE := preload("res://assets/sprites/block_used.png")

var remaining := MAX_COINS
var empty := false

@onready var sprite: Sprite2D = $Sprite


func hit_from_below(_player: Player) -> void:
	if empty:
		AudioManager.play_sfx("bump")
		return
	remaining -= 1
	GameState.add_coin()
	var popup := COIN_POPUP.instantiate()
	get_parent().add_child(popup)
	popup.global_position = global_position + Vector2(0, -72)
	_bump()
	if remaining <= 0:
		empty = true
		sprite.texture = USED_TEXTURE


func _bump() -> void:
	var base_y := sprite.position.y
	var tween := create_tween()
	tween.tween_property(sprite, "position:y", base_y - 12.0, 0.07)
	tween.tween_property(sprite, "position:y", base_y, 0.09)
