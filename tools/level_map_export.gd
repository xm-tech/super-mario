class_name LevelMapExport
extends RefCounted
## Converts a baked level scene back into its canonical ASCII map, and holds
## the level discovery + path helpers shared by the level tools.
##
## This is the reverse of tools/bake_level_from_map.gd (legend: .tmp/level_contract.md
## section 2). It either reproduces the map byte for byte or refuses, listing
## every node / tile that the legend cannot express.
##
## build_text() never touches the scene tree; pass a fresh
## PackedScene.instantiate() result that has NOT been added to the tree.

const TILE := LevelData.TILE_SIZE
const GROUND_ROW := LevelData.GROUND_ROW
const MAP_EMPTY := "."
const EPS := 0.01

const LEVEL_SCENE_DIR := "res://scenes/levels"
const LEVEL_MAP_DIR := "res://resources/levels"
const LEVEL_SCENE_TEMPLATE := "res://scenes/levels/level_%d.tscn"
const LEVEL_MAP_TEMPLATE := "res://resources/levels/level_%d.txt"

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
const CHECKPOINT_SCENE := "res://scenes/world/checkpoint.tscn"
const GOAL_SCENE := "res://scenes/world/goal.tscn"
const CASTLE_SCENE := "res://scenes/world/castle.tscn"

## Map legend character of each terrain tile, keyed by atlas coordinate.
const TILE_COORDS := {
	Vector2i(0, 0): "X",
	Vector2i(1, 0): "D",
	Vector2i(0, 1): "B",
	Vector2i(1, 1): "=",
}

## Map legend character of each entity scene. ItemBlock is refined by its
## (content, hidden) pair to '?', 'M', '1', '*' or 'h'; MovingPlatform ('m')
## also writes its target marker '>' at the cell its target_offset points to.
const SCENE_CHARS := {
	COIN_SCENE: "C",
	ITEM_BLOCK_SCENE: "?",
	BRICK_BLOCK_SCENE: "b",
	COIN_BRICK_SCENE: "o",
	SPRING_SCENE: "w",
	SPIKE_SCENE: "n",
	MOVING_PLATFORM_SCENE: "m",
	PIPE_SCENE: "P",
	GOOMBA_SCENE: "G",
	KOOPA_SCENE: "K",
	FLYER_SCENE: "L",
	HOPPER_SCENE: "J",
	CHECKPOINT_SCENE: "H",
	GOAL_SCENE: "F",
	CASTLE_SCENE: "T",
}

const ITEM_CONTENTS := ["coin", "mushroom", "one_up", "star"]


## Path of the baked scene for a level number, built on demand.
static func scene_path(index: int) -> String:
	return LEVEL_SCENE_TEMPLATE % index


## Path of the ASCII map for a level number, built on demand.
static func map_path(index: int) -> String:
	return LEVEL_MAP_TEMPLATE % index


## Level numbers that have a baked scene or a source map, sorted ascending.
## There is no hardcoded level list: level_<N>.tscn and level_<N>.txt (N a
## positive integer) are scanned and merged.
static func discover_level_indices() -> Array[int]:
	var found := {}
	for index in _scan_indices(LEVEL_SCENE_DIR, ".tscn"):
		found[index] = true
	for index in _scan_indices(LEVEL_MAP_DIR, ".txt"):
		found[index] = true
	var indices: Array[int] = []
	for index in found:
		indices.append(int(index))
	indices.sort()
	return indices


static func _scan_indices(dir_path: String, extension: String) -> Array[int]:
	var result: Array[int] = []
	var dir := DirAccess.open(dir_path)
	if dir == null:
		return result
	var prefix := "level_"
	dir.list_dir_begin()
	var file_name := dir.get_next()
	while file_name != "":
		if not dir.current_is_dir() and file_name.begins_with(prefix) and file_name.ends_with(extension):
			var stem := file_name.substr(prefix.length(), file_name.length() - prefix.length() - extension.length())
			if stem.is_valid_int() and int(stem) > 0 and str(int(stem)) == stem:
				result.append(int(stem))
		file_name = dir.get_next()
	dir.list_dir_end()
	result.sort()
	return result


