"""Sound effects and a simple music bed, synthesised locally.

No sample files, no downloads: everything here is plain Python math, so the
tool works offline and the repo stays small.
"""

from __future__ import annotations

import math
import random
import struct
import wave

SR = 44100


def _write(path: str, samples) -> str:
    with wave.open(path, "w") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        frames = bytearray()
        for s in samples:
            v = max(-1.0, min(1.0, s))
            frames += struct.pack("<h", int(v * 32000))
        w.writeframes(bytes(frames))
    return path


def _env(i: int, n: int, attack: float, decay: float) -> float:
    a = max(1, int(n * attack))
    d = max(1, int(n * decay))
    if i < a:
        return i / a
    if i > n - d:
        return max(0.0, (n - i) / d)
    return 1.0


def _lp(prev: float, x: float, k: float) -> float:
    return prev + k * (x - prev)


def whoosh(dur=0.45, seed=1):
    rnd = random.Random(seed)
    n = int(SR * dur)
    out, lp, k = [], 0.0, 0.02
    for i in range(n):
        p = i / n
        k = 0.01 + 0.25 * p            # opens up as it passes
        lp = _lp(lp, rnd.uniform(-1, 1), k)
        out.append(lp * _env(i, n, 0.35, 0.45) * 0.9)
    return out


def boom(dur=0.7):
    n = int(SR * dur)
    out, ph = [], 0.0
    for i in range(n):
        p = i / n
        f = 110 * (1 - p) ** 2 + 38        # pitch drop
        ph += 2 * math.pi * f / SR
        out.append(math.sin(ph) * (1 - p) ** 2.2 * 0.95)
    return out


def thud(dur=0.35):
    n = int(SR * dur)
    out, ph = [], 0.0
    rnd = random.Random(7)
    for i in range(n):
        p = i / n
        f = 90 * (1 - p) + 45
        ph += 2 * math.pi * f / SR
        s = math.sin(ph) * (1 - p) ** 3
        if i < SR * 0.02:
            s += rnd.uniform(-0.6, 0.6) * (1 - i / (SR * 0.02))
        out.append(s * 0.9)
    return out


def pop(dur=0.14):
    n = int(SR * dur)
    out, ph = [], 0.0
    for i in range(n):
        p = i / n
        f = 900 * (1 - 0.5 * p)
        ph += 2 * math.pi * f / SR
        out.append(math.sin(ph) * (1 - p) ** 2 * 0.7)
    return out


def riser(dur=0.9):
    n = int(SR * dur)
    out, ph = [], 0.0
    for i in range(n):
        p = i / n
        f = 180 * (1 + 6 * p)
        ph += 2 * math.pi * f / SR
        out.append((math.sin(ph) * 0.35 + math.sin(ph * 2.01) * 0.2) * (p ** 1.5))
    return out


def clap(dur=0.25, seed=3):
    rnd = random.Random(seed)
    n = int(SR * dur)
    out, lp = [], 0.0
    for i in range(n):
        p = i / n
        burst = 1.0 if (i % int(SR * 0.035)) < 60 else 0.15
        lp = _lp(lp, rnd.uniform(-1, 1), 0.5)
        out.append(lp * burst * (1 - p) ** 1.6 * 0.8)
    return out


def cluck(dur=0.12):
    n = int(SR * dur)
    out, ph = [], 0.0
    for i in range(n):
        p = i / n
        f = 520 + 380 * math.sin(math.pi * p)
        ph += 2 * math.pi * f / SR
        out.append(math.sin(ph) * (1 - p) ** 1.4 * 0.5)
    return out


KINDS = {
    "whoosh": whoosh, "boom": boom, "thud": thud, "pop": pop,
    "riser": riser, "clap": clap, "cluck": cluck,
}


def make_sfx(kind: str, out_path: str) -> str:
    fn = KINDS.get(kind)
    if fn is None:
        raise SystemExit(f"مؤثر مش معروف: {kind}. المتاح: {', '.join(sorted(KINDS))}")
    return _write(out_path, fn())


def make_bed(path: str, seconds: float, bpm: int = 118, seed: int = 5) -> str:
    """A plain kick + hat + clap pulse, looped to the video length."""
    rnd = random.Random(seed)
    beat = 60.0 / bpm
    n = int(SR * seconds)
    buf = [0.0] * n

    def add(at_sec, samples, gain=1.0):
        start = int(at_sec * SR)
        for i, s in enumerate(samples):
            j = start + i
            if 0 <= j < n:
                buf[j] += s * gain

    kick = boom(0.28)
    hat_n = int(SR * 0.04)
    hat = [_lp(0.0, 0.0, 1.0)] * 0
    hat = []
    lp = 0.0
    for i in range(hat_n):
        lp = _lp(lp, rnd.uniform(-1, 1), 0.9)
        hat.append(lp * (1 - i / hat_n) ** 2 * 0.35)
    snare = clap(0.18)

    t = 0.0
    step = 0
    while t < seconds:
        if step % 4 == 0:
            add(t, kick, 0.9)
        if step % 4 == 2:
            add(t, snare, 0.45)
        add(t, hat, 0.5)
        add(t + beat / 2, hat, 0.28)
        t += beat
        step += 1
    return _write(path, buf)
