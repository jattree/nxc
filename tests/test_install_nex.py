"""firmware/install.asm, INSTALL.NEX: the card setup on the Next itself, checked against tools/setup_card.py.

Each test sets up a card as a host folder, runs INSTALL.NEX on the Z80 harness (tests/install_harness.py) from a release
folder on it, choosing INSTALL at its menu, and runs setup_card.py on a copy of the same card: the two must leave the
same files, byte for byte, or both refuse and change nothing. UPDATE and REMOVE are in test_install_jobs.py.
"""
from __future__ import annotations

import os
import random
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SDCARD = ROOT / "sdcard"
NEX = ROOT / "firmware" / "INSTALL.NEX"
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(HERE))
import setup_card  # noqa: E402
import make_release  # noqa: E402
import install_harness as ih  # noqa: E402

HAVE_ASM = shutil.which("sjasmplus") is not None
HAVE_ALL = HAVE_ASM and ih.z80 is not None
REL = "nxc-install"
LINE = setup_card.NXC_LINE + b"\r\n"
SNAP0 = b"Z80,SNA:clear 65367:load \"\x7fsnapload.bas\":f$=\"|\":adj=0:goto 1"
SNAP1 = b"Z80,SNA:clear 65367:load \"\x7fsnapload.bas\":f$=\"|\":adj=1:goto 1"
CFG = (b"; not a real line, kept as it is\r\n"
       b"TXT,CFG:.browse |\r\n" + SNAP0 + b"\r\n" + SNAP1 + b"\r\n"
       b"NEX:.nexload |\r\n")
OLD_NEXCLASH = b"an older loader"
# NextZXOS's c:/nextzxos/enMenus-example.cfg (the same on v2.09 and v26.11): its main menu, menu 0, and one more
STOCK_MENU = (b"=0\nNextZXOS\nB_rowser:i10\nCommand L_ine:i2\nN_extBASIC:i0\nC_alculator:i1\nG_uide:gNextZXOS\n"
              b"M_ore...:m1\n")
EXAMPLE = STOCK_MENU + b"=6\nTools\nSet C_lock:bLOAD\"\x7fsetrtc.bas\"\nU_pdater:bLOAD\"\x7fupdater.bas\"\nB_ack...:m1\n"
ITEM = setup_card.MENU_ITEM

# browser.cfg files with something for each of setup_card.py's rules: where the line goes, which lines are NXC lines,
# line endings, case and spaces in the names before ':'.
VARIANTS = {
    "stock": CFG,
    "an old NXC line": CFG.replace(b"NEX:", b"NXC:.nexclash \"|\"\r\nNEX:"),
    "two NXC lines": b"NXC:one\r\n" + CFG + b"nxc:two\r\n",
    "the line already": CFG.replace(SNAP0, setup_card.NXC_LINE + b"\r\n" + SNAP0),
    "the line, but LF": CFG.replace(SNAP0, setup_card.NXC_LINE + b"\n" + SNAP0),
    "the line, last, no end": CFG + setup_card.NXC_LINE,
    "LF endings": CFG.replace(b"\r\n", b"\n"),
    "CR endings": CFG.replace(b"\r\n", b"\r"),
    "no ending at the end": CFG.rstrip(b"\r\n"),
    "lower case": CFG.replace(b"Z80,SNA", b"z80,sna"),
    "SNA first, spaces, tabs": CFG.replace(b"Z80,SNA:", b" sna ,\tZ80\x0b:", 1),
    "Z80 alone first": b"Z80:.something |\r\nSNA:.other |\r\n" + CFG,
    "Z80,SNA,TAP": CFG.replace(b"Z80,SNA:", b"TAP,Z80,SNA:", 1),
    "a space inside": CFG.replace(b"Z80,SNA:", b"Z 80,SNA:", 1),
    "NXC with spaces": CFG.replace(b"NEX:", b"  nxc , NXP :old\r\nNEX:"),
    "NXC in a comment": b"; NXC: not a line\r\n" + CFG,
    "colon later": b"Z80 SNA no colon\r\n" + CFG,
    "an NXC line before the snapshots": b"NXC:.x\r\n" + CFG,
    "an empty line, a lone colon": b"\r\n:\r\n" + CFG,
    "mixed endings": b"A:1\nB:2\r\nC:3\r" + CFG,
    "the line, then more NXC": CFG.replace(SNAP0, setup_card.NXC_LINE + b"\r\n" + SNAP0) + b"NXC:again\r\n",
    "no Z80,SNA line": b"NEX:.nexload |\r\n",
    "empty": b"",
}


# enMenus.cfg files (None: none on the card) with something for each of setup_card.py's rules for the main menu's
# item: where it goes, what is NXC's, a full menu, no menu 0, line endings, spaces.
CUSTOM = (b"=0\r\nMy Next\r\nG_ames:bLOAD \"c:/games/menu.bas\"\r\nB_rowser:i10\r\nN_extBASIC:i0\r\n"
          b"=6\r\nTools\r\nU_pdater:bLOAD\"\x7fupdater.bas\"\r\n")
