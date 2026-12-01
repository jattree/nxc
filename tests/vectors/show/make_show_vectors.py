#!/usr/bin/env python3
"""Writes the show pack test vectors in this folder from frames made here (nothing in them comes from any game), for the
launcher's Z80 player to be checked against: GAMES.TXT (three made-up games), SHOW.IDX and a clip file for each game
in SHOW/A/, SHOW/B/ and SHOW/G/, and FRAMES.BIN, each entry's frames in index order, W x H bytes each, row by row. The zx0 reel needs the zx0 compressor (NXC_ZX0_DIR) to be written; checking the files does not.

    python tests/vectors/show/make_show_vectors.py
"""
import hashlib, os, struct, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent.parent / "tools"))
import show_pack as S  # noqa: E402

GAMES = (b"NXC games 1\r\n"
         b"Alpha\tAlpha (1984)(Nobody)\tAlpha (1984)(Nobody).nxc\tNobody\t1.0\t\t\t0\talpha.z80*49179\r\n"
         b"Beta\tBeta (1985)(Nobody)\tBeta (1985)(Nobody).nxc\tNobody\t1.0\t\t\t0\tbeta.z80*49179\r\n"
         b"Gamma\tGamma (1986)(Nobody)\tGamma (1986)(Nobody).nxc\tNobody\t1.0\t\t\t0\tgamma.z80*49179\r\n")
INK = (0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x03, 0xE0, 0xE3, 0x1C, 0x1F, 0xFC, 0xFF)


def noise(label, size):
    out, n = bytearray(), 0
    while len(out) < size:
        out += hashlib.sha256(label + struct.pack("<I", n)).digest()
        n += 1
    return bytes(INK[b % len(INK)] for b in out[:size])


def scene(w, h, t, label=b"scene"):
    """Stripes of scenery, a block moving across them, a dot of every colour."""
    f = bytearray(INK[(y // 6) % 8] for y in range(h) for _ in range(w))
    for y in range(h // 3, h // 3 + 8):
        for x in range(t * 3 % (w - 8), t * 3 % (w - 8) + 8):
            f[y * w + x] = 0xFF if (x + y) % 3 else 0xE0
    for i, c in enumerate(INK):
        f[(h - 1) * w + (i % w)] = c
    return bytes(f)


def entries():
    out = []
    reel = [scene(32, 24, t) for t in range(6)]
    data, loop, largest = S.encode(reel, 32, 24)
    out.append(dict(folder="Alpha (1984)(Nobody)", patch="Alpha (1984)(Nobody).nxc",
                    row=0, type=S.TYPES["reel"], flags=S.E_LOOPS, width=32, height=24, x=64, y=48,
                    frames=6, period=2, build=1, data=data, loop=loop, largest=largest, frames_list=reel))
    orig = scene(48, 40, 2)
    new = bytearray(orig)
    for k in range(0, len(new), 7):
        new[k] = 0x1C
    wipe = [orig, bytes(new)]
    data, loop, largest = S.encode(wipe, 48, 40)
    out.append(dict(folder="Alpha (1984)(Nobody)", patch="Alpha (1984)(Nobody).nxc",
                    row=0, type=S.TYPES["wipe"], flags=S.E_LOOPS, width=48, height=40, x=56, y=40,
                    frames=2, period=0, build=3, data=data, loop=loop, largest=largest, frames_list=wipe))
    card = [noise(b"card", 160 * 120)]
    data, loop, largest = S.encode(card, 160, 120, loops=False)
    out.append(dict(folder="Beta (1985)(Nobody)", patch="Beta (1985)(Nobody).nxc",
                    row=1, type=S.TYPES["card"], flags=0, width=160, height=120, x=0, y=0,
                    frames=1, period=0, build=0, data=data, loop=loop, largest=largest, frames_list=card))
    big = [scene(160, 120, t) for t in range(4)]
    data, loop, largest = S.encode(big, 160, 120, zx0=True)
    out.append(dict(folder="Gamma (1986)(Nobody)", patch="Gamma (1986)(Nobody).nxc",
                    row=2, type=S.TYPES["reel"], flags=S.E_LOOPS | S.E_ZX0, width=160, height=120,
                    x=0, y=0, frames=4, period=4, build=0, data=data, loop=loop, largest=largest, frames_list=big))
    return out


def main():
    es = entries()
    idx, clips = S.write_pack(GAMES, es)
    head, table, read = S.read_index(idx, GAMES)
    frames = b""
    for e in read:
        match = next(x for x in es if (x["name"], x["offset"]) == (e["name"], e["offset"]))
        assert S.decode_entry(clips[S.card_path(e)], e) == match["frames_list"]
        frames += b"".join(match["frames_list"])
    import shutil
    for old in HERE.glob("SHOW*"):
        shutil.rmtree(old) if old.is_dir() else old.unlink()
    files = [("GAMES.TXT", GAMES), ("SHOW.IDX", idx), ("FRAMES.BIN", frames)] + sorted(clips.items())
    for name, data in files:
        (HERE / name).parent.mkdir(parents=True, exist_ok=True)
        (HERE / name).write_bytes(data)
    print("wrote %s: %d entries in %d game files" % (HERE, len(read), len(clips)))


if __name__ == "__main__":
    os.environ.setdefault("NXC_ZX0_DIR", str(HERE.parent.parent.parent / "tools" / "zx0bin"))
    main()
