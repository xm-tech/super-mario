extends Node
## Verifies the shipped 8x96x112 hero walk sheet and the Player scene's walk animation.
##
## The sheet is cut from one H3-Max first/last-frame video of the original
## explorer by tools/build_hero_from_video.py, so the checks are about two
## things:
##   * gait -- feet on the ground line, legs open and close, both boots travel,
##     the gloves swing, every frame is a full character, frames differ;
##   * cross-frame consistency -- the eight frames must read as one character:
##     constant head size, stable head silhouette, a torso that neither drifts
##     nor resizes, no jump and no freeze between neighbours (loop included),
##     every colour on the idle/jump/hurt palette, and a head that still
##     matches the idle sprite.
##
## Thresholds mirror tools/verify_walk.py.

const SHEET := "res://assets/sprites/player_walk.png"
const IDLE := "res://assets/sprites/player_idle.png"
const STYLE_SPRITES := [
	"res://assets/sprites/player_idle.png",
	"res://assets/sprites/player_jump.png",
	"res://assets/sprites/player_hurt.png",
]

const W := 96
const H := 112
const FRAMES := 8
const IDLE_W := 64

# body bands (rows) of the 112px tall explorer
const JACKET_Y0 := 30
const JACKET_Y1 := 53
const TROUSER_Y0 := 70
const TROUSER_Y1 := 106
const BOOT_Y0 := 80
const GLOVE_Y0 := 45
const GLOVE_Y1 := 81
const LEG_Y0 := 84
const SCARF_ROW_PIXELS := 3

# thresholds (mirrors tools/verify_walk.py)
const MAX_BOB := 6
const MAX_HEAD_W_RANGE := 1
const MAX_HEAD_H_RANGE := 1
const MIN_HEAD_IOU := 0.85
const MIN_HEAD_IOU_IDLE := 0.85
const MAX_JACKET_CX_RANGE := 1.5
const MAX_JACKET_W_RANGE := 4.0
const MAX_HEAD_OFFSET_RANGE := 4.0
const MAX_AREA_CV := 0.08
const MIN_ADJ_IOU := 0.30
const MAX_ADJ_IOU := 0.97
const MAX_STEP_DEV := 0.15
const MIN_LEG_SPAN_RANGE := 10
const MIN_BOOT_TRAVEL := 6
const MIN_GLOVE_SWING := 6
const MIN_PART_PIXELS := {
	"scarf": 60,
	"jacket": 200,
	"trousers": 100,
	"boots": 150,
	"gloves": 60,
}

var failures: Array[String] = []


func check(cond: bool, msg: String) -> void:
	if not cond:
		failures.append(msg)
		print("FAIL ", msg)


func blank_mask(size: int) -> PackedByteArray:
	var m := PackedByteArray()
	m.resize(size)
	return m


## Classifies every opaque pixel of one sprite into body-part masks.
func analyse(img: Image) -> Dictionary:
	var w := img.get_width()
	var h := img.get_height()
	var alpha := blank_mask(w * h)
	var scarf := blank_mask(w * h)
	var jacket := blank_mask(w * h)
	var trousers := blank_mask(w * h)
	var boots := blank_mask(w * h)
	var gloves := blank_mask(w * h)
	var magenta := blank_mask(w * h)
	var green_per_row := PackedInt32Array()
	green_per_row.resize(h)
	var top := h
	var bottom := -1
	for y in h:
		for x in w:
			var c := img.get_pixel(x, y)
			if c.a <= 0.5:
				continue
			var i := y * w + x
			alpha[i] = 1
			top = mini(top, y)
			bottom = maxi(bottom, y)
			var hue := c.h * 360.0
			if hue >= 100.0 and hue <= 160.0 and c.s >= 0.60:
				scarf[i] = 1
				green_per_row[y] += 1
			if hue >= 160.0 and hue <= 200.0 and c.s >= 0.75 and c.v >= 0.45:
				jacket[i] = 1
			if y >= TROUSER_Y0 and y < TROUSER_Y1 and hue >= 185.0 and hue <= 215.0 \
					and c.s >= 0.40 and c.s <= 0.72 and c.v <= 0.50:
				trousers[i] = 1
			if y >= BOOT_Y0 and hue >= 10.0 and hue <= 40.0 and c.s >= 0.50:
				boots[i] = 1
			if y >= GLOVE_Y0 and y < GLOVE_Y1 and hue >= 45.0 and hue <= 65.0 \
					and c.s >= 0.20 and c.v >= 0.60:
				gloves[i] = 1
			if hue >= 280.0 and hue <= 330.0 and c.s >= 0.50:
				magenta[i] = 1
	var scarf_top := top + 25
	for y in range(top, h):
		if green_per_row[y] >= SCARF_ROW_PIXELS:
			scarf_top = y
			break
	return {
		"w": w, "h": h,
		"alpha": alpha, "scarf": scarf, "jacket": jacket, "trousers": trousers,
		"boots": boots, "gloves": gloves, "magenta": magenta,
		"top": top, "bottom": bottom, "scarf_top": scarf_top,
	}


