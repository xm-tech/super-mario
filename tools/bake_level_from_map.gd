extends SceneTree
## Bakes the canonical ASCII maps into self-contained level scenes:
##   resources/levels/level_N.txt -> scenes/levels/level_N.tscn
## Run: godot --headless --path . --script res://tools/bake_level_from_map.gd [-- 1 2]
##
## Levels are discovered by scanning both res://resources/levels/level_<N>.txt
## and res://scenes/levels/level_<N>.tscn (N a positive integer, merged as a
## union); positional numbers limit the run to those levels. There is no
## hardcoded level list and no per-level settings table: the presentation
## properties (music, sky_top, sky_bottom, background_tint, intro_message) come
## from the existing scene root when the target scene already exists, otherwise
## they use the defaults below. map_size is derived from the map itself.
##
## Legend: .tmp/level_contract.md section 2; reverse direction:
## tools/level_map_export.gd. Run tools/build_tileset.gd first: the baked scene
## references the shared res://resources/tiles/terrain_tileset.tres. Each scene
## is only accepted when exporting it again reproduces the map it was baked from
## byte for byte.

const TILE := LevelData.TILE_SIZE
const GROUND_ROW := LevelData.GROUND_ROW

const LEVEL_SCRIPT := "res://scripts/levels/level.gd"
const TILESET_PATH := "res://resources/tiles/terrain_tileset.tres"
const CAMERA_SCRIPT := "res://scripts/world/camera_controller.gd"
const HUD_SCENE := "res://scenes/ui/hud.tscn"
const PAUSE_MENU_SCENE := "res://scenes/ui/pause_menu.tscn"

const COIN_SCENE := "res://scenes/items/coin.tscn"
const ITEM_BLOCK_SCENE := "res://scenes/blocks/item_block.tscn"
const BRICK_BLOCK_SCENE := "res://scenes/blocks/brick_block.tscn"
const COIN_BRICK_SCENE := "res://scenes/blocks/coin_brick.tscn"
const SPRING_SCENE := "res://scenes/blocks/spring.tscn"
const SPIKE_SCENE := "res://scenes/blocks/spike.tscn"
const MOVING_PLATFORM_SCENE := "res://scenes/blocks/moving_platform.tscn"
const PIPE_SCENE := "res://scenes/blocks/pipe.tscn"
const GOOMBA_SCENE := "res://scenes/entities/goomba.tscn"
const KOOPA_SCENE := "res://scenes/entities/koopa.tscn"
const FLYER_SCENE := "res://scenes/entities/flyer.tscn"
const HOPPER_SCENE := "res://scenes/entities/hopper.tscn"
const GOAL_SCENE := "res://scenes/world/goal.tscn"
const CHECKPOINT_SCENE := "res://scenes/world/checkpoint.tscn"
const CASTLE_SCENE := "res://scenes/world/castle.tscn"

const LevelMapExportScript := preload("res://tools/level_map_export.gd")

## Terrain characters of the map legend.
const ATLAS_MAP := {
	"X": Vector2i(0, 0),
	"D": Vector2i(1, 0),
	"B": Vector2i(0, 1),
	"=": Vector2i(1, 1),
}
## Everything a map may hold besides '.': tiles, blocks, enemies, items,
## mechanisms, start, checkpoints, castle, goal and the '>' target marker.
const KNOWN_CHARS := "XD=B?M1*hboPwmn>GKLCJSHFT"

## Map character -> properties set on the instantiated item_block.tscn.
## 'h' is the hidden coin block (content "coin", hidden = true).
const ITEM_BLOCKS := {
	"?": {"content": "coin"},
	"M": {"content": "mushroom"},
	"1": {"content": "one_up"},
	"*": {"content": "star"},
	"h": {"content": "coin", "hidden": true},
}

## Presentation baked into the scene root's exported properties when the target
## scene does not exist yet. An existing scene keeps its own five properties.
const PRESENTATION_PROPERTIES := ["music", "sky_top", "sky_bottom", "background_tint", "intro_message"]
const DEFAULT_PRESENTATION := {
	"music": "overworld",
	"sky_top": Color(0.22, 0.48, 0.95),
	"sky_bottom": Color(0.68, 0.86, 1.0),
	"background_tint": Color(1.0, 1.0, 1.0),
	"intro_message": "",
}


