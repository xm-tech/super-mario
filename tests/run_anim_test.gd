extends Node
## Runtime + sheet contract for the hero run cycle (assets/sprites/player_run.png).
## Run: Godot --headless --fixed-fps 60 --path . tests/run_anim_test.tscn
##
## Sheet (built by tools/build_hero_run_from_video.py, checked by tools/verify_run.py):
##   * 8 frames of 128x112 (= 1024x112), every frame differs, feet on the bottom row.
##   * head stability: the idle-head silhouette, template-matched in every frame exactly
##     like tools/verify_run.py does, must stay still - template centre travel <= 8px
##     sideways and <= 8px up/down, IoU >= 0.85 (feedback: the old sheet swung the head
##     14px sideways / 12px vertically and played at 30fps, which read as flicker).
## Player scene wiring (scripts/player/player.gd):
##   * a looping 12 fps "run" animation of eight 128x112 AtlasTexture slices next to
##     the unchanged 8-frame 14 fps 96x112 "walk" one; idle/jump/hurt still exist;
##   * holding run reaches RUN_SPEED and shows "run"; releasing run drops back to
##     "walk" at WALK_SPEED (RUN_ANIM_EXIT must sit above WALK_SPEED); the hysteresis
##     band keeps "run" down to RUN_ANIM_EXIT; a friction stop goes run -> walk -> idle;
##   * speed_scale tracks |vx|/RUN_SPEED (clamped 0.6..1.2) while running, |vx|/WALK_SPEED
##     (0.8..1.9) while walking, and is reset to 1.0 for idle, jump, hurt,
##     reset_for_spawn() and freeze_for_win();
##   * walk <-> run do not jump sideways even though the frame canvas grows 96 -> 128:
##     the torso centroid stays put relative to player.x (shift <= 3 px) and the boot
##     row stays on the floor (<= 1 px) for small and BIG (1.34) forms.

const PLAYER_SCENE := "res://scenes/entities/player.tscn"
const RUN_SHEET := "res://assets/sprites/player_run.png"
const WALK_SHEET := "res://assets/sprites/player_walk.png"
const IDLE_SHEET := "res://assets/sprites/player_idle.png"
const FLOOR_Y := 960.0
const FLOOR_CX := 0.0
const FLOOR_W := 16384.0
const SPAWN_X := 200.0
const RUN_FW := 128
const WALK_FW := 96
const FH := 112
const FRAMES := 8
const MAX_FEET_ERROR := 1.0
const MAX_TORSO_SHIFT := 3.0
const MAX_SPEED_SCALE_ERR := 0.02
# head stability (same metric as tools/verify_run.py)
const HEAD_SEARCH_Y := 24
const SCARF_ROW_PIXELS := 3
const MAX_HEAD_DX := 8.0
const MAX_HEAD_DY := 8
const MIN_HEAD_IOU := 0.85
# jacket (teal) classifier, same as tools/verify_run.py / walk_anim_test.gd
const JACKET_HUE0 := 160.0
const JACKET_HUE1 := 200.0
const JACKET_SAT := 0.75
const JACKET_VAL := 0.45

var checks := 0
var failures := 0
var run_meta: Array[Dictionary] = []
var walk_meta: Array[Dictionary] = []
var phase_mean := {}


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	_release_input()
	_test_sheet()
	_test_head_stability()
	await _test_scene_contract()
	var arena := _make_arena()
	var player := _spawn_player(arena)
	await _frames(20)
	await _test_cycles(player)
	await _test_transitions(player)
	await _test_resets(player)
	_release_input()
	player.queue_free()
	arena.queue_free()
	await get_tree().process_frame
	await get_tree().process_frame
	print("RUN_ANIM_TEST checks=%d failures=%d" % [checks, failures])
	get_tree().quit(0 if failures == 0 else 1)


# --- helpers -----------------------------------------------------------------

