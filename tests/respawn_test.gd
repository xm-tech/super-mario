extends Node
## Spawns a persistent monitor so scene changes (death/respawn) do not kill it.

func _ready() -> void:
	var monitor: Node = load("res://tests/respawn_monitor.gd").new()
	monitor.name = "RespawnMonitor"
	get_tree().root.call_deferred("add_child", monitor)