func _init() -> void:
	# In --script mode autoloads are registered after SceneTree._init(); load
	# project scripts (which reference GameState/AudioManager) on the first
	# deferred call instead.
	_run.call_deferred()


func _run() -> void:
	var parsed := _parse_args()
	if not bool(parsed["ok"]):
		quit(1)
		return
	var explicit: bool = parsed["explicit"]
	var indices: Array[int] = parsed["indices"]
	if indices.is_empty():
		indices = LevelMapExportScript.discover_level_indices()
	var baked := 0
	for index in indices:
		var map_path := LevelMapExportScript.map_path(index)
		if not FileAccess.file_exists(map_path):
			if explicit:
				printerr("bake_level_from_map: level %d has no map file %s" % [index, map_path])
				quit(1)
				return
			print("bake_level_from_map: level %d has no map file, skipping (scene only)" % index)
			continue
		if not bake_level(index):
			quit(1)
			return
		baked += 1
	if baked == 0:
		printerr("bake_level_from_map: no level maps found under %s" % LevelMapExportScript.LEVEL_MAP_DIR)
		quit(1)
		return
	quit(0)


func _parse_args() -> Dictionary:
	var indices: Array[int] = []
	for arg in OS.get_cmdline_user_args():
		if arg.is_valid_int():
			var index := int(arg)
			if index <= 0:
				printerr("bake_level_from_map: level number must be a positive integer, got '%s'" % arg)
				return {"ok": false, "indices": indices, "explicit": false}
			if not indices.has(index):
				indices.append(index)
		else:
			printerr("bake_level_from_map: unknown argument '%s' (usage: --script res://tools/bake_level_from_map.gd [-- N...])" % arg)
			return {"ok": false, "indices": indices, "explicit": false}
	indices.sort()
	return {"ok": true, "indices": indices, "explicit": not indices.is_empty()}


## Bakes one level. Returns true only after the new scene was saved and
## re-exported back to the exact map bytes. Safe to call from tools/sync_levels.gd.
static func bake_level(index: int) -> bool:
	var map_path := LevelMapExportScript.map_path(index)
	var scene_path := LevelMapExportScript.scene_path(index)
	if not FileAccess.file_exists(map_path):
		printerr("bake_level_from_map: level %d has no map file %s" % [index, map_path])
		return false

	var data := LevelData.new()
	if data.load_level(index) != OK:
		printerr("bake_level_from_map: cannot load %s" % map_path)
		return false
	var source_text := FileAccess.get_file_as_string(map_path)

	var tileset := load(TILESET_PATH) as TileSet
	if tileset == null:
		printerr("bake_level_from_map: missing %s (run tools/build_tileset.gd first)" % TILESET_PATH)
		return false

	for y in data.height:
		for x in data.width:
			var ch := data.char_at(x, y)
			if ch != " " and not KNOWN_CHARS.contains(ch):
				printerr("bake_level_from_map: %s at (%d, %d) holds unknown map character '%s'" % [map_path, x, y, ch])
				return false
	if not _validate_pipes(data, map_path):
		return false

	var pair_result := _pair_moving_platforms(data, map_path)
	if not bool(pair_result["ok"]):
		return false
	var pairs: Array = pair_result["pairs"]

	var presentation := _load_presentation(scene_path)
	var root := _build_scene(data, tileset, presentation, pairs)
	if root == null:
		return false

	var packed := PackedScene.new()
	var pack_err := packed.pack(root)
	root.free()
	if pack_err != OK:
		printerr("bake_level_from_map: pack failed for level %d (%s)" % [index, error_string(pack_err)])
		return false

	var bake_path := scene_path.get_base_dir() + "/" + scene_path.get_file().get_basename() + ".bake.tscn"
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(scene_path.get_base_dir()))
	var save_err := ResourceSaver.save(packed, bake_path)
	if save_err != OK:
		printerr("bake_level_from_map: save failed for %s (%s)" % [bake_path, error_string(save_err)])
		return false

	# Only replace the shipped scene when it exports back to the exact map it
	# was baked from.
	var ok := _verify_bake(bake_path, index, map_path, source_text)
	if not ok:
		DirAccess.remove_absolute(ProjectSettings.globalize_path(bake_path))
		return false

	var abs_tmp := ProjectSettings.globalize_path(bake_path)
	var abs_dst := ProjectSettings.globalize_path(scene_path)
	var rename_err := DirAccess.rename_absolute(abs_tmp, abs_dst)
	if rename_err != OK:
		DirAccess.remove_absolute(abs_tmp)
		printerr("bake_level_from_map: cannot replace %s (%s)" % [scene_path, error_string(rename_err)])
		return false

	print("bake_level_from_map: wrote %s (%d columns x %d rows, %d map bytes)" % [
		scene_path, data.width, data.height, source_text.to_utf8_buffer().size()])
	return true


