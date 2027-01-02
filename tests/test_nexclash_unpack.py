"""The unpack step (UNP1, TAP2, KIND_FILE: proposed): a packed file made of tape_game.py's made-up game, which the
patch's own small Z80 code turns back into its tape, in tools/nxc.py and in the .NEXCLASH command, byte for byte the same;
the same patch with its other targets; what a loader without the step does with it; and every refusal."""
from __future__ import annotations

import unittest

import tape_game as G
import test_nexclash_dot as T
import test_nxc_tape as P

nxc = T.nxc
NEX, Z80 = T.NEX, T.Z80
TEMP = "$/tmp/nxcunp.tap"
NAME = "Game [packed].$b"
XOR, HEAD = 0x5A, 17                                      # the packing: every byte XORed, after a 17-byte head
# LD A,(HL); XOR n; LD (DE),A; INC HL; INC DE; DEC BC; LD A,B; OR C; JR NZ; RET
CODE = bytes((0x7E, 0xEE, XOR, 0x12, 0x23, 0x13, 0x0B, 0x78, 0xB1, 0x20, 0xF5, 0xC9))


def packed(blocks) -> bytes:
    return G.noise(b"head", HEAD) + bytes(b ^ XOR for b in b"".join(blocks))


def recipe(blocks, code=CODE, **change) -> bytes:
    """Three pages of packed bytes at 0x6000, three to unpack to at 0xC000 less 0x2000, the code at 0x4000."""
    u = nxc.unpack_step()
    size = sum(map(len, blocks))
    n = -(-size // u.PAGE)
    places = [(HEAD + k * u.PAGE, min(u.PAGE, size - k * u.PAGE), 1 + k, 0) for k in range(n)]
    outs, at = [], 0
    for b in blocks:
        while b:
            page, off = divmod(at, u.PAGE)
            k = min(len(b), u.PAGE - off)
            outs.append((1 + n + page, off, k))
            at, b = at + k, b[k:]
    parts = dict(pages=1 + 2 * n, placements=places, pieces=[(0, 0, code)],
                 runs=[([0] + list(range(1, 1 + 2 * n)) + [None] * (5 - 2 * n), 0, size, 0x6000 + n * u.PAGE, 0x6000, 0x4000)], outputs=outs)
    return u.recipe(**{**parts, **change})


def sealed(patch: bytes, game: bytes, plain: bytes) -> bytes:
    """The patch with its UNP1's recipe replaced by other bytes, unchecked, and its check made again."""
    nonce, bl, st, _ = T.unlocked(patch, game)
    out = [[t, d[:3] + st.block(b"UNP1", d[0])(nxc.zx0(plain)) if t == b"UNP1" else d] for t, d in bl]
    return nxc.seal(patch[:nxc.CHECK_AT], out, st)


@T.needs_tools
@unittest.skipUnless(T.ZX0_TOOL.exists(), "the zx0 compressor is missing: set NXC_ZX0_DIR")
class Unpack(T.Base):
    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.base, cls.nex, cls.tap, cls.tzx, cls.z80, cls.banks = P.made()
        cls.blocks = G.data_blocks()
        cls.game = packed(cls.blocks)
        cls.recipe = recipe(cls.blocks)
        cls.patch = nxc.add_target(cls.base, cls.tap, cls.game, nxc.KIND_FILE, dict(file=NAME), recipe=cls.recipe)

    def go(self, patch=None, files=None, keys=("enter",), **options):
        m = self.machine({"patch.nxc": self.patch if patch is None else patch, **({NAME: self.game} if files is None else files)}, keys=keys, **options)
        failed, message = m.run('"patch.nxc"')
        return m, failed, message

    def made_it(self, m, failed, message, name, want) -> None:
        self.assertFalse(failed, message)
        self.assertEqual(m.clean(), [])
        self.assertEqual(bytes(m.written[name]), want)
        self.assertEqual(sorted(m.written), [name])            # the plain tape is deleted

    def refused(self, m, failed, message, want) -> None:
        self.assertTrue(failed)
        self.assertEqual(message, want)
        self.assertEqual(m.clean(), [])
        self.assertEqual(sorted(m.written), [])

    def test_the_tool_makes_the_same_nex_from_every_target(self) -> None:
        for game in (self.game, self.tap, self.tzx):
            self.assertEqual(nxc.apply(self.patch, game=game), self.nex)
        self.assertEqual(nxc.original_with_pokes(self.patch, self.game, [1]), nxc.original_with_pokes(self.patch, self.tap, [1]))

    def test_the_loader_makes_what_the_tool_makes(self) -> None:
        m, failed, message = self.go()
        self.made_it(m, failed, message, NEX, self.nex)
        self.assertEqual(m.unpacks, 1)
        m, failed, message = self.go(keys=["1", "enter"])
        self.made_it(m, failed, message, NEX, nxc.apply(self.patch, game=self.game, chosen=[1]))
        m, failed, message = self.go(files={"other.bin": self.game})
        self.made_it(m, failed, message, NEX, self.nex)

    def test_the_clash_fix_off(self) -> None:
        for keys, chosen in ((["2", "enter"], []), (["1", "2", "enter"], [1])):
            m, failed, message = self.go(keys=keys)
            want = nxc.original_with_pokes(self.patch, self.game, chosen)
            self.made_it(m, failed, message, NEX if want[:4] == b"Next" else Z80, want)

    def test_the_other_targets_are_as_before(self) -> None:
        for files in ({"game.tap": self.tap}, {"game.tzx": self.tzx}):
            m, failed, message = self.go(files=files)
            self.made_it(m, failed, message, NEX, self.nex)
            self.assertEqual(m.unpacks, 0)

    def test_a_loader_without_the_step_still_takes_the_other_targets(self) -> None:
        binary, symbols = T.H.assemble([("OPT_UNPACK | OPT_RULES", "OPT_RULES"), ("        ret     z\n        cp      KIND_FILE\n", "")])
        m, failed, message = self.go(files={"game.tap": self.tap}, binary=binary, symbols=symbols)
        self.made_it(m, failed, message, NEX, self.nex)
        m, failed, message = self.go(binary=binary, symbols=symbols)
        self.assertTrue(failed)
        self.assertEqual((m.clean(), sorted(m.written)), ([], []))

    def test_only_packed_targets_need_the_flag(self) -> None:
        self.assertEqual(nxc.options_for([nxc.KIND_FILE])[1], nxc.OPT_TAPE | nxc.OPT_UNPACK)
        self.assertEqual(nxc.options_for([nxc.KIND_TAP, nxc.KIND_FILE])[1], nxc.OPT_TAPE)
        self.assertEqual(nxc.options_for([nxc.KIND_TAP | nxc.KIND_SET, nxc.KIND_FILE])[1], nxc.OPT_TAPE | nxc.OPT_TAPE_SET)
        self.assertEqual(nxc.options_for([nxc.KIND_Z80, nxc.KIND_FILE])[1], 0)
        def say_all_packed(bl, st):
            for e in bl:
                if e[0] == b"OPT1":
                    e[1] = bytes((e[1][0], e[1][1] | nxc.OPT_UNPACK)) + e[1][2:]
        with self.assertRaisesRegex(nxc.Wrong, "every target is packed"):
            nxc.apply(T.rekey(self.patch, self.tap, say_all_packed), game=self.tap)

    def test_a_changed_game_file(self) -> None:
        bad = bytearray(self.game)
        bad[5000] ^= 1
        m, failed, message = self.go(files={NAME: bytes(bad)})
        self.refused(m, failed, message, "Wrong game file for this patch")
        with self.assertRaises(nxc.Wrong):
            nxc.apply(self.patch, game=bytes(bad))

    def test_a_damaged_recipe(self) -> None:
        plain = self.recipe
        places = plain[2]
        first_piece = 3 + 8 * places + 1
        def put(at, value):
            d = bytearray(plain)
            d[at:at + len(value)] = value
            return bytes(d)
        new = "Unpacker too new for this loader"
        bad = "Patch damaged: get it again"
        for what, d, want in (("another method", put(0, b"\x02"), new), ("no pages", put(1, b"\0"), bad), ("too many pages", put(1, b"\x19"), bad),
                              ("a placement's page", put(8, b"\x18"), bad), ("a placement past its page", put(9, b"\x01\x00"), bad),
                              ("a placement of nothing", put(6, b"\0\0"), bad), ("a placement past the file", put(3, b"\xff\xff"), "Game file is damaged"),
                              ("a piece past its page", put(first_piece + 1, b"\xff\x1f"), bad), ("a byte after", plain + b"\0", bad),
                              ("a byte short", plain[:-1], bad)):
            with self.subTest(what):
                patch = sealed(self.patch, self.game, d)
                with self.assertRaises(nxc.Wrong):
                    nxc.apply(patch, game=self.game)
                m, failed, message = self.go(patch)
                self.refused(m, failed, message, want)
                m, failed, message = self.go(patch, files={"game.tap": self.tap})
                self.made_it(m, failed, message, NEX, self.nex)         # only its own target is lost

    def test_what_the_code_may_not_do(self) -> None:
        for what, code in (("a port", b"\xdb\xfe"), ("interrupts", b"\xfb"), ("HALT", b"\x76"), ("the ROM", b"\xcd\x00\x00\xc9"), ("RST", b"\xcf"),
                           ("the stack moved", b"\x31\x00\x60"), ("IX", b"\xdd\xe5"), ("the other registers", b"\xd9"), ("AF'", b"\x08"),
                           ("the 8K below", b"\x32\x00\x30"), ("for ever", b"\x18\xfe"), ("IM", b"\xed\x56")):
            with self.subTest(what), self.assertRaises(nxc.Wrong):
                u = nxc.unpack_step()
                most, u.INSTRUCTIONS_MAX = u.INSTRUCTIONS_MAX, 100000
                try:
                    nxc.add_target(self.base, self.tap, self.game, nxc.KIND_FILE, dict(file=NAME), recipe=recipe(self.blocks, code + b"\xc9"))
                finally:
                    u.INSTRUCTIONS_MAX = most

    def test_too_little_memory(self) -> None:
        whole = next(n for n in range(9, 60) if not self.go(free_pages=n)[1])
        for n in range(9, whole):
            m, failed, message = self.go(free_pages=n)
            self.assertTrue(failed)
            self.assertIn("RAM", message)
            self.assertEqual((m.clean(), sorted(m.written)), ([], []))

    def test_each_read_and_write_that_fails(self) -> None:
        m, _, _ = self.go()
        reads, writes = m.reads, m.writes
        for k in range(1, writes + 1):
            m, failed, message = self.go(fail_write=k)
            self.assertTrue(failed, k)
            self.assertEqual((m.clean(), sorted(m.written)), ([], []), k)
        refused = 0
        for k in range(reads - 60, reads + 1):
            m, failed, message = self.go(fail_read=k)
            self.assertEqual(m.clean(), [], k)
            self.assertNotIn(TEMP, m.written, k)
            refused += failed
            if not failed:
                self.assertEqual(bytes(m.written[NEX]), self.nex)
        self.assertGreater(refused, 30)
        m, failed, message = self.go(fail_create=True)
        self.refused(m, failed, message, "Cannot write to /tmp")

    def test_the_game_is_never_written_over(self) -> None:
        m, failed, message = self.go(files={"NxcUnp.Tap": self.game})
        self.refused(m, failed, message, "Rename the game file: NXCUNP.TAP")
        self.assertEqual(m.files["nxcunp.tap"], self.game)


if __name__ == "__main__":
    unittest.main()
