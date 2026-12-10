extends SceneTree
const HEAD_H := 40
func _initialize() -> void:
	var img := Image.load_from_file("res://assets/sprites/player_walk.png")
	var base := img.get_region(Rect2i(0, 0, 64, 112))
	base.flip_x()
	var opp := base.duplicate()
	opp.flip_x()
	opp.blit_rect(base.get_region(Rect2i(0, 0, 64, HEAD_H)), Rect2i(0, 0, 64, HEAD_H), Vector2i(0, 0))
	var out := Image.create(128, 112, false, Image.FORMAT_RGBA8)
	out.blit_rect(base, Rect2i(0, 0, 64, 112), Vector2i(0, 0))
	out.blit_rect(opp, Rect2i(0, 0, 64, 112), Vector2i(64, 0))
	# crop lower 50 px for detail
	var legs := out.get_region(Rect2i(0, 62, 128, 50))
	legs.resize(128*12, 50*12, Image.INTERPOLATE_NEAREST)
	legs.save_png("res://art/captures/walk_pair_legs_12x.png")
	print("saved")
	quit(0)