## Presentation of the existing target scene, or the defaults when it does not
## exist yet. Keeps music/sky/tint/intro out of the ASCII map and out of code.
static func _load_presentation(scene_path: String) -> Dictionary:
	var presentation: Dictionary = DEFAULT_PRESENTATION.duplicate()
	if not ResourceLoader.exists(scene_path):
		return presentation
	var packed := load(scene_path) as PackedScene
	var existing: Node = packed.instantiate() if packed != null else null
	if existing == null:
		printerr("bake_level_from_map: warning: cannot read %s to keep its presentation; using defaults" % scene_path)
		return presentation
	for property in PRESENTATION_PROPERTIES:
		if _has_property(existing, property):
			presentation[property] = existing.get(property)
	existing.free()
	return presentation


static func _has_property(node: Object, property: String) -> bool:
	for info in node.get_property_list():
		if String(info.get("name", "")) == property:
			return true
	return false


static func _validate_pipes(data: LevelData, map_path: String) -> bool:
	for cell in data.find_all("P"):
		var height := GROUND_ROW - cell.y
		if height < 1 or height > 3:
			printerr("bake_level_from_map: %s at (%d, %d): pipe height %d is outside 1..3" % [
				map_path, cell.x, cell.y, height])
			return false
		if cell.x + 1 >= data.width:
			printerr("bake_level_from_map: %s at (%d, %d): pipe covers column %d outside the %d-wide map" % [
				map_path, cell.x, cell.y, cell.x + 1, data.width])
			return false
	return true


## Pairs every 'm' with a '>' target: nearest '>' to the right on the same row,
## else nearest '>' below in the same column (scanning top-down, left-to-right).
## A missing target, a target claimed twice, a target inside a pipe's footprint
## or an unpaired '>' marker are hard failures.
static func _pair_moving_platforms(data: LevelData, map_path: String) -> Dictionary:
	var pipe_cells: Dictionary = {}
	for cell in data.find_all("P"):
		for y in range(cell.y, GROUND_ROW):
			for x in range(cell.x, cell.x + 2):
				pipe_cells[Vector2i(x, y)] = true

	var sources := data.find_all("m")
	sources.sort_custom(_cell_before)
	var markers := data.find_all(">")
	var claimed: Dictionary = {}
	var pairs: Array[Dictionary] = []
	for start in sources:
		var target: Variant = null
		var best := 1 << 30
		for marker in markers:
			if marker.y == start.y and marker.x > start.x and marker.x < best:
				best = marker.x
				target = marker
		if target == null:
			best = 1 << 30
			for marker in markers:
				if marker.x == start.x and marker.y > start.y and marker.y < best:
					best = marker.y
					target = marker
		if target == null:
			printerr("bake_level_from_map: %s: moving platform 'm' at (%d, %d) has no target '>' to its right on the same row or below in the same column" % [
				map_path, start.x, start.y])
			return {"ok": false, "pairs": []}
		var end: Vector2i = target
		if pipe_cells.has(end):
			printerr("bake_level_from_map: %s: moving platform 'm' at (%d, %d) targets (%d, %d), which a pipe occupies" % [
				map_path, start.x, start.y, end.x, end.y])
			return {"ok": false, "pairs": []}
		if claimed.has(end):
			var owner: Vector2i = claimed[end]
			printerr("bake_level_from_map: %s: target '>' at (%d, %d) is already claimed by the moving platform at (%d, %d)" % [
				map_path, end.x, end.y, owner.x, owner.y])
			return {"ok": false, "pairs": []}
		claimed[end] = start
		pairs.append({"start": start, "end": end})
	for marker in markers:
		if not claimed.has(marker):
			printerr("bake_level_from_map: %s: target '>' at (%d, %d) is not paired with any moving platform 'm'" % [
				map_path, marker.x, marker.y])
			return {"ok": false, "pairs": []}
	return {"ok": true, "pairs": pairs}


