"""firmware/nxc.asm, the NXC Games launcher (c:/dot/NXC, `.nxc`), on the Z80 harness (tests/nxc_harness.py), against
tools/nxc_launcher.py's rules and tools/nxc.py's decoding: the list and its order, the ready rule, paging, the letter
jump, all mode and what a game not ready needs, NEW and UPDATED, the loader's date, the info page, the hand-off file
and %G, the pictures (an offset into the game file, and the patch's own SCR1 behind the keyed check, a set's too), the
texts cut to fit, only solid colours outside the picture, the scan's cache (c:/nxc/LAUNCH.DAT), the show (the reveal,
the cards, the counts, the glow, the ident, the TV's safe area, the clips against tools/show_pack.py), and BASIC's memory,
paging, NextREGs, palette and clip as they were after ENTER, BREAK, SPACE, an error and `.nxc info`. Needs sjasmplus
and the `z80` package.

What is on the screen is read back from Layer 2 cell by cell against the font (install_art.asm's), as a player sees it.
The screens are written as PNGs if NXC_SCREENS names a folder.
"""
from __future__ import annotations

import collections
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(HERE))
import nxc  # noqa: E402
import nxc_launcher as L  # noqa: E402
import nxc_harness as nh  # noqa: E402
import show_pack as SP  # noqa: E402
import launcher_art  # noqa: E402
from install_harness import Card  # noqa: E402

HAVE = shutil.which("sjasmplus") is not None and nh.z80 is not None
VEC = HERE / "vectors" / "launcher"
SET = HERE / "vectors"
LIME, IVORY, DIM, RED, DARK, BLACK = 0xBC, 0xFF, 0x70, 0xE8, 0x24, 0x00
GLOW_NEW, GLOW_UPD = L.G_NEW, L.G_UPD              # NEW's and UPDATED's own entries, which glow
SOLID = {BLACK, LIME, IVORY, DIM, RED, DARK, GLOW_NEW, GLOW_UPD}
COLOURS = {"lime": LIME, "ivory": IVORY, "dim": DIM, "red": RED}
PIC = (158, 60, 160, 120)                       # the picture: x, y, width, height
LIST_X, LIST_Y, ROW_H, ROWS = 10, 59, 10, 15
INFO_X, INFO_Y, INFO_RIGHT = 158, 184, 310
PUB_Y, VERSION_Y = INFO_Y + 18, INFO_Y + 27         # the publisher's line, the version's
KEYS1_Y, KEYS2_Y, DATE_RIGHT, INFO_KEYS_Y = 224, 233, 310, 229
G_READY, G_NEW, G_UPDATED = 1, 2, 4


ARROWS = "\u2191\u2193\u2190\u2192"                  # the pad's four (pad_art.asm): up, down, left, right


def font() -> dict[bytes, str]:
    """install_art.asm's font, launcher_art.asm's ellipsis and pad_art.asm's arrows, by each glyph's 8 column bytes;
    and a space before a pad button's cap, whose left edge is that cell's last column."""
    text = (ROOT / "firmware" / "install_art.asm").read_text()
    body = text.split("art_font:")[1].split("\n\n")[0]
    data = bytes(int(v, 16) for v in re.findall(r"\$([0-9a-f]{2})", body))
    out = {data[i * 8:i * 8 + 8]: chr(32 + i) for i in range(95)}
    art = (ROOT / "firmware" / "launcher_art.asm").read_text()
    ell = art.split("icon_ellipsis:")[1].split("\n\n")[0]
    out[bytes(int(v, 16) for v in re.findall(r"\$([0-9a-f]{2})", ell))] = L.ELLIPSIS
    pad = (ROOT / "firmware" / "pad_art.asm").read_text().split("icon_arrows:")[1]
    arrows = bytes(int(v, 16) for v in re.findall(r"\$([0-9a-f]{2})", pad))
    out.update({arrows[i * 8:i * 8 + 8]: ARROWS[i] for i in range(4)})
    out[bytes([0xFF] * 7 + [0])] = " "
    return out


FONT = font()
GLYPHS = {c: g for g, c in FONT.items()}


def art(name: str) -> tuple[int, int, bytes]:
    """An image of launcher_art.asm: (width, height, its bytes)."""
    text = (ROOT / "firmware" / "launcher_art.asm").read_text()
    head, body = text.split("\n%s:" % name)[1].split("\n", 1)
    w, h = (int(v) for v in re.findall(r"\d+", head)[:2])
    return w, h, bytes(int(v, 16) for v in re.findall(r"\$([0-9a-f]{2})", body.split("\n\n")[0]))


DIGITS = {d: art("img_d" + d) for d in "0123456789"}


