extends Node
## Level data regression test. Guards the mistakes that silently broke the levels
## before: tab characters in the ASCII maps, and objects that end up somewhere
## other than the cell the map puts them in. It also guards the baked level
## scenes: exporting a scene must reproduce its map file byte for byte, and the
## physics constants the level tools read must match the runtime.
## Run: godot --headless --path . tests/level_data_test.tscn

const TILE := 64
const GROUND_ROW := 15
const PHYSICS_CONSTANTS_PATH := "res://resources/levels/physics_constants.json"
const SPRING_SCRIPT_PATH := "res://scripts/blocks/spring.gd"
const SPRING_VELOCITY_NAME := "SPRING_VELOCITY"
const LEGEND_SAMPLE_PATH := "res://.tmp/level_data_test_legend.txt"
const LEGEND_SAMPLE_WIDTH := 24
const LEGEND_SAMPLE_HEIGHT := 20

## Every character a map may hold besides the empty cell (contract section 2).
## Any other character in a map is an error.
const KNOWN_CHARS := "XD=B?M1*hboPwmn>GKLCJSHFT"
## Characters a walking enemy may stand on: terrain tiles, solid blocks and
## springs. The moving-platform end marker '>' is not a surface.
const ENEMY_SUPPORT_CHARS := "XD=B?M1*bohw"

## Every key of physics_constants.json and the runtime constant it mirrors.
const PHYSICS_CONSTANTS := {
	"walk_speed": Player.WALK_SPEED,
	"run_speed": Player.RUN_SPEED,
	"ground_accel": Player.GROUND_ACCEL,
	"air_accel": Player.AIR_ACCEL,
	"friction": Player.FRICTION,
	"jump_velocity": Player.JUMP_VELOCITY,
	"gravity": Player.GRAVITY,
	"max_fall": Player.MAX_FALL,
	"coyote_time": Player.COYOTE_TIME,
	"jump_buffer": Player.JUMP_BUFFER,
	"body_width": Player.BODY_WIDTH,
	"body_height_small": Player.SMALL_HEIGHT,
	"body_height_big": Player.BIG_HEIGHT,
	"tile": LevelData.TILE_SIZE,
	"ground_row": LevelData.GROUND_ROW,
	"death_y": Level.DEATH_Y,
}

var failures := 0


func _ready() -> void:
	_check_known_chars()
	_check_physics_constants()
	_check_spring_velocity()
	_check_new_legend_parsing()
	for index in _level_indices():
		await _check_map(index)
	print("LEVEL_DATA failures=%d" % failures)
	get_tree().quit(1 if failures > 0 else 0)


func _check(index: int, condition: bool, label: String) -> void:
	if condition:
		print("PASS %s" % label)
	else:
		failures += 1
		print("FAIL %s" % label)


func _check_global(condition: bool, label: String) -> void:
	if condition:
		print("PASS %s" % label)
	else:
		failures += 1
		print("FAIL %s" % label)


func _check_known_chars() -> void:
	_check_global(KNOWN_CHARS == "XD=B?M1*hboPwmn>GKLCJSHFT", "KNOWN_CHARS matches the contract legend")
	_check_global(not KNOWN_CHARS.contains("Z") and not KNOWN_CHARS.contains(" "),
		"KNOWN_CHARS stays a closed set of legend characters")


