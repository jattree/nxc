"""The patching look (firmware/nexclash.asm, "the patching look"): while the build runs, 64 dots round the border,
Fogjaw eating them with PaTcHiNg behind him, all hardware sprites over the border, his place the build's progress. On the
Z80 harness, with ports $303B, $57 and $5B and the NextREGs recorded (nexclash_harness.py): every sprite at every step
against a model of the owner's mock-up (pac3.py's numbers), the patterns made, the place never going back and reaching the
end only when the file is closed, and every sprite hidden, NextReg $15 and the page given back after a build, a refusal
and a start from the build cache; with no page to spare, no look and the same file. The files written are checked byte
for byte against tools/nxc.py, as in the other tests. Needs the zx0 compressor (NXC_ZX0_DIR)."""
from __future__ import annotations

import os
import random
import struct
import tempfile
import unittest
from pathlib import Path

import test_nexclash_cache as C
import test_nexclash_dot as T
import test_nexclash_pack as P
import test_nxc_tape as TT

H = T.H
nxc = T.nxc
NEX = T.NEX
Z80 = T.Z80
RING = 1024
JAWS = (0, 1, 2, 1)                                    # open, half, shut, half: a bite for each 16
JAW_FLAGS = (0x00, 0x02, 0x08, 0x0E)                   # facing the way he goes: as drawn, turned down, mirrored, turned up
LETTER_FLAGS = (0x00, 0x02, 0x0C, 0x0E)                # upright, turned, upside down, turned back
TRAIL = ((-16, -8), (-8, -16), (0, -8), (-8, 0))       # his trail half's top left from his place, by side
FACE = ((0, -8), (-8, 0), (-16, -8), (-8, -16))
DOT_COLOURS = (0xE0, 0xF0, 0xFC, 0x1C, 0x1F, 0x13, 0xE7)   # red, orange, yellow, green, cyan, blue, magenta
LIME, CREAM, SEE = 0xDC, 0xFF, 0xE3
WORD = "PaTcHiNgpAtChInG"


def at(d: int) -> tuple[int, int, int]:
    """The ring (16,16)-(304,240), 1,024 round clockwise from its top left: x, y and side of the point d along, a corner
    on the side before it."""
    d %= RING
    for side, (length, start, step) in enumerate(((288, (16, 16), (1, 0)), (224, (304, 16), (0, 1)),
                                                  (288, (304, 240), (-1, 0)), (224, (16, 240), (0, -1)))):
        if d <= length or side == 3:
            return start[0] + step[0] * d, start[1] + step[1] * d, side
        d -= length
    raise AssertionError


def attrs(x: int, y: int, flags: int, pattern: int) -> list[int]:
    return [x & 0xFF, y & 0xFF, flags | (x >> 8 & 1), 0x80 | pattern]


def model(p: int) -> list[list[int] | None]:
    """The 74 sprites the look shows with Fogjaw at p (0 to 1,024); None for hidden."""
    out: list[list[int] | None] = []
    for n in range(1, 65):                             # dot n at 16n, gone once 16n <= p + 4 (the mock-up's q > dist + 4)
        x, y, _ = at(16 * n)
        out.append(attrs(x - 8, y - 8, 0, 7 if n == 64 else n % 7) if 16 * n > p + 4 else None)
    if p >= RING:
        return out + [None] * 10
    for k in range(8):                                 # the word, its last letter nearest him, 22 then every 10 behind
        q = p - 22 - 10 * k
        if q < 0:
            out.append(None)
            continue
        x, y, side = at(q)
        colour = ((k + (p >> 3)) & 1) * 16
        case = ((p >> 5) & 1) * 8
        out.append(attrs(x - 8, y - 8, LETTER_FLAGS[side], 14 + colour + case + 7 - k))
    x, y, side = at(p)
    frame = 8 + 2 * JAWS[(p >> 2) & 3]
    for half, offsets in ((0, TRAIL), (1, FACE)):
        dx, dy = offsets[side]
        out.append(attrs(x + dx, y + dy, JAW_FLAGS[side], frame + half))
    return out


def z80_case() -> tuple[bytes, bytes]:
    """(patch, game): a 128K .z80 made here and its .nex with eight banks more; 1 Lives (a POKE in bank 2), 2 the fix."""
    rng = random.Random(7)
    banks = {b: T.random_bank(rng, b) for b in range(8)}
    game = T.snapshot_paged(banks, 54, 4)
    out = dict(banks)
    for b in range(8, 16):
        out[b] = bytes((b * 5 + (i >> 8)) & 255 for i in range(16384))
    head = bytearray(512)
    head[0:8] = b"NextV1.2"
    head[9] = len(out)
    for b in out:
        head[18 + b] = 1
    struct.pack_into("<HH", head, 12, 0xDFFE, 0xC000)
    nex = bytes(head) + b"".join(out[b] for b in nxc.ORDER if b in out)
    with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as d:
        (Path(d) / "game.z80").write_bytes(game)
        (Path(d) / "out.nex").write_bytes(nex)
        patch, _ = nxc.make(str(Path(d) / "game.z80"), str(Path(d) / "out.nex"), dict(title="Made Up", file="game.z80", length=len(game)),
                            dict(build="test", publisher="Tester, 2026"), trainer_blocks=[nxc.trn1("Lives", [(2, 0x0123, 0xAB)])], rules=[])
    return patch, game