static func _cell_before(a: Vector2i, b: Vector2i) -> bool:
	if a.y != b.y:
		return a.y < b.y
	return a.x < b.x


static func _verify_bake(bake_path: String, index: int, map_path: String, source_text: String) -> bool:
	var reloaded := load(bake_path) as PackedScene
	if reloaded == null:
		printerr("bake_level_from_map: cannot reload %s" % bake_path)
		return false
	var instance := reloaded.instantiate()
	var exported: Dictionary = LevelMapExportScript.build_text(instance)
	instance.free()
	if not bool(exported.get("ok", false)):
		printerr("bake_level_from_map: baked level %d does not export:" % index)
		for message in exported.get("errors", PackedStringArray()):
			printerr("  " + String(message))
		return false
	if String(exported.get("text", "")) != source_text:
		printerr("bake_level_from_map: baked level %d does not reproduce %s" % [index, map_path])
		return false
	return true


static func _build_scene(data: LevelData, tileset: TileSet, presentation: Dictionary, pairs: Array) -> Node2D:
	var root := Node2D.new()
	root.name = "Level"
	root.set_script(load(LEVEL_SCRIPT))
	root.set("music", presentation["music"])
	root.set("sky_top", presentation["sky_top"])
	root.set("sky_bottom", presentation["sky_bottom"])
	root.set("background_tint", presentation["background_tint"])
	root.set("intro_message", presentation["intro_message"])
	root.set("map_size", Vector2i(data.width, data.height))

	var sky := CanvasLayer.new()
	sky.name = "Sky"
	sky.layer = -2
	_attach(root, sky)

	var background := ParallaxBackground.new()
	background.name = "Background"
	background.layer = -1
	_attach(root, background)

	var terrain := TileMapLayer.new()
	terrain.name = "Terrain"
	terrain.tile_set = tileset
	_attach(root, terrain)
	for y in data.height:
		for x in data.width:
			var ch := data.char_at(x, y)
			if ATLAS_MAP.has(ch):
				terrain.set_cell(Vector2i(x, y), 0, ATLAS_MAP[ch])

	var entities := Node2D.new()
	entities.name = "Entities"
	_attach(root, entities)
	if not _populate_entities(root, entities, data, pairs):
		root.free()
		return null

	var starts := data.find_all("S")
	if starts.is_empty():
		printerr("bake_level_from_map: map has no start cell")
		root.free()
		return null
	var start := Marker2D.new()
	start.name = "Start"
	start.position = _cell_bottom(starts[0])
	_attach(root, start)

	var camera := Camera2D.new()
	camera.name = "Camera2D"
	camera.position = Vector2(960, 540)
	camera.set_script(load(CAMERA_SCRIPT))
	_attach(root, camera)

	var hud := (load(HUD_SCENE) as PackedScene).instantiate()
	hud.name = "HUD"
	root.add_child(hud)
	hud.owner = root

	var pause_menu := (load(PAUSE_MENU_SCENE) as PackedScene).instantiate()
	pause_menu.name = "PauseMenu"
	root.add_child(pause_menu)
	pause_menu.owner = root

	return root


static func _attach(root: Node, child: Node) -> void:
	root.add_child(child)
	child.owner = root


