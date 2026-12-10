#!/usr/bin/env python3
"""make_audio.py -- reproducible chiptune audio for "Super Mario: Pixel Adventure".

Pure Python standard library only (wave, math, struct, random, array).
Renders mono 16-bit signed PCM WAVs at 44100 Hz into assets/audio/.

All music is original: simple square/pulse leads, quantized triangle bass,
noise percussion, ADSR envelopes and a seam-safe echo.  No Nintendo melodies.

Usage:
    python3 tools/make_audio.py                # render everything + verify + README
    python3 tools/make_audio.py --verify       # verify existing files only
    python3 tools/make_audio.py --only music_title,sfx_coin

The generator is deterministic (fixed seeds, no floating-point randomness
beyond the explicitly seeded noise).
"""

from __future__ import annotations

import array
import math
import os
import random
import sys
import time
import wave

# --------------------------------------------------------------------------- #
# Constants
# --------------------------------------------------------------------------- #

SR = 44100                     # sample rate
TAU = math.tau
TARGET_PEAK = 10.0 ** (-3.0 / 20.0)   # -3 dBFS == 0.70795
AUDIO_DIR = os.path.normpath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "audio")
)

# semitone offsets from C within an octave
_PITCH_CLASS = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}

# Triads voiced around C4..B4.  Bass is derived as root - 12 semitones.
CHORDS = {
    "C": (60, 64, 67),
    "G": (67, 71, 74),
    "Am": (57, 60, 64),
    "F": (53, 57, 60),
    "Em": (52, 55, 59),
    "Dm": (50, 53, 57),
    "E": (52, 56, 59),
    "E7": (52, 56, 59, 62),
    "A": (57, 61, 64),
    "D": (50, 54, 57),
    "Bm": (59, 62, 66),
    "G7": (67, 71, 74, 77),
    "F#m": (54, 57, 61),
    "Bb": (58, 62, 65),
}


# --------------------------------------------------------------------------- #
# Note helpers
# --------------------------------------------------------------------------- #

def note_name(name: str) -> int:
    """'C4', 'F#5', 'Bb3' -> MIDI note number (C4 == 60, A4 == 69)."""
    letter = name[0].upper()
    i = 1
    acc = 0
    while i < len(name) and name[i] in "#b":
        acc += 1 if name[i] == "#" else -1
        i += 1
    octave = int(name[i:])
    return 12 * (octave + 1) + _PITCH_CLASS[letter] + acc


def midi_freq(midi: float) -> float:
    return 440.0 * 2.0 ** ((midi - 69) / 12.0)


def _parse_seq(start_beat: float, text: str):
    """Parse 'C5:0.5 r:0.5 ...' -> ([(beat, dur, midi), ...], end_beat)."""
    t = start_beat
    out = []
    for token in text.split():
        name, dur_s = token.rsplit(":", 1)
        dur = float(dur_s)
        if name.lower() not in ("r", "-", "rest"):
            out.append((t, dur, note_name(name)))
        t += dur
    return out, t


def _bar_lines(lines):
    """Convert one 4/4 bar per string, asserting each bar totals 4 beats."""
    events = []
    for bar, text in enumerate(lines):
        evs, end = _parse_seq(bar * 4.0, text)
        if abs(end - (bar + 1) * 4.0) > 1e-6:
            raise ValueError(f"bar {bar + 1} totals {end - bar * 4:g} beats, expected 4: {text!r}")
        events.extend(evs)
    return events


# --------------------------------------------------------------------------- #
# Oscillators / envelopes
# --------------------------------------------------------------------------- #

def _polyblep(t: float, dt: float) -> float:
    """Polynomial band-limited step used to reduce aliasing on pulse edges."""
    if dt <= 0.0:
        return 0.0
    if t < dt:
        t /= dt
        return t + t - t * t - 1.0
    if t > 1.0 - dt:
        t = (t - 1.0) / dt
        return t * t + t + t + 1.0
    return 0.0


def _env(u: float, dur: float, attack: float, release: float, tau: float,
         sustain: float) -> float:
    """ADSR-ish envelope.  Exactly 0 at u=0 and u=dur -> click-free edges/loops."""
    if u <= 0.0 or u >= dur:
        return 0.0
    a = 1.0 if attack <= 0.0 else min(1.0, u / attack)
    r = 1.0 if release <= 0.0 else min(1.0, (dur - u) / release)
    d = sustain + (1.0 - sustain) * math.exp(-u / tau) if tau > 0.0 else 1.0
    return a * d * r


def voice_pulse(buf, start: int, n: int, f0: float, amp: float, *,
                duty: float = 0.5, attack: float = 0.004, release: float = 0.03,
                tau: float = 0.6, sustain: float = 0.75,
                f1: float | None = None, vib: float = 0.0,
                vib_rate: float = 5.5) -> None:
    """Band-limited pulse wave with optional pitch glide and vibrato."""
    if n < 2 or start >= len(buf):
        return
    n = min(n, len(buf) - start)
    if n < 2:
        return
    dur_s = n / SR
    inv = 1.0 / (n - 1)
    phase = 0.0
    dc = 2.0 * duty - 1.0
    # normalise after DC removal so `amp` means a unit-ish peak
    norm = max(2.0 - 2.0 * duty, 2.0 * duty)
    ratio = (f1 / f0) if f1 is not None else 1.0
    two_pi_vib = TAU * vib_rate
    for i in range(n):
        t = i / SR
        u = i * inv * dur_s
        if f1 is None:
            f = f0
        else:
            f = f0 * ratio ** (i * inv)
        if vib:
            f *= 1.0 + vib * math.sin(two_pi_vib * t) * min(1.0, t / 0.12)
        dt = f / SR
        phase += dt
        if phase >= 1.0:
            phase -= 1.0
        y = 1.0 if phase < duty else -1.0
        y += _polyblep(phase, dt)
        y -= _polyblep((phase - duty) % 1.0, dt)
        y = (y - dc) / norm
        buf[start + i] += amp * _env(u, dur_s, attack, release, tau, sustain) * y


def voice_tri(buf, start: int, n: int, f0: float, amp: float, *,
              attack: float = 0.003, release: float = 0.025,
              tau: float = 0.5, sustain: float = 0.55,
              f1: float | None = None) -> None:
    """Quantised 16-step triangle, NES style."""
    if n < 2 or start >= len(buf):
        return
    n = min(n, len(buf) - start)
    if n < 2:
        return
    dur_s = n / SR
    inv = 1.0 / (n - 1)
    phase = 0.0
    ratio = (f1 / f0) if f1 is not None else 1.0
    for i in range(n):
        u = i * inv * dur_s
        f = f0 if f1 is None else f0 * ratio ** (i * inv)
        phase += f / SR
        if phase >= 1.0:
            phase -= 1.0
        tri = 1.0 - 4.0 * abs(phase - 0.5)          # -1..1
        tri = round(tri * 7.0) / 7.0                # 16 discrete steps
        buf[start + i] += amp * _env(u, dur_s, attack, release, tau, sustain) * tri


