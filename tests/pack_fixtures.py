"""A patch that names a picture pack, and packs for it (spec/NXB-FORMAT.md), for the tests of the routes that carry a
patch to a card: tools/make_release.py, INSTALL.NEX and tools/setup_card.py, and the update over Wi-Fi. The patch is
tests/vectors/vector_toggle.nxc, of the made-up tape game, with an nxb line for its "Smooth scrolling" toggle (kind 3:
it changes only what is shown) set by tools/nxc.py, as a packer sets it; making it needs no compressor."""
from __future__ import annotations

import struct
import sys
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "tools"))
import nxc  # noqa: E402

GAME_ID, FITS, CODEC = "tape-game-1986", "tape-game.scenery.1", "nxc.layer2-320x256-zx0@1"
PLACE = "5:256"             # 256 zero bytes in bank 5 of the tape game's build
VECTOR = HERE / "vectors" / "vector_toggle.nxc"
TAPE = HERE / "vectors" / "tape.tap"


def pack_bytes(game_id: str = GAME_ID, fits: str = FITS, codec: str = CODEC, machine: str = "spectrum-next",
               entries=((1, b"\x11" * 40), (2, b"\x22" * 24), (0x10000, b"\x33" * 8)), revision: int = 1) -> bytes:
    """A whole .nxb, 1.0: its header, its table and its entries, every CRC right."""
    table, body, at = b"", b"", 512 + 16 * len(entries)
    for key, data in entries:
        table += struct.pack("<IIII", key, at, len(data), zlib.crc32(data))
        body += data
        at += len(data)
    h = bytearray(512)
    h[0:4] = b"NXBP"
    h[4] = 1
    struct.pack_into("<HIHHIH", h, 6, 512, 512 + len(table) + len(body), len(entries), 16, zlib.crc32(table), revision)
    for off, text in ((24, machine), (88, game_id), (216, fits), (280, codec)):
        h[off:off + len(text)] = text.encode()
    struct.pack_into("<I", h, 508, zlib.crc32(bytes(h[:508])))
    return bytes(h) + table + body


def resealed(pack: bytes, at: int, value: int) -> bytes:
    """The pack with one byte changed and its header's CRC made right again: damage only the whole check finds."""
    b = bytearray(pack)
    b[at] = value
    struct.pack_into("<I", b, 508, zlib.crc32(bytes(b[:508])))
    return bytes(b)


def patch_with_pack(game_id: str = GAME_ID, fits: str = FITS) -> bytes:
    """The vector patch with its nxb line: nxb=GAME_ID FITS CHOICE 5:256, CHOICE its Smooth scrolling toggle."""
    f = VECTOR.read_bytes()
    choice = nxc.pack_toggles(f)[0]["choice"]
    out = nxc.set_field(f, TAPE.read_bytes(), "nxb", "%s %s %d %s" % (game_id, fits, choice, PLACE))
    assert nxc.pack_of(out) is not None
    return out


def plain_patch() -> bytes:
    """The vector patch as it is: no nxb line."""
    return VECTOR.read_bytes()