func count_mask(mask: PackedByteArray) -> int:
	var n := 0
	for v in mask:
		if v == 1:
			n += 1
	return n


## Alpha of everything above the scarf: hat, hair and face.
func head_crop(d: Dictionary) -> Dictionary:
	var w: int = d["w"]
	var alpha: PackedByteArray = d["alpha"]
	var top: int = d["top"]
	var scarf_top: int = d["scarf_top"]
	var x0 := w
	var x1 := -1
	for y in range(top, scarf_top):
		for x in w:
			if alpha[y * w + x] == 1:
				x0 = mini(x0, x)
				x1 = maxi(x1, x)
	x1 += 1
	var cw := x1 - x0
	var ch := scarf_top - top
	var crop := blank_mask(cw * ch)
	for y in ch:
		for x in cw:
			crop[y * cw + x] = alpha[(top + y) * w + (x0 + x)]
	return {"mask": crop, "w": cw, "h": ch, "x0": x0, "x1": x1, "top": top}


func padded(crop: Dictionary, w: int, h: int) -> PackedByteArray:
	var out := blank_mask(w * h)
	var src: PackedByteArray = crop["mask"]
	var cw: int = crop["w"]
	var ch: int = crop["h"]
	for y in ch:
		for x in cw:
			out[y * w + x] = src[y * cw + x]
	return out


func mask_iou(a: PackedByteArray, b: PackedByteArray) -> float:
	var inter := 0
	var union := 0
	for i in a.size():
		if a[i] == 1 and b[i] == 1:
			inter += 1
		if a[i] == 1 or b[i] == 1:
			union += 1
	return float(inter) / float(union) if union > 0 else 0.0


func band_stats(d: Dictionary, key: String, y0: int, y1: int) -> Vector2:
	var w: int = d["w"]
	var mask: PackedByteArray = d[key]
	var total_x := 0.0
	var count := 0
	var per_row := 0
	for y in range(y0, y1):
		for x in w:
			if mask[y * w + x] == 1:
				total_x += float(x)
				count += 1
				per_row += 1
	var cx := total_x / float(count) if count > 0 else NAN
	return Vector2(cx, float(per_row) / float(y1 - y0))


func leg_span(d: Dictionary) -> int:
	var w: int = d["w"]
	var alpha: PackedByteArray = d["alpha"]
	var lo := w
	var hi := -1
	for y in range(LEG_Y0, d["h"]):
		for x in w:
			if alpha[y * w + x] == 1:
				lo = mini(lo, x)
				hi = maxi(hi, x)
	return hi - lo + 1 if hi >= 0 else 0


func edge_x(d: Dictionary, key: String, leftmost: bool) -> int:
	var w: int = d["w"]
	var mask: PackedByteArray = d[key]
	var best := -1
	for i in mask.size():
		if mask[i] == 1:
			var x := i % w
			if best == -1 or (leftmost and x < best) or (not leftmost and x > best):
				best = x
	return best


func centroid_x(d: Dictionary, key: String) -> float:
	var w: int = d["w"]
	var mask: PackedByteArray = d[key]
	var total := 0.0
	var count := 0
	for i in mask.size():
		if mask[i] == 1:
			total += float(i % w)
			count += 1
	return total / float(count) if count > 0 else -1.0


func style_palette() -> Dictionary:
	var pal := {}
	for path in STYLE_SPRITES:
		var img := Image.load_from_file(ProjectSettings.globalize_path(path))
		if img == null or img.is_empty():
			continue
		for y in img.get_height():
			for x in img.get_width():
				var c := img.get_pixel(x, y)
				if c.a8 > 200:
					pal[Vector3i(c.r8, c.g8, c.b8)] = true
	return pal


