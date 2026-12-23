class_name Spring
extends StaticBody2D
## Bounce spring. A player landing on or stepping onto its top is launched up.
## Origin sits at the bottom-centre of its cell; the body fills the 1x1 cell.

## Upward launch speed. tools/export_physics_constants.gd exports this to
## physics_constants.json as "spring_velocity".
const SPRING_VELOCITY := -1900.0

const PLATE_REST_Y := -48.0
const PLATE_PRESS_DEPTH := 12.0

@onready var plate: Sprite2D = $Plate
@onready var trigger: Area2D = $Trigger

var _press_tween: Tween


func _physics_process(_delta: float) -> void:
	if trigger == null:
		return
	for body in trigger.get_overlapping_bodies():
		if not (body is Player):
			continue
		var player := body as Player
		if player.state == Player.State.DEAD or player.state == Player.State.WIN:
			continue
		# Only launch when landing / standing, never while rising through.
		if player.velocity.y < -50.0:
			continue
		_launch(player)


func _launch(player: Player) -> void:
	player.bounce(-SPRING_VELOCITY)
	AudioManager.play_sfx("jump", 1.3)
	_press()


func _press() -> void:
	if plate == null:
		return
	if _press_tween != null and _press_tween.is_valid():
		_press_tween.kill()
	plate.position.y = PLATE_REST_Y
	_press_tween = create_tween()
	_press_tween.tween_property(plate, "position:y", PLATE_REST_Y + PLATE_PRESS_DEPTH, 0.05)
	_press_tween.tween_property(plate, "position:y", PLATE_REST_Y, 0.16)
