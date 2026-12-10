extends Node
## Central audio hub: pooled SFX players + looping chiptune music with fades.

const SFX: Dictionary = {
	"jump": "res://assets/audio/sfx_jump.wav",
	"coin": "res://assets/audio/sfx_coin.wav",
	"stomp": "res://assets/audio/sfx_stomp.wav",
	"bump": "res://assets/audio/sfx_bump.wav",
	"break": "res://assets/audio/sfx_break.wav",
	"powerup": "res://assets/audio/sfx_powerup.wav",
	"powerdown": "res://assets/audio/sfx_powerdown.wav",
	"death": "res://assets/audio/sfx_death.wav",
	"goal": "res://assets/audio/sfx_goal.wav",
	"pause": "res://assets/audio/sfx_pause.wav",
	"checkpoint": "res://assets/audio/sfx_checkpoint.wav",
	"1up": "res://assets/audio/sfx_1up.wav",
}

const MUSIC: Dictionary = {
	"title": "res://assets/audio/music_title.wav",
	"overworld": "res://assets/audio/music_overworld.wav",
	"athletic": "res://assets/audio/music_athletic.wav",
	"win": "res://assets/audio/music_win.wav",
	"gameover": "res://assets/audio/music_gameover.wav",
	"underground": "res://assets/audio/music_underground.wav",
}

const SFX_POOL_SIZE := 12

var _sfx_pool: Array[AudioStreamPlayer] = []
var _sfx_cursor := 0
var _music_player: AudioStreamPlayer
var _current_music := ""
var _music_tween: Tween
var _music_volume_db := -10.0


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	for i in SFX_POOL_SIZE:
		var player := AudioStreamPlayer.new()
		player.process_mode = Node.PROCESS_MODE_ALWAYS
		add_child(player)
		_sfx_pool.append(player)
	_music_player = AudioStreamPlayer.new()
	_music_player.process_mode = Node.PROCESS_MODE_ALWAYS
	_music_player.volume_db = _music_volume_db
	add_child(_music_player)


func play_sfx(key: String, pitch_scale: float = 1.0, volume_db: float = -4.0) -> void:
	if not SFX.has(key):
		return
	var path: String = SFX[key]
	if not ResourceLoader.exists(path):
		return
	var stream := load(path) as AudioStream
	if stream == null:
		return
	var player := _free_sfx_player()
	player.stream = stream
	player.pitch_scale = pitch_scale
	player.volume_db = volume_db
	player.play()


func play_music(key: String, volume_db: float = -10.0) -> void:
	if not MUSIC.has(key):
		return
	var path: String = MUSIC[key]
	if path == _current_music and _music_player.playing:
		return
	var stream := load(path) as AudioStream if ResourceLoader.exists(path) else null
	if stream == null:
		_current_music = ""
		return
	_current_music = path
	_music_volume_db = volume_db
	_configure_loop(stream)
	if _music_tween != null and _music_tween.is_valid():
		_music_tween.kill()
	if _music_player.playing:
		_music_tween = create_tween()
		_music_tween.tween_property(_music_player, "volume_db", -45.0, 0.25)
		await _music_tween.finished
	_music_player.stream = stream
	_music_player.volume_db = -45.0
	_music_player.play()
	_music_tween = create_tween()
	_music_tween.tween_property(_music_player, "volume_db", volume_db, 0.4)


func stop_music(fade: float = 0.3) -> void:
	_current_music = ""
	if _music_tween != null and _music_tween.is_valid():
		_music_tween.kill()
	if not _music_player.playing:
		return
	_music_tween = create_tween()
	_music_tween.tween_property(_music_player, "volume_db", -45.0, fade)
	await _music_tween.finished
	_music_player.stop()


func duck_music(amount_db: float = -16.0) -> void:
	_music_player.volume_db = _music_volume_db + amount_db


func unduck_music() -> void:
	_music_player.volume_db = _music_volume_db


func _free_sfx_player() -> AudioStreamPlayer:
	for i in _sfx_pool.size():
		var index := (_sfx_cursor + i) % _sfx_pool.size()
		if not _sfx_pool[index].playing:
			_sfx_cursor = (index + 1) % _sfx_pool.size()
			return _sfx_pool[index]
	var fallback := _sfx_pool[_sfx_cursor]
	_sfx_cursor = (_sfx_cursor + 1) % _sfx_pool.size()
	return fallback


func _configure_loop(stream: AudioStream) -> void:
	if stream is AudioStreamWAV:
		var wav := stream as AudioStreamWAV
		if wav.get_length() <= 0.05:
			return
		wav.loop_mode = AudioStreamWAV.LOOP_FORWARD
		wav.loop_begin = 0
		wav.loop_end = int(wav.get_length() * wav.mix_rate)
