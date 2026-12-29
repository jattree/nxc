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
        cls.game = z80_128(cls.banks, 0x10)
        (tmp / "game.z80").write_bytes(cls.game)
        rom = noise(0x4000)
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
        cls.cheats = [("Infinite lives", [(2, 0x20, 0xC9)]), ("Harder", [(0, 0x2003, 1), (5, 0x3000, 2)])]
        make = lambda out, colours=None, cheats=cls.cheats: nxc.make(str(tmp / "game.z80"), str(tmp / out), target, info,
                                                                     trainer_blocks=[nxc.trn1(n, p) for n, p in cheats], **({"colours": colours} if colours else {}))[0]
        cls.patch = make("out.nex", {"Enhanced": str(tmp / "enh.nex")})
        cls.over = make("out.nex", {"Enhanced": str(tmp / "over.nex")})
        cls.none = make("out.nex", cheats=[])
        cls.poking = make("out.nex", cheats=[("Bad", [(2, 0x1001, 0)])])
        cls.idle = make("out.nex", cheats=[("Nothing", [(2, 0x20, built[2][0x20])])])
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

    def test_places_and_the_recipe(self) -> None:
        for patch, more in ((self.patch, {}), (self.patch, dict(way_at=0x5B80)), (self.norom, dict(way_at=0x5B80))):
            old, new = nxc.apply(patch, game=self.game), nxc.apply(self.menu(patch, **more), game=self.game); a, b = offsets(old), offsets(new)
            changed = {(k, i) for k in a for i in range(nxc.BANK) if old[a[k] + i] != new[b[k] + i]}
            got = P.places(new)
            self.assertIn((47, None), got)
            self.assertTrue(changed <= got and len(got) < 200, sorted(changed - got)[:3])
            self.assertEqual(P.places(old), set())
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
                          ("a hook in the ROM's second 8K", lambda: self.menu(hook=0x2100))):
            with self.subTest(why), self.assertRaises(nxc.Wrong): call()

    def test_the_bank_is_the_source_assembled(self) -> None:
        tool = shutil.which("sjasmplus")
        if not tool: self.skipTest("no sjasmplus")
        out = Path(self.tmp.name) / "nxcplay.bin"
        subprocess.run([tool, "--nologo", "--raw=%s" % out, "firmware/nxcplay.asm"], cwd=ROOT, check=True, capture_output=True)
        self.assertEqual(out.read_bytes(), (ROOT / "firmware" / "nxcplay.bin").read_bytes())


if __name__ == "__main__":
    unittest.main()