## Returns {"ok": bool, "text": String, "errors": PackedStringArray}.
## On failure text is empty and every error names the node path and cell.
static func build_text(root: Node) -> Dictionary:
	var errors := PackedStringArray()
	if root == null:
		errors.append("Level at (0, 0): level scene is null")
		return {"ok": false, "text": "", "errors": errors}

	var root_label := _label(root)
	var map_size_value: Variant = root.get("map_size")
	if not (map_size_value is Vector2i) or (map_size_value as Vector2i).x <= 0 or (map_size_value as Vector2i).y <= 0:
		errors.append("%s at (0, 0): map_size must be a positive Vector2i, got %s" % [root_label, str(map_size_value)])
		return {"ok": false, "text": "", "errors": errors}
	var size: Vector2i = map_size_value

	var grid := _make_grid(size)
	var occupied: Dictionary = {}

	var terrain := root.get_node_or_null("Terrain") as TileMapLayer
	if terrain == null:
		errors.append("%s/Terrain at (0, 0): missing Terrain TileMapLayer" % root_label)
	else:
		var terrain_label := _relative_path(root, terrain)
		var used_cells := terrain.get_used_cells()
		used_cells.sort_custom(_cell_sort)
		for cell in used_cells:
			var source_id := terrain.get_cell_source_id(cell)
			var atlas_coords := terrain.get_cell_atlas_coords(cell)
			if source_id != 0 or not TILE_COORDS.has(atlas_coords):
				errors.append("%s at (%d, %d): unknown tile (source %d, atlas %s)" % [
					terrain_label, cell.x, cell.y, source_id, str(atlas_coords)])
				continue
			_place(grid, occupied, size, cell, TILE_COORDS[atlas_coords], terrain_label, errors)

	var entities := root.get_node_or_null("Entities") as Node2D
	if entities == null:
		errors.append("%s/Entities at (0, 0): missing Entities Node2D" % root_label)
	else:
		_collect_entities(root, entities, grid, occupied, size, errors)

	_collect_start(root, grid, occupied, size, errors)

	if not errors.is_empty():
		return {"ok": false, "text": "", "errors": errors}

	var lines := PackedStringArray()
	for row in grid:
		lines.append("".join(PackedStringArray(row)))
	var text := "\n".join(lines) + "\n"
	return {"ok": true, "text": text, "errors": errors}


static func _collect_entities(root: Node, entities: Node2D, grid: Array, occupied: Dictionary, size: Vector2i, errors: PackedStringArray) -> void:
	var entities_label := _relative_path(root, entities)
	var goal_nodes: Array[Dictionary] = []
	var castle_nodes: Array[Dictionary] = []
	var platforms: Array[Dictionary] = []

	for child in entities.get_children():
		var child_label := entities_label + "/" + String(child.name)
		if not (child is Node2D):
			errors.append("%s at (0, 0): unknown node type %s" % [child_label, _describe_type(child)])
			continue
		var node := child as Node2D
		var approx := _approx_cell(node.position)
		var kind := _entity_kind(node)
		if kind == "":
			errors.append("%s at (%d, %d): unknown node type %s" % [child_label, approx.x, approx.y, _describe_type(node)])
			continue

		if kind == "P":
			_place_pipe(node, child_label, approx, grid, occupied, size, errors)
			continue

		if kind == "T":
			var castle_cell: Variant = _place_castle(node, child_label, approx, grid, occupied, size, errors)
			var castle_reported: Vector2i = castle_cell if castle_cell is Vector2i else approx
			castle_nodes.append({"label": child_label, "cell": castle_reported})
			continue

		if kind == "?":
			var item_kind := _item_block_kind(node, child_label, approx, errors)
			if item_kind == "":
				continue
			kind = item_kind

		if kind == "m":
			var platform_cell: Variant = _cell_from_bottom(node.position)
			if platform_cell == null:
				errors.append("%s at (%d, %d): entity is not on a tile cell (position %s)" % [
					child_label, approx.x, approx.y, str(node.position)])
				continue
			var start_cell: Vector2i = platform_cell
			var target_cell: Variant = _moving_platform_target(node, start_cell, child_label, size, errors)
			if target_cell == null:
				continue
			if _place(grid, occupied, size, start_cell, "m", child_label, errors):
				platforms.append({"label": child_label, "start": start_cell, "end": target_cell})
			continue

		var cell_value: Variant = _cell_from_bottom(node.position)
		if kind == "F":
			var goal_reported: Vector2i = cell_value if cell_value is Vector2i else approx
			goal_nodes.append({"label": child_label, "cell": goal_reported})
		if cell_value == null:
			errors.append("%s at (%d, %d): entity is not on a tile cell (position %s)" % [
				child_label, approx.x, approx.y, str(node.position)])
			continue
		_place(grid, occupied, size, cell_value, kind, child_label, errors)

	if goal_nodes.size() != 1:
		_report_count(goal_nodes, "Goal", entities_label, errors)
	if castle_nodes.size() != 1:
		_report_count(castle_nodes, "Castle", entities_label, errors)
	_collect_platform_targets(platforms, grid, occupied, size, errors)


