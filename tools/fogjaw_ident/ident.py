#!/usr/bin/env python3
"""The Fogjaw ident (brand/ident-sound.mp4, the website's) as the first thing the game shows: OUTDIR/ident.gmi (for
intro_pack.py -> /gods/ident.gin, next/intro.asm plays it) and OUTDIR/ident.gms (its sound, a jingle, gms.py).

  ident.py VIDEO OUTDIR

The 1280x720 video at 25 frames a second (each shown for two 50 Hz frames), scaled to 320x180 and letterboxed at
line 38 of the 320x256 screen. Each frame's colours are rounded to the Next's 9 bits (RGB333); if a frame has more
than 16, the rarest merge into their nearest until 16 are left (the art is flat: a green mascot, white teeth, the
cream wordmark on black, so this only touches edge shades). After the video: the last frame for HOLD frames, then a
fade to black over FADE frames.
"""
import struct
import subprocess
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gms  # noqa: E402
from intro_pack import relabel  # noqa: E402

W, H, VH, TOP = 320, 256, 180, 38
HOLD, FADE = 25, 16


def video_frames(path):
    cmd = ["ffmpeg", "-v", "error", "-i", str(path), "-vf", f"fps=25,scale={W}:{VH}:flags=lanczos",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, VH, W, 3)


def to16(rgb):
    """-> (index image, colours as (r, g, b) 0-7, at most 16)."""
    c = (rgb.astype(np.int32) * 7 + 127) // 255
    code = (c[..., 0] << 6) | (c[..., 1] << 3) | c[..., 2]
    vals, cnt = np.unique(code, return_counts=True)
    vals, cnt = list(vals), list(cnt)
    to = {v: v for v in vals}
    while len(vals) > 16:
        i = int(np.argmin(cnt))
        v = vals.pop(i)
        n = cnt.pop(i)
        rgbs = np.array([[x >> 6, (x >> 3) & 7, x & 7] for x in vals])
        me = np.array([v >> 6, (v >> 3) & 7, v & 7])
        j = int(np.argmin(((rgbs - me) ** 2).sum(1)))
        cnt[j] += n
        for k, t in to.items():
            if t == v:
                to[k] = vals[j]
    lut = {v: i for i, v in enumerate(vals)}
    flat = np.vectorize(lambda x: lut[to[x]])(code).astype(np.uint8)
    return flat, [(v >> 6, (v >> 3) & 7, v & 7) for v in vals]


def next_pal(cols, scale=1.0):
    out = b""
    for r, g, b in list(cols) + [(0, 0, 0)] * (16 - len(cols)):
        r, g, b = (int(v * scale + 0.5) for v in (r, g, b))
        out += bytes([r << 5 | g << 2 | b >> 1, b & 1])
    return out


def cost(a, b):
    """About what intro_pack.py writes to turn b into a: a span per column from its first to last changed line."""
    ch = relabel(a, b)[0] != b
    cols = ch.any(0)
    if not cols.any():
        return 0
    first = ch.argmax(0)
    last = ch.shape[0] - 1 - ch[::-1].argmax(0)
    return int(((last - first + 1 + 4) * cols).sum())


def fit(layout, c):
    """The frame c (RGB333 levels, VH x W x 3) as layout's groups with one colour each -> colours, or None if some
    pixels would be off by more than one level (a fade keeps the layout; motion doesn't)."""
    cols, rec = [], np.zeros_like(c)
    for g in range(int(layout.max()) + 1):
        sel = layout == g
        if not sel.any():
            cols.append((0, 0, 0))
            continue
        m = tuple(int(v) for v in np.round(np.median(c[sel], axis=0)))
        cols.append(m)
        rec[sel] = m
    bad = (np.abs(rec - c) > 1).any(-1).sum()
    return cols if bad < 40 else None


def main():
    video, outdir = Path(sys.argv[1]), Path(sys.argv[2])
    outdir.mkdir(parents=True, exist_ok=True)
    vid = [(f.astype(np.int32) * 7 + 127) // 255 for f in video_frames(video)]
    # backwards: a frame that is the next layout with other colours (a fade) keeps that layout
    plan = [None] * len(vid)
    layout = None
    for i in range(len(vid) - 1, -1, -1):
        cols = fit(layout, vid[i]) if layout is not None else None
        if cols is None:
            layout, cols = to16(vid[i] * 255 // 7)
            cols = fit(layout, vid[i]) or cols
        plan[i] = (layout, cols)
    # the player builds a keyframe over the one two back, one 8 KB chunk a frame, while the one before shows: where
    # one would change more than that allows, the frame before stays up longer instead
    kept, prev2, prev1, shown = [], None, None, 0
    for layout, cols in plan:
        if layout is not prev1 and prev2 is not None and cost(layout, prev2) > 8190 * shown - 1000:
            kept.append(kept[-1])                       # (the key before shows longer: more time for this one)
            shown += 2
            continue
        if layout is not prev1:
            prev2, prev1, shown = prev1, layout, 0
        kept.append((layout, cols))
        shown += 2
    plan = kept
    keys, frames, last = [], [], None
    for layout, cols in plan:
        if last is None or layout is not last:
            img = np.zeros((H, W), np.uint8)
            dark = int(np.argmin([sum(c) for c in cols]))
            img[:] = dark if cols[dark] == (0, 0, 0) else 15
            img[TOP:TOP + VH] = layout
            keys.append(img)
            last = layout
        frames += [(len(keys) - 1, next_pal(cols))] * 2
    k, cols_last = frames[-1][0], plan[-1][1]
    frames += [(k, next_pal(cols_last))] * HOLD
    frames += [(k, next_pal(cols_last, 1 - (i + 1) / FADE)) for i in range(FADE)]
    o = bytearray(b"GI" + struct.pack("<HHH", 1, len(keys), len(frames)))
    for k, p in frames:
        o += struct.pack("<H", k) + p
    for img in keys:
        o += img.T.tobytes()
    (outdir / "ident.gmi").write_bytes(o)

    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", str(video), "-ac", "1", "-ar", str(gms.RATE),
                          "-f", "f32le", "-"], capture_output=True, check=True).stdout
    n = gms.write(outdir / "ident.gms", np.frombuffer(pcm, np.float32), None)
    print(f"{outdir}/ident.gmi: {len(keys)} keyframes, {len(frames)} frames; ident.gms: {n / gms.RATE:.2f} s")


if __name__ == "__main__":
    main()
