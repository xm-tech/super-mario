extends Node
## Verifies the shipped 4x96x112 walk sheet and the Player scene's walk animation.
## The four frames are FLUX drawings of the idle character, post-processed onto
## one palette; every frame reuses the exact idle head so walking never changes
## the character's face/cap.

const SHEET := "res://assets/sprites/player_walk.png"
const IDLE := "res://assets/sprites/player_idle.png"
const W := 96
const H := 112
const FRAMES := 4
const HEAD_H := 34

var failures: Array[String] = []


func check(cond: bool, msg: String) -> void:
	if not cond:
		failures.append(msg)
		print("FAIL ", msg)


func count_color(img: Image, kind: String) -> int:
	var n := 0
	for y in H:
		for x in W:
			var c := img.get_pixel(x, y)
			if c.a <= 0.5:
				continue
			match kind:
				"red":
					if c.r > 0.59 and c.g < 0.35 and c.b < 0.35:
						n += 1
				"blue":
					if c.b > 0.43 and c.b > c.r + 0.16:
						n += 1
				"brown":
					if c.r > 0.24 and c.g > 0.12 and c.g < 0.63 and c.b < 0.39 and c.r > c.g + 0.04:
						n += 1
				"white":
					if c.r > 0.75 and c.g > 0.75 and c.b > 0.75:
						n += 1
				"pink":
					if c.r > 0.55 and c.b > 0.55 and absf(c.r - c.b) < 0.39 and c.g < 0.42:
						n += 1
	return n


func white_centroid_x(img: Image) -> float:
	var total := 0.0
	var count := 0
	for y in range(45, 86):
		for x in W:
			var c := img.get_pixel(x, y)
			if c.a > 0.5 and c.r > 0.75 and c.g > 0.75 and c.b > 0.75:
				total += float(x)
				count += 1
	return total / float(count) if count > 0 else -1.0


func boot_edge(img: Image, leftmost: bool) -> int:
	var best := -1
	for y in H:
		for x in W:
			var c := img.get_pixel(x, y)
			if c.a > 0.5 and c.r > 0.24 and c.g > 0.12 and c.g < 0.63 and c.b < 0.39 and c.r > c.g + 0.04:
				if best == -1 or (leftmost and x < best) or (not leftmost and x > best):
					best = x
	return best


func leg_span(img: Image) -> int:
	var lo := W
	var hi := -1
	for y in range(84, H):
		for x in W:
			if img.get_pixel(x, y).a > 0.12:
				lo = mini(lo, x)
				hi = maxi(hi, x)
	return hi - lo + 1 if hi >= 0 else 0


func is_cap_red(c: Color) -> bool:
	return c.a > 0.5 and c.r > 0.667 and c.g < 0.314 and c.b < 0.314


func cap_bbox(img: Image) -> Rect2i:
	var min_x := 9999
	var max_x := -1
	var min_y := 9999
	var max_y := -1
	for y in mini(22, img.get_height()):
		for x in img.get_width():
			if is_cap_red(img.get_pixel(x, y)):
				min_x = mini(min_x, x)
				max_x = maxi(max_x, x)
				min_y = mini(min_y, y)
				max_y = maxi(max_y, y)
	if max_x < 0:
		return Rect2i()
	return Rect2i(min_x, min_y, max_x - min_x + 1, max_y - min_y + 1)


func head_matches_idle(frame: Image, idle: Image) -> bool:
	var cap := cap_bbox(frame)
	if cap.size.x <= 0:
		return false
	var cx := float(cap.position.x) + float(cap.size.x - 1) / 2.0
	var px := int(round(cx - 32.0))
	var py := cap.position.y - 1
	for y in HEAD_H:
		for x in 64:
			var i_c := idle.get_pixel(x, y)
			var dx := px + x
			var dy := py + y
			var f_c := Color(0, 0, 0, 0)
			if dx >= 0 and dx < W and dy >= 0 and dy < H:
				f_c = frame.get_pixel(dx, dy)
			if i_c.a > 0.01 or f_c.a > 0.01:
				if not i_c.is_equal_approx(f_c):
					return false
	return true


