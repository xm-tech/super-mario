class_name Level
extends Node2D
## Baked level scene. Terrain tiles, map entities, the spawn marker and the
## per-level look/music all live in the scene itself.

const TILE := 64
const DEATH_Y := 1500.0

const PLAYER_SCENE := preload("res://scenes/entities/player.tscn")
const SCORE_POPUP_SCENE := preload("res://scenes/effects/score_popup.tscn")

## Per-level presentation and size. Baked into each level scene as root
## properties; the defaults are placeholders every baked scene overrides.
@export var music: String = ""
@export var sky_top: Color = Color(0.0, 0.0, 0.0)
@export var sky_bottom: Color = Color(0.0, 0.0, 0.0)
@export var background_tint: Color = Color(0.0, 0.0, 0.0)
@export var intro_message: String = ""
## Map dimensions in tiles; the camera bounds are derived from this.
@export var map_size: Vector2i = Vector2i.ZERO

@onready var terrain: TileMapLayer = $Terrain
@onready var entities: Node2D = $Entities
@onready var hud = $HUD
@onready var camera = $Camera2D

var player: Player
var _level_index := 1
var _time_left := 300.0
var _finished := false
var _time_up := false


func _ready() -> void:
	_level_index = GameState.level_index
	_build_sky()
	_build_background()
	_connect_goal()
	_spawn_player()
	_setup_camera()
	_time_left = GameState.LEVEL_TIME
	GameState.time_left = _time_left
	hud.set_world(GameState.level_name())
	hud.show_message("WORLD %s" % GameState.level_name(), 1.6)
	AudioManager.play_music(music)
	if intro_message != "":
		await get_tree().create_timer(1.4).timeout
		hud.show_message(intro_message, 0.7)


func _process(delta: float) -> void:
	if Input.is_action_just_pressed("restart"):
		GameState.time_left = GameState.LEVEL_TIME
		Transition.change_scene(GameState.level_scene_path(_level_index))
		return
	if _finished or _time_up or player == null:
		return
	if player.state == Player.State.DEAD:
		return
	if player.global_position.y > DEATH_Y:
		player.die()
		return
	_time_left = maxf(0.0, _time_left - delta)
	GameState.time_left = _time_left
	if _time_left <= 0.0:
		_time_up = true
		hud.show_message("TIME UP!", 1.2)
		player.die()


func _connect_goal() -> void:
	var on_reached := Callable(self, "_on_goal_reached")
	for node in get_tree().get_nodes_in_group("goal"):
		if node == self or not is_ancestor_of(node):
			continue
		if not node.is_connected("reached", on_reached):
			node.connect("reached", on_reached)


func _build_sky() -> void:
	var sky: CanvasLayer = $Sky
	var gradient := Gradient.new()
	gradient.set_color(0, sky_top)
	gradient.set_color(1, sky_bottom)
	var texture := GradientTexture2D.new()
	texture.gradient = gradient
	texture.width = 8
	texture.height = 256
	texture.fill_from = Vector2(0.0, 0.0)
	texture.fill_to = Vector2(0.0, 1.0)
	var rect := TextureRect.new()
	rect.texture = texture
	rect.stretch_mode = TextureRect.STRETCH_SCALE
	rect.mouse_filter = Control.MOUSE_FILTER_IGNORE
	sky.add_child(rect)
	rect.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)


func _build_background() -> void:
	var bg: ParallaxBackground = $Background
	_add_parallax_layer(bg, "res://assets/sprites/cloud.png", 0.12, [
		Vector2(160, 230), Vector2(720, 150), Vector2(1220, 270), Vector2(1720, 170),
	], 0.9, background_tint)
	_add_parallax_layer(bg, "res://assets/sprites/hill.png", 0.3, [
		Vector2(240, 940), Vector2(1010, 910), Vector2(1740, 950),
	], 1.0, background_tint)
	_add_parallax_layer(bg, "res://assets/sprites/bush.png", 0.5, [
		Vector2(90, 930), Vector2(640, 925), Vector2(1180, 935), Vector2(1690, 928),
	], 0.8, background_tint)


func _add_parallax_layer(bg: ParallaxBackground, path: String, motion: float, positions: Array, sprite_scale: float, tint: Color) -> void:
	var layer := ParallaxLayer.new()
	layer.motion_scale = Vector2(motion, motion)
	layer.motion_mirroring = Vector2(1920, 0)
	bg.add_child(layer)
	var texture := load(path) as Texture2D
	if texture == null:
		return
	for position_value in positions:
		var sprite := Sprite2D.new()
		sprite.texture = texture
		sprite.position = position_value
		sprite.scale = Vector2(sprite_scale, sprite_scale)
		sprite.modulate = tint
		layer.add_child(sprite)


func _spawn_player() -> void:
	var start := get_node_or_null("Start") as Marker2D
	var spawn := Vector2(TILE * 2 + TILE * 0.5, 15.0 * TILE - 1.0)
	if start != null:
		spawn = Vector2(start.position.x, start.position.y - 1.0)
	if GameState.checkpoint_active:
		spawn = _checkpoint_spawn(spawn)
	player = PLAYER_SCENE.instantiate()
	entities.add_child(player)
	player.global_position = spawn
	player.call("reset_for_spawn")
	player.died.connect(_on_player_died)


func _checkpoint_spawn(start_spawn: Vector2) -> Vector2:
	var best: Node2D = null
	var best_distance := INF
	for node in get_tree().get_nodes_in_group("checkpoints"):
		if not (node is Node2D) or node == self or not is_ancestor_of(node):
			continue
		var candidate := node as Node2D
		var distance := absf(candidate.global_position.x - GameState.checkpoint_x)
		if distance < best_distance:
			best_distance = distance
			best = candidate
	if best != null:
		return Vector2(best.global_position.x, best.global_position.y - 1.0)
	# No checkpoint prop in this scene: find the first layer-1 surface under the saved x.
	var space := get_world_2d().direct_space_state
	if space != null:
		var from := Vector2(GameState.checkpoint_x, 0.0)
		var to := Vector2(GameState.checkpoint_x, float(map_size.y * TILE) + 1000.0)
		var query := PhysicsRayQueryParameters2D.create(from, to, 1)
		query.collide_with_areas = false
		query.collide_with_bodies = true
		var hit := space.intersect_ray(query)
		if not hit.is_empty():
			var hit_position: Vector2 = hit.get("position", Vector2.ZERO)
			return Vector2(GameState.checkpoint_x, hit_position.y - 1.0)
	return Vector2(GameState.checkpoint_x, start_spawn.y)


func _setup_camera() -> void:
	camera.set_level_bounds(map_size.x * TILE, map_size.y * TILE)
	camera.follow(player)


func _on_goal_reached() -> void:
	if _finished:
		return
	_finished = true
	GameState.add_score(2000 + int(_time_left) * 10)
	AudioManager.play_sfx("goal")
	AudioManager.stop_music(0.6)
	player.freeze_for_win()
	hud.show_message("COURSE CLEAR!", 2.2)
	_spawn_score_popup("+%d" % (2000 + int(_time_left) * 10), player.global_position + Vector2(0, -160))
	await get_tree().create_timer(2.0).timeout
	GameState.level_complete()


func _spawn_score_popup(text: String, world_position: Vector2) -> void:
	var popup := SCORE_POPUP_SCENE.instantiate()
	entities.add_child(popup)
	popup.setup(text, world_position, Color(1, 0.9, 0.3))


func _on_player_died() -> void:
	if _finished:
		return
	_finished = true
	await get_tree().create_timer(0.4).timeout
	GameState.player_died()
