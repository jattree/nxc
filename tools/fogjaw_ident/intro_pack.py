#!/usr/bin/env python3
"""Pack a ripped intro (intro_rip.py's intro.gmi) into the file next/intro.asm plays: /gods/intro.gin.

  intro_pack.py INTRO.gmi OUT.gin [--loop FRAME] [--arrows IMAGES.npy] [--menu-numbers]

--loop: after the last frame, play on from FRAME (rip the loop twice and give the second pass's first frame: its
keys are encoded from where the first pass leaves the buffers, so the jump back is seamless).
--menu-numbers: number every key's colours as the ST menu palette does (picker_make.MENU_PAL) instead of matching
them to the buffer, so the game can draw godfont text into these screens at run time.
--arrows (the menu, the picker): picker_make.py's images (ST colours): the screen without arrows, then with the
arrows at each option; the file then carries, per option, the column spans that erase and that draw its arrows in
key 0's buffer (key 0 is the screen with the arrows at option 0).

The Next shows keyframes from two Layer 2 buffers in turn (pixels are colour numbers 0-15; NR $70's palette offset
gives buffer 0 palette entries 0-15 and buffer 1 entries 16-31, so a flip changes picture and colours together).
Keyframe k is built in the hidden buffer while k-1 shows, either over what that buffer already holds (keyframe
k-2: "same") or over a copy of the shown buffer (k-1: "copy"), whichever moves fewer bytes; then only the changed
column spans are written. Colour numbers are matched to the base picture first, so unchanged areas stay unchanged.

File:
  "GN", version 2, keys (u16), frames (u16), palette stream length (u32), loop frame (u16, $FFFF: none),
  loop key (u16), loop palette offset (u32, into the palette stream), loop data offset (u32, file offset of the
  loop key's first chunk), arrows block length (u16; 0: none)
  palette stream: per 50 Hz frame, n (0-16) then n x (entry 0-15, RRRGGGBB, 0000000B); n = 16 on each keyframe's
                  first frame (all entries, for its buffer)
  key table: keys x (first frame u16, base u8 (0 same, 1 copy), chunks u8)
  arrows block: options (u16), then per option: erase length (u16), spans; draw length (u16), spans
  chunks: u16 length, then spans (column u16, first line u8, count u8 (0 = 256), count bytes); each chunk <= 8 KB
"""
import argparse
import struct
import sys
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))
from pathlib import Path

import numpy as np

CHUNK = 8192 - 2
SPANS_PER_FRAME = CHUNK            # the player reads and applies one chunk a frame
COPY_FRAMES = 10                   # copying the shown buffer (80 KB) takes about 10 frames


def load(path):
    d = Path(path).read_bytes()
    assert d[:2] == b"GI"
    nk, nf = struct.unpack("<HH", d[4:8])
    recs = [d[8 + 34 * i:8 + 34 * (i + 1)] for i in range(nf)]
    base = 8 + 34 * nf
    keys = [np.frombuffer(d[base + i * 81920:base + (i + 1) * 81920], np.uint8).reshape(320, 256)
            for i in range(nk)]
    seq = [(struct.unpack("<H", r[:2])[0], [r[2 + 2 * j:4 + 2 * j] for j in range(16)]) for r in recs]
    return keys, seq


def relabel(new, old):
    """Map new's colour numbers onto old's where they overlap most -> (relabelled image, mapping)."""
    vals, cnt = np.unique(new.astype(np.int32) * 16 + old, return_counts=True)
    m, used = {}, set()
    for i in np.argsort(-cnt):
        a, b = divmod(int(vals[i]), 16)
        if a not in m and b not in used:
            m[a] = b
            used.add(b)
    free = [b for b in range(16) if b not in used]
    for a in range(16):
        if a not in m:
            m[a] = free.pop(0)
    lut = np.array([m[a] for a in range(16)], np.uint8)
    return lut[new], lut


def spans(img, base):
    out = []
    diff = img != base
    for x in range(320):
        ys = np.nonzero(diff[x])[0]
        if len(ys):
            y0, y1 = int(ys[0]), int(ys[-1])
            out.append(struct.pack("<HBB", x, y0, (y1 - y0 + 1) & 0xFF) + img[x, y0:y1 + 1].tobytes())
    return out


def chunks(sp):
    out, cur = [], b""
    for s in sp:
        if len(cur) + len(s) > CHUNK:
            out.append(cur)
            cur = b""
        cur += s
    if cur:
        out.append(cur)
    return out


def menu_numbered(img, k, seq):
    """Key k's colour numbers -> the menu palette's (by the colours of its brightest frame)."""
    from picker_make import MENU_PAL
    lit = max((i for i, (kk, _) in enumerate(seq) if kk == k),
              key=lambda i: sum(int.from_bytes(e, "big") for e in seq[i][1]))
    lut = np.zeros(16, np.uint8)
    for j, e in enumerate(seq[lit][1]):
        c = (e[0] >> 5) << 6 | ((e[0] >> 2) & 7) << 3 | (e[0] & 3) << 1 | e[1]
        if j in np.unique(img):
            assert c in MENU_PAL, f"key {k}: colour {c:03o} is not in the menu palette"
            lut[j] = MENU_PAL.index(c)
    return lut[img], lut


