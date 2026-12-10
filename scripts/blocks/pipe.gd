extends StaticBody2D
## Warp pipe. The level sets the visible height in tiles.

@export var pipe_height_tiles := 3

@onready var sprite: Sprite2D = $Sprite
@onready var shape_node: CollisionShape2D = $CollisionShape2D


func _ready() -> void:
	apply_height(pipe_height_tiles)


func apply_height(tiles: int) -> void:
	var height := float(tiles) * 64.0
	var base_texture_height := 192.0
	sprite.scale = Vector2(1.0, height / base_texture_height)
	sprite.position.y = -height * 0.5
	var rect := RectangleShape2D.new()
	rect.size = Vector2(120.0, height - 4.0)
	shape_node.shape = rect
	shape_node.position = Vector2(0, -height * 0.5)
