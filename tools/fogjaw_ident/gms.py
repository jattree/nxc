#!/usr/bin/env python3
"""Write Next stream tracks (.gms) at one loudness, for every soundtrack set (next/sdstream.asm plays them).

A .gms file: "GM", version 1, 0, loop start (u32 LE, byte offset in the file including this 8-byte header), then
8-bit unsigned mono samples at 15625 Hz. A jingle has loop start = file size.

Every track is scaled to the same loudness (TARGET_LUFS, ITU-R BS.1770 integrated, full scale = the DAC's +-128),
whatever set it comes from, so switching soundtracks does not change the volume; equal RMS was not enough (tracks
then differed by 3.9 LU). Peaks above KNEE are soft-limited (memoryless, so a loop seam stays continuous), and the
gain is corrected once for the loudness the limiter takes off. loudness() matches ffmpeg's ebur128 (-15.7 LUFS on
lapc1/world1 both ways).
"""
import struct

import numpy as np

RATE = 15625
TARGET_LUFS = -13.0
KNEE = 0.75


# ITU-R BS.1770 K-weighting (the 48 kHz biquads: high shelf, then high pass), applied as a magnitude response in the
# frequency domain (enough for a power measurement), then 400 ms blocks with 75% overlap, gated at -70 LUFS absolute
# and -10 LU relative. Full scale = 1.0.
_K = (([1.53512485958697, -2.69169618940638, 1.19839281085285], [1.0, -1.69065929318241, 0.73248077421585]),
      ([1.0, -2.0, 1.0], [1.0, -1.99004745483398, 0.99007225036621]))


def loudness(x, rate=RATE):
    """Integrated loudness (LUFS, mono) of float samples with full scale 1.0."""
    x = np.asarray(x, np.float64)
    n = len(x)
    f = np.fft.rfftfreq(n, 1 / rate)
    z = np.exp(-2j * np.pi * f / 48000)
    h = np.ones_like(z)
    for b, a in _K:
        h *= (b[0] + b[1] * z + b[2] * z * z) / (a[0] + a[1] * z + a[2] * z * z)
    y = np.fft.irfft(np.fft.rfft(x) * np.abs(h), n)
    blk, hop = int(0.4 * rate), int(0.1 * rate)
    c = np.concatenate([[0], np.cumsum(y * y)])
    ms = (c[blk::hop][:max(1, (n - blk) // hop + 1)] - c[0:n - blk + 1:hop][:max(1, (n - blk) // hop + 1)]) / blk
    lk = -0.691 + 10 * np.log10(ms + 1e-20)
    ms = ms[lk > -70]
    if not len(ms):
        return -70.0
    rel = -0.691 + 10 * np.log10(ms.mean()) - 10
    ms = ms[-0.691 + 10 * np.log10(ms) > rel]
    return float(-0.691 + 10 * np.log10(ms.mean()))


def _limit(y):
    a = np.abs(y)
    over = a > KNEE
    a[over] = KNEE + (1 - KNEE) * np.tanh((a[over] - KNEE) / (1 - KNEE))
    return np.sign(y) * a


def level(x):
    """Float samples (any scale) -> uint8 at TARGET_LUFS, soft-limited above KNEE."""
    x = np.asarray(x, np.float64)
    x = x - x.mean()
    if not np.any(x):
        return np.full(len(x), 128, np.uint8)
    g = 10 ** ((TARGET_LUFS - loudness(x)) / 20)
    g *= 10 ** ((TARGET_LUFS - loudness(_limit(x * g))) / 20)      # make up what the limiter took
    y = _limit(x * g)
    return np.clip(np.round(y * 127 + 128), 1, 255).astype(np.uint8)


def data(x, loop_start=0):
    """The .gms file's bytes. x: float samples at RATE; loop_start: sample index to jump back to at the end (None =
    jingle, play once)."""
    y = level(x)
    start = len(y) if loop_start is None else loop_start
    return b"GM" + bytes([1, 0]) + struct.pack("<I", 8 + start) + y.tobytes()


def write(path, x, loop_start=0):
    """data() written to path; -> the number of samples."""
    b = data(x, loop_start)
    with open(path, "wb") as f:
        f.write(b)
    return len(b) - 8
