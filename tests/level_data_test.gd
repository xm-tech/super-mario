extends Node
## Level data regression test. Guards the mistakes that silently broke the levels
## before: tab characters in the ASCII maps, and objects that end up somewhere
## other than the cell the map puts them in.
## Run: godot --headless --path . tests/level_data_test.tscn

const TILE := 64
const GROUND_ROW := 15

var failures := 0


func _ready() -> void:
	for index in [1, 2]:
		await _check_map(index)
	print("LEVEL_DATA failures=%d" % failures)
	get_tree().quit(1 if failures > 0 else 0)


func _check(index: int, condition: bool, label: String) -> void:
	if condition:
		print("PASS %s" % label)
	else:
		failures += 1
		print("FAIL %s" % label)


func _check_map(index: int) -> void:
	var path := "res://resources/levels/level_%d.txt" % index
	var raw := FileAccess.get_file_as_string(path)
	_check(index, not raw.contains("\t"), "L%d no tab characters" % index)

	var data := LevelData.new()
	_check(index, data.load_level(index) == OK, "L%d map loads" % index)
	_check(index, data.height == 20, "L%d has 20 rows (got %d)" % [index, data.height])
	_check(index, data.width >= 180, "L%d is at least 180 columns (got %d)" % [index, data.width])

	var counts := {}
	for y in data.height:
		for x in data.width:
			var ch := data.char_at(x, y)
			if ch != " ":
				counts[ch] = counts.get(ch, 0) + 1
	_check(index, counts.get("S", 0) == 1, "L%d has exactly one start" % index)
	_check(index, counts.get("F", 0) == 1, "L%d has exactly one goal" % index)
	_check(index, counts.get("T", 0) == 1, "L%d has exactly one castle" % index)
	_check(index, counts.get("H", 0) == 2, "L%d has two checkpoints" % index)
	_check(index, counts.get("M", 0) >= 1, "L%d has a mushroom block" % index)
	_check(index, counts.get("P", 0) >= 2, "L%d has pipes" % index)

	# an enemy with nothing under it drops out of the level at once. Tiles and
	# entity blocks (?/M/b) both hold an enemy up; LevelData only counts tiles.
	var floating := 0
	for y in data.height:
		for x in data.width:
			if data.char_at(x, y) in "GK" and not ("XD=B?Mb".contains(data.char_at(x, y + 1))):
				floating += 1
				print("  enemy at (%d,%d) has no ground below it" % [x, y])
	_check(index, floating == 0, "L%d has no enemy without ground" % index)

	# boot the real scene and make sure the runtime matches the map
	GameState.level_index = index
	GameState.checkpoint_active = false
	GameState.checkpoint_x = -1.0
	var level: Node2D = load("res://scenes/levels/level.tscn").instantiate()
	add_child(level)
	await get_tree().physics_frame
	await get_tree().physics_frame

	var player: Player = level.get("player")
	_check(index, player != null, "L%d spawns a player" % index)
	if player != null:
		var surface := data.surface_row(int(player.global_position.x / TILE))
		_check(index, absf(player.global_position.y - (surface * TILE - 1.0)) < 4.0,
			"L%d player stands on the ground (feet %.1f, surface %d)" % [index, player.global_position.y, surface])

	# coins must sit in the cell the map gives them: the bob animation used to
	# drag every coin to y = 0 because it anchored before the level positioned it
	var wrong := 0
	var coin_count := 0
	for child in level.get_node("Entities").get_children():
		if not child.is_in_group("coins"):
			continue
		coin_count += 1
		var cell_x := int(round((child.global_position.x - TILE * 0.5) / TILE))
		var cell_y := int(round((child.global_position.y - TILE) / TILE))
		var expected_y := (cell_y + 1) * TILE
		if data.char_at(cell_x, cell_y) != "C" or absf(child.global_position.y - expected_y) > 8.0:
			wrong += 1
			print("  coin at %s is not in a 'C' cell (cell %d,%d)" % [child.global_position, cell_x, cell_y])
	_check(index, coin_count == counts.get("C", 0), "L%d spawned every coin (%d/%d)" % [index, coin_count, counts.get("C", 0)])
	_check(index, wrong == 0, "L%d coins sit in their map cell" % index)

	# an editor that turns the leading spaces into tabs must not be able to break
	# the level: LevelData expands tabs back to tab stops, so the grid stays the same
	var tabbed := _to_tabs(raw)
	_check(index, tabbed.count("\t") > 0, "L%d tab-indented copy really contains tabs (%d)" % [index, tabbed.count("\t")])
	var tabbed_data := LevelData.new()
	tabbed_data.parse_text(tabbed, "tabbed copy of level %d" % index)
	var same := tabbed_data.height == data.height and tabbed_data.width == data.width
	for y in data.height:
		for x in data.width:
			if tabbed_data.char_at(x, y) != data.char_at(x, y):
				same = false
	_check(index, same, "L%d parses a tab-indented copy to the same grid" % index)

	level.queue_free()
	await get_tree().physics_frame


func _to_tabs(text: String) -> String:
	var out := PackedStringArray()
	for line in text.split("\n"):
		var indent := 0
		while indent < line.length() and line[indent] == " ":
			indent += 1
		out.append("\t".repeat(int(indent / 4.0)) + " ".repeat(indent % 4) + line.substr(indent))
	return "\n".join(out)