MENU_VARIANTS = {
    "no file": None,
    "empty": b"",
    "stock": EXAMPLE,
    "stock, CR LF": EXAMPLE.replace(b"\n", b"\r\n"),
    "stock, CR": EXAMPLE.replace(b"\n", b"\r"),
    "customised": CUSTOM,
    "no menu 0": b"=1\nMine\nA_:i0\n",
    "no menu 0, CR LF, no last ending": b"=5\r\nMine\r\nA_:i0",
    "full": b"=0\nT\n" + b"".join(b"I%d:i0\n" % i for i in range(10)),
    "full, blank lines": b"=0\nT\n\n" + b"".join(b"I%d:i0\n \n" % i for i in range(10)),
    "nine": b"=0\nT\n" + b"".join(b"I%d:i0\n" % i for i in range(9)),
    "no Browser": b"=0\nT\nA_:i0\n=1\nX\nB:i1\n",
    "the Browser last, no ending": b"=0\nT\nA_:i0\nB_rowser:i10",
    "a title alone, no ending": b"=0\nT",
    "a title alone": b"=0\nT\n",
    "no title": b"=0\n=1\nX\nA:i0\n",
    "the item already": STOCK_MENU.replace(b"i10\n", b"i10\n" + ITEM + b"\n"),
    "the item, CR LF in an LF file": STOCK_MENU.replace(b"i10\n", b"i10\n" + ITEM + b"\r\n"),
    "the item, last, no ending": STOCK_MENU + ITEM,
    "an older item": b"=0\nT\nB_rowser:i10\nNXC:b .NXC : old\n=1\nX\nNXC:b.nxc\n",
    "two items": b"=0\nT\nN1:b.nxc\nB_rowser:i10\nN2:B.NXC:x\n",
    "not the item": b"=0\nT\nN1:b.nxcgames\nN2:b.nxc2:\nB_rowser:i10x\nB_rowser: I 1 0\n",
    "spaces, =00": b"  =00 \nT\nB_rowser : i 10\n",
    "blank lines": b"=0\nT\n\n \t\nB_rowser:i10\n\n",
    "two menu 0s": b"=0\nA\nB_rowser:i10\n=0\nB\nC:i0\n",
    "mixed endings": b"; c\r=0\nT\r\nB_rowser:i10\n",
    "= alone": b"=\nT\nB_rowser:i10\n",
    "a comment before the menus": b"; mine\r\n=1\r\nMine\r\nA_:i0\r\n",
    "no menus, no last ending": b"just text",
    "no example, no file": None,
    "no example, no menu 0": b"=1\nMine\nA_:i0\n",
}


def random_menus(rng: random.Random) -> bytes | None:
    parts = [b"=0", b"=1", b" =00", b"=", b"T", b"", b" ", b"B_rowser:i10", b"Br:I 10", b"A:i0", b"N:b.nxc", b"N:b .NXC:x",
             b"N:b.nxcx", ITEM, b"G:gNextZXOS", b"; c", b"X:i10:y"]
    ends = [b"\r\n", b"\n", b"\r", b"\n", b"\n"]
    if rng.random() < 0.1:
        return None
    lines = [rng.choice(parts) + rng.choice(ends) for _ in range(rng.randint(0, 14))]
    out = b"".join(lines)
    return out[:-rng.randint(0, 2)] if out and rng.random() < 0.3 else out


def random_cfg(rng: random.Random) -> bytes:
    parts = [b"Z80,SNA:a", b"z80, sna :b", b"NXC:c", b" nxc:d", b"SNA,Z80:e", b"NEX:.nexload |", b"; comment",
             b"TXT,CFG:.browse |", b"Z80:f", b"SNA:g", b"NXCX:h", b"", b":", b"N XC:i", setup_card.NXC_LINE, b"Z80,NXC:j"]
    ends = [b"\r\n", b"\n", b"\r", b"\r\n", b"\r\n"]
    lines = [rng.choice(parts) + rng.choice(ends) for _ in range(rng.randint(0, 9))]
    out = b"".join(lines)
    return out[:-rng.randint(0, 2)] if out and rng.random() < 0.3 else out


def write_lists(rel: Path, date: str = "2026-11-29", known: bytes = b"") -> str:
    """RELEASE.TXT for the files a release folder holds now and those its INSTALL.NEX carries, as make_release.py
    writes it, and KNOWN.TXT with the lines given. Returns the release's id."""
    lines = []
    for path in make_release.card_files(str(rel)) if (rel / "nxc").is_dir() else []:
        data = make_release.release_file(str(rel), path)
        if data is not None:
            lines.append(make_release.list_line(path, data))
    rid = make_release.release_id(lines, date)
    (rel / "RELEASE.TXT").write_bytes(b"NXC release %s\r\n" % rid.encode() + b"".join(lines))
    (rel / "KNOWN.TXT").write_bytes(b"NXC known\r\n" + known)
    return rid


def make_card(root: Path, cfg: bytes = CFG, release: bool = True, menus: bytes | None = None,
              example: bytes | None = EXAMPLE) -> None:
    """The card test_sdcard.py uses, with NextZXOS's enMenus-example.cfg and an enMenus.cfg if one is given, and the
    release folder on it: INSTALL.NEX, which carries the loader, its hand-off and the nxc folder's README, an nxc
    folder for patches, and the lists."""
    (root / "NEXTZXOS").mkdir(parents=True)
    (root / "NEXTZXOS" / "BROWSER.CFG").write_bytes(cfg)
    if example is not None:
        (root / "NEXTZXOS" / "enMenus-example.cfg").write_bytes(example)
    if menus is not None:
        (root / "NEXTZXOS" / "enMenus.cfg").write_bytes(menus)
    (root / "MACHINES" / "NEXT").mkdir(parents=True)
    (root / "MACHINES" / "NEXT" / "ENNEXTZX.ROM").write_bytes(b"\0" * 16)
    (root / "DOT").mkdir()
    (root / "DOT" / "OTHER").write_bytes(b"left alone")
    if release:
        rel = root / REL
        (rel / "nxc").mkdir(parents=True)
        shutil.copyfile(NEX, rel / "INSTALL.NEX")
        write_lists(rel)


