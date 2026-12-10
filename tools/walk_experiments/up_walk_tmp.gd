extends SceneTree
func _initialize() -> void:
	for n in ["player_idle", "player_jump", "player_hurt"]:
		var img := Image.load_from_file("res://assets/sprites/%s.png" % n)
		img.resize(img.get_width() * 4, img.get_height() * 4, Image.INTERPOLATE_NEAREST)
		img.save_png("res://art/captures/%s_4x.png" % n)
	print("saved")
	quit(0)
