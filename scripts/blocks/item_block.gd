class_name ItemBlock
extends StaticBody2D
## Question block. Hit from below for a coin, mushroom, 1UP or star.
## A hidden block starts invisible and without collision; it only appears and
## releases its content when the player bumps it from below.

@export_enum("coin", "mushroom", "one_up", "star") var content: String = "coin"

# CanvasItem already has a native "hidden" signal, so GDScript cannot declare a
# member called "hidden". The block's hidden flag is exposed as a real script
# property instead (inspector-visible, saved in .tscn as `hidden = true` and
# read/written with get("hidden") / set("hidden", value)).
var is_hidden_block := false

const MUSHROOM_SCENE := preload("res://scenes/items/mushroom.tscn")
const COIN_POPUP := preload("res://scenes/effects/coin_popup.tscn")
const SCORE_POPUP := preload("res://scenes/effects/score_popup.tscn")
const USED_TEXTURE := preload("res://assets/sprites/block_used.png")
const ONE_UP_TEXTURE := preload("res://assets/sprites/one_up.png")
const STAR_TEXTURE := preload("res://assets/sprites/coin.png")

const REVEAL_UP_SPEED := 60.0
const STAR_EMERGE_TIME := 0.45
const STAR_BOUNCE_HEIGHT := 110.0
const STAR_BOUNCE_TIME := 0.55

var used := false
var revealed := true

@onready var sprite: Sprite2D = $Sprite
@onready var collision: CollisionShape2D = $CollisionShape2D
@onready var reveal_area: Area2D = $Reveal


func _get_property_list() -> Array[Dictionary]:
	return [{
		"name": "hidden",
		"type": TYPE_BOOL,
		"usage": PROPERTY_USAGE_EDITOR | PROPERTY_USAGE_STORAGE,
		"hint": PROPERTY_HINT_NONE,
		"hint_string": "",
	}]


func _get(property: StringName) -> Variant:
	if property == &"hidden":
		return is_hidden_block
	return null


func _set(property: StringName, value: Variant) -> bool:
	if property == &"hidden":
		is_hidden_block = bool(value)
		if is_node_ready():
			_apply_hidden_state()
		return true
	return false


func _ready() -> void:
	_apply_hidden_state()


func _apply_hidden_state() -> void:
	if is_hidden_block and not used:
		revealed = false
		sprite.visible = false
		collision.disabled = true
		if reveal_area != null:
			reveal_area.monitoring = true
	else:
		revealed = true
		sprite.visible = true
		collision.disabled = false
		if reveal_area != null:
			reveal_area.monitoring = false


func _physics_process(_delta: float) -> void:
	if revealed or reveal_area == null:
		return
	for body in reveal_area.get_overlapping_bodies():
		if not (body is Player):
			continue
		var player := body as Player
		if player.state == Player.State.DEAD or player.state == Player.State.WIN:
			continue
		# Only an upward bump from underneath reveals the block.
		if player.velocity.y >= -REVEAL_UP_SPEED:
			continue
		_reveal()
		hit_from_below(player)
		return


func hit_from_below(_player: Player) -> void:
	if not revealed:
		_reveal()
	if used:
		AudioManager.play_sfx("bump")
		return
	used = true
	AudioManager.play_sfx("bump")
	_bump()
	sprite.texture = USED_TEXTURE
	match content:
		"mushroom":
			_spawn_mushroom()
		"one_up":
			_spawn_one_up()
		"star":
			_spawn_star()
		_:
			GameState.add_coin()
			var popup := COIN_POPUP.instantiate()
			get_parent().add_child(popup)
			popup.global_position = global_position + Vector2(0, -72)


func _reveal() -> void:
	if revealed:
		return
	revealed = true
	sprite.visible = true
	collision.disabled = false
	if reveal_area != null:
		reveal_area.set_deferred("monitoring", false)


func _spawn_mushroom() -> void:
	var mushroom := MUSHROOM_SCENE.instantiate()
	get_parent().add_child(mushroom)
	mushroom.global_position = global_position + Vector2(0, -32)
	mushroom.emerge(global_position + Vector2(0, -64))


