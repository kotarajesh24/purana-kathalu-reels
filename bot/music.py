"""Copyright-free background music: a synthesized tanpura-style drone.

Everything is generated with numpy, so there is no licensing risk.
"""
import wave
import numpy as np

SR = 48000


def _pluck(freq, dur, sr=SR, seed=0):
    rng = np.random.default_rng(seed)
    t = np.arange(int(dur * sr)) / sr
    sig = np.zeros_like(t)
    # Rich harmonic series with slow decay = "jawari" buzz of a tanpura
    for h in range(1, 18):
        amp = (1.0 / h) * (1.0 + 0.6 * np.sin(h * 1.3))
        decay = 0.9 + 0.12 * h
        detune = 1 + rng.uniform(-0.0008, 0.0008)
        phase = rng.uniform(0, 2 * np.pi)
        # harmonics bloom slightly after the attack (characteristic swell)
        bloom = 1 - np.exp(-t * (2.0 + h * 0.4))
        sig += amp * bloom * np.exp(-t * decay / 2.2) * np.sin(2 * np.pi * freq * h * detune * t + phase)
    attack = np.minimum(1, t / 0.015)
    return sig * attack


def _reverb(x, sr=SR, seconds=2.2, seed=7):
    rng = np.random.default_rng(seed)
    n = int(seconds * sr)
    ir = rng.standard_normal(n) * np.exp(-np.arange(n) / sr * 3.0)
    ir[0] = 1.0
    size = 1
    while size < len(x) + n:
        size *= 2
    y = np.fft.irfft(np.fft.rfft(x, size) * np.fft.rfft(ir / np.abs(ir).sum() * 8, size), size)
    return 0.55 * x + 0.45 * y[: len(x)]


def tanpura(duration, path, sa=130.81, cycle=3.6, seed=1):
    """Write a stereo WAV of `duration` seconds to `path`."""
    total = int((duration + 3) * SR)
    left = np.zeros(total)
    right = np.zeros(total)
    # Classic Pa - Sa' - Sa' - Sa pattern
    notes = [sa * 0.75, sa * 2, sa * 2, sa]  # lower Pa, upper Sa, upper Sa, Sa
    step = cycle / 4
    t0, k = 0.0, 0
    while t0 < duration + 1:
        f = notes[k % 4]
        p = _pluck(f, 6.0, seed=seed + k)
        i = int(t0 * SR)
        j = min(total, i + len(p))
        pan = 0.35 + 0.3 * ((k % 4) / 3)
        left[i:j] += p[: j - i] * (1 - pan)
        right[i:j] += p[: j - i] * pan
        t0 += step
        k += 1
    # soft low pad underneath
    t = np.arange(total) / SR
    pad = 0.08 * np.sin(2 * np.pi * sa / 2 * t) * (0.6 + 0.4 * np.sin(2 * np.pi * 0.07 * t))
    left += pad
    right += pad
    left, right = _reverb(left), _reverb(right, seed=9)
    stereo = np.stack([left, right], axis=1)[: int(duration * SR)]
    # fades
    fade = int(1.5 * SR)
    env = np.ones(len(stereo))
    env[:fade] = np.linspace(0, 1, fade)
    env[-fade:] = np.linspace(1, 0, fade)
    stereo *= env[:, None]
    stereo /= np.max(np.abs(stereo)) + 1e-9
    stereo *= 0.8
    data = (stereo * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(data.tobytes())
    return path


if __name__ == "__main__":
    import sys
    tanpura(float(sys.argv[1]) if len(sys.argv) > 1 else 20, sys.argv[2] if len(sys.argv) > 2 else "music.wav")