class Look:
    """Checks on one run's record."""

    def check_frames(self, m: H.Machine) -> None:
        """Every step: all 74 sprites as the model has them."""
        self.assertTrue(m.look_log, "the look never drew")
        for p, sprites in m.look_log:
            want = model(p)
            for n, w in enumerate(want):
                if w is None:
                    self.assertFalse(sprites[n][3] & 0x80, f"sprite {n} shown at {p}")
                else:
                    self.assertEqual(sprites[n], w, f"sprite {n} at {p}")

    def check_progress(self, m: H.Machine, at_close: list[int]) -> list[int]:
        """Never back; the end (the last dot eaten) only once the file is closed; the end at last."""
        places = [p for p, _ in m.look_log]
        self.assertEqual(places[0], 0)
        self.assertEqual(places, sorted(places), "Fogjaw went back")
        self.assertEqual(places[-1], RING)
        self.assertTrue(at_close and at_close[0] < RING, "the lap was over before the file was closed")
        return places

    def check_put_back(self, m: H.Machine) -> None:
        self.assertEqual(m.clean(), [])                 # (sprites hidden, NextREGs as they were, every page given back)
        self.assertEqual([n for n, s in enumerate(m.sprites) if s[3] & 0x80], [])
        self.assertEqual(m.nextregs[0x15], 0)
        self.assertNotIn(m.look_page, m.allocated)