## Legend character of an ItemBlock from its (content, hidden) pair:
## '?', 'M', '1', '*' or 'h' (content "coin", hidden true). Any other pair is
## not expressible in the map legend and is reported as an error.
static func _item_block_kind(node: Node, label: String, approx: Vector2i, errors: PackedStringArray) -> String:
	var content_value: Variant = node.get("content")
	if not (content_value is String) or not ITEM_CONTENTS.has(String(content_value)):
		errors.append("%s at (%d, %d): ItemBlock.content must be one of \"coin\", \"mushroom\", \"one_up\", \"star\", got %s" % [
			label, approx.x, approx.y, str(content_value)])
		return ""
	var content := String(content_value)
	var hidden := false
	if _has_property(node, "hidden"):
		var hidden_value: Variant = node.get("hidden")
		if not (hidden_value is bool):
			errors.append("%s at (%d, %d): ItemBlock.hidden must be a bool, got %s" % [
				label, approx.x, approx.y, str(hidden_value)])
			return ""
		hidden = bool(hidden_value)
	if hidden:
		if content != "coin":
			errors.append("%s at (%d, %d): hidden ItemBlock can only hold \"coin\" (legend 'h'), got content \"%s\"" % [
				label, approx.x, approx.y, content])
			return ""
		return "h"
	match content:
		"coin":
			return "?"
		"mushroom":
			return "M"
		"one_up":
			return "1"
		"star":
			return "*"
	return ""


## End cell a MovingPlatform reaches, derived from its target_offset. The
## offset must be a whole number of cells and the cell must be inside the map.
static func _moving_platform_target(node: Node, start: Vector2i, label: String, size: Vector2i, errors: PackedStringArray) -> Variant:
	if not _has_property(node, "target_offset"):
		errors.append("%s at (%d, %d): MovingPlatform has no target_offset property" % [label, start.x, start.y])
		return null
	var offset_value: Variant = node.get("target_offset")
	if not (offset_value is Vector2):
		errors.append("%s at (%d, %d): MovingPlatform.target_offset must be a Vector2, got %s" % [
			label, start.x, start.y, str(offset_value)])
		return null
	var offset: Vector2 = offset_value
	var cells := offset / float(TILE)
	if absf(cells.x - round(cells.x)) > EPS or absf(cells.y - round(cells.y)) > EPS:
		errors.append("%s at (%d, %d): MovingPlatform.target_offset %s is not a whole number of %dpx cells" % [
			label, start.x, start.y, str(offset), TILE])
		return null
	var end := start + Vector2i(int(round(cells.x)), int(round(cells.y)))
	if end.x < 0 or end.y < 0 or end.x >= size.x or end.y >= size.y:
		errors.append("%s at (%d, %d): MovingPlatform target cell (%d, %d) is outside the %dx%d map" % [
			label, start.x, start.y, end.x, end.y, size.x, size.y])
		return null
	return end