func off_palette_pixels(img: Image, pal: Dictionary) -> int:
	var n := 0
	for y in img.get_height():
		for x in img.get_width():
			var c := img.get_pixel(x, y)
			if c.a8 > 200 and not pal.has(Vector3i(c.r8, c.g8, c.b8)):
				n += 1
	return n


func float_range(values: Array[float]) -> float:
	var lo := values[0]
	var hi := values[0]
	for v in values:
		lo = minf(lo, v)
		hi = maxf(hi, v)
	return hi - lo


func int_range(values: Array[int]) -> int:
	var lo := values[0]
	var hi := values[0]
	for v in values:
		lo = mini(lo, v)
		hi = maxi(hi, v)
	return hi - lo


func _ready() -> void:
	var sheet := Image.load_from_file(ProjectSettings.globalize_path(SHEET))
	check(sheet != null and not sheet.is_empty(), "walk sheet loads")
	if sheet == null or sheet.is_empty():
		_finish()
		return
	check(sheet.get_width() == W * FRAMES and sheet.get_height() == H,
			"sheet is %dx%d" % [W * FRAMES, H])
	var idle := Image.load_from_file(ProjectSettings.globalize_path(IDLE))
	check(idle != null and idle.get_width() == IDLE_W and idle.get_height() == H,
			"idle sprite is 64x112")
	if idle == null or idle.is_empty():
		_finish()
		return

	var frames: Array[Image] = []
	var data: Array[Dictionary] = []
	for i in FRAMES:
		var f := sheet.get_region(Rect2i(i * W, 0, W, H))
		frames.append(f)
		data.append(analyse(f))
	var pal := style_palette()
	var idle_data := analyse(idle)

	# ------------------------------------------------------------- structure
	var tops: Array[int] = []
	var bottoms: Array[int] = []
	for i in FRAMES:
		tops.append(data[i]["top"])
		bottoms.append(data[i]["bottom"])
		check(data[i]["bottom"] == H - 1, "frame %d feet on the ground line" % i)
		check(count_mask(data[i]["magenta"]) == 0, "frame %d has no magenta left" % i)
		check(off_palette_pixels(frames[i], pal) == 0,
				"frame %d stays on the idle/jump/hurt palette" % i)
		for part in MIN_PART_PIXELS:
			check(count_mask(data[i][part]) >= int(MIN_PART_PIXELS[part]),
					"frame %d has enough %s" % [i, part])
	check(int_range(tops) >= 0 and int_range(tops) <= MAX_BOB, "head top bobs 0-6 px")

	# ------------------------------------------------------------------ gait
	var legs: Array[int] = []
	var boot_lo: Array[int] = []
	var boot_hi: Array[int] = []
	var glove_cx: Array[float] = []
	for i in FRAMES:
		legs.append(leg_span(data[i]))
		boot_lo.append(edge_x(data[i], "boots", true))
		boot_hi.append(edge_x(data[i], "boots", false))
		glove_cx.append(centroid_x(data[i], "gloves"))
	check(int_range(legs) >= MIN_LEG_SPAN_RANGE, "the legs open and close across the cycle")
	check(int_range(boot_lo) >= MIN_BOOT_TRAVEL, "the back boot travels forward")
	check(int_range(boot_hi) >= MIN_BOOT_TRAVEL, "the front boot travels back")
	check(float_range(glove_cx) >= float(MIN_GLOVE_SWING), "the arms swing across the cycle")

	# ------------------------------------------------ cross-frame consistency
	var crops: Array[Dictionary] = []
	var head_w: Array[int] = []
	var head_h: Array[int] = []
	for i in FRAMES:
		var c := head_crop(data[i])
		crops.append(c)
		head_w.append(c["w"])
		head_h.append(c["h"])
	check(int_range(head_w) <= MAX_HEAD_W_RANGE, "head width range <= 1px")
	check(int_range(head_h) <= MAX_HEAD_H_RANGE, "head height range <= 1px")

	var max_w := 0
	var max_h := 0
	var idle_crop := head_crop(idle_data)
	for c in crops:
		max_w = maxi(max_w, c["w"])
		max_h = maxi(max_h, c["h"])
	max_w = maxi(max_w, idle_crop["w"])
	max_h = maxi(max_h, idle_crop["h"])
	var pads: Array[PackedByteArray] = []
	for c in crops:
		pads.append(padded(c, max_w, max_h))
	var idle_pad := padded(idle_crop, max_w, max_h)
	var worst_head := 1.0
	for i in FRAMES:
		for j in range(i + 1, FRAMES):
			worst_head = minf(worst_head, mask_iou(pads[i], pads[j]))
	check(worst_head >= MIN_HEAD_IOU, "head silhouette IoU %.3f >= %.2f" % [worst_head, MIN_HEAD_IOU])
	var worst_idle := 1.0
	for i in FRAMES:
		worst_idle = minf(worst_idle, mask_iou(idle_pad, pads[i]))
	check(worst_idle >= MIN_HEAD_IOU_IDLE,
			"head silhouette vs idle %.3f >= %.2f" % [worst_idle, MIN_HEAD_IOU_IDLE])

	var jacket_cx: Array[float] = []
	var jacket_w: Array[float] = []
	var head_cx: Array[float] = []
	var head_off: Array[float] = []
	for i in FRAMES:
		var st := band_stats(data[i], "jacket", JACKET_Y0, JACKET_Y1)
		jacket_cx.append(st.x)
		jacket_w.append(st.y)
		var cx := (float(crops[i]["x0"]) + float(crops[i]["x1"])) / 2.0
		head_cx.append(cx)
		head_off.append(cx - st.x)
	check(float_range(jacket_cx) <= MAX_JACKET_CX_RANGE,
			"torso centre range %.2fpx <= %.1fpx" % [float_range(jacket_cx), MAX_JACKET_CX_RANGE])
	check(float_range(jacket_w) <= MAX_JACKET_W_RANGE,
			"chest width range %.2fpx <= %.1fpx" % [float_range(jacket_w), MAX_JACKET_W_RANGE])
	check(float_range(head_off) <= MAX_HEAD_OFFSET_RANGE,
			"head offset range %.2fpx <= %.1fpx" % [float_range(head_off), MAX_HEAD_OFFSET_RANGE])

	var areas: Array[float] = []
	for i in FRAMES:
		areas.append(float(count_mask(data[i]["alpha"])))
	var mean_area := 0.0
	for v in areas:
		mean_area += v / float(FRAMES)
	var variance := 0.0
	for v in areas:
		variance += (v - mean_area) * (v - mean_area) / float(FRAMES)
	var area_cv := sqrt(variance) / mean_area if mean_area > 0.0 else 1.0
	check(area_cv <= MAX_AREA_CV, "alpha area CV %.4f <= %.2f" % [area_cv, MAX_AREA_CV])

	# ------------------------------------------------------------ continuity
	var adj: Array[float] = []
	for i in FRAMES:
		adj.append(mask_iou(data[i]["alpha"], data[(i + 1) % FRAMES]["alpha"]))
	var sorted_adj: Array[float] = adj.duplicate()
	sorted_adj.sort()
	var median := (sorted_adj[3] + sorted_adj[4]) / 2.0
	var worst_dev := 0.0
	for i in FRAMES:
		check(adj[i] >= MIN_ADJ_IOU and adj[i] <= MAX_ADJ_IOU,
				"adjacent IoU %d->%d in [%.2f, %.2f]" % [i, (i + 1) % FRAMES, MIN_ADJ_IOU, MAX_ADJ_IOU])
		worst_dev = maxf(worst_dev, absf(adj[i] - median))
	check(worst_dev <= MAX_STEP_DEV,
			"loop/adjacent step deviation %.4f <= %.2f" % [worst_dev, MAX_STEP_DEV])

	for i in FRAMES:
		for j in range(i + 1, FRAMES):
			check(frames[i].get_data() != frames[j].get_data(), "frames %d/%d differ" % [i, j])

	# --------------------------------------------------------------- runtime
	var player: Node = load("res://scenes/entities/player.tscn").instantiate()
	add_child(player)
	await get_tree().process_frame
	var sprite: AnimatedSprite2D = player.get_node("Sprite")
	var sf: SpriteFrames = sprite.sprite_frames
	check(sf.has_animation("walk"), "walk animation exists")
	check(sf.get_frame_count("walk") == FRAMES, "walk has %d frames" % FRAMES)
	check(sf.get_animation_speed("walk") >= 6.0, "walk speed >= 6 fps")
	var first: AtlasTexture = sf.get_frame_texture("walk", 0) as AtlasTexture
	check(first != null and first.region.size.x == W and first.region.size.y == H,
			"walk atlas slices are %dx%d" % [W, H])
	player.queue_free()
	_finish()


func _finish() -> void:
	if failures.is_empty():
		print("WALK ANIM TEST PASS")
		get_tree().quit(0)
	else:
		print("WALK ANIM TEST FAIL: ", failures.size())
		get_tree().quit(1)
