"""REJ1, dumps known not to work, through tools/nxc.py, on the made-up game of tape_game.py: the reason shown instead of the
plain refusal, by MD5 or CRC-32; the build unchanged; every rule of the block; what a writer refuses; the command line.
Needs the zx0 compressor (NXC_ZX0_DIR)."""
from __future__ import annotations

import hashlib
import os
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

import tape_game as G
import test_nexclash_dot as T
import test_nxc_tape as P

nxc = T.nxc
TMP = os.environ.get("TMPDIR")


def bad_dumps():
    """Two made-up dumps of the game that cannot work: a tape cut before its last level, and a .tzx with a level changed."""
    blocks = G.data_blocks()
    cut = G.tap(blocks[:-1])
    changed = list(blocks)
    changed[6] = G.rom_block(0x82, G.noise(b"another level b", 2500))
    return cut, G.tzx(changed)


@P.needs
class Rejects(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.patch, cls.nex, cls.tap, cls.tzx, cls.z80, cls.banks = P.made()
        cls.cut, cls.changed = bad_dumps()
        cls.with_rej = nxc.set_rejects(cls.patch, cls.tap, [(cls.cut, nxc.KIND_TAP, "Level b missing: get a whole tape"),
                                                            (cls.changed, nxc.KIND_TZX, "Bad copy: level b is not the game's")])

    def body(self) -> bytes:
        return dict(nxc.blocks(self.with_rej)[1])[nxc.REJECT_TAG]

    def with_body(self, body: bytes) -> bytes:
        def edit(bl, st):
            for e in bl:
                if e[0] == nxc.REJECT_TAG:
                    e[1] = body
        return T.rekey(self.with_rej, self.tap, edit)

    def test_the_reason_instead_of_the_plain_refusal(self) -> None:
        for dump, said in ((self.cut, "Level b missing: get a whole tape"), (self.changed, "Bad copy: level b is not the game's")):
            with self.subTest(said):
                with self.assertRaises(nxc.Wrong) as e:
                    nxc.apply(self.with_rej, game=dump)
                self.assertIn("known not to work: " + said, str(e.exception))
                with self.assertRaises(nxc.Wrong) as e:
                    nxc.apply(self.patch, game=dump)                 # without the block: the plain refusal
                self.assertNotIn("known not to work", str(e.exception))
        other = self.cut + b"\0"
        with self.assertRaises(nxc.Wrong) as e:
            nxc.apply(self.with_rej, game=other)
        self.assertNotIn("known not to work", str(e.exception))

    def test_the_clash_fix_off_refuses_as_the_loader_does(self) -> None:
        """Never the file handed back: a dump REJ1 names gets its message, any other file no target takes the plain refusal."""
        for chosen in (None, [], [1]):
            for game, said in ((self.cut, "known not to work: Level b missing: get a whole tape"),
                               (self.changed, "known not to work: Bad copy: level b is not the game's"),
                               (self.cut + b"\0", "not the game file this patch was made for")):
                with self.subTest(said=said, chosen=chosen):
                    with self.assertRaises(nxc.Wrong) as e:
                        nxc.original_with_pokes(self.with_rej, game, chosen)
                    self.assertIn(said, str(e.exception))
        self.assertEqual(nxc.original_with_pokes(self.with_rej, self.tap, None), nxc.original_with_pokes(self.patch, self.tap, None))

    def test_the_build_and_the_targets_are_unchanged(self) -> None:
        self.assertEqual(nxc.apply(self.with_rej, game=self.tap), self.nex)
        self.assertEqual(nxc.apply(self.with_rej, game=self.tzx), self.nex)
        self.assertEqual(nxc.targets(self.with_rej), nxc.targets(self.patch))
        self.assertEqual(nxc.blocks(self.with_rej)[0], nxc.blocks(self.patch)[0])     # the same nonce
        self.assertEqual([(k, n) for k, n, _, _, _ in nxc.rejects_of(self.with_rej)], [(nxc.KIND_TAP, len(self.cut)), (nxc.KIND_TZX, len(self.changed))])
        self.assertEqual(nxc.rejects_of(self.patch), [])

    def test_md5_or_crc(self) -> None:
        b = self.body()
        e = 1                                               # the first entry: kind, length, CRC, MD5, message
        crc_only = b[:e + 9] + bytes(16) + b[e + 25:]
        md5_only = b[:e + 5] + struct.pack("<I", zlib.crc32(self.cut) ^ 1) + b[e + 9:]
        for name, body in (("CRC-32 alone", crc_only), ("MD5 alone", md5_only)):
            with self.subTest(name):
                with self.assertRaises(nxc.Wrong) as x:
                    nxc.apply(self.with_body(body), game=self.cut)
                self.assertIn("known not to work", str(x.exception))
        neither = b[:e + 5] + struct.pack("<I", zlib.crc32(self.cut) ^ 1) + bytes(16) + b[e + 25:]
        with self.assertRaises(nxc.Wrong) as x:
            nxc.apply(self.with_body(neither), game=self.cut)
        self.assertNotIn("known not to work", str(x.exception))

    def test_every_rule_of_the_block(self) -> None:
        b = self.body()
        first = 1 + nxc.REJECT_FIXED + b[1 + 25]
        bad = {
            "no entries": b"\0",
            "33 entries": b"\x21" + b[1:],
            "a count past its entries": b"\x03" + b[1:],
            "a kind of 5": b[:1] + b"\x05" + b[2:],
            "a kind of 0": b[:1] + b"\x00" + b[2:],
            "an empty message": b[:26] + b"\x00" + b[27:],
            "a message of 65": b[:26] + b"\x41" + b[27:],
            "a control character": b[:27] + b"\x07" + b[28:],
            "a byte of 0x80": b[:27] + b"\x80" + b[28:],
            "a byte left over": b + b"\0",
            "cut short": b[:-1],
            "empty": b"",
        }
        for name, body in bad.items():
            with self.subTest(name):
                with self.assertRaises(nxc.Wrong) as e:
                    nxc.apply(self.with_body(body), game=self.tap)
                self.assertIn("known-dumps block", str(e.exception))
        def twice(bl, st):
            at = [i for i, e in enumerate(bl) if e[0] == nxc.REJECT_TAG][0]
            bl.insert(at, [nxc.REJECT_TAG, b"\x01" + b[1:first]])
        with self.assertRaises(nxc.Wrong):
            nxc.apply(T.rekey(self.with_rej, self.tap, twice), game=self.tap)
        self.assertEqual(nxc.apply(self.with_body(b"\x01" + b[1:first]), game=self.tap), self.nex)

    def test_what_a_writer_refuses(self) -> None:
        cases = {
            "a dump it accepts": [(self.tzx, nxc.KIND_TZX, "no")],
            "one twice": [(self.cut, nxc.KIND_TAP, "a"), (self.cut, nxc.KIND_TAP, "b")],
            "one it already names": [(self.cut, nxc.KIND_TAP, "again")],
            "an empty message": [(self.cut + b"x", nxc.KIND_TAP, "")],
            "65 characters": [(self.cut + b"x", nxc.KIND_TAP, "x" * 65)],
            "not ASCII": [(self.cut + b"x", nxc.KIND_TAP, "café")],
            "a line feed": [(self.cut + b"x", nxc.KIND_TAP, "two\nlines")],
            "33 dumps": [(self.cut + bytes(n), nxc.KIND_TAP, "n") for n in range(1, 32)],
        }
        for name, dumps in cases.items():
            with self.subTest(name):
                with self.assertRaises(nxc.Wrong):
                    nxc.set_rejects(self.with_rej, self.tap, dumps)
        self.assertEqual(len(nxc.rejects_of(nxc.set_rejects(self.with_rej, self.tap, [(self.cut + b"x", nxc.KIND_TAP, "x" * 64)]))), 3)
        self.assertEqual(nxc.rejects_of(nxc.drop_rejects(self.with_rej, self.tap)), [])
        self.assertNotIn(nxc.REJECT_TAG, [t for t, _ in nxc.blocks(nxc.drop_rejects(self.with_rej, self.tap))[1]])

    def test_nothing_of_a_dump_is_in_the_block(self) -> None:
        b = self.body()
        for dump in (self.cut, self.changed):
            for i in range(0, len(dump) - 16, 61):
                if len(set(dump[i:i + 16])) > 4:
                    self.assertNotIn(dump[i:i + 16], b)
        self.assertIn(hashlib.md5(self.cut).digest(), b)

    def test_the_command_line(self) -> None:
        tool = [sys.executable, "-W", "ignore", str(P.ROOT / "tools/nxc.py")]
        with tempfile.TemporaryDirectory(dir=TMP) as d:
            tmp = Path(d)
            for name, data in (("p.nxc", self.patch), ("g.tap", self.tap), ("cut.tap", self.cut), ("bad.tzx", self.changed)):
                (tmp / name).write_bytes(data)
            r = subprocess.run(tool + ["reject", str(tmp / "p.nxc"), str(tmp / "g.tap"), "-o", str(tmp / "r.nxc"),
                                       "--dump", "%s=Level b missing" % (tmp / "cut.tap"), "--dump", "%s=Bad copy" % (tmp / "bad.tzx")],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("known not to work: tap, %d bytes, MD5 %s: Level b missing" % (len(self.cut), hashlib.md5(self.cut).hexdigest()), r.stdout)
            r = subprocess.run(tool + [str(tmp / "r.nxc"), str(tmp / "cut.tap"), "-o", str(tmp / "x.nex")], capture_output=True, text=True)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("known not to work: Level b missing", r.stdout + r.stderr)
            for game, said in (("cut.tap", "known not to work: Level b missing"), ("bad.tzx", "known not to work: Bad copy"),
                               ("p.nxc", "not the game file this patch was made for")):
                with self.subTest("--original", game=game):
                    out = tmp / ("off_" + game + ".z80")
                    r = subprocess.run(tool + [str(tmp / "r.nxc"), str(tmp / game), "--original", "-o", str(out)], capture_output=True, text=True)
                    self.assertNotEqual(r.returncode, 0)
                    self.assertIn(said, r.stdout + r.stderr)
                    self.assertFalse(out.exists())                  # nothing written, least of all the file itself
            r = subprocess.run(tool + [str(tmp / "r.nxc"), str(tmp / "g.tap"), "--original", "-o", str(tmp / "off.z80")], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual((tmp / "off.z80").read_bytes(), nxc.original_with_pokes(self.patch, self.tap, None))
            r = subprocess.run(tool + [str(tmp / "r.nxc")], capture_output=True, text=True)
            self.assertIn("known not to work: tzx", r.stdout)
            r = subprocess.run(tool + ["reject", str(tmp / "r.nxc"), str(tmp / "g.tap"), "-o", str(tmp / "s.nxc"), "--clear"], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(nxc.rejects_of((tmp / "s.nxc").read_bytes()), [])


if __name__ == "__main__":
    unittest.main()
