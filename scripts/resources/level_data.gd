class_name LevelData
extends RefCounted
## Parsed ASCII level map. See tools/gen_levels.py for the legend and layout.

const TILE_SIZE := 64
const GROUND_ROW := 15

const TILE_CHARS := "XD=B"
const SOLID_CHARS := "XD=B"
## Empty cells are written as this character in the map files, so a row never
## starts or ends with whitespace and no editor can reformat it.
const EMPTY_CHAR := "."
## In memory an empty cell is a space. Legacy maps that used spaces on disk load
## unchanged, so nothing downstream has to know which format a map arrived in.
const LEGACY_EMPTY_CHAR := " "
## Tab stop used when a map arrives with tabs instead of leading spaces.
const TAB_WIDTH := 4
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
	parse_text(file.get_as_text(), path)
	return OK


## Parses a map. The map is indexed by character, so the leading cells of a row
## are data: an editor that turned them into tabs would shift every indented row
## to the left and silently move every object in the level. Maps are therefore
## written with an explicit empty character (EMPTY_CHAR) and no whitespace at
## all, which gives an editor nothing to reformat. As a safety net for maps
## written in the older format, tabs are still expanded back to tab stops with
## a warning, and every empty character is normalised to a space.
func parse_text(text: String, source: String = "") -> void:
	var tabs := text.count("\t")
	if tabs > 0:
		push_warning(
			"LevelData: %s contains %d TAB characters; expanding them with tab stops of %d. "
			% [source if source != "" else "map", tabs, TAB_WIDTH]
			+ "Regenerate it with tools/gen_levels.py to get the map back to its canonical form."
		)
		text = _expand_tabs(text)
	# A canonical map has no whitespace at all and a legacy one has spaces but
	# no EMPTY_CHAR. Both means something inserted whitespace into a canonical
	# map, which shifts every row it touches by one column per character.
	if text.contains(EMPTY_CHAR) and text.contains(LEGACY_EMPTY_CHAR):
		push_warning(
			"LevelData: %s mixes '%s' and space as empty cells; a row with leading whitespace is "
			% [source if source != "" else "map", EMPTY_CHAR]
			+ "shifted at runtime. Regenerate it with tools/gen_levels.py."
		)
	_rows = PackedStringArray()
	for line in text.split("\n"):
		_rows.append(line.rstrip("\r").replace(EMPTY_CHAR, LEGACY_EMPTY_CHAR))
	while not _rows.is_empty() and _rows[_rows.size() - 1].strip_edges().is_empty():
		_rows.remove_at(_rows.size() - 1)
	height = _rows.size()
	width = 0
	for row in _rows:
		width = maxi(width, row.length())


static func _expand_tabs(text: String) -> String:
	var out := ""
	var column := 0
	for i in text.length():
		var ch := text[i]
		if ch == "\t":
			var fill := TAB_WIDTH - (column % TAB_WIDTH)
			out += " ".repeat(fill)
			column += fill
		elif ch == "\n":
			out += ch
			column = 0
		else:
			out += ch
			column += 1
	return out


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