func _check(label: String, condition: bool, detail: String = "") -> void:
	checks += 1
	if condition:
		print("PASS %s %s" % [label, detail])
	else:
		failures += 1
		print("FAIL %s %s" % [label, detail])


func _release_input() -> void:
	Input.action_release("move_left")
	Input.action_release("move_right")
	Input.action_release("run")
	Input.action_release("jump")


func _frames(count: int) -> void:
	for _i in count:
		await get_tree().physics_frame


func int_range(values: Array[int]) -> int:
	var lo := values[0]
	var hi := values[0]
	for v in values:
		lo = mini(lo, v)
		hi = maxi(hi, v)
	return hi - lo


func float_range(values: Array[float]) -> float:
	var lo := values[0]
	var hi := values[0]
	for v in values:
		lo = minf(lo, v)
		hi = maxf(hi, v)
	return hi - lo


## Teal-jacket centroid x, opaque pixel count and lowest opaque row of one frame.
func _analyse_frame(img: Image) -> Dictionary:
	var total_x := 0.0
	var count := 0
	var bottom := -1
	for y in img.get_height():
		for x in img.get_width():
			var c := img.get_pixel(x, y)
			if c.a <= 0.5:
				continue
			bottom = maxi(bottom, y)
			var hue := c.h * 360.0
			if hue >= JACKET_HUE0 and hue <= JACKET_HUE1 and c.s >= JACKET_SAT and c.v >= JACKET_VAL:
				total_x += float(x)
				count += 1
	return {
		"torso_cx": total_x / float(count) if count > 0 else NAN,
		"torso_px": count,
		"bottom": bottom,
	}


func _meta_for(anim: String, frame: int) -> Dictionary:
	if anim == "run" and frame >= 0 and frame < run_meta.size():
		return run_meta[frame]
	if frame >= 0 and frame < walk_meta.size():
		return walk_meta[frame]
	return {"torso_cx": 0.0, "bottom": FH - 1}


## World-space alignment of the sprite currently drawn, relative to the player's
## feet origin. AnimatedSprite2D is centered, so pixel (px, py) maps to
## sprite.global_position + (px - fw/2 + offset.x, py - fh/2 + offset.y) * scale.
func _sample(player: Player) -> Dictionary:
	var sprite := player.sprite
	var anim := String(sprite.animation)
	var frame := sprite.frame
	var fw := RUN_FW if anim == "run" else WALK_FW
	var meta := _meta_for(anim, frame)
	var sc := sprite.scale
	var torso_world_x: float = sprite.global_position.x \
			+ (float(meta["torso_cx"]) - float(fw) * 0.5 + sprite.offset.x) * sc.x
	var feet_world_y: float = sprite.global_position.y \
			+ (float(meta["bottom"]) + 1.0 - float(FH) * 0.5 + sprite.offset.y) * sc.y
	return {
		"anim": anim,
		"frame": frame,
		"vx": player.velocity.x,
		"speed_scale": sprite.speed_scale,
		"torso_dx": torso_world_x - player.global_position.x,
		"feet_err": FLOOR_Y - feet_world_y,
	}


# --- sheet contract ----------------------------------------------------------

