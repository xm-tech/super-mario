extends Node
## Regression test for the "die while BIG, respawn floating" bug.
##
## Launcher + persistent monitor in one script (same pattern as respawn_test.gd /
## respawn_monitor.gd): the launcher node spawns a copy of itself on the tree root
## so the checks survive the scene reload that a respawn performs.
##
## Run: Godot --headless --fixed-fps 60 --path . tests/respawn_form_test.tscn

const SMALL_HEIGHT := 100.0
const BIG_HEIGHT := 148.0
const BODY_WIDTH := 40.0
const HURT_WIDTH := 44.0
const SPRITE_BASE_Y := -56.0
const PLAYER_SCENE := "res://scenes/entities/player.tscn"

var failures := 0
var _is_monitor := false


func _ready() -> void:
	if _is_monitor:
		process_mode = Node.PROCESS_MODE_ALWAYS
		call_deferred("_run")
		return
	var monitor: Node = load("res://tests/respawn_form_test.gd").new()
	monitor.name = "RespawnFormMonitor"
	monitor.set("_is_monitor", true)
	get_tree().root.call_deferred("add_child", monitor)


func _check(label: String, condition: bool, detail: String = "") -> void:
	if condition:
		print("PASS %s %s" % [label, detail])
	else:
		failures += 1
		print("FAIL %s %s" % [label, detail])


func _wait(seconds: float) -> void:
	await get_tree().create_timer(seconds).timeout


func _ground_top() -> float:
	return float(LevelData.GROUND_ROW * LevelData.TILE_SIZE)


func _player() -> Player:
	var scene := get_tree().current_scene
	if scene == null:
		return null
	return scene.get("player") as Player


func _body_rect(p: Player) -> RectangleShape2D:
	return p.body_shape.shape as RectangleShape2D


func _hurt_shape(p: Player) -> CollisionShape2D:
	return p.hurtbox.get_child(0) as CollisionShape2D


func _sprite_bottom(p: Player) -> float:
	var texture: Texture2D = null
	if p.sprite.sprite_frames != null:
		texture = p.sprite.sprite_frames.get_frame_texture(p.sprite.animation, p.sprite.frame)
	if texture == null:
		return p.global_position.y
	return p.sprite.global_position.y + texture.get_height() * p.sprite.scale.y * 0.5


func _form_snapshot(p: Player) -> Dictionary:
	var body := _body_rect(p)
	var hurt_shape := _hurt_shape(p)
	var hurt := hurt_shape.shape as RectangleShape2D
	return {
		"body_size": body.size if body != null else Vector2.ZERO,
		"body_offset": p.body_shape.position,
		"hurt_size": hurt.size if hurt != null else Vector2.ZERO,
		"hurt_offset": hurt_shape.position,
		"sprite_scale": p.sprite.scale,
		"sprite_pos": p.sprite.position,
	}


func _expected_form(big: bool) -> Dictionary:
	var height := BIG_HEIGHT if big else SMALL_HEIGHT
	var scale_factor := Player.BIG_SCALE if big else 1.0
	return {
		"body_size": Vector2(BODY_WIDTH, height),
		"body_offset": Vector2(0.0, -height * 0.5),
		"hurt_size": Vector2(HURT_WIDTH, height + 4.0),
		"hurt_offset": Vector2(0.0, -height * 0.5),
		"sprite_scale": Vector2(scale_factor, scale_factor),
		"sprite_pos": Vector2(0.0, SPRITE_BASE_Y * scale_factor),
	}


func _check_form(label: String, p: Player, big: bool) -> void:
	var actual := _form_snapshot(p)
	var expected := _expected_form(big)
	for key in expected.keys():
		var got: Vector2 = actual[key]
		var want: Vector2 = expected[key]
		_check("%s_%s" % [label, key], got.is_equal_approx(want), "got=%s expected=%s" % [got, want])


func _check_feet(label: String, p: Player) -> void:
	var bottom := _sprite_bottom(p)
	var ground := _ground_top()
	_check(label, absf(bottom - ground) <= 1.0, "sprite_bottom=%.2f ground_top=%.2f" % [bottom, ground])


func _wait_for_new_player(old_id: int, timeout: float = 6.0) -> Player:
	var elapsed := 0.0
	while elapsed < timeout:
		await _wait(0.1)
		elapsed += 0.1
		var scene := get_tree().current_scene
		if scene == null:
			continue
		var p := scene.get("player") as Player
		if p != null and p.get_instance_id() != old_id and is_instance_valid(p) and p.is_inside_tree():
			return p
	return null


func _run() -> void:
	GameState.start_new_game()
	await _wait(1.4)
	# keep the run deterministic: no enemy may bump the hero while testing forms
	for node in get_tree().get_nodes_in_group("enemies"):
		node.queue_free()

	var player := _player()
	_check("fresh_player", player != null)
	if player == null:
		_finish()
		return
	await _wait(0.6)

	# --- a fresh life is the SMALL form, standing on the ground -------------
	_check("fresh_small", not player.is_big)
	_check("fresh_floor", player.is_on_floor(), str(player.global_position))
	_check_feet("fresh_feet", player)
	_check_form("fresh", player, false)
	var small_before := _form_snapshot(player)

	# --- grow -> shrink round trip restores the exact small form -----------
	player.grow()
	await _wait(0.3)
	_check("grow_big", player.is_big)
	_check_form("grown", player, true)
	_check_feet("grown_feet", player)
	player.shrink()
	await _wait(0.3)
	_check("shrink_small", not player.is_big)
	_check_form("shrunk", player, false)
	_check_feet("shrunk_feet", player)
	var small_after := _form_snapshot(player)
	for key in small_before.keys():
		var before_value: Vector2 = small_before[key]
		var after_value: Vector2 = small_after[key]
		_check("roundtrip_%s" % key, after_value.is_equal_approx(before_value),
			"before=%s after=%s" % [before_value, after_value])

	# --- a second instance made while the first is big must be SMALL --------
	player.grow()
	await _wait(0.3)
	_check("leak_source_big", player.is_big)
	var other := (load(PLAYER_SCENE) as PackedScene).instantiate() as Player
	get_tree().current_scene.add_child(other)
	other.global_position = player.global_position + Vector2(200.0, 0.0)
	_check("other_small", not other.is_big)
	_check_form("other", other, false)
	# ...and its own form changes must not rewrite the first instance's shape
	other.grow()
	_check("other_grown", other.is_big)
	other.shrink()
	_check("other_shrunk", not other.is_big)
	_check_form("first_after_other_cycle", player, true)
	other.queue_free()
	await get_tree().process_frame
	player.shrink()
	await _wait(0.3)
	_check_form("first_back_to_small", player, false)

	# --- die while BIG, then a full respawn lands the feet on the ground ----
	player.grow()
	await _wait(0.3)
	_check("die_while_big", player.is_big)
	var old_id := player.get_instance_id()
	player.die()
	var respawned := await _wait_for_new_player(old_id)
	_check("respawn_happened", respawned != null)
	if respawned != null:
		await _wait(1.0)
		_check("respawn_small", not respawned.is_big)
		_check("respawn_floor", respawned.is_on_floor(), str(respawned.global_position))
		_check_feet("respawn_feet", respawned)
		_check_form("respawn", respawned, false)
		_check("respawn_grounded_origin", absf(respawned.global_position.y - _ground_top()) <= 1.0,
			"origin_y=%.2f ground_top=%.2f" % [respawned.global_position.y, _ground_top()])

	_finish()


func _finish() -> void:
	print("RESPAWN_FORM failures=%d" % failures)
	get_tree().quit(0 if failures == 0 else 1)
