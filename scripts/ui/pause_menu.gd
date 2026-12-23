extends CanvasLayer
## Pause overlay. Lives in the level scene and pauses the tree.

@onready var resume_button: Button = $Root/Center/Panel/VBox/Resume
@onready var restart_button: Button = $Root/Center/Panel/VBox/Restart
@onready var menu_button: Button = $Root/Center/Panel/VBox/Menu

var _is_open := false


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	visible = false
	resume_button.pressed.connect(_resume)
	restart_button.pressed.connect(_restart)
	menu_button.pressed.connect(_quit_to_menu)


func _process(_delta: float) -> void:
	if not Input.is_action_just_pressed("pause"):
		return
	if visible:
		_resume()
	else:
		_open()


func _open() -> void:
	if _is_open:
		return
	_is_open = true
	visible = true
	get_tree().paused = true
	AudioManager.play_sfx("pause")
	AudioManager.duck_music(-8.0)
	resume_button.grab_focus()


func _resume() -> void:
	_is_open = false
	visible = false
	get_tree().paused = false
	AudioManager.unduck_music()


func _restart() -> void:
	_is_open = false
	visible = false
	get_tree().paused = false
	AudioManager.unduck_music()
	GameState.time_left = GameState.LEVEL_TIME
	Transition.change_scene(GameState.level_scene_path())


func _quit_to_menu() -> void:
	_is_open = false
	visible = false
	get_tree().paused = false
	AudioManager.unduck_music()
	GameState.quit_to_menu()
