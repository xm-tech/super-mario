extends Node
## Regression: every power-up mushroom must emerge from its block, walk away a
## real distance, land on solid ground and never fall into a pit.

const TRACK_FRAMES := 288  # 4.8 s at 60 Hz (emerge + drop + walk along the ground)
const MIN_TRAVEL := 160.0
const MIN_DROP := 64.0

var failures := 0


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	call_deferred("_run")


func _check(label: String, condition: bool, detail: String = "") -> void:
	if condition:
		print("PASS %s %s" % [label, detail])
	else:
		failures += 1
		print("FAIL %s %s" % [label, detail])


func _physics_wait(frames: int) -> void:
	for i in frames:
		await get_tree().physics_frame


func _run() -> void:
	for level_index in [1, 2]:
		await _run_level(level_index)
	print("MUSHROOM_MOVE_TEST failures=%d" % failures)
	get_tree().quit(0 if failures == 0 else 1)


func _run_level(level_index: int) -> void:
	GameState.level_index = level_index
	GameState.checkpoint_active = false
	var level_scene := load(GameState.level_scene_path(level_index)) as PackedScene
	var level: Node = level_scene.instantiate()
	add_child(level)
	await get_tree().process_frame
	await get_tree().process_frame
	await get_tree().physics_frame

	# Park the hero out of reach so no mushroom is collected while we watch it.
	var player: Player = level.get("player")
	if player != null:
		player.set_physics_process(false)
		player.global_position = Vector2(100, 300)

	var blocks: Array = []
	for child in level.get_node("Entities").get_children():
		if child is ItemBlock and child.content == "mushroom":
			blocks.append(child)
	_check("level%d_mushroom_blocks" % level_index, not blocks.is_empty(), "count=%d" % blocks.size())

	var spawns: Array[Vector2] = []
	for block: ItemBlock in blocks:
		spawns.append(block.global_position + Vector2(0, -64))
		block.hit_from_below(player)

	var mushrooms: Array = []
	for i in blocks.size():
		var found: CharacterBody2D = null
		for child in level.get_node("Entities").get_children():
			if child is CharacterBody2D and child.has_method("emerge"):
				if child not in mushrooms:
					found = child
					break
		mushrooms.append(found)
	_check("level%d_mushrooms_spawned" % level_index, _all_valid(mushrooms), "count=%d" % mushrooms.size())

	var max_travel: Array[float] = []
	var min_x: Array[float] = []
	var max_x: Array[float] = []
	var max_y: Array[float] = []
	var freed: Array[bool] = []
	for i in mushrooms.size():
		max_travel.append(0.0)
		min_x.append(INF)
		max_x.append(-INF)
		max_y.append(-INF)
		freed.append(false)

	for frame in TRACK_FRAMES:
		await get_tree().physics_frame
		for i in mushrooms.size():
			var mushroom = mushrooms[i]
			if mushroom == null or not is_instance_valid(mushroom):
				freed[i] = true
				continue
			var pos: Vector2 = mushroom.global_position
			max_travel[i] = maxf(max_travel[i], absf(pos.x - spawns[i].x))
			min_x[i] = minf(min_x[i], pos.x)
			max_x[i] = maxf(max_x[i], pos.x)
			max_y[i] = maxf(max_y[i], pos.y)

	for i in mushrooms.size():
		var tag := "level%d_mushroom%d" % [level_index, i]
		var spawn := spawns[i]
		_check("%s_alive" % tag, not freed[i] and is_instance_valid(mushrooms[i]), "spawn=%s" % spawn)
		if freed[i] or not is_instance_valid(mushrooms[i]):
			continue
		var mushroom: CharacterBody2D = mushrooms[i]
		var pos: Vector2 = mushroom.global_position
		var detail := "spawn=(%.0f,%.0f) pos=(%.0f,%.0f) travel=%.0f span=%.0f max_y=%.0f" % [
			spawn.x, spawn.y, pos.x, pos.y, max_travel[i], max_x[i] - min_x[i], max_y[i]]
		_check("%s_travels" % tag, max_travel[i] >= MIN_TRAVEL and max_x[i] - min_x[i] >= MIN_TRAVEL, detail)
		_check("%s_leaves_block" % tag, pos.y >= spawn.y + MIN_DROP, detail)
		_check("%s_on_floor" % tag, mushroom.is_on_floor(), detail)
		var ray := PhysicsRayQueryParameters2D.create(pos + Vector2(0, -2.0), pos + Vector2(0, 12.0), 1)
		var hit := mushroom.get_world_2d().direct_space_state.intersect_ray(ray)
		_check("%s_grounded" % tag, not hit.is_empty() and absf(hit.position.y - pos.y) <= 2.0, detail)

	level.queue_free()
	await get_tree().process_frame
	await get_tree().process_frame


func _all_valid(nodes: Array) -> bool:
	if nodes.is_empty():
		return false
	for n in nodes:
		if n == null or not is_instance_valid(n):
			return false
	return true
