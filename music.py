"""Royalty-free background music, synthesized from scratch (no downloads, no copyright claims)."""
import random, wave
import numpy as np

SR = 44100
# (name, root MIDI note, chord progression as semitone offsets from root)
MOODS = {
    "calm":     (57, [[0, 3, 7, 10], [-4, 0, 3, 7], [3, 7, 10, 14], [-2, 2, 5, 9]]),   # Am7 - F - C - G flavour
    "uplift":   (60, [[0, 4, 7, 11], [5, 9, 12, 16], [7, 11, 14, 17], [-3, 0, 4, 7]]),
    "mystery":  (52, [[0, 3, 7, 10], [-2, 2, 5, 8], [-4, 0, 3, 7], [-5, -2, 2, 5]]),
    "warm":     (55, [[0, 4, 7, 11], [-3, 0, 4, 9], [-5, -1, 2, 7], [-7, -3, 0, 5]]),
}


def _midi(n):
    return 440.0 * 2 ** ((n - 69) / 12)


def _pad(freq, t):
    """Soft detuned pad voice."""
    out = np.zeros_like(t)
    for det, amp in ((-0.12, 0.5), (0.0, 1.0), (0.12, 0.5)):
        f = freq * 2 ** (det / 12)
        out += amp * (np.sin(2 * np.pi * f * t) + 0.35 * np.sin(4 * np.pi * f * t) + 0.12 * np.sin(6 * np.pi * f * t))
    return out


def _pluck(freq, n):
    t = np.arange(n) / SR
    env = np.exp(-t * 4.0)
    return env * (np.sin(2 * np.pi * freq * t) + 0.3 * np.sin(4 * np.pi * freq * t))


def _reverb(x):
    out = x.copy()
    for delay, gain in ((0.047, 0.35), (0.083, 0.28), (0.131, 0.2), (0.197, 0.14), (0.283, 0.09)):
        d = int(delay * SR)
        out[d:] += gain * x[:-d]
    return out


def make_music(duration, path, mood=None, seed=None):
    rng = random.Random(seed)
    mood = mood or rng.choice(list(MOODS))
    root, prog = MOODS[mood]
    root += rng.choice([-2, 0, 2])
    bpm = rng.choice([68, 72, 76, 80])
    beat = 60.0 / bpm
    bar = 4 * beat
    total = duration + 2.0
    n = int(total * SR)
    t_all = np.arange(n) / SR
    mix = np.zeros(n)

    nbars = int(np.ceil(total / bar)) + 1
    for b in range(nbars):
        chord = prog[b % len(prog)]
        s = int(b * bar * SR)
        length = int((bar + 0.9) * SR)  # overlap for smooth chord changes
        e = min(n, s + length)
        if s >= n:
            break
        t = np.arange(e - s) / SR
        env = np.minimum(1, t / 0.9) * np.minimum(1, (length / SR - t) / 0.9)
        pad = sum(_pad(_midi(root + off), t) for off in chord) / len(chord)
        bass = np.sin(2 * np.pi * _midi(root + chord[0] - 12) * t) * 0.8
        mix[s:e] += env[: e - s] * (0.55 * pad + 0.45 * bass)
        # gentle arpeggio, 8th notes
        step = beat / 2
        for k in range(8):
            ps = s + int(k * step * SR)
            if ps >= n:
                break
            note = root + chord[k % len(chord)] + 12 * (1 + (k // 4))
            seg = _pluck(_midi(note), int(1.2 * SR))
            pe = min(n, ps + len(seg))
            mix[ps:pe] += 0.22 * seg[: pe - ps] * (0.8 + 0.2 * rng.random())

    mix = _reverb(mix)
    # slow breathing + fades
    mix *= 0.88 + 0.12 * np.sin(2 * np.pi * t_all / (bar * 2))
    fade_in, fade_out = 1.5, 2.0
    mix *= np.minimum(1, t_all / fade_in) * np.minimum(1, (total - t_all) / fade_out)
    mix = np.tanh(mix / (np.max(np.abs(mix)) + 1e-9) * 1.4) * 0.9
    pcm = (mix * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    return mood


if __name__ == "__main__":
    import sys
    print(make_music(float(sys.argv[1]), sys.argv[2]))
