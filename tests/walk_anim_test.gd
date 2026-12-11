extends Node
## Verifies the shipped 64x112, 12-frame video-driven cut-out walk sheet and the Player scene's walk animation.
## The rig re-poses one contact drawing: 1 px body bob, contralateral arm/leg swing.

const SHEET := "res://assets/sprites/player_walk.png"
const W := 64
const H := 112
const FRAMES := 12

var failures: Array[String] = []


func check(cond: bool, msg: String) -> void:
	if not cond:
		failures.append(msg)
		print("FAIL ", msg)


func glove_x(img: Image, near: bool) -> float:
	var total := 0.0
	var count := 0
	for y in range(56, H):
		for x in range(W):
			# The near arm is the screen-right one; the far arm is screen-left.
			if near and x < 32:
				continue
			if not near and x >= 32:
				continue
			var c := img.get_pixel(x, y)
			if c.a > 0.5 and c.r > 0.78 and c.g > 0.78 and c.b > 0.78:
				total += float(x)
				count += 1
	return total / float(count) if count > 0 else -1.0


func boot_edge(img: Image, leftmost: bool) -> int:
	var best := -1
	for y in range(90, H):
		for x in range(W):
			var c := img.get_pixel(x, y)
			if c.a > 0.5 and c.r > 0.35 and c.g > 0.18 and c.g < 0.6 and c.b < 0.38 and c.r > c.g + 0.15:
				if best == -1 or (leftmost and x < best) or (not leftmost and x > best):
					best = x
	return best


func _ready() -> void:
	var img := Image.load_from_file(ProjectSettings.globalize_path(SHEET))
	check(img != null and not img.is_empty(), "walk sheet loads")
	if img == null or img.is_empty():
		_finish()
		return
	check(img.get_width() == W * FRAMES and img.get_height() == H, "sheet is 768x112")
	var frames: Array[Image] = []
	for i in FRAMES:
		frames.append(img.get_region(Rect2i(i * W, 0, W, H)))
	var min_top := H
	var max_top := 0
	for i in FRAMES:
		var used := frames[i].get_used_rect()
		check(used.end.y == H, "frame %d feet on the ground line" % i)
		min_top = mini(min_top, used.position.y)
		max_top = maxi(max_top, used.position.y)
	check(max_top - min_top >= 1 and max_top - min_top <= 3, "torso/head bobs 1-3 px")
	for i in FRAMES:
		for j in range(i + 1, FRAMES):
			check(frames[i].get_data() != frames[j].get_data(), "frames %d/%d differ" % [i, j])
	var ng0 := glove_x(frames[0], true)
	var ng4 := glove_x(frames[6], true)
	var fg0 := glove_x(frames[0], false)
	var fg4 := glove_x(frames[6], false)
	check(ng0 > 0.0 and ng4 > 0.0, "near glove visible")
	check(fg0 > 0.0 and fg4 > 0.0, "far glove visible")
	check(absf(ng0 - ng4) >= 4.0, "near arm swings")
	check(absf(fg0 - fg4) >= 3.0, "far arm swings")
	var bl_min := H
	var bl_max := 0
	var br_min := W
	var br_max := 0
	for i in FRAMES:
		var bl := boot_edge(frames[i], true)
		var br := boot_edge(frames[i], false)
		bl_min = mini(bl_min, bl)
		bl_max = maxi(bl_max, bl)
		br_min = mini(br_min, br)
		br_max = maxi(br_max, br)
	var bl0 := bl_max
	var bl4 := bl_min
	var br0 := br_min
	var br4 := br_max
	check(bl0 >= 0 and bl4 >= 0, "back boot visible")
	check(br0 >= 0 and br4 >= 0, "front boot visible")
	check(absf(bl0 - bl4) >= 6.0, "back boot steps forward")
	check(absf(br0 - br4) >= 6.0, "front boot steps back")
	var player: Node = load("res://scenes/entities/player.tscn").instantiate()
	add_child(player)
	await get_tree().process_frame
	var sprite: AnimatedSprite2D = player.get_node("Sprite")
	var sf: SpriteFrames = sprite.sprite_frames
	check(sf.has_animation("walk"), "walk animation exists")
	check(sf.get_frame_count("walk") == FRAMES, "walk has %d frames" % FRAMES)
	check(sf.get_animation_speed("walk") > 10.0, "walk speed > 10 fps")
	player.queue_free()
	_finish()


func _finish() -> void:
	if failures.is_empty():
		print("WALK ANIM TEST PASS")
		get_tree().quit(0)
	else:
		print("WALK ANIM TEST FAIL: ", failures.size())
		get_tree().quit(1)
