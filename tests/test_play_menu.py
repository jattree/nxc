"""tools/play_menu.py on a synthetic patch: every choice rebuilds as the old build with the menu's bytes alone changed, the
menu's data names each cheat's POKEs and the build's own bytes, and it refuses what it cannot do. Needs the zx0
compressor (NXC_ZX0_DIR); skips without it. The ROM copy is made up, so its two CRCs are put in the tool's place."""
from __future__ import annotations

import hashlib
import json
import os
import random
import shutil
import subprocess
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = Path(os.environ.get("NXC_EVIDENCE", str(ROOT / "build" / "evidence")))
os.environ.setdefault("NXC_ZX0_DIR", str(EVIDENCE / "format-study" / "zx0bin"))
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))
try:
    import nex_harness
    import nxc
    import play_menu as P
    from automap_fix import offsets
    from test_nxc_tool import z80_128
    from test_automap_fix import nex
except ImportError:
    nxc = None

ZX0 = Path(os.environ["NXC_ZX0_DIR"]) / "zx0"
HOOK, WAS = 0x9000, bytes.fromhex("f5e521005c")
MORE = bytes.fromhex("130bdd23")                  # INC DE, DEC BC, INC IX: what the game goes on with


@unittest.skipUnless(nxc is not None and ZX0.exists(), "tools/nxc.py or the zx0 compressor is missing")
class PlayMenu(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        rng = random.Random(3)
        noise = lambda n: bytes(rng.randrange(1, 256) for _ in range(n))
        cls.tmp = tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR"))
        tmp = Path(cls.tmp.name)
        cls.banks = {b: noise(256).ljust(16384, b"\0") for b in range(8)}
        cls.banks[2] = cls.banks[2][:0x1000] + b"\xc3" + cls.banks[2][0x1001:]        # where the hook goes, the game has a JP's own byte
        cls.game = z80_128(cls.banks, 0x10)
        (tmp / "game.z80").write_bytes(cls.game)
        rom = noise(0x3D00) + bytes(nex_harness.ROM[0x3D00:])                     # with the font the harness reads
        for m in (mock.patch.object(P, "COPY_CRC", zlib.crc32(rom[P.PLAY_AT:P.COPY_END])),
                  mock.patch.object(P, "FONT_CRC", zlib.crc32(rom[0x3D00:0x4000]))):
            m.start(); cls.addClassCleanup(m.stop)
        built = dict(cls.banks)
        built[2] = built[2][:0x1000] + WAS + MORE + built[2][0x1000 + len(WAS + MORE):]
        built[12] = rom
        cls.built = nex(built)
        (tmp / "out.nex").write_bytes(cls.built)
        painted = dict(built); painted[2] = b"\x77" * 8 + built[2][8:]
        (tmp / "enh.nex").write_bytes(nex(painted))
        over = dict(built); over[2] = built[2][:0x1001] + b"\x01" + built[2][0x1002:]
        (tmp / "over.nex").write_bytes(nex(over))
        target = dict(title="Synthetic", file="game.z80", length=len(cls.game))
        info = dict(build="test", nex_md5=hashlib.md5(cls.built).hexdigest(), publisher="Tester, 2026", version="1.1")
        cls.cheats = [("Infinite lives", [(2, 0x20, 0xC9)]), ("Harder", [(0, 0x2003, 1), (5, 0x3000, 2)]), ("In the screen", [(5, 0x0812, 0x5A), (5, 0x1801, 7)])]
        make = lambda out, colours=None, cheats=cls.cheats: nxc.make(str(tmp / "game.z80"), str(tmp / out), target, info,
                                                                     trainer_blocks=[nxc.trn1(n, p) for n, p in cheats], **({"colours": colours} if colours else {}))[0]
        cls.patch = make("out.nex", {"Enhanced": str(tmp / "enh.nex")})
        cls.over = make("out.nex", {"Enhanced": str(tmp / "over.nex")})
        cls.none = make("out.nex", cheats=[])
        cls.poking = make("out.nex", cheats=[("Bad", [(2, 0x1001, 0)])])
        cls.idle = make("out.nex", cheats=[("Nothing", [(2, 0x20, built[2][0x20])])])
        cls.key = (0x8040, cls.banks[2][0x40:0x42], bytes(x ^ 1 for x in cls.banks[2][0x40:0x42]))
        cls.tail = make("out.nex", cheats=[("Tail", [(2, 0x1004, 0x5D)])])
        end = dict(built); end[2] = built[2][:0x1004] + b"\x5d" + built[2][0x1005:]
        (tmp / "end.nex").write_bytes(nex(end))
        cls.last = make("out.nex", {"Enhanced": str(tmp / "end.nex")})
        cls.under = make("out.nex", {"Enhanced": str(tmp / "enh.nex")}, cheats=[("Under it", [(2, 4, 0x5D)])])
        cls.roomy = make("out.nex")
        (tmp / "spare.nex").write_bytes(nex({**built, 21: bytes(16384)}))
        cls.spare = make("spare.nex")
        more = {**painted, 47: noise(256).ljust(16384, b"\0")}
        (tmp / "more.nex").write_bytes(nex(more))
        cls.full = make("out.nex", {"Enhanced": str(tmp / "more.nex")})
        norom = dict(built); norom[12] = noise(256).ljust(16384, b"\0")
        (tmp / "norom.nex").write_bytes(nex(norom))
        cls.norom = make("norom.nex")
        cls.moving = make("out.nex", cheats=[("There", [(2, 0x30, 0x5D)]), ("Here", [(5, 0x2004, 0x5D)])])

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tmp.cleanup()

    def menu(self, patch=None, hook=HOOK, was=WAS, **more):
        return P.add(self.patch if patch is None else patch, self.game, hook, was, **more)[0]

    def test_every_choice_changes_the_menu_bytes_alone(self) -> None:
        got = self.menu()
        for extra in ({}, dict(colours="Enhanced"), dict(chosen=[1]), dict(colours="Enhanced", chosen=[1, 2])):
            old, new = nxc.apply(self.patch, game=self.game, **extra), nxc.apply(got, game=self.game, **extra)
            a, b = offsets(old), offsets(new)
            self.assertEqual(set(b) - set(a), {47})
            allowed = {(2, 0x1000 + i) for i in range(3)} | {(12, i) for i in range(P.PLAY_AT, P.PLAY_RET + 1)}
            changed = {(k, i) for k in a for i in range(nxc.BANK) if old[a[k] + i] != new[b[k] + i]}
            self.assertTrue(changed and changed <= allowed, sorted(changed - allowed)[:4])
            self.assertEqual(new[b[2] + 0x1000:b[2] + 0x1003], b"\xc3" + struct.pack("<H", P.PLAY_AT))

    def test_the_data_is_each_poke_with_the_builds_own_byte(self) -> None:
        new = nxc.apply(self.menu(), game=self.game); base = nxc.apply(self.patch, game=self.game)
        page = new[offsets(new)[47]:][:nxc.BANK]; offs = offsets(base)
        for _, pokes in self.cheats:
            row = bytes((len(pokes),)) + b"".join(struct.pack("<BHBB", 2 * b + (o >> 13), o & 0x1FFF, v, base[offs[b] + o]) for b, o, v in pokes)
            self.assertEqual(page.count(row), 1)
        self.assertEqual(page[:len(P.MARK)], P.MARK)
        fields = nxc.text_fields(self.menu(), b"INF1")
        self.assertEqual(fields["nex_md5"], hashlib.md5(new).hexdigest())
        self.assertIn(WAS, page)

    def test_an_address_poked_twice_and_two_cheats_on_one_byte(self) -> None:
        """The last value counts, as at the start: a line that needs both values would never read ON."""
        twice = mock.patch.object(nxc, "trainers", lambda f: [(1, "Twice", [(2, 0x30, 7), (2, 0x20, 5), (2, 0x20, 0)]), (2, "Same", [(2, 0x20, 0)]), (3, "Other", [(2, 0x20, 9)])])
        with twice:
            self.assertEqual([p for _, _, p in P.shown(b"")], [[(2, 0x30, 7), (2, 0x20, 0)], [(2, 0x20, 0)], [(2, 0x20, 9)]])
            self.assertEqual(P.clashes(b""), [(1, 3), (2, 3)])
            self.assertEqual(P.clashes(b"", leave=(3,)), [])
        self.assertEqual(P.clashes(self.patch), [])

    def test_an_option_in_the_bank_the_menu_would_take(self) -> None:
        got = self.menu(self.full)
        for extra, banks in (({}, {46}), (dict(colours="Enhanced"), {46, 47})):
            new = nxc.apply(got, game=self.game, **extra); old = nxc.apply(self.full, game=self.game, **extra); a, b = offsets(old), offsets(new)
            self.assertEqual(new[b[46]:][:len(P.MARK)], P.MARK)
            self.assertTrue(banks <= set(b))
            if 47 in b: self.assertEqual(new[b[47]:][:nxc.BANK], old[a[47]:][:nxc.BANK])

    def test_a_bank_the_build_lists_and_leaves_empty(self) -> None:
        got = self.menu(self.spare, bank=21); new = nxc.apply(got, game=self.game); old = nxc.apply(self.spare, game=self.game); a, b = offsets(old), offsets(new)
        self.assertEqual((set(b), len(new), new[b[21]:][:len(P.MARK)]), (set(a), len(old), P.MARK))
        self.assertEqual(sum(t == b"BNK1" and d[0] == 21 for t, d in nxc.blocks(got)[1]), 1)
        with self.assertRaises(nxc.Wrong): self.menu(self.spare, bank=12)
        with self.assertRaises(nxc.Wrong): P.plan(self.spare, old, HOOK, WAS, bank=21, used={21})

    def test_the_recipe_and_a_bank_that_was_empty(self) -> None:
        try:
            import nxcr_update as update
        except ImportError:
            self.skipTest("install jsonschema for the recipe's part")
        old = nxc.apply(self.spare, game=self.game); new = nxc.apply(self.menu(self.spare, bank=21), game=self.game); at = offsets(new)[21]
        self.assertIsNone(update.beyond_menu(old, new))
        held = old[:at] + b"x" + old[at + 1:]
        self.assertEqual(update.beyond_menu(held, new), "Bank 21")

    def test_a_bank_an_option_only_claims(self) -> None:
        old = nxc.apply(self.patch, game=self.game); first = P.plan(self.patch, old, HOOK, WAS)[0]
        with mock.patch.object(P.nxc, "big_sets", lambda f: [{"added": [first], "top": first}]):
            self.assertNotEqual(P.plan(self.patch, old, HOOK, WAS)[0], first)
        with mock.patch.object(P.nxc, "big_sets", lambda f: [{"added": [], "top": first + 1}]), self.assertRaises(nxc.Wrong):
            P.plan(self.patch, old, HOOK, WAS, bank=first)

    def test_a_line_left_out(self) -> None:
        page = lambda **more: (lambda new: new[offsets(new)[47]:][:nxc.BANK])(nxc.apply(self.menu(**more), game=self.game))
        whole, part = page(), page(leave=(2,))
        for name, _ in self.cheats: self.assertIn(name.encode() + b"\0", whole)
        self.assertEqual([name.encode() + b"\0" in part for name, _ in self.cheats], [True, False, True])
        self.assertEqual(nxc.trainers(self.menu(leave=(2,))), nxc.trainers(self.patch))
        for leave in ((4,), (0,), (1, 2, 3)):
            with self.subTest(leave), self.assertRaises(nxc.Wrong): self.menu(leave=leave)

    def test_code_the_game_moves(self) -> None:
        moved = ((2, 0x0010, 0x40, 0x7FD0),)                      # over the end of a bank in play
        base = nxc.apply(self.moving, game=self.game); at = offsets(base)
        z = next(z for z in range(0x7FD0, 0x7FFA) if self.can(base[at[2] + z - 0x7FC0:][:3])); was = base[at[2] + z - 0x7FC0:][:3]
        got = self.menu(self.moving, z, was, moved=moved); new = nxc.apply(got, game=self.game); now = offsets(new)
        self.assertEqual(new[now[2] + z - 0x7FC0:][:3], b"\xc3" + struct.pack("<H", P.PLAY_AT))
        page = new[now[47]:][:nxc.BANK]
        self.assertEqual(struct.unpack_from("<H", page, 9)[0], z)
        self.assertEqual(page.count(struct.pack("<BHBB", 11, 0x1FF0, 0x5D, base[at[2] + 0x30])), 1)          # 0x7FF0: bank 5's second half
        self.assertEqual(page.count(struct.pack("<BHBB", 11, 0x0004, 0x5D, base[at[5] + 0x2004])), 1)
        self.assertTrue({(2, z - 0x7FC0 + i) for i in range(3)} <= P.places(new))
        self.assertEqual(P.places(base), set())
        for wrong in (((3, 0, 0x4000, 0x3000),), ((2, 0x3000, 0x2000, 0x8000),), ((50, 0, 16, 0x8000),), ((2, 0, 0, 0x8000),), ((2, 0, 0x40, 0xFFF0),)):
            with self.subTest(wrong), self.assertRaises(nxc.Wrong): self.menu(self.moving, moved=wrong)
        with self.assertRaises(nxc.Wrong): self.menu(self.moving, z, was)

    def test_a_game_that_unpacks_itself(self) -> None:
        late = (2, 0x0800, bytes(3), 0x8803); live = ((1, 2, 0x20, b"\x11\x22", b"\x33\x44"), (3, 0, 0x1FFF, b"\1\2", b"\3\4"))
        base = nxc.apply(self.patch, game=self.game); at = offsets(base)
        new = nxc.apply(self.menu(hook=0xA123, was=WAS, late=late, live=live, leave=(2,)), game=self.game); now = offsets(new)
        self.assertEqual(new[now[2] + 0x800:][:3], b"\xc3" + struct.pack("<H", P.PLAY_AT))
        self.assertEqual(new[now[2]:][:0x800] + new[now[2] + 0x803:][:0x37FD], base[at[2]:][:0x800] + base[at[2] + 0x803:][:0x37FD])
        page = new[now[47]:][:nxc.BANK]
        self.assertIn(b"\2" + struct.pack("<BHBB", 4, 0x20, 0x33, 0x11) + struct.pack("<BHBB", 4, 0x21, 0x44, 0x22), page)
        self.assertIn(b"\2" + struct.pack("<BHBB", 0, 0x1FFF, 3, 1) + struct.pack("<BHBB", 1, 0, 4, 2), page)
        self.assertTrue({(2, 0x800 + i) for i in range(3)} <= P.places(new) and len(P.places(new)) < 40)
        for more in (dict(late=(2, 0x800, bytes(2), 0x8802)), dict(late=(2, 0x800, b"\1\0\0", 0x8803)), dict(late=(50, 0, bytes(3), 0x8003)), dict(late=(2, 0x800, b"\xc3\0\0", 0x8803)),
                     dict(late=(2, 0x1FFE, bytes(3), 0xA001)), dict(late=late, hook=0x0038), dict(late=late, hook=0x9FFE), dict(live=((4, 2, 0, b"\1", b"\2"),)), dict(live=((1, 2, 0, b"\1", b"\1"),)),
                     dict(live=((1, 2, 0, b"", b""),)), dict(live=((1, 2, 0x3FFF, b"\1\2", b"\2\3"),)), dict(live=((2, 2, 0, b"\1", b"\2"),), leave=(2,))):
            with self.subTest(more), self.assertRaises(nxc.Wrong): self.menu(**more)

    def test_a_page_of_the_games_own_at_0(self) -> None:
        new = nxc.apply(self.menu(way_at=0x5B80, low=0x1A), game=self.game); way = new[offsets(new)[5] + 0x1B80:][:P.WAY_SIZE]
        self.assertEqual(way[16:], bytes.fromhex("ed91501afbc9ed91501ac9"))
        own = nxc.apply(self.menu(low=24), game=self.game); at = offsets(own); usual = nxc.apply(self.menu(), game=self.game)      # bank 12's first half: the ROM copy
        self.assertEqual([own[at[47] + i] for i in (P.PLAY_BACK - 1, P.PLAY_RET - 1)], [24, 24])
        self.assertEqual(own[at[12]:][:nxc.BANK], usual[offsets(usual)[12]:][:nxc.BANK])
        for more in (dict(low=0x1A), dict(low=25), dict(low=0xE0, way_at=0x5B80), dict(low=-1, way_at=0x5B80)):
            with self.subTest(more), self.assertRaises(nxc.Wrong): self.menu(**more)

    def test_the_hook_put_in_by_the_game(self) -> None:
        hook, expect = 0xC100, bytes.fromhex("3a0060"); jump = bytes.fromhex("c3ac0e"); entry = bytes((3, 0, 0, 0xC1)) + expect + jump
        put = (2, 0x2200, bytes(10), entry); old = nxc.apply(self.patch, game=self.game); new = nxc.apply(P.add(self.patch, self.game, hook, expect, put=put)[0], game=self.game); a, b = offsets(old), offsets(new)
        self.assertEqual(new[b[2] + 0x2200:][:10], entry)
        changed = {(k, i) for k in a for i in range(nxc.BANK) if old[a[k] + i] != new[b[k] + i]}
        self.assertTrue(changed <= P.places(new) and {(2, 0x2200 + i) for i in range(10)} <= P.places(new))
        for bad in ((2, 0x2200, bytes(9), entry), (2, 0x2200, bytes(10), bytes(7) + jump), (2, 0x2200, bytes(10), entry[:7] + bytes(3)), (2, 0x1000, bytes(10), entry), (60, 0, bytes(10), entry), (2, 0x3FFA, bytes(10), entry)):
            with self.subTest(bad), self.assertRaises(nxc.Wrong): P.add(self.patch, self.game, hook, expect, put=bad)
        with self.assertRaises(nxc.Wrong): P.add(self.patch, self.game, hook, expect, put=put, late=(2, 0x1000, WAS, HOOK + len(WAS)))

    def test_a_short_way_in(self) -> None:
        for patch in (self.patch, self.norom):
            old = nxc.apply(patch, game=self.game); new = nxc.apply(self.menu(patch, way_at=0x5B80, off=0xA100), game=self.game); a, b = offsets(old), offsets(new)
            changed = {(k, i) for k in a for i in range(nxc.BANK) if old[a[k] + i] != new[b[k] + i]}
            self.assertTrue(changed <= {(2, 0x1000 + i) for i in range(3)} | {(5, 0x1B80 + i) for i in range(8)} | {(2, 0x2100 + i) for i in range(5)})
            self.assertEqual((new[b[5] + 0x1B80:][:8], new[b[2] + 0x2100:][:5]), (bytes.fromhex("f3ed91505ec3020f"), bytes.fromhex("ed9150ffc9")))
            self.assertTrue(changed <= P.places(new) and len(P.places(new)) == 17)
        for more in (dict(off=0xA100), dict(way_at=0x5B80, off=0x5B86), dict(way_at=0x5B80, off=0x8010), dict(way_at=0x5B80, off=0xFFFD), dict(way_at=0x5B80, off=0x3000)):
            with self.subTest(more), self.assertRaises(nxc.Wrong): self.menu(**more)

    def test_a_way_in_moved(self) -> None:
        make = lambda f, **more: nxc.apply(f, game=self.game, **more)
        for patch in (self.patch, self.norom):
            for had in (dict(way_at=0x5B80), dict(way_at=0x5B80, off=0xA100)):
                one, report = P.move_way(self.menu(patch, **had), self.game, 0xA180); self.assertIn("0xA180", report); want = self.menu(patch, way_at=0xA180)
                for more in ({}, dict(colours="Enhanced"), dict(chosen=[1, 3])) if patch is self.patch else ({}, dict(chosen=[2])):
                    with self.subTest(had, more=more): self.assertEqual(make(one, **more), make(want, **more))
                self.assertEqual(P.places(make(one)), P.places(make(want)))
                three, _ = P.move_way(one, self.game, 0x5C00, 0xA110, 0xA200); new = make(three); at = offsets(new); old = make(patch); a = offsets(old)
                parts = {(5, 0x1C00): 16, (2, 0x2110): 6, (2, 0x2200): 5}
                changed = {(k, i) for k in a for i in range(nxc.BANK) if old[a[k] + i] != new[at[k] + i]}; own = {(b, o + i) for (b, o), n in parts.items() for i in range(n)} | {(2, 0x1000 + i) for i in range(3)}
                self.assertTrue(changed <= own); self.assertEqual({q for q in P.places(new) if q[0] != 47}, own)
                self.assertEqual((new[at[2] + 0x2110:][:6], new[at[2] + 0x2200:][:5]), (bytes.fromhex("ed9150fffbc9"), bytes.fromhex("ed9150ffc9")))
                self.assertEqual(make(P.move_way(three, self.game, 0xA180)[0]), make(want))
                two, _ = P.move_way(three, self.game, 0xA180, 0xA1A0); self.assertEqual(make(two), make(self.menu(patch, way_at=0xA180, off=0xA1A0))); self.assertEqual(make(P.move_way(two, self.game, 0x5C00, 0xA110, 0xA200)[0]), new)
        low = P.move_way(self.menu(way_at=0x5B80, low=0x1A), self.game, 0xA180)[0]; self.assertEqual(make(low), make(self.menu(way_at=0xA180, low=0x1A)))
        got = self.menu(way_at=0x5B80)
        for bad in ((0x5B90,), (0x8010,), (0x9000,), (0xBFF0,), (0x3000,), (0xFFF0,), (0xA180, 0xA186), (0xA180, 0xA200, 0xA300, 0xA400), (0xA180, 0xA188, 0xA200), (0xA180, 0xA200, 0xA205), (0x5B80, 0xA200, 0xA300)):
            with self.subTest([hex(z) for z in bad]), self.assertRaises(nxc.Wrong): P.move_way(got, self.game, *bad)
        code = WAS + MORE
        for patch in (self.patch, self.norom):
            for had in (dict(way_at=0x5B80), dict(way_at=0x5B80, off=0xA100)):
                own, report = P.move_way(self.menu(patch, **had), self.game, code=code, ints=True); self.assertIn("own place, 9 bytes, hook 0x9000, interrupts on", report); new = make(own); at = offsets(new); old = make(patch); a = offsets(old)
                with self.subTest("in the hook's own place", had=had):
                    self.assertEqual({(k, i) for k in a for i in range(nxc.BANK) if old[a[k] + i] != new[at[k] + i]} - {(2, 0x1000 + i) for i in range(9)}, set())
                    self.assertEqual({q for q in P.places(new) if q[0] != 47}, {(2, 0x1000 + i) for i in range(9)}); self.assertEqual(new[at[2] + 0x1000:][:9], bytes.fromhex("f3ed91505ec3020f00"))
                    for more in (dict(colours="Enhanced"), dict(chosen=[1, 3])) if patch is self.patch else (dict(chosen=[2]),): self.assertEqual(make(own, **more)[at[2] + 0x1000:][:9], new[at[2] + 0x1000:][:9])
                    with self.assertRaises(nxc.Wrong): P.move_way(own, self.game, 0xA180)
                    eight, _ = P.move_way(self.menu(patch, **had), self.game, 0xA180, ints=False); new = make(eight); places = {(2, 0x2180 + i) for i in range(8)} | {(2, 0x1000 + i) for i in range(3)}
                    self.assertEqual(({(k, i) for k in a for i in range(nxc.BANK) if old[a[k] + i] != new[at[k] + i]} | places, {q for q in P.places(new) if q[0] != 47}), (places, places))
        for bad in (dict(), dict(code=code), dict(ints=True), dict(code=code[:7], ints=True), dict(code=code[:8], ints=True), dict(code=WAS + b"\x13\x0b\xdd\x24", ints=True)):
            with self.subTest(bad), self.assertRaises(nxc.Wrong): P.move_way(got, self.game, **bad)
        for to, more in ((0x5B7C, {}), (0x5B90, {}), (0x8010, {}), (0x3000, {}), (0xBFFA, {}), (0xA180, dict(code=code))):
            with self.subTest(hex(to)), self.assertRaises(nxc.Wrong): P.move_way(got, self.game, to, ints=True, **more)
        put = (2, 0x2200, bytes(10), bytes((3, 0, 0, 0xC1)) + bytes.fromhex("3a0060c3805b"))
        for patch in (self.patch, self.menu(), P.add(self.patch, self.game, 0xC100, bytes.fromhex("3a0060"), put=put, way_at=0x5B80)[0], self.menu(hook=0xA123, was=WAS, late=(2, 0x0800, bytes(3), 0x8803), way_at=0x5B80)):
            with self.assertRaises(nxc.Wrong): P.move_way(patch, self.game, 0xA180)

    def test_a_start_that_goes_on_inside_the_hook(self) -> None:
        built = nxc.apply(self.patch, game=self.game); built = built[:139] + b"\1" + built[140:]; at = offsets(built)[1] + 0x3000
        self.assertEqual(built[at:at + 3], bytes(3))
        for to, wrong in ((HOOK, False), (HOOK + 1, True), (HOOK + 4, True), (HOOK + 5, False)):
            start = built[:at] + b"\xc3" + struct.pack("<H", to) + built[at + 3:]
            with self.subTest(hex(to)):
                if wrong: self.assertRaises(nxc.Wrong, P.plan, self.patch, start, HOOK, WAS)
                else: P.plan(self.patch, start, HOOK, WAS)

    def test_what_may_jump_into_the_hook(self) -> None:
        built = nxc.apply(self.patch, game=self.game); at = offsets(built)[2]; quiet = P.jumped_into(built, HOOK, WAS)
        put = lambda o, code: built[:at + o] + code + built[at + o + len(code):]
        self.assertEqual(quiet, [])
        for o, code, seen in ((0x2000, b"\xc3" + struct.pack("<H", HOOK + 1), True), (0x2000, b"\xdc" + struct.pack("<H", HOOK + 2), True),
                              (0x2000, b"\xc3" + struct.pack("<H", HOOK), False), (0x2000, b"\xc3" + struct.pack("<H", HOOK + 3), False),
                              (0x2000, b"\x21" + struct.pack("<H", HOOK + 1), True), (0x2000, b"\x01" + struct.pack("<H", HOOK), False),
                              (0x2000, b"\x11" + struct.pack("<H", HOOK + len(WAS) - 1), True), (0x2000, b"\x11" + struct.pack("<H", HOOK + len(WAS)), False),
                              (0x2000, b"\x32" + struct.pack("<H", HOOK), True), (0x2000, b"\x32" + struct.pack("<H", HOOK - 1), False),
                              (0x2000, b"\x22" + struct.pack("<H", HOOK - 1), True), (0x2000, b"\xed\x43" + struct.pack("<H", HOOK + len(WAS) - 1), True),
                              (0x2000, b"\x32" + struct.pack("<H", HOOK + len(WAS)), False), (0x0FF0, b"\x18\x0f", True), (0x0FF0, b"\x18\x0e", False),
                              (0x1020, b"\x20\xdf", True), (0x1000 + len(WAS), WAS, len(WAS) <= 4)):
            with self.subTest(hex(o), code=code.hex()): self.assertEqual(bool(P.jumped_into(put(o, code), HOOK, WAS)), seen)
        row = put(0x1000, bytes.fromhex("298f298f298f298f"))
        self.assertTrue(P.jumped_into(row, HOOK, bytes.fromhex("298f29")))

    def test_a_way_in_in_memory(self) -> None:
        for patch in (self.patch, self.norom):
            old = nxc.apply(patch, game=self.game); new = nxc.apply(self.menu(patch, way_at=0x5B80), game=self.game); a, b = offsets(old), offsets(new)
            changed = {(k, i) for k in a for i in range(nxc.BANK) if old[a[k] + i] != new[b[k] + i]}
            self.assertTrue(changed <= {(2, 0x1000 + i) for i in range(3)} | {(5, 0x1B80 + i) for i in range(P.WAY_SIZE)})
            self.assertEqual(new[b[2] + 0x1000:b[2] + 0x1003], b"\xc3\x80\x5b")
            page = new[b[47]:][:nxc.BANK]
            self.assertEqual((page[P.PLAY_BACK - 4:P.PLAY_BACK - 1], page[P.PLAY_RET - 4:P.PLAY_RET - 1]), (b"\xc3\x90\x5b", b"\xc3\x96\x5b"))
            self.assertEqual(page[8], int(patch is self.norom))
        for at in (0x4000, 0x3000, 0x7FF0, HOOK - 8):
            with self.assertRaises(nxc.Wrong): self.menu(way_at=at)

    def test_a_key_freed(self) -> None:
        for extra in ({}, dict(colours="Enhanced")):
            new = nxc.apply(self.menu(free=self.key), game=self.game, **extra)
            self.assertEqual(new[offsets(new)[2] + 0x40:][:2], self.key[2])
        at, was, now = self.key
        for free in ((at, now, was), (at, was, was), (at, was, now[:1]), (HOOK + 4, WAS[4:], b"\1"), (0x3000, was, now), (0x8020, self.banks[2][0x20:0x21], b"\1"),
                     (0x8007, self.banks[2][7:8], bytes((self.banks[2][7] ^ 1,)))):
            with self.subTest(free), self.assertRaises(nxc.Wrong): self.menu(free=free)
        for n in (P.FREE_MAX, P.FREE_MAX + 1):                  # two keys' code, and what is between
            was = self.banks[2][0x3000:0x3000 + n]; now = bytes((was[0] ^ 1,)) + was[1:-1] + bytes((was[-1] ^ 1,))
            if n > P.FREE_MAX:
                with self.assertRaises(nxc.Wrong): self.menu(free=(0xB000, was, now))
                continue
            new = nxc.apply(self.menu(free=(0xB000, was, now)), game=self.game)
            self.assertEqual(new[offsets(new)[2] + 0x3000:][:n], now); self.assertIn((2, 0x3000 + n - 1), P.places(new))

    def test_a_key_freed_in_code_the_game_moves(self) -> None:
        moved = ((2, 0x0010, 0x40, 0x7FD0),); base = nxc.apply(self.moving, game=self.game); at = offsets(base)
        was = base[at[2] + 0x38:][:2]; now = bytes((was[0] ^ 1, was[1] ^ 1)); free = (0x7FF8, was, now)
        new = nxc.apply(self.menu(self.moving, free=free, moved=moved), game=self.game)
        self.assertEqual(new[offsets(new)[2] + 0x38:][:2], now); self.assertTrue({(2, 0x38), (2, 0x39)} <= P.places(new))
        end = base[at[2] + 0x4F:][:2]                            # the second byte is past the end of what is moved
        for wrong in (dict(free=free), dict(free=(0x800F, end, bytes((end[0] ^ 1, end[1]))), moved=moved)):
            with self.subTest(wrong), self.assertRaises(nxc.Wrong): self.menu(self.moving, **wrong)

    def test_every_accepted_file_makes_it(self) -> None:
        built = nxc.apply(self.patch, game=self.game); part = built[offsets(built)[2]:][:nxc.BANK]
        differ = [i for i in range(nxc.BANK) if part[i] != self.banks[2][i]]
        other = bytearray(self.banks[2])
        for i in differ: other[i] ^= 0x55
        game = z80_128({**self.banks, 2: bytes(other)}, 0x10)
        both = nxc.add_target(self.patch, self.game, game, nxc.KIND_Z80, dict(file="other.z80"))
        got = P.add(both, self.game, HOOK, WAS)[0]
        self.assertEqual(nxc.apply(got, game=game), nxc.apply(got, game=self.game))

    @staticmethod
    def can(code) -> bool:
        try: P.movable(code)
        except nxc.Wrong: return False
        return True

    def test_places(self) -> None:
        rom = self.built[offsets(self.built)[12]:][:0x100]
        at = next(a for a in range(0x20, 0xF0) if self.can(rom[a:a + 3]))
        for patch, more in ((self.patch, {}), (self.patch, dict(way_at=0x5B80)), (self.norom, dict(way_at=0x5B80)), (self.patch, dict(go=0x9020)), (self.patch, dict(free=self.key)),
                            (self.patch, dict(hook=at, was=rom[at:at + 3])), (self.patch, dict(hook=at, was=rom[at:at + 3], way_at=0x5B80))):
            old, new = nxc.apply(patch, game=self.game), nxc.apply(self.menu(patch, **more), game=self.game); a, b = offsets(old), offsets(new)
            changed = {(k, i) for k in a for i in range(nxc.BANK) if old[a[k] + i] != new[b[k] + i]}
            got = P.places(new)
            self.assertIn((47, None), got)
            self.assertTrue(changed <= got and len(got) < 200, sorted(changed - got)[:3])
            self.assertEqual(P.places(old), set())

    def test_the_recipe_follows(self) -> None:
        try:
            import nxcr_catalogue as catalogue
            import nxcr_check_release
            import nxcr_update as update
        except ImportError:
            self.skipTest("install jsonschema for the recipe's part")
        folder = Path(self.tmp.name) / "recipe"; folder.mkdir(); path = folder / "Synthetic.nxc"; path.write_bytes(self.patch)
        shutil.copy(Path(self.tmp.name) / "game.z80", folder)
        recipe = catalogue.create(path, catalogue.index_originals([folder], {"game.z80"}))
        path.with_suffix(".nxcr").write_text(json.dumps(recipe, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        recipe["catalogue"]["nexclash_builds"] = {v: {"record": "made up"} for v, w in recipe["views"].items() if w["base"] != "plain"}
        recipe["engine"] = {**recipe.get("engine", {}), "components": {"nexclash-renderer": {"evidence": update.UPSTREAM}, "other": {"evidence": "its own"}}}
        with_builds = update.Update(self.menu(), json.dumps(recipe).encode(), update.index_originals([folder], {len(self.game)}))
        with_builds.carry_over(self.patch)
        self.assertEqual([c["evidence"] for c in with_builds.doc["engine"]["components"].values()], [update.UPSTREAM_BUT_MENU, "its own"])
        path.write_bytes(self.menu()); index = update.index_originals([folder], {len(self.game)})
        with self.assertRaises(ValueError): update.update(path, index)
        data = update.update(path, index, self.patch)[0]; got = json.loads(data)
        self.assertEqual(got["features"]["menu-in-play"]["views"], sorted(v for v, w in got["views"].items() if w["base"] != "plain"))
        path.with_suffix(".nxcr").write_bytes(data)
        self.assertEqual(update.update(path, index)[0], data)
        self.assertEqual(nxcr_check_release.check_release(path, [folder / "game.z80"])["old_version"], [])
        old = (nxc.inf1_value(path.read_bytes(), "version") or b"").decode()
        path.write_bytes(nxc.set_version(path.read_bytes(), self.game, "9.8")); before = path.read_bytes()
        self.assertEqual(P.versions_in_play(before, nxc.apply(before, game=self.game)), {old} if old else set())
        path.with_suffix(".nxcr").write_bytes(update.update(path, index)[0])
        self.assertEqual(nxcr_check_release.check_release(path, [folder / "game.z80"])["old_version"], [old] if old else [])
        self.assertTrue(old, "the test's patch has no version")

    def test_a_new_number_is_shown_in_play_too(self) -> None:
        got = self.menu(); new, report = P.renumber(got, self.game, "1.2")
        before, after = nxc.apply(got, game=self.game), nxc.apply(new, game=self.game)
        self.assertEqual((P.versions_in_play(got, before), P.versions_in_play(new, after)), ({"1.1"}, {"1.2"}))
        self.assertEqual(nxc.inf1_value(new, "version"), b"1.2"); self.assertIn("it was 1.1", report)
        self.assertEqual([(x, y) for x, y in zip(before, after) if x != y], [(ord("1"), ord("2"))])
        both = [nxc.apply(f, game=self.game, colours="Enhanced") for f in (got, new)]
        self.assertEqual(sum(x != y for x, y in zip(*both)), 1)
        plain = P.renumber(self.patch, self.game, "1.2")[0]                       # no menu: the number alone
        self.assertEqual(nxc.apply(plain, game=self.game), nxc.apply(self.patch, game=self.game))
        self.assertEqual(nxc.inf1_value(plain, "version"), b"1.2")
        with self.assertRaises(nxc.Wrong): P.renumber(got, self.game, "1.10")      # the texts behind it would move

    def test_the_recipe_follows_new_rules(self) -> None:
        try:
            import nxcr_catalogue as catalogue
            import nxcr_check_release
            import nxcr_update as update
        except ImportError:
            self.skipTest("install jsonschema for the recipe's part")
        folder = Path(self.tmp.name) / "rules"; folder.mkdir(); path = folder / "Synthetic.nxc"
        part = lambda at: nex({**{b: self.built[a:a + nxc.BANK] for b, a in offsets(self.built).items()}, 2: bytes(self.built[offsets(self.built)[2]:][:at]) + b"\x66" + bytes(self.built[offsets(self.built)[2]:][at + 1:nxc.BANK])})
        (folder / "a.nex").write_bytes(part(0x2000)); (folder / "b.nex").write_bytes(part(0x2100)); (folder / "game.z80").write_bytes(self.game)
        was = nxc.make(str(folder / "game.z80"), str(Path(self.tmp.name) / "out.nex"), dict(title="Synthetic", file="game.z80", length=len(self.game)),
                       dict(build="test", nex_md5=hashlib.md5(self.built).hexdigest(), publisher="Tester, 2026", version="1.1"),
                       toggles={"First": (str(folder / "a.nex"), False), "Second": (str(folder / "b.nex"), False)})[0]
        path.write_bytes(was); index = update.index_originals([folder], {len(self.game)})
        recipe = catalogue.create(path, catalogue.index_originals([folder], {"game.z80"}))
        together = [v for v, w in recipe["views"].items() if len(w["sets"]) == 2]; self.assertEqual(len(together), 1)
        path.with_suffix(".nxcr").write_text(json.dumps(recipe, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        now = nxc.set_rules(was, self.game, [(nxc.RULE_EXCLUDES, "First", "Second")]); path.write_bytes(now)
        with self.assertRaises(ValueError): update.update(path, index)
        data = update.update(path, index, was)[0]; got = json.loads(data)
        self.assertEqual(got["catalogue"]["option_rules"], ["First excludes Second"])
        self.assertEqual(set(recipe["views"]) - set(got["views"]), set(together))
        self.assertFalse(any(together[0] in f.get("views", ()) for f in got.get("features", {}).values()))
        path.with_suffix(".nxcr").write_bytes(data); nxcr_check_release.check_release(path, [folder / "game.z80"])
        back = update.Update(was, data, index)                                     # a rule taken away is the author's to settle
        with self.assertRaises(ValueError): back.take_rules(now)

    def test_refusals(self) -> None:
        got = self.menu()
        for why, call in (("no such bytes", lambda: self.menu(was=b"\1\2\3")), ("too short", lambda: self.menu(was=WAS[:2])),
                          ("already there", lambda: self.menu(got, was=b"\xc3\xac\x0e")), ("no cheats", lambda: self.menu(self.none)),
                          ("a cheat over the hook", lambda: self.menu(self.poking)), ("a cheat that changes nothing", lambda: self.menu(self.idle)), ("a set over the hook", lambda: self.menu(self.over)),
                          ("no ROM copy", lambda: self.menu(self.norom)), ("a bank in use", lambda: self.menu(bank=12)),
                          ("a cheat over the hook's last byte", lambda: self.menu(self.tail)), ("a set over it", lambda: self.menu(self.last)),
                          ("a hook in the ROM's second 8K", lambda: self.menu(hook=0x2100)), ("a hook over two banks", lambda: self.menu(hook=0xBFFE)),
                          ("a hook past the ROM's first 8K", lambda: self.menu(hook=0x1FFE)), ("a hook past the end", lambda: self.menu(hook=0xFFFE)),
                          ("no such address", lambda: self.menu(hook=-1)), ("nowhere to go on", lambda: self.menu(go=0x10000)),
                          ("a bank of the 128K's", lambda: self.menu(bank=7)), ("a bank a 1MB Next has not", lambda: self.menu(bank=48)),
                          ("a set over a cheat", lambda: self.menu(self.under))):
            with self.subTest(why), self.assertRaises(nxc.Wrong): call()

    def test_memory_the_build_uses_and_does_not_list(self) -> None:
        """OPT1 may say more than the .nex lists: the menu's bank is then none of those between."""
        st, bl = nxc.blocks(self.roomy)
        for top, bank in ((12, 47), (20, 47), (46, 47), (47, 11)):
            out = [[t, d[:2] + bytes((top,)) + d[3:] if t == b"OPT1" else d] for t, d in bl if t not in (nxc.PAK_TAG, nxc.PKS_TAG)]
            f = nxc.seal(self.roomy[:nxc.CHECK_AT], out, nxc.check_key(self.roomy, self.game)[0])
            plan = lambda **more: P.plan(f, self.built, HOOK, WAS, **more)[0]
            self.assertEqual(plan(), bank)
            if top > 12: self.assertRaises(nxc.Wrong, plan, bank=top)

    def test_what_can_be_moved(self) -> None:
        for good in ("f5e52a785c", "eda0eda0", "d3fe3e01", "ed78e61f", "dd7e18", "dd360102", "fdcb0146", "e32259fa", "ed7b56ff", "010000", "cb211f", "3ef7dbfe", "ed8a1234", "19eb09", "ed915720"):
            P.movable(bytes.fromhex(good))
        for bad in ("cd0085", "18fe00", "c30080", "fb7e23", "f37e23", "76003c", "ed5700", "ed4d00", "2a7800", "3afe3f", "ed4b0010", "dde900", "2100", "3e01dd7e", "3e01dd", "c9c9c9", "ff0000", "10fe00", "dd2a0030", "ed9150ff", "ed9250", "ed918e00", "ed928e", "ed79af", "d3fdaf"):
            with self.subTest(bad), self.assertRaises(nxc.Wrong): P.movable(bytes.fromhex(bad))

    def test_the_bank_is_the_source_assembled(self) -> None:
        tool = shutil.which("sjasmplus")
        if not tool: self.skipTest("no sjasmplus")
        out = Path(self.tmp.name) / "nxcplay.bin"
        subprocess.run([tool, "--nologo", "--raw=%s" % out, "firmware/nxcplay.asm"], cwd=ROOT, check=True, capture_output=True)
        self.assertEqual(out.read_bytes(), (ROOT / "firmware" / "nxcplay.bin").read_bytes())


if __name__ == "__main__":
    unittest.main()
