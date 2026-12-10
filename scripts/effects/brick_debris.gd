extends Node2D
## Four brick chunks that fly apart when a big player breaks a brick block.

const DEBRIS_TEXTURE := preload("res://assets/sprites/block_brick.png")

var _chunks: Array[Dictionary] = []
var _life := 0.0


func _ready() -> void:
	var regions := [Rect2(0, 0, 32, 32), Rect2(32, 0, 32, 32), Rect2(0, 32, 32, 32), Rect2(32, 32, 32, 32)]
	var offsets := [Vector2(-16, -16), Vector2(16, -16), Vector2(-16, 16), Vector2(16, 16)]
	var speeds := [Vector2(-220, -720), Vector2(220, -720), Vector2(-320, -500), Vector2(320, -500)]
	for i in 4:
		var atlas := AtlasTexture.new()
		atlas.atlas = DEBRIS_TEXTURE
		atlas.region = regions[i]
		var sprite := Sprite2D.new()
		sprite.texture = atlas
		sprite.position = offsets[i]
		add_child(sprite)
		_chunks.append({"node": sprite, "velocity": speeds[i], "spin": randf_range(-8.0, 8.0)})


func _process(delta: float) -> void:
	_life += delta
	if _life > 1.6:
		queue_free()
		return
	for chunk in _chunks:
		var sprite: Sprite2D = chunk["node"]
		var velocity: Vector2 = chunk["velocity"]
		velocity.y += 2600.0 * delta
		chunk["velocity"] = velocity
		sprite.position += velocity * delta
		sprite.rotation += chunk["spin"] * delta
		sprite.modulate.a = maxf(0.0, sprite.modulate.a - delta * 1.6)
