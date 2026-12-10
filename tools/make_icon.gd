extends SceneTree
## Builds a crisp 512x512 app icon from the processed hero sprite.

func _initialize() -> void:
	var icon := Image.create(512, 512, false, Image.FORMAT_RGBA8)
	icon.fill(Color("4a9df8"))
	var ground := Image.create(512, 52, false, Image.FORMAT_RGBA8)
	ground.fill(Color("38b23c"))
	icon.blit_rect(ground, Rect2i(0, 0, 512, 52), Vector2i(0, 460))
	var spr := Image.load_from_file("res://assets/sprites/player_idle.png")
	if spr == null:
		push_error("icon: missing player_idle")
		quit(1)
		return
	spr.convert(Image.FORMAT_RGBA8)
	spr.resize(256, 448, Image.INTERPOLATE_NEAREST)
	icon.blend_rect(spr, Rect2i(0, 0, 256, 448), Vector2i(128, 20))
	icon.save_png("res://icon.png")
	print("ICON saved 512x512")
	quit(0)