## Writes each platform's '>' target marker and checks that the map pairing rule
## (nearest '>' to the right on the same row, else nearest '>' below in the same
## column) pairs every platform with the target it actually reaches.
static func _collect_platform_targets(platforms: Array[Dictionary], grid: Array, occupied: Dictionary, size: Vector2i, errors: PackedStringArray) -> void:
	if platforms.is_empty():
		return
	platforms.sort_custom(_platform_sort)
	var placed: Array[Dictionary] = []
	for info in platforms:
		var start: Vector2i = info["start"]
		var end: Vector2i = info["end"]
		var label: String = info["label"]
		if end == start:
			errors.append("%s at (%d, %d): MovingPlatform target cell is its own start cell" % [label, start.x, start.y])
			continue
		if _place(grid, occupied, size, end, ">", label, errors):
			placed.append(info)
	var markers: Array[Vector2i] = []
	for info in placed:
		var end_cell: Vector2i = info["end"]
		markers.append(end_cell)
	for info in placed:
		var start: Vector2i = info["start"]
		var end: Vector2i = info["end"]
		var label: String = info["label"]
		var paired: Variant = null
		var best := 1 << 30
		for marker in markers:
			if marker.y == start.y and marker.x > start.x and marker.x < best:
				best = marker.x
				paired = marker
		if paired == null:
			best = 1 << 30
			for marker in markers:
				if marker.x == start.x and marker.y > start.y and marker.y < best:
					best = marker.y
					paired = marker
		if paired == null:
			errors.append("%s at (%d, %d): MovingPlatform target '>' at (%d, %d) is neither to the right on the same row nor below in the same column" % [
				label, start.x, start.y, end.x, end.y])
			continue
		var paired_cell: Vector2i = paired
		if paired_cell != end:
			errors.append("%s at (%d, %d): the pairing rule pairs this MovingPlatform with the '>' at (%d, %d), not its own target (%d, %d)" % [
				label, start.x, start.y, paired_cell.x, paired_cell.y, end.x, end.y])


static func _platform_sort(a: Dictionary, b: Dictionary) -> bool:
	var a_cell: Vector2i = a["start"]
	var b_cell: Vector2i = b["start"]
	return _cell_sort(a_cell, b_cell)


static func _report_count(nodes: Array[Dictionary], kind: String, entities_label: String, errors: PackedStringArray) -> void:
	if nodes.is_empty():
		errors.append("%s at (-1, -1): expected exactly 1 %s, found 0" % [entities_label, kind])
		return
	for info in nodes:
		var cell: Vector2i = info["cell"]
		errors.append("%s at (%d, %d): expected exactly 1 %s, found %d" % [
			info["label"], cell.x, cell.y, kind, nodes.size()])


static func _collect_start(root: Node, grid: Array, occupied: Dictionary, size: Vector2i, errors: PackedStringArray) -> void:
	var starts: Array[Marker2D] = []
	for child in root.get_children():
		if child is Marker2D and _is_start_name(String(child.name)):
			starts.append(child as Marker2D)
	if starts.size() != 1:
		if starts.is_empty():
			errors.append("Start at (-1, -1): expected exactly 1 Start marker, found 0")
		else:
			for start_node in starts:
				var start_label := _relative_path(root, start_node)
				var approx := _approx_cell(start_node.position)
				errors.append("%s at (%d, %d): expected exactly 1 Start marker, found %d" % [
					start_label, approx.x, approx.y, starts.size()])
		return
	var start := starts[0]
	var start_label := _relative_path(root, start)
	var cell_value: Variant = _cell_from_bottom(start.position)
	if cell_value == null:
		var approx := _approx_cell(start.position)
		errors.append("%s at (%d, %d): Start is not on a tile cell (position %s)" % [
			start_label, approx.x, approx.y, str(start.position)])
		return
	_place(grid, occupied, size, cell_value, "S", start_label, errors)


