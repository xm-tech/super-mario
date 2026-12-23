extends Node
## Replays the jumps both levels lean on inside the real engine.
##
## tools/analyze_level.py answers "can this level be finished" with its own model
## of the player physics, and that model is deliberately generous: it may start a
## jump from a spot where the body is not actually standing on anything. This
## test answers the same question with the real thing - it boots the real level
## scene, drives the real player scene through the real input actions - and it
## reports which technique each jump really needs.
##
## Every challenge lists its plans from the easiest technique to the hardest
## (walk -> walk-edge -> walk+coyote -> run -> run-edge -> run+coyote). The first
## plan that gets the player across is the minimum technique of that jump, and it
## has to stay at or below the ceiling the level promises.
##
## Run: godot --headless --fixed-fps 60 --path . tests/level_jump_test.tscn

const TILE := 64.0
const GROUND_Y := 960.0
const FALL_Y := GROUND_Y + 400.0
const MAX_FRAMES := 420

## easiest first; a level promises that no jump needs more than its ceiling
const TIER_ORDER := ["walk", "walk-edge", "walk+coyote", "run", "run-edge", "run+coyote"]

var checks := 0
var failures := 0
var level: Node2D
var player: Player
var _loaded_index := 0


func _ready() -> void:
	for challenge in _challenges():
		var index := int(challenge["level"])
		if _loaded_index != index:
			await _load_level(index)
		if not is_inside_tree():
			break
		await _solve(challenge)
	print("LEVEL_JUMP checks=%d failures=%d" % [checks, failures])
	if is_inside_tree():
		get_tree().quit(1 if failures > 0 else 0)


# --- level -------------------------------------------------------------------

func _load_level(index: int) -> void:
	if level != null:
		level.queue_free()
		level = null
		player = null
		await get_tree().physics_frame
		await get_tree().physics_frame
	GameState.level_index = index
	GameState.checkpoint_active = false
	GameState.checkpoint_x = -1.0
	level = load(GameState.level_scene_path(index)).instantiate()
	add_child(level)
	await get_tree().physics_frame
	await get_tree().physics_frame
	# this test only measures jumps: no level timer, no death handling, no enemy
	# walking into the player in the middle of an attempt, and no flagpole -
	# touching it would finish the level and swap the whole scene out from under
	# the test
	level.set_process(false)
	for group in ["enemies", "goal"]:
		for node in get_tree().get_nodes_in_group(group):
			node.queue_free()
	await _settle()
	player = level.get("player")
	_loaded_index = index
	if player == null:
		push_error("level %d did not spawn a player" % index)


func _place(pos: Vector2) -> void:
	_release_all()
	player.global_position = pos
	player.velocity = Vector2.ZERO
	player.call("reset_for_spawn")
	await _settle()


func _settle() -> void:
	for i in 20:
		await get_tree().physics_frame


func _release_all() -> void:
	for action in ["move_left", "move_right", "jump", "run"]:
		Input.action_release(action)


func _cleanup_entities() -> void:
	# bumping a mushroom block spawns a mushroom; a power-up would change the
	# player size under the next measurement
	for child in level.get_node("Entities").get_children():
		if child.has_method("emerge"):
			child.queue_free()
	if player != null and player.is_big:
		player.is_big = false
		player.call("_resize_for_form")


# --- one attempt -------------------------------------------------------------