## physics_constants.json mirrors SPRING_VELOCITY from the spring script. The
## spring script may not exist yet while the element agents are still working,
## so skip (do not fail) until it does.
func _check_spring_velocity() -> void:
	if not ResourceLoader.exists(SPRING_SCRIPT_PATH):
		print("SKIP spring_velocity check (%s does not exist yet)" % SPRING_SCRIPT_PATH)
		return
	var spring_script := load(SPRING_SCRIPT_PATH) as Script
	_check_global(spring_script != null, "spring script %s loads" % SPRING_SCRIPT_PATH)
	if spring_script == null:
		return
	var script_constants: Dictionary = spring_script.get_script_constant_map()
	if not script_constants.has(SPRING_VELOCITY_NAME):
		_check_global(false, "spring.gd exposes %s" % SPRING_VELOCITY_NAME)
		return
	var want := float(script_constants[SPRING_VELOCITY_NAME])

	var raw := FileAccess.get_file_as_string(PHYSICS_CONSTANTS_PATH)
	var parsed: Variant = JSON.parse_string(raw)
	if not (parsed is Dictionary):
		_check_global(false, "physics constants file parses as a JSON object (for spring_velocity)")
		return
	var constants: Dictionary = parsed
	if not constants.has("spring_velocity"):
		_check_global(false, "physics constant spring_velocity present")
		return
	var got: Variant = constants["spring_velocity"]
	var ok: bool = (got is float or got is int) and is_equal_approx(float(got), want)
	_check_global(ok, "physics constant spring_velocity matches spring.gd %s (json=%s runtime=%s)" % [
		SPRING_VELOCITY_NAME, str(got), str(want)])


## The new legend characters must parse at their exact cells, empty cells stay
## the in-memory empty char ('.' on disk), and an unknown character is caught.
func _check_new_legend_parsing() -> void:
	var sample := _legend_sample_text()
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path("res://.tmp"))
	var file := FileAccess.open(LEGEND_SAMPLE_PATH, FileAccess.WRITE)
	_check_global(file != null, "legend sample map writable (%s)" % LEGEND_SAMPLE_PATH)
	if file == null:
		return
	file.store_string(sample)
	file.close()
	var on_disk := FileAccess.get_file_as_string(LEGEND_SAMPLE_PATH)
	_check_global(on_disk == sample, "legend sample map survives a .tmp round-trip")

	var data := LevelData.new()
	data.parse_text(on_disk, LEGEND_SAMPLE_PATH)
	_check_global(data.height == LEGEND_SAMPLE_HEIGHT, "legend sample has %d rows (got %d)" % [LEGEND_SAMPLE_HEIGHT, data.height])
	_check_global(data.width == LEGEND_SAMPLE_WIDTH, "legend sample has %d columns (got %d)" % [LEGEND_SAMPLE_WIDTH, data.width])
	var expected := _legend_sample_cells()
	for cell: Vector2i in expected.keys():
		var want: String = expected[cell]
		var got := data.char_at(cell.x, cell.y)
		_check_global(got == want, "legend char '%s' parses at (%d, %d) (got '%s')" % [want, cell.x, cell.y, got])
	_check_global(data.char_at(0, 0) == " ", "legend sample empty cell is empty in memory ('.' -> ' ')")
	_check_global(data.char_at(7, 4) == " ", "an empty cell between legend chars stays empty")
	var platform_starts := data.find_all("m")
	_check_global(platform_starts.size() == 1 and platform_starts[0] == Vector2i(14, 4),
		"find_all('m') finds the moving platform start cell")
	var platform_ends := data.find_all(">")
	_check_global(platform_ends.size() == 1 and platform_ends[0] == Vector2i(20, 4),
		"find_all('>') finds the moving platform end marker cell")
	_check_global(_unknown_chars(data).is_empty(), "legend sample has no unknown characters")

	var bad := LevelData.new()
	bad.parse_text(sample.replace("1", "Z"), "unknown char sample")
	var unknown := _unknown_chars(bad)
	_check_global(unknown.size() == 1 and unknown[0] == "Z",
		"unknown character 'Z' is reported (got %s)" % str(unknown))


func _legend_sample_cells() -> Dictionary:
	return {
		Vector2i(2, 4): "1",
		Vector2i(4, 4): "*",
		Vector2i(6, 4): "h",
		Vector2i(8, 4): "o",
		Vector2i(10, 4): "w",
		Vector2i(12, 4): "n",
		Vector2i(14, 4): "m",
		Vector2i(20, 4): ">",
		Vector2i(22, 4): "L",
		Vector2i(3, 6): "J",
	}