def arrow_spans(keys, seq, lut0, path):
    """Per option, the spans erasing and drawing its arrows in key 0 (as numbered in its buffer)."""
    imgs = np.load(path)
    lit = max((i for i, (k, _) in enumerate(seq) if k == 0),
              key=lambda i: sum(int.from_bytes(e, "big") for e in seq[i][1]))
    colour = {}
    for j, e in enumerate(seq[lit][1]):
        c = (e[0] >> 5) << 6 | ((e[0] >> 2) & 7) << 3 | (e[0] & 3) << 1 | e[1]
        colour.setdefault(c, j)
    num = []
    for img in imgs:
        assert all(int(c) in colour for c in np.unique(img)), "a colour key 0 does not have"
        num.append(lut0[np.vectorize(colour.get)(img.T).astype(np.uint8)])
    assert np.array_equal(num[1], keys_numbered(keys, lut0)), "key 0 is not the screen with the arrows at option 0"
    base, opts = num[0], num[1:]
    out = struct.pack("<H", len(opts))
    for o in opts:
        erase, draw = b"".join(spans(base, o)), b"".join(spans(o, base))
        out += struct.pack("<H", len(erase)) + erase + struct.pack("<H", len(draw)) + draw
    print(f"arrows: {len(opts)} options, {len(out)} bytes")
    return out


def keys_numbered(keys, lut0):
    return lut0[keys[0]]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("gmi")
    ap.add_argument("out")
    ap.add_argument("--loop", type=int)
    ap.add_argument("--arrows")
    ap.add_argument("--menu-numbers", action="store_true")
    args = ap.parse_args(argv)
    keys, seq = load(args.gmi)
    nf = len(seq)
    first = {}
    for i, (k, _) in enumerate(seq):
        first.setdefault(k, i)
    bufs = [np.zeros((320, 256), np.uint8), np.zeros((320, 256), np.uint8)]   # both start as colour 0
    luts, table, data, key_chunk0 = [], [], [], []
    for k, img in enumerate(keys):
        back, shown = bufs[k & 1], bufs[(k & 1) ^ 1]
        if args.menu_numbers:
            a, la = menu_numbered(img, k, seq)
            b, lb = a, la
        else:
            a, la = relabel(img, back)
            b, lb = relabel(img, shown)
        sa, sb = spans(a, back), spans(b, shown)
        ca, cb = sum(map(len, sa)), sum(map(len, sb))
        use_copy = k > 0 and cb + 40000 < ca
        new, lut, sp = (b, lb, sb) if use_copy else (a, la, sa)
        ch = chunks(sp)
        avail = first[k] - first.get(k - 1, 0) if k else 0
        need = len(ch) + (COPY_FRAMES if use_copy else 0)
        flag = "" if k == 0 or need <= avail else "  <-- late"
        print(f"key {k:2d} frame {first[k]:5d}: {'copy' if use_copy else 'same'} {sum(map(len, sp)):6d} bytes, "
              f"{len(ch)} chunks, {need} of {avail} frames{flag}")
        bufs[k & 1] = new
        luts.append(lut)
        table.append(struct.pack("<HBB", first[k], int(use_copy), len(ch)))
        key_chunk0.append(len(data))
        data += [struct.pack("<H", len(c)) + c for c in ch]
    # palette stream: entries renumbered through each key's colour mapping
    pal, cur, prev_k, pal_at = bytearray(), [None] * 16, None, []
    for i, (k, entries) in enumerate(seq):
        pal_at.append(len(pal))
        e = [None] * 16
        for j, v in enumerate(entries):
            e[luts[k][j]] = v
        e = [v if v is not None else b"\0\0" for v in e]
        if k != prev_k:
            ch = list(range(16))
        else:
            ch = [j for j in range(16) if e[j] != cur[j]]
        pal.append(len(ch))
        for j in ch:
            pal += bytes([j]) + e[j]
        cur, prev_k = e, k
    arrows = arrow_spans(keys, seq, luts[0], args.arrows) if args.arrows else b""
    head_len = 26
    tables = bytes(pal) + b"".join(table) + arrows
    if args.loop is not None:
        lk = seq[args.loop][0] + 1 if first[seq[args.loop][0]] < args.loop else seq[args.loop][0]
        # lk == len(keys): the loop stays on the last key (a held screen), nothing to build
        ldata = head_len + len(tables) + sum(map(len, data[:key_chunk0[lk] if lk < len(keys) else len(data)]))
        loop = struct.pack("<HHII", args.loop, lk, pal_at[args.loop], ldata)
    else:
        loop = struct.pack("<HHII", 0xFFFF, 0, 0, 0)
    out = b"GN" + struct.pack("<HHHI", 2, len(keys), nf, len(pal)) + loop + struct.pack("<H", len(arrows)) \
        + tables + b"".join(data)
    Path(args.out).write_bytes(out)
    print(f"wrote {args.out}: {len(out)} bytes (palettes {len(pal)}, keyframe data {sum(map(len, data))})")


if __name__ == "__main__":
    main()
