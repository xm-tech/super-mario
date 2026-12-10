extends Control
## Game over screen shown when every life is lost.

@onready var score_label: Label = $Stats/ScoreLabel
@onready var high_score_label: Label = $Stats/HighScoreLabel
@onready var retry_button: Button = $Buttons/RetryButton
@onready var menu_button: Button = $Buttons/MenuButton


func _ready() -> void:
	AudioManager.play_music("gameover")
	score_label.text = "SCORE      %06d" % GameState.score
	high_score_label.text = "HIGH SCORE  %06d" % GameState.high_score
	retry_button.pressed.connect(_on_retry_pressed)
	menu_button.pressed.connect(_on_menu_pressed)
	retry_button.grab_focus()
	Transition.fade_in(0.4)


func _on_retry_pressed() -> void:
	AudioManager.stop_music(0.2)
	GameState.start_new_game()


func _on_menu_pressed() -> void:
	GameState.quit_to_menu()
