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
        built[2] = built[2][:0x1000] + WAS + built[2][0x1000 + len(WAS):]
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
        norom = dict(built); norom[12] = noise(256).ljust(16384, b"\0")
        (tmp / "norom.nex").write_bytes(nex(norom))
        cls.norom = make("norom.nex")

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
        path.write_bytes(self.menu()); index = update.index_originals([folder], {len(self.game)})
        with self.assertRaises(ValueError): update.update(path, index)
        data = update.update(path, index, self.patch)[0]; got = json.loads(data)
        self.assertEqual(got["features"]["menu-in-play"]["views"], sorted(v for v, w in got["views"].items() if w["base"] != "plain"))
        path.with_suffix(".nxcr").write_bytes(data)
        self.assertEqual(update.update(path, index)[0], data)
        nxcr_check_release.check_release(path, [folder / "game.z80"])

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
        for good in ("f5e52a785c", "eda0eda0", "ed78e61f", "dd7e18", "dd360102", "fdcb0146", "e32259fa", "ed7b56ff", "010000", "cb211f", "3ef7dbfe", "ed8a1234", "19eb09", "ed915720"):
            P.movable(bytes.fromhex(good))
        for bad in ("cd0085", "18fe00", "c30080", "fb7e23", "f37e23", "76003c", "ed5700", "ed4d00", "2a7800", "3afe3f", "ed4b0010", "dde900", "2100", "3e01dd7e", "3e01dd", "c9c9c9", "ff0000", "10fe00", "dd2a0030", "ed9150ff", "ed9250"):
            with self.subTest(bad), self.assertRaises(nxc.Wrong): P.movable(bytes.fromhex(bad))

    def test_the_bank_is_the_source_assembled(self) -> None:
        tool = shutil.which("sjasmplus")
        if not tool: self.skipTest("no sjasmplus")
        out = Path(self.tmp.name) / "nxcplay.bin"
        subprocess.run([tool, "--nologo", "--raw=%s" % out, "firmware/nxcplay.asm"], cwd=ROOT, check=True, capture_output=True)
        self.assertEqual(out.read_bytes(), (ROOT / "firmware" / "nxcplay.bin").read_bytes())


if __name__ == "__main__":
    unittest.main()