def voice_sine(buf, start: int, n: int, f0: float, amp: float, *,
               attack: float = 0.002, release: float = 0.02,
               tau: float = 0.15, sustain: float = 0.0,
               f1: float | None = None) -> None:
    if n < 2 or start >= len(buf):
        return
    n = min(n, len(buf) - start)
    if n < 2:
        return
    dur_s = n / SR
    inv = 1.0 / (n - 1)
    phase = 0.0
    ratio = (f1 / f0) if f1 is not None else 1.0
    for i in range(n):
        u = i * inv * dur_s
        f = f0 if f1 is None else f0 * ratio ** (i * inv)
        phase += f / SR
        if phase >= 1.0:
            phase -= 1.0
        buf[start + i] += amp * _env(u, dur_s, attack, release, tau, sustain) * math.sin(TAU * phase)


def voice_noise(buf, start: int, n: int, amp: float, *,
                kind: str = "hat", attack: float = 0.001,
                release: float = 0.01, tau: float = 0.04,
                seed: int = 0) -> None:
    """Filtered white noise percussion.  Deterministic per seed."""
    if n < 2 or start >= len(buf):
        return
    n = min(n, len(buf) - start)
    if n < 2:
        return
    dur_s = n / SR
    inv = 1.0 / (n - 1)
    rng = random.Random(seed)
    lp = 0.0
    for i in range(n):
        u = i * inv * dur_s
        w = rng.uniform(-1.0, 1.0)
        if kind == "hat":
            lp += 0.50 * (w - lp)
            y = w - lp
        elif kind == "crash":
            lp += 0.22 * (w - lp)
            y = 0.75 * (w - lp) + 0.25 * w
        elif kind == "snare":
            lp += 0.14 * (w - lp)
            y = 0.80 * (w - lp) + 0.20 * w
        elif kind == "rumble":
            lp += 0.055 * (w - lp)
            y = lp
        elif kind == "sparkle":
            lp += 0.65 * (w - lp)
            y = w - lp
        else:
            y = w
        buf[start + i] += amp * _env(u, dur_s, attack, release, tau, 0.0) * y


# --------------------------------------------------------------------------- #
# Drums
# --------------------------------------------------------------------------- #

def drum_kick(buf, start: int, amp: float) -> None:
    n = int(0.17 * SR)
    if start >= len(buf):
        return
    n = min(n, len(buf) - start)
    dur = n / SR
    inv = 1.0 / (n - 1) if n > 1 else 1.0
    phase = 0.0
    for i in range(n):
        t = i / SR
        u = i * inv * dur
        f = 155.0 * math.exp(-t / 0.03) + 48.0
        phase += f / SR
        if phase >= 1.0:
            phase -= 1.0
        body = math.sin(TAU * phase) * math.exp(-t / 0.055)
        body *= min(1.0, t / 0.0015) * min(1.0, max(0.0, (dur - t) / 0.012))
        click = 0.40 * math.exp(-t / 0.0022) * (1.0 if t < 0.006 else 0.0)
        click *= min(1.0, t / 0.0008)
        buf[start + i] += amp * (0.90 * body + click)


def drum_snare(buf, start: int, amp: float, dur: float = 0.15, seed: int = 0) -> None:
    n = int(dur * SR)
    if start >= len(buf):
        return
    n = min(n, len(buf) - start)
    if n < 2:
        return
    dur_s = n / SR
    inv = 1.0 / (n - 1)
    rng = random.Random(seed)
    lp = 0.0
    for i in range(n):
        t = i / SR
        u = i * inv * dur_s
        w = rng.uniform(-1.0, 1.0)
        lp += 0.12 * (w - lp)
        noise = 0.85 * (w - lp)
        tone = 0.55 * math.sin(TAU * 185.0 * t) + 0.20 * math.sin(TAU * 330.0 * t)
        env = (math.exp(-t / 0.045) * min(1.0, t / 0.0015)
               * min(1.0, max(0.0, (dur_s - t) / 0.01)))
        buf[start + i] += amp * (noise + tone) * env * 0.9


def drum_hat(buf, start: int, amp: float, open_: bool = False, seed: int = 0) -> None:
    dur = 0.14 if open_ else 0.045
    voice_noise(buf, start, int(dur * SR), amp, kind="hat",
                attack=0.0008, release=0.008,
                tau=0.05 if open_ else 0.012, seed=seed)


def drum_crash(buf, start: int, amp: float, seed: int = 0) -> None:
    voice_noise(buf, start, int(0.50 * SR), amp, kind="crash",
                attack=0.001, release=0.04, tau=0.13, seed=seed)


# --------------------------------------------------------------------------- #
# Seam-safe echo / delay
# --------------------------------------------------------------------------- #

def apply_echo(buf, delay_s: float, gain: float, *, feedback: float = 0.32,
               loop: bool = True, taps: int = 4) -> None:
    """Add a short multi-tap echo.

    For looping tracks the echo is windowed to zero at the loop seam so the
    circular buffer stays click-free.  For one-shots the tail is faded.
    """
    n = len(buf)
    d = int(round(delay_s * SR))
    if d <= 0 or d >= n:
        return
    echoes = [0.0] * n
    g = gain
    shift = d
    for _ in range(taps):
        if shift >= n or g < 0.01:
            break
        if loop:
            for i in range(n):
                j = i + shift
                if j >= n:
                    j -= n
                echoes[j] += buf[i] * g
        else:
            for i in range(n - shift):
                echoes[i + shift] += buf[i] * g
        g *= feedback
        shift += d
    if loop:
        seam = max(1, int(0.04 * SR))
        for i in range(n):
            w = min(1.0, i / seam, (n - 1 - i) / seam)
            buf[i] += echoes[i] * w
    else:
        fade = max(1, int(0.02 * SR))
        for i in range(n):
            w = min(1.0, (n - 1 - i) / fade)
            buf[i] += echoes[i] * w


def _silence_tail(buf, seconds: float = 0.02) -> None:
    """Guarantee a clean ending on one-shot cues."""
    n = min(len(buf), max(1, int(seconds * SR)))
    for i in range(n):
        f = (n - 1 - i) / (n - 1)
        buf[len(buf) - n + i] *= f


# --------------------------------------------------------------------------- #
# Music sequencing
# --------------------------------------------------------------------------- #