func _test_sheet() -> void:
	var sheet := Image.load_from_file(ProjectSettings.globalize_path(RUN_SHEET))
	_check("run_sheet_loads", sheet != null and not sheet.is_empty())
	if sheet == null or sheet.is_empty():
		return
	_check("run_sheet_is_1024x112", sheet.get_width() == RUN_FW * FRAMES and sheet.get_height() == FH,
			"%dx%d" % [sheet.get_width(), sheet.get_height()])
	var blobs: Array[PackedByteArray] = []
	for i in FRAMES:
		var img := sheet.get_region(Rect2i(i * RUN_FW, 0, RUN_FW, FH))
		blobs.append(img.get_data())
		var meta := _analyse_frame(img)
		run_meta.append(meta)
		_check("run_frame_%d_feet_on_bottom_row" % i, int(meta["bottom"]) == FH - 1,
				"bottom=%d" % int(meta["bottom"]))
		_check("run_frame_%d_has_torso" % i, int(meta["torso_px"]) >= 200,
				"px=%d" % int(meta["torso_px"]))
	for i in FRAMES:
		for j in range(i + 1, FRAMES):
			_check("run_frames_%d_%d_differ" % [i, j], blobs[i] != blobs[j])

	var walk := Image.load_from_file(ProjectSettings.globalize_path(WALK_SHEET))
	_check("walk_sheet_is_768x112", walk != null and walk.get_width() == WALK_FW * FRAMES and walk.get_height() == FH,
			"%dx%d" % [walk.get_width(), walk.get_height()] if walk != null else "missing")
	if walk == null or walk.is_empty():
		return
	for i in FRAMES:
		var wimg := walk.get_region(Rect2i(i * WALK_FW, 0, WALK_FW, FH))
		walk_meta.append(_analyse_frame(wimg))


# --- head stability (same metric as tools/verify_run.py) ---------------------

func _alpha_mask(img: Image) -> PackedByteArray:
	var w := img.get_width()
	var h := img.get_height()
	var m := PackedByteArray()
	m.resize(w * h)
	for y in h:
		for x in w:
			m[y * w + x] = 1 if img.get_pixel(x, y).a > 0.5 else 0
	return m


## Idle head silhouette: every opaque pixel above the first scarf row
## (a row with >= 3 green pixels), cropped to its columns.
func _idle_head_template() -> Dictionary:
	var img := Image.load_from_file(ProjectSettings.globalize_path(IDLE_SHEET))
	var w := img.get_width()
	var h := img.get_height()
	var alpha := _alpha_mask(img)
	var top := h
	for y in h:
		for x in w:
			if alpha[y * w + x] == 1:
				top = mini(top, y)
	var scarf_top := top + 25
	for y in range(top, h):
		var green := 0
		for x in w:
			if alpha[y * w + x] == 1:
				var c := img.get_pixel(x, y)
				var hue := c.h * 360.0
				if hue >= 100.0 and hue <= 160.0 and c.s >= 0.60:
					green += 1
		if green >= SCARF_ROW_PIXELS:
			scarf_top = y
			break
	var x0 := w
	var x1 := -1
	for y in range(top, scarf_top):
		for x in w:
			if alpha[y * w + x] == 1:
				x0 = mini(x0, x)
				x1 = maxi(x1, x)
	x1 += 1
	var tw := x1 - x0
	var th := scarf_top - top
	var tpl := PackedByteArray()
	tpl.resize(tw * th)
	var offsets := PackedInt32Array()  # opaque template pixels as ty * tw + tx
	for y in th:
		for x in tw:
			var v := alpha[(top + y) * w + (x0 + x)]
			tpl[y * tw + x] = v
			if v == 1:
				offsets.append(y * tw + x)
	return {"w": tw, "h": th, "mask": tpl, "offsets": offsets, "count": offsets.size()}


func _prefix2d(mask: PackedByteArray, w: int, h: int) -> PackedInt32Array:
	var pw := w + 1
	var pref := PackedInt32Array()
	pref.resize(pw * (h + 1))
	for y in h:
		var row := 0
		for x in w:
			row += mask[y * w + x]
			pref[(y + 1) * pw + (x + 1)] = pref[y * pw + (x + 1)] + row
	return pref