func _legend_sample_text() -> String:
	var placements := _legend_sample_cells()
	var lines := PackedStringArray()
	for y in LEGEND_SAMPLE_HEIGHT:
		var row: Array = []
		row.resize(LEGEND_SAMPLE_WIDTH)
		row.fill(".")
		for cell: Vector2i in placements.keys():
			if cell.y == y:
				row[cell.x] = placements[cell]
		lines.append("".join(PackedStringArray(row)))
	# LevelData.parse_text() drops trailing all-empty rows, so the sample needs
	# a non-empty last row to keep its full height.
	lines[LEGEND_SAMPLE_HEIGHT - 1] = "X".repeat(LEGEND_SAMPLE_WIDTH)
	return "\n".join(lines) + "\n"


## Every map character outside the legend, in row-major order, unique.
func _unknown_chars(data: LevelData) -> PackedStringArray:
	var unknown := PackedStringArray()
	for y in data.height:
		for x in data.width:
			var ch := data.char_at(x, y)
			if ch != " " and not KNOWN_CHARS.contains(ch) and not unknown.has(ch):
				unknown.append(ch)
	return unknown


func _check_physics_constants() -> void:
	var raw := FileAccess.get_file_as_string(PHYSICS_CONSTANTS_PATH)
	_check_global(raw != "", "physics constants file %s readable" % PHYSICS_CONSTANTS_PATH)
	var parsed: Variant = JSON.parse_string(raw)
	_check_global(parsed is Dictionary, "physics constants file parses as a JSON object")
	if not (parsed is Dictionary):
		return
	var constants: Dictionary = parsed
	for key: String in PHYSICS_CONSTANTS.keys():
		if not constants.has(key):
			_check_global(false, "physics constant %s present" % key)
			continue
		var got: Variant = constants[key]
		var want: float = float(PHYSICS_CONSTANTS[key])
		var ok: bool = (got is float or got is int) and is_equal_approx(float(got), want)
		_check_global(ok, "physics constant %s matches runtime (json=%s runtime=%s)" % [key, str(got), str(want)])