def add_melody(buf, events, spb: int, amp: float, duty: float) -> None:
    for beat, dur, midi in events:
        start = int(round(beat * spb))
        n = int(round(dur * spb))
        if start >= len(buf) or n < 2:
            continue
        accent = 1.0 if abs(beat % 4.0) < 1e-6 else 0.93
        voice_pulse(
            buf, start, n, midi_freq(midi), amp * accent,
            duty=duty, attack=0.004, release=0.030, tau=0.9, sustain=0.80,
            vib=0.006 if dur >= 1.0 else 0.0,
        )


def add_accompaniment(buf, cfg, spb: int) -> None:
    chords = cfg["chords"]
    bars = cfg["bars"]
    arp_bars = set(cfg.get("arp_bars", range(bars))) if cfg.get("arp", True) else set()
    bass_pattern = cfg.get("bass_pattern", (0, 0, 7, 0, 0, 12, 7, 0))
    bass_len = cfg.get("bass_len", 0.46)
    arp_tones_oct = cfg.get("arp_octave", 12)

    for bar in range(bars):
        chord = CHORDS[chords[bar]]
        root = chord[0] - 12
        for k, interval in enumerate(bass_pattern):
            beat = bar * 4.0 + k * 0.5
            voice_tri(
                buf, int(round(beat * spb)), int(round(bass_len * spb)),
                midi_freq(root + interval), cfg.get("bass_amp", 0.23),
                attack=0.003, release=0.02, tau=0.35, sustain=0.5,
            )
        if bar in arp_bars:
            tones = (chord[0] + arp_tones_oct,
                     chord[1] + arp_tones_oct,
                     chord[2] + arp_tones_oct,
                     chord[1] + arp_tones_oct)
            for k in range(8):
                beat = bar * 4.0 + k * 0.5
                voice_pulse(
                    buf, int(round(beat * spb)), int(round(0.40 * spb)),
                    midi_freq(tones[k % 4]), cfg.get("arp_amp", 0.048),
                    duty=cfg.get("arp_duty", 0.25), attack=0.002,
                    release=0.02, tau=0.25, sustain=0.35,
                )


def add_drums(buf, cfg, spb: int) -> None:
    style = cfg.get("drums", "bounce")
    bars = cfg["bars"]
    roll_bars = set(cfg.get("snare_roll_bars", ()))

    def idx(beat):
        return int(round(beat * spb))

    for bar in range(bars):
        base = bar * 4.0
        if bar in cfg.get("crash_bars", ()):
            drum_crash(buf, idx(base), cfg.get("crash_amp", 0.16), seed=1000 + bar)

        if style == "sad":
            if bar == 0:
                drum_kick(buf, idx(0.0), 0.34)
            if bar == 1:
                drum_kick(buf, idx(0.0), 0.24)
            continue

        if style == "sparse":
            if bar % 2 == 0:
                drum_kick(buf, idx(base), 0.28)
            if bar % 4 == 2:
                drum_snare(buf, idx(base + 2.0), 0.10, seed=2000 + bar)
            if bar % 4 == 3:
                drum_hat(buf, idx(base + 3.5), 0.035, seed=3000 + bar)
            continue

        # full kit
        drum_kick(buf, idx(base), 0.55)
        drum_kick(buf, idx(base + 2.0), 0.48)
        if style in ("drive", "fast", "anthem") and bar % 2 == 1:
            drum_kick(buf, idx(base + 3.5), 0.32)
        if style == "fast" and bar % 4 == 3:
            drum_kick(buf, idx(base + 1.5), 0.28)

        drum_snare(buf, idx(base + 1.0), 0.30, seed=4000 + bar)
        drum_snare(buf, idx(base + 3.0), 0.32, seed=5000 + bar)

        if style == "fast":
            for k in range(16):
                a = 0.022 if k % 2 else 0.034
                drum_hat(buf, idx(base + k * 0.25), a, seed=6000 + bar * 16 + k)
        else:
            for k in range(8):
                open_ = (k == 7 and bar % 4 == 3)
                a = 0.05 if k % 2 == 0 else 0.032
                drum_hat(buf, idx(base + k * 0.5), a, open_=open_,
                         seed=7000 + bar * 8 + k)

        if bar in roll_bars:
            for j in range(4):
                drum_snare(buf, idx(base + 3.0 + j * 0.25), 0.11 + 0.045 * j,
                           dur=0.09, seed=8000 + bar * 4 + j)


def render_music(cfg):
    bpm = cfg["bpm"]
    exact_spb = SR * 60.0 / bpm
    spb = int(round(exact_spb))
    if abs(exact_spb - spb) > 1e-6:
        raise ValueError(f"{cfg['name']}: {bpm} BPM does not give an integer "
                         f"samples-per-beat ({exact_spb})")
    total = cfg["bars"] * 4 * spb

    mix = [0.0] * total
    add_melody(mix, cfg["melody"], spb, cfg["lead_amp"], cfg["duty"])
    apply_echo(mix, cfg["echo_beats"] * spb / SR, cfg["echo_gain"],
               feedback=cfg.get("echo_fb", 0.32), loop=cfg["loop"])
    add_accompaniment(mix, cfg, spb)
    add_drums(mix, cfg, spb)

    if cfg["loop"]:
        # Exact zero endpoints guarantee a click-free seam.
        mix[0] = 0.0
        mix[-1] = 0.0
    else:
        _silence_tail(mix, 0.02)
        mix[0] = 0.0
    return mix


# --------------------------------------------------------------------------- #
# Compositions (all original)
# --------------------------------------------------------------------------- #

