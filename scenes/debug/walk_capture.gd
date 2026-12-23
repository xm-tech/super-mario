extends Node2D
## Renders each walk frame in the real level for visual QA.
## Run with --resolution 1920x1080 to get 1920x1080 output (the project's window
## override is 1280x720, which is what the viewport texture uses by default).

var level: Node2D
var player: Node2D

func _ready() -> void:
	GameState.level_index = 1
	level = load("res://scenes/levels/level.tscn").instantiate()
	add_child(level)
	await get_tree().create_timer(1.2).timeout
	player = level.get("player")
	player.set("_invincible_timer", 999.0)
	player.global_position = Vector2(320, 700)
	player.velocity = Vector2.ZERO
	await get_tree().create_timer(1.4).timeout
	player.set_physics_process(false)
	player.set("_invincible_timer", 0.0)
	player.set("_hurt_timer", 0.0)
	var sprite0: AnimatedSprite2D = player.get_node("Sprite")
	sprite0.modulate = Color(1, 1, 1, 1)
	var screen_pos: Vector2 = player.get_global_transform_with_canvas().origin
	print("WALK POS ", screen_pos)
	var sprite: AnimatedSprite2D = player.get_node("Sprite")
	sprite.play("walk")
	sprite.pause()
	for i in sprite.sprite_frames.get_frame_count("walk"):
		sprite.frame = i
		await get_tree().create_timer(0.15).timeout
		await RenderingServer.frame_post_draw
		var img := get_viewport().get_texture().get_image()
		img.save_png("res://art/captures/walk_seq/frame_%d.png" % i)
		print("WALK SEQ %d saved %s" % [i, str(img.get_size())])
	get_tree().quit(0)