func _check_map(index: int) -> void:
	var path := "res://resources/levels/level_%d.txt" % index
	var raw := FileAccess.get_file_as_string(path)
	_check(index, not raw.contains("\t"), "L%d no tab characters" % index)
	# An empty cell is written as '.', so the file has no whitespace at all and
	# no editor can turn a row's leading cells into indentation or trim its end.
	_check(index, not raw.contains(" "), "L%d no space characters" % index)

	var data := LevelData.new()
	_check(index, data.load_level(index) == OK, "L%d map loads" % index)
	_check(index, data.height == 20, "L%d has 20 rows (got %d)" % [index, data.height])
	_check(index, data.width >= 180, "L%d is at least 180 columns (got %d)" % [index, data.width])

	# every row is written at full width, so there is nothing to trim off the end
	var ragged := 0
	for line in raw.split("\n"):
		if line.length() > 0 and line.length() != data.width:
			ragged += 1
	_check(index, ragged == 0, "L%d every row is %d columns wide (%d ragged)" % [index, data.width, ragged])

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

	var unknown := _unknown_chars(data)
	_check(index, unknown.is_empty(), "L%d uses only known legend characters (unknown=%s)" % [index, str(unknown)])

	# an enemy with nothing under it drops out of the level at once. Tiles and
	# solid blocks both hold a walker up; flying enemies (L) do not need ground.
	# LevelData only counts tiles.
	var floating := 0
	for y in data.height:
		for x in data.width:
			if data.char_at(x, y) in "GKJ" and not (ENEMY_SUPPORT_CHARS.contains(data.char_at(x, y + 1))):
				floating += 1
				print("  enemy at (%d,%d) has no ground below it" % [x, y])
	_check(index, floating == 0, "L%d has no enemy without ground" % index)

	# The baked scene is what the game runs, so exporting it must reproduce the
	# checked-in map byte for byte. The export instance is never added to the
	# tree: no _ready() runs on it, and it is freed right after the export.
	var scene := load(GameState.level_scene_path(index)) as PackedScene
	_check(index, scene != null, "L%d level scene loads (%s)" % [index, GameState.level_scene_path(index)])
	if scene == null:
		return
	var baked: Node = scene.instantiate()
	var exported: Dictionary = LevelMapExport.build_text(baked)
	baked.free()
	var exported_text := String(exported.get("text", ""))
	_check(index, bool(exported.get("ok", false)),
		"L%d baked scene exports a map (errors=%s)" % [index, str(exported.get("errors", []))])
	_check(index, exported_text == raw,
		"L%d baked scene export matches the map file byte for byte (exported %d bytes, file %d bytes)" % [
			index, exported_text.to_utf8_buffer().size(), raw.to_utf8_buffer().size()])

	# boot the real scene and make sure the runtime matches the map
	GameState.level_index = index
	GameState.checkpoint_active = false
	GameState.checkpoint_x = -1.0
	var level: Node2D = scene.instantiate()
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

	# The older format (spaces for empty cells, rows stripped) and the tab
	# mangling an editor can still apply to it must keep loading to the same grid
	var legacy := _to_legacy(raw)
	_check(index, legacy.count(" ") > 0, "L%d legacy copy really uses spaces (%d)" % [index, legacy.count(" ")])
	var legacy_data := LevelData.new()
	legacy_data.parse_text(legacy, "legacy copy of level %d" % index)
	_check(index, _same_grid(legacy_data, data), "L%d parses a legacy space-indented copy to the same grid" % index)

	var tabbed := _to_tabs(legacy)
	_check(index, tabbed.count("\t") > 0, "L%d tab-indented copy really contains tabs (%d)" % [index, tabbed.count("\t")])
	var tabbed_data := LevelData.new()
	tabbed_data.parse_text(tabbed, "tabbed copy of level %d" % index)
	_check(index, _same_grid(tabbed_data, data), "L%d parses a tab-indented copy to the same grid" % index)

	level.queue_free()
	await get_tree().physics_frame


## Levels are discovered from the scene and map files, the same union the sync
## tool uses, so adding level_3 never needs a test edit.
func _level_indices() -> Array[int]:
	var indices := {}
	for dir_path in ["res://scenes/levels", "res://resources/levels"]:
		for file_name in DirAccess.get_files_at(dir_path):
			var lower := file_name.to_lower()
			if not lower.begins_with("level_"):
				continue
			var ext := lower.get_extension()
			if ext != "tscn" and ext != "txt":
				continue
			var stem := lower.trim_suffix("." + ext)
			var number := stem.substr("level_".length())
			if number.is_valid_int() and int(number) > 0:
				indices[int(number)] = true
	var sorted: Array[int] = []
	for key in indices.keys():
		sorted.append(int(key))
	sorted.sort()
	if sorted.is_empty():
		sorted.append(1)
		sorted.append(2)
	return sorted


func _same_grid(a: LevelData, b: LevelData) -> bool:
	if a.height != b.height or a.width != b.width:
		return false
	for y in b.height:
		for x in b.width:
			if a.char_at(x, y) != b.char_at(x, y):
				return false
	return true


## Rewrites a canonical map the way the older format wrote it: spaces for empty
## cells and every row stripped of trailing whitespace.
func _to_legacy(text: String) -> String:
	var out := PackedStringArray()
	for line in text.split("\n"):
		out.append(line.replace(".", " ").strip_edges(false, true))
	return "\n".join(out)


func _to_tabs(text: String) -> String:
	var out := PackedStringArray()
	for line in text.split("\n"):
		var indent := 0
		while indent < line.length() and line[indent] == " ":
			indent += 1
		out.append("\t".repeat(int(indent / 4.0)) + " ".repeat(indent % 4) + line.substr(indent))
	return "\n".join(out)