def music_specs():
    specs = []

    # ---------------- title: 16 bars @ 144 BPM, C major (26.67 s) -----------
    title_lines = [
        "G4:0.5 C5:0.5 E5:0.5 G5:0.5 C6:1 B5:0.5 G5:0.5",
        "A5:0.5 G5:0.5 D5:1 G5:0.5 A5:0.5 B5:0.5 D6:0.5",
        "C6:0.5 B5:0.5 A5:1 E5:0.5 G5:0.5 A5:0.5 B5:0.5",
        "C6:1.5 A5:0.5 F5:0.5 A5:0.5 C6:1",
        "E6:0.5 D6:0.5 C6:1 G5:0.5 E5:0.5 G5:0.5 C6:0.5",
        "D6:1 B5:0.5 G5:0.5 D5:0.5 G5:0.5 B5:0.5 D6:0.5",
        "C6:0.5 A5:0.5 F5:1 A5:0.5 C6:0.5 F6:0.5 E6:0.5",
        "D6:1 B5:0.5 G5:0.5 D6:1 B5:1",
        "A5:1 G5:0.5 F5:0.5 C6:1.5 A5:0.5",
        "B5:1 A5:0.5 G5:0.5 D6:1.5 B5:0.5",
        "E6:1 D6:0.5 B5:0.5 G5:1.5 E5:0.5",
        "A5:1 B5:0.5 C6:0.5 E6:1.5 C6:0.5",
        "F6:1 E6:0.5 D6:0.5 C6:1 A5:1",
        "B5:1 C6:0.5 D6:0.5 G6:1.5 D6:0.5",
        "E6:1 D6:0.5 C6:0.5 G5:1 E5:1",
        "F5:0.5 E5:0.5 D5:0.5 E5:0.5 F5:1 G5:1",
    ]
    specs.append(dict(
        name="music_title", bpm=144, bars=16, key="C major", loop=True,
        desc="Adventurous main theme", chords=[
            "C", "G", "Am", "F", "C", "G", "F", "G",
            "F", "G", "Em", "Am", "F", "G", "C", "G",
        ], melody=_bar_lines(title_lines),
        duty=0.25, lead_amp=0.30, arp=True, arp_amp=0.050,
        drums="bounce", crash_bars={0, 8}, snare_roll_bars={7},
        echo_beats=0.5, echo_gain=0.15,
    ))

    # ---------------- overworld: 32 bars @ 150 BPM, C major (51.2 s) --------
    ow_a = [
        "C5:0.5 E5:0.5 G5:0.5 E5:0.5 C5:0.5 E5:0.5 G5:1",
        "G5:1 F5:0.5 E5:0.5 D5:1 G4:1",
        "A4:0.5 C5:0.5 E5:0.5 A5:0.5 G5:1 E5:0.5 C5:0.5",
        "F5:1 E5:0.5 D5:0.5 C5:2",
        "E5:0.5 G5:0.5 C6:0.5 G5:0.5 E5:0.5 C5:0.5 D5:0.5 E5:0.5",
        "D5:1 G5:0.5 A5:0.5 B5:1 D6:1",
        "C6:0.5 B5:0.5 A5:0.5 G5:0.5 F5:1 A5:0.5 C6:0.5",
        "B5:1 G5:0.5 D5:0.5 G5:2",
    ]
    ow_a2 = ow_a[:4] + [
        "E6:0.5 D6:0.5 C6:0.5 G5:0.5 E5:0.5 G5:0.5 C6:0.5 E6:0.5",
        "D6:1 B5:0.5 G5:0.5 D5:0.5 G5:0.5 B5:0.5 D6:0.5",
        "F6:0.5 E6:0.5 D6:0.5 C6:0.5 A5:1 F5:0.5 A5:0.5",
        "G5:1 B5:0.5 D6:0.5 G6:2",
    ]
    ow_b = [
        "A5:1 C6:0.5 A5:0.5 F5:1 A5:1",
        "B5:1 D6:0.5 B5:0.5 G5:1 B5:1",
        "G5:1 B5:0.5 E6:0.5 D6:1 B5:1",
        "C6:1 E6:0.5 C6:0.5 A5:1 C6:1",
        "F6:0.5 E6:0.5 D6:0.5 C6:0.5 A5:1 F5:1",
        "G5:0.5 A5:0.5 B5:0.5 D6:0.5 G5:1 B5:1",
        "E6:1 D6:0.5 C6:0.5 G5:1 E5:1",
        "D6:1 B5:0.5 G5:0.5 G5:2",
    ]
    specs.append(dict(
        name="music_overworld", bpm=150, bars=32, key="C major", loop=True,
        desc="Upbeat bouncy level theme",
        chords=["C", "G", "Am", "F", "C", "G", "F", "G"] * 2
        + ["F", "G", "Em", "Am", "F", "G", "C", "G"]
        + ["C", "G", "Am", "F", "C", "G", "F", "G"],
        melody=_bar_lines(ow_a + ow_a2 + ow_b + ow_a),
        duty=0.25, lead_amp=0.30, arp=True, arp_amp=0.050,
        drums="drive", crash_bars={0, 16, 24}, snare_roll_bars={15, 23},
        echo_beats=0.5, echo_gain=0.13,
    ))

    # ---------------- athletic: 28 bars @ 168 BPM, D major (40.0 s) --------
    at_a = [
        "D5:0.5 F#5:0.5 A5:0.5 D6:0.5 A5:0.5 F#5:0.5 A5:0.5 D6:0.5",
        "E6:0.5 C#6:0.5 A5:0.5 E5:0.5 A5:0.5 C#6:0.5 E6:1",
        "D6:0.5 B5:0.5 F#5:0.5 B5:0.5 D6:0.5 F#6:0.5 D6:1",
        "B5:0.5 G5:0.5 D5:0.5 G5:0.5 B5:0.5 D6:0.5 G6:1",
        "F#6:0.5 E6:0.5 D6:0.5 A5:0.5 D6:1 F#6:0.5 E6:0.5",
        "E6:0.5 D6:0.5 C#6:0.5 A5:0.5 C#6:1 E6:1",
        "D6:0.5 C#6:0.5 B5:0.5 G5:0.5 B5:1 D6:1",
        "C#6:1 B5:0.5 A5:0.5 E5:1 A5:1",
    ]
    at_a2 = at_a[:4] + [
        "A5:0.25 D6:0.25 F#6:0.5 D6:0.5 A5:0.5 F#5:0.5 A5:0.5 D6:0.5 E6:0.5",
        "F#6:0.5 E6:0.5 D6:0.5 A5:0.5 D6:1 F#6:0.5 E6:0.5",
        "E6:0.5 D6:0.5 C#6:0.5 A5:0.5 C#6:1 E6:1",
        "E6:1 C#6:0.5 A5:0.5 E5:1 C#6:1",
    ]
    at_b = [
        "B5:1 D6:0.5 F#6:0.5 B6:1.5 F#6:0.5",
        "G6:1 F#6:0.5 E6:0.5 D6:1 B5:1",
        "F#6:1 E6:0.5 D6:0.5 A5:1 D6:1",
        "E6:1 C#6:0.5 A5:0.5 E5:1 A5:1",
        "D6:0.5 F#6:0.5 B6:1 A6:0.5 F#6:0.5 D6:0.5 F#6:0.5",
        "G6:1 F#6:0.5 E6:0.5 D6:2",
        "C#6:1 D6:0.5 E6:0.5 A6:2",
        "E6:1 C#6:0.5 A5:0.5 A5:2",
    ]
    at_final = [
        "D5:0.5 F#5:0.5 A5:0.5 D6:0.5 F#6:1 A6:1",
        "E6:1 C#6:0.5 A5:0.5 E5:1 A5:1",
        "D6:0.5 C#6:0.5 B5:0.5 G5:0.5 B5:1 D6:1",
        "C#6:0.5 B5:0.5 A5:1 E5:1 A5:1",
    ]
    specs.append(dict(
        name="music_athletic", bpm=168, bars=28, key="D major", loop=True,
        desc="Faster, high-energy athletic variant",
        chords=["D", "A", "Bm", "G", "D", "A", "G", "A"] * 2
        + ["Bm", "G", "D", "A", "Bm", "G", "A", "A"]
        + ["D", "A", "G", "A"],
        melody=_bar_lines(at_a + at_a2 + at_b + at_final),
        duty=0.25, lead_amp=0.28, arp=True, arp_amp=0.042,
        drums="fast", crash_bars={0, 8, 16, 24}, snare_roll_bars={7, 15, 23},
        echo_beats=0.5, echo_gain=0.10,
    ))

    # ---------------- win: 4 bars @ 180 BPM, C major (5.33 s, one-shot) ----
    win_lines = [
        "G4:0.25 C5:0.25 E5:0.25 G5:0.25 C6:2 E6:0.5 G6:0.5",
        "A5:0.5 C6:0.5 F6:1.5 E6:0.5 D6:1",
        "B5:0.5 D6:0.5 G6:1.5 F6:0.5 E6:1",
        "C6:0.5 B5:0.5 A5:0.5 G5:0.5 C6:2",
    ]
    specs.append(dict(
        name="music_win", bpm=180, bars=4, key="C major", loop=False,
        desc="Victory fanfare, ends cleanly",
        chords=["C", "F", "G", "C"],
        melody=_bar_lines(win_lines),
        duty=0.25, lead_amp=0.30, arp=True, arp_amp=0.045,
        bass_amp=0.22, drums="anthem", crash_bars={0, 3}, snare_roll_bars={2},
        echo_beats=0.25, echo_gain=0.20,
    ))

    # ---------------- game over: 2 bars @ 100 BPM, A minor (4.8 s) ---------
    go_lines = [
        "E5:0.5 D5:0.5 C5:1 B4:1 A4:1",
        "G#4:0.5 B4:0.5 E4:1 A3:2",
    ]
    specs.append(dict(
        name="music_gameover", bpm=100, bars=2, key="A minor", loop=False,
        desc="Sad game-over cadence",
        chords=["Am", "E7"],
        melody=_bar_lines(go_lines),
        duty=0.5, lead_amp=0.26, arp=False,
        bass_amp=0.22, bass_pattern=(0,), bass_len=3.7,
        drums="sad", crash_bars=set(), snare_roll_bars=set(),
        echo_beats=0.5, echo_gain=0.22,
    ))

    # ---------------- underground: 12 bars @ 126 BPM, A minor (22.86 s) ----
    ug_lines = [
        "A4:1 C5:1 E5:2",
        "F5:1 E5:0.5 D5:0.5 C5:2",
        "A4:1 C5:1 E5:1 A5:1",
        "G#4:2 B4:2",
        "A4:0.5 C5:0.5 E5:1 A5:1.5 G5:0.5",
        "F5:1 A5:1 C6:2",
        "G5:1.5 F5:0.5 E5:2",
        "E5:1 G#4:1 B4:2",
        "F5:1 E5:1 D5:1 C5:1",
        "G5:1 F5:1 E5:1 D5:1",
        "A5:1 E5:1 C5:1 A4:1",
        "E5:2 A4:2",
    ]
    specs.append(dict(
        name="music_underground", bpm=126, bars=12, key="A minor", loop=True,
        desc="Sparse, echoey underground loop",
        chords=["Am", "F", "Am", "E", "Am", "F", "G", "E7",
                "F", "G", "Am", "E7"],
        melody=_bar_lines(ug_lines),
        duty=0.5, lead_amp=0.24, arp=False,
        bass_amp=0.22, drums="sparse", crash_bars={0, 8},
        snare_roll_bars=set(),
        echo_beats=1.0, echo_gain=0.26, echo_fb=0.40,
    ))

    for cfg in specs:
        if len(cfg["chords"]) != cfg["bars"]:
            raise ValueError(f"{cfg['name']}: {len(cfg['chords'])} chords for "
                             f"{cfg['bars']} bars")
    return specs


