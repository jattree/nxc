"""The build cache of the .NEXCLASH dot command (firmware/nexclash.asm, "the build cache"), on the Z80 harness, the card's
files carried from one start to the next: a second start with the same choices loads the first build, with any trainers;
a new choice, patch, game or loader builds again; a cached .nex, .KEY or INDEX.DAT that is damaged is not used; two
patches take turns at /tmp; the cap drops the one started longest ago; the .nex that carries its menu is not kept; a
card without /nxc builds every time. Each .nex is what tools/nxc.py makes. Made on the made-up tape game (tape_game.py),
with a SET3, a toggle and two trainers. Needs the zx0 compressor (NXC_ZX0_DIR)."""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

import tape_game as G
import test_nexclash_dot as T
import test_nxc_ram as R
import test_nxc_tape as TT

H = T.H
nxc = T.nxc
NEX = T.NEX
TMP = os.environ.get("TMPDIR")
CACHE = "$/nxc/_cache/"
TRAINERS = [("Lives", [(2, 0x2010, 0xAB)]), ("Time", [(2, 0x2020, 0x12), (5, 0x0100, 0x34), (2, 0x2010, 0xCD)])]


def make_patch(big=True):
    """(patch, tap, tzx): the tape game as .tap and as .tzx, the colours line a SET3 (unless big is False), a toggle, two
    trainers (Time's last POKE on Lives' byte)."""
    blocks = G.data_blocks()
    start = G.start_banks(blocks)
    nex, extra = G.build(start, blocks, nxc.ORDER)
    with tempfile.TemporaryDirectory(dir=TMP) as d:
        tmp = Path(d)
        files = {"game.tap": G.tap(blocks), "game.tzx": G.tzx(blocks), "start.z80": G.start_z80(start), "o.nex": nex,
                 "big.nex": R.big_build(nex), "t.nex": R.variant(nex, [(0x2500, 0x55)])}
        for name, data in files.items():
            (tmp / name).write_bytes(data)
        patch, _ = nxc.make(str(tmp / "game.tap"), str(tmp / "o.nex"), dict(title="Tape Game", file="game.tap"), dict(build="t"),
                            start=str(tmp / "start.z80"), tape_banks=extra, colours={"Enhanced": str(tmp / "big.nex")} if big else None,
                            toggles={"Smooth": (str(tmp / "t.nex"), False)}, trainer_blocks=[nxc.trn1(n, p) for n, p in TRAINERS],
                            more_dumps=[(str(tmp / "game.tzx"), dict(file="game.tzx"))], rules=[])
    return patch, files["game.tap"], files["game.tzx"]


