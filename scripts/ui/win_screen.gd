extends Control
## Victory screen after the final level.

@onready var score_label: Label = $Stats/ScoreLabel
@onready var high_score_label: Label = $Stats/HighScoreLabel
@onready var coins_label: Label = $Stats/CoinsLabel
@onready var again_button: Button = $Buttons/AgainButton
@onready var menu_button: Button = $Buttons/MenuButton


func _ready() -> void:
	AudioManager.play_music("win")
	score_label.text = "FINAL SCORE  %06d" % GameState.score
	high_score_label.text = "HIGH SCORE   %06d" % GameState.high_score
	coins_label.text = "COINS  %02d" % GameState.coins
	again_button.pressed.connect(_on_again_pressed)
	menu_button.pressed.connect(_on_menu_pressed)
	again_button.grab_focus()
	Transition.fade_in(0.4)


func _on_again_pressed() -> void:
	AudioManager.stop_music(0.2)
	GameState.start_new_game()


func _on_menu_pressed() -> void:
	GameState.quit_to_menu()
