extends Node
## Survives level transitions and reports the final run state.

var elapsed := 0.0


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	print("MONITOR start")


func _process(delta: float) -> void:
	elapsed += delta
	if elapsed >= 14.0:
		var scene := get_tree().current_scene
		print("MONITOR final level_index=%d paused=%s scene=%s" % [GameState.level_index, get_tree().paused, scene.name if scene != null else "<none>"])
		get_tree().quit(0)
