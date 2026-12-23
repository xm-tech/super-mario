class_name Spike
extends StaticBody2D
## Spike hazard. Touching its Hurtbox hurts the player with the same rules as
## an enemy contact (big shrinks, small dies). Not solid: walking or falling
## into the cell triggers the hurtbox.

## Called by the player's Hurtbox when it overlaps this block's Hurtbox.
func player_contact(player: Player) -> void:
	if player.state == Player.State.DEAD or player.state == Player.State.WIN:
		return
	player.hurt(global_position)