## Best placement of the idle head silhouette in a frame's alpha (top rows
## only), returning IoU and the template centre x / top y - identical to
## tools/verify_run.py head_match().
func _head_match(alpha: PackedByteArray, w: int, h: int, tpl: Dictionary) -> Dictionary:
	var tw: int = tpl["w"]
	var th: int = tpl["h"]
	var tpl_offsets: PackedInt32Array = tpl["offsets"]
	var tpl_count: int = tpl["count"]
	var pref := _prefix2d(alpha, w, h)
	var pw := w + 1
	var best := -1.0
	var best_x := 0
	var best_y := 0
	for y in range(0, mini(HEAD_SEARCH_Y, h - th) + 1):
		for x in range(0, w - tw + 1):
			var win := pref[(y + th) * pw + (x + tw)] - pref[y * pw + (x + tw)] \
					- pref[(y + th) * pw + x] + pref[y * pw + x]
			var inter := 0
			for off in tpl_offsets:
				var ty := off / tw
				var tx := off % tw
				if alpha[(y + ty) * w + (x + tx)] == 1:
					inter += 1
			var union := tpl_count + win - inter
			if union <= 0:
				continue
			var score := float(inter) / float(union)
			if score > best:
				best = score
				best_x = x
				best_y = y
	return {"iou": best, "cx": float(best_x) + float(tw) / 2.0, "y": best_y}


func _test_head_stability() -> void:
	var sheet := Image.load_from_file(ProjectSettings.globalize_path(RUN_SHEET))
	_check("head_sheet_loads", sheet != null and not sheet.is_empty())
	if sheet == null or sheet.is_empty():
		return
	var tpl := _idle_head_template()
	_check("idle_head_template_sized", int(tpl["w"]) == 28 and int(tpl["h"]) == 21,
			"%dx%d" % [int(tpl["w"]), int(tpl["h"])])
	var xs: Array[float] = []
	var ys: Array[int] = []
	var ious: Array[float] = []
	for i in FRAMES:
		var img := sheet.get_region(Rect2i(i * RUN_FW, 0, RUN_FW, FH))
		var m := _head_match(_alpha_mask(img), RUN_FW, FH, tpl)
		xs.append(m["cx"])
		ys.append(int(m["y"]))
		ious.append(m["iou"])
	var dx := float_range(xs)
	var dy := float(int_range(ys))
	var iou_min: float = ious.min()
	_check("head_visits_expected_band", ys.max() <= HEAD_SEARCH_Y, "ys=%s" % str(ys))
	_check("head_sideways_travel", dx <= MAX_HEAD_DX, "dx=%.2fpx <= %.1fpx  xs=%s" % [dx, MAX_HEAD_DX, str(xs)])
	_check("head_vertical_travel", dy <= MAX_HEAD_DY, "dy=%.0fpx <= %dpx  ys=%s" % [dy, MAX_HEAD_DY, str(ys)])
	_check("head_silhouette_matches_idle", iou_min >= MIN_HEAD_IOU,
			"iou_min=%.4f >= %.2f  ious=%s" % [iou_min, MIN_HEAD_IOU, str(ious)])
	print("DETAIL head xs=%s ys=%s iou=%s" % [str(xs), str(ys), str(ious)])


# --- scene wiring ------------------------------------------------------------

