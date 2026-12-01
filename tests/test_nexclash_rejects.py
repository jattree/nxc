"""The .NEXCLASH dot command with REJ1, dumps known not to work, on the Z80 harness, with the made-up game of tape_game.py:
whenever the game file is refused, the known-dumps part (read from the dot file only then) looks in the patch's folder for a
file of an entry's length and CRC-32 and shows that entry's message above the refusal; otherwise the plain refusal, as before.
Needs the zx0 compressor (NXC_ZX0_DIR)."""
from __future__ import annotations

import struct
import unittest
import zlib

import test_nexclash_dot as T
import test_nexclash_tape as NT
import test_nxc_rejects as R
import test_nxc_tape as P

nxc = T.nxc
KNOWN = "This dump is known not to work"
CUT = "Level b missing: get a whole tape"
CHANGED = "Bad copy: level b is not the game's, so it cannot be patched"   # longer than a row


@T.needs_tools
@unittest.skipUnless(T.ZX0_TOOL.exists(), "the zx0 compressor is missing: set NXC_ZX0_DIR")
class KnownDumps(T.Base):
    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.patch, cls.nex, cls.tap, cls.tzx, cls.z80, cls.banks = P.made()
        cls.cut, cls.changed = R.bad_dumps()
        flipped = bytearray(cls.tap)
        flipped[-2] ^= 1                                        # the target's length: refused only by its key
        cls.flipped = bytes(flipped)
        cls.rej = nxc.set_rejects(cls.patch, cls.tap, [(cls.cut, nxc.KIND_TAP, CUT), (cls.changed, nxc.KIND_TZX, CHANGED),
                                                       (cls.flipped, nxc.KIND_TAP, "One bit wrong")])

    def go(self, files, patch=None, keys=("enter",)):
        m = self.machine({"patch.nxc": self.rej if patch is None else patch, **files}, keys=keys)
        failed, message = m.run('"patch.nxc"')
        return m, failed, message

    def said(self, m, failed, message, text) -> None:
        self.assert_refused(m, failed, message, KNOWN)
        printed = m.printed.decode("latin-1")
        self.assertIn(text[:32], printed)
        self.assertIn(text[32:], printed)
        self.assertNotIn("Needs this game file:", printed)

    def test_a_known_dump_under_any_name(self) -> None:
        for files, text in (({"cut.tap": self.cut}, CUT), ({"game.tap": self.cut}, CUT), ({"SIDE A.TZX": self.changed}, CHANGED),
                            ({"other.txt": b"x" * 100, "z.tzx": self.changed}, CHANGED)):
            with self.subTest(files=sorted(files)):
                self.said(*self.go(files), text)

    def test_one_of_the_target_s_length_refused_by_its_key(self) -> None:
        for name in ("game.tap", "x.tap"):                      # under the target's name, and found by the folder's scan
            with self.subTest(name=name):
                self.said(*self.go({name: self.flipped}), "One bit wrong")

    def test_the_plain_refusal_otherwise(self) -> None:
        other = bytearray(self.tap)
        other[-3] ^= 1
        for files, plain in (({}, "Game not beside the patch"), ({"game.tap": b"x" * 99}, NT.WRONG),
                             ({"game.tap": bytes(other)}, NT.WRONG), ({"game.tap": self.cut + b"\0"}, NT.WRONG)):
            with self.subTest(files=sorted(files)):
                m, failed, message = self.go(files)
                self.assert_refused(m, failed, message, plain)
                self.assertNotIn(KNOWN, m.printed.decode("latin-1"))
        m, failed, message = self.go({"game.tap": self.cut}, patch=self.patch)          # without REJ1: as before
        self.assert_refused(m, failed, message, NT.WRONG)
        self.assertIn("Needs this game file:", m.printed.decode("latin-1"))

    def test_the_game_is_still_the_game(self) -> None:
        for files in ({"game.tap": self.tap}, {"game.tzx": self.tzx}, {"cut.tap": self.cut, "game.tap": self.tap}):
            with self.subTest(files=sorted(files)):
                m, failed, message = self.go(files)
                self.assertFalse(failed, message)
                self.assertEqual(bytes(m.written[NT.NEX]), self.nex)

    def test_by_crc_32_not_md5(self) -> None:
        body = dict(nxc.blocks(self.rej)[1])[nxc.REJECT_TAG]
        e = 1
        def with_body(b):
            def edit(bl, st):
                for x in bl:
                    if x[0] == nxc.REJECT_TAG:
                        x[1] = b
            return T.rekey(self.rej, self.tap, edit)
        crc_only = with_body(body[:e + 9] + bytes(16) + body[e + 25:])
        self.said(*self.go({"cut.tap": self.cut}, patch=crc_only), CUT)
        md5_only = with_body(body[:e + 5] + struct.pack("<I", zlib.crc32(self.cut) ^ 1) + body[e + 9:])
        m, failed, message = self.go({"cut.tap": self.cut}, patch=md5_only)      # this loader has no MD5
        self.assert_refused(m, failed, message, "Game not beside the patch")

    def test_a_damaged_block_is_damage(self) -> None:
        body = dict(nxc.blocks(self.rej)[1])[nxc.REJECT_TAG]
        first = 1 + nxc.REJECT_FIXED + body[1 + 25]
        bad = {"no entries": b"\0", "a kind of 5": body[:1] + b"\x05" + body[2:], "a message of 65": body[:26] + b"\x41" + body[27:],
               "a control character": body[:27] + b"\x07" + body[28:], "a byte left over": body + b"\0", "cut short": body[:-1]}
        for name, b in bad.items():
            with self.subTest(name):
                def edit(bl, st, b=b):
                    for x in bl:
                        if x[0] == nxc.REJECT_TAG:
                            x[1] = b
                m, failed, message = self.go({"cut.tap": self.cut}, patch=T.rekey(self.rej, self.tap, edit))
                self.assert_refused(m, failed, message, NT.DAMAGED)
        def twice(bl, st):
            at = [i for i, x in enumerate(bl) if x[0] == nxc.REJECT_TAG][0]
            bl.insert(at, [nxc.REJECT_TAG, b"\x01" + body[1:first]])
        m, failed, message = self.go({"cut.tap": self.cut}, patch=T.rekey(self.rej, self.tap, twice))
        self.assert_refused(m, failed, message, NT.DAMAGED)


if __name__ == "__main__":
    unittest.main()
