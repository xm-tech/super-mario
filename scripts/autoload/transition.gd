extends CanvasLayer
## Full-screen fade/scene router. Autoload singleton: Transition.

const FADE_LAYER := 128

var _overlay: ColorRect
var _busy := false


func _ready() -> void:
	layer = FADE_LAYER
	process_mode = Node.PROCESS_MODE_ALWAYS
	_overlay = ColorRect.new()
	_overlay.color = Color(0.02, 0.02, 0.04, 1.0)
	_overlay.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_overlay.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	add_child(_overlay)
	await get_tree().process_frame
	fade_in(0.5)


func change_scene(path: String) -> void:
	if _busy:
		return
	_busy = true
	await fade_out(0.28)
	var error := get_tree().change_scene_to_file(path)
	if error != OK:
		push_error("Transition: failed to change scene to %s (error %d)" % [path, error])
	await get_tree().process_frame
	await get_tree().process_frame
	await fade_in(0.35)
	_busy = false


func fade_out(duration: float = 0.3) -> void:
	_overlay.visible = true
	var tween := create_tween()
	tween.tween_property(_overlay, "modulate:a", 1.0, duration)
	await tween.finished


func fade_in(duration: float = 0.35) -> void:
	var tween := create_tween()
	tween.tween_property(_overlay, "modulate:a", 0.0, duration)
	await tween.finished
	_overlay.visible = false


func flash(color: Color, duration: float = 0.12) -> void:
	_overlay.color = color
	_overlay.modulate.a = 0.0
	_overlay.visible = true
	var tween := create_tween()
	tween.tween_property(_overlay, "modulate:a", 0.65, duration * 0.4)
	tween.tween_property(_overlay, "modulate:a", 0.0, duration * 0.6)
	await tween.finished
	_overlay.visible = false
	_overlay.color = Color(0.02, 0.02, 0.04, 1.0)
