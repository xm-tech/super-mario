extends Control
## Title screen.

@onready var start_button: Button = $Buttons/StartButton
@onready var quit_button: Button = $Buttons/QuitButton
@onready var high_score_label: Label = $HighScore
@onready var press_label: Label = $PressStart


func _ready() -> void:
	AudioManager.play_music("title")
	high_score_label.text = "HIGH SCORE  %06d" % GameState.high_score
	start_button.pressed.connect(_on_start_pressed)
	quit_button.pressed.connect(_on_quit_pressed)
	start_button.grab_focus()
	press_label.modulate.a = 0.0
	var blink := create_tween().set_loops()
	blink.tween_property(press_label, "modulate:a", 1.0, 0.7)
	blink.tween_property(press_label, "modulate:a", 0.15, 0.7)
	# Re-entering from gameplay: the transition fades us in automatically.
	Transition.fade_in(0.4)


func _on_start_pressed() -> void:
	AudioManager.stop_music(0.25)
	GameState.start_new_game()


func _on_quit_pressed() -> void:
	get_tree().quit()
