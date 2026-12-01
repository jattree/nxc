#!/usr/bin/env python3
"""Writes the NXC Games launcher's test patches in this folder (tests/test_nxc_launcher.py), from bytes made here and
in tests/tape_game.py: nothing in them comes from any game. The same output every time. Needs the zx0 compressor
(NXC_ZX0_DIR); the tests do not. A folder of its own, as tests/test_vectors.py lists what tests/vectors holds.

    python tests/vectors/launcher/make_launcher_vectors.py

- launcher_game.z80: a made-up 128K-less game whose banks are noise, so that its file is 49K and holds a screen's worth
  of bytes at any offset under 40,000;
- launcher_nex.nxc: its patch, with a loading screen of every ink, paper and bright, over noise, and build_screen=nex;
- launcher_off.nxc: the same patch with build_screen=1000 (the game file's own bytes from there);
- launcher_set.nxc: tests/vectors' tape set (tapeset_a.tap, tapeset_b.tzx) with the same loading screen, build_screen=nex.
"""
import struct, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
VECTORS = HERE.parent
sys.path.insert(0, str(VECTORS.parent.parent / "tools"))
sys.path.insert(0, str(VECTORS.parent))
sys.path.insert(0, str(VECTORS))
import nxc  # noqa: E402
import tape_game as G  # noqa: E402
import make_vectors as V  # noqa: E402

NONCE = bytes(range(0x50, 0x60))
MASTER = bytes(range(0xE0, 0xF0))
OFFSET = 1000


def screen() -> bytes:
    """Noise for the bitmap; the attributes every ink, paper and bright in turn (no flash)."""
    return V.noise(b"launcher screen", 6144) + bytes(i % 128 for i in range(768))


def with_screen(nex: bytes) -> bytes:
    """A .nex with a ULA loading screen put between its header and its banks."""
    head = bytearray(nex[:512])
    head[10] = 2
    return bytes(head) + screen() + nex[512:]


def game_banks() -> dict:
    return {bank: V.noise(b"launcher bank %d" % bank, 16384) for bank in (5, 2, 0)}


def main() -> None:
    b = game_banks()
    game = V.z80_v3(b)
    (HERE / "launcher_game.z80").write_bytes(game)
    out = dict(b)
    out[10] = V.noise(b"launcher start-up", 400).ljust(16384, b"\0")
    head = bytearray(512)
    head[0:8] = b"NextV1.2"
    head[9] = len(out)
    head[14:16] = struct.pack("<H", 0xC000)
    for bank in out:
        head[18 + bank] = 1
    nex = with_screen(bytes(head) + b"".join(out[bank] for bank in nxc.ORDER if bank in out))
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        (tmp / "launcher_game.z80").write_bytes(game)
        (tmp / "o.nex").write_bytes(nex)
        patch, _ = nxc.make(str(tmp / "launcher_game.z80"), str(tmp / "o.nex"),
                            dict(title="Launcher Vector: A Picture of Every Colour (Test)", file="launcher_game.z80"),
                            dict(publisher="Nobody At All Software Limited, 2026", patch_by="Vector", build="synthetic"),
                            nonce=NONCE, master=MASTER, rom=1, proof=dict(replay="none: synthetic", hardware="none"),
                            trainer_blocks=[nxc.trn1("Lives", [(2, 16000, 0xAB)])])
    patch = nxc.set_version(patch, game, "1.2")
    (HERE / "launcher_nex.nxc").write_bytes(nxc.set_field(patch, game, "build_screen", "nex"))
    (HERE / "launcher_off.nxc").write_bytes(nxc.set_field(patch, game, "build_screen", str(OFFSET)))

    blocks = G.data_blocks()
    banks = G.start_banks(blocks)
    z80 = G.start_z80(banks, packed=True)
    tnex, extra = G.build(banks, blocks, nxc.ORDER)
    tnex = with_screen(tnex)
    a, bb = (VECTORS / "tapeset_a.tap").read_bytes(), (VECTORS / "tapeset_b.tzx").read_bytes()
    files = nxc.FileSet([a, bb], [nxc.KIND_TAP, nxc.KIND_TZX])
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        for n, data in (("tapeset_a.tap", a), ("tapeset_b.tzx", bb), ("tape_start.z80", z80), ("o.nex", tnex)):
            (tmp / n).write_bytes(data)
        patch, _ = nxc.make([str(tmp / "tapeset_a.tap"), str(tmp / "tapeset_b.tzx")], str(tmp / "o.nex"),
                            dict(title="Launcher Set Vector", file=["tapeset_a.tap", "tapeset_b.tzx"]),
                            dict(publisher="Nobody, 2026", patch_by="Vector", build="synthetic"), nonce=NONCE,
                            master=MASTER, rom=1, proof=dict(replay="none: synthetic", hardware="none"),
                            start=str(tmp / "tape_start.z80"), tape_banks=extra)
    (HERE / "launcher_set.nxc").write_bytes(nxc.set_field(patch, files, "build_screen", "nex"))
    print("wrote the launcher's vectors in", HERE)


if __name__ == "__main__":
    main()