func _test_scene_contract() -> void:
	var player: Player = load(PLAYER_SCENE).instantiate()
	add_child(player)
	await get_tree().process_frame
	var sf: SpriteFrames = player.sprite.sprite_frames
	_check("sprite_frames_present", sf != null)
	if sf == null:
		player.queue_free()
		return
	_check("run_animation_exists", sf.has_animation("run"))
	_check("walk_animation_exists", sf.has_animation("walk"))
	for single in ["idle", "jump", "hurt"]:
		_check("%s_animation_exists" % single, sf.has_animation(single))
	if sf.has_animation("run"):
		_check("run_frame_count_is_8", sf.get_frame_count("run") == FRAMES,
				"%d" % sf.get_frame_count("run"))
		_check("run_fps_is_12", is_equal_approx(sf.get_animation_speed("run"), 12.0)
				and is_equal_approx(sf.get_animation_speed("run"), Player.RUN_ANIM_FPS),
				"%.2f" % sf.get_animation_speed("run"))
		_check("run_loops", sf.get_animation_loop("run"))
		var run_tex := load(RUN_SHEET) as Texture2D
		var slices_ok := true
		var regions_ok := true
		for i in FRAMES:
			var at := sf.get_frame_texture("run", i) as AtlasTexture
			if at == null or at.region.size != Vector2(RUN_FW, FH):
				slices_ok = false
				continue
			if at.atlas == null or at.atlas.resource_path != RUN_SHEET \
					or at.region.position != Vector2(i * RUN_FW, 0.0) or at.atlas != run_tex:
				regions_ok = false
		_check("run_slices_are_128x112", slices_ok)
		_check("run_atlas_covers_sheet", regions_ok)
	if sf.has_animation("walk"):
		_check("walk_frame_count_unchanged", sf.get_frame_count("walk") == Player.WALK_FRAMES,
				"%d" % sf.get_frame_count("walk"))
		_check("walk_fps_unchanged", is_equal_approx(sf.get_animation_speed("walk"), Player.WALK_ANIM_FPS),
				"%.2f" % sf.get_animation_speed("walk"))
		_check("walk_loops", sf.get_animation_loop("walk"))
		var wt := sf.get_frame_texture("walk", 0) as AtlasTexture
		_check("walk_slices_unchanged_96x112", wt != null and wt.region.size == Vector2(WALK_FW, FH))
	_check("run_exit_threshold_above_walk_speed",
			Player.RUN_ANIM_EXIT > Player.WALK_SPEED and Player.RUN_ANIM_EXIT < Player.RUN_ANIM_ENTER,
			"walk=%.0f exit=%.0f enter=%.0f" % [Player.WALK_SPEED, Player.RUN_ANIM_EXIT, Player.RUN_ANIM_ENTER])
	player.queue_free()
	await get_tree().process_frame


# --- arena -------------------------------------------------------------------

func _make_arena() -> Node2D:
	var arena := Node2D.new()
	arena.name = "RunAnimArena"
	add_child(arena)
	var floor_body := StaticBody2D.new()
	floor_body.name = "Floor"
	floor_body.collision_layer = 1
	floor_body.collision_mask = 0
	var shape := RectangleShape2D.new()
	shape.size = Vector2(FLOOR_W, 64.0)
	var col := CollisionShape2D.new()
	col.name = "CollisionShape2D"
	col.shape = shape
	col.position = Vector2(FLOOR_CX, FLOOR_Y + 32.0)
	floor_body.add_child(col)
	arena.add_child(floor_body)
	return arena


func _spawn_player(arena: Node2D) -> Player:
	var player := (load(PLAYER_SCENE) as PackedScene).instantiate() as Player
	arena.add_child(player)
	player.reset_for_spawn()
	player.global_position = Vector2(SPAWN_X, FLOOR_Y - 1.0)
	player.velocity = Vector2.ZERO
	return player


func _rewind(player: Player) -> void:
	_release_input()
	player.velocity = Vector2.ZERO
	player.global_position = Vector2(SPAWN_X, FLOOR_Y - 1.0)


## Holds move_right (+run) until at full speed, samples `sample_frames` physics
## frames, then lets go and waits for the player to stop.
func _run_phase(player: Player, run_mode: bool, wait_frames: int, sample_frames: int) -> Array:
	Input.action_press("move_right")
	if run_mode:
		Input.action_press("run")
	else:
		Input.action_release("run")
	for _i in wait_frames:
		await get_tree().physics_frame
	var out := []
	for _i in sample_frames:
		await get_tree().physics_frame
		out.append(_sample(player))
	Input.action_release("move_right")
	Input.action_release("run")
	for _i in 90:
		await get_tree().physics_frame
	return out