func _spawn_one_up() -> void:
	# Reuse the mushroom body/emerge/walk behaviour, but give it its own green
	# "1UP" sprite and swap the pickup for a life grant instead of grow(). The
	# dedicated sprite keeps it from being mistaken for a growth mushroom.
	var shroom := MUSHROOM_SCENE.instantiate()
	var pickup := shroom.get_node_or_null("Pickup") as Area2D
	if pickup != null:
		pickup.monitoring = false
		pickup.monitorable = false
	var shroom_sprite := shroom.get_node_or_null("Sprite") as Sprite2D
	if shroom_sprite != null:
		shroom_sprite.texture = ONE_UP_TEXTURE
	var area := Area2D.new()
	area.name = "OneUpPickup"
	area.collision_layer = 0
	area.collision_mask = 2
	area.monitoring = true
	area.monitorable = false
	var shape_node := CollisionShape2D.new()
	var circle := CircleShape2D.new()
	circle.radius = 36.0
	shape_node.shape = circle
	shape_node.position = Vector2(0, -32)
	area.add_child(shape_node)
	shroom.add_child(area)
	get_parent().add_child(shroom)
	shroom.global_position = global_position + Vector2(0, -32)
	shroom.emerge(global_position + Vector2(0, -64))
	area.body_entered.connect(_on_one_up_touched.bind(shroom))


func _on_one_up_touched(body: Node2D, shroom: Node) -> void:
	if not (body is Player):
		return
	if not is_instance_valid(shroom):
		return
	GameState.add_life()
	AudioManager.play_sfx("1up")
	var popup := SCORE_POPUP.instantiate()
	get_parent().add_child(popup)
	popup.setup("1UP", shroom.global_position + Vector2(0, -84), Color(0.55, 1.0, 0.62))
	shroom.queue_free()


func _spawn_star() -> void:
	var star := Area2D.new()
	star.name = "Star"
	star.collision_layer = 0
	star.collision_mask = 2
	star.monitoring = true
	star.monitorable = false
	var shape_node := CollisionShape2D.new()
	var circle := CircleShape2D.new()
	circle.radius = 36.0
	shape_node.shape = circle
	star.add_child(shape_node)
	var star_sprite := Sprite2D.new()
	star_sprite.texture = STAR_TEXTURE
	star_sprite.modulate = Color(1.0, 0.92, 0.35, 1.0)
	star_sprite.scale = Vector2(1.1, 1.1)
	star.add_child(star_sprite)
	get_parent().add_child(star)
	var base_position := global_position + Vector2(0, -32)
	star.global_position = base_position
	star.body_entered.connect(_on_star_touched.bind(star))
	_emerge_then_bounce(star, base_position)


func _emerge_then_bounce(star: Area2D, base_position: Vector2) -> void:
	var emerge := star.create_tween()
	emerge.tween_property(star, "global_position", base_position + Vector2(0, -72), STAR_EMERGE_TIME)
	await emerge.finished
	if not is_instance_valid(star):
		return
	var top_y := base_position.y - 72.0
	var bounce := star.create_tween()
	bounce.set_loops()
	bounce.tween_property(star, "global_position:y", top_y - STAR_BOUNCE_HEIGHT, STAR_BOUNCE_TIME).set_trans(Tween.TRANS_QUAD).set_ease(Tween.EASE_OUT)
	bounce.tween_property(star, "global_position:y", top_y, STAR_BOUNCE_TIME).set_trans(Tween.TRANS_QUAD).set_ease(Tween.EASE_IN)


func _on_star_touched(body: Node2D, star: Node) -> void:
	if not (body is Player):
		return
	if not is_instance_valid(star):
		return
	var player := body as Player
	player.start_star()
	AudioManager.play_sfx("powerup")
	star.queue_free()


func _bump() -> void:
	var base_y := sprite.position.y
	var tween := create_tween()
	tween.tween_property(sprite, "position:y", base_y - 14.0, 0.08)
	tween.tween_property(sprite, "position:y", base_y, 0.1)