def add_patch(root: Path, folder: str, name: str, data: bytes) -> None:
    (root / REL / "nxc" / folder).mkdir(parents=True, exist_ok=True)
    (root / REL / "nxc" / folder / name).write_bytes(data)


def save_png(path: Path, rows: list[bytes], scale: int = 3) -> None:
    """Layer 2's palette indices as a PNG in the colours install_art.py gives them, each pixel scale x scale."""
    import struct, zlib
    art = (ROOT / "firmware" / "install_art.asm").read_text()
    block = art.split("art_palette:", 1)[1].split("art_font:", 1)[0]
    pal = bytes(int(b[1:], 16) for line in block.split() for b in line.split(",") if b.startswith("$"))
    rgb = []
    for i in range(0, len(pal), 2):
        r, g, b = pal[i] >> 5, pal[i] >> 2 & 7, (pal[i] & 3) << 1 | pal[i + 1] & 1
        rgb.append(bytes((r * 255 // 7, g * 255 // 7, b * 255 // 7)))
    raw = b"".join(b"\0" + b"".join(rgb[i] * scale if i < len(rgb) else b"\xff\0\xff" * scale for i in row)
                   for row in rows for _ in range(scale))
    chunk = lambda kind, data: struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 320 * scale, 256 * scale, 8, 2, 0,
                                                                         0, 0)) + chunk(b"IDAT", zlib.compress(raw))
                     + chunk(b"IEND", b""))


WRITES = {"0x9a+w", "0xaa", "0xad", "0xaf", "0xb0"}       # F_OPEN for writing, F_MKDIR, F_UNLINK, F_CHMOD, F_RENAME


def wrote(machine) -> list:
    """Each call that changes the card."""
    return [c for c in machine.calls if c[0] in WRITES]


def flat(machine) -> str:
    """What it printed, as one line of words: the screen's line breaks do not matter."""
    return " ".join(machine.text().split())