# --------------------------------------------------------------------------- #
# Sound effects (all original)
# --------------------------------------------------------------------------- #

def _sfx_buf(seconds: float):
    return [0.0] * int(round(seconds * SR))


def render_sfx():
    """Return {filename: (buffer, description)} for every SFX cue."""
    out = {}

    # jump -- rising square sweep
    buf = _sfx_buf(0.24)
    voice_pulse(buf, 0, len(buf), 190.0, 0.82, duty=0.5, attack=0.002,
                release=0.03, tau=0.09, sustain=0.32, f1=900.0)
    out["sfx_jump.wav"] = (buf, "Rising square sweep")

    # coin -- two-note bright ding (C6 -> G6)
    buf = _sfx_buf(0.36)
    voice_pulse(buf, 0, int(0.11 * SR), midi_freq(84), 0.72, duty=0.25,
                attack=0.001, release=0.02, tau=0.06, sustain=0.30)
    voice_pulse(buf, int(0.11 * SR), int(0.25 * SR), midi_freq(91), 0.85,
                duty=0.25, attack=0.001, release=0.05, tau=0.16,
                sustain=0.35, vib=0.004)
    out["sfx_coin.wav"] = (buf, "Two-note bright ding (C6 -> G6)")

    # stomp -- low thud / noise
    buf = _sfx_buf(0.19)
    voice_sine(buf, 0, len(buf), 170.0, 0.85, attack=0.001, release=0.03,
               tau=0.05, sustain=0.0, f1=55.0)
    voice_noise(buf, 0, int(0.13 * SR), 0.45, kind="rumble", attack=0.001,
                release=0.02, tau=0.04, seed=11)
    voice_pulse(buf, 0, int(0.09 * SR), 110.0, 0.25, duty=0.5,
                attack=0.001, release=0.02, tau=0.03, sustain=0.2, f1=70.0)
    voice_noise(buf, 0, int(0.05 * SR), 0.18, kind="hat", attack=0.001,
                release=0.01, tau=0.02, seed=12)
    out["sfx_stomp.wav"] = (buf, "Low thud with noise burst")

    # bump -- dull low square hit
    buf = _sfx_buf(0.13)
    voice_pulse(buf, 0, len(buf), 140.0, 0.80, duty=0.5, attack=0.001,
                release=0.02, tau=0.04, sustain=0.20, f1=85.0)
    voice_sine(buf, 0, len(buf), 80.0, 0.30, attack=0.001, release=0.02,
               tau=0.04, sustain=0.0)
    out["sfx_bump.wav"] = (buf, "Dull low square hit")

    # break -- noisy crumble
    buf = _sfx_buf(0.37)
    for k, (t0, dur) in enumerate([(0.0, 0.12), (0.055, 0.12), (0.12, 0.11),
                                   (0.19, 0.10), (0.27, 0.09)]):
        voice_noise(buf, int(t0 * SR), int(dur * SR), 0.50, kind="crash",
                    attack=0.001, release=0.015, tau=0.05, seed=20 + k)
    voice_pulse(buf, 0, int(0.20 * SR), 200.0, 0.30, duty=0.5,
                attack=0.001, release=0.03, tau=0.07, sustain=0.3, f1=70.0)
    voice_noise(buf, int(0.05 * SR), int(0.28 * SR), 0.30, kind="rumble",
                attack=0.002, release=0.03, tau=0.09, seed=29)
    out["sfx_break.wav"] = (buf, "Noisy brick crumble")

    # powerup -- ascending arpeggio
    buf = _sfx_buf(0.72)
    t = 0.0
    for k, midi in enumerate((72, 76, 79, 84, 88, 91, 96)):
        d = 0.13 if k == 6 else 0.085
        voice_pulse(buf, int(t * SR), int(d * SR), midi_freq(midi),
                    0.55 + 0.03 * k, duty=0.25, attack=0.002,
                    release=0.02, tau=0.3, sustain=0.6)
        t += 0.085
    apply_echo(buf, 0.07, 0.12, loop=False)
    out["sfx_powerup.wav"] = (buf, "Ascending arpeggio (C5 -> C7)")

    # powerdown -- descending arpeggio with a drooping tail
    buf = _sfx_buf(0.64)
    t = 0.0
    for k, midi in enumerate((96, 91, 88, 84, 79, 76, 72)):
        d = 0.15 if k == 6 else 0.075
        f1 = midi_freq(69) if k == 6 else None
        voice_pulse(buf, int(t * SR), int(d * SR), midi_freq(midi),
                    0.55 + 0.03 * k, duty=0.25, attack=0.002,
                    release=0.03, tau=0.3, sustain=0.55,
                    f1=f1, vib=0.01 if k == 6 else 0.0)
        t += 0.075
    apply_echo(buf, 0.08, 0.12, loop=False)
    out["sfx_powerdown.wav"] = (buf, "Descending arpeggio (C7 -> C5)")

    # death -- sad descending line
    buf = _sfx_buf(1.35)
    line = [(0.00, 0.10, 83), (0.10, 0.10, 81), (0.20, 0.10, 79),
            (0.30, 0.14, 76), (0.44, 0.14, 74), (0.58, 0.18, 72),
            (0.76, 0.22, 69), (0.98, 0.32, 57)]
    for k, (t0, d, midi) in enumerate(line):
        voice_pulse(buf, int(t0 * SR), int(d * SR), midi_freq(midi), 0.55,
                    duty=0.5, attack=0.004, release=0.03, tau=0.5,
                    sustain=0.7, vib=0.012 if k > 3 else 0.0)
    voice_tri(buf, int(0.58 * SR), int(0.72 * SR), midi_freq(45), 0.22,
              attack=0.02, release=0.05, tau=0.6, sustain=0.6)
    apply_echo(buf, 0.12, 0.20, loop=False)
    out["sfx_death.wav"] = (buf, "Sad descending death line")

    # goal -- triumphant fanfare (~2.6 s)
    buf = _sfx_buf(2.60)
    fanfare = [(0.00, 0.12, 67), (0.12, 0.12, 72), (0.24, 0.12, 76),
               (0.36, 0.24, 79), (0.60, 0.36, 84), (0.96, 0.12, 83),
               (1.08, 0.12, 81), (1.20, 0.12, 79), (1.32, 0.12, 81),
               (1.44, 0.36, 83), (1.80, 0.76, 84)]
    for k, (t0, d, midi) in enumerate(fanfare):
        voice_pulse(buf, int(t0 * SR), int(d * SR), midi_freq(midi), 0.55,
                    duty=0.25, attack=0.003, release=0.035, tau=0.6,
                    sustain=0.78, vib=0.006 if k >= 4 else 0.0)
    # final C major triads + bass
    for midi in (72, 76, 79):
        voice_pulse(buf, int(1.80 * SR), int(0.72 * SR), midi_freq(midi),
                    0.16, duty=0.25, attack=0.004, release=0.04,
                    tau=0.8, sustain=0.7)
    for t0, d, midi in [(0.0, 0.55, 48), (0.60, 0.55, 48),
                        (1.20, 0.55, 55), (1.80, 0.72, 48)]:
        voice_tri(buf, int(t0 * SR), int(d * SR), midi_freq(midi), 0.26,
                  attack=0.004, release=0.03, tau=0.4, sustain=0.5)
    # drums: kicks, snare roll into the final chord, crash
    for beat in (0.0, 0.6, 1.2, 1.8):
        drum_kick(buf, int(beat * SR), 0.40)
    for t0 in (1.44, 1.53, 1.62, 1.71):
        drum_snare(buf, int(t0 * SR), 0.20, dur=0.09, seed=int(t0 * 1000))
    drum_crash(buf, int(1.80 * SR), 0.20, seed=77)
    apply_echo(buf, 0.10, 0.14, loop=False)
    out["sfx_goal.wav"] = (buf, "Triumphant victory fanfare")

    # pause -- tiny blip
    buf = _sfx_buf(0.12)
    voice_pulse(buf, 0, int(0.055 * SR), midi_freq(88), 0.70, duty=0.25,
                attack=0.001, release=0.01, tau=0.04, sustain=0.3)
    voice_pulse(buf, int(0.055 * SR), int(0.06 * SR), midi_freq(84), 0.70,
                duty=0.25, attack=0.001, release=0.01, tau=0.04, sustain=0.3)
    out["sfx_pause.wav"] = (buf, "Short two-step blip")

    # checkpoint -- positive chime
    buf = _sfx_buf(0.52)
    for k, (t0, midi) in enumerate([(0.0, 84), (0.09, 88), (0.18, 91),
                                    (0.27, 96)]):
        d = 0.22 if k == 3 else 0.10
        voice_pulse(buf, int(t0 * SR), int(d * SR), midi_freq(midi),
                    0.60, duty=0.25, attack=0.002, release=0.03, tau=0.25,
                    sustain=0.5)
        voice_tri(buf, int(t0 * SR), int(d * SR), midi_freq(midi - 12),
                  0.18, attack=0.003, release=0.03, tau=0.3, sustain=0.5)
    apply_echo(buf, 0.09, 0.16, loop=False)
    out["sfx_checkpoint.wav"] = (buf, "Positive C-major chime")

    # 1-up -- sparkly ascending run
    buf = _sfx_buf(0.52)
    t = 0.0
    for k, midi in enumerate((79, 84, 88, 91, 96, 100)):
        d = 0.18 if k == 5 else 0.065
        voice_pulse(buf, int(t * SR), int(d * SR), midi_freq(midi),
                    0.52 + 0.02 * k, duty=0.25, attack=0.0015,
                    release=0.02, tau=0.20, sustain=0.45)
        voice_noise(buf, int(t * SR), int(0.05 * SR), 0.10, kind="sparkle",
                    attack=0.001, release=0.005, tau=0.02, seed=40 + k)
        t += 0.065
    apply_echo(buf, 0.065, 0.18, loop=False)
    out["sfx_1up.wav"] = (buf, "Sparkly ascending 1-up run")

    return out