@T.needs_tools
@unittest.skipUnless(T.ZX0_TOOL.exists(), "the zx0 compressor is missing: set NXC_ZX0_DIR")
class MadeUp(unittest.TestCase, Look):
    """The made-up 128K game of test_nexclash_pack: 1 Lives, 2 the fix, 3 Enhanced colours (Red), 4 Smooth."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.binary, cls.symbols = H.assemble()
        cls.patch, cls.game = P.made_up()
        cls.pak = nxc.with_pak(cls.patch, cls.game)

    def run_it(self, patch, keys=("enter",), **options):
        options.setdefault("total_pages", 224)
        m = H.Machine(self.binary, self.symbols, {"patch.nxc": patch, "game.z80": self.game}, keys=list(keys), **options)
        at_close: list[int] = []
        m.set_phases(["close_out"])
        m.callbacks["close_out"] = lambda: at_close.append(max((p for p, _ in m.look_log), default=-1))
        failed, message = m.run('"patch.nxc"')
        return m, failed, message, at_close

    def test_packed(self) -> None:
        m, failed, message, at_close = self.run_it(self.pak)
        self.assertFalse(failed, message)
        self.assertEqual(bytes(m.written[NEX]), nxc.apply_packed(self.pak, self.game))
        self.check_frames(m)
        places = self.check_progress(m, at_close)
        self.assertGreater(len(set(places)), 48)        # many small steps, more than the build's banks
        self.assertLess(max(b - a for a, b in zip(places, places[1:])), 128)
        self.check_put_back(m)

    def test_bare_and_its_menu(self) -> None:
        for keys, patch in ((["3", "enter"], self.patch), (["space"], self.patch)):     # a set, so not packed; SPACE
            with self.subTest(keys=keys):
                m, failed, message, at_close = self.run_it(patch, keys)
                self.assertFalse(failed, message)
                self.check_frames(m)
                places = self.check_progress(m, at_close)
                self.assertGreater(len(set(places)), 48)
                self.check_put_back(m)

    def test_the_patterns(self) -> None:
        m, failed, message, _ = self.run_it(self.pak)
        self.assertFalse(failed, message)
        pat = lambda n: m.patterns[n * 256:(n + 1) * 256]
        for n, colour in enumerate(DOT_COLOURS + (CREAM,)):
            lo, hi = (5, 12) if n == 7 else (7, 10)
            self.assertEqual(pat(n), bytes(colour if lo <= x < hi and lo <= y < hi else SEE for y in range(16) for x in range(16)))
        for n, ch in enumerate(WORD):                  # the letters from the menu's font (the harness's made-up one)
            glyph = H.font_glyph(ord(ch))
            for c, colour in ((0, LIME), (1, CREAM)):
                want = bytes(colour if 4 <= x < 12 and 4 <= y < 12 and glyph[y - 4] & (0x80 >> (x - 4)) else SEE
                             for y in range(16) for x in range(16))
                self.assertEqual(pat(14 + c * 16 + n), want, ch)
        for f in range(3):                              # Fogjaw: lime, cream, see-through, the trail as it is in each
            halves = [pat(8 + 2 * f), pat(9 + 2 * f)]
            self.assertTrue(all(set(h) <= {LIME, CREAM, SEE} for h in halves))
            self.assertEqual(halves[0], pat(8), "the trail half changed with the jaw")
        self.assertNotEqual(pat(9), pat(11))
        self.assertNotEqual(pat(11), pat(13))
        self.assertGreater(pat(9).count(CREAM), pat(13).count(CREAM))     # the teeth covered as he shuts

    def test_a_refusal_puts_it_all_back(self) -> None:
        for n in (2, 5):                                # writes fail once the look is going
            with self.subTest(write=n):
                m, failed, message, _ = self.run_it(self.pak, fail_write=n)
                self.assertTrue(failed)
                self.assertEqual(message, "Cannot write to /tmp")
                self.assertIsNotNone(m.look_page)
                self.assertTrue(m.look_log)
                self.check_put_back(m)

    def test_no_page_to_spare_no_look(self) -> None:
        m, failed, message, _ = self.run_it(self.pak, free_pages=8)    # the menu's, six and the packing's
        self.assertFalse(failed, message)
        self.assertEqual(bytes(m.written[NEX]), nxc.apply_packed(self.pak, self.game))
        self.assertIsNone(m.look_page)
        self.assertEqual(m.look_log, [])
        self.assertNotIn(0x15, {k for k, v in m.nextregs.items() if v != m.nextregs_at_start.get(k)})
        self.assertEqual(m.clean(), [])

    def test_a_menu_nex_takes_its_page_when_it_needs_it(self) -> None:
        # SPACE with no set chosen: six pages for the build, the look's, then three for the sets the menu .nex carries.
        # With only the menu's, six and three to be had, the menu .nex's sets take the look's page, and it stops.
        m, failed, message, _ = self.run_it(self.patch, ["space"])
        self.assertFalse(failed, message)
        whole = bytes(m.written[NEX])
        m, failed, message, _ = self.run_it(self.patch, ["space"], free_pages=10)
        self.assertFalse(failed, message)
        self.assertEqual(bytes(m.written[NEX]), whole)
        self.assertIsNotNone(m.look_page)
        places = [p for p, _ in m.look_log]
        self.assertTrue(places and places[-1] < RING)            # it stopped where it was
        self.check_put_back(m)

    def test_the_fix_off_with_a_trainer(self) -> None:
        patch, game = z80_case()
        m = H.Machine(self.binary, self.symbols, {"patch.nxc": patch, "game.z80": game}, keys=["1", "2", "enter"], total_pages=224)
        at_close: list[int] = []
        m.set_phases(["close_out"])
        m.callbacks["close_out"] = lambda: at_close.append(max((p for p, _ in m.look_log), default=-1))
        failed, message = m.run('"patch.nxc"')
        self.assertFalse(failed, message)
        self.assertEqual(bytes(m.written[Z80]), nxc.original_with_pokes(patch, game, [1]))
        self.check_frames(m)
        self.check_progress(m, at_close)
        self.check_put_back(m)


@TT.needs
class Tape(unittest.TestCase, Look):
    """The made-up tape game of test_nexclash_cache, built, then started again from the build cache, and with the fix off."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.binary, cls.symbols = H.assemble()
        cls.patch, cls.tap, cls.tzx = C.make_patch(big=False)

    def start(self, card, keys=()):
        m = H.Machine(self.binary, self.symbols, card, keys=list(keys) + ["enter"], total_pages=224, system_dirs=("/tmp", "/nxc"))
        at_close: list[int] = []
        m.set_phases(["close_out"])
        m.callbacks["close_out"] = lambda: at_close.append(max((p for p, _ in m.look_log), default=-1))
        failed, message = m.run('"patch.nxc"')
        self.assertFalse(failed, message)
        after = {k: bytes(v) for k, v in m.files.items()}
        after.update({k: bytes(v) for k, v in m.written.items()})
        return m, after, at_close

    def test_a_build_then_the_cache(self) -> None:
        m, card, at_close = self.start({"patch.nxc": self.patch, "game.tap": self.tap})
        self.assertIn(NEX, m.created)
        self.check_frames(m)
        self.check_progress(m, at_close)
        self.check_put_back(m)
        m, card, at_close = self.start(card)
        self.assertNotIn(NEX, m.created)                # from the cache: no file made, a quick lap at the end
        self.check_frames(m)
        self.assertEqual([p for p, _ in m.look_log], list(range(0, RING + 1, 16)))
        self.check_put_back(m)

    def test_the_fix_off(self) -> None:
        for keys in (["3"], ["3", "1"]):                # off, and off with a trainer: built from the tape all the same
            with self.subTest(keys=keys):
                m, card, at_close = self.start({"patch.nxc": self.patch, "game.tap": self.tap}, keys)
                self.check_frames(m)
                self.check_progress(m, at_close)
                self.check_put_back(m)


if __name__ == "__main__":
    unittest.main()