@TT.needs
class BuildCache(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.patch, cls.tap, cls.tzx = make_patch()
        cls.binary, cls.symbols = H.assemble()
        # Lines: 1 Lives, 2 Time, 3 the fix, 4 Enhanced colours (the SET3), 5 Smooth
        assert [l[1] for l in nxc.menu_lines(cls.patch)] == ["Lives", "Time", "Colour clash fix", "Enhanced colours", "Smooth"]

    def want(self, keys, patch=None, game=None):
        """What nxc.py makes for the keys pressed on the menu."""
        args = dict(chosen=sorted({int(k) for k in keys if k in "12"}))
        if keys.count("4") % 2:
            args["colours"] = "Enhanced"
        if keys.count("5") % 2:
            args["toggles"] = ["Smooth"]
        return nxc.apply(patch or self.patch, game=game or self.tap, ram_top=111, **args)

    def card(self, patch=None, **files):
        out = {"patch.nxc": patch or self.patch, "game.tap": self.tap}
        out.update(files)
        return out

    def start(self, card, keys=(), name="patch.nxc", binary=None, symbols=None, built=None, **options):
        """One start: ENTER after the keys. built: whether the .nex must be made (True) or come from the cache (False).
        Returns the machine and the card after it."""
        options.setdefault("system_dirs", ("/tmp", "/nxc"))
        m = H.Machine(binary or self.binary, symbols or self.symbols, card, keys=list(keys) + ["enter"], total_pages=224, **options)
        m.set_phases(T.PHASES)
        m.guard_iopage()
        failed, message = m.run('"%s"' % name)
        self.assertFalse(failed, message)
        self.assertEqual(m.clean(), [])
        if built is not None:
            self.assertEqual(NEX in m.created, built, "built" if built else "not built")
        after = {k: bytes(v) for k, v in m.files.items()}
        after.update({k: bytes(v) for k, v in m.written.items()})
        return m, after

    def keys_of(self, card):
        return sorted(k for k in card if k.startswith(CACHE) and k.endswith(".key"))

    def test_second_start_loads_the_first_build(self) -> None:
        m1, card = self.start(self.card(), built=True)
        self.assertEqual(card[NEX], self.want(""))
        self.assertEqual(len(self.keys_of(card)), 1)
        m2, card = self.start(card, built=False)
        self.assertEqual(card[NEX], self.want(""))
        self.assertEqual(m2.writes, 0)                      # nothing written: the same choices, at /tmp already
        self.assertLess(m2.ticks, m1.ticks)

    def test_trainers_use_it(self) -> None:
        _, card = self.start(self.card(), built=True)
        for keys in ("1", "2", "12", "", "2", "21"):
            with self.subTest(keys=keys):
                _, card = self.start(card, keys, built=False)
                self.assertEqual(card[NEX], self.want(keys))

    def test_trainers_from_the_first_build(self) -> None:
        _, card = self.start(self.card(), "12", built=True)
        self.assertEqual(card[NEX], self.want("12"))
        for keys in ("", "1", "12"):
            with self.subTest(keys=keys):
                _, card = self.start(card, keys, built=False)
                self.assertEqual(card[NEX], self.want(keys))

    def test_each_choice_builds_once(self) -> None:
        _, card = self.start(self.card(), built=True)
        for keys, built in (("4", True), ("4", False), ("41", False), ("45", True), ("45", False), ("5", True), ("", True)):
            with self.subTest(keys=keys):
                _, card = self.start(card, keys, built=built)
                self.assertEqual(card[NEX], self.want(keys))
                self.assertEqual(len(self.keys_of(card)), 1)     # one for the patch, the last built

    def test_another_patch_game_or_loader_builds_again(self) -> None:
        _, card = self.start(self.card(), built=True)
        patch2, _, _ = make_patch()                         # made again: another nonce, another check field
        card["patch.nxc"] = patch2
        _, card = self.start(card, built=True)
        self.assertEqual(card[NEX], self.want("", patch=patch2))
        _, card = self.start(card, built=False)
        del card["game.tap"]                                # the same game as a .tzx: another target
        card["game.tzx"] = self.tzx
        _, card = self.start(card, built=True)
        self.assertEqual(card[NEX], self.want("", patch=patch2, game=self.tzx))
        _, card = self.start(card, built=False)
        date = next(l for l in (T.ROOT / "firmware" / "nexclash.asm").read_text().splitlines() if "define  LOADER_DATE" in l)
        binary, symbols = H.assemble([(date, date.replace('LOADER_DATE "2', 'LOADER_DATE "9'))])
        _, card = self.start(card, binary=binary, symbols=symbols, built=True)
        _, card = self.start(card, binary=binary, symbols=symbols, built=False)
        _, card = self.start(card, built=True)              # and back

    def test_a_damaged_cache_is_not_used(self) -> None:
        _, card = self.start(self.card(), "1", built=True)
        key = self.keys_of(card)[0]
        for what in ("nex byte", "nex short", "key byte", "key short", "index byte", "index gone", "key gone", "nex gone"):
            with self.subTest(what=what):
                bad = dict(card)
                if what == "nex byte":
                    b = bytearray(bad[NEX]); b[512 + 16384 * 3 + 77] ^= 1; bad[NEX] = bytes(b)
                elif what == "nex short":
                    bad[NEX] = bad[NEX][:-1]
                elif what == "key byte":
                    b = bytearray(bad[key]); b[20] ^= 0x40; bad[key] = bytes(b)
                elif what == "key short":
                    bad[key] = bad[key][:-1]
                elif what == "index byte":
                    b = bytearray(bad[CACHE + "index.dat"]); b[9] ^= 1; bad[CACHE + "index.dat"] = bytes(b)
                elif what == "index gone":
                    del bad[CACHE + "index.dat"]
                elif what == "key gone":
                    del bad[key]
                else:
                    del bad[NEX]
                _, after = self.start(bad, "1", built=True)
                self.assertEqual(after[NEX], self.want("1"))
                _, after = self.start(after, "2", built=False)
                self.assertEqual(after[NEX], self.want("2"))
        # a trainer's byte changed in the file: the trainers are written again, and the rest is checked
        b = bytearray(card[NEX]); b[512 + 16384 + 0x2010] ^= 0xFF
        bad = dict(card); bad[NEX] = bytes(b)
        _, after = self.start(bad, "1", built=False)
        self.assertEqual(after[NEX], self.want("1"))

    def test_two_patches_take_turns(self) -> None:
        patch2, _, _ = make_patch()
        card = self.card()
        card["other.nxc"] = patch2
        _, card = self.start(card, built=True)
        m, card = self.start(card, "4", name="other.nxc", built=True)
        self.assertEqual(card[NEX], self.want("4", patch=patch2))
        self.assertEqual(len([k for k in card if k.startswith(CACHE) and k.endswith(".nex")]), 1)   # the first, moved back
        self.assertEqual(len(m.renames), 1)
        m, card = self.start(card, built=False)
        self.assertEqual(card[NEX], self.want(""))
        self.assertEqual(len(m.renames), 2)                 # the other's back, this one's out
        _, card = self.start(card, "4", name="other.nxc", built=False)
        self.assertEqual(card[NEX], self.want("4", patch=patch2))

    def test_the_cap(self) -> None:
        size = len(self.want(""))
        binary, symbols = H.assemble([("CACHE_CAP       equ $2000000", "CACHE_CAP       equ %d" % (size * 2 + 100))])
        names = ["a.nxc", "b.nxc", "c.nxc"]
        card = self.card()
        for n in names:
            card[n] = self.patch
        for n in names:
            _, card = self.start(card, name=n, binary=binary, symbols=symbols, built=True)
        self.assertEqual(len(self.keys_of(card)), 2)        # a, started longest ago, dropped
        _, card = self.start(card, name="c.nxc", binary=binary, symbols=symbols, built=False)
        _, card = self.start(card, name="b.nxc", binary=binary, symbols=symbols, built=False)
        _, card = self.start(card, name="a.nxc", binary=binary, symbols=symbols, built=True)
        _, card = self.start(card, name="c.nxc", binary=binary, symbols=symbols, built=True)   # dropped for a

    def test_the_menu_nex_is_not_kept(self) -> None:
        patch, _, _ = make_patch(big=False)                 # (a patch with a SET3 has no menu .nex from here)
        _, card = self.start(self.card(patch), built=True)
        m = H.Machine(self.binary, self.symbols, card, keys=["space"], total_pages=224, system_dirs=("/tmp", "/nxc"))
        failed, message = m.run('"patch.nxc"')
        self.assertFalse(failed, message)
        self.assertEqual(m.clean(), [])
        self.assertEqual(bytes(m.written[NEX]), nxc.apply_menu(patch, self.tap))
        card = {k: bytes(v) for k, v in m.files.items()}
        card.update({k: bytes(v) for k, v in m.written.items()})
        self.assertEqual(len([k for k in card if k.startswith(CACHE) and k.endswith(".nex")]), 1)   # the build, moved back
        _, card = self.start(card, built=False)
        self.assertEqual(card[NEX], self.want(""))

    def test_the_launcher_rescued(self) -> None:
        # A power cut between NXC Games' update's two renames of the launcher: c:/dot/NXC gone, NXC.NEW there. Any start
        # renames it NXC; with NXC there, NXC.NEW is left alone, as with neither.
        launcher = bytes(range(256)) * 8
        for files, want in (({"$/dot/nxc.new": launcher}, {"$/dot/nxc": launcher}),
                            ({"$/dot/nxc": b"old", "$/dot/nxc.new": launcher}, {"$/dot/nxc": b"old", "$/dot/nxc.new": launcher}),
                            ({"$/dot/nxc": b"old"}, {"$/dot/nxc": b"old"}), ({}, {})):
            with self.subTest(files=sorted(files)):
                m, card = self.start(self.card(**files), system_dirs=("/tmp", "/nxc", "/dot"))
                self.assertEqual({k: v for k, v in card.items() if k.startswith("$/dot/")}, want)

    def test_no_nxc_folder(self) -> None:
        _, card = self.start(self.card(), "1", system_dirs=("/tmp",), built=True)
        self.assertEqual(card[NEX], self.want("1"))
        self.assertEqual([k for k in card if k.startswith("$/nxc")], [])
        _, card = self.start(card, "1", system_dirs=("/tmp",), built=True)


if __name__ == "__main__":
    unittest.main()