def big_number(text: str) -> list[list[bool]]:
    """A number in the count's big digits: its columns, each of booleans down."""
    out = []
    for d in text:
        w, h, data = DIGITS[d]
        per = (h + 3) // 4
        out += [[bool(data[x * per + y // 4] >> (2 * (y % 4)) & 3) for y in range(h)] for x in range(w)]
    return out


def ident_art() -> tuple[list[list[int]], list[int], int]:
    """The ident's logo, drawn at its own size: its rows of colours (launcher_art.asm's runs, a column at a time:
    colour in bits 6 and 7, 1 lime, 2 ivory, length below), and GAMES's columns and row under it."""
    text = (ROOT / "firmware" / "launcher_art.asm").read_text()
    equ = lambda name: int(re.search(r"^%s\s+equ (\d+)" % name, text, re.M).group(1))
    block = lambda name: bytes(int(v, 16) for v in re.findall(r"\$([0-9a-f]{2})", text.split("\n%s:" % name)[1].split("\n\n")[0]))
    w, h = equ("IDENT_LOGO_W"), equ("IDENT_LOGO_H")
    cols, col = [], []
    for b in block("img_logo_ident"):
        col += [(BLACK, LIME, IVORY)[b >> 6]] * (b & 63)
        if len(col) == h:
            cols.append(col)
            col = []
    assert len(cols) == w and not col
    return [[cols[x][y] for x in range(w)] for y in range(h)], list(block("ident_games_x")), equ("IDENT_GAMES_Y")


def read(rows: list[bytes], x: int, y: int, n: int = 40) -> str:
    """The text at x, y as the font draws it: each cell's colour behind it is its last column's (no glyph has ink there)."""
    out = ""
    for k in range(n):
        cx = x + 8 * k
        if cx + 8 > 320:
            break
        bg = collections.Counter(rows[y + r][cx + 7] for r in range(8)).most_common(1)[0][0]
        glyph = bytes(sum(1 << r for r in range(8) if rows[y + r][cx + c] != bg) for c in range(8))
        out += FONT.get(glyph, "#")
    return out.rstrip()


def list_rows(rows: list[bytes]) -> list[str]:
    return [read(rows, LIST_X, LIST_Y + ROW_H * r, 17) for r in range(ROWS)]


def save_png(path: Path, rows: list[bytes]) -> None:
    from PIL import Image
    im = Image.new("RGB", (320, 256))
    im.putdata([L.rgb(i) for row in rows for i in row])
    im.resize((960, 768), Image.NEAREST).save(path)


def games_line(title, folder, accepts, name=None, publisher="Somebody, 1987", version="1.0", screen="", badges="",
               trainers="0") -> str:
    return "\t".join((title, folder, name or folder + ".nxc", publisher, version, screen, badges, trainers, accepts))


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if not HAVE:
            raise unittest.SkipTest("needs sjasmplus and the z80 package")
        cls.binary, cls.symbols = nh.assemble()

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(dir=os.environ.get("TMPDIR")))

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def card(self, lines, files=None, news=None, loader=True, magic=L.GAMES_MAGIC) -> Path:
        """A card: c:/dot/NXCLOAD, c:/tmp, c:/nxc/_games/GAMES.TXT of the lines given, and files {path: bytes}."""
        root = self.tmp / "card"
        (root / "dot").mkdir(parents=True)
        (root / "tmp").mkdir()
        (root / "nxc" / "_games").mkdir(parents=True)
        if loader:
            shutil.copy(ROOT / "sdcard" / "dot" / "NEXCLASH", root / "dot" / "NXCLOAD")
        if lines is not None:
            (root / "nxc" / "_games" / "GAMES.TXT").write_bytes("\r\n".join([magic] + list(lines) + [""]).encode("latin-1"))
        for path, data in (files or {}).items():
            p = root / path
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
        if news is not None:
            (root / "nxc" / "NEWS.TXT").write_bytes(news)
        return root

    def run_it(self, root: Path, steps, argument=None, clean=True, **kw) -> nh.Launcher:
        machine = nh.Launcher(self.binary, self.symbols, Card(root, drives=kw.pop("drives", None)), steps=steps, **kw).start(argument)
        if clean:
            self.assertEqual(machine.clean(), [])
        if os.environ.get("NXC_SCREENS"):
            for i, rows in enumerate(machine.shots):
                save_png(Path(os.environ["NXC_SCREENS"]) / ("%s-%02d.png" % (self.id().split(".")[-1], i)), rows)
        return machine

    def check_card(self, rows, game, says, files=()) -> None:
        """The card in the frame as tools/nxc_launcher.py's card has it: each text, in its colour, and the initial,
        the font's glyph four times its size, lime on black."""
        (ix, iy, ch), texts = L.card(game, says, files)
        for x, y, colour, text in texts:
            self.assertEqual(read(rows, PIC[0] + x, PIC[1] + y, len(text) + 1), text, (game["title"], says))
            if text:                                                    # (a publisher line may be empty)
                self.assertIn(COLOURS[colour], {rows[PIC[1] + y + r][PIC[0] + x + c] for r in range(8) for c in range(8)})
        last = max(y for _, y, _, _ in texts)
        if last + 9 + 8 <= PIC[3]:                                      # (a card with all its rows has none below)
            self.assertEqual(read(rows, PIC[0] + 6, PIC[1] + last + 9, 18), "")   # nothing more
        glyph = L.big_glyph(GLYPHS[ch])
        for y in range(32):
            got = [rows[PIC[1] + iy + y][PIC[0] + ix + x] for x in range(32)]
            self.assertEqual(got, [LIME if on else BLACK for on in glyph[y]], (ch, y))

    def flags(self, machine: nh.Launcher, count: int) -> list[int]:
        """Each game's flags in its table, whose page keeps them after the run."""
        return [machine.entry(i)[3] for i in range(count)]


class TestBuild(Base):
    def test_it_is_its_source(self) -> None:
        """sdcard/dot/NXC is what the one sjasmplus command makes of firmware/nxc.asm, byte for byte."""
        self.assertEqual((ROOT / "sdcard" / "dot" / "NXC").read_bytes(), self.binary)

    def test_its_layout(self) -> None:
        """The stub's 8K; part 1, the launcher, 32K for 0x8000-0xFFFF ending in its tag; then the parts of
        spec/UPDATE-PARTS.md, 8K each from offset 40,960, each ending in its own (part 2, the network, first; part 10,
        the launcher's own detail part, then part 11, what the launcher says, last)."""
        tags = [b"NXN", b"NXH1", b"NXV1", b"NXV2", b"NXK1", b"NXP1", b"NXP2", b"NXA1", b"NXD1", b"NXS1"]
        self.assertEqual(len(self.binary), 8192 + 32768 + 8192 * len(tags))
        self.assertEqual(self.binary[8192 + 32768 - 4:8192 + 32768], b"NXL1")
        for i, tag in enumerate(tags):
            end = 8192 + 32768 + 8192 * (i + 1)
            self.assertTrue(self.binary[end - 4:end].startswith(tag), (i + 2, self.binary[end - 4:end]))
        self.assertLessEqual(self.symbols["stub_end"], 0x3F00)


class TestReady(Base):
    def test_the_ready_rule(self) -> None:
        """A game is ready when its files are there by name and length, as the loader finds them; not otherwise."""
        tap_a, tap_b = b"A" * 300, b"B" * 200
        cases = [
            ("Alpha", "Alpha", "alpha.z80*100", {"alpha.z80": b"a" * 100}),                 # there
            ("Bravo", "Bravo", "bravo.z80*100", {}),                                       # missing
            ("Charlie", "Charlie", "charlie.z80*100", {"MYCOPY.Z80": b"c" * 100}),        # another name, its length
            ("Delta", "Delta", "delta.z80*100", {"delta.z80": b"d" * 99}),                 # its name, another length
            ("Echo", "Echo", "e1.tap*300;e2.tap*200", {"e1.tap": tap_a, "E2.TAP": tap_b}),  # a set, in any case
            ("Foxtrot", "Foxtrot", "f1.tap*300;f2.tap*200", {"f1.tap": tap_a}),            # a set, a tape missing
            ("Golf", "Golf", "g1.tap*300;g2.tap*200", {"g1.tap": tap_a, "g2.tap": b"x" * 201}),  # one of another length
            ("Hotel", "Hotel", "hotel.sna*49179", {"hotel.sna": bytes(49179)}),            # a .sna: not this loader's
            ("India", "India", "i.z80*50|i.tap*300;i2.tap*200", {"i.tap": tap_a, "i2.tap": tap_b}),   # its second target
            ("Juliet", "Juliet", "j.z80*50|jj.z80*60", {"other.z80": bytes(60)}),          # the second's length
        ]
        lines = [games_line(t, f, a) for t, f, a, _ in cases]
        files = {"nxc/%s/%s" % (f, n): d for _, f, _, fs in cases for n, d in fs.items()}
        files["nxc/Kilo/kilo.z80"] = b"k" * 10
        lines.append(games_line("Kilo", "_Kilo", "kilo.z80*10"))                           # a folder of _: never a game
        root = self.card(lines, files)
        machine = self.run_it(root, [("wait", 20), ("key", "space")])
        games = L.read_games((root / "nxc" / "_games" / "GAMES.TXT").read_bytes())
        want = [L.ready(g, [(p.name, p.stat().st_size) for p in (root / "nxc" / g["folder"]).glob("*")]
                        if (root / "nxc" / g["folder"]).is_dir() else []) for g in games if not g["folder"].startswith("_")]
        self.assertEqual(want, [True, False, True, False, True, False, False, False, True, True])
        self.assertEqual(machine.var("game_count", at=-1), len(cases))
        self.assertEqual([bool(f & G_READY) for f in self.flags(machine, len(cases))], want)
        self.assertEqual(machine.var("ready_count", at=-1), want.count(True))

    def test_no_game_file_is_read_at_the_start(self) -> None:
        """Only names and lengths: no game file is opened while the folders are looked at."""
        root = self.card([games_line("Alpha", "Alpha", "alpha.z80*100")], {"nxc/Alpha/alpha.z80": b"a" * 100})
        machine = self.run_it(root, [("key", "space")])
        opened = [n for f, n in machine.calls if f == "0x9a"]
        update = {"c:/nextzxos/NXCLIB.DRV", "c:/nextzxos/NXCLIB.OLD", "NXC.OLD", "c:/nxcupd/PLAN.TXT", "c:/nxcupd/PLAN.NEW", "c:/nxcupd/DONE.TXT",   # the update's look first,
                  "c:/nxcupd/STATE.TXT", "c:/nxcupd/STATE.OLD", "c:/nxc/INSTALLED.TXT",    # and its check behind the list;
                  "FAVS.TXT", "FAVS.NEW", "RECENT.TXT", "RECENT.NEW"}                       # favourites, recently played
        self.assertEqual(set(opened) - {"SHOW.IDX"} - update, {"NXCLOAD", "GAMES.TXT", "NEWS.TXT", "LAUNCH.DAT"})  # (the cache:
        self.assertNotIn("alpha.z80", opened)                     # read, written; the clips' index, once a panel is drawn)


class TestList(Base):
    def many(self, n=40, ready_every=1):
        lines, files = [], {}
        for i in range(n):
            title = "%s Game %02d" % ("ABCDEFGHIJKLMNOPQRSTUVWXYZ"[i % 26] * 2, i)
            folder = "F%02d" % i
            lines.append(games_line(title, folder, "g%02d.z80*%d" % (i, 100 + i)))
            if i % ready_every == 0:
                files["nxc/%s/g%02d.z80" % (folder, i)] = bytes(100 + i)
        lines.sort(key=lambda l: l.lower())
        return lines, files

    def test_order_count_and_paging(self) -> None:
        lines, files = self.many(40)
        root = self.card(lines, files)
        steps = [("wait", 10), ("key", "8"), ("key", "8"), ("key", "8"), ("key", "5"), ("key", "6"), ("key", "7"),
                 ("key", "caps+6"), ("key", "joy_down"), ("key", "joy_up"), ("wait", 5), ("key", "space")]
        m = self.run_it(root, steps)
        titles = [l.split("\t")[0] for l in lines]
        self.assertEqual(list_rows(m.shots[1]), [L.shorten(t, 17) for t in titles[:15]])
        self.assertEqual(read(m.shots[1], 216, 38, 12).strip(), "ready")
        # 8 a page down, three times (the last page ends with the last game), 5 a page up, then the moves
        tops = [m.var("top", at=i) for i in range(2, 12)]
        cursors = [m.var("cursor", at=i) for i in range(2, 12)]
        self.assertEqual(cursors, [15, 30, 39, 24, 25, 24, 25, 26, 25, 25])
        self.assertEqual(tops, [15, 25, 25, 10, 11, 11, 11, 12, 12, 12])
        self.assertEqual(list_rows(m.shots[3]), [L.shorten(t, 17) for t in titles[25:40]])

    def test_letter_jump(self) -> None:
        lines, files = self.many(40)
        root = self.card(lines, files)
        titles = [l.split("\t")[0] for l in lines]
        steps = [("wait", 10), ("key", "m"), ("key", "caps+c"), ("key", "z"), ("key", "caps+i"), ("key", "space")]
        m = self.run_it(root, steps)
        for shot, letter in ((2, "M"), (3, "C"), (4, "Z"), (5, "I")):
            at = m.var("cursor", at=shot)
            first = next(i for i, t in enumerate(titles) if t[0].upper() >= letter) if letter <= "Z" else None
            self.assertEqual(at, first, letter)
            self.assertEqual(m.var("top", at=shot), min(first, 40 - 15))

    def test_all_mode_and_needs(self) -> None:
        lines, files = self.many(12, ready_every=3)
        root = self.card(lines, files)
        games = L.read_games((root / "nxc" / "_games" / "GAMES.TXT").read_bytes())
        steps = [("wait", 10), ("key", "0"), ("key", "6"), ("wait", 5), ("key", "0"), ("key", "0"), ("key", "0"),
                 ("key", "space")]
        m = self.run_it(root, steps)
        self.assertEqual(m.var("view_n", at=1), 4)
        self.assertEqual(m.var("view_n", at=2), 12)
        self.assertEqual(m.var("cursor", at=2), 0)                         # the same game
        rows = m.shots[3]
        self.assertEqual(m.var("cursor", at=3), 1)
        missing = games[1]
        self.assertFalse(L.ready(missing, []))
        self.check_card(rows, missing, "needed")
        self.assertEqual(read(rows, INFO_X, INFO_Y, 20), L.title_lines(missing)[0])
        self.assertEqual({rows[y][9] for y in range(LIST_Y + ROW_H, LIST_Y + ROW_H + 8)}, {LIME})   # the bar on it
        self.assertEqual([m.var("all_mode", 1, at=i) for i in (5, 6, 7)], [2, 3, 0])   # favourites, recent, ready
        self.assertEqual([m.var("view_n", at=i) for i in (5, 6)], [0, 0])            # (none yet)
        self.assertEqual(m.var("view_n", at=7), 4)                         # 0 round again: only the ready
        self.assertEqual(m.var("cursor", at=7), 1)                         # the next ready one after it

    def test_needs_only_what_is_missing(self) -> None:
        """A game not ready lists only the files not found, as ready finds them, of the target with the fewest missing
        (the first of them on a tie)."""
        a, b, c = bytes(300), bytes(200), bytes(100)
        cases = [   # title, accepts, files there
            ("Alpha", "Alpha (Side A).tzx*300;Alpha (Side B).tzx*200", {"Alpha (Side A).tzx": a}),
            ("Bravo", "bravo.z80*50|b1.tap*300;b2.tap*200;b3.tap*100", {"b1.tap": a, "b2.tap": b}),
            ("Charlie", "c1.tap*300;c2.tap*200;c3.tap*100|c4.tap*300;c5.tap*200", {"C5.TAP": b}),
            ("Delta", "d1.tap*300;d2.tap*200", {"d1.tap": a, "d2.tap": bytes(199)}),
            ("Echo", "echo.sna*49179", {}),
            ("Foxtrot", "f1.tap*300;f2.tap*200|f3.tap*300;f4.tap*200", {"f2.tap": b, "f3.tap": a}),
        ]
        lines = [games_line(t, t, acc) for t, acc, _ in cases]
        files = {"nxc/%s/%s" % (t, n): d for t, _, fs in cases for n, d in fs.items()}
        root = self.card(lines, files)
        games = L.read_games((root / "nxc" / "_games" / "GAMES.TXT").read_bytes())
        steps = [("wait", 10), ("key", "0"), ("key", "5")] + [("key", "6")] * (len(cases) - 1) + [("key", "space")]
        m = self.run_it(root, steps)
        want_names = [["Alpha (Side B).tzx"], ["bravo.z80"], ["c4.tap"], ["d2.tap"], ["echo.sna"], ["f1.tap"]]
        for k, g in enumerate(games):
            there = [(p.name, p.stat().st_size) for p in (root / "nxc" / g["folder"]).glob("*")] \
                if (root / "nxc" / g["folder"]).is_dir() else []
            self.assertEqual([n for n, _ in L.missing(g, there)], want_names[k], g["title"])
            rows = m.shots[3 + k]
            self.assertEqual(m.var("cursor", at=3 + k), k)
            self.check_card(rows, g, "needed", there)

    def test_nothing_ready(self) -> None:
        root = self.card([games_line("Alpha", "Alpha", "alpha.z80*100")])
        m = self.run_it(root, [("wait", 10), ("key", "enter"), ("wait", 5), ("key", "space")])
        self.assertEqual(read(m.shots[1], LIST_X, LIST_Y, 17), "No game is ready.")
        self.assertEqual(m.handoff(), None)
        self.assertEqual(m.integer_vars, {6: 0})

    def test_news_marks(self) -> None:
        lines = [games_line("Alpha", "Alpha", "a.z80*10"), games_line("Bravo", "Bravo", "b.z80*10"),
                 games_line("Charlie", "Charlie", "c.z80*10")]
        files = {"nxc/%s/%s.z80" % (f, f[0].lower()): bytes(10) for f in ("Alpha", "Bravo", "Charlie")}
        news = b"N Bravo\r\nU Charlie\r\nU Bravo\r\nN Nobody\r\n"
        root = self.card(lines, files, news=news)
        m = self.run_it(root, [("wait", 10), ("key", "6"), ("key", "space")])
        self.assertEqual(L.news(news), {"Bravo": "N", "Charlie": "U", "Nobody": "N"})
        self.assertEqual(self.flags(m, 3), [G_READY, G_READY | G_NEW, G_READY | G_UPDATED])
        rows = m.shots[2]
        self.assertEqual(read(rows, INFO_RIGHT - 26 + 1, VERSION_Y, 3), "NEW")
        mark = bytes(sum(1 << r for r in range(8) if rows[LIST_Y + ROW_H + r][140 + c] == BLACK) for c in range(8))
        self.assertEqual(mark, launcher_art.icon_bytes(launcher_art.ICONS["icon_new"]))     # black on the bar
        self.assertEqual({rows[LIST_Y + 2 * ROW_H + 3][c] for c in range(141, 147)} & {GLOW_UPD}, {GLOW_UPD})  # U
        self.assertEqual({rows[VERSION_Y][INFO_RIGHT - 1]}, {GLOW_NEW})                     # NEW's box, glowing


class TestLongList(Base):
    """A list of thousands: read into pages as it needs them, the files each game accepts left on the card."""
    BIG = dict(total=224, pages=200)                    # a Next with 2 MB
    COUNTS = ("cat_games", "cat_patches", "cat_enhanced", "cat_cheats")

    def long_card(self, n, targets=lambda i: 1 + i % 3, news=True, cheats=0) -> tuple[Path, list, dict]:
        """n patches in the order of their titles, every ninth in its neighbour's folder, each accepting targets(i) files;
        every 50th game's file there."""
        lines, files = [], {}
        for i in range(n):
            folder = "Game %04d (1986)(Some House)" % (i - 1 if i % 9 == 1 else i)
            accepts = "|".join("%s[a%d].tap*%d" % (folder, k, 1000 + i + k) for k in range(targets(i)))
            lines.append("\t".join(("%s%s %04d" % ("ABCDEFGHIJKLMNOPQRSTUVWXYZ"[i * 26 // n], "uvwxyz"[i * 26 * 6 // n % 6], i),
                                    folder, "Patch %04d" % i, "Some House, 1986", "1.%d" % (i % 7), "nex",
                                    "E" if i % 4 == 0 else "", str(i % 5 + cheats), accepts)))
            if i % 50 == 0:
                files["nxc/%s/a file.tap" % folder] = bytes(1000 + i)
        names = ["Game %04d (1986)(Some House)" % i for i in range(0, n, 18)]
        root = self.card(lines, files, news="".join("%s %s\r\n" % ("NU"[k % 2], f) for k, f in enumerate(names)).encode()
                         if news else None)
        return root, L.read_games((root / "nxc" / "_games" / "GAMES.TXT").read_bytes()), dict(zip(names, "NU" * n))

    def run_long(self, root, steps, **kw) -> nh.Launcher:
        m = nh.Launcher(self.binary, self.symbols, Card(root), steps=steps, **kw).start(limit_seconds=600)
        self.assertEqual(m.clean(), [])
        return m

    def check_scroll(self, m, at, n) -> None:
        """The scroll bar: its thumb where the page is in a list of n."""
        size = max(8, 150 * 15 // n)
        first = 58 + (150 - size) * m.var("top", at=at) // (n - 15)
        lime = [y for y in range(58, 208) if m.shots[at][y][151] == LIME]
        self.assertEqual(lime, list(range(first, first + size)))

    def test_as_many_games_as_it_holds(self) -> None:
        """4,096: the counts tick up to theirs, never past or back (value x frame is more than 16 bits), five digits clear
        of the panel's frame, and the scroll bar is where the page is to the list's end."""
        root, games, _ = self.long_card(L.GAMES_MAX, targets=lambda i: 1, news=False, cheats=1)
        want = L.catalogue(games)
        self.assertEqual((len(games), want[1]), (4096, 4096))
        self.assertGreater(want[3], 10000)
        m = self.run_long(root, [("wait", 3)] * 34 + [("key", "0"), ("key", "z"), ("wait", 40), ("key", "space")], gap=0,
                          opts=2, **self.BIG)
        self.assertEqual((m.var("game_count"), m.var("games_lost")), (4096, 0))
        ticks = 0
        for i in range(34):
            k, v = m.var("intro_k", 1, at=i), m.var("intro_v", at=i)
            if m.var("intro_on", 1, at=i) and k < 4 and v != 0xFFFF:
                f = m.var("frames", at=i) - m.var("intro_tk", at=i)
                self.assertIn(v, [L.count_at(want[k], f - d) for d in range(3) if f >= d], (i, k, f))
                ticks += 1
        self.assertGreater(ticks, 15)
        held = next(i for i in range(34) if m.var("intro_k", 1, at=i) == 4)
        self.assertTrue(m.var("intro_on", 1, at=held))
        for k, end in ((1, 68), (3, 70)):
            cols = big_number(str(want[k]))
            y, x0 = PIC[1] + 8 + 28 * k, PIC[0] + end - len(cols)
            self.assertGreaterEqual(x0, PIC[0])
            self.assertTrue(all(m.shots[held][y + yy][x0 + x] == (LIME if on else BLACK)
                                for x, col in enumerate(cols) for yy, on in enumerate(col)), k)
        last = len(m.shots) - 1
        self.assertGreater(m.var("top", at=last), 3900)
        self.check_scroll(m, last, 4096)

    def test_1500_games(self) -> None:
        """Past 1,024, the table's first page and SHOW.IDX's and LAUNCH.DAT's first pieces: every game there, counted, its
        mark and its state right, the last reached by its letter; and the next open takes the list from the cache."""
        root, games, marks = self.long_card(1500)
        self.assertEqual(len(games), 1500)
        steps = [("wait", 5), ("key", "0"), ("key", "z"), ("wait", 40), ("key", "f"), ("wait", 5), ("key", "space")]
        m = self.run_long(root, steps, **self.BIG)
        self.assertEqual((m.var("game_count"), m.var("games_lost")), (1500, 0))
        self.assertEqual(tuple(m.var(k) for k in self.COUNTS), L.catalogue(games))
        want = [{"N": 2, "U": 4, None: 0}[marks.get(g["folder"])] | (i % 50 == 0) for i, g in enumerate(games)]
        first_z = next(i for i, g in enumerate(games) if g["title"][0] == "Z")
        self.assertEqual([f & 7 for f in self.flags(m, 1500)], want)
        self.assertEqual(self.flags(m, 1500)[first_z] & 16, 16)
        self.assertEqual(read(m.shots[1], 304 - 176, 38, 22), "ready, 1470 need files")
        self.assertEqual(m.var("view_n", at=1), 30)
        self.assertEqual(list_rows(m.shots[4])[0], L.list_title(games[first_z], marked=bool(want[first_z] & 6)))
        self.check_card(m.shots[4], games[first_z], "needed")
        for at in (3, 4):
            self.check_scroll(m, at, 1500)
        self.assertGreater(m.var("top", at=4), 1400)
        cache = (root / "nxc" / "LAUNCH.DAT").read_bytes()
        folders = [f for f in sorted(os.listdir(root / "nxc")) if (root / "nxc" / f).is_dir()]
        there = lambda g: [(f.name, f.stat().st_size) for f in (root / "nxc" / g["folder"]).glob("*")]
        self.assertEqual(cache, L.cache_bytes(L.games_key((root / "nxc" / "_games" / "GAMES.TXT").read_bytes()),
                                              L.folders_key(folders), [L.state_of(g, there(g)) for g in games],
                                              [g["line"] for g in games]))
        again = self.run_long(root, [("wait", 1), ("key", "space")], gap=1, **self.BIG)
        self.assertEqual([f & 7 for f in self.flags(again, 1500)], want)
        self.assertEqual(self.flags(again, 1500)[first_z] & 16, 16)                     # FAVS.TXT's
        self.assertEqual(again.var("cache_dirty", 1), 0)
        opened = [n for f, n in again.calls[:again.first_look] if f == "0xa3"]
        self.assertEqual(opened, ["nxc"])                                               # no game's folder before the list

    def test_more_than_the_pages_hold(self) -> None:
        """Lines so long that TEXT_PAGES pages do not hold them all: as many games as the reference reads, the others in
        the footer's count."""
        root, _, _ = self.long_card(1, news=False)
        text = "NXC games 1\r\n" + "".join(
            "%s\tF%d\tP\tH, 1986\t1\tnex\t\t0\ta.tap*1\r\n" % (("%04d " % i).ljust(900 + i % 90, "w"), i % 7)
            for i in range(900))
        (root / "nxc" / "_games" / "GAMES.TXT").write_text(text, newline="")
        n = len(L.read_games(text.encode()))
        self.assertTrue(8 * L.TEXT_PAGES <= n < 900, n)
        m = self.run_long(root, [("wait", 5), ("key", "space")], **self.BIG)
        self.assertEqual((m.var("game_count"), m.var("games_lost")), (n, 900 - n))

    def test_a_long_line(self) -> None:
        """A game accepting more files than a line of LINE_MAX holds is there, and found by its last file; one with more
        than there is room for keeps the targets that are whole."""
        root, games, _ = self.long_card(5, targets=lambda i: {1: 28, 3: 90}.get(i, 1), news=False)
        data = (root / "nxc" / "_games" / "GAMES.TXT").read_bytes()
        self.assertGreater(len(data.split(b"\r\n")[2]), L.LINE_MAX)
        self.assertGreater(len(data.split(b"\r\n")[4]), L.LINE_SIZE)
        self.assertEqual([len(g["targets"]) for g in games][:3], [1, 28, 1])
        self.assertLess(len(games[3]["targets"]), 90)
        (root / "nxc" / games[1]["folder"] / "x.tap").write_bytes(bytes(1001 + 27))
        d = root / "nxc" / games[3]["folder"]
        d.mkdir(parents=True)
        (d / "y.tap").write_bytes(bytes(1003 + 31))
        m = self.run_long(root, [("wait", 5), ("key", "space")])
        self.assertEqual([f & 1 for f in self.flags(m, 5)], [1, 1, 0, 1, 0])

    def test_more_than_the_memory_holds(self) -> None:
        """With no more memory the games there was room for are shown, and the footer says how many there was not; the list
        leaves pages for the launcher's own parts, and, once it has twelve, for the update."""
        root, games, _ = self.long_card(3000, news=False)
        for pages, least in ((56, 1500), (30, 800), (22, 90)):
            with self.subTest(pages=pages):
                m = self.run_long(root, [("wait", 5), ("key", "space")], pages=pages)
                count, lost = m.var("game_count"), m.var("games_lost")
                self.assertGreaterEqual(count, least)
                self.assertGreater(lost, 0)
                self.assertEqual(count + lost, 3000)
                self.assertEqual(read(m.shots[-1], 8, KEYS2_Y, 34), "%d games do not fit in memory" % lost)
                (root / "nxc" / "LAUNCH.DAT").unlink()
        m = self.run_long(root, [("wait", 5), ("key", "space")])        # kept with room for all of them: used, and left
        self.assertEqual((m.var("game_count"), m.var("games_lost")), (3000, 0))    # as it is, with less
        kept = (root / "nxc" / "LAUNCH.DAT").read_bytes()
        m = self.run_long(root, [("wait", 5), ("key", "space")], pages=22)
        self.assertGreater(m.var("games_lost"), 0)
        self.assertEqual((root / "nxc" / "LAUNCH.DAT").read_bytes(), kept)


class TestTexts(Base):
    def test_the_release_cut_to_fit(self) -> None:
        """Every title of the release's index in the list, in all mode, page after page, and each first game of a
        page's card (what it needs) and its lines under the frame, as tools/nxc_launcher.py cuts them; no game files,
        so none is ready."""
        rel = self.tmp / "rel"
        subprocess.run([sys.executable, str(ROOT / "tools" / "make_release.py"), str(rel), "--no-zip", "--no-history"],
                       check=True, capture_output=True)
        index = (rel / "nxc-install" / "nxc" / "_games" / "GAMES.TXT").read_bytes()
        root = self.card(None)
        (root / "nxc" / "_games" / "GAMES.TXT").write_bytes(index)
        games = L.read_games(index)
        pages = (len(games) + 14) // 15
        steps = [("wait", 5), ("key", "0")] + [("key", "8")] * (pages - 1) + [("key", "space")]
        m = self.run_it(root, steps, gap=12)
        for p in range(pages):
            rows = m.shots[2 + p]
            top = m.var("top", at=2 + p)
            want = [L.list_title(g) for g in games[top:top + 15]]
            self.assertEqual(list_rows(rows)[:len(want)], want, "page %d" % p)
            g = games[m.var("cursor", at=2 + p)]
            self.check_card(rows, g, "needed")
            self.assertEqual(read(rows, INFO_X, INFO_Y, 20), L.title_lines(g)[0])
            self.assertEqual(read(rows, INFO_X, PUB_Y, 20), L.publisher_line(g))

    def test_the_panel(self) -> None:
        """Title in two lines, publisher and year, version, badges and trainers, as cut to fit."""
        title = "The Quite Remarkably Long Title of a Game (128K)"
        line = games_line(title, "Long", "long.z80*10", publisher="Mastertronic Added Dimension, 1986",
                          version="12345678", badges="EBL", trainers="13")
        root = self.card([line], {"nxc/Long/long.z80": bytes(10)}, news=b"U Long\r\n")
        m = self.run_it(root, [("wait", 10), ("key", "space")])
        rows = m.shots[1]
        g = L.read_games((root / "nxc" / "_games" / "GAMES.TXT").read_bytes())[0]
        lines = L.title_lines(g)
        self.assertEqual(lines, ["The Quite", "Remarkably Long" + L.ELLIPSIS])
        self.assertEqual([read(rows, INFO_X, INFO_Y + 9 * k, 20) for k in range(2)], lines)
        self.assertEqual(read(rows, INFO_X, PUB_Y, 20), "Mastertronic, 1986")
        self.assertEqual(read(rows, INFO_X, VERSION_Y, 9), "v12345678")
        self.assertEqual(read(rows, INFO_RIGHT - 26 + 1, VERSION_Y, 3), "UPD")
        self.assertEqual(read(rows, LIST_X, LIST_Y, 16), L.list_title(g, True))


class TestEnd(Base):
    def one(self):
        line = games_line("Alpha Game", "Alpha (1987)(Somebody)", "Alpha (1987)(Somebody).z80*100",
                          name="Alpha (1987)(Somebody).nxc")
        return self.card([line], {"nxc/Alpha (1987)(Somebody)/Alpha (1987)(Somebody).z80": bytes(100)}), line

    def test_enter_writes_the_hand_off(self) -> None:
        root, line = self.one()
        m = self.run_it(root, [("wait", 10), ("key", "enter")])
        g = L.read_games(("\r\n".join([L.GAMES_MAGIC, line]) + "\r\n").encode())[0]
        self.assertEqual(m.handoff(), L.handoff_for(g))
        self.assertEqual(m.handoff(), L.nxcgame_bas("c:/nxc/Alpha (1987)(Somebody)", '"Alpha (1987)(Somebody).nxc"'))
        self.assertEqual(m.integer_vars, {6: 1})
        self.assertIsNone(m.error)

    def test_second_card_handoff_and_missing_library(self):
        root, _ = self.one()
        library = self.tmp / "second"
        library.mkdir()
        (root / "nxc").rename(library / "nxc")
        (root / "nextzxos").mkdir()
        (root / "nextzxos/NXCLIB.DRV").write_bytes(b"E12345678")
        (library / "NXCLIB.ID").write_bytes(b"12345678")
        wrong = self.tmp / "wrong"
        (wrong / "nxc").mkdir(parents=True)
        (wrong / "NXCLIB.ID").write_bytes(b"87654321")
        stage = root / "nxcupd"
        stage.mkdir(exist_ok=True)
        pending = stage / "PLAN.NEW"
        pending.write_bytes(b"pending")
        for command in ("update", "info"):
            m = self.run_it(root, [], drives={"E": wrong}, argument=command)
            self.assertIn("Insert library card", m.error)
            self.assertEqual(pending.read_bytes(), b"pending")
        pending.unlink()
        missing = self.run_it(root, [])
        self.assertIn("Insert library card", missing.error)
        self.assertIsNone(missing.handoff())
        machine = self.run_it(root, [("wait", 10), ("key", "enter")], drives={"E": library})
        self.assertIsNone(machine.error)
        self.assertEqual(machine.handoff(), L.nxcgame_bas("e:/nxc/Alpha (1987)(Somebody)", '"Alpha (1987)(Somebody).nxc"'))
        self.assertTrue((library / "nxc/LAUNCH.DAT").is_file())
        self.assertFalse((root / "nxc").exists())

    def test_break_and_space_go_back(self) -> None:
        for key in ("caps+space", "space"):
            with self.subTest(key):
                root, _ = self.one()
                m = self.run_it(root, [("wait", 10), ("key", key)])
                self.assertIsNone(m.handoff())
                self.assertEqual(m.integer_vars, {6: 0})
                self.assertIsNone(m.error)
                shutil.rmtree(self.tmp / "card")

    def test_a_key_held_at_the_start_is_not_taken(self) -> None:
        """ENTER, still down from choosing the menu's item, does not play the first game."""
        root, _ = self.one()
        m = self.run_it(root, [("hold", "enter", 200), ("wait", 10), ("key", "space")], gap=1)
        self.assertIsNone(m.handoff())

    def test_no_games_list(self) -> None:
        root = self.card(None)
        m = self.run_it(root, [])
        self.assertEqual(m.error, "No c:/nxc/_games/GAMES.TXT")
        self.assertEqual(m.integer_vars, {6: 0})

    def test_not_a_games_list_of_this_version(self) -> None:
        root = self.card([], magic="NXC games 2")
        m = self.run_it(root, [])
        self.assertEqual(m.error, "No c:/nxc/_games/GAMES.TXT")

    def test_too_little_memory(self) -> None:
        root, _ = self.one()
        for pages in (3, 12):
            with self.subTest(pages=pages):
                m = self.run_it(root, [], pages=pages)
                self.assertEqual(m.error, "Not enough free RAM")
                self.assertEqual(len(m.free_pages), pages)

    def test_a_1mb_next_with_pages_taken(self) -> None:
        """IDE_BANK gives pages 24 to 95; with some of them someone else's, Layer 2 goes where ten in a row are free."""
        root, _ = self.one()
        m = self.run_it(root, [("wait", 10), ("key", "space")], reserved=(80, 85, 70))
        self.assertEqual(m.var("l2_page", 1, at=-1) % 2, 0)
        self.assertLess(m.var("l2_page", 1, at=-1) + 9, 70)

    def test_not_yet_and_usage(self) -> None:
        root, _ = self.one()
        for arg, said in (("nonsense", None), ("info more", None)):
            with self.subTest(arg):
                m = self.run_it(root, [], argument=arg)
                self.assertIsNone(m.error)
                self.assertEqual(m.integer_vars, {})
                if said:
                    self.assertEqual(m.printed, said)
                else:
                    self.assertTrue(m.printed.startswith(".nxc         the games\n"))


class TestInfo(Base):
    WANT = [(16, LIME, ".nxc"), (32, IVORY, "loader, installer, launcher:"), (48, IVORY, "Jon Attree"),
            (32, IVORY, "each patch: its author, shown on"), (48, IVORY, "its own menu"),
            (16, LIME, "NexClash toolkit"), (32, IVORY, "Dean Woodyatt (Bleugh.biz),"), (48, IVORY, "with Jon Attree"),
            (32, IVORY, "bleughb/nexclash, GPL-3.0-or-later"), (16, IVORY, "Font: Press Start 2P"),
            (32, IVORY, "Copyright 2012 The Press Start 2P"), (32, IVORY, "Project Authors (cody@zone38.net),"),
            (32, IVORY, "SIL Open Font License 1.1"), (16, LIME, "Fogjaw Games")]

    def check_page(self, rows) -> None:
        y = 62
        for i, (x, colour, text) in enumerate(self.WANT):
            if i and x == 16:
                y += 5
            self.assertEqual(read(rows, x, y, (320 - x) // 8), text)
            self.assertIn(colour, {rows[y + r][x + c] for r in range(8) for c in range(8)})
            y += 10
        self.assertEqual(read(rows, 24, KEYS2_Y, 34), "Press any key or button to go back")

    def test_c_in_the_launcher(self) -> None:
        """C: the credits (the I page until 26.12.06; I is now the detail card), any key back to the list."""
        root = TestEnd.one(self)[0]
        m = self.run_it(root, [("wait", 10), ("key", "c"), ("wait", 10), ("key", "x"), ("wait", 10), ("key", "space")])
        self.check_page(m.shots[2])
        self.assertEqual(read(m.shots[4], 8, KEYS1_Y, 37), "ENTER play 0 all F fav BREAK menu")
        self.assertEqual(m.integer_vars, {6: 0})

    def test_dot_nxc_info(self) -> None:
        root = TestEnd.one(self)[0]
        m = self.run_it(root, [("wait", 10), ("key", "q")], argument="info")
        self.check_page(m.shots[1])
        self.assertEqual(m.integer_vars, {6: 0})
        self.assertNotIn(("0x9a", "GAMES.TXT"), m.calls)


class TestPad(Base):
    """A Kempston joystick, or a Mega Drive pad in Kempston mode: up and down move, left and right page, fire plays, as
    ENTER does (as it is let go: tests/test_launcher_pad.py has the rest, the actions box among it); a Mega Drive pad's
    A opens the detail card, its C goes back, its START opens the actions box; any button goes back from the credits.
    Each button is taken by itself, so one held all along (stuck, or held from before) neither acts nor stops the
    rest, and a port that reads as no joystick (all bits set) is none."""
    WANT = TestInfo.WANT

    def test_moves_and_pages(self) -> None:
        lines, files = TestList.many(self, 40)
        root = self.card(lines, files)
        steps = [("wait", 10), ("key", "joy_right"), ("key", "joy_right"), ("key", "joy_right"), ("key", "joy_left"),
                 ("key", "joy_down"), ("key", "joy_up"), ("key", "joy_down"), ("wait", 5), ("key", "space")]
        m = self.run_it(root, steps)
        self.assertEqual([m.var("cursor", at=i) for i in range(2, 9)], [15, 30, 39, 24, 25, 24, 25])
        self.assertEqual([m.var("top", at=i) for i in range(2, 9)], [15, 25, 25, 10, 11, 11, 11])

    def test_fire_plays(self) -> None:
        root, line = TestEnd.one(self)
        m = self.run_it(root, [("wait", 10), ("key", "joy_fire")])
        g = L.read_games(("\r\n".join([L.GAMES_MAGIC, line]) + "\r\n").encode())[0]
        self.assertEqual(m.handoff(), L.handoff_for(g))
        self.assertEqual(m.integer_vars, {6: 1})

    def test_fire_held_at_the_start_is_not_taken(self) -> None:
        root, _ = TestEnd.one(self)
        m = self.run_it(root, [("hold", "joy_fire", 200), ("wait", 10), ("key", "space")], gap=1)
        self.assertIsNone(m.handoff())
        self.assertEqual(m.integer_vars, {6: 0})

    def test_a_pads_other_buttons(self) -> None:
        """A Mega Drive pad's A opens the detail card (and there, the credits), its START the actions box, its C
        closes the box and goes back to the menu from the list: what I, C and BREAK do."""
        root, _ = TestEnd.one(self)
        m = self.run_it(root, [("wait", 10), ("key", "joy_a"), ("wait", 10), ("key", "joy_a"), ("wait", 10),
                               ("key", "joy_c"), ("wait", 10), ("key", "joy_start"), ("wait", 10), ("key", "joy_c"),
                               ("wait", 10), ("key", "joy_c")])
        self.assertEqual(read(m.shots[2], 16, 62, 10), "Alpha Game")               # the card
        TestInfo.check_page(self, m.shots[4])                                      # its credits
        self.assertEqual(read(m.shots[6], 8, KEYS1_Y, 37), "FIRE play  hold FIRE or START actions")
        self.assertEqual(read(m.shots[8], PIC[0] + 8, PIC[1] + 9, 9), "Info card")  # the actions box
        self.assertEqual(read(m.shots[10], 8, KEYS1_Y, 37), "FIRE play  hold FIRE or START actions")
        self.assertEqual(m.integer_vars, {6: 0})

    def test_fire_goes_back_from_the_info_page_and_does_not_play(self) -> None:
        root, _ = TestEnd.one(self)
        m = self.run_it(root, [("wait", 10), ("key", "i"), ("wait", 10), ("key", "joy_fire", 20), ("wait", 30),
                               ("key", "space")])
        self.assertEqual(read(m.shots[2], 16, 62, 10), "Alpha Game")               # the detail card
        self.assertEqual(read(m.shots[4], 8, KEYS1_Y, 37), "FIRE play  hold FIRE or START actions")
        self.assertIsNone(m.handoff())
        self.assertEqual(m.integer_vars, {6: 0})

    def test_fire_ends_the_ident_and_is_not_taken(self) -> None:
        lines = [games_line("Alpha", "Alpha", "a.z80*10"), games_line("Bravo", "Bravo", "b.z80*10")]
        root = self.card(lines, {"nxc/Alpha/a.z80": bytes(10), "nxc/Bravo/b.z80": bytes(10)})
        m = self.run_it(root, [("wait", 20), ("key", "joy_fire"), ("wait", 10), ("wait", 5), ("key", "space")],
                        opts=1, gap=2)
        self.assertEqual(m.var("ident_on", 1, at=1), 1)
        self.assertEqual(m.var("ident_on", 1, at=2), 0)
        self.assertLess(m.var("frames", at=3) - m.var("ident_t0", at=3), L.IDENT_FRAMES // 2)
        self.assertEqual(read(m.shots[3], 304 - 80, 38, 10).strip(), "ready")
        self.assertIsNone(m.handoff())

    def test_a_button_held_all_along(self) -> None:
        """START down from before the command to its end: it never opens the actions box, the picture is still made
        while it is down, and the other buttons (A, the detail card), then the play and its wait for the keys to be
        let go, all work."""
        game = (VEC / "launcher_game.z80").read_bytes()
        root = TestPicture.one(self, "launcher_off.nxc", [("MY GAME.Z80", game)], "1000")
        gt = root / "nxc" / "_games" / "GAMES.TXT"
        gt.write_bytes(gt.read_bytes() + (games_line("Zulu", "Zulu", "z.z80*10") + "\r\n").encode())
        (root / "nxc" / "Zulu").mkdir()
        (root / "nxc" / "Zulu" / "z.z80").write_bytes(bytes(10))
        steps = [("wait", 120), ("key", "joy_down"), ("wait", 10), ("key", "joy_up"), ("wait", 120), ("key", "joy_a"),
                 ("wait", 10), ("key", "joy_fire"), ("wait", 10), ("key", "joy_fire")]
        m = self.run_it(root, steps, pad=0x80)
        want = L.picture(game[1000:1000 + 6912])
        self.assertEqual(m.var("cursor", at=1), 0)
        self.assertEqual(TestPicture.picture_of(self, m, 1), want)
        self.assertEqual(m.var("cursor", at=2), 1)
        self.assertEqual(m.var("cursor", at=4), 0)
        self.assertEqual(TestPicture.picture_of(self, m, 5), want)           # (START alone again: no press)
        self.assertEqual(read(m.shots[6], 16, 62, 6), "Vector")                    # the detail card
        self.assertEqual(m.var("all_mode", 1, at=8), 0)
        self.assertEqual(m.var("box_on", 1, at=8), 0)
        self.assertEqual(read(m.shots[8], 8, KEYS1_Y, 37), "FIRE play  hold FIRE or START actions")
        g = L.read_games(gt.read_bytes())[0]
        self.assertEqual(m.handoff(), L.handoff_for(g))
        self.assertEqual(m.integer_vars, {6: 1})

    def test_a_port_that_reads_as_no_joystick(self) -> None:
        """All bits set, as a port with nothing behind it may read: no buttons, so nothing happens by itself, and the
        keys work. Opposite directions together are no joystick either."""
        lines, files = TestList.many(self, 40)
        for pad in (0xFF, 0x03, 0x0C):
            with self.subTest(pad=pad):
                shutil.rmtree(self.tmp / "card", ignore_errors=True)
                root = self.card(lines, files)
                m = self.run_it(root, [("wait", 60), ("key", "6"), ("key", "8"), ("wait", 5), ("key", "space")],
                                pad=pad)
                self.assertEqual([m.var("cursor", at=i) for i in (1, 2, 3)], [0, 1, 16])
                self.assertIsNone(m.handoff())
                self.assertEqual(m.integer_vars, {6: 0})


class TestScreen(Base):
    def test_the_footer_and_the_loader_date(self) -> None:
        root = TestEnd.one(self)[0]
        m = self.run_it(root, [("wait", 10), ("key", "space")])
        rows = m.shots[1]
        date = L.loader_date((ROOT / "sdcard" / "dot" / "NEXCLASH").read_bytes())
        self.assertRegex(date, r"^\d\d\.\d\d\.\d\d$")              # (the loader's own: 26.12.03 now)
        self.assertEqual(read(rows, 8, KEYS1_Y, 37), "ENTER play 0 all F fav BREAK menu")
        self.assertEqual(read(rows, 8, KEYS2_Y, 37), "A-Z jump 6 7 move 5 8 page I info")
        credits = [("wait", 10), ("key", "c"), ("wait", 10), ("key", "x"), ("wait", 10), ("key", "space")]
        m = self.run_it(root, credits)                                     # the date: on the credits page
        self.assertEqual(read(m.shots[2], 8, KEYS1_Y, 16), "loader " + date)
        shutil.rmtree(self.tmp / "card")
        root = self.card([games_line("A", "A", "a.z80*1")], loader=False)
        m = self.run_it(root, credits)
        self.assertNotIn("loader", read(m.shots[2], 8, KEYS1_Y, 37))

    def test_black_round_the_screen_and_nothing_transparent(self) -> None:
        """What a TV shows round the Next's 320x256 is NextREG $4A where every layer is transparent: black, as
        INSTALL.NEX has it (the launcher had $E3, a magenta border). The transparent colour, $14, is one whose palette
        entry is black and which no picture or art is drawn in, so no pixel is transparent and a picture's bright
        magenta ($E3) shows as itself."""
        root = TestEnd.one(self)[0]
        m = self.run_it(root, [("wait", 10), ("key", "space")])
        regs, palette = m.regs_at[1]
        self.assertEqual(regs[0x4A], 0)
        clear = regs[0x14]
        self.assertEqual(clear, self.symbols["L_CLEAR"])
        self.assertEqual(palette[clear], (0, 0))
        self.assertNotIn(clear, {p for row in m.shots[1] for p in row})               # nothing drawn in it
        self.assertNotIn(clear, set(L.picture_colours()))                             # nor ever in a picture
        self.assertEqual(palette[0xE3][0], 0xE3)                                      # bright magenta its own
        self.assertEqual([i for i, e in enumerate(palette) if e[0] == clear and i != clear], [])

    def test_black_round_the_screen_and_nothing_transparent(self) -> None:
        """What a TV shows round the Next's 320x256 is NextREG $4A where every layer is transparent: black, as
        INSTALL.NEX has it (the launcher had $E3, a magenta border). The transparent colour, $14, is one whose palette
        entry is black and which no picture or art is drawn in, so no pixel is transparent and a picture's bright
        magenta ($E3) shows as itself."""
        root = TestEnd.one(self)[0]
        m = self.run_it(root, [("wait", 10), ("key", "space")])
        regs, palette = m.regs_at[1]
        self.assertEqual(regs[0x4A], 0)
        clear = regs[0x14]
        self.assertEqual(clear, self.symbols["L_CLEAR"])
        self.assertEqual(palette[clear], (0, 0))
        self.assertNotIn(clear, {p for row in m.shots[1] for p in row})               # nothing drawn in it
        self.assertNotIn(clear, set(L.picture_colours()))                             # nor ever in a picture
        self.assertEqual(palette[0xE3][0], 0xE3)                                      # bright magenta its own
        self.assertEqual([i for i, e in enumerate(palette) if e[0] == clear and i != clear], [])

    def test_every_glyph_is_one_colour(self) -> None:
        """Outside the picture only the solid colours, on the list, all mode with a game not ready, and the info page."""
        lines = [games_line("Alpha", "Alpha", "a.z80*10"), games_line("Bravo", "Bravo", "b.z80*10")]
        root = self.card(lines, {"nxc/Alpha/a.z80": bytes(10)}, news=b"N Alpha\r\n")
        m = self.run_it(root, [("wait", 30), ("key", "0"), ("key", "6"), ("wait", 5), ("key", "i"), ("wait", 5),
                               ("key", "x"), ("key", "space")])
        for shot in (1, 4, 5):
            rows = m.shots[shot]
            used = {v for y, row in enumerate(rows) for x, v in enumerate(row)
                    if not (PIC[0] <= x < PIC[0] + PIC[2] and PIC[1] <= y < PIC[1] + PIC[3])}
            self.assertEqual(used - SOLID, set(), shot)


class TestPicture(Base):
    def picture_of(self, m, at=-1) -> list[bytes]:
        rows = m.shots[at]
        return [bytes(rows[PIC[1] + y][PIC[0]:PIC[0] + PIC[2]]) for y in range(PIC[3])]

    def screen_page(self, m, at=-1) -> bytes:
        return m.pages_at[at][m.var("pic_page", 1, at=at)][:6912]

    def scr1(self, patch: bytes, game) -> bytes:
        """The patch's SCR1 piece 0 as tools/nxc.py decodes it, its trailing zeros added."""
        opened = nxc.check_key(patch, game)
        st, bl = opened[0], opened[1]
        piece = next(d for t, d in bl if t == b"SCR1")
        n = int.from_bytes(piece[1:3], "little")
        return nxc.unzx0(st.block(b"SCR1", 0)(piece[3:]), n).ljust(6912, b"\0")

    def vector_game(self, root):
        return L.read_games((root / "nxc" / "_games" / "GAMES.TXT").read_bytes())[0]

    def one(self, patch_name, files, screen):
        line = games_line("Vector", "Vec", ";".join("%s*%d" % (n, len(d)) for n, d in files), name="v.nxc",
                          screen=screen)
        all_files = {"nxc/Vec/v.nxc": (VEC / patch_name).read_bytes()}
        all_files.update({"nxc/Vec/" + n: d for n, d in files})
        return self.card([line], all_files)

    def test_nex_one_file(self) -> None:
        game = (VEC / "launcher_game.z80").read_bytes()
        root = self.one("launcher_nex.nxc", [("launcher_game.z80", game)], "nex")
        m = self.run_it(root, [("wait", 140), ("key", "space")])
        want = self.scr1((VEC / "launcher_nex.nxc").read_bytes(), game)
        self.assertEqual(self.screen_page(m), want)
        self.assertEqual(self.picture_of(m), L.picture(want))

    def test_nex_a_set(self) -> None:
        a, b = (SET / "tapeset_a.tap").read_bytes(), (SET / "tapeset_b.tzx").read_bytes()
        root = self.one("launcher_set.nxc", [("tapeset_a.tap", a), ("tapeset_b.tzx", b)], "nex")
        m = self.run_it(root, [("wait", 140), ("key", "space")])
        want = self.scr1((VEC / "launcher_set.nxc").read_bytes(), nxc.FileSet([a, b], [nxc.KIND_TAP, nxc.KIND_TZX]))
        self.assertEqual(self.picture_of(m), L.picture(want))

    def test_an_offset_into_the_game_file(self) -> None:
        game = (VEC / "launcher_game.z80").read_bytes()
        root = self.one("launcher_off.nxc", [("MY GAME.Z80", game)], "1000")      # found by its length
        m = self.run_it(root, [("wait", 120), ("key", "space")])
        self.assertEqual(self.picture_of(m), L.picture(game[1000:1000 + 6912]))

    def test_a_wrong_file_gives_no_picture(self) -> None:
        """A file of the listed length that does not open the patch: the placeholder, nothing decoded."""
        game = bytearray((VEC / "launcher_game.z80").read_bytes())
        game[5000] ^= 1
        root = self.one("launcher_nex.nxc", [("launcher_game.z80", bytes(game))], "nex")
        m = self.run_it(root, [("wait", 60), ("key", "space")])
        self.check_card(m.shots[-1], self.vector_game(root), "ready")

    def test_a_damaged_patch_gives_no_picture(self) -> None:
        game = (VEC / "launcher_game.z80").read_bytes()
        root = self.one("launcher_nex.nxc", [("launcher_game.z80", game)], "nex")
        p = root / "nxc" / "Vec" / "v.nxc"
        d = bytearray(p.read_bytes())
        d[-10] ^= 0x40                                       # in SCR1's stream: the check fails before it is decoded
        p.write_bytes(bytes(d))
        m = self.run_it(root, [("wait", 60), ("key", "space")])
        self.check_card(m.shots[-1], self.vector_game(root), "ready")

    def test_a_key_abandons_the_work(self) -> None:
        """Moving away while the picture is made, and back: the work starts again, and the picture is right."""
        game = (VEC / "launcher_game.z80").read_bytes()
        line2 = games_line("Zulu", "Zulu", "z.z80*10")
        root = self.one("launcher_nex.nxc", [("launcher_game.z80", game)], "nex")
        gt = root / "nxc" / "_games" / "GAMES.TXT"
        gt.write_bytes(gt.read_bytes() + (line2 + "\r\n").encode())
        (root / "nxc" / "Zulu").mkdir()
        (root / "nxc" / "Zulu" / "z.z80").write_bytes(bytes(10))
        m = self.run_it(root, [("wait", 16), ("key", "6", 1), ("key", "7", 1), ("wait", 60), ("key", "space")], gap=2)
        want = self.scr1((VEC / "launcher_nex.nxc").read_bytes(), game)
        self.assertEqual(self.picture_of(m), L.picture(want))


class TestCache(Base):
    """c:/nxc/LAUNCH.DAT, the scan's cache: written as tools/nxc_launcher.py has it, used only when its key is the
    card's, every folder looked at again behind the list, ENTER's own look, and a card that cannot take it."""
    TAP_A, TAP_B = b"A" * 300, b"B" * 200

    def setup_card(self) -> Path:
        lines = [
            games_line("Alpha", "Alpha", "alpha.z80*100"),
            games_line("Bravo", "Bravo", "bravo.z80*110"),                     # its file another length
            games_line("Charlie", "Charlie", "c1.tap*300;c2.tap*200"),
            games_line("Delta", "Delta", "d1.tap*300;d2.tap*200|d.z80*50"),    # a tape missing
            games_line("Echo", "Echo", "echo.z80*120"),
            games_line("Foxtrot", "Foxtrot", "fox.z80*130"),                   # no folder
        ]
        files = {"nxc/Alpha/alpha.z80": bytes(100), "nxc/Bravo/bravo.z80": bytes(109),
                 "nxc/Charlie/c1.tap": self.TAP_A, "nxc/Charlie/c2.tap": self.TAP_B,
                 "nxc/Delta/d1.tap": self.TAP_A, "nxc/Echo/echo.z80": bytes(120)}
        return self.card(lines, files)

    def expected(self, root: Path):
        """LAUNCH.DAT as the reference makes it of the card as it is, and each game's state."""
        data = (root / "nxc" / "_games" / "GAMES.TXT").read_bytes()
        games = [g for g in L.read_games(data) if not g["folder"].startswith("_")]
        nxc = root / "nxc"
        folders = [n for n in sorted(os.listdir(nxc)) if (nxc / n).is_dir()]

        def files(g):
            d = nxc / g["folder"]
            return [(f.name, f.stat().st_size) for f in sorted(d.iterdir()) if f.is_file()] if d.is_dir() else []

        states = [L.state_of(g, files(g)) for g in games]
        return L.cache_bytes(L.games_key(data), L.folders_key(folders), states, [g["line"] for g in games]), games, states

    def looked_at(self, m: nh.Launcher, before: bool = True) -> list[str]:
        """The folders opened before the list was there to see (or after)."""
        calls = m.calls[:m.first_look] if before else m.calls[m.first_look:]
        return [n for f, n in calls if f == "0xa3"]

    def cache_opens(self, m: nh.Launcher) -> int:
        return sum(1 for f, n in m.calls if f == "0x9a" and n == "LAUNCH.DAT")

    def flags_at(self, m: nh.Launcher, count: int, at: int) -> list[int]:
        return [m.entry(i, at)[3] & G_READY for i in range(count)]

    def cursor_game(self, m: nh.Launcher, at: int = -1) -> int:
        """The cursor's game at shot `at`: VIEW's entry at the cursor."""
        return int.from_bytes(m.entry(m.var("cursor", at=at), at)[6:8], "little")

    def test_written_as_the_reference_has_it(self) -> None:
        """The first open looks at every folder before it shows the list, and writes the cache at the end of that."""
        root = self.setup_card()
        m = self.run_it(root, [("wait", 10), ("key", "space")])
        want, games, states = self.expected(root)
        self.assertEqual([r for r, _, _ in states], [1, 0, 1, 0, 1, 0])
        self.assertEqual(states[3], (0, 0, 2))                  # Delta: its first set, the second tape
        self.assertEqual((root / "nxc" / "LAUNCH.DAT").read_bytes(), want)
        self.assertEqual(self.looked_at(m), ["nxc"] + [g["folder"] for g in games])
        self.assertEqual(self.cache_opens(m), 2)               # looked for, then written

    def test_a_later_open_shows_the_list_from_it(self) -> None:
        """With the key the card's: one pass over c:/nxc, no game's folder, before the list; then every folder behind
        it, and the cache not written again when nothing has changed."""
        root = self.setup_card()
        self.run_it(root, [("wait", 10), ("key", "space")])
        first = (root / "nxc" / "LAUNCH.DAT").read_bytes()
        m = self.run_it(root, [("wait", 180), ("key", "space")], gap=1)
        _, games, _ = self.expected(root)
        self.assertEqual(self.looked_at(m), ["nxc"])
        self.assertEqual(self.flags_at(m, 6, 0), [1, 0, 1, 0, 1, 0])
        self.assertEqual(m.var("ready_count", at=0), 3)
        self.assertTrue({g["folder"] for g in games if g["folder"] != "Foxtrot"} <= set(self.looked_at(m, False)))
        self.assertEqual(self.cache_opens(m), 1)               # read, not written
        self.assertEqual((root / "nxc" / "LAUNCH.DAT").read_bytes(), first)

    def test_the_pass_waits_for_two_seconds_without_a_move(self) -> None:
        """NextZXOS keeps the interrupts off while it searches, so a short press may be lost: none of it between moves."""
        root = self.setup_card()
        self.run_it(root, [("wait", 10), ("key", "space")])
        moves = [("wait", 80), ("key", "6"), ("wait", 80), ("key", "7"), ("wait", 80), ("key", "6"), ("wait", 80)]
        m = self.run_it(root, moves + [("key", "space")], gap=1)
        cursors = {"Alpha", "Charlie", "Echo"}                  # (the cursor's game is looked at for its picture)
        self.assertLessEqual(set(self.looked_at(m, False)), cursors)
        m = self.run_it(root, moves + [("wait", 120), ("key", "space")], gap=1)
        self.assertLessEqual({"Bravo", "Delta"}, set(self.looked_at(m, False)))

    def test_not_used_when_not_the_cards(self) -> None:
        """GAMES.TXT changed in every line, a folder added or renamed, or the file cut, damaged or of another
        format: every folder is looked at before the list, and the cache written again as it should be."""
        def games_changed(root):
            p = root / "nxc" / "_games" / "GAMES.TXT"
            p.write_bytes(p.read_bytes().replace(b"Somebody, 1987", b"Somebody, 1988"))

        def cut(root):
            p = root / "nxc" / "LAUNCH.DAT"
            p.write_bytes(p.read_bytes()[:-1])

        def flipped(root):
            p = root / "nxc" / "LAUNCH.DAT"
            data = bytearray(p.read_bytes())
            data[24 + 7 * 1] ^= 1                              # Bravo ready, and the sum not
            p.write_bytes(bytes(data))

        def magic(root):
            p = root / "nxc" / "LAUNCH.DAT"
            p.write_bytes(b"NXCLDAT1" + p.read_bytes()[8:])

        cases = {
            "GAMES.TXT": games_changed,
            "a folder added": lambda root: (root / "nxc" / "Zulu").mkdir(),
            "a folder renamed": lambda root: (root / "nxc" / "Bravo").rename(root / "nxc" / "Bravp"),
            "cut short": cut,
            "damaged": flipped,
            "another format": magic,
            "empty": lambda root: (root / "nxc" / "LAUNCH.DAT").write_bytes(b""),
        }
        for name, change in cases.items():
            with self.subTest(name):
                root = self.setup_card()
                self.run_it(root, [("wait", 10), ("key", "space")])
                change(root)
                m = self.run_it(root, [("wait", 10), ("key", "space")])
                want, games, _ = self.expected(root)
                self.assertEqual(self.looked_at(m), ["nxc"] + [g["folder"] for g in games])
                self.assertEqual((root / "nxc" / "LAUNCH.DAT").read_bytes(), want)
                shutil.rmtree(self.tmp / "card")

    def update(self, root: Path, change) -> None:
        """GAMES.TXT's lines after its first, changed by change."""
        p = root / "nxc" / "_games" / "GAMES.TXT"
        first, *lines = p.read_bytes().decode("latin-1").removesuffix("\r\n").split("\r\n")
        p.write_bytes("\r\n".join([first] + change(lines)).encode("latin-1") + b"\r\n")

    def test_after_an_update_only_what_is_new_is_looked_at(self) -> None:
        """Another GAMES.TXT, and folders with it: before the list only the folders of the games whose lines are new or
        changed (also in the files they accept alone), the others' states the cache's; the cache then as the reference
        has it; and every folder behind the list."""
        def line(lines, name):
            return next(i for i, x in enumerate(lines) if x.startswith(name + "\t"))

        def added(root):
            (root / "nxc" / "Beta").mkdir()
            (root / "nxc" / "Beta" / "beta.z80").write_bytes(bytes(90))
            self.update(root, lambda t: t[:1] + [games_line("Beta", "Beta", "beta.z80*90")] + t[1:])

        def accepts(root):                                      # Bravo's file as it is on the card
            self.update(root, lambda t: [x.replace("bravo.z80*110", "bravo.z80*109") for x in t])

        def gone(root):
            shutil.rmtree(root / "nxc" / "Charlie")
            self.update(root, lambda t: [x for x in t if not x.startswith("Charlie\t")])

        def all_three(root):
            added(root), accepts(root), gone(root)
            self.update(root, lambda t: t + [games_line("Zulu", "Zulu", "zulu.z80*70")])

        def first_and_last(root):
            self.update(root, lambda t: [games_line("Aaron", "Aaron", "a.z80*1")] + t[1:-1])

        cases = {"one added": (added, ["Beta"], [1, 1, 0, 1, 0, 1, 0]),
                 "the files one accepts": (accepts, ["Bravo"], [1, 1, 1, 0, 1, 0]),
                 "one gone": (gone, [], [1, 0, 0, 1, 0]),
                 "all of these": (all_three, ["Beta", "Bravo", "Zulu"], [1, 1, 1, 0, 1, 0, 0]),
                 "the first another, the last gone": (first_and_last, ["Aaron"], [0, 0, 1, 0, 1])}
        for name, (change, looked, ready) in cases.items():
            with self.subTest(name):
                root = self.setup_card()
                self.run_it(root, [("wait", 10), ("key", "space")])
                before = (root / "nxc" / "LAUNCH.DAT").read_bytes()
                change(root)
                m = self.run_it(root, [("wait", 200), ("key", "space")], gap=1)
                want, games, states = self.expected(root)
                self.assertEqual([r for r, _, _ in states], ready)
                self.assertEqual(self.looked_at(m), ["nxc"] + looked)
                self.assertEqual(self.flags_at(m, len(games), 0), ready)
                self.assertEqual(m.var("ready_count", at=0), sum(ready))
                there = {g["folder"] for g in games if (root / "nxc" / g["folder"]).is_dir()}
                self.assertTrue(there <= set(self.looked_at(m, False)))
                self.assertEqual((root / "nxc" / "LAUNCH.DAT").read_bytes(), want)
                self.assertEqual(self.cache_opens(m), 2)       # read, then written once
                data = (root / "nxc" / "_games" / "GAMES.TXT").read_bytes()
                kept = L.read_cache(before, L.games_key(data), (0, 0), [g["line"] for g in games])
                self.assertEqual([g["folder"] for g, k in zip(games, kept, strict=True) if k is None], looked)
                shutil.rmtree(self.tmp / "card")

    def test_after_an_update_a_game_file_added_too(self) -> None:
        """A kept game whose file came or went since: the list opens as the cache has it, and the pass puts it right."""
        root = self.setup_card()
        self.run_it(root, [("wait", 10), ("key", "space")])
        self.update(root, lambda t: t + [games_line("Zulu", "Zulu", "zulu.z80*70")])
        (root / "nxc" / "Bravo" / "bravo.z80").write_bytes(bytes(110))
        (root / "nxc" / "Echo" / "echo.z80").unlink()
        m = self.run_it(root, [("wait", 220), ("key", "space")], gap=1)
        want, games, _ = self.expected(root)
        self.assertEqual(self.looked_at(m), ["nxc", "Zulu"])
        self.assertEqual(self.flags_at(m, 7, 0), [1, 0, 1, 0, 1, 0, 0])
        self.assertEqual(self.flags_at(m, 7, -1), [1, 1, 1, 0, 0, 0, 0])
        self.assertEqual((root / "nxc" / "LAUNCH.DAT").read_bytes(), want)

    def test_a_cache_of_some_of_the_games(self) -> None:
        """This card's list and folders, but fewer games, as an open with little memory leaves it: the others' folders are
        looked at before the list."""
        root = self.setup_card()
        want, games, states = self.expected(root)
        held = L.cache_games(want)
        for keep in (range(4), (0, 2, 5), ()):
            with self.subTest(list(keep)):
                some = L.cache_bytes(held[0], held[1], [states[i] for i in keep], [games[i]["line"] for i in keep])
                (root / "nxc" / "LAUNCH.DAT").write_bytes(some)
                m = self.run_it(root, [("wait", 10), ("key", "space")])
                self.assertEqual(self.looked_at(m), ["nxc"] + [g["folder"] for i, g in enumerate(games) if i not in keep])
                self.assertEqual(self.flags_at(m, 6, 0), [r for r, _, _ in states])
                self.assertEqual((root / "nxc" / "LAUNCH.DAT").read_bytes(), want)

    def test_another_list_and_a_damaged_cache(self) -> None:
        """Not whole, and of another list: nothing of it is kept, though its games were read before its sum was."""
        root = self.setup_card()
        self.run_it(root, [("wait", 10), ("key", "space")])
        p = root / "nxc" / "LAUNCH.DAT"
        data = bytearray(p.read_bytes())
        data[24] ^= 1                                          # Alpha not ready
        p.write_bytes(bytes(data))
        self.update(root, lambda t: t + [games_line("Zulu", "Zulu", "zulu.z80*70")])
        m = self.run_it(root, [("wait", 10), ("key", "space")])
        want, games, _ = self.expected(root)
        self.assertEqual(self.looked_at(m), ["nxc"] + [g["folder"] for g in games])
        self.assertEqual(p.read_bytes(), want)

    def test_the_pass_behind_the_list(self) -> None:
        """A game file added and one removed between opens: the list opens as the cache has it, then the pass puts
        both right, the cursor kept on its game, and writes the cache again; the screen then is the one a full scan
        gives."""
        root = self.setup_card()
        self.run_it(root, [("wait", 10), ("key", "space")])
        (root / "nxc" / "Bravo" / "bravo.z80").write_bytes(bytes(110))     # Bravo ready now, above the cursor
        (root / "nxc" / "Delta" / "d2.tap").write_bytes(self.TAP_B)        # Delta too
        (root / "nxc" / "Echo" / "echo.z80").unlink()                       # Echo not
        m = self.run_it(root, [("key", "6"), ("wait", 200), ("key", "space")], gap=1)
        want, _, states = self.expected(root)
        self.assertEqual([r for r, _, _ in states], [1, 1, 1, 1, 0, 0])
        self.assertEqual(self.flags_at(m, 6, 0), [1, 0, 1, 0, 1, 0])        # the cache's
        self.assertEqual(self.flags_at(m, 6, 2), [1, 1, 1, 1, 0, 0])        # the card's
        self.assertEqual(m.var("ready_count", at=2), 4)
        self.assertEqual(self.cursor_game(m, 1), 2)                        # Charlie,
        self.assertEqual(self.cursor_game(m, 2), 2)                        # still
        self.assertEqual((root / "nxc" / "LAUNCH.DAT").read_bytes(), want)
        self.assertEqual(self.cache_opens(m), 2)
        fresh = self.tmp / "fresh"                                         # the same card with no cache
        shutil.copytree(root, fresh)
        (fresh / "nxc" / "LAUNCH.DAT").unlink()
        full = self.run_it(fresh, [("key", "6"), ("key", "6"), ("wait", 200), ("key", "space")], gap=1)
        self.assertEqual(self.cursor_game(full, 3), 2)
        self.assertEqual(full.shots[3], m.shots[2])

    def test_enter_looks_at_the_folder(self) -> None:
        """ENTER, before the pass has come to the game: its folder looked at once more; a file gone since the cache
        was written keeps the game here, and the list says so. Its files there: played."""
        root = self.setup_card()
        self.run_it(root, [("wait", 10), ("key", "space")])
        (root / "nxc" / "Alpha" / "alpha.z80").unlink()
        m = self.run_it(root, [("key", "enter"), ("wait", 10), ("key", "space")], gap=1)
        self.assertIsNone(m.handoff())
        self.assertEqual(m.integer_vars, {6: 0})
        self.assertEqual(self.looked_at(m, False)[0], "Alpha")
        self.assertEqual(self.flags_at(m, 6, 1)[0], 0)
        self.assertEqual(m.var("ready_count", at=1), 2)
        m = self.run_it(root, [("key", "enter")], gap=1)                   # Charlie first now
        self.assertEqual(self.looked_at(m, False)[0], "Charlie")
        self.assertEqual(m.integer_vars, {6: 1})
        self.assertIn(b"c:/nxc/Charlie", m.handoff())

    def test_a_card_that_cannot_take_it(self) -> None:
        """LAUNCH.DAT cannot be written (a full or locked card): the launcher works as it would without it."""
        root = self.setup_card()
        for _ in range(2):
            m = self.run_it(root, [("wait", 10), ("key", "enter")], read_only=("LAUNCH.DAT",))
            self.assertFalse((root / "nxc" / "LAUNCH.DAT").exists())
            self.assertEqual(self.looked_at(m)[1:], [g["folder"] for g in self.expected(root)[1]])
            self.assertEqual(m.integer_vars, {6: 1})



class TestShow(Base):
    """The video round: the picture revealed as a tape loads it (and at once after a rapid move), "Checking picture"
    while a long keyed check runs, a card for a game with no picture, the counts ticked up when the launcher opens,
    NEW and UPDATED glowing, the Fogjaw ident on start, and nothing in the edges a TV cuts off."""
    PS_REVEAL = 6
    STRIPES_PILOT, STRIPES_DATA = set(L.STRIPE_PILOT), set(L.STRIPE_DATA)

    def offset_card(self, titles=("Vector",)):
        """Games with the same picture, 6,912 bytes at 1000 into their game file."""
        game = (VEC / "launcher_game.z80").read_bytes()
        lines, files = [], {}
        for k, t in enumerate(titles):
            folder = "Vec%d" % k
            lines.append(games_line(t, folder, "g.z80*%d" % len(game), name="v.nxc", screen="1000"))
            files["nxc/%s/v.nxc" % folder] = (VEC / "launcher_off.nxc").read_bytes()
            files["nxc/%s/g.z80" % folder] = game
        return self.card(lines, files), game[1000:1000 + 6912]

    def panel(self, m, at):
        rows = m.shots[at]
        return [bytes(rows[PIC[1] + y][PIC[0]:PIC[0] + PIC[2]]) for y in range(PIC[3])]

    def test_the_tape_reveal(self) -> None:
        """The pilot's red and cyan stripes over it all; then the bitmap in two colours, each row of pixels once the
        lines it is made of have come in a tape's order, blue and yellow stripes in the rows still to come; then each
        character row in its own colours; at the end the picture as tools/nxc_launcher.py makes it."""
        root, screen = self.offset_card()
        m = self.run_it(root, [("wait", 2)] * 110 + [("key", "space")], gap=0)
        two, final = L.two_colour(screen), L.picture(screen)
        seen = set()
        base = self.symbols["rv_done"]
        for i in range(110):
            if m.var("pic_state", 1, at=i) != self.PS_REVEAL:
                continue
            pilot, line, attr = (m.var(v, 1, at=i) for v in ("rv_pilot", "rv_line", "rv_attr"))
            rows = self.panel(m, i)
            done = {r for r in range(120) if m.mems[i][base + r]}
            if line == 0 and pilot < L.PILOT_FRAMES - 1:                    # (a frame's painting done)
                seen.add("pilot")
                self.assertEqual({c for row in rows for c in row} - self.STRIPES_PILOT, set(), i)
            elif 0 < line < 192:
                seen.add("bitmap")
                self.assertTrue(L.rows_done(max(0, line - L.LINES_A_FRAME)) <= done <= L.rows_done(line), i)
                for r in range(120):
                    if r in done:
                        self.assertEqual(rows[r], two[r], (i, r))
                    else:                                       # stripes, or (being drawn) the two colours
                        stripes = self.STRIPES_DATA | self.STRIPES_PILOT
                        self.assertTrue(all(c in stripes or c == t for c, t in zip(rows[r], two[r])), (i, r))
            elif line == 192 and attr > 1:
                seen.add("attributes")
                for r in range(120):
                    if r // 5 < attr - 1:
                        self.assertEqual(rows[r], final[r], (i, r))
                    elif r // 5 >= attr:
                        self.assertEqual(rows[r], two[r], (i, r))
        self.assertEqual(seen, {"pilot", "bitmap", "attributes"})
        self.assertEqual(self.panel(m, -1), final)
        self.assertEqual(m.var("pic_state", 1, at=-1), 0)
        self.assertEqual(L.reveal_frames(), 10 + 48 + 24)

    def test_rapid_moves_skip_the_reveal(self) -> None:
        """A move within RAPID frames of the one before: the picture comes in its own colours at once, no stripes."""
        root, screen = self.offset_card(("Alpha", "Bravo", "Charlie"))
        m = self.run_it(root, [("wait", 40), ("key", "6", 2), ("key", "6", 2), ("wait", 2)] + [("wait", 2)] * 20 +
                        [("key", "space")], gap=2)
        self.assertEqual(m.var("rapid", 1, at=3), 1)
        self.assertEqual(m.var("cursor", at=4), 2)
        final = L.picture(screen)
        for i in range(4, 24):
            if m.var("pic_state", 1, at=i) == self.PS_REVEAL:
                self.assertEqual((m.var("rv_pilot", 1, at=i), m.var("rv_line", 1, at=i)), (0, 192))
        self.assertEqual(self.panel(m, -1), final)
        one = self.run_it(root, [("wait", 40), ("key", "6", 2), ("wait", 30), ("key", "space")], gap=2)
        self.assertEqual(one.var("rapid", 1, at=2), 0)                     # one move after a rest: revealed

    def test_checking_picture(self) -> None:
        """A patch's picture whose keyed check takes a while: its card says "Checking picture" first (here at once:
        the harness's check is quick), then the picture is revealed over it."""
        game = (VEC / "launcher_game.z80").read_bytes()
        root = TestPicture.one(self, "launcher_nex.nxc", [("launcher_game.z80", game)], "nex")
        g = TestPicture.vector_game(self, root)
        m = self.run_it(root, [("wait", 2)] * 30 + [("key", "space")], gap=0, pokes={"check_after": 0})
        carded = [i for i in range(30) if m.var("pic_carded", 1, at=i) and m.var("pic_state", 1, at=i) in (2, 3, 4)]
        self.assertTrue(carded)
        self.check_card(m.shots[carded[0]], g, "checking")

    def test_a_card_for_no_picture(self) -> None:
        """A game that is there with no loading screen (no screen field): its card says "Ready to play"; one not
        ready, what it needs (TestList)."""
        root = self.card([games_line("Manic Miner", "Manic", "manic.z80*49", publisher="Bug-Byte, 1983")],
                         {"nxc/Manic/manic.z80": bytes(49)})
        m = self.run_it(root, [("wait", 30), ("key", "space")])
        g = L.read_games((root / "nxc" / "_games" / "GAMES.TXT").read_bytes())[0]
        self.check_card(m.shots[1], g, "ready")
        self.assertEqual(L.initial("3D Stock Car"), "3")
        self.assertEqual(L.initial("(The) Arc"), "T")

    def count_shown(self, rows, k) -> str:
        """Count k as the panel shows it, read back against the big digits."""
        y = PIC[1] + 8 + 28 * k
        end = PIC[0] + 68
        for n in range(4, 0, -1):
            for text in (str(v).rjust(n, "0") for v in range(10 ** (n - 1) if n > 1 else 0, 10 ** n)):
                cols = big_number(text)
                if len(cols) > end - PIC[0] - 2:
                    continue
                x0 = end - len(cols)
                if all(rows[y + yy][x0 + x] == (LIME if on else BLACK)
                       for x, col in enumerate(cols) for yy, on in enumerate(col)) and \
                        all(rows[y + yy][x] == BLACK for x in range(PIC[0] + 2, x0) for yy in range(len(cols[0]))):
                    return text
        return ""

    def test_the_counts_on_open(self) -> None:
        """Games, patches, Enhanced colours and cheats from GAMES.TXT, ticked up one after another in the panel; held;
        then the cursor's own panel. A key ends them at once, and is taken as itself."""
        lines = [games_line("Alpha", "Alpha", "a.z80*10", badges="E", trainers="12"),
                 games_line("Alpha II", "Alpha", "a2.z80*10", trainers="3"),
                 games_line("Bravo", "Bravo", "b.z80*10", badges="EB", trainers="0"),
                 games_line("Charlie", "Charlie", "c.z80*10", badges="L", trainers="")]
        root = self.card(lines, {"nxc/Alpha/a.z80": bytes(10), "nxc/Bravo/b.z80": bytes(10)})
        games = L.read_games((root / "nxc" / "_games" / "GAMES.TXT").read_bytes())
        want = L.catalogue(games)
        self.assertEqual(want, (3, 4, 2, 15))
        m = self.run_it(root, [("wait", 4)] * 40 + [("key", "space")], gap=0, opts=2)
        self.assertEqual([m.var(v, at=-1) for v in ("cat_games", "cat_patches", "cat_enhanced", "cat_cheats")],
                         list(want))
        labels = [l for pair in L.COUNT_LABELS for l in pair if l]
        ended = None
        blank = 0
        for i in range(40):
            rows = m.shots[i]
            if not m.var("intro_on", 1, at=i):
                ended = ended if ended is not None else i
                continue
            k = m.var("intro_k", 1, at=i)
            for j in range(min(k, 4)):
                self.assertEqual(self.count_shown(rows, j), str(want[j]), (i, j))
            if k < 4:
                f = m.var("frames", at=i) - m.var("intro_tk", at=i)
                options = {str(L.count_at(want[k], f - d)) for d in range(3) if f - d >= 0} | ({""} if f < 3 else set())
                shown = self.count_shown(rows, k)
                if shown == "" and f >= 3:              # caught between the count's clearing and its digits
                    blank += 1
                    continue
                self.assertIn(shown, options, (i, k, f))
            else:
                got = [read(rows, PIC[0] + 76, PIC[1] + 8 + 28 * j + dy, 9) for j, dy in ((0, 4), (1, 4), (2, 0),
                                                                                          (2, 9), (3, 4))]
                self.assertEqual(got, labels)
        self.assertLessEqual(blank, 2)
        self.assertIsNotNone(ended)
        frames = m.var("frames", at=ended) - m.var("frames", at=0)
        self.assertGreaterEqual(frames, 4 * L.COUNT_FRAMES + L.COUNT_HOLD)
        self.assertEqual(read(m.shots[ended + 1], INFO_X, INFO_Y, 20), "Alpha")      # the cursor's own panel
        k = self.run_it(root, [("wait", 20), ("key", "6"), ("wait", 4), ("key", "space")], opts=2)
        self.assertEqual((k.var("intro_on", 1, at=2), k.var("cursor", at=2)), (0, 1))

    def test_new_and_updated_glow(self) -> None:
        """Their marks and tags are drawn in entries of their own, stepped through tools/nxc_launcher.py's ramps."""
        lines = [games_line("Alpha", "Alpha", "a.z80*10"), games_line("Bravo", "Bravo", "b.z80*10")]
        files = {"nxc/Alpha/a.z80": bytes(10), "nxc/Bravo/b.z80": bytes(10)}
        root = self.card(lines, files, news=b"N Alpha\r\nU Bravo\r\n")
        m = self.run_it(root, [("wait", 4)] * 20 + [("key", "space")], gap=0)
        as9 = lambda c: (c[0] << 5 | c[1] << 2 | c[2] >> 1, c[2] & 1)
        seen = set()
        for i in range(20):
            palette = m.regs_at[i][1]
            f = m.var("frames", at=i)
            options = [tuple(as9(c) for c in L.glow(f - d)) for d in range(0, 5)]
            self.assertIn((palette[GLOW_NEW], palette[GLOW_UPD]), options, i)
            seen.add(palette[GLOW_NEW])
        self.assertGreater(len(seen), 2)
        self.assertNotIn(GLOW_NEW, set(L.picture_colours()))
        self.assertNotIn(GLOW_UPD, set(L.picture_colours()))
        rows = m.shots[5]
        self.assertIn(GLOW_UPD, {rows[LIST_Y + ROW_H + 3][c] for c in range(141, 147)})     # Bravo's U mark

    def test_the_ident(self) -> None:
        """On a cold open the logo at its own size and GAMES in the font, the stripes round it for a moment, while the
        folders are looked at; on a cached open the same, the list after IDENT_FRAMES; a key skips it, and is not
        taken."""
        lines = [games_line("Alpha", "Alpha", "a.z80*10"), games_line("Bravo", "Bravo", "b.z80*10")]
        root = self.card(lines, {"nxc/Alpha/a.z80": bytes(10), "nxc/Bravo/b.z80": bytes(10)})
        logo, games_x, games_row = ident_art()
        for run in ("cold", "cached"):
            m = self.run_it(root, [("wait", 4)] * 30 + [("key", "space")], gap=0, opts=1)
            phases = set()
            listed = None
            for i in range(30):
                rows = m.shots[i]
                t = m.var("frames", at=i) - m.var("ident_t0", at=i)
                if m.var("ident_on", 1, at=i):
                    self.assertEqual([rows[L.IDENT_ART[1] + y][L.IDENT_ART[0]:L.IDENT_ART[0] + 104]
                                      for y in range(len(logo))], [bytes(r) for r in logo], (run, i))
                    games_y = L.IDENT_ART[1] + games_row
                    for k, ch in enumerate("GAMES"):
                        glyph = L.big_glyph(GLYPHS[ch], 1)
                        x0 = L.IDENT_ART[0] + games_x[k]
                        self.assertEqual([[rows[games_y + y][x0 + x] for x in range(8)] for y in range(8)],
                                         [[IVORY if on else BLACK for on in r] for r in glyph])
                    ring = {rows[L.IDENT_ART[1] - 10 + y][L.IDENT_ART[0] - 10 + x] for y in range(10) for x in range(124)}
                    if L.IDENT_PILOT[0] + 1 < t < L.IDENT_PILOT[1]:
                        phases.add("pilot")
                        self.assertEqual(ring - self.STRIPES_PILOT, set(), (run, t))
                    elif L.IDENT_DATA[0] + 1 < t < L.IDENT_DATA[1]:
                        phases.add("data")
                        self.assertEqual(ring - self.STRIPES_DATA, set(), (run, t))
                    elif t > L.IDENT_DATA[1] + 1:
                        phases.add("after")
                        self.assertEqual(ring, {BLACK}, (run, t))
                    if run == "cold" and t > L.IDENT_DATA[1] + 1:      # (the scan begun under it)
                        self.assertEqual(read(rows, 16, 150, 23), "Looking at the games...")
                elif listed is None and read(rows, 304 - 80, 38, 10).strip() == "ready":
                    listed = t
            self.assertEqual(phases, {"pilot", "data", "after"}, run)
            self.assertGreaterEqual(listed, L.IDENT_FRAMES, run)
        m = self.run_it(root, [("wait", 20), ("key", "6"), ("wait", 10), ("wait", 5), ("key", "space")], opts=1, gap=2)
        self.assertEqual(m.var("ident_on", 1, at=1), 1)
        self.assertEqual(m.var("ident_on", 1, at=2), 0)                     # skipped,
        self.assertLess(m.var("frames", at=3) - m.var("ident_t0", at=3), L.IDENT_FRAMES // 2)
        self.assertEqual(read(m.shots[3], 304 - 80, 38, 10).strip(), "ready")      # the list there at once
        self.assertEqual(m.var("cursor", at=3), 0)                          # and the key not taken by it

    def test_the_ident_touches_nothing_else(self) -> None:
        """Through the whole ident, cold and cached, Layer 2 outside it (the logo, GAMES and the ring; and on a cold
        open the scan's lines under it) stays black: no call to NextZXOS is made with a page of Layer 2 at 0x6000,
        where NextZXOS may write for a while (the harness counts that as a problem: clean())."""
        lines = [games_line("Alpha", "Alpha", "a.z80*10"), games_line("Bravo", "Bravo", "b.z80*10")]
        root = self.card(lines, {"nxc/Alpha/a.z80": bytes(10), "nxc/Bravo/b.z80": bytes(10)})
        x0, y0 = L.IDENT_ART[0] - L.IDENT_RING, L.IDENT_ART[1] - L.IDENT_RING
        x1, y1 = x0 + L.IDENT_ART[2] + 2 * L.IDENT_RING, y0 + L.IDENT_ART[3] + 2 * L.IDENT_RING
        for run in ("cold", "cached"):
            m = self.run_it(root, [("wait", 1)] * 110 + [("key", "space")], gap=0, opts=1)
            looked = 0
            for i in range(110):
                if not m.var("ident_on", 1, at=i):
                    continue
                looked += 1
                rows = m.shots[i]
                stray = {(x, y) for y in range(256) for x in range(320) if rows[y][x] != BLACK and
                         not (x0 <= x < x1 and y0 <= y < y1) and not (run == "cold" and 150 <= y < 182)}
                self.assertEqual(stray, set(), (run, i))
            self.assertGreater(looked, 80, run)

    def test_inside_a_tvs_safe_area(self) -> None:
        """Nothing below row 240, and nothing right of column 310 but the picture's frame."""
        title = "Wonderfully Long Title For Wrapping (128K)"
        lines = [games_line(title, "Long", "long.z80*10", publisher="Extraordinarily Lengthy Publisher, 1987",
                            version="12345678", badges="EBL", trainers="13")]
        root = self.card(lines, {"nxc/Long/long.z80": bytes(10)}, news=b"U Long\r\n")
        m = self.run_it(root, [("wait", 30), ("key", "i"), ("wait", 5), ("key", "x"), ("key", "space")])
        for shot in (1, 3):
            rows = m.shots[shot]
            self.assertEqual({v for row in rows[241:] for v in row}, {BLACK}, shot)
            outside = {rows[y][x] for y in range(256) for x in range(311, 320)
                       if not (PIC[1] - 2 <= y < PIC[1] + PIC[3] + 2)}
            self.assertEqual(outside, {BLACK}, shot)


class TestClips(Base):
    """The clip player against tools/show_pack.py's play, on tests/vectors/show/ (SHOW.IDX and a file a game in
    SHOW/<letter>/): a ready game's card held, then a game with a wipe and a reel shows the wipe once (held, swept,
    held) and the reel looping frame by frame; a zx0 reel; a card in three records; a wipe pair alone swept there
    and back, its records (several a frame) from the last on the way back; no clip for a stale SHOW.IDX; a game's
    file missing turning off only its clips; a damaged record the game's card again; a key ends a clip; everything
    put back at the end."""
    SHOWV = HERE / "vectors" / "show"
    PS_SHOW = 8

    def setUp(self) -> None:
        super().setUp()
        self.games_txt = (self.SHOWV / "GAMES.TXT").read_bytes()
        self.idx = (self.SHOWV / "SHOW.IDX").read_bytes()
        _, _, self.entries = SP.read_index(self.idx, self.games_txt)
        data, at = (self.SHOWV / "FRAMES.BIN").read_bytes(), 0
        self.frames = []
        for e in self.entries:
            size = e["width"] * e["height"]
            self.frames.append([data[at + k * size:at + (k + 1) * size] for k in range(e["frames"])])
            at += size * e["frames"]
        self.files = {str(f.relative_to(self.SHOWV)): f.read_bytes() for f in (self.SHOWV / "SHOW").rglob("*.PAK")}

    def show_card(self, idx=None, files=None, games_txt=None) -> Path:
        """The vectors' three games, each there (no loading screen: a card), and their pack: files {path under
        _games: bytes, or None for none}."""
        root = self.card(None)
        (root / "nxc" / "_games" / "GAMES.TXT").write_bytes(games_txt or self.games_txt)
        for g in L.read_games(self.games_txt):
            for name, size in g["targets"][0]:
                (root / "nxc" / g["folder"]).mkdir(parents=True, exist_ok=True)
                (root / "nxc" / g["folder"] / name).write_bytes(bytes(size))
        (root / "nxc" / "_games" / "SHOW.IDX").write_bytes(idx or self.idx)
        for path, data in (self.files if files is None else files).items():
            if data is not None:
                (root / "nxc" / "_games" / path).parent.mkdir(parents=True, exist_ok=True)
                (root / "nxc" / "_games" / path).write_bytes(data)
        return root

    def panel(self, m, at):
        rows = m.shots[at]
        return b"".join(bytes(rows[PIC[1] + y][PIC[0]:PIC[0] + PIC[2]]) for y in range(PIC[3]))

    def shown(self, m, at, k):
        """Which of entry k's frames the panel shows, as SP.panel places it, or None."""
        e = self.entries[k]
        got = self.panel(m, at)
        for i, f in enumerate(self.frames[k]):
            if got == SP.panel(f, e):
                return i
        return None

    def waiting(self, m, at):
        """A record read and waiting for its frame's time, which has not come: the panel then shows a whole frame."""
        period = m.mems[at][self.symbols["SHOW_E"] + 10]
        return (m.var("pic_state", 1, at=at) == self.PS_SHOW and m.var("show_have", 1, at=at) and
                not m.var("show_cont", 1, at=at) and not m.var("wipe_on", 1, at=at) and
                m.var("frames", at=at) - m.var("show_t", at=at) < period)

    def reel_order(self, m, k, shots, start=0):
        """Entry k's frames as the shots waiting for a frame show them, from the first: each the one after the last."""
        seen = []
        for i in range(start, shots):
            if self.waiting(m, i):
                f = self.shown(m, i, k)
                if f is None and not seen:
                    continue                                    # (not its frames yet)
                self.assertIsNotNone(f, i)
                if not seen or seen[-1] != f:
                    seen.append(f)
        for a, b in zip(seen, seen[1:]):
            self.assertEqual(b, (a + 1) % len(self.frames[k]), seen)
        return seen

    def sweeps(self, m, shots, f0, f1, e):
        """Each shot of a wipe: NexClash (f1) left of the divider, the original (f0) right of it, for some divider; its
        states in turn: 0, sweep, 1."""
        f0, f1 = SP.panel(f0, e), SP.panel(f1, e)
        states = []
        for i in shots:
            got = self.panel(m, i)
            if not states and got != f0:
                continue                                        # (its frame 0 still coming)
            col = lambda img, x: bytes(img[y * 160 + x] for y in range(120))
            d = 0
            while d < 160 and col(got, d) == col(f1, d):
                d += 1
            bad = [x for x in range(d, 160) if col(got, x) != col(f0, x)]
            if bad and bad[-1] < d + 8 and all(g in (a, b) for x in bad
                                               for g, a, b in zip(col(got, x), col(f0, x), col(f1, x))):
                continue                    # (a picture taken while the divider's next columns were drawn: passed over)
            self.assertFalse(bad, i)
            state = "0" if got == f0 else ("1" if got == f1 else "sweep")
            if not states or states[-1] != state:
                states.append(state)
        return states

    def test_a_wipe_once_then_the_reel(self) -> None:
        """Alpha has a reel and a wipe pair: after its card is held, the wipe (held, swept to NexClash with its labels,
        held), then the reel, looping frame by frame."""
        root = self.show_card()
        m = self.run_it(root, [("wait", 1)] * 330 + [("key", "space")], gap=0)
        held = next(i for i in range(330) if m.var("pic_state", 1, at=i) == 7)
        self.check_card(m.shots[held], L.read_games(self.games_txt)[0], "ready")            # the card first
        wipe = [i for i in range(330) if m.var("pic_state", 1, at=i) == self.PS_SHOW and
                m.mems[i][self.symbols["SHOW_E"] + 2] == 2]
        self.assertEqual(self.sweeps(m, wipe, *self.frames[1], self.entries[1]), ["0", "sweep", "1"])
        self.assertEqual(read(m.shots[wipe[-1]], INFO_X, PUB_Y, 8), "NexClash")
        self.assertEqual(read(m.shots[wipe[-1]], INFO_RIGHT - 64, PUB_Y, 8), "Original")
        seen = self.reel_order(m, 0, 330, wipe[-1] + 1)
        self.assertGreaterEqual(len(seen), 8)
        self.assertEqual(read(m.shots[-1], INFO_X, PUB_Y, 8), "Nobody")                 # the game's own lines again
        self.assertEqual(m.var("show_ok", 1, at=-1), 1)

    def test_a_zx0_reel_and_a_card_in_three_records(self) -> None:
        root = self.show_card()
        m = self.run_it(root, [("wait", 1), ("key", "6"), ("wait", 2), ("key", "6")] + [("wait", 1)] * 140 +
                        [("key", "space")], gap=0)
        self.assertGreaterEqual(len(self.reel_order(m, 3, 144, 4)), 5)
        b = self.run_it(root, [("key", "6")] + [("wait", 10)] * 12 + [("key", "space")], gap=2)
        self.assertEqual(self.shown(b, -1, 2), 0)                          # Beta's card, whole,
        self.assertEqual(b.var("pic_state", 1, at=-1), 0)                  # and then nothing more to do

    def test_a_wipe_pair_alone(self) -> None:
        """A game with only a wipe pair, each frame changing every pixel (three records a frame): frame 0, held;
        NexClash as the divider sweeps from the left; held; the original again as it sweeps back from the right, the
        way back's records from the last; round again."""
        import hashlib
        def noise(label):
            out = bytearray(b"".join(hashlib.sha256(label + n.to_bytes(2, "little")).digest() for n in range(600)))
            return bytes(7 if v == 5 else v for v in out)            # (5: the launcher's transparent index)
        f0, f1 = noise(b"zero"), noise(b"one")
        data, loop, largest = SP.encode([f0, f1], 160, 120)
        self.assertGreater(sum(1 for _, fl, _ in SP.iter_records(data) if fl & SP.R_LOOP), 1)
        e = dict(folder="Alpha (1984)(Nobody)", patch="Alpha (1984)(Nobody).nxc", row=0, type=SP.TYPES["wipe"],
                 flags=SP.E_LOOPS, width=160, height=120, x=0, y=0, frames=2, period=0, build=3, data=data, loop=loop,
                 largest=largest)
        idx, files = SP.write_pack(self.games_txt, [e])
        root = self.show_card(idx, files)
        m = self.run_it(root, [("wait", 3)] * 160 + [("key", "space")], gap=0)
        shots = [i for i in range(160) if m.var("pic_state", 1, at=i) == self.PS_SHOW]
        states = self.sweeps(m, shots, f0, f1, dict(e, x=0, y=0, width=160, height=120))
        self.assertEqual(states[:5], ["0", "sweep", "1", "sweep", "0"], states)

    def test_no_clip_for_a_stale_index(self) -> None:
        other = self.games_txt.replace(b"Nobody\t1.0", b"Nobodx\t1.0", 1)
        root = self.show_card(games_txt=other)
        m = self.run_it(root, [("wait", 100), ("key", "space")])
        self.assertEqual(m.var("show_ok", 1, at=-1), 2)
        self.assertNotEqual(m.var("pic_state", 1, at=-1), self.PS_SHOW)

    def test_a_missing_file_and_a_damaged_record(self) -> None:
        """Gamma's file gone: its card stays, Alpha's clips still play. Alpha's file damaged in its wipe's first record:
        its card again, and its clips not tried again while the cursor stays."""
        gamma = next(k for k in self.files if k.startswith("SHOW/G/"))
        root = self.show_card(files=dict(self.files, **{gamma: None}))
        m = self.run_it(root, [("wait", 90), ("key", "6"), ("key", "6"), ("wait", 90), ("key", "space")], gap=2)
        self.assertEqual(m.var("pic_state", 1, at=1), self.PS_SHOW)          # Alpha's
        self.assertEqual(m.var("show_bad", at=-1), 2)                        # Gamma's: no clip
        self.assertIn("Ready to play", read(m.shots[-1], PIC[0] + 6, PIC[1] + 50, 14))
        shutil.rmtree(self.tmp / "card")
        alpha = next(k for k in self.files if k.startswith("SHOW/A/"))
        bad = bytearray(self.files[alpha])
        bad[self.entries[1]["offset"] + 5 + 3] ^= 1
        root = self.show_card(files=dict(self.files, **{alpha: bytes(bad)}))
        m = self.run_it(root, [("wait", 120), ("key", "space")])
        self.assertEqual(m.var("show_bad", at=-1), 0)
        self.assertEqual(m.var("pic_state", 1, at=-1), 0)
        self.assertIn("Ready to play", read(m.shots[-1], PIC[0] + 6, PIC[1] + 50, 14))

    def test_every_tap_moves_once(self) -> None:
        """Taps of 8 frames down and 10 up, during Gamma's zx0 reel and on through the list's games: each moves the
        cursor exactly once, down then up; and a tap of one frame, inside a frame's decoding and drawing, is taken
        too (the frame latches it). The first of those comes, as the timing now falls, while key_get has interrupts
        off to take the latch: the Next's IM2 mode holds the frame's interrupt until they are on, a few T-states, and
        the key is still down then."""
        root = self.show_card()
        taps = [("key", "6", 8), ("wait", 10)] * 2
        m = self.run_it(root, [("wait", 1)] + taps + [("wait", 200)] + [("key", "7", 8), ("wait", 10)] * 2 + [("wait", 200)] +
                        [("key", "6", 8), ("wait", 10)] + [("key", "6", 8), ("wait", 10)] + [("key", "space")], gap=0)
        self.assertEqual([m.var("cursor", at=i) for i in (3, 5)], [1, 2])
        self.assertEqual(m.var("pic_state", 1, at=6), self.PS_SHOW)          # Gamma's reel playing,
        self.assertEqual([m.var("cursor", at=i) for i in (8, 10)], [1, 0])    # and every tap taken
        self.assertEqual(m.var("pic_state", 1, at=11), self.PS_SHOW)         # Alpha's
        self.assertEqual([m.var("cursor", at=i) for i in (13, 15)], [1, 2])
        short = self.run_it(root, [("key", "6", 8), ("wait", 10), ("key", "6", 8), ("wait", 200)] +
                            [("key", "7", 1), ("wait", 10)] * 2 + [("key", "space")], gap=0)
        self.assertEqual(short.var("pic_state", 1, at=4), self.PS_SHOW)
        self.assertEqual(short.var("cursor", at=-1), 0)

    def test_a_key_ends_it(self) -> None:
        """A move during a clip: the next game's panel at once, the file closed, MMU2 as it was (clean, at the end)."""
        root = self.show_card()
        m = self.run_it(root, [("wait", 90), ("key", "6"), ("wait", 4), ("key", "space")], gap=2)
        self.assertEqual(m.var("pic_state", 1, at=1), self.PS_SHOW)
        self.assertEqual(m.var("cursor", at=2), 1)
        self.assertNotEqual(m.var("pic_state", 1, at=2), self.PS_SHOW)
        self.assertEqual(m.var("show_ch", 1, at=2), 0)


class TestReference(unittest.TestCase):
    """tools/nxc_launcher.py's own rules, by example."""

    def test_shorten(self) -> None:
        self.assertEqual(L.shorten("Altered Beast (128K)", 16), "Altered Beast")
        self.assertEqual(L.shorten("Cauldron II: The Pumpkin Strikes Back", 16), "Cauldron II\x7f")
        self.assertEqual(L.shorten("Supercalifragilisticexpialidocious", 10), "Supercali\x7f")
        self.assertEqual(L.shorten("Short", 16), "Short")

    def test_the_reveal(self) -> None:
        order = L.load_order()
        self.assertEqual(order[:9], [(r, 0) for r in range(8)] + [(0, 1)])
        self.assertEqual(order[64], (8, 0))
        self.assertEqual(len(set(order)), 192)
        self.assertEqual(L.rows_done(8), set())
        self.assertEqual(L.rows_done(16), {r * 5 for r in range(8)})
        self.assertEqual(len(L.rows_done(192)), 120)
        screen = bytes(range(256)) * 24 + bytes([0x47]) * 768
        self.assertEqual(L.two_colour(screen), L.picture(screen[:6144] + bytes([0x38]) * 768))

    def test_the_card(self) -> None:
        g = dict(title="Gauntlet", publisher="Ocean, 1986",
                 targets=[[("Gauntlet (Side A).tzx", 300), ("Gauntlet (Side B).tzx", 200)]])
        (x, y, ch), texts = L.card(g, "needed", [("Gauntlet (Side A).tzx", 300)])
        self.assertEqual(ch, "G")
        self.assertEqual([t for *_, t in texts], ["Gauntlet", "Ocean, 1986", "Game needed", "Gauntlet (Side",
                                                  "B).tzx"])
        (_, _, ch), texts = L.card(g, "needed")
        self.assertEqual([t for *_, t in texts][3:], ["Gauntlet (Side", "A).tzx", "Gauntlet (Side", "B).tzx"])
        self.assertEqual([t for *_, t in L.card(g, "ready")[1]], ["Gauntlet", "Ocean, 1986", "Ready to play"])
        self.assertEqual(L.big_glyph(bytes([1, 0, 0, 0, 0, 0, 0, 128]), 2)[0][:4], [True, True, False, False])

    def test_catalogue_and_counts(self) -> None:
        games = [dict(folder="A", badges="E", trainers="12"), dict(folder="A", badges="", trainers="3"),
                 dict(folder="_x", badges="E", trainers="9"), dict(folder="B", badges="BE", trainers="")]
        self.assertEqual(L.catalogue(games), (2, 3, 2, 15))
        self.assertEqual([L.count_at(141, f) for f in (0, 10, 19, 20, 99)], [0, 70, 133, 141, 141])

    def test_glow(self) -> None:
        self.assertEqual(L.glow(0), (L.GLOW_NEW[0], L.GLOW_UPD[0]))
        self.assertEqual(L.glow(4 * 7)[0], L.GLOW_NEW[7])
        self.assertEqual(L.glow(4 * 8)[0], L.GLOW_NEW[7])
        self.assertEqual(L.glow(4 * 15)[0], L.GLOW_NEW[0])
        self.assertEqual(L.glow(64), L.glow(0))

    def test_publisher(self) -> None:
        line = lambda p: L.publisher_line(dict(publisher=p))
        self.assertEqual(line("Mastertronic Added Dimension, 1986"), "Mastertronic, 1986")
        self.assertEqual(line("Electric Dreams, 1988"), "Electric, 1988")
        self.assertEqual(line("Ocean, 1986"), "Ocean, 1986")
        self.assertEqual(L.publisher_line(dict(publisher="Electric Dreams, 1988"), 20), "Electric Dreams 1988")
        self.assertEqual(L.publisher_line(dict(publisher="Hewson Consultants, 1986"), L.CARD_COLS), "Hewson, 1986")

    def test_missing(self) -> None:
        g = dict(targets=[[("a.tap", 3), ("b.tap", 2)], [("c.z80", 9)]])
        self.assertEqual(L.missing(g, [("A.TAP", 3)]), [("b.tap", 2)])          # a tie: the first
        self.assertEqual(L.missing(g, [("b.tap", 2)]), [("a.tap", 3)])
        self.assertEqual(L.missing(g, []), [("c.z80", 9)])                       # the fewest
        self.assertEqual(L.needs_lines(g, [("a.tap", 3)]), ["needs:", "b.tap"])

    def test_wrap_name(self) -> None:
        self.assertEqual(L.wrap_name("Cabal (1988)(Ocean)[128K].z80"), ["Cabal (1988)(Ocean)", "[128K].z80"])

    def test_handoff(self) -> None:
        b = L.nxcgame_bas("c:/nxc/F", '"F.nxc"')
        self.assertEqual(b[:8], b"PLUS3DOS")
        self.assertEqual(len(b), 128 + 3 + 8 + 3 + 7 + 1)
        self.assertEqual(b[127], sum(b[:127]) & 255)

    def test_loader_date(self) -> None:
        self.assertEqual(L.loader_date(b"xx126.11.30\0"), "26.11.30")
        self.assertEqual(L.loader_date(b"26.11.30 26.11.31\0"), "26.11.31")
        self.assertIsNone(L.loader_date(b"26.11.3"))


class TestCacheReference(unittest.TestCase):
    """tools/nxc_launcher.py's rules for LAUNCH.DAT."""
    LINES = ["Alpha\tAlpha\talpha.nxc\tSomebody, 1987\t1.0\t\t\t0\talpha.z80*100",
             "Delta\tDelta\tdelta.nxc\tSomebody, 1987\t1.0\t\t\t0\td1.tap*300;d2.tap*200|d.z80*50"]

    def games(self):
        data = ("\r\n".join([L.GAMES_MAGIC] + self.LINES) + "\r\n").encode()
        return data, L.read_games(data)

    def test_sum32(self) -> None:
        self.assertEqual(L.sum32(b""), 0)
        self.assertEqual(L.sum32(b"abc"), (97 + 195 + 294) << 16 | 294)
        self.assertEqual(L.sum32(b"\xff" * 300), ((255 * 300 * 301 // 2) & 0xFFFF) << 16 | (255 * 300) & 0xFFFF)

    def test_folders_key(self) -> None:
        self.assertEqual(L.folders_key([".", "..", "Alpha", "_games"]), L.folders_key(["Alpha", "_games"]))
        self.assertEqual(L.folders_key(["Alpha", "_games", "_cache"]), (1, L.sum32(b"Alpha\0")))   # (nxc's own: not)
        self.assertNotEqual(L.folders_key(["Alpha", "Bravo"]), L.folders_key(["Alpha", "Bravp"]))

    def test_key_match(self) -> None:
        data, games = self.games()
        states, lines = [(1, 0, 1), (0, 0, 2)], [g["line"] for g in games]
        blob = L.cache_bytes(L.games_key(data), L.folders_key(["Alpha", "Delta"]), states, lines)
        self.assertEqual(len(blob), 28 + 7 * 2)
        self.assertEqual(L.read_cache(blob, L.games_key(data), L.folders_key(["Alpha", "Delta"]), lines), states)

    def test_a_games_line(self) -> None:
        """Its whole line, its CRLF with it; the last without one as it is."""
        data, games = self.games()
        whole = data.split(b"\r\n")[1:-1]
        self.assertEqual([g["line"] for g in games], [L.sum32(x + b"\r\n") for x in whole])
        self.assertEqual(L.read_games(data[:-2])[-1]["line"], L.sum32(whole[-1]))

    def test_key_mismatch(self) -> None:
        data, games = self.games()
        gk, fk = L.games_key(data), L.folders_key(["Alpha", "Delta"])
        lines = [g["line"] for g in games]
        blob = L.cache_bytes(gk, fk, [(1, 0, 1), (0, 0, 2)], lines)
        self.assertEqual(L.read_cache(blob, gk, L.folders_key(["Alpha", "Delta", "Zulu"]), lines), [None] * 2)
        self.assertEqual(L.read_cache(blob, gk, L.folders_key(["Alpha", "Delte"]), lines), [None] * 2)
        other = data.replace(b"1987", b"1988", 1)               # the first game's line, the second's as it was
        now = [g["line"] for g in L.read_games(other)]
        self.assertEqual((len(other), now[0] == lines[0], now[1] == lines[1]), (len(data), False, True))
        self.assertEqual(L.read_cache(blob, L.games_key(other), fk, now), [None, (0, 0, 2)])
        self.assertEqual(L.read_cache(blob, L.games_key(other), (3, 9), [5] + lines + [6]), [None, (1, 0, 1), (0, 0, 2), None])
        self.assertEqual(L.read_cache(blob, L.games_key(other), fk, lines[::-1]), [None, (1, 0, 1)])   # (in its order)

    def test_damaged(self) -> None:
        data, games = self.games()
        gk, fk = L.games_key(data), L.folders_key(["Alpha", "Delta"])
        lines = [g["line"] for g in games]
        blob = L.cache_bytes(gk, fk, [(1, 0, 1), (0, 0, 2)], lines)
        flipped = bytearray(blob)
        flipped[25] ^= 1
        for bad in (None, b"", blob[:-1], blob[:20], bytes(flipped), b"NXCLDAT1" + blob[8:], blob + b"\0"):
            self.assertEqual(L.read_cache(bad, gk, fk, lines), [None] * 2)

    def test_the_pass_finds_a_file_added_and_one_removed(self) -> None:
        data, games = self.games()
        before = {"Alpha": [("alpha.z80", 100)], "Delta": [("d1.tap", 300)]}
        after = {"Alpha": [], "Delta": [("d1.tap", 300), ("D2.TAP", 200)]}
        cached = [L.state_of(g, before[g["folder"]]) for g in games]
        self.assertEqual(cached, [(1, 0, 1), (0, 0, 2)])
        shown, now = L.open_states(games, cached, after)
        self.assertEqual(shown, cached)                         # the list opens as the cache has it,
        self.assertEqual(now, [(0, 0, 1), (1, 0, 0)])           # then the pass puts both right
        shown, now = L.open_states(games, [None] * 2, after)
        self.assertEqual(shown, now)                            # with none, the scan's from the start
        shown, now = L.open_states(games, [None, cached[1]], after)
        self.assertEqual(shown, [now[0], cached[1]])            # with some, theirs, and the others' the scan's

    def test_state_of(self) -> None:
        _, games = self.games()
        delta = games[1]
        self.assertEqual(L.state_of(delta, []), (0, 1, 1))                # the single misses fewer
        self.assertEqual(L.state_of(delta, [("d1.tap", 300)]), (0, 0, 2))  # a tie: the first
        self.assertEqual(L.state_of(delta, [("d.z80", 50)]), (1, 1, 1))   # the single: ready, its one bit
        self.assertEqual(L.state_of({"targets": [[("x.sna", 49179)]]}, []), (0, 0, 0xFF))
        for files in ([], [("d1.tap", 300)], [("d1.tap", 300), ("d2.tap", 200)], [("d.z80", 50)]):
            r, t, mask = L.state_of(delta, files)
            self.assertEqual(bool(r), L.ready(delta, files))
            if not r:
                self.assertEqual([delta["targets"][t][k] for k in range(8) if mask >> k & 1], L.missing(delta, files))

    def test_enter_checks_the_folder(self) -> None:
        _, games = self.games()
        alpha = games[0]
        self.assertTrue(L.enter_plays(alpha, [("ALPHA.Z80", 100)]))
        self.assertFalse(L.enter_plays(alpha, []))              # gone since the cache was written


if __name__ == "__main__":
    unittest.main()