func _attempt(challenge: Dictionary, plan: Dictionary) -> Dictionary:
	var res := {"ok": false, "reason": "timeout", "pos": Vector2.ZERO}
	await _place(challenge["start"])
	Input.action_press("move_right")
	if plan.get("run", false):
		Input.action_press("run")
	var takeoffs: Array = plan["takeoffs"]
	var holds: Array = plan.get("holds", [])
	var air := bool(plan.get("air", false))
	var auto_climb := bool(plan.get("auto_climb", false))
	var index := 0
	var jump_held := false
	var hold_frames := 0
	var current_hold := 0
	for frame in MAX_FRAMES:
		if not is_inside_tree():
			res["reason"] = "the test scene was freed"
			break
		await get_tree().physics_frame
		var pos := player.global_position
		if player.state == Player.State.DEAD:
			res["reason"] = "player died"
			break
		if pos.y > FALL_Y:
			res["reason"] = "fell into a pit"
			break
		if jump_held:
			hold_frames += 1
			if (current_hold > 0 and hold_frames >= current_hold) or player.velocity.y > 0.0:
				Input.action_release("jump")
				jump_held = false
		if player.is_on_floor() and _matches(challenge, pos):
			res["ok"] = true
			res["pos"] = pos
			break
		if not jump_held:
			if index < takeoffs.size() and (player.is_on_floor() or air) and pos.x >= float(takeoffs[index]):
				Input.action_press("jump")
				jump_held = true
				hold_frames = 0
				current_hold = int(holds[index]) if index < holds.size() else 0
				index += 1
			elif auto_climb and player.is_on_floor() and player.is_on_wall():
				Input.action_press("jump")
				jump_held = true
				hold_frames = 0
				current_hold = 0
	res["pos"] = player.global_position
	_release_all()
	await _cleanup_entities()
	return res


func _matches(challenge: Dictionary, pos: Vector2) -> bool:
	if challenge.has("land_y") and absf(pos.y - float(challenge["land_y"])) > 8.0:
		return false
	if challenge.has("land_y_max") and pos.y > float(challenge["land_y_max"]):
		return false
	if challenge.has("land_x_min") and pos.x < float(challenge["land_x_min"]):
		return false
	if challenge.has("land_x_max") and pos.x > float(challenge["land_x_max"]):
		return false
	return true


# --- one challenge -----------------------------------------------------------

func _solve(challenge: Dictionary) -> void:
	checks += 1
	var label := String(challenge["name"])
	var ceiling := String(challenge.get("ceiling", "walk"))
	var last := {"reason": "no plan", "pos": Vector2.ZERO}
	var best := {}
	var best_plan := {}
	for plan in challenge["plans"]:
		if not is_inside_tree():
			failures += 1
			print("FAIL %s: the test scene was freed before this jump ran" % label)
			return
		last = await _attempt(challenge, plan)
		if last["ok"]:
			best = last
			best_plan = plan
			break
	if best.is_empty():
		failures += 1
		print("FAIL %s: no plan got across (%s, ended at %.0f,%.0f)" % [
			label, last["reason"], last["pos"].x, last["pos"].y])
		return
	var tier := TIER_ORDER.find(String(best_plan["label"]))
	var limit := TIER_ORDER.find(ceiling)
	var pos: Vector2 = best["pos"]
	if tier <= limit:
		print("PASS %s: %s is enough (take-off %s, landed %.0f,%.0f)" % [
			label, best_plan["label"], str(best_plan["takeoffs"]), pos.x, pos.y])
	else:
		failures += 1
		print("FAIL %s: needs %s but the level promises at most %s (landed %.0f,%.0f)" % [
			label, best_plan["label"], ceiling, pos.x, pos.y])


# --- the jumps the design leans on -------------------------------------------

func _plan(label: String, takeoffs: Array, run: bool = false, air: bool = false, holds: Array = [], auto_climb: bool = false) -> Dictionary:
	return {
		"label": label,
		"takeoffs": takeoffs,
		"holds": holds,
		"run": run,
		"air": air,
		"auto_climb": auto_climb,
	}