func _ready() -> void:
	var img := Image.load_from_file(ProjectSettings.globalize_path(SHEET))
	check(img != null and not img.is_empty(), "walk sheet loads")
	if img == null or img.is_empty():
		_finish()
		return
	check(img.get_width() == W * FRAMES and img.get_height() == H, "sheet is 384x112")
	var idle := Image.load_from_file(ProjectSettings.globalize_path(IDLE))
	check(idle != null and idle.get_width() == 64 and idle.get_height() == H, "idle sheet is 64x112")
	var frames: Array[Image] = []
	for i in FRAMES:
		frames.append(img.get_region(Rect2i(i * W, 0, W, H)))
	var min_top := H
	var max_top := 0
	var wcx: Array[float] = []
	var spans: Array[int] = []
	var bl: Array[int] = []
	var br: Array[int] = []
	for i in FRAMES:
		var used := frames[i].get_used_rect()
		check(used.end.y == H, "frame %d feet on the ground line" % i)
		min_top = mini(min_top, used.position.y)
		max_top = maxi(max_top, used.position.y)
		check(count_color(frames[i], "red") > 80, "frame %d has cap/shirt" % i)
		check(count_color(frames[i], "blue") > 150, "frame %d has overalls" % i)
		check(count_color(frames[i], "brown") > 50, "frame %d has boots" % i)
		check(count_color(frames[i], "white") > 40, "frame %d has gloves" % i)
		check(count_color(frames[i], "pink") == 0, "frame %d has no pink background left" % i)
		check(head_matches_idle(frames[i], idle), "frame %d reuses the idle head exactly" % i)
		wcx.append(white_centroid_x(frames[i]))
		spans.append(leg_span(frames[i]))
		bl.append(boot_edge(frames[i], true))
		br.append(boot_edge(frames[i], false))
	check(max_top - min_top >= 0 and max_top - min_top <= 6, "body bobs 0-6 px")
	var wmin := 999.0
	var wmax := 0.0
	var smin := 9999
	var smax := 0
	var blmin := 9999
	var blmax := 0
	var brmin := 9999
	var brmax := 0
	for i in FRAMES:
		check(wcx[i] > 0.0, "gloves visible in frame %d" % i)
		wmin = minf(wmin, wcx[i])
		wmax = maxf(wmax, wcx[i])
		smin = mini(smin, spans[i])
		smax = maxi(smax, spans[i])
		blmin = mini(blmin, bl[i])
		blmax = maxi(blmax, bl[i])
		brmin = mini(brmin, br[i])
		brmax = maxi(brmax, br[i])
	check(wmax - wmin >= 6.0, "arms swing across the cycle")
	check(smax - smin >= 10, "legs open and close across the cycle")
	check(blmax - blmin >= 6, "back boot travels forward")
	check(brmax - brmin >= 6, "front boot travels back")
	for i in FRAMES:
		for j in range(i + 1, FRAMES):
			check(frames[i].get_data() != frames[j].get_data(), "frames %d/%d differ" % [i, j])
	var player: Node = load("res://scenes/entities/player.tscn").instantiate()
	add_child(player)
	await get_tree().process_frame
	var sprite: AnimatedSprite2D = player.get_node("Sprite")
	var sf: SpriteFrames = sprite.sprite_frames
	check(sf.has_animation("walk"), "walk animation exists")
	check(sf.get_frame_count("walk") == FRAMES, "walk has %d frames" % FRAMES)
	check(sf.get_animation_speed("walk") >= 6.0, "walk speed >= 6 fps")
	var first: AtlasTexture = sf.get_frame_texture("walk", 0) as AtlasTexture
	check(first != null and first.region.size.x == W, "walk atlas slices are %dx%d" % [W, H])
	player.queue_free()
	_finish()


func _finish() -> void:
	if failures.is_empty():
		print("WALK ANIM TEST PASS")
		get_tree().quit(0)
	else:
		print("WALK ANIM TEST FAIL: ", failures.size())
		get_tree().quit(1)
