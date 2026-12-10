class_name LevelData
extends RefCounted
## Parsed ASCII level map. See tools/gen_levels.py for the legend and layout.

const TILE_SIZE := 64
const GROUND_ROW := 15

const TILE_CHARS := "XD=B"
const SOLID_CHARS := "XD=B"
const LEVEL_PATHS := {
	1: "res://resources/levels/level_1.txt",
	2: "res://resources/levels/level_2.txt",
}

var width := 0
var height := 0
var _rows: PackedStringArray = PackedStringArray()


func load_level(index: int) -> Error:
	var path: String = LEVEL_PATHS.get(index, LEVEL_PATHS[1])
	var file := FileAccess.open(path, FileAccess.READ)
	if file == null:
		push_error("LevelData: could not open %s" % path)
		return ERR_FILE_CANT_OPEN
	var text := file.get_as_text()
	_rows = PackedStringArray()
	for line in text.split("\n"):
		_rows.append(line.rstrip("\r"))
	while not _rows.is_empty() and _rows[_rows.size() - 1].strip_edges().is_empty():
		_rows.remove_at(_rows.size() - 1)
	height = _rows.size()
	width = 0
	for row in _rows:
		width = maxi(width, row.length())
	return OK


func char_at(x: int, y: int) -> String:
	if x < 0 or y < 0 or y >= _rows.size():
		return " "
	var row := _rows[y]
	if x >= row.length():
		return " "
	return row[x]


func find_all(character: String) -> Array[Vector2i]:
	var found: Array[Vector2i] = []
	for y in _rows.size():
		var row := _rows[y]
		var start := 0
		while true:
			var index := row.find(character, start)
			if index < 0:
				break
			found.append(Vector2i(index, y))
			start = index + 1
	return found


static func is_solid(character: String) -> bool:
	return SOLID_CHARS.contains(character)


func is_solid_cell(x: int, y: int) -> bool:
	return is_solid(char_at(x, y))


func surface_row(x: int) -> int:
	var safe_x := clampi(x, 0, maxi(width - 1, 0))
	for y in height:
		if is_solid_cell(safe_x, y):
			return y
	return GROUND_ROW


func pixel_width() -> float:
	return float(width * TILE_SIZE)


func pixel_height() -> float:
	return float(height * TILE_SIZE)