func _check_cycle(label: String, samples: Array, expected_anim: String, expected_vx: float) -> void:
	var frames_seen := {}
	var bad_anim := 0
	var bad_speed_scale := 0
	var bad_vx := 0
	var vx_lo := INF
	var vx_hi := -INF
	var worst_feet := 0.0
	var dx_lo := INF
	var dx_hi := -INF
	var dx_sum := 0.0
	for s in samples:
		if s["anim"] != expected_anim:
			bad_anim += 1
		frames_seen[int(s["frame"])] = true
		worst_feet = maxf(worst_feet, absf(float(s["feet_err"])))
		dx_lo = minf(dx_lo, float(s["torso_dx"]))
		dx_hi = maxf(dx_hi, float(s["torso_dx"]))
		dx_sum += float(s["torso_dx"])
		vx_lo = minf(vx_lo, float(s["vx"]))
		vx_hi = maxf(vx_hi, float(s["vx"]))
		if absf(float(s["vx"]) - expected_vx) > 1.0:
			bad_vx += 1
		var want := 1.0
		if expected_anim == "run":
			want = clampf(absf(float(s["vx"])) / Player.RUN_SPEED, 0.6, 1.2)
		elif expected_anim == "walk":
			want = clampf(absf(float(s["vx"])) / Player.WALK_SPEED, 0.8, 1.9)
		if absf(float(s["speed_scale"]) - want) > MAX_SPEED_SCALE_ERR:
			bad_speed_scale += 1
	var mean_dx := dx_sum / float(samples.size()) if samples.size() > 0 else NAN
	phase_mean[label] = mean_dx
	_check("%s_all_samples_are_%s" % [label, expected_anim], bad_anim == 0, "bad=%d" % bad_anim)
	_check("%s_visits_all_8_frames" % label, frames_seen.size() == FRAMES, "seen=%d" % frames_seen.size())
	_check("%s_vx_is_speed" % label, bad_vx == 0,
			"vx=[%.1f..%.1f] want=%.0f" % [vx_lo, vx_hi, expected_vx])
	_check("%s_speed_scale_tracks_vx" % label, bad_speed_scale == 0, "bad=%d" % bad_speed_scale)
	_check("%s_feet_stay_on_floor" % label, worst_feet <= MAX_FEET_ERROR, "worst=%.2fpx" % worst_feet)
	print("DETAIL %s samples=%d torso_dx=[%.2f..%.2f] mean=%.2f feet_err<=%.2f speed_scale=%.2f" % [
		label, samples.size(), dx_lo, dx_hi, mean_dx, worst_feet, float(samples[0]["speed_scale"])])


func _check_alignment(label: String, walk_label: String, run_label: String) -> void:
	var walk_mean: float = phase_mean[walk_label]
	var run_mean: float = phase_mean[run_label]
	var shift := absf(run_mean - walk_mean)
	_check("%s_walk_run_torso_shift" % label, shift <= MAX_TORSO_SHIFT,
			"walk=%.2fpx run=%.2fpx shift=%.2fpx limit=%.1fpx" % [walk_mean, run_mean, shift, MAX_TORSO_SHIFT])


func _test_cycles(player: Player) -> void:
	print("--- small form ---")
	_rewind(player)
	await _frames(20)
	var small_walk := await _run_phase(player, false, 80, 40)
	_check_cycle("small_walk", small_walk, "walk", Player.WALK_SPEED)
	_rewind(player)
	await _frames(20)
	var small_run := await _run_phase(player, true, 80, 40)
	_check_cycle("small_run", small_run, "run", Player.RUN_SPEED)
	_check("small_run_speed_scale_is_one", absf(float(small_run[0]["speed_scale"]) - 1.0) <= MAX_SPEED_SCALE_ERR,
			"%.3f" % float(small_run[0]["speed_scale"]))
	_check_alignment("small", "small_walk", "small_run")

	print("--- big form ---")
	_rewind(player)
	player.velocity = Vector2.ZERO
	player.grow()
	await _frames(20)
	_check("big_is_big", player.is_big)
	_check("big_sprite_scale_is_1_34", is_equal_approx(player.sprite.scale.x, Player.BIG_SCALE)
			and is_equal_approx(player.sprite.scale.y, Player.BIG_SCALE), "scale=%s" % str(player.sprite.scale))
	_rewind(player)
	await _frames(20)
	var big_walk := await _run_phase(player, false, 80, 40)
	_check_cycle("big_walk", big_walk, "walk", Player.WALK_SPEED)
	_rewind(player)
	await _frames(20)
	var big_run := await _run_phase(player, true, 80, 40)
	_check_cycle("big_run", big_run, "run", Player.RUN_SPEED)
	_check_alignment("big", "big_walk", "big_run")

	# back to small form for the transition / reset checks
	_rewind(player)
	player.reset_for_spawn()
	await _frames(20)


