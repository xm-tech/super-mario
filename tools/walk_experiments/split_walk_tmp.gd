extends SceneTree
func _initialize() -> void:
	var img := Image.load_from_file("res://assets/sprites/player_walk.png")
	for i in 4:
		var cell := img.get_region(Rect2i(i * 64, 0, 64, 112))
		cell.resize(512, 896, Image.INTERPOLATE_NEAREST)
		cell.save_png("res://art/captures/walk_f%d_8x.png" % (i + 1))
		# alpha bbox in the native 64x112 cell
		var used := cell.get_used_rect()
		print("frame %d used=%s" % [i + 1, used])
	print("done")
	quit(0)
