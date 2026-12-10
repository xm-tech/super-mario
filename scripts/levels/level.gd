extends Node2D
## One reusable level scene driven by GameState.level_index and ASCII maps.

const TILE := LevelData.TILE_SIZE

const PLAYER_SCENE := preload("res://scenes/entities/player.tscn")
const GOOMBA_SCENE := preload("res://scenes/entities/goomba.tscn")
const KOOPA_SCENE := preload("res://scenes/entities/koopa.tscn")
const COIN_SCENE := preload("res://scenes/items/coin.tscn")
const ITEM_BLOCK_SCENE := preload("res://scenes/blocks/item_block.tscn")
const BRICK_BLOCK_SCENE := preload("res://scenes/blocks/brick_block.tscn")
const PIPE_SCENE := preload("res://scenes/blocks/pipe.tscn")
const GOAL_SCENE := preload("res://scenes/world/goal.tscn")
const CHECKPOINT_SCENE := preload("res://scenes/world/checkpoint.tscn")
const CASTLE_SCENE := preload("res://scenes/world/castle.tscn")
const SCORE_POPUP_SCENE := preload("res://scenes/effects/score_popup.tscn")

@onready var terrain: TileMapLayer = $Terrain
@onready var entities: Node2D = $Entities
@onready var hud = $HUD
@onready var camera = $Camera2D

var data := LevelData.new()
var player: Player
var _level_index := 1
var _time_left := 300.0
var _goal: Area2D
var _finished := false
var _time_up := false


func _ready() -> void:
	_level_index = GameState.level_index
	if data.load_level(_level_index) != OK:
		push_error("Level: failed to load map for level %d" % _level_index)
		return
	_build_tiles()
	_build_sky()
	_build_background()
	_spawn_map_entities()
	_spawn_player()
	_setup_camera()
	_time_left = GameState.LEVEL_TIME
	GameState.time_left = _time_left
	hud.set_world(GameState.level_name())
	hud.show_message("WORLD %s" % GameState.level_name(), 1.6)
	AudioManager.play_music("overworld" if _level_index == 1 else "athletic")
	if _level_index == 2:
		await get_tree().create_timer(1.4).timeout
		hud.show_message("GO!", 0.7)


func _process(delta: float) -> void:
	if Input.is_action_just_pressed("restart"):
		GameState.time_left = GameState.LEVEL_TIME
		Transition.change_scene(GameState.LEVEL_SCENE)
		return
	if _finished or _time_up or player == null:
		return
	if player.state == Player.State.DEAD:
		return
	if player.global_position.y > 1500.0:
		player.die()
		return
	_time_left = maxf(0.0, _time_left - delta)
	GameState.time_left = _time_left
	if _time_left <= 0.0:
		_time_up = true
		hud.show_message("TIME UP!", 1.2)
		player.die()


func _build_tiles() -> void:
	var tile_set := TileSet.new()
	tile_set.tile_size = Vector2i(TILE, TILE)
	tile_set.add_physics_layer()
	var physics_layer := tile_set.get_physics_layers_count() - 1
	tile_set.set_physics_layer_collision_layer(physics_layer, 1)
	tile_set.set_physics_layer_collision_mask(physics_layer, 0)

	var atlas := TileSetAtlasSource.new()
	atlas.texture = load("res://assets/tiles/atlas_terrain.png")
	atlas.texture_region_size = Vector2i(TILE, TILE)
	var atlas_map := {
		"X": Vector2i(0, 0),
		"D": Vector2i(1, 0),
		"B": Vector2i(0, 1),
		"=": Vector2i(1, 1),
	}
	for coord: Vector2i in atlas_map.values():
		atlas.create_tile(coord)
	tile_set.add_source(atlas, 0)

	var polygon := PackedVector2Array([
		Vector2(-TILE * 0.5, -TILE * 0.5),
		Vector2(TILE * 0.5, -TILE * 0.5),
		Vector2(TILE * 0.5, TILE * 0.5),
		Vector2(-TILE * 0.5, TILE * 0.5),
	])
	for coord: Vector2i in atlas_map.values():
		var tile_data := atlas.get_tile_data(coord, 0)
		tile_data.add_collision_polygon(0)
		tile_data.set_collision_polygon_points(0, 0, polygon)

	terrain.tile_set = tile_set
	for y in data.height:
		for x in data.width:
			var character := data.char_at(x, y)
			if atlas_map.has(character):
				var coord: Vector2i = atlas_map[character]
				terrain.set_cell(Vector2i(x, y), 0, coord)