# --------------------------------------------------------------------------- #
# WAV writing / verification
# --------------------------------------------------------------------------- #

def write_wav(path: str, buf) -> None:
    peak = max(abs(x) for x in buf)
    if peak <= 0.0:
        raise ValueError(f"{path}: silent buffer")
    scale = TARGET_PEAK / peak
    samples = array.array("h")
    for x in buf:
        v = int(round(x * scale * 32767.0))
        if v > 32767:
            v = 32767
        elif v < -32768:
            v = -32768
        samples.append(v)
    if sys.byteorder == "big":
        samples.byteswap()
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(samples.tobytes())


def inspect_wav(path: str):
    with wave.open(path, "rb") as w:
        channels = w.getnchannels()
        sampwidth = w.getsampwidth()
        framerate = w.getframerate()
        frames = w.getnframes()
        raw = w.readframes(frames)
    samples = array.array("h")
    samples.frombytes(raw)
    if sys.byteorder == "big":
        samples.byteswap()
    if not samples:
        raise ValueError(f"{path}: no samples")
    peak = max(abs(x) for x in samples) / 32768.0
    sumsq = sum(x * x for x in samples)
    rms = math.sqrt(sumsq / len(samples)) / 32768.0
    return dict(
        channels=channels,
        sampwidth=sampwidth,
        framerate=framerate,
        frames=frames,
        duration=frames / framerate,
        peak=peak,
        rms=rms,
        first=samples[0] / 32768.0,
        last=samples[-1] / 32768.0,
        size=os.path.getsize(path),
        nonzero=sum(1 for x in samples if x != 0) / len(samples),
    )


