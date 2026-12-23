extends Node
## Global run state (score, lives, level progression) and persisted high score.

signal score_changed(value: int)
signal coins_changed(value: int)
signal lives_changed(value: int)
signal time_changed(value: float)

## Highest res://scenes/levels/level_<N>.tscn number, scanned at startup so
## adding a level never needs a code change here.
var LEVEL_COUNT := 1
const STARTING_LIVES := 3
const LEVEL_TIME := 300.0
const MENU_SCENE := "res://scenes/ui/main_menu.tscn"
const WIN_SCENE := "res://scenes/ui/win_screen.tscn"
const GAME_OVER_SCENE := "res://scenes/ui/game_over.tscn"
const SAVE_PATH := "user://save.cfg"

var score := 0
var coins := 0
var lives := STARTING_LIVES
var level_index := 1
var time_left := LEVEL_TIME
var high_score := 0
var checkpoint_x := -1.0
var checkpoint_active := false
var run_active := false


func _init() -> void:
	LEVEL_COUNT = _scan_level_count()


func _ready() -> void:
	_load_high_score()
	_asset_check()


static func _scan_level_count() -> int:
	var highest := 0
	var dir := DirAccess.open("res://scenes/levels")
	if dir != null:
		for file_name in dir.get_files():
			var clean := file_name.trim_suffix(".remap")
			if not clean.begins_with("level_") or not clean.ends_with(".tscn"):
				continue
			var number_text := clean.substr("level_".length(), clean.length() - "level_".length() - ".tscn".length())
			if number_text.is_valid_int():
				highest = maxi(highest, int(number_text))
	return maxi(highest, 1)


func start_new_game() -> void:
	score = 0
	coins = 0
	lives = STARTING_LIVES
	level_index = 1
	time_left = LEVEL_TIME
	checkpoint_x = -1.0
	checkpoint_active = false
	run_active = true
	score_changed.emit(score)
	coins_changed.emit(coins)
	lives_changed.emit(lives)
	time_changed.emit(time_left)
	Transition.change_scene(level_scene_path())


func add_score(points: int) -> void:
	score += points
	if score > high_score:
		high_score = score
	score_changed.emit(score)


func add_coin() -> void:
	coins += 1
	add_score(200)
	coins_changed.emit(coins)
	AudioManager.play_sfx("coin")
	if coins >= 100:
		coins -= 100
		add_life()
		coins_changed.emit(coins)


func add_life() -> void:
	lives += 1
	lives_changed.emit(lives)
	AudioManager.play_sfx("1up")


func set_checkpoint(x: float) -> void:
	# a later checkpoint replaces an earlier one; walking back never downgrades it
	if checkpoint_active and x <= checkpoint_x:
		return
	checkpoint_active = true
	checkpoint_x = x


func lose_life() -> void:
	lives = maxi(0, lives - 1)
	lives_changed.emit(lives)


func level_complete() -> void:
	if level_index < LEVEL_COUNT:
		level_index += 1
		checkpoint_x = -1.0
		checkpoint_active = false
		time_left = LEVEL_TIME
		Transition.change_scene(level_scene_path())
	else:
		_save_high_score()
		run_active = false
		Transition.change_scene(WIN_SCENE)


func player_died() -> void:
	lose_life()
	if lives <= 0:
		_save_high_score()
		run_active = false
		Transition.change_scene(GAME_OVER_SCENE)
	else:
		time_left = LEVEL_TIME
		Transition.change_scene(level_scene_path())


func quit_to_menu() -> void:
	_save_high_score()
	run_active = false
	Transition.change_scene(MENU_SCENE)


func level_name(index: int = -1) -> String:
	var i := index if index >= 0 else level_index
	return "1-%d" % i


func level_scene_path(index: int = -1) -> String:
	var i := clampi(index if index >= 0 else level_index, 1, LEVEL_COUNT)
	return "res://scenes/levels/level_%d.tscn" % i


func _asset_check() -> void:
	var args := OS.get_cmdline_args() + OS.get_cmdline_user_args()
	if not "--asset-check" in args:
		return
	var walk := load("res://assets/sprites/player_walk.png") as Texture2D
	if walk == null:
		print("ASSET_CHECK walk missing")
	else:
		var img := walk.get_image()
		print("ASSET_CHECK walk ", img.get_size(), " hash=", hash(img.get_data()))
	get_tree().quit()


func _load_high_score() -> void:
	var cfg := ConfigFile.new()
	if cfg.load(SAVE_PATH) == OK:
		high_score = int(cfg.get_value("progress", "high_score", 0))


func _save_high_score() -> void:
	var cfg := ConfigFile.new()
	cfg.set_value("progress", "high_score", high_score)
	var tmp_path := SAVE_PATH + ".tmp"
	if cfg.save(tmp_path) == OK:
		var abs_tmp := ProjectSettings.globalize_path(tmp_path)
		var abs_dst := ProjectSettings.globalize_path(SAVE_PATH)
		if DirAccess.rename_absolute(abs_tmp, abs_dst) != OK:
			cfg.save(SAVE_PATH)
	else:
		cfg.save(SAVE_PATH)
