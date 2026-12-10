extends Node

const SHOTS := [
	["main_menu", "res://scenes/ui/main_menu.tscn"],
	["game_over", "res://scenes/ui/game_over.tscn"],
	["win", "res://scenes/ui/win_screen.tscn"],
]


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	call_deferred("_run")


func _run() -> void:
	GameState.score = 18350
	GameState.coins = 27
	GameState.level_index = 2
	for shot in SHOTS:
		var scene := load(shot[1]) as PackedScene
		var menu := scene.instantiate()
		add_child(menu)
		await get_tree().create_timer(0.8).timeout
		await RenderingServer.frame_post_draw
		var image := get_viewport().get_texture().get_image()
		var path := "res://art/captures/ui_%s.png" % shot[0]
		image.save_png(path)
		print("UI CAPTURE %s %s" % [shot[0], path])
		menu.queue_free()
		await get_tree().process_frame
	get_tree().quit(0)