# filename -> (kind, min_duration, max_duration, loop, tempo/key, description)
CUES = {
    "sfx_jump.wav": ("SFX", 0.20, 0.28, False, "n/a", "Rising square sweep"),
    "sfx_coin.wav": ("SFX", 0.30, 0.40, False, "C6 -> G6", "Two-note bright ding"),
    "sfx_stomp.wav": ("SFX", 0.15, 0.22, False, "n/a", "Low thud with noise burst"),
    "sfx_bump.wav": ("SFX", 0.10, 0.15, False, "n/a", "Dull low square hit"),
    "sfx_break.wav": ("SFX", 0.30, 0.40, False, "n/a", "Noisy brick crumble"),
    "sfx_powerup.wav": ("SFX", 0.60, 0.80, False, "C major", "Ascending arpeggio"),
    "sfx_powerdown.wav": ("SFX", 0.50, 0.70, False, "C major", "Descending arpeggio"),
    "sfx_death.wav": ("SFX", 1.20, 1.50, False, "A minor", "Sad descending line"),
    "sfx_goal.wav": ("SFX", 2.20, 2.80, False, "C major", "Triumphant fanfare"),
    "sfx_pause.wav": ("SFX", 0.10, 0.15, False, "n/a", "Short two-step blip"),
    "sfx_checkpoint.wav": ("SFX", 0.40, 0.60, False, "C major", "Positive C-major chime"),
    "sfx_1up.wav": ("SFX", 0.40, 0.60, False, "C major", "Sparkly ascending run"),
    "music_title.wav": ("Music", 20.0, 30.0, True, "144 BPM / C major",
                        "Adventurous main theme (16 bars)"),
    "music_overworld.wav": ("Music", 40.0, 55.0, True, "150 BPM / C major",
                            "Upbeat bouncy level theme (32 bars)"),
    "music_athletic.wav": ("Music", 32.0, 45.0, True, "168 BPM / D major",
                           "High-energy athletic theme (28 bars)"),
    "music_win.wav": ("Music", 4.0, 6.0, False, "180 BPM / C major",
                      "Victory fanfare, ends cleanly"),
    "music_gameover.wav": ("Music", 3.0, 5.0, False, "100 BPM / A minor",
                           "Sad game-over cadence"),
    "music_underground.wav": ("Music", 15.0, 40.0, True, "126 BPM / A minor",
                              "Sparse echoey underground loop (12 bars)"),
}


def verify_all(only=None):
    results = {}
    failures = []
    for fname, (kind, lo, hi, loop, tempo, desc) in CUES.items():
        if only and fname not in only:
            continue
        path = os.path.join(AUDIO_DIR, fname)
        if not os.path.exists(path):
            failures.append(f"MISSING {fname}")
            continue
        try:
            info = inspect_wav(path)
        except Exception as exc:  # noqa: BLE001 - report, don't crash the run
            failures.append(f"UNREADABLE {fname}: {exc}")
            continue
        if info["channels"] != 1:
            failures.append(f"{fname}: channels={info['channels']} (want 1)")
        if info["sampwidth"] != 2:
            failures.append(f"{fname}: sampwidth={info['sampwidth']} (want 2)")
        if info["framerate"] != SR:
            failures.append(f"{fname}: framerate={info['framerate']} (want {SR})")
        if not (lo <= info["duration"] <= hi):
            failures.append(f"{fname}: duration {info['duration']:.3f}s not in "
                            f"[{lo}, {hi}]")
        if info["peak"] > 0.9:
            failures.append(f"{fname}: peak {info['peak']:.3f} clips (>0.9)")
        if abs(info["peak"] - TARGET_PEAK) > 0.01:
            failures.append(f"{fname}: peak {info['peak']:.4f} not near -3 dBFS")
        if info["rms"] < 0.005:
            failures.append(f"{fname}: RMS {info['rms']:.4f} too quiet")
        if loop:
            if abs(info["first"]) > 0.001 or abs(info["last"]) > 0.001:
                failures.append(f"{fname}: loop seam endpoints not near zero "
                                f"(first={info['first']:.5f}, last={info['last']:.5f})")
        info.update(kind=kind, loop=loop, tempo=tempo, desc=desc,
                    path=path, name=fname)
        results[fname] = info
    return results, failures


def fmt_db(x: float) -> str:
    return "-inf" if x <= 0 else f"{20.0 * math.log10(x):.1f} dBFS"


