"""Write the Caller's sound effects to app/static/sounds: python scripts/make_sound_effects.py

The effects are synthesised here, with no recordings and so no licences to track: a sad
trombone for a missed board, a falling buzzer for a bust, and a fanfare with applause for a win. Change a
recipe, run the script again and commit the WAV files it writes.
"""

import math
import random
import struct
import wave
from pathlib import Path

RATE = 22050
OUT = Path(__file__).resolve().parent.parent / "app" / "static" / "sounds"


def silence(seconds: float) -> list[float]:
    return [0.0] * int(seconds * RATE)


def mix(base: list[float], layer: list[float], at: float = 0.0, gain: float = 1.0) -> list[float]:
    start = int(at * RATE)
    if len(base) < start + len(layer):
        base = base + [0.0] * (start + len(layer) - len(base))
    for index, value in enumerate(layer):
        base[start + index] += value * gain
    return base


def envelope(samples: list[float], attack: float, release: float) -> list[float]:
    count, rise, fall = len(samples), int(attack * RATE) or 1, int(release * RATE) or 1
    return [
        value * min(1.0, index / rise) * min(1.0, (count - index) / fall)
        for index, value in enumerate(samples)
    ]


def tone(frequency: float, seconds: float, harmonics: list[float], vibrato: float = 0.0) -> list[float]:
    phase, out = 0.0, []
    for index in range(int(seconds * RATE)):
        t = index / RATE
        phase += 2 * math.pi * frequency * (1 + vibrato * math.sin(2 * math.pi * 5.5 * t)) / RATE
        out.append(sum(weight * math.sin(phase * (number + 1)) for number, weight in enumerate(harmonics)))
    return out


def noise(seconds: float, smooth: float, rng: random.Random) -> list[float]:
    """White noise through a one-pole low-pass: ``smooth`` near 1 is darker."""
    value, out = 0.0, []
    for _ in range(int(seconds * RATE)):
        value = smooth * value + (1 - smooth) * rng.uniform(-1, 1)
        out.append(value)
    return out


def trombone(start: float, end: float, seconds: float, wobble: float = 0.0) -> list[float]:
    """A muted trombone note sliding from ``start`` to ``end`` Hz, swelling like a "wah"."""
    harmonics = [1.0, 0.8, 0.55, 0.4, 0.25, 0.15, 0.08]
    phase, out, count = 0.0, [], int(seconds * RATE)
    for index in range(count):
        t, share = index / RATE, index / count
        frequency = start + (end - start) * share
        frequency *= 1 + wobble * min(1.0, t / 0.15) * math.sin(2 * math.pi * 6 * t)
        phase += 2 * math.pi * frequency / RATE
        # The mute opening and closing: brighter in the middle of the note.
        bright = 0.35 + 0.65 * math.sin(math.pi * min(1.0, share * 1.4))
        out.append(sum(weight * bright ** number * math.sin(phase * (number + 1))
                       for number, weight in enumerate(harmonics)))
    return out


def miss(rng: random.Random) -> list[float]:
    # A sad trombone, "ta na naaa": three falling notes, the last one held, wobbling and sagging.
    out = silence(1.45)
    for at, start, end, seconds, wobble in ((0.0, 311.1, 311.1, 0.2, 0.0), (0.22, 293.7, 293.7, 0.2, 0.0),
                                            (0.44, 277.2, 261.6, 0.95, 0.03)):
        note = envelope(trombone(start, end, seconds, wobble), 0.03, 0.08 if seconds < 0.5 else 0.45)
        out = mix(out, note, at, 0.2)
    return out


def bust(rng: random.Random) -> list[float]:
    # A game-show "wrong answer": two falling buzzes.
    brass = [1.0, 0.6, 0.45, 0.3, 0.2, 0.12]
    out = silence(0.8)
    for at, frequency in ((0.0, 311.1), (0.32, 233.1)):
        buzz = tone(frequency, 0.42 if at else 0.3, brass, vibrato=0.012)
        out = mix(out, envelope(buzz, 0.01, 0.12), at, 0.22)
    return out


def win(rng: random.Random) -> list[float]:
    # A short brass fanfare, G C E G then a held C major chord, over applause.
    brass = [1.0, 0.7, 0.5, 0.35, 0.22, 0.14, 0.08]
    out = silence(2.6)
    for at, frequency, seconds in ((0.0, 392.0, 0.14), (0.15, 523.3, 0.14), (0.3, 659.3, 0.14),
                                   (0.45, 784.0, 0.22)):
        out = mix(out, envelope(tone(frequency, seconds, brass), 0.01, 0.05), at, 0.16)
    for frequency in (523.3, 659.3, 784.0, 1046.5):
        out = mix(out, envelope(tone(frequency, 1.4, brass, vibrato=0.004), 0.03, 0.6), 0.7, 0.09)
    applause = silence(2.4)
    for _ in range(900):
        clap = [value * math.exp(-i / (0.006 * RATE)) for i, value in enumerate(noise(0.03, 0.35, rng))]
        at = rng.uniform(0.0, 2.3)
        swell = min(1.0, at / 0.5) * min(1.0, (2.4 - at) / 0.8)
        applause = mix(applause, clap, at, 0.18 * swell * rng.uniform(0.4, 1.0))
    return mix(out, applause, 0.35, 0.8)


def write(name: str, samples: list[float]) -> None:
    peak = max(abs(value) for value in samples) or 1.0
    scale = 0.85 / peak
    OUT.mkdir(parents=True, exist_ok=True)
    with wave.open(str(OUT / f"{name}.wav"), "wb") as sound:
        sound.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
        sound.writeframes(b"".join(struct.pack("<h", int(value * scale * 32767)) for value in samples))


if __name__ == "__main__":
    for name, recipe in (("miss", miss), ("bust", bust), ("win", win)):
        # A fixed seed keeps the files the same on every run.
        write(name, recipe(random.Random(name)))
        print(OUT / f"{name}.wav")
