extends Node
## Verifies the pause overlay opens/closes through the input action.

func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	call_deferred("_run")

func _run() -> void:
	var level_scene := load("res://scenes/levels/level.tscn") as PackedScene
	var level := level_scene.instantiate()
	add_child(level)
	await get_tree().process_frame
	await get_tree().process_frame
	var pause_menu := level.get_node("PauseMenu")
	print("PAUSE ready visible=%s mode=%d" % [pause_menu.visible, pause_menu.process_mode])
	Input.action_press("pause")
	for i in 3:
		await get_tree().process_frame
	print("PAUSE after press paused=%s visible=%s open=%s" % [get_tree().paused, pause_menu.visible, pause_menu.get("_is_open")])
	Input.action_release("pause")
	for i in 3:
		await get_tree().process_frame
	Input.action_press("pause")
	for i in 3:
		await get_tree().process_frame
	print("PAUSE after second paused=%s visible=%s" % [get_tree().paused, pause_menu.visible])
	Input.action_release("pause")
	get_tree().paused = false
	get_tree().quit(0)