func _challenges() -> Array:
	return [
		# ---- 1-1: a teaching level, so every jump has to work with a plain walk
		{
			"name": "1-1 第一个坑（2 格）",
			"level": 1,
			"start": Vector2(1536.0, 959.0),
			"plans": [
				_plan("walk", [1888.0]),
				_plan("walk-edge", [1932.0]),
			],
			"land_y": 960.0, "land_x_min": 2032.0,
			"ceiling": "walk",
		},
		{
			"name": "1-1 坑（3 格）",
			"level": 1,
			"start": Vector2(3968.0, 959.0),
			"plans": [
				_plan("walk", [4448.0]),
				_plan("walk-edge", [4492.0]),
			],
			"land_y": 960.0, "land_x_min": 4656.0,
			"ceiling": "walk",
		},
		{
			"name": "1-1 3 格水管（顶上去再下来）",
			"level": 1,
			"start": Vector2(3008.0, 959.0),
			"plans": [
				_plan("walk", [], false, false, [], true),
			],
			"land_y": 960.0, "land_x_min": 3340.0,
			"ceiling": "walk",
		},
		{
			"name": "1-1 石台顶 → 3 格坑",
			"level": 1,
			"start": Vector2(7680.0, 767.0),
			"plans": [
				_plan("walk", [7720.0]),
				_plan("walk-edge", [7756.0]),
			],
			"land_y": 960.0, "land_x_min": 7984.0,
			"ceiling": "walk",
		},
		{
			"name": "1-1 第二个 3 格坑",
			"level": 1,
			"start": Vector2(9088.0, 959.0),
			"plans": [
				_plan("walk", [9184.0]),
				_plan("walk-edge", [9228.0]),
			],
			"land_y": 960.0, "land_x_min": 9392.0,
			"ceiling": "walk",
		},
		{
			"name": "1-1 终点 5 级阶梯",
			"level": 1,
			"start": Vector2(10752.0, 959.0),
			"plans": [
				_plan("walk", [], false, false, [], true),
			],
			# the player cannot land on a 64 px wide top step with a full jump, so
			# "climbed it" means it got over the top step and came down behind it
			"land_y_max": 968.0, "land_x_min": 11340.0,
			"ceiling": "walk",
		},
		# ---- 1-1 annex (Phase 3): the new elements keep the walk ceiling
		{
			"name": "1-1 弹簧 → 秘密高台（5 格高）",
			"level": 1,
			"start": Vector2(12300.0, 959.0),
			"plans": [
				_plan("walk", [12400.0]),
			],
			"land_y": 640.0, "land_x_min": 12800.0, "land_x_max": 13440.0,
			"ceiling": "walk",
		},
		{
			"name": "1-1 移动平台宽坑（4 格，浅坑兜底）",
			"level": 1,
			"start": Vector2(14016.0, 959.0),
			"plans": [
				_plan("walk", [], false, false, [], true),
			],
			"land_y": 960.0, "land_x_min": 14400.0,
			"ceiling": "walk",
		},
		{
			"name": "1-1 移动平台浅坑兜底（坑内爬出）",
			"level": 1,
			"start": Vector2(14200.0, 1151.0),
			"plans": [
				_plan("walk", [], false, false, [], true),
			],
			"land_y": 960.0, "land_x_min": 14400.0,
			"ceiling": "walk",
		},
		{
			"name": "1-1 弹簧 → 尖刺高路（3 格高）",
			"level": 1,
			"start": Vector2(15060.0, 959.0),
			"plans": [
				_plan("walk", [15160.0]),
			],
			"land_y": 704.0, "land_x_min": 15552.0, "land_x_max": 16256.0,
			"ceiling": "walk",
		},
		{
			"name": "1-1 尖刺高路：连跳两枚尖刺落到尽头",
			"level": 1,
			"start": Vector2(15648.0, 703.0),
			"plans": [
				_plan("walk", [15690.0, 15980.0]),
			],
			"land_y": 704.0, "land_x_min": 16192.0, "land_x_max": 16256.0,
			"ceiling": "walk",
		},
		# ---- 1-2: the harder level, but nothing may need edge timing
		{
			"name": "1-2 第一个 4 格坑",
			"level": 2,
			"start": Vector2(768.0, 959.0),
			"plans": [
				_plan("walk", [1376.0]),
				_plan("walk-edge", [1420.0]),
				_plan("walk+coyote", [1430.0], false, true),
				_plan("run", [1376.0], true),
				_plan("run-edge", [1420.0], true),
			],
			"land_y": 960.0, "land_x_min": 1648.0,
			"ceiling": "run",
		},
		{
			"name": "1-2 砖桥（3 格高）",
			"level": 2,
			"start": Vector2(2048.0, 959.0),
			"plans": [
				_plan("walk", [2140.0]),
				_plan("walk", [2128.0]),
				_plan("run", [2140.0], true),
			],
			"land_y": 768.0, "land_x_min": 2260.0, "land_x_max": 2624.0,
			"ceiling": "run",
		},
		{
			"name": "1-2 阶梯峡谷（石台顶 → 3 格坑 → 对面石台）",
			"level": 2,
			"start": Vector2(3104.0, 767.0),
			"plans": [
				_plan("walk", [3120.0]),
				_plan("run", [3120.0], true),
				_plan("run-edge", [3150.0], true),
			],
			"land_y_max": 968.0, "land_x_min": 3380.0,
			"ceiling": "run",
		},
		{
			"name": "1-2 水面平台链（5 格坑）",
			"level": 2,
			"start": Vector2(4032.0, 959.0),
			"plans": [
				_plan("walk", [4128.0, 4336.0, 4530.0], false, false, [0, 5, 5]),
				_plan("walk", [4116.0, 4336.0, 4530.0], false, false, [0, 5, 5]),
			],
			"land_y": 960.0, "land_x_min": 4760.0,
			"ceiling": "run",
		},
		{
			"name": "1-2 高塔 → 对面石台",
			"level": 2,
			"start": Vector2(7072.0, 639.0),
			"plans": [
				_plan("walk", [7072.0]),
				_plan("run", [7072.0], true),
				_plan("run-edge", [7104.0], true),
				_plan("run+coyote", [7130.0], true, true),
			],
			"land_y_max": 968.0, "land_x_min": 7404.0,
			"ceiling": "run",
		},
		{
			"name": "1-2 第二个 4 格坑",
			"level": 2,
			"start": Vector2(9216.0, 959.0),
			"plans": [
				_plan("walk", [9568.0]),
				_plan("walk-edge", [9612.0]),
				_plan("run", [9568.0], true),
				_plan("run-edge", [9612.0], true),
			],
			"land_y": 960.0, "land_x_min": 9840.0,
			"ceiling": "run",
		},
		{
			"name": "1-2 终点 4 格坑",
			"level": 2,
			"start": Vector2(11040.0, 959.0),
			"plans": [
				_plan("walk", [11232.0]),
				_plan("walk-edge", [11276.0]),
				_plan("run", [11232.0], true),
				_plan("run-edge", [11276.0], true),
			],
			"land_y": 960.0, "land_x_min": 11504.0,
			"ceiling": "run",
		},
		# ---- 1-2 annex (Phase 3)
		{
			"name": "1-2 弹簧 → 助跑高台（5 格高）",
			"level": 2,
			"start": Vector2(12340.0, 959.0),
			"plans": [
				_plan("walk", [12470.0]),
			],
			"land_y": 640.0, "land_x_min": 12864.0, "land_x_max": 13440.0,
			"ceiling": "run",
		},
		{
			"name": "1-2 5 格坑助跑跳（216-220）",
			"level": 2,
			"start": Vector2(13460.0, 959.0),
			"plans": [
				_plan("walk", [13804.0]),
				_plan("walk-edge", [13828.0]),
				_plan("walk+coyote", [13866.0], false, true),
				_plan("run", [13804.0], true),
				_plan("run-edge", [13828.0], true),
			],
			"land_y": 960.0, "land_x_min": 14144.0,
			"ceiling": "run",
		},
		{
			"name": "1-2 弹簧 → 安全高台（7 格高，1UP 秘区）",
			"level": 2,
			"start": Vector2(15020.0, 959.0),
			"plans": [
				_plan("walk", [15170.0]),
			],
			"land_y": 512.0, "land_x_min": 15552.0, "land_x_max": 16192.0,
			"ceiling": "run",
		},
		{
			"name": "1-2 地面尖刺连跳（245、249，落到 251）",
			"level": 2,
			"start": Vector2(15520.0, 959.0),
			"plans": [
				_plan("walk", [15580.0, 15860.0]),
			],
			"land_y": 960.0, "land_x_min": 16060.0, "land_x_max": 16140.0,
			"ceiling": "run",
		},
		{
			"name": "1-2 新终点 4 格坑（262-265）",
			"level": 2,
			"start": Vector2(16520.0, 959.0),
			"plans": [
				_plan("walk", [16736.0]),
				_plan("walk-edge", [16776.0]),
			],
			"land_y": 960.0, "land_x_min": 17024.0,
			"ceiling": "run",
		},
		# ---- 1-3 (Phase 3): the comprehensive level, ceiling run-jump
		{
			"name": "1-3 弹簧 → 秘密高台（5 格高，含 1UP 秘区）",
			"level": 3,
			"start": Vector2(2380.0, 959.0),
			"plans": [
				_plan("walk", [2422.0]),
			],
			"land_y": 640.0, "land_x_min": 2816.0, "land_x_max": 3328.0,
			"ceiling": "run",
		},
		{
			"name": "1-3 第一个 3 格坑（63-65）",
			"level": 3,
			"start": Vector2(3840.0, 959.0),
			"plans": [
				_plan("walk", [4000.0]),
				_plan("walk-edge", [4032.0]),
			],
			"land_y": 960.0, "land_x_min": 4224.0,
			"ceiling": "run",
		},
		{
			"name": "1-3 4 格坑（72-75，跳跃敌人岛后）",
			"level": 3,
			"start": Vector2(4352.0, 959.0),
			"plans": [
				_plan("walk", [4588.0]),
				_plan("walk-edge", [4608.0]),
				_plan("run", [4588.0], true),
			],
			"land_y": 960.0, "land_x_min": 4864.0,
			"ceiling": "run",
		},
		{
			"name": "1-3 移动平台浅坑（82-85，浅坑兜底）",
			"level": 3,
			"start": Vector2(5120.0, 959.0),
			"plans": [
				_plan("walk", [], false, false, [], true),
			],
			"land_y": 960.0, "land_x_min": 5504.0,
			"ceiling": "run",
		},
		{
			"name": "1-3 5 格坑（96-100，助跑跳）",
			"level": 3,
			"start": Vector2(5952.0, 959.0),
			"plans": [
				_plan("walk", [6140.0]),
				_plan("run", [6140.0], true),
			],
			"land_y": 960.0, "land_x_min": 6464.0,
			"ceiling": "run",
		},
		{
			"name": "1-3 最终考核 6 格坑（200-205）",
			"level": 3,
			"start": Vector2(12300.0, 959.0),
			"plans": [
				_plan("walk", [12780.0]),
				_plan("walk-edge", [12790.0]),
				_plan("run", [12786.0], true),
			],
			"land_y": 960.0, "land_x_min": 13184.0,
			"ceiling": "run",
		},
		{
			"name": "1-3 弹簧 → 安全高台（7 格高，跨尖刺）",
			"level": 3,
			"start": Vector2(13190.0, 959.0),
			"plans": [
				_plan("walk", [13238.0]),
			],
			"land_y": 512.0, "land_x_min": 13696.0, "land_x_max": 14464.0,
			"ceiling": "run",
		},
		{
			"name": "1-3 地面三连尖刺（217、221、225，落到 228）",
			"level": 3,
			"start": Vector2(13560.0, 959.0),
			"plans": [
				_plan("walk", [13788.0, 14068.0, 14348.0]),
			],
			"land_y": 960.0, "land_x_min": 14464.0,
			"ceiling": "run",
		},
		{
			"name": "1-3 弹簧 + 移动平台组合：弹簧 → 高台（241-247）",
			"level": 3,
			"start": Vector2(14900.0, 959.0),
			"plans": [
				_plan("walk", [15030.0]),
			],
			"land_y": 640.0, "land_x_min": 15424.0, "land_x_max": 15872.0,
			"ceiling": "run",
		},
	]