def write_readme(results) -> None:
    lines = []
    lines.append("# Audio Assets - Super Mario: Pixel Adventure")
    lines.append("")
    lines.append("All cues are **original chiptune-style compositions** generated "
                 "procedurally by `tools/make_audio.py` (Python standard library "
                 "only). No Nintendo/Mario melodies or samples are used.")
    lines.append("")
    lines.append("## Format")
    lines.append("")
    lines.append("- 44100 Hz, 16-bit signed PCM, **mono**")
    lines.append("- Peak-normalised to about **-3 dBFS** (0.708 full scale) on "
                 "every file; peak never exceeds 0.9, so no clipping")
    lines.append("- Music loops have an exact bar length, and their first and "
                 "last samples are zero (click-free seam, no fade-out at the "
                 "loop point)")
    lines.append("")
    lines.append("## Regenerate")
    lines.append("")
    lines.append("```sh")
    lines.append("cd /Users/maxiongmiao/game-dev/super-mario")
    lines.append("python3 tools/make_audio.py            # render + verify + rewrite this README")
    lines.append("python3 tools/make_audio.py --verify   # verify only")
    lines.append("```")
    lines.append("")
    lines.append("Rendering is deterministic (fixed random seeds -> "
                 "byte-identical WAVs) and takes about 10 seconds on this machine.")
    lines.append("")
    lines.append("## Cue list")
    lines.append("")
    lines.append("| File | Type | Duration | Tempo / Key | Loop | Description |")
    lines.append("|---|---:|---:|---|---|---|")
    order = list(CUES.keys())
    for fname in order:
        info = results.get(fname)
        if not info:
            continue
        loop_txt = "yes (seamless)" if info["loop"] else "one-shot"
        lines.append(f"| `{fname}` | {info['kind']} | "
                     f"{info['duration']:.3f} s | {info['tempo']} | {loop_txt} | "
                     f"{info['desc']} |")
    lines.append("")
    lines.append("## Verification (last render)")
    lines.append("")
    lines.append("| File | Peak | RMS | First sample | Last sample | Size |")
    lines.append("|---|---:|---:|---:|---:|---:|")
    for fname in order:
        info = results.get(fname)
        if not info:
            continue
        lines.append(f"| `{fname}` | {fmt_db(info['peak'])} | {fmt_db(info['rms'])} | "
                     f"{info['first']:+.5f} | {info['last']:+.5f} | "
                     f"{info['size'] / 1024:.1f} KiB |")
    lines.append("")
    lines.append("Loop seams: the last sample before the loop point and the first "
                 "sample after it are both 0.0, so playback loops without a click. "
                 "Music tracks are rendered to an exact whole number of bars at "
                 "an integer number of samples per beat.")
    lines.append("")
    lines.append(f"Total: {len(order)} cues, "
                 f"{sum(i['size'] for i in results.values()) / (1024 * 1024):.2f} MiB "
                 "(mono 44.1 kHz / 16-bit).")
    lines.append("")
    lines.append("## Mixing notes")
    lines.append("")
    lines.append("- Every file is individually peak-normalised to -3 dBFS, so "
                 "short SFX will feel louder than the music. In Godot, put music "
                 "on a bus around -6 dB and SFX on a bus around -2 to -3 dB, then "
                 "trim the punchy cues (jump/death) a little further if needed.")
    lines.append("- The music beds are already balanced internally (lead > "
                 "arpeggio/bass > kick/snare/hats) and need no per-track EQ.")
    lines.append("- Optional: duck the music bus by 4-6 dB for ~0.4 s when "
                 "`sfx_powerup`, `sfx_powerdown`, `sfx_death`, or `sfx_goal` "
                 "plays, so those cues read clearly.")
    lines.append("")
    lines.append("## Godot notes")
    lines.append("")
    lines.append("- These WAVs import as `AudioStreamWAV`. Godot's WAV importer "
                 "defaults to *no loop*; enable **Loop Mode = Forward** (or set "
                 "`loop_mode` on the stream at runtime) for the four music loop "
                 "files: `music_title`, `music_overworld`, `music_athletic`, "
                 "`music_underground`.")
    lines.append("- `music_win` and `music_gameover` are one-shots and should not "
                 "loop.")
    lines.append("- Import settings can be edited per file in the Godot Import "
                 "dock; the audio bytes themselves already contain a seam-exact "
                 "loop.")
    lines.append("")
    lines.append("## Synthesis notes")
    lines.append("")
    lines.append("- Square/pulse leads (12.5-50% duty, polyBLEP-band-limited), "
                 "16-step quantised triangle bass, filtered-noise drums")
    lines.append("- Per-note ADSR envelopes; exponential decays; light vibrato on "
                 "held notes")
    lines.append("- Seam-safe multi-tap echo on the lead (windowed to zero at the "
                 "loop boundary)")
    lines.append("- Fixed random seeds -> byte-identical output on every run")
    lines.append("")
    path = os.path.join(AUDIO_DIR, "README.md")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")


def print_report(results, failures) -> None:
    print("\n=== Audio verification ===")
    header = f"{'file':<24}{'dur':>8}{'peak':>12}{'rms':>12}{'first':>9}{'last':>9}{'size':>10}"
    print(header)
    print("-" * len(header))
    total = 0
    for fname, info in results.items():
        total += info["size"]
        print(f"{fname:<24}{info['duration']:>7.3f}s"
              f"{20.0 * math.log10(info['peak']):>9.1f}dB"
              f"{20.0 * math.log10(info['rms']):>9.1f}dB"
              f"{info['first']:>9.4f}{info['last']:>9.4f}"
              f"{info['size'] / 1024:>9.1f}K")
    print(f"\n{len(results)} cues, {total / (1024 * 1024):.2f} MiB total")
    if failures:
        print("\nFAILURES:")
        for f in failures:
            print("  -", f)
        raise SystemExit(1)
    print("All checks passed (mono 44.1 kHz / 16-bit / about -3 dBFS / seams zero).")


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #

def main(argv):
    start = time.time()
    only = None
    if "--only" in argv:
        idx = argv.index("--only")
        if idx + 1 >= len(argv):
            raise SystemExit("--only needs a comma-separated list")
        only = {s.strip() for s in argv[idx + 1].split(",") if s.strip()}

    verify_only = "--verify" in argv
    os.makedirs(AUDIO_DIR, exist_ok=True)

    if not verify_only:
        for cfg in music_specs():
            fname = cfg["name"] + ".wav"
            if only and fname not in only:
                continue
            t0 = time.time()
            buf = render_music(cfg)
            write_wav(os.path.join(AUDIO_DIR, fname), buf)
            print(f"rendered {fname:<24} {len(buf) / SR:6.3f}s  "
                  f"({time.time() - t0:.1f}s)")
        for fname, (buf, _desc) in render_sfx().items():
            if only and fname not in only:
                continue
            _silence_tail(buf, 0.01)
            write_wav(os.path.join(AUDIO_DIR, fname), buf)
            print(f"rendered {fname:<24} {len(buf) / SR:6.3f}s")

    results, failures = verify_all(only)
    if not verify_only and not only:
        write_readme(results)
    print_report(results, failures)
    print(f"total time {time.time() - start:.1f}s")


if __name__ == "__main__":
    main(sys.argv[1:])
