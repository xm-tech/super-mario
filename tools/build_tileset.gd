extends SceneTree
## Builds the shared terrain TileSet used by every baked level scene.
## Same atlas mapping and full-cell collision the levels used to build at runtime.
## Run: godot --headless --path . --script res://tools/build_tileset.gd

const OUTPUT_PATH := "res://resources/tiles/terrain_tileset.tres"
const ATLAS_TEXTURE_PATH := "res://assets/tiles/atlas_terrain.png"
const TILE := 64

## Atlas coordinates of every terrain character in the map legend.
const ATLAS_MAP := {
	"X": Vector2i(0, 0),
	"D": Vector2i(1, 0),
	"B": Vector2i(0, 1),
	"=": Vector2i(1, 1),
}


func _init() -> void:
	var err := _build()
	if err != OK:
		printerr("build_tileset: failed (%s)" % error_string(err))
		quit(1)
		return
	print("build_tileset: wrote %s" % OUTPUT_PATH)
	quit(0)


func _build() -> Error:
	var tile_set := TileSet.new()
	tile_set.tile_size = Vector2i(TILE, TILE)
	tile_set.add_physics_layer()
	var physics_layer := tile_set.get_physics_layers_count() - 1
	tile_set.set_physics_layer_collision_layer(physics_layer, 1)
	tile_set.set_physics_layer_collision_mask(physics_layer, 0)

	var texture := load(ATLAS_TEXTURE_PATH) as Texture2D
	if texture == null:
		printerr("build_tileset: missing texture %s" % ATLAS_TEXTURE_PATH)
		return ERR_FILE_NOT_FOUND

	var atlas := TileSetAtlasSource.new()
	atlas.texture = texture
	atlas.texture_region_size = Vector2i(TILE, TILE)
	for coord: Vector2i in ATLAS_MAP.values():
		atlas.create_tile(coord)
	tile_set.add_source(atlas, 0)

	var polygon := PackedVector2Array([
		Vector2(-TILE * 0.5, -TILE * 0.5),
		Vector2(TILE * 0.5, -TILE * 0.5),
		Vector2(TILE * 0.5, TILE * 0.5),
		Vector2(-TILE * 0.5, TILE * 0.5),
	])
	for coord: Vector2i in ATLAS_MAP.values():
		var tile_data := atlas.get_tile_data(coord, 0)
		tile_data.add_collision_polygon(0)
		tile_data.set_collision_polygon_points(0, 0, polygon)

	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(OUTPUT_PATH.get_base_dir()))
	return ResourceSaver.save(tile_set, OUTPUT_PATH)
