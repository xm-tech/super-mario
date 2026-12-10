extends Node
## Verifies the walk sheet contract and that all four frames share one head.
const PLAYER := "res://scenes/entities/player.tscn"

func _ready() -> void:
	var packed: PackedScene = load(PLAYER)
	assert(packed != null, "player scene must load")
	var player := packed.instantiate()
	add_child(player)
	await get_tree().process_frame
	var sprite: AnimatedSprite2D = player.get_node("Sprite")
	var frames := sprite.sprite_frames
	assert(frames.has_animation("walk"), "walk animation missing")
	assert(frames.get_frame_count("walk") == 4, "walk must have 4 frames")
	assert(frames.get_animation_speed("walk") >= 10.0, "walk should animate at 10+ fps")
	var sheet: Texture2D = null
	for i in 4:
		var tex := frames.get_frame_texture("walk", i)
		assert(tex is AtlasTexture, "walk frame %d must be an AtlasTexture" % i)
		var atlas := tex as AtlasTexture
		assert(atlas.region.size == Vector2(64, 112), "walk frame %d must be 64x112" % i)
		if sheet == null:
			sheet = atlas.atlas
		assert(atlas.atlas == sheet, "all frames must share one sheet")
	assert(sheet.get_width() == 256 and sheet.get_height() == 112, "walk sheet must be 256x112")
	var img := sheet.get_image()
	var head := img.get_region(Rect2i(0, 0, 64, 30))
	for i in range(1, 4):
		var other := img.get_region(Rect2i(i * 64, 0, 64, 30))
		assert(other.get_data() == head.get_data(), "frame %d head differs (head must stay locked)" % i)
	player.set_physics_process(false)
	sprite.play("walk")
	await get_tree().create_timer(0.25).timeout
	assert(sprite.frame != 0, "walk animation did not advance (is it playing?)")
	print("WALK ANIM OK frames=4 size=256x112 head_locked=true playing=true")
	get_tree().quit(0)