@unittest.skipUnless(HAVE_ASM, "sjasmplus is not installed")
class Binary(unittest.TestCase):
    def test_the_nex_is_its_source(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as d:
            subprocess.run(["sjasmplus", "--nologo", str(ROOT / "firmware" / "install.asm")], cwd=d, check=True,
                           capture_output=True)
            self.assertEqual((Path(d) / "INSTALL.NEX").read_bytes(), (ROOT / "firmware" / "INSTALL.NEX").read_bytes())

    def test_it_holds_setup_cards_line(self):
        nex = NEX.read_bytes()
        self.assertEqual(nex.count(LINE), 1)
        self.assertEqual(nex[:4], b"Next")
        # bank 2: its code, variables and stack; bank 0: the screen's code, its art and what it says
        self.assertEqual([b for b in range(112) if nex[18 + b]], [0, 2])

    def test_it_carries_what_does_not_change(self):
        """After its banks: the loader, its hand-off and the nxc folder's README as sdcard/ has them, and the ident,
        each where its tail's list says; NEXLOAD leaves the file open, its handle at nex_handle."""
        nex = NEX.read_bytes()
        carried = make_release.tail_files(nex)
        want = {"dot/NXCLOAD": SDCARD / "dot" / "NEXCLASH", "nextzxos/NXCHAND.BAS": SDCARD / "nextzxos" / "NXCHAND.BAS",
                "dot/NXC": SDCARD / "dot" / "NXC",
                "nxc/README.txt": SDCARD / "nxc" / "README.txt",
                "fogjaw/IDENT.GMS": ROOT / "firmware" / "fogjaw" / "IDENT.GMS",
                "fogjaw/IDENT.GIN": ROOT / "firmware" / "fogjaw" / "IDENT.GIN"}
        self.assertEqual(sorted(carried), sorted(want))
        for path, host in want.items():
            self.assertEqual(carried[path], host.read_bytes(), path)
        self.assertTrue(nex.endswith(want["fogjaw/IDENT.GIN"].read_bytes()))    # the ident's pictures last
        self.assertEqual(nex[512 + 2 * 16384:][:9], make_release.TAIL_MAGIC)
        if HAVE_ALL:
            _, symbols = ih.assemble()
            self.assertEqual(int.from_bytes(nex[140:142], "little"), symbols["nex_handle"])
            self.assertEqual(symbols["TAIL_AT"], 512 + 2 * 16384)


@unittest.skipUnless(HAVE_ALL, "needs sjasmplus and the z80 package")
class AgainstSetupCard(unittest.TestCase):
    nex = symbols = None

    @classmethod
    def setUpClass(cls):
        cls.nex, cls.symbols = ih.assemble()

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR"))
        self.base = Path(self.dir.name)

    def tearDown(self):
        self.dir.cleanup()

    def card(self, name: str, cfg: bytes = CFG, release: bool = True, menus: bytes | None = None,
             example: bytes | None = EXAMPLE) -> Path:
        root = self.base / name
        make_card(root, cfg, release, menus, example)
        return root

    def install(self, root: Path, keys=("enter",), attrs=None, job="1", nex=None, **kw) -> ih.InstallMachine:
        """INSTALL.NEX run from the card's release folder (its lists written for what it holds now), the job chosen at
        its menu, then the keys given."""
        if (root / REL / "nxc").is_dir() and any(p.is_dir() for p in (root / REL / "nxc").iterdir()):
            write_lists(root / REL)                 # (patches added since the card was made)
        card = ih.Card(root, attrs)
        machine = ih.InstallMachine(nex or self.nex, self.symbols, card, keys=[job] + list(keys), **kw).run()
        self.assertEqual(machine.clean(), [])
        self.assertTrue(machine.lines()[-1].startswith("Press any key to restart") or
                        "Press any key to restart" in machine.text(), machine.text())
        return machine

    def setup_card(self, root: Path, release: Path):
        try:
            setup_card.setup(str(root), source=str(release), say=lambda s: None)
            return None
        except setup_card.Refused as e:
            return str(e)

    def compare_menus(self, menus: bytes | None, example: bytes | None = EXAMPLE) -> ih.InstallMachine:
        """INSTALL.NEX and setup_card.py, each on its own copy of a card with this enMenus.cfg, then REMOVE (keeping
        the patches) and setup_card.py --remove: the same card each time, byte for byte. Returns INSTALL's run."""
        n = len(os.listdir(self.base))
        a = self.card("a%d" % n, menus=menus, example=example)
        b = self.card("b%d" % n, release=False, menus=menus, example=example)
        machine = self.install(a)
        self.assertIsNone(self.setup_card(b, a / REL))
        self.assertEqual(ih.Card(a).tree(skip=REL), ih.Card(b).tree())
        new, how = setup_card.with_menu_item(menus, example)
        self.assertEqual(machine.result("Main menu"), {"added": "added", "replaced": "replaced",
                                                       "already in": "already in"}.get(how, "not added"))
        self.remove(a, machine)
        setup_card.remove(str(b), str(a / REL), say=lambda s: None)
        self.assertEqual(ih.Card(a).tree(skip=REL), ih.Card(b).tree())
        return machine

    def remove(self, root: Path, machine=None) -> ih.InstallMachine:
        card = ih.Card(root)
        out = ih.InstallMachine(self.nex, self.symbols, card, keys=["3", "n", "enter"]).run()
        self.assertEqual(out.clean(), [])
        self.assertIn("Press any key to restart", out.text())
        return out

    def compare(self, cfg: bytes) -> ih.InstallMachine:
        """INSTALL.NEX and setup_card.py, each on its own copy of a card with this browser.cfg."""
        n = len(os.listdir(self.base))
        a, b = self.card("a%d" % n, cfg), self.card("b%d" % n, cfg, release=False)
        before = ih.Card(a).tree()
        machine = self.install(a)
        refused = self.setup_card(b, a / REL)
        if refused:
            self.assertIn("Stopped. Nothing was changed.", machine.text())
            self.assertEqual(ih.Card(a).tree(), before)
            self.assertEqual(wrote(machine), [])
        else:
            self.assertNotIn("Stopped", machine.text())
            self.assertEqual(ih.Card(a).tree(skip=REL), ih.Card(b).tree())
            self.assertEqual(ih.Card(a).find("nextzxos/browser.cfg").read_bytes(), setup_card.with_nxc_line(cfg))
        return machine

    def test_the_ident_plays_from_install_nex_itself(self):
        """To its end: its pictures read through the handle NEXLOAD left open, to the end of INSTALL.NEX, which is never
        closed; its sound read into pages first and the ring at 0x4000 filled from them; every page it had given back,
        and MMU7 bank 0's again (clean())."""
        root = self.card("a")
        machine = ih.InstallMachine(self.nex, self.symbols, ih.Card(root), keys=["4"], ident=True).run()
        self.assertEqual(machine.clean(), [])
        self.assertGreater(machine.ident_reads, 300)                  # a key looked for each frame, about 6 s
        self.assertEqual(machine.handles[machine.nex_handle][3], len(self.nex))
        self.assertEqual(len(machine.freed), 1 + 3 + 12)              # a chunk's, the palette's, the sound's
        gms = make_release.tail_files(self.nex)["fogjaw/IDENT.GMS"]
        played = bytes(machine.samples)                                # CTC 0's interrupt, 15,625 times a second
        self.assertEqual(played[:len(gms) - 8], gms[8:])               # every sample, through all 12 pages
        self.assertEqual(set(played[len(gms) - 8:]), {0x80})           # then silence to the ident's end

    def test_every_glyph_is_one_colour(self):
        """Text a TV can scale without smearing it: on the menu and at a job's end, at the Next's own resolution, no
        pixel of a heading is a shade between black and its colour, and the small text, the footer and the info page
        too, is in the font, in ivory or lime. The pictures are written for a look as PNGs if NXC_SCREENS names a
        folder."""
        sym = self.symbols
        solid = {sym[c] for c in ("C_BLACK", "C_LIME", "C_IVORY", "C_RED", "C_DIM", "C_DARK")}
        solid |= {sym["R_LIME"], sym["R_LIME"] + 3, sym["R_IVORY"], sym["R_IVORY"] + 3}      # a heading: its ends only
        solid |= {sym["R_LOGO"], sym["R_LOGO"] + 1, sym["R_LOGO"] + 2}                       # the logo: its three
        root = self.card("a")
        for name, keys in (("menu", ["4"]), ("info", ["i"]), ("install-done", ["1", "enter"])):
            with self.subTest(name):
                machine = ih.InstallMachine(self.nex, self.symbols, ih.Card(root), keys=keys)
                try:
                    machine.run()
                except ih.Hung:
                    self.assertEqual(name, "info")          # (it waits for a key to go back)
                rows = machine.layer2()
                used = set().union(*map(set, rows))
                self.assertEqual(used - solid, set())
                foot = {i for row in rows[sym["FOOT_Y"]:sym["FOOT_Y"] + 8] for i in row}
                want = {"menu": {"C_BLACK", "C_IVORY", "C_LIME"}, "info": {"C_BLACK", "C_IVORY"},
                        "install-done": {"C_BLACK"}}[name]          # (no credit footer)
                self.assertEqual(foot, {sym[c] for c in want})
                if os.environ.get("NXC_SCREENS"):
                    save_png(Path(os.environ["NXC_SCREENS"]) / ("install-nex-%s.png" % name), rows)

    def test_every_rule_for_browser_cfg(self):
        for name, cfg in VARIANTS.items():
            with self.subTest(name):
                machine = self.compare(cfg)
                if name == "the line already":
                    self.assertEqual(machine.result("NXC line"), "already in")
                elif name.startswith("the line,"):
                    self.assertEqual(machine.result("NXC line"), "replaced")

    def test_every_rule_for_the_main_menu(self):
        for name, menus in MENU_VARIANTS.items():
            with self.subTest(name):
                example = None if name.startswith("no example") else EXAMPLE
                self.compare_menus(menus, example)

    def test_random_main_menus(self):
        rng = random.Random(20261130)
        for i in range(150):
            menus = random_menus(rng)
            with self.subTest(i=i, menus=menus):
                self.compare_menus(menus)

    def test_remove_puts_the_main_menu_back(self):
        """INSTALL, then REMOVE: enMenus.cfg byte for byte as it was, or gone again if there was none, its backup
        gone; UPDATE twice: nothing changed the second time; a customised menu 0 keeps its items."""
        for name in ("no file", "stock", "stock, CR LF", "customised", "no menu 0", "nine", "no Browser",
                     "a comment before the menus", "empty"):
            with self.subTest(name):
                menus = MENU_VARIANTS[name]
                root = self.card(name.replace(" ", "-").replace(",", ""), menus=menus)
                self.install(root)
                after = ih.Card(root).find("nextzxos/enMenus.cfg").read_bytes()
                self.assertEqual(after.count(ITEM), 1)
                if b"=0" in (menus or b""):                     # its own menu 0, the item in it
                    self.assertEqual(after.replace(ITEM + b"\r\n", b"").replace(ITEM + b"\n", b""), menus)
                else:                                           # the stock one, with it, added
                    self.assertEqual(after.replace(STOCK_MENU.replace(b"i10\n", b"i10\n" + ITEM + b"\n"), b""),
                                     menus or b"")
                if menus is not None:
                    self.assertEqual(ih.Card(root).find("nextzxos/enMenus.cfg.bak-pre-nxc").read_bytes(), menus)
                self.remove(root)
                card = ih.Card(root)
                if menus is None:
                    self.assertIsNone(card.find("nextzxos/enMenus.cfg"))
                else:
                    self.assertEqual(card.find("nextzxos/enMenus.cfg").read_bytes(), menus)
                self.assertIsNone(card.find("nextzxos/enMenus.cfg.bak-pre-nxc"))

    def test_the_item_goes_after_the_browser(self):
        root = self.card("a", menus=CUSTOM)
        machine = self.install(root)
        self.assertEqual(machine.result("Main menu"), "added")
        self.assertIn("Done. Choose NXC Games in the main menu, or a .nxc in the Browser, to play.", flat(machine))
        lines = ih.Card(root).find("nextzxos/enMenus.cfg").read_bytes().split(b"\r\n")
        self.assertEqual(lines[:6], [b"=0", b"My Next", b"G_ames:bLOAD \"c:/games/menu.bas\"", b"B_rowser:i10", ITEM,
                                     b"N_extBASIC:i0"])
        root = self.card("b")
        self.install(root)
        self.assertEqual(ih.Card(root).find("nextzxos/enMenus.cfg").read_bytes(),
                         STOCK_MENU.replace(b"i10\n", b"i10\n" + ITEM + b"\n"))

    def test_a_full_main_menu_is_left_alone(self):
        menus = MENU_VARIANTS["full"]
        root = self.card("a", menus=menus)
        machine = self.install(root)
        self.assertEqual(machine.result("Main menu"), "not added")
        self.assertIn("The NextZXOS main menu has 10 items, the most it takes, so NXC Games is not in it.", flat(machine))
        self.assertIn("Done. Choose a .nxc in the Browser to play it.", flat(machine))
        self.assertEqual(ih.Card(root).find("nextzxos/enMenus.cfg").read_bytes(), menus)
        self.assertIsNone(ih.Card(root).find("nextzxos/enMenus.cfg.bak-pre-nxc"))

    def test_the_info_page(self):
        """I at the menu: who made what, in the owner's words (a line too long for the screen carried on to the next),
        each line drawn; any key goes back to the menu."""
        sym = self.symbols
        root = self.card("a")
        machine = ih.InstallMachine(self.nex, sym, ih.Card(root), keys=["i"])
        with self.assertRaises(ih.Hung):            # waiting for a key to go back
            machine.run()
        memory = machine.page(machine.m.memory[sym["txt_page"]])          # the text page's (inst_txt.asm)
        at, y, lines = sym["info_lines"] - sym["TXT_AT"], sym["INFO_Y"], []
        rows = machine.layer2()
        while memory[at] != 0xFF:
            y += memory[at]
            colour, x = memory[at + 1], memory[at + 2] | memory[at + 3] << 8
            text = bytes(memory[at + 4:at + 80]).split(b"\0")[0].decode()
            lines.append((x, text))
            drawn = {i for row in rows[y:y + 8] for i in row[x:x + 8 * len(text)]}
            self.assertEqual(drawn, {sym["C_BLACK"], colour}, text)
            self.assertLessEqual(x + 8 * len(text), 320 - 16, text)
            at += 4 + len(text) + 1
        said = " ".join(text for _, text in lines)
        self.assertEqual(said, ".nxc loader, installer, launcher: Jon Attree each patch: its author, shown on its own "
                               "menu NexClash toolkit Dean Woodyatt (Bleugh.biz), with Jon Attree bleughb/nexclash, "
                               "GPL-3.0-or-later Font: Press Start 2P Copyright 2012 The Press Start 2P Project Authors "
                               "(cody@zone38.net), SIL Open Font License 1.1 Fogjaw Games")
        self.assertEqual([x for x, _ in lines], [16, 32, 48, 32, 48, 16, 32, 48, 32, 16, 32, 32, 32, 16])
        back = ih.InstallMachine(self.nex, sym, ih.Card(root), keys=["i", "space", "4"]).run()
        self.assertEqual(back.clean(), [])
        self.assertEqual(wrote(back), [])

    def test_the_main_menus_item_is_setup_cards(self):
        nex = NEX.read_bytes()
        self.assertEqual(nex.count(ITEM), 1)
        self.assertEqual(self.symbols["MENU_ITEM_LEN"], len(ITEM))

    def test_random_browser_cfgs(self):
        rng = random.Random(20261129)
        for i in range(300):
            cfg = random_cfg(rng)
            with self.subTest(i=i, cfg=cfg):
                self.compare(cfg)

    def test_what_it_says(self):
        machine = self.install(self.card("a"))
        for label, result in (("NextZXOS card", "OK"), ("Files to install", "OK"), ("browser.cfg", "OK"),
                              ("Room on the card", "OK"), ("Folder c:/dot", "there"), ("Folder c:/nxc", "made"),
                              ("Folder c:/tmp", "made"), ("dot/NXCLOAD", "copied"), ("nextzxos/NXCHAND.BAS", "copied"),
                              ("nxc/README.txt", "copied"), ("browser.cfg backup", "made"), ("NXC line", "added")):
            self.assertEqual(machine.result(label), result, label)
        self.assertIn("Opened from C:/NXC-IN~1/", machine.lines())
        self.assertIn("puts the", machine.text())
        self.assertTrue(all(len(line) <= 32 for line in machine.lines()))
        good = [attr for line, attr in machine.printed if line.endswith(" OK")]
        self.assertEqual(set(good), {self.symbols["ATTR_GOOD"]})
        self.assertIn("Press any key to restart the", machine.screens[-1])

    def test_twice_is_the_same_as_once(self):
        root = self.card("a")
        self.install(root)
        once = ih.Card(root).tree()
        machine = self.install(root)
        self.assertEqual(ih.Card(root).tree(), once)
        for label, result in (("Folder c:/nxc", "there"), ("Folder c:/tmp", "there"), ("dot/NXCLOAD", "up to date"),
                              ("nextzxos/NXCHAND.BAS", "up to date"), ("browser.cfg backup", "kept"),
                              ("NXC line", "already in")):
            self.assertEqual(machine.result(label), result, label)
        self.assertIsNone(machine.result("nxc/README.txt"))     # there already: left as it is
        self.assertEqual(wrote(machine), [])

    def test_a_stock_browser_cfg_again_gets_the_line_back(self):
        root = self.card("a")
        self.install(root)
        ih.Card(root).find("nextzxos/browser.cfg").unlink()
        (root / "NEXTZXOS" / "BROWSER.CFG").write_bytes(CFG)      # a NextZXOS update put its own back
        machine = self.install(root)
        self.assertEqual(machine.result("NXC line"), "added")
        self.assertEqual(machine.result("browser.cfg backup"), "kept")
        self.assertEqual(ih.Card(root).find("nextzxos/browser.cfg").read_bytes(), setup_card.with_nxc_line(CFG))
        self.assertEqual((root / "NEXTZXOS" / "browser.cfg.bak-pre-nxc").read_bytes(), CFG)

    def test_attributes_in_the_way_are_cleared_and_put_back(self):
        root = self.card("a")
        (root / "DOT" / "NXCLOAD").write_bytes(OLD_NEXCLASH)
        (root / "NEXTZXOS" / "NXCHAND.BAS").write_bytes(b"an older, longer hand-off " * 20)     # cut to the new length
        attrs = {"DOT/NXCLOAD": ih.RO | ih.SYSTEM | ih.HIDDEN | ih.ARCHIVE, "NEXTZXOS/NXCHAND.BAS": ih.HIDDEN | ih.SYSTEM,
                 "NEXTZXOS/BROWSER.CFG": ih.RO | ih.ARCHIVE}
        machine = self.install(root, attrs=attrs)
        card = machine.card
        self.assertEqual((root / "DOT" / "NXCLOAD").read_bytes(), (SDCARD / "dot" / "NEXCLASH").read_bytes())
        self.assertEqual((root / "NEXTZXOS" / "NXCHAND.BAS").read_bytes(), (SDCARD / "nextzxos" / "NXCHAND.BAS").read_bytes())
        self.assertEqual(card.attr(card.find("dot/nxcload")), ih.RO | ih.SYSTEM | ih.HIDDEN | ih.ARCHIVE)
        self.assertEqual(card.attr(card.find("nextzxos/nxchand.bas")), ih.HIDDEN | ih.SYSTEM)
        self.assertEqual(card.attr(card.find("nextzxos/browser.cfg")), ih.RO | ih.ARCHIVE)
        self.assertEqual(card.find("nextzxos/browser.cfg").read_bytes(), setup_card.with_nxc_line(CFG))
        self.assertIsNone(card.find("nextzxos/browser.cfg.nxc-old"))
        self.assertIsNone(card.find("nextzxos/browser.cfg.nxc-new"))

    def test_browser_cfgs_other_attributes(self):
        for attr in (0, ih.SYSTEM | ih.HIDDEN, ih.SYSTEM | ih.HIDDEN | ih.RO):
            with self.subTest(attr=attr):
                root = self.card("attr%d" % attr)
                machine = self.install(root, attrs={"NEXTZXOS/BROWSER.CFG": attr})
                self.assertEqual(machine.card.attr(machine.card.find("nextzxos/browser.cfg")), attr)
                self.assertEqual(machine.card.find("nextzxos/browser.cfg").read_bytes(), setup_card.with_nxc_line(CFG))

    def test_refusals_change_nothing(self):
        def no_rom(root):
            (root / "MACHINES" / "NEXT" / "ENNEXTZX.ROM").unlink()

        def no_cfg(root):
            (root / "NEXTZXOS" / "BROWSER.CFG").unlink()

        def other_release(root):                    # its loader of another CRC, as another release's would be
            lists = root / REL / "RELEASE.TXT"
            lines = lists.read_bytes().split(b"\r\n")
            lists.write_bytes(b"\r\n".join(b"00000000" + x[8:] if x.endswith(b" dot/NXCLOAD") else x for x in lines))

        def tmp_is_a_file(root):
            (root / "tmp").write_bytes(b"x")

        def cfg_too_big(root):
            (root / "NEXTZXOS" / "BROWSER.CFG").write_bytes(CFG * (self.symbols["CFG_MAX"] // len(CFG) + 1))

        cases = [
            ("not NextZXOS", None, {"os_ok": False}, "This needs NextZXOS"),
            ("no ROM", no_rom, {}, "enNextZX.rom is missing"),
            ("no browser.cfg", no_cfg, {}, "browser.cfg is missing, so"),
            ("INSTALL.NEX cut short", None, {"nex": self.nex[:-1000]}, "INSTALL.NEX is not whole"),
            ("INSTALL.NEX given no handle", None, {"nex": self.nex[:140] + bytes(2) + self.nex[142:]},
             "INSTALL.NEX is not whole"),
            ("RELEASE.TXT of another release", other_release, {}, "not from the same release"),
            ("no Z80,SNA line", lambda r: (r / "NEXTZXOS" / "BROWSER.CFG").write_bytes(b"NEX:.nexload |\r\n"), {},
             "no Z80,SNA line"),
            ("c:/tmp is a file", tmp_is_a_file, {}, "A file is in the way of the folder c:/tmp"),
            ("the card is full", None, {"free_blocks": 100}, "nearly full"),
            ("browser.cfg too big", cfg_too_big, {}, "too big for this to edit"),
        ]
        for name, prepare, kw, message in cases:
            with self.subTest(name):
                root = self.card(name.replace(" ", "_").replace("/", "_").replace(",", ""))
                if prepare:
                    prepare(root)
                before = ih.Card(root).tree()
                machine = self.install(root, **kw)
                self.assertIn("Stopped. Nothing was changed.", machine.text())
                self.assertIn(message, flat(machine))
                self.assertEqual(ih.Card(root).tree(), before)
                self.assertEqual(wrote(machine), [])

    def test_a_text_page_that_cannot_be_read(self):
        """What INSTALL.NEX says is in its tail (inst_say.asm), read into a page at the start. A file cut inside it, or
        its tag not there, or no handle: it says so in bank 0's own words (that INSTALL.NEX is not whole, stopped),
        draws no menu and nothing else, changes nothing, and the next key restarts the Next."""
        nex = self.nex
        at = self.symbols["tl_text_at"] + 512 + 2 * 16384
        tag = at + self.symbols["tl_text_len"] - 4
        self.assertEqual(nex[tag:tag + 4], b"NXT1")
        cases = {"cut in it": nex[:at + 1000], "cut before it": nex[:at], "no tag": nex[:tag] + b"NXT0" + nex[tag + 4:],
                 "no handle": nex[:140] + bytes(2) + nex[142:]}
        for name, data in cases.items():
            with self.subTest(name):
                root = self.card(name.replace(" ", "_"))
                before = ih.Card(root).tree()
                machine = self.install(root, nex=data)
                said = machine.text()
                self.assertIn("INSTALL.NEX is not whole: the files it carries are missing.", flat(machine))
                self.assertIn("Stopped. Nothing was changed.", said)
                self.assertNotIn("THIS CARD", said)
                self.assertTrue(flat(machine).rstrip().endswith("Press any key to restart the Next."), flat(machine))
                self.assertEqual(ih.Card(root).tree(), before)
                self.assertEqual(wrote(machine), [])

    def test_a_copy_left_by_a_cut_replace_is_named(self):
        root = self.card("a")
        os.rename(root / "NEXTZXOS" / "BROWSER.CFG", root / "NEXTZXOS" / "browser.cfg.nxc-old")
        machine = self.install(root)
        self.assertIn("browser.cfg.nxc-old. Rename it browser.cfg", flat(machine))

    def test_leftovers_of_a_cut_run_are_cleared(self):
        root = self.card("a")
        (root / "NEXTZXOS" / "browser.cfg.nxc-new").write_bytes(b"half")
        (root / "NEXTZXOS" / "browser.cfg.nxc-old").write_bytes(b"old")
        self.install(root, attrs={"NEXTZXOS/browser.cfg.nxc-old": ih.RO})
        self.assertEqual(sorted(p.name.lower() for p in (root / "NEXTZXOS").iterdir()),
                         ["browser.cfg", "browser.cfg.bak-pre-nxc", "enmenus-example.cfg", "enmenus.cfg", "nxchand.bas"])

    def test_browser_cfg_is_never_half_written(self):
        def fail_writing_new(function, name):
            if function == 0x9E and self.writing_new:
                return 9
            if function == 0x9A and name and name.endswith("nxc-new"):
                self.writing_new = True
            return None

        def lose_a_write(function, name):
            if function == 0x9E and self.writing_new:
                return "lost"
            if function == 0x9A and name and name.endswith("nxc-new"):
                self.writing_new = True
            return None

        def fail_second_rename(function, name):
            if function == 0xB0 and name.endswith("nxc-new"):
                return 6
            return None

        def fail_first_rename(function, name):
            if function == 0xB0 and name.endswith("browser.cfg"):
                return 6
            return None

        for fail in (fail_writing_new, lose_a_write, fail_second_rename, fail_first_rename):
            with self.subTest(fail.__name__):
                self.writing_new = False
                root = self.card(fail.__name__)
                machine = self.install(root, fail=fail)
                self.assertEqual(machine.result("NXC line"), "FAILED")
                self.assertIn("browser.cfg is never left half written", flat(machine))
                names = sorted(p.name for p in (root / "NEXTZXOS").iterdir())
                cfg = [n for n in names if n.lower() == "browser.cfg"]
                self.assertEqual(len(cfg), 1, names)
                self.assertEqual((root / "NEXTZXOS" / cfg[0]).read_bytes(), CFG)
                self.assertFalse([n for n in names if "nxc-" in n], names)

    def test_the_patches_beside_it(self):
        root = self.card("a")
        dizzy = "Dizzy 6 - Dizzy, Prince of the YolkFolk (1991)(Code Masters)(128K)"
        dizzy_nxc = dizzy + "[a][a][aka Dizzy VI - Prince of the Yolkfolk].nxc"     # its path is over 193 characters
        add_patch(root, dizzy, dizzy_nxc, b"dizzy")
        add_patch(root, "Same (1984)(X)", "Same.nxc", b"same patch")
        add_patch(root, "Same (1984)(X)", "Same.nfo", b"same nfo")
        add_patch(root, "Newer (1985)(Y)", "Newer.nxc", b"version 2")
        add_patch(root, "Newer (1985)(Y)", "Newer.nfo", b"nfo 2")
        add_patch(root, "New (1986)(Z)[128K]", "New [a2].nxc", b"new patch")
        (root / "NXC" / "Same (1984)(X)").mkdir(parents=True)
        (root / "NXC" / "Same (1984)(X)" / "Same.nxc").write_bytes(b"same patch")
        (root / "NXC" / "Same (1984)(X)" / "Same.nfo").write_bytes(b"same nfo")
        (root / "NXC" / "Newer (1985)(Y)").mkdir()
        (root / "NXC" / "Newer (1985)(Y)" / "NEWER.NXC").write_bytes(b"version 1")
        (root / "NXC" / "Newer (1985)(Y)" / "Newer.z80").write_bytes(b"the player's own game")
        machine = self.install(root, keys=("y", "enter"))
        self.assertEqual(machine.result("Same (1984)(X)"), "up to date")
        self.assertEqual(machine.result("Newer (1985)(Y)"), "updated")
        self.assertEqual(machine.result("New (1986)(Z)[128K]"), "copied")
        self.assertEqual(machine.result(dizzy[:20]), "copied")
        self.assertGreater(len("C:/NXC-IN~1/nxc/%s/%s" % (dizzy, dizzy_nxc)), ih.NAME_MAX)
        self.assertEqual((root / "NXC" / dizzy / dizzy_nxc).read_bytes(), b"dizzy")
        self.assertIn("Patch folders: 2 copied, 1 updated, 1 up to date.", flat(machine))
        nxc = root / "NXC"
        self.assertEqual((nxc / "Newer (1985)(Y)" / "NEWER.NXC").read_bytes(), b"version 2")
        self.assertEqual((nxc / "Newer (1985)(Y)" / "Newer.nfo").read_bytes(), b"nfo 2")
        self.assertEqual((nxc / "Newer (1985)(Y)" / "Newer.z80").read_bytes(), b"the player's own game")
        self.assertEqual((nxc / "New (1986)(Z)[128K]" / "New [a2].nxc").read_bytes(), b"new patch")
        named = lambda leaf: [c for c in machine.calls if c[1] == leaf]
        # the card's copy read once to check it against the list's CRC, the release's not at all
        self.assertEqual(named("Same.nxc"), [("0x9a", "Same.nxc")])
        self.assertEqual(named("New [a2].nxc"), [("0x9a", "New [a2].nxc"), ("0x9a+w", "New [a2].nxc")])
        self.assertEqual(machine.card.find("nxc/Same (1984)(X)/Same.nxc").read_bytes(), b"same patch")

    def test_the_patches_are_not_copied_on_n(self):
        root = self.card("a")
        add_patch(root, "Game (1984)(X)", "Game.nxc", b"patch")
        machine = self.install(root, keys=("n", "enter"))
        self.assertIn("The patches were not copied.", machine.text())
        self.assertEqual(sorted(p.name for p in (root / "nxc").iterdir()), ["INSTALLED.TXT", "README.txt"])

    def test_opened_from_the_top_of_the_card(self):
        root = self.card("a", release=False)
        src = {"dot/NXCLOAD": SDCARD / "dot" / "NEXCLASH", "nextzxos/NXCHAND.BAS": SDCARD / "nextzxos" / "NXCHAND.BAS",
               "dot/NXC": SDCARD / "dot" / "NXC"}                     # (the loader is built as sdcard/dot/NEXCLASH)
        for p, host in src.items():
            folder, name = p.split("/")
            shutil.copyfile(host, ih.Card(root).find(folder) / name)
        lines = [make_release.list_line(p, host.read_bytes()) for p, host in src.items()]
        (root / "RELEASE.TXT").write_bytes(b"NXC release 2026-11-29 0000000\r\n" + b"".join(lines))
        machine = self.install(root, cwd="C:/")
        self.assertEqual(machine.result("dot/NXCLOAD"), "up to date")
        self.assertNotIn("Patch folders here", machine.text())


if __name__ == "__main__":
    unittest.main()
