extends CanvasLayer
## In-game HUD: score, coins, world, time, lives and center banner messages.

@onready var score_value: Label = $Status/TopLeft/ScoreRow/Value
@onready var coins_value: Label = $Status/TopLeft/CoinRow/Value
@onready var world_value: Label = $Status/TopCenter/WorldValue
@onready var time_value: Label = $Status/TopRight/TimeValue
@onready var lives_value: Label = $Status/BottomLeft/LivesValue
@onready var banner: Label = $Banner

var _banner_tween: Tween


func _ready() -> void:
	GameState.score_changed.connect(_on_score_changed)
	GameState.coins_changed.connect(_on_coins_changed)
	GameState.lives_changed.connect(_on_lives_changed)
	banner.visible = false
	_refresh()


func _process(_delta: float) -> void:
	var seconds := ceili(maxf(GameState.time_left, 0.0))
	time_value.text = str(seconds)
	time_value.modulate = Color(1, 0.35, 0.3) if seconds <= 60 else Color(1, 1, 1)


func set_world(text: String) -> void:
	world_value.text = text


func show_message(text: String, duration: float = 1.8) -> void:
	if _banner_tween != null and _banner_tween.is_valid():
		_banner_tween.kill()
	banner.text = text
	banner.visible = true
	banner.modulate.a = 0.0
	_banner_tween = create_tween()
	_banner_tween.tween_property(banner, "modulate:a", 1.0, 0.22)
	_banner_tween.tween_interval(duration)
	_banner_tween.tween_property(banner, "modulate:a", 0.0, 0.35)
	_banner_tween.tween_callback(banner.hide)


func _refresh() -> void:
	_on_score_changed(GameState.score)
	_on_coins_changed(GameState.coins)
	_on_lives_changed(GameState.lives)


func _on_score_changed(value: int) -> void:
	score_value.text = "%06d" % value


func _on_coins_changed(value: int) -> void:
	coins_value.text = "%02d" % value


func _on_lives_changed(value: int) -> void:
	lives_value.text = "x %d" % value
