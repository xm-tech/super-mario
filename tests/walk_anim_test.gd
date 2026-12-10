extends Node
## Verifies the shipped 64x112 walk sheet and the Player scene's walk animation.

const SHEET := "res://assets/sprites/player_walk.png"
const W := 64
const H := 112
const HEAD_H := 44

var failures: Array[String] = []


func check(cond: bool, msg: String) -> void:
	if not cond:
		failures.append(msg)
		print("FAIL ", msg)


func _ready() -> void:
	var img := Image.load_from_file(ProjectSettings.globalize_path(SHEET))
	check(img != null and not img.is_empty(), "walk sheet loads")
	if img == null or img.is_empty():
		_finish()
		return
	check(img.get_width() == W * 4 and img.get_height() == H, "sheet is 256x112")
	var frames: Array[Image] = []
	for i in 4:
		frames.append(img.get_region(Rect2i(i * W, 0, W, H)))
	var first_head := frames[0].get_region(Rect2i(0, 0, W, HEAD_H))
	for i in range(1, 4):
		check(frames[i].get_region(Rect2i(0, 0, W, HEAD_H)).get_data() == first_head.get_data(),
			"frame %d head band identical" % i)
		check(frames[i].get_used_rect().position.y == 0, "frame %d head top locked" % i)
		check(frames[i].get_used_rect().end.y == H, "frame %d feet on ground line" % i)
	for i in 4:
		for j in range(i + 1, 4):
			check(frames[i].get_data() != frames[j].get_data(), "frames %d/%d differ" % [i, j])
	var player: Node = load("res://scenes/entities/player.tscn").instantiate()
	add_child(player)
	await get_tree().process_frame
	var sprite: AnimatedSprite2D = player.get_node("Sprite")
	var sf: SpriteFrames = sprite.sprite_frames
	check(sf.has_animation("walk"), "walk animation exists")
	check(sf.get_frame_count("walk") == 4, "walk has 4 frames")
	check(sf.get_animation_speed("walk") > 8.0, "walk speed > 8 fps")
	player.queue_free()
	_finish()


func _finish() -> void:
	if failures.is_empty():
		print("WALK ANIM TEST PASS")
		get_tree().quit(0)
	else:
		print("WALK ANIM TEST FAIL: ", failures.size())
		get_tree().quit(1)