# --- walk/run switching, speed_scale ----------------------------------------

func _test_transitions(player: Player) -> void:
	print("--- walk -> run -> walk ---")
	_rewind(player)
	await _frames(20)
	Input.action_press("move_right")
	await _frames(40)
	var walk_s := _sample(player)
	_check("steady_walk_is_walk", walk_s["anim"] == "walk" and absf(float(walk_s["vx"]) - Player.WALK_SPEED) < 1.0,
			"anim=%s vx=%.1f speed_scale=%.2f" % [walk_s["anim"], float(walk_s["vx"]), float(walk_s["speed_scale"])])

	# pressing run: "run" must not appear while |vx| <= RUN_ANIM_ENTER.
	Input.action_press("run")
	var enter := []
	for _i in 12:
		await get_tree().physics_frame
		enter.append(_sample(player))
	var first_run_vx := NAN
	var early_run := 0
	for s in enter:
		if s["anim"] == "run":
			if is_nan(first_run_vx):
				first_run_vx = float(s["vx"])
			if float(s["vx"]) <= Player.RUN_ANIM_ENTER:
				early_run += 1
	_check("enter_run_at_speed", not is_nan(first_run_vx), "first_run_vx=%.1f" % first_run_vx)
	_check("enter_run_only_above_380", early_run == 0 and first_run_vx > Player.RUN_ANIM_ENTER,
			"first_run_vx=%.1f early=%d" % [first_run_vx, early_run])
	await _frames(30)
	var run_s := _sample(player)
	_check("steady_run_is_run", run_s["anim"] == "run" and absf(float(run_s["vx"]) - Player.RUN_SPEED) < 1.0,
			"anim=%s vx=%.1f speed_scale=%.2f" % [run_s["anim"], float(run_s["vx"]), float(run_s["speed_scale"])])
	_check("steady_run_speed_scale_is_one", absf(float(run_s["speed_scale"]) - 1.0) <= MAX_SPEED_SCALE_ERR,
			"%.3f" % float(run_s["speed_scale"]))

	# releasing run while still holding right: must settle back on "walk" at WALK_SPEED.
	Input.action_release("run")
	await _frames(30)
	var drop_s := _sample(player)
	_check("release_run_returns_to_walk", drop_s["anim"] == "walk" and absf(float(drop_s["vx"]) - Player.WALK_SPEED) < 1.0,
			"anim=%s vx=%.1f speed_scale=%.2f" % [drop_s["anim"], float(drop_s["vx"]), float(drop_s["speed_scale"])])
	_check("release_run_walk_speed_scale_is_one", absf(float(drop_s["speed_scale"]) - 1.0) <= MAX_SPEED_SCALE_ERR,
			"%.3f" % float(drop_s["speed_scale"]))

	print("--- hysteresis on a friction stop ---")
	_rewind(player)
	await _frames(20)
	Input.action_press("move_right")
	Input.action_press("run")
	await _frames(40)
	# let go of everything from full run: friction steps 520 -> 467 -> 413 -> 360 -> 307 ...
	Input.action_release("move_right")
	Input.action_release("run")
	var stop := []
	for _i in 14:
		await get_tree().physics_frame
		stop.append(_sample(player))
	var band_seen := 0
	var band_bad := 0
	var below_exit_seen := false
	var below_exit_bad := 0
	for s in stop:
		var vx := float(s["vx"])
		if vx > Player.RUN_ANIM_EXIT and vx <= Player.RUN_ANIM_ENTER:
			band_seen += 1
			if s["anim"] != "run":
				band_bad += 1
		if vx <= Player.RUN_ANIM_EXIT:
			below_exit_seen = true
			if s["anim"] == "run":
				below_exit_bad += 1
	_check("hysteresis_band_sampled", band_seen > 0, "samples=%d" % band_seen)
	_check("hysteresis_holds_run_in_band", band_seen > 0 and band_bad == 0, "bad=%d" % band_bad)
	_check("hysteresis_drops_to_walk_below_exit", below_exit_seen and below_exit_bad == 0,
			"bad=%d" % below_exit_bad)
	var seq := []
	for s in stop:
		seq.append("%s@%.0f" % [s["anim"], float(s["vx"])])
	print("DETAIL friction_stop ", " ".join(seq))
	await _frames(30)
	var idle_s := _sample(player)
	_check("stop_settles_to_idle", idle_s["anim"] == "idle" and absf(float(idle_s["vx"])) < 1.0,
			"anim=%s vx=%.1f" % [idle_s["anim"], float(idle_s["vx"])])
	_check("idle_speed_scale_is_one", absf(float(idle_s["speed_scale"]) - 1.0) <= MAX_SPEED_SCALE_ERR,
			"%.3f" % float(idle_s["speed_scale"]))

	print("--- jump resets speed_scale ---")
	_rewind(player)
	await _frames(20)
	Input.action_press("move_right")
	Input.action_press("run")
	await _frames(40)
	_check("running_before_jump", player.sprite.animation == &"run" and absf(player.sprite.speed_scale - 1.0) <= MAX_SPEED_SCALE_ERR,
			"anim=%s speed_scale=%.2f" % [String(player.sprite.animation), player.sprite.speed_scale])
	Input.action_press("jump")
	var air_ok := false
	var air_seen := false
	for _i in 24:
		await get_tree().physics_frame
		if not player.is_on_floor():
			air_seen = true
			air_ok = player.sprite.animation == &"jump" and absf(player.sprite.speed_scale - 1.0) <= 0.0001
			break
	_check("jump_plays_and_resets_speed_scale", air_seen and air_ok,
			"anim=%s speed_scale=%.2f" % [String(player.sprite.animation), player.sprite.speed_scale])
	Input.action_release("jump")
	Input.action_release("move_right")
	Input.action_release("run")
	await _frames(120)


