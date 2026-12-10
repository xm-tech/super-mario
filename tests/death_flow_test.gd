extends Node
## Spawns a persistent monitor under the root so scene changes do not kill it.

func _ready() -> void:
	var monitor: Node = load("res://tests/death_flow_monitor.gd").new()
	monitor.name = "DeathFlowMonitor"
	get_tree().root.call_deferred("add_child", monitor)