func _build_sky() -> void:
	var sky: CanvasLayer = $Sky
	var gradient := Gradient.new()
	if _level_index == 1:
		gradient.set_color(0, Color(0.22, 0.48, 0.95))
		gradient.set_color(1, Color(0.68, 0.86, 1.0))
	else:
		gradient.set_color(0, Color(0.13, 0.06, 0.25))
		gradient.set_color(1, Color(1.0, 0.55, 0.32))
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
	var tint := Color(1.0, 1.0, 1.0) if _level_index == 1 else Color(1.0, 0.78, 0.68)
	_add_parallax_layer(bg, "res://assets/sprites/cloud.png", 0.12, [
		Vector2(160, 230), Vector2(720, 150), Vector2(1220, 270), Vector2(1720, 170),
	], 0.9, tint)
	_add_parallax_layer(bg, "res://assets/sprites/hill.png", 0.3, [
		Vector2(240, 940), Vector2(1010, 910), Vector2(1740, 950),
	], 1.0, tint)
	_add_parallax_layer(bg, "res://assets/sprites/bush.png", 0.5, [
		Vector2(90, 930), Vector2(640, 925), Vector2(1180, 935), Vector2(1690, 928),
	], 0.8, tint)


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


func _spawn_map_entities() -> void:
	for cell in data.find_all("?"):
		_spawn_block(cell, "coin")
	for cell in data.find_all("M"):
		_spawn_block(cell, "mushroom")
	for cell in data.find_all("b"):
		var brick := BRICK_BLOCK_SCENE.instantiate()
		entities.add_child(brick)
		brick.global_position = _cell_bottom(cell)
	for cell in data.find_all("G"):
		var goomba := GOOMBA_SCENE.instantiate()
		entities.add_child(goomba)
		goomba.global_position = _cell_bottom(cell)
	for cell in data.find_all("K"):
		var koopa := KOOPA_SCENE.instantiate()
		entities.add_child(koopa)
		koopa.global_position = _cell_bottom(cell)
	for cell in data.find_all("C"):
		var coin := COIN_SCENE.instantiate()
		entities.add_child(coin)
		coin.global_position = _cell_bottom(cell)
	for cell in data.find_all("P"):
		var pipe := PIPE_SCENE.instantiate()
		pipe.set("pipe_height_tiles", LevelData.GROUND_ROW - cell.y)
		entities.add_child(pipe)
		pipe.global_position = Vector2(cell.x * TILE + TILE, LevelData.GROUND_ROW * TILE)
	for cell in data.find_all("H"):
		var checkpoint := CHECKPOINT_SCENE.instantiate()
		entities.add_child(checkpoint)
		checkpoint.global_position = _cell_bottom(cell)
	for cell in data.find_all("T"):
		var castle := CASTLE_SCENE.instantiate()
		entities.add_child(castle)
		castle.global_position = Vector2(cell.x * TILE + TILE * 0.5, LevelData.GROUND_ROW * TILE)
	for cell in data.find_all("F"):
		var goal := GOAL_SCENE.instantiate()
		entities.add_child(goal)
		goal.global_position = _cell_bottom(cell)
		_goal = goal
		goal.connect("reached", Callable(self, "_on_goal_reached"))


func _spawn_block(cell: Vector2i, content: String) -> void:
	var block := ITEM_BLOCK_SCENE.instantiate()
	block.set("content", content)
	entities.add_child(block)
	block.global_position = _cell_bottom(cell)


func _spawn_player() -> void:
	var start_cell := Vector2i(2, LevelData.GROUND_ROW - 1)
	var starts := data.find_all("S")
	if not starts.is_empty():
		start_cell = starts[0]
	var spawn_x := start_cell.x * TILE + TILE * 0.5
	if GameState.checkpoint_active:
		spawn_x = GameState.checkpoint_x
		start_cell.x = int(spawn_x / TILE)
	var surface := _find_ground_surface(int(spawn_x / TILE))
	var spawn_y := surface * TILE - 1.0
	player = PLAYER_SCENE.instantiate()
	entities.add_child(player)
	player.global_position = Vector2(spawn_x, spawn_y)
	player.call("reset_for_spawn")
	player.died.connect(_on_player_died)


func _find_ground_surface(tile_x: int) -> int:
	# Scan from the bottom up: the first solid hit is the surface the player can
	# stand on, even when a floating block/pipe is above the same column.
	for x in range(tile_x - 2, tile_x + 3):
		var tx := clampi(x, 0, data.width - 1)
		var surface := -1
		# Walk up the contiguous solid column from the ground: a floating block
		# above a gap must not win, while a staircase/pipe top must.
		for ty in range(LevelData.GROUND_ROW, -1, -1):
			if not data.is_solid_cell(tx, ty):
				break
			surface = ty
		if surface >= 0:
			return surface
	return LevelData.GROUND_ROW


func _setup_camera() -> void:
	camera.set_level_bounds(data.pixel_width(), data.pixel_height())
	camera.follow(player)


func _cell_bottom(cell: Vector2i) -> Vector2:
	return Vector2(cell.x * TILE + TILE * 0.5, (cell.y + 1) * TILE)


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
