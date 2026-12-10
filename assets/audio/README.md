# Audio Assets - Super Mario: Pixel Adventure

All cues are **original chiptune-style compositions** generated procedurally by `tools/make_audio.py` (Python standard library only). No Nintendo/Mario melodies or samples are used.

## Format

- 44100 Hz, 16-bit signed PCM, **mono**
- Peak-normalised to about **-3 dBFS** (0.708 full scale) on every file; peak never exceeds 0.9, so no clipping
- Music loops have an exact bar length, and their first and last samples are zero (click-free seam, no fade-out at the loop point)

## Regenerate

```sh
cd /Users/maxiongmiao/game-dev/super-mario
python3 tools/make_audio.py            # render + verify + rewrite this README
python3 tools/make_audio.py --verify   # verify only
```

Rendering is deterministic (fixed random seeds -> byte-identical WAVs) and takes about 10 seconds on this machine.

## Cue list

| File | Type | Duration | Tempo / Key | Loop | Description |
|---|---:|---:|---|---|---|
| `sfx_jump.wav` | SFX | 0.240 s | n/a | one-shot | Rising square sweep |
| `sfx_coin.wav` | SFX | 0.360 s | C6 -> G6 | one-shot | Two-note bright ding |
| `sfx_stomp.wav` | SFX | 0.190 s | n/a | one-shot | Low thud with noise burst |
| `sfx_bump.wav` | SFX | 0.130 s | n/a | one-shot | Dull low square hit |
| `sfx_break.wav` | SFX | 0.370 s | n/a | one-shot | Noisy brick crumble |
| `sfx_powerup.wav` | SFX | 0.720 s | C major | one-shot | Ascending arpeggio |
| `sfx_powerdown.wav` | SFX | 0.640 s | C major | one-shot | Descending arpeggio |
| `sfx_death.wav` | SFX | 1.350 s | A minor | one-shot | Sad descending line |
| `sfx_goal.wav` | SFX | 2.600 s | C major | one-shot | Triumphant fanfare |
| `sfx_pause.wav` | SFX | 0.120 s | n/a | one-shot | Short two-step blip |
| `sfx_checkpoint.wav` | SFX | 0.520 s | C major | one-shot | Positive C-major chime |
| `sfx_1up.wav` | SFX | 0.520 s | C major | one-shot | Sparkly ascending run |
| `music_title.wav` | Music | 26.667 s | 144 BPM / C major | yes (seamless) | Adventurous main theme (16 bars) |
| `music_overworld.wav` | Music | 51.200 s | 150 BPM / C major | yes (seamless) | Upbeat bouncy level theme (32 bars) |
| `music_athletic.wav` | Music | 40.000 s | 168 BPM / D major | yes (seamless) | High-energy athletic theme (28 bars) |
| `music_win.wav` | Music | 5.333 s | 180 BPM / C major | one-shot | Victory fanfare, ends cleanly |
| `music_gameover.wav` | Music | 4.800 s | 100 BPM / A minor | one-shot | Sad game-over cadence |
| `music_underground.wav` | Music | 22.857 s | 126 BPM / A minor | yes (seamless) | Sparse echoey underground loop (12 bars) |

## Verification (last render)

| File | Peak | RMS | First sample | Last sample | Size |
|---|---:|---:|---:|---:|---:|
| `sfx_jump.wav` | -3.0 dBFS | -7.8 dBFS | +0.00000 | +0.00000 | 20.7 KiB |
| `sfx_coin.wav` | -3.0 dBFS | -12.1 dBFS | +0.00000 | +0.00000 | 31.1 KiB |
| `sfx_stomp.wav` | -3.0 dBFS | -17.0 dBFS | +0.00000 | +0.00000 | 16.4 KiB |
| `sfx_bump.wav` | -3.0 dBFS | -11.6 dBFS | +0.00000 | +0.00000 | 11.2 KiB |
| `sfx_break.wav` | -3.0 dBFS | -15.4 dBFS | +0.00000 | +0.00000 | 31.9 KiB |
| `sfx_powerup.wav` | -3.0 dBFS | -11.9 dBFS | +0.00000 | +0.00000 | 62.1 KiB |
| `sfx_powerdown.wav` | -3.0 dBFS | -11.9 dBFS | +0.00000 | +0.00000 | 55.2 KiB |
| `sfx_death.wav` | -3.0 dBFS | -8.4 dBFS | +0.00000 | +0.00000 | 116.3 KiB |
| `sfx_goal.wav` | -3.0 dBFS | -15.7 dBFS | +0.00000 | +0.00000 | 224.0 KiB |
| `sfx_pause.wav` | -3.0 dBFS | -11.7 dBFS | +0.00000 | +0.00000 | 10.4 KiB |
| `sfx_checkpoint.wav` | -3.0 dBFS | -13.1 dBFS | +0.00000 | +0.00000 | 44.8 KiB |
| `sfx_1up.wav` | -3.0 dBFS | -12.6 dBFS | +0.00000 | +0.00000 | 44.8 KiB |
| `music_title.wav` | -3.0 dBFS | -17.0 dBFS | +0.00000 | +0.00000 | 2296.9 KiB |
| `music_overworld.wav` | -3.0 dBFS | -16.9 dBFS | +0.00000 | +0.00000 | 4410.0 KiB |
| `music_athletic.wav` | -3.0 dBFS | -18.3 dBFS | +0.00000 | +0.00000 | 3445.4 KiB |
| `music_win.wav` | -3.0 dBFS | -16.3 dBFS | +0.00000 | +0.00000 | 459.4 KiB |
| `music_gameover.wav` | -3.0 dBFS | -13.3 dBFS | +0.00000 | +0.00000 | 413.5 KiB |
| `music_underground.wav` | -3.0 dBFS | -13.0 dBFS | +0.00000 | +0.00000 | 1968.8 KiB |

Loop seams: the last sample before the loop point and the first sample after it are both 0.0, so playback loops without a click. Music tracks are rendered to an exact whole number of bars at an integer number of samples per beat.

Total: 18 cues, 13.34 MiB (mono 44.1 kHz / 16-bit).

## Mixing notes

- Every file is individually peak-normalised to -3 dBFS, so short SFX will feel louder than the music. In Godot, put music on a bus around -6 dB and SFX on a bus around -2 to -3 dB, then trim the punchy cues (jump/death) a little further if needed.
- The music beds are already balanced internally (lead > arpeggio/bass > kick/snare/hats) and need no per-track EQ.
- Optional: duck the music bus by 4-6 dB for ~0.4 s when `sfx_powerup`, `sfx_powerdown`, `sfx_death`, or `sfx_goal` plays, so those cues read clearly.

## Godot notes

- These WAVs import as `AudioStreamWAV`. Godot's WAV importer defaults to *no loop*; enable **Loop Mode = Forward** (or set `loop_mode` on the stream at runtime) for the four music loop files: `music_title`, `music_overworld`, `music_athletic`, `music_underground`.
- `music_win` and `music_gameover` are one-shots and should not loop.
- Import settings can be edited per file in the Godot Import dock; the audio bytes themselves already contain a seam-exact loop.

## Synthesis notes

- Square/pulse leads (12.5-50% duty, polyBLEP-band-limited), 16-step quantised triangle bass, filtered-noise drums
- Per-note ADSR envelopes; exponential decays; light vibrato on held notes
- Seam-safe multi-tap echo on the lead (windowed to zero at the loop boundary)
- Fixed random seeds -> byte-identical output on every run