## Same order as the old runtime spawner: item blocks, bricks, coin bricks,
## mechanisms, moving platforms, enemies, coins, pipes, checkpoints, castles,
## goal. Entities are always added with force_readable_name so names stay
## readable (Coin2, ItemBlock3) instead of @Type@N.
static func _populate_entities(root: Node, entities: Node2D, data: LevelData, pairs: Array) -> bool:
	for ch in ITEM_BLOCKS.keys():
		var properties: Dictionary = ITEM_BLOCKS[ch]
		for cell in data.find_all(ch):
			if _spawn_entity(root, entities, ITEM_BLOCK_SCENE, cell, properties) == null:
				return false
	for cell in data.find_all("b"):
		if _spawn_entity(root, entities, BRICK_BLOCK_SCENE, cell) == null:
			return false
	for cell in data.find_all("o"):
		if _spawn_entity(root, entities, COIN_BRICK_SCENE, cell) == null:
			return false
	for cell in data.find_all("w"):
		if _spawn_entity(root, entities, SPRING_SCENE, cell) == null:
			return false
	for cell in data.find_all("n"):
		if _spawn_entity(root, entities, SPIKE_SCENE, cell) == null:
			return false
	for pair in pairs:
		var start: Vector2i = pair["start"]
		var end: Vector2i = pair["end"]
		var offset := Vector2(float((end.x - start.x) * TILE), float((end.y - start.y) * TILE))
		if _spawn_entity(root, entities, MOVING_PLATFORM_SCENE, start, {"target_offset": offset}) == null:
			return false
	for cell in data.find_all("G"):
		if _spawn_entity(root, entities, GOOMBA_SCENE, cell) == null:
			return false
	for cell in data.find_all("K"):
		if _spawn_entity(root, entities, KOOPA_SCENE, cell) == null:
			return false
	for cell in data.find_all("L"):
		if _spawn_entity(root, entities, FLYER_SCENE, cell) == null:
			return false
	for cell in data.find_all("J"):
		if _spawn_entity(root, entities, HOPPER_SCENE, cell) == null:
			return false
	for cell in data.find_all("C"):
		if _spawn_entity(root, entities, COIN_SCENE, cell) == null:
			return false
	for cell in data.find_all("P"):
		var pipe := _spawn_entity(root, entities, PIPE_SCENE, cell)
		if pipe == null:
			return false
		pipe.set("pipe_height_tiles", GROUND_ROW - cell.y)
		pipe.position = Vector2(cell.x * TILE + TILE, GROUND_ROW * TILE)
	for cell in data.find_all("H"):
		if _spawn_entity(root, entities, CHECKPOINT_SCENE, cell) == null:
			return false
	for cell in data.find_all("T"):
		var castle := _spawn_entity(root, entities, CASTLE_SCENE, cell)
		if castle == null:
			return false
		castle.position = Vector2(cell.x * TILE + TILE * 0.5, GROUND_ROW * TILE)
	for cell in data.find_all("F"):
		if _spawn_entity(root, entities, GOAL_SCENE, cell) == null:
			return false
	return true


static func _spawn_entity(root: Node, entities: Node2D, scene_path: String, cell: Vector2i, properties: Dictionary = {}) -> Node2D:
	var packed := load(scene_path) as PackedScene
	if packed == null:
		printerr("bake_level_from_map: cannot load %s (needed for cell (%d, %d))" % [scene_path, cell.x, cell.y])
		return null
	var node := packed.instantiate() as Node2D
	if node == null:
		printerr("bake_level_from_map: %s did not instantiate a Node2D" % scene_path)
		return null
	# force_readable_name keeps duplicates as Coin2/Coin3... instead of
	# @Type@N; tools/tests find entities by the scene root name prefix.
	entities.add_child(node, true)
	node.owner = root
	for property in properties:
		node.set(property, properties[property])
	node.position = _cell_bottom(cell)
	return node


static func _cell_bottom(cell: Vector2i) -> Vector2:
	return Vector2(cell.x * TILE + TILE * 0.5, (cell.y + 1) * TILE)