static func _place_pipe(node: Node2D, label: String, _approx: Vector2i, grid: Array, occupied: Dictionary, size: Vector2i, errors: PackedStringArray) -> void:
	if not _has_property(node, "pipe_height_tiles"):
		var anchor := _pipe_cell(node, 1)
		errors.append("%s at (%d, %d): Pipe has no pipe_height_tiles property" % [label, anchor.x, anchor.y])
		return
	var height_value: Variant = node.get("pipe_height_tiles")
	var reported := _pipe_cell(node, int(height_value) if height_value is int else 0)
	if not (height_value is int) or int(height_value) < 1 or int(height_value) > 3:
		errors.append("%s at (%d, %d): pipe_height_tiles must be in 1..3, got %s" % [
			label, reported.x, reported.y, str(height_value)])
		return
	var height := int(height_value)
	if absf(node.position.y - float(GROUND_ROW * TILE)) > EPS:
		errors.append("%s at (%d, %d): Pipe is not on the ground row %d (position %s)" % [
			label, reported.x, reported.y, GROUND_ROW, str(node.position)])
		return
	var column_value := (node.position.x - float(TILE)) / float(TILE)
	if absf(column_value - round(column_value)) > EPS:
		errors.append("%s at (%d, %d): Pipe is not on a tile column (position %s)" % [
			label, reported.x, reported.y, str(node.position)])
		return
	var cell := Vector2i(int(round(column_value)), GROUND_ROW - height)
	if cell.x < 0 or cell.x + 1 >= size.x or cell.y < 0 or GROUND_ROW > size.y:
		errors.append("%s at (%d, %d): Pipe covers cells outside the %dx%d map" % [
			label, cell.x, cell.y, size.x, size.y])
		return
	# A pipe also covers its second column, so its 2xheight body is reserved as
	# one unit: nothing else (tile or entity) may sit inside it.
	var blocked := Vector2i(-1, -1)
	for y in range(cell.y, GROUND_ROW):
		for x in range(cell.x, cell.x + 2):
			var footprint := Vector2i(x, y)
			if occupied.has(footprint):
				blocked = footprint
				break
		if blocked.x >= 0:
			break
	if blocked.x >= 0:
		errors.append("%s at (%d, %d): cell already holds %s, cannot place 'P'" % [
			label, blocked.x, blocked.y, occupied[blocked]])
		return
	var reservation := "'P' from %s" % label
	for y in range(cell.y, GROUND_ROW):
		for x in range(cell.x, cell.x + 2):
			occupied[Vector2i(x, y)] = reservation
	grid[cell.y][cell.x] = "P"


## Marker cell a pipe claims: its sprite sits on the right edge of that cell and
## rises pipe_height_tiles rows above the ground row.
static func _pipe_cell(node: Node2D, height: int) -> Vector2i:
	return Vector2i(
		int(round((node.position.x - float(TILE)) / float(TILE))),
		GROUND_ROW - height
	)


static func _place_castle(node: Node2D, label: String, approx: Vector2i, grid: Array, occupied: Dictionary, size: Vector2i, errors: PackedStringArray) -> Variant:
	if absf(node.position.y - float(GROUND_ROW * TILE)) > EPS:
		errors.append("%s at (%d, %d): Castle is not on the ground row %d (position %s)" % [
			label, approx.x, approx.y, GROUND_ROW, str(node.position)])
		return null
	var column_value := (node.position.x - float(TILE) * 0.5) / float(TILE)
	if absf(column_value - round(column_value)) > EPS:
		errors.append("%s at (%d, %d): Castle is not on a tile column (position %s)" % [
			label, approx.x, approx.y, str(node.position)])
		return null
	var cell := Vector2i(int(round(column_value)), GROUND_ROW - 1)
	_place(grid, occupied, size, cell, "T", label, errors)
	return cell


static func _place(grid: Array, occupied: Dictionary, size: Vector2i, cell: Vector2i, ch: String, label: String, errors: PackedStringArray) -> bool:
	if cell.x < 0 or cell.y < 0 or cell.x >= size.x or cell.y >= size.y:
		errors.append("%s at (%d, %d): cell is outside the %dx%d map" % [label, cell.x, cell.y, size.x, size.y])
		return false
	if occupied.has(cell):
		errors.append("%s at (%d, %d): cell already holds %s, cannot place '%s'" % [
			label, cell.x, cell.y, occupied[cell], ch])
		return false
	occupied[cell] = "'%s' from %s" % [ch, label]
	grid[cell.y][cell.x] = ch
	return true


