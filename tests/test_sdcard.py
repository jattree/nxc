"""sdcard/, the files a player copies to a Next's SD card, and tools/setup_card.py, which puts them there.

The committed binaries must be exactly what their sources build, as firmware/nxcstub.bin is checked in test_menu_nex.py.
"""
from __future__ import annotations

import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SDCARD = ROOT / "sdcard"
sys.path.insert(0, str(ROOT / "tools"))
import nxc  # noqa: E402
import setup_card  # noqa: E402

CFG = (b"; not a real line, kept as it is\r\n"
       b"TXT,CFG:.browse |\r\n"
       b"Z80,SNA:clear 65367:load \"\x7fsnapload.bas\":f$=\"|\":adj=0:goto 1\r\n"
       b"Z80,SNA:clear 65367:load \"\x7fsnapload.bas\":f$=\"|\":adj=1:goto 1\r\n"
       b"NEX:.nexload |\r\n")


class Binaries(unittest.TestCase):
    @unittest.skipUnless(shutil.which("sjasmplus"), "sjasmplus is not installed")
    def test_the_loader_is_its_source(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "NEXCLASH"
            subprocess.run(["sjasmplus", "--nologo", f"--raw={out}", "nexclash.asm"], cwd=ROOT / "firmware", check=True,
                           capture_output=True)
            self.assertEqual(out.read_bytes(), (SDCARD / "dot" / "NEXCLASH").read_bytes())

    def test_the_hand_off_is_the_tools(self):
        self.assertEqual((SDCARD / "nextzxos" / "NXCHAND.BAS").read_bytes(), nxc.handoff_bas())

    def test_the_game_folder_says_what_goes_in_it(self):
        self.assertIn("one folder per game", (SDCARD / "nxc" / "README.txt").read_text())

    def test_the_line_is_the_one_documented(self):
        for doc in (ROOT / "firmware" / "README.md", ROOT / "README.md"):
            documented = re.search(r"^NXC:.*$", doc.read_text(), re.M).group(0)
            want = documented.replace("<7F>", "\x7f").replace("<83>", "\x83").encode("latin-1")
            self.assertEqual(want, setup_card.NXC_LINE, doc)


class SetupCard(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.root = Path(self.dir.name)
        (self.root / "NEXTZXOS").mkdir()
        (self.root / "NEXTZXOS" / "BROWSER.CFG").write_bytes(CFG)
        (self.root / "MACHINES" / "NEXT").mkdir(parents=True)
        (self.root / "MACHINES" / "NEXT" / "ENNEXTZX.ROM").write_bytes(b"\0" * 16)
        (self.root / "DOT").mkdir()
        (self.root / "DOT" / "OTHER").write_bytes(b"left alone")

    def tearDown(self):
        self.dir.cleanup()

    def run_it(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = setup_card.main([str(self.root), *args])
        return code, out.getvalue(), err.getvalue()

    def cfg(self):
        return (self.root / "NEXTZXOS" / "BROWSER.CFG").read_bytes()

    def tree(self):
        return {str(p.relative_to(self.root)): p.read_bytes() if p.is_file() else None for p in self.root.rglob("*")}

    def test_sets_up_a_card(self):
        code, out, err = self.run_it()
        self.assertEqual(code, 0, err)
        self.assertEqual((self.root / "DOT" / "NXCLOAD").read_bytes(), (SDCARD / "dot" / "NEXCLASH").read_bytes())
        self.assertEqual((self.root / "NEXTZXOS" / "NXCHAND.BAS").read_bytes(), nxc.handoff_bas())
        self.assertEqual((self.root / "DOT" / "OTHER").read_bytes(), b"left alone")
        self.assertTrue((self.root / "nxc").is_dir())
        self.assertTrue((self.root / "nxc" / "README.txt").is_file())
        self.assertTrue((self.root / "tmp").is_dir())
        self.assertEqual((self.root / "NEXTZXOS" / "BROWSER.CFG.bak-pre-nxc").read_bytes(), CFG)
        lines = self.cfg().split(b"\r\n")
        self.assertEqual(lines[2], setup_card.NXC_LINE)
        self.assertTrue(lines[3].startswith(b"Z80,SNA:"))
        self.assertEqual(self.cfg().replace(setup_card.NXC_LINE + b"\r\n", b""), CFG)
        self.assertEqual(self.cfg().count(b"\x7f"), CFG.count(b"\x7f") + setup_card.NXC_LINE.count(b"\x7f"))

    def test_twice_is_the_same_as_once(self):
        self.run_it()
        once = self.tree()
        code, out, _ = self.run_it()
        self.assertEqual(code, 0)
        self.assertEqual(self.tree(), once)
        self.assertIn("already has the NXC line", out)

    def test_an_nxc_line_is_replaced_not_added(self):
        old = b"NXC:.nexclash \"|\"\r\n"
        (self.root / "NEXTZXOS" / "BROWSER.CFG").write_bytes(CFG.replace(b"NEX:", old + b"NEX:"))
        self.assertEqual(self.run_it()[0], 0)
        self.assertEqual(self.cfg().count(b"NXC:"), 1)
        self.assertEqual(self.cfg(), CFG.replace(b"NEX:", setup_card.NXC_LINE + b"\r\nNEX:"))

    def test_the_first_backup_is_kept(self):
        (self.root / "NEXTZXOS" / "BROWSER.CFG.bak-pre-nxc").write_bytes(b"older")
        self.run_it()
        self.assertEqual((self.root / "NEXTZXOS" / "BROWSER.CFG.bak-pre-nxc").read_bytes(), b"older")

    def test_a_dry_run_changes_nothing(self):
        before = self.tree()
        code, out, _ = self.run_it("--dry-run")
        self.assertEqual(code, 0)
        self.assertEqual(self.tree(), before)
        self.assertIn("would add the NXC line", out)
        self.assertIn("would copy", out)

    def test_refuses_what_is_not_a_card(self):
        (self.root / "MACHINES" / "NEXT" / "ENNEXTZX.ROM").unlink()
        before = self.tree()
        code, _, err = self.run_it()
        self.assertEqual(code, 1)
        self.assertIn("does not look like a NextZXOS card", err)
        self.assertEqual(self.tree(), before)

    def test_refuses_a_browser_cfg_with_no_snapshot_line(self):
        (self.root / "NEXTZXOS" / "BROWSER.CFG").write_bytes(b"NEX:.nexload |\r\n")
        code, _, err = self.run_it()
        self.assertEqual(code, 1)
        self.assertIn("no Z80,SNA line", err)
        self.assertEqual(self.cfg(), b"NEX:.nexload |\r\n")

    def test_what_an_update_over_wifi_left(self):
        """c:/nxcupd (spec/UPDATE-PROTOCOL.md, "INSTALL.NEX and c:/nxcupd"): setting up deletes the update's plan
        first, DONE.TXT last of the folder's, then the swaps' temporary names, keeping STATE.TXT, U1.TXT and the rest;
        --dry-run only says so."""
        stage = self.root / "NXCUPD"
        stage.mkdir()
        for name in ("STATE.TXT", "U1.TXT", "SITE.TXT", "DONE.TXT", "1A2B3C4D.OBJ", "PLAN.TXT", "FILES.TXT",
                     "NEWS.STG"):
            (stage / name).write_bytes(name.encode())
        (self.root / "DOT" / "NXC.OLD").write_bytes(b"the launcher replaced last time")
        before = self.tree()
        code, out, _ = self.run_it("--dry-run")
        self.assertEqual((code, self.tree()), (0, before))
        self.assertIn("would delete %s, of the Wi-Fi update" % (stage / "PLAN.TXT"), out)
        code, out, err = self.run_it()
        self.assertEqual(code, 0, err)
        deleted = [os.path.basename(m) for m in re.findall(r"^delete (.+?), ", out, re.M)]
        self.assertEqual(deleted, ["PLAN.TXT", "1A2B3C4D.OBJ", "FILES.TXT", "NEWS.STG", "DONE.TXT", "NXC.OLD"])
        self.assertLess(out.index("NXC.OLD"), out.index("make "))     # before anything else changes
        self.assertEqual(sorted(os.listdir(stage)), ["SITE.TXT", "STATE.TXT", "U1.TXT"])

    def test_lower_case_names_too(self):
        os.rename(self.root / "NEXTZXOS", self.root / "nextzxos")
        os.rename(self.root / "nextzxos" / "BROWSER.CFG", self.root / "nextzxos" / "browser.cfg")
        self.assertEqual(self.run_it()[0], 0)
        self.assertIn(setup_card.NXC_LINE, (self.root / "nextzxos" / "browser.cfg").read_bytes())
        self.assertTrue((self.root / "nextzxos" / "NXCHAND.BAS").is_file())


class MainMenu(unittest.TestCase):
    """The NextZXOS main menu's NXC Games item, in menu 0 of enMenus.cfg: setup_card.py's rules, which INSTALL.NEX
    follows byte for byte (test_install_nex.py compares the two on many more files)."""

    def setUp(self):
        sys.path.insert(0, str(HERE))
        from test_install_nex import STOCK_MENU, EXAMPLE, CUSTOM, ITEM
        self.stock, self.example, self.custom, self.item = STOCK_MENU, EXAMPLE, CUSTOM, ITEM

    def with_item(self, menu: bytes, ending: bytes = b"\n") -> bytes:
        return menu.replace(b"B_rowser:i10" + ending, b"B_rowser:i10" + ending + self.item + ending)

    def round_trip(self, cfg, new):
        self.assertEqual(setup_card.without_menu_item(new, cfg, self.example), cfg)

    def test_no_file_or_an_empty_one(self):
        for cfg in (None, b""):
            new, how = setup_card.with_menu_item(cfg, self.example)
            self.assertEqual((new, how), (self.with_item(self.stock), "added"))
            self.round_trip(cfg, new)
        self.assertEqual(setup_card.with_menu_item(None, None), (None, "no menu"))

    def test_the_stock_menu(self):
        new, how = setup_card.with_menu_item(self.example, self.example)
        self.assertEqual((new, how), (self.with_item(self.example), "added"))
        self.assertEqual(setup_card.with_menu_item(new, self.example), (new, "already in"))
        self.round_trip(self.example, new)

    def test_a_customised_menu_keeps_its_items(self):
        new, how = setup_card.with_menu_item(self.custom, self.example)
        self.assertEqual((new, how), (self.with_item(self.custom, b"\r\n"), "added"))
        self.round_trip(self.custom, new)

    def test_a_file_without_menu_0(self):
        cfg = b"; mine\r\n=1\r\nMine\r\nA_:i0\r\n"
        new, how = setup_card.with_menu_item(cfg, self.example)
        self.assertEqual((new, how), (b"; mine\r\n" + self.with_item(self.stock) + b"=1\r\nMine\r\nA_:i0\r\n", "added"))
        self.round_trip(cfg, new)

    def test_a_full_menu_is_left_alone(self):
        cfg = b"=0\nT\n" + b"".join(b"I%d:i0\n" % i for i in range(10))
        self.assertEqual(setup_card.with_menu_item(cfg, self.example), (cfg, "full"))
        nine = b"=0\nT\n" + b"".join(b"I%d:i0\n" % i for i in range(9))
        self.assertEqual(setup_card.with_menu_item(nine, self.example), (b"=0\nT\n" + self.item + b"\n" +
                                                                          nine[5:], "added"))

    def test_an_older_item_is_replaced(self):
        cfg = b"=0\nT\nB_rowser:i10\nNXC:b .NXC : old\nN2:b.nxc\n"
        new, how = setup_card.with_menu_item(cfg, self.example)
        self.assertEqual((new, how), (b"=0\nT\nB_rowser:i10\n" + self.item + b"\n", "replaced"))

    def test_on_a_card(self):
        """--remove takes it out again: enMenus.cfg as it was, or none again, and no backup left."""
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "NEXTZXOS").mkdir()
            (root / "NEXTZXOS" / "BROWSER.CFG").write_bytes(CFG)
            (root / "NEXTZXOS" / "enMenus-example.cfg").write_bytes(self.example)
            (root / "MACHINES" / "NEXT").mkdir(parents=True)
            (root / "MACHINES" / "NEXT" / "ENNEXTZX.ROM").write_bytes(b"\0" * 16)
            for cfg in (None, self.custom):
                if cfg is not None:
                    (root / "NEXTZXOS" / "enMenus.cfg").write_bytes(cfg)
                setup_card.setup(str(root), say=lambda s: None)
                menus = (root / "NEXTZXOS" / "enMenus.cfg").read_bytes()
                self.assertEqual(menus.count(self.item), 1)
                setup_card.remove(str(root), say=lambda s: None)
                after = root / "NEXTZXOS" / "enMenus.cfg"
                self.assertEqual(after.read_bytes() if after.exists() else None, cfg)
                self.assertFalse((root / "NEXTZXOS" / "enMenus.cfg.bak-pre-nxc").exists())


if __name__ == "__main__":
    unittest.main()
