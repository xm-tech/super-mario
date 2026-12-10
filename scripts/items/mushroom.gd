extends CharacterBody2D
## Super mushroom power-up: emerges from a block, then walks along the ground.

const GRAVITY := 3400.0
const MAX_FALL := 1400.0
const SPEED := 150.0

var active := false
var direction := 1
var _emerging := false

@onready var pickup: Area2D = $Pickup


func _ready() -> void:
	pickup.body_entered.connect(_on_pickup)


func emerge(target: Vector2) -> void:
	if _emerging:
		return
	_emerging = true
	var tween := create_tween()
	tween.tween_property(self, "global_position", target, 0.45)
	await tween.finished
	_emerging = false
	active = true
	velocity.x = direction * SPEED


func _physics_process(delta: float) -> void:
	if not active:
		return
	velocity.y = minf(velocity.y + GRAVITY * delta, MAX_FALL)
	velocity.x = direction * SPEED
	move_and_slide()
	if is_on_wall():
		direction *= -1
		$Sprite.flip_h = direction < 0
	if global_position.y > 1800.0:
		queue_free()


func _on_pickup(body: Node2D) -> void:
	if not body is Player:
		return
	var player := body as Player
	player.grow()
	queue_free()