static func _entity_kind(node: Node) -> String:
	var scene_path := String(node.scene_file_path)
	if SCENE_CHARS.has(scene_path):
		return SCENE_CHARS[scene_path]
	# Fallback for nodes that lost their scene_file_path but kept their group.
	if node.is_in_group("coins"):
		return "C"
	if node.is_in_group("goal"):
		return "F"
	if node.is_in_group("checkpoints"):
		return "H"
	if node.is_in_group("blocks"):
		if _has_property(node, "content") and node.get("content") is String:
			return "?"
		var block_script := _script_path(node)
		if block_script.ends_with("brick_block.gd"):
			return "b"
		if block_script.ends_with("coin_brick.gd"):
			return "o"
		if block_script.ends_with("spring.gd"):
			return "w"
		if block_script.ends_with("spike.gd"):
			return "n"
		if block_script.ends_with("moving_platform.gd"):
			return "m"
		return ""
	if node.is_in_group("enemies"):
		if _has_property(node, "walk_sheet_path"):
			var sheet: Variant = node.get("walk_sheet_path")
			if sheet is String:
				if String(sheet).ends_with("goomba_walk.png"):
					return "G"
				if String(sheet).ends_with("koopa_walk.png"):
					return "K"
		return ""
	if node.is_in_group("decor") and node is Sprite2D:
		var texture := (node as Sprite2D).texture
		if texture != null and texture.resource_path.ends_with("castle.png"):
			return "T"
	return ""


static func _describe_type(node: Node) -> String:
	var scene_path := String(node.scene_file_path)
	if scene_path != "":
		return scene_path
	var script_path := _script_path(node)
	if script_path != "":
		return "%s (%s)" % [node.get_class(), script_path]
	return node.get_class()


static func _script_path(node: Node) -> String:
	var script: Variant = node.get_script()
	if script is Script:
		return String((script as Script).resource_path)
	return ""


static func _has_property(node: Object, property: String) -> bool:
	for info in node.get_property_list():
		if String(info.get("name", "")) == property:
			return true
	return false


static func _is_start_name(node_name: String) -> bool:
	if node_name == "Start":
		return true
	if not node_name.begins_with("Start") or node_name.length() == "Start".length():
		return false
	var suffix := node_name.substr("Start".length())
	return suffix.is_valid_int()


## Cell whose bottom-centre the entity sits on, or null when the position is
## not exactly on one.
static func _cell_from_bottom(position: Vector2) -> Variant:
	var cell := _approx_cell(position)
	var expected := _cell_bottom(cell)
	if absf(position.x - expected.x) > EPS or absf(position.y - expected.y) > EPS:
		return null
	return cell


static func _cell_bottom(cell: Vector2i) -> Vector2:
	return Vector2(cell.x * TILE + TILE * 0.5, (cell.y + 1) * TILE)


static func _approx_cell(position: Vector2) -> Vector2i:
	return Vector2i(
		int(round((position.x - TILE * 0.5) / TILE)),
		int(round(position.y / TILE)) - 1
	)


static func _cell_sort(a: Vector2i, b: Vector2i) -> bool:
	if a.y != b.y:
		return a.y < b.y
	return a.x < b.x


static func _make_grid(size: Vector2i) -> Array:
	var grid: Array = []
	for y in size.y:
		var row: Array = []
		row.resize(size.x)
		row.fill(MAP_EMPTY)
		grid.append(row)
	return grid


static func _relative_path(root: Node, node: Node) -> String:
	var parts := PackedStringArray()
	var current: Node = node
	while current != null and current != root:
		parts.append(String(current.name))
		current = current.get_parent()
	parts.reverse()
	if parts.is_empty():
		return _label(root)
	return "/".join(parts)


static func _label(root: Node) -> String:
	var node_name := String(root.name)
	return node_name if node_name != "" else "."
