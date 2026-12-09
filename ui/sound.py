"""Short sound cues for the 3D workspace (feedback for actions that have no physical feel).

HCI reason: a mid-air pinch gives the hand nothing to feel, so a soft sound confirms that a grab, drop,
button press or undo really happened, and a low buzz says a move was blocked - without the user having to
look away from the furniture (Nielsen heuristic 1: visibility of system status).

The sounds are generated in code (no downloaded audio files) and written once to assets/sounds/.
They can be switched off or made quieter on the Settings page.

Usage:   from ui import sound
         sound.play("grab")
"""
from __future__ import annotations

import math
import struct
import sys
import wave
from pathlib import Path

from core.settings import settings

try:
    from PySide6.QtCore import QUrl
    from PySide6.QtMultimedia import QSoundEffect
except ImportError:                 # Qt Multimedia missing: fall back to winsound (Windows) or silence
    QSoundEffect = None

RATE = 22050
FOLDER = Path(__file__).resolve().parent.parent / "assets" / "sounds" / "v1"

# Each sound is a list of notes: (start Hz, end Hz, seconds, loudness 0..1, "tone" or "buzz")
SOUNDS = {
    "grab":    [(620, 880, 0.07, 0.55, "tone")],                        # quick rising blip
    "drop":    [(880, 560, 0.09, 0.50, "tone")],                        # quick falling blip
    "click":   [(1250, 1250, 0.03, 0.35, "tone")],                      # tiny tick for toolbar buttons
    "add":     [(523, 523, 0.07, 0.45, "tone"), (659, 659, 0.07, 0.45, "tone"),
                (784, 784, 0.12, 0.45, "tone")],                        # C-E-G chime
    "delete":  [(330, 180, 0.14, 0.60, "tone")],                        # soft low drop
    "undo":    [(784, 784, 0.06, 0.40, "tone"), (587, 587, 0.08, 0.40, "tone")],   # two notes down
    "redo":    [(587, 587, 0.06, 0.40, "tone"), (784, 784, 0.08, 0.40, "tone")],   # two notes up
    "blocked": [(170, 160, 0.09, 0.45, "buzz"), (0, 0, 0.04, 0, "tone"),
                (170, 160, 0.09, 0.45, "buzz")],                        # double low buzz
    "save":    [(659, 659, 0.08, 0.45, "tone"), (988, 988, 0.18, 0.45, "tone")],   # bright success
    "error":   [(300, 200, 0.22, 0.50, "buzz")],
    "pause":   [(660, 440, 0.16, 0.45, "tone")],
    "resume":  [(440, 660, 0.16, 0.45, "tone")],
    "assist":  [(698, 698, 0.06, 0.30, "tone"), (880, 880, 0.10, 0.30, "tone")],   # gentle "the assistant has a note"
}


# ---- making the sounds (pure Python) -------------------------------------------------------------
def synth(notes):
    """Turn a note list into 16-bit samples. Every note fades in and out, so nothing clicks or pops."""
    samples = []
    phase = 0.0
    for f0, f1, dur, gain, kind in notes:
        n = int(RATE * dur)
        for i in range(n):
            t = i / max(n - 1, 1)
            freq = f0 + (f1 - f0) * t
            phase += 2 * math.pi * freq / RATE
            if kind == "buzz":   # a few odd harmonics: rougher, clearly "not OK"
                v = math.sin(phase) + 0.35 * math.sin(3 * phase) + 0.15 * math.sin(5 * phase)
                v /= 1.5
            else:                # sine with a touch of the octave: soft and round
                v = (math.sin(phase) + 0.2 * math.sin(2 * phase)) / 1.2
            attack = min(1.0, i / (RATE * 0.005))          # 5 ms fade in
            release = math.exp(-4.0 * t) * min(1.0, (n - i) / (RATE * 0.008))  # decay + 8 ms fade out
            samples.append(gain * v * attack * release)
    # scale so the loudest point is 90 % of the note's loudness (fade-outs otherwise make sounds too quiet)
    peak = max((abs(x) for x in samples), default=0) or 1.0
    target = 0.9 * max(note[3] for note in notes)
    return [int(32767 * x / peak * target) for x in samples]


def write_wav(path, samples):
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(struct.pack(f"<{len(samples)}h", *samples))


def ensure_files(folder=FOLDER):
    """Create any missing .wav files. Returns {name: path}."""
    paths = {}
    for name, notes in SOUNDS.items():
        path = folder / f"{name}.wav"
        if not path.exists():
            write_wav(path, synth(notes))
        paths[name] = path
    return paths


# ---- playing them -----------------------------------------------------------------------------------
_effects = {}
_paths = {}


def preload():
    """Prepare all sounds (call once after the QApplication exists, so the first sound is not late)."""
    global _paths
    if _paths:
        return
    try:
        _paths = ensure_files()
    except OSError:
        _paths = {}
        return
    if QSoundEffect is None:
        return
    for name, path in _paths.items():
        effect = QSoundEffect()
        effect.setSource(QUrl.fromLocalFile(str(path)))
        _effects[name] = effect


def play(name):
    """Play one cue (does nothing if sound is off or the name is unknown)."""
    if not settings.sound_feedback:
        return
    preload()
    effect = _effects.get(name)
    if effect is not None:
        effect.setVolume(settings.sound_volume)
        effect.play()
    elif name in _paths and sys.platform == "win32":
        import winsound
        winsound.PlaySound(str(_paths[name]), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