# --- reset paths -------------------------------------------------------------

func _test_resets(player: Player) -> void:
	print("--- speed_scale resets ---")
	_rewind(player)
	await _frames(20)

	# HURT
	player.state = Player.State.HURT
	player.set("_hurt_timer", 0.25)
	player.velocity.x = 500.0
	player.sprite.speed_scale = 1.5
	await _frames(2)
	_check("hurt_plays_and_resets_speed_scale",
			player.sprite.animation == &"hurt" and absf(player.sprite.speed_scale - 1.0) <= 0.0001,
			"anim=%s speed_scale=%.2f" % [String(player.sprite.animation), player.sprite.speed_scale])
	await _frames(30)

	# reset_for_spawn()
	player.sprite.speed_scale = 1.5
	player.reset_for_spawn()
	_check("reset_for_spawn_resets_speed_scale",
			player.sprite.animation == &"idle" and absf(player.sprite.speed_scale - 1.0) <= 0.0001,
			"anim=%s speed_scale=%.2f" % [String(player.sprite.animation), player.sprite.speed_scale])

	# freeze_for_win()
	player.sprite.speed_scale = 1.5
	player.freeze_for_win()
	await _frames(2)
	_check("freeze_for_win_resets_speed_scale",
			player.sprite.animation == &"idle" and absf(player.sprite.speed_scale - 1.0) <= 0.0001,
			"anim=%s speed_scale=%.2f" % [String(player.sprite.animation), player.sprite.speed_scale])
	player.reset_for_spawn()
	await _frames(2)
