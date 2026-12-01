"""firmware/nxc.asm, the NXC Games launcher (c:/dot/NXC, `.nxc`), on the Z80 harness (tests/nxc_harness.py), against
tools/nxc_launcher.py's rules and tools/nxc.py's decoding: the list and its order, the ready rule, paging, the letter
jump, all mode and what a game not ready needs, NEW and UPDATED, the loader's date, the info page, the hand-off file
and %G, the pictures (an offset into the game file, and the patch's own SCR1 behind the keyed check, a set's too), the
texts cut to fit, only solid colours outside the picture, the scan's cache (c:/nxc/LAUNCH.DAT), and BASIC's memory,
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
import launcher_art  # noqa: E402
from install_harness import Card  # noqa: E402

HAVE = shutil.which("sjasmplus") is not None and nh.z80 is not None
VEC = HERE / "vectors" / "launcher"
SET = HERE / "vectors"
LIME, IVORY, DIM, RED, DARK, BLACK = 0xBC, 0xFF, 0x70, 0xE8, 0x24, 0x00
SOLID = {BLACK, LIME, IVORY, DIM, RED, DARK}
PIC = (158, 60, 160, 120)                       # the picture: x, y, width, height
LIST_X, LIST_Y, ROW_H, ROWS = 10, 59, 11, 15
INFO_X, INFO_Y = 158, 185
G_READY, G_NEW, G_UPDATED = 1, 2, 4


def font() -> dict[bytes, str]:
    """install_art.asm's font, and launcher_art.asm's ellipsis, by each glyph's 8 column bytes."""
    text = (ROOT / "firmware" / "install_art.asm").read_text()
    body = text.split("art_font:")[1].split("\n\n")[0]
    data = bytes(int(v, 16) for v in re.findall(r"\$([0-9a-f]{2})", body))
    out = {data[i * 8:i * 8 + 8]: chr(32 + i) for i in range(95)}
    art = (ROOT / "firmware" / "launcher_art.asm").read_text()
    ell = art.split("icon_ellipsis:")[1].split("\n\n")[0]
    out[bytes(int(v, 16) for v in re.findall(r"\$([0-9a-f]{2})", ell))] = L.ELLIPSIS
    return out


FONT = font()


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
        """A card: c:/dot/NEXCLASH, c:/tmp, c:/nxc/_games/GAMES.TXT of the lines given, and files {path: bytes}."""
        root = self.tmp / "card"
        (root / "dot").mkdir(parents=True)
        (root / "tmp").mkdir()
        (root / "nxc" / "_games").mkdir(parents=True)
        if loader:
            shutil.copy(ROOT / "sdcard" / "dot" / "NEXCLASH", root / "dot" / "NEXCLASH")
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
        machine = nh.Launcher(self.binary, self.symbols, Card(root), steps=steps, **kw).start(argument)
        if clean:
            self.assertEqual(machine.clean(), [])
        if os.environ.get("NXC_SCREENS"):
            for i, rows in enumerate(machine.shots):
                save_png(Path(os.environ["NXC_SCREENS"]) / ("%s-%02d.png" % (self.id().split(".")[-1], i)), rows)
        return machine

    def flags(self, machine: nh.Launcher, count: int) -> list[int]:
        """Each game's flags in game_tab, in the dot command's 8K, which keeps them after the run."""
        at = self.symbols["game_tab"]
        return [machine.m.memory[at + 4 * i + 3] for i in range(count)]


class TestBuild(Base):
    def test_it_is_its_source(self) -> None:
        """sdcard/dot/NXC is what the one sjasmplus command makes of firmware/nxc.asm, byte for byte."""
        self.assertEqual((ROOT / "sdcard" / "dot" / "NXC").read_bytes(), self.binary)

    def test_its_layout(self) -> None:
        """The stub's 8K; part 1, the launcher, 32K for 0x8000-0xFFFF ending in its tag; part 2, the network, 8K for
        0x6000 ending in its own."""
        self.assertEqual(len(self.binary), 8192 + 32768 + 8192)
        self.assertEqual(self.binary[8192 + 32768 - 4:8192 + 32768], b"NXL1")
        self.assertEqual(self.binary[-4:], b"NXN1")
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
        self.assertEqual(set(opened), {"NEXCLASH", "GAMES.TXT", "NEWS.TXT", "LAUNCH.DAT"})   # (the cache: read, written)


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
        self.assertEqual(read(m.shots[1], 216, 38, 12), "of 40 ready")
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
        steps = [("wait", 10), ("key", "m"), ("key", "c"), ("key", "z"), ("key", "caps+i"), ("key", "space")]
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
        steps = [("wait", 10), ("key", "0"), ("key", "6"), ("wait", 5), ("key", "0"), ("key", "space")]
        m = self.run_it(root, steps)
        self.assertEqual(m.var("view_n", at=1), 4)
        self.assertEqual(m.var("view_n", at=2), 12)
        self.assertEqual(m.var("cursor", at=2), 0)                         # the same game
        rows = m.shots[3]
        self.assertEqual(m.var("cursor", at=3), 1)
        missing = games[1]
        self.assertFalse(L.ready(missing, []))
        want = L.needs_lines(missing)
        self.assertEqual([read(rows, INFO_X, INFO_Y + 9 * k, 20) for k in range(len(want))], want)
        self.assertEqual(read(rows, 158 + (160 - 56) // 2, 116, 7), "no game")
        self.assertEqual({rows[y][9] for y in range(LIST_Y + ROW_H, LIST_Y + ROW_H + 8)}, {LIME})   # the bar on it
        self.assertEqual(m.var("view_n", at=5), 4)                         # 0 again: only the ready
        self.assertEqual(m.var("cursor", at=5), 1)                         # the next ready one after it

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
            want = L.needs_lines(g, there)
            rows = m.shots[3 + k]
            self.assertEqual(m.var("cursor", at=3 + k), k)
            self.assertEqual([read(rows, INFO_X, INFO_Y + 9 * r, 20) for r in range(len(want))], want, g["title"])
            self.assertEqual(read(rows, INFO_X, INFO_Y + 9 * len(want), 20), "")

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
        self.assertEqual(read(rows, 318 - 26 + 1, INFO_Y + 29, 3), "NEW")
        mark = bytes(sum(1 << r for r in range(8) if rows[LIST_Y + ROW_H + r][140 + c] == BLACK) for c in range(8))
        self.assertEqual(mark, launcher_art.icon_bytes(launcher_art.ICONS["icon_new"]))     # black on the bar
        self.assertEqual({rows[LIST_Y + 2 * ROW_H + 3][c] for c in range(141, 147)} & {IVORY}, {IVORY})   # U, ivory


class TestTexts(Base):
    def test_the_release_cut_to_fit(self) -> None:
        """Every title of the release's index in the list, in all mode, page after page, and what each first game of a
        page needs, under its frame or in it, as tools/nxc_launcher.py cuts them; no game files, so none is ready."""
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
            need = L.needs_lines(g)
            if len(need) <= 5:
                got = [read(rows, INFO_X, INFO_Y + 9 * k, 20) for k in range(len(need))]
            else:
                got = [read(rows, INFO_X, 62 + 10 * k, 20) for k in range(min(len(need), 12))]
                need = need[:12]
                self.assertEqual(read(rows, INFO_X, INFO_Y, 20), L.title_lines(g)[0])
                self.assertEqual(read(rows, INFO_X, INFO_Y + 19, 20), L.publisher_line(g))
            self.assertEqual(got, need, g["title"])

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
        self.assertEqual(lines, ["The Quite Remarkably", "Long Title of a Game"])
        self.assertEqual([read(rows, INFO_X, INFO_Y + 9 * k, 20) for k in range(2)], lines)
        self.assertEqual(read(rows, INFO_X, INFO_Y + 19, 20), "Mastertronic, 1986")
        self.assertEqual(read(rows, INFO_X, INFO_Y + 29, 9), "v12345678")
        self.assertEqual(read(rows, 318 - 26 + 1, INFO_Y + 29, 3), "UPD")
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
        for arg, said in (("update", "Not yet: a later release\n"),
                          ("UPDATE", "Not yet: a later release\n"), ("nonsense", None), ("info more", None)):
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
        self.assertEqual(read(rows, 64, 236, 24), "Press any key to go back")

    def test_i_in_the_launcher(self) -> None:
        root = TestEnd.one(self)[0]
        m = self.run_it(root, [("wait", 10), ("key", "i"), ("wait", 10), ("key", "x"), ("wait", 10), ("key", "space")])
        self.check_page(m.shots[2])
        self.assertEqual(read(m.shots[4], 8, 234, 37), "ENTER play  0 all  I info  BREAK menu")
        self.assertEqual(m.integer_vars, {6: 0})

    def test_dot_nxc_info(self) -> None:
        root = TestEnd.one(self)[0]
        m = self.run_it(root, [("wait", 10), ("key", "q")], argument="info")
        self.check_page(m.shots[1])
        self.assertEqual(m.integer_vars, {6: 0})
        self.assertNotIn(("0x9a", "GAMES.TXT"), m.calls)


class TestScreen(Base):
    def test_the_footer_and_the_loader_date(self) -> None:
        root = TestEnd.one(self)[0]
        m = self.run_it(root, [("wait", 10), ("key", "space")])
        rows = m.shots[1]
        date = L.loader_date((ROOT / "sdcard" / "dot" / "NEXCLASH").read_bytes())
        self.assertRegex(date, r"^\d\d\.\d\d\.\d\d$")              # (the loader's own: 26.12.02 now)
        self.assertEqual(read(rows, 8, 234, 37), "ENTER play  0 all  I info  BREAK menu")
        self.assertEqual(read(rows, 8, 245, 28), "A-Z jump  6 7 move  5 8 page")
        self.assertEqual(read(rows, 312 - 64, 245, 8), date)
        shutil.rmtree(self.tmp / "card")
        root = self.card([games_line("A", "A", "a.z80*1")], loader=False)
        m = self.run_it(root, [("wait", 10), ("key", "space")])
        self.assertEqual(read(m.shots[1], 248, 245, 8), "")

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

    def one(self, patch_name, files, screen):
        line = games_line("Vector", "Vec", ";".join("%s*%d" % (n, len(d)) for n, d in files), name="v.nxc",
                          screen=screen)
        all_files = {"nxc/Vec/v.nxc": (VEC / patch_name).read_bytes()}
        all_files.update({"nxc/Vec/" + n: d for n, d in files})
        return self.card([line], all_files)

    def test_nex_one_file(self) -> None:
        game = (VEC / "launcher_game.z80").read_bytes()
        root = self.one("launcher_nex.nxc", [("launcher_game.z80", game)], "nex")
        m = self.run_it(root, [("wait", 60), ("key", "space")])
        want = self.scr1((VEC / "launcher_nex.nxc").read_bytes(), game)
        self.assertEqual(self.screen_page(m), want)
        self.assertEqual(self.picture_of(m), L.picture(want))

    def test_nex_a_set(self) -> None:
        a, b = (SET / "tapeset_a.tap").read_bytes(), (SET / "tapeset_b.tzx").read_bytes()
        root = self.one("launcher_set.nxc", [("tapeset_a.tap", a), ("tapeset_b.tzx", b)], "nex")
        m = self.run_it(root, [("wait", 60), ("key", "space")])
        want = self.scr1((VEC / "launcher_set.nxc").read_bytes(), nxc.FileSet([a, b], [nxc.KIND_TAP, nxc.KIND_TZX]))
        self.assertEqual(self.picture_of(m), L.picture(want))

    def test_an_offset_into_the_game_file(self) -> None:
        game = (VEC / "launcher_game.z80").read_bytes()
        root = self.one("launcher_off.nxc", [("MY GAME.Z80", game)], "1000")      # found by its length
        m = self.run_it(root, [("wait", 40), ("key", "space")])
        self.assertEqual(self.picture_of(m), L.picture(game[1000:1000 + 6912]))

    def test_a_wrong_file_gives_no_picture(self) -> None:
        """A file of the listed length that does not open the patch: the placeholder, nothing decoded."""
        game = bytearray((VEC / "launcher_game.z80").read_bytes())
        game[5000] ^= 1
        root = self.one("launcher_nex.nxc", [("launcher_game.z80", bytes(game))], "nex")
        m = self.run_it(root, [("wait", 60), ("key", "space")])
        rows = m.shots[-1]
        self.assertEqual(read(rows, 158 + 40, 116, 10), "no picture")

    def test_a_damaged_patch_gives_no_picture(self) -> None:
        game = (VEC / "launcher_game.z80").read_bytes()
        root = self.one("launcher_nex.nxc", [("launcher_game.z80", game)], "nex")
        p = root / "nxc" / "Vec" / "v.nxc"
        d = bytearray(p.read_bytes())
        d[-10] ^= 0x40                                       # in SCR1's stream: the check fails before it is decoded
        p.write_bytes(bytes(d))
        m = self.run_it(root, [("wait", 60), ("key", "space")])
        self.assertEqual(read(m.shots[-1], 158 + 40, 116, 10), "no picture")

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
        return L.cache_bytes(L.games_key(data), L.folders_key(folders), states), games, states

    def looked_at(self, m: nh.Launcher, before: bool = True) -> list[str]:
        """The folders opened before the list was there to see (or after)."""
        calls = m.calls[:m.first_look] if before else m.calls[m.first_look:]
        return [n for f, n in calls if f == "0xa3"]

    def cache_opens(self, m: nh.Launcher) -> int:
        return sum(1 for f, n in m.calls if f == "0x9a" and n == "LAUNCH.DAT")

    def flags_at(self, m: nh.Launcher, count: int, at: int) -> list[int]:
        base = self.symbols["game_tab"]
        return [m.mems[at][base + 4 * i + 3] & G_READY for i in range(count)]

    def cursor_game(self, m: nh.Launcher, at: int = -1) -> int:
        """The cursor's game at shot `at`: VIEW's entry at the cursor."""
        place = self.symbols["VIEW"] + 2 * m.var("cursor", at=at)
        return int.from_bytes(m.mems[at][place:place + 2], "little")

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
        m = self.run_it(root, [("wait", 60), ("key", "space")], gap=1)
        _, games, _ = self.expected(root)
        self.assertEqual(self.looked_at(m), ["nxc"])
        self.assertEqual(self.flags_at(m, 6, 0), [1, 0, 1, 0, 1, 0])
        self.assertEqual(m.var("ready_count", at=0), 3)
        self.assertTrue({g["folder"] for g in games if g["folder"] != "Foxtrot"} <= set(self.looked_at(m, False)))
        self.assertEqual(self.cache_opens(m), 1)               # read, not written
        self.assertEqual((root / "nxc" / "LAUNCH.DAT").read_bytes(), first)

    def test_not_used_when_not_the_cards(self) -> None:
        """GAMES.TXT changed (same length), a folder added or renamed, or the file cut, damaged or of another
        format: every folder is looked at before the list, and the cache written again as it should be."""
        def games_changed(root):
            p = root / "nxc" / "_games" / "GAMES.TXT"
            p.write_bytes(p.read_bytes().replace(b"Somebody, 1987", b"Somebody, 1988", 1))

        def cut(root):
            p = root / "nxc" / "LAUNCH.DAT"
            p.write_bytes(p.read_bytes()[:-1])

        def flipped(root):
            p = root / "nxc" / "LAUNCH.DAT"
            data = bytearray(p.read_bytes())
            data[24 + 3 * 1] ^= 1                              # Bravo ready, and the sum not
            p.write_bytes(bytes(data))

        def magic(root):
            p = root / "nxc" / "LAUNCH.DAT"
            p.write_bytes(b"NXCLDAT2" + p.read_bytes()[8:])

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

    def test_the_pass_behind_the_list(self) -> None:
        """A game file added and one removed between opens: the list opens as the cache has it, then the pass puts
        both right, the cursor kept on its game, and writes the cache again; the screen then is the one a full scan
        gives."""
        root = self.setup_card()
        self.run_it(root, [("wait", 10), ("key", "space")])
        (root / "nxc" / "Bravo" / "bravo.z80").write_bytes(bytes(110))     # Bravo ready now, above the cursor
        (root / "nxc" / "Delta" / "d2.tap").write_bytes(self.TAP_B)        # Delta too
        (root / "nxc" / "Echo" / "echo.z80").unlink()                       # Echo not
        m = self.run_it(root, [("key", "6"), ("wait", 90), ("key", "space")], gap=1)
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
        full = self.run_it(fresh, [("key", "6"), ("key", "6"), ("wait", 90), ("key", "space")], gap=1)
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


class TestReference(unittest.TestCase):
    """tools/nxc_launcher.py's own rules, by example."""

    def test_shorten(self) -> None:
        self.assertEqual(L.shorten("Altered Beast (128K)", 16), "Altered Beast")
        self.assertEqual(L.shorten("Cauldron II: The Pumpkin Strikes Back", 16), "Cauldron II\x7f")
        self.assertEqual(L.shorten("Supercalifragilisticexpialidocious", 10), "Supercali\x7f")
        self.assertEqual(L.shorten("Short", 16), "Short")

    def test_publisher(self) -> None:
        line = lambda p: L.publisher_line(dict(publisher=p))
        self.assertEqual(line("Mastertronic Added Dimension, 1986"), "Mastertronic, 1986")
        self.assertEqual(line("Electric Dreams, 1988"), "Electric Dreams 1988")
        self.assertEqual(line("Ocean, 1986"), "Ocean, 1986")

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
        self.assertEqual(L.folders_key(["Alpha", "_games"]), (2, L.sum32(b"Alpha\0_games\0")))
        self.assertNotEqual(L.folders_key(["Alpha", "Bravo"]), L.folders_key(["Alpha", "Bravp"]))

    def test_key_match(self) -> None:
        data, games = self.games()
        states = [(1, 0, 1), (0, 0, 2)]
        blob = L.cache_bytes(L.games_key(data), L.folders_key(["Alpha", "Delta"]), states)
        self.assertEqual(len(blob), 28 + 3 * 2)
        self.assertEqual(L.read_cache(blob, L.games_key(data), L.folders_key(["Alpha", "Delta"]), 2), states)

    def test_key_mismatch(self) -> None:
        data, games = self.games()
        gk, fk = L.games_key(data), L.folders_key(["Alpha", "Delta"])
        blob = L.cache_bytes(gk, fk, [(1, 0, 1), (0, 0, 2)])
        other = data.replace(b"1987", b"1988", 1)
        self.assertEqual(len(other), len(data))
        self.assertIsNone(L.read_cache(blob, L.games_key(other), fk, 2))
        self.assertIsNone(L.read_cache(blob, gk, L.folders_key(["Alpha", "Delta", "Zulu"]), 2))
        self.assertIsNone(L.read_cache(blob, gk, L.folders_key(["Alpha", "Delte"]), 2))
        self.assertIsNone(L.read_cache(blob, gk, fk, 3))

    def test_damaged(self) -> None:
        data, games = self.games()
        gk, fk = L.games_key(data), L.folders_key(["Alpha", "Delta"])
        blob = L.cache_bytes(gk, fk, [(1, 0, 1), (0, 0, 2)])
        flipped = bytearray(blob)
        flipped[25] ^= 1
        for bad in (None, b"", blob[:-1], blob[:20], bytes(flipped), b"NXCLDAT2" + blob[8:], blob + b"\0"):
            self.assertIsNone(L.read_cache(bad, gk, fk, 2))

    def test_the_pass_finds_a_file_added_and_one_removed(self) -> None:
        data, games = self.games()
        before = {"Alpha": [("alpha.z80", 100)], "Delta": [("d1.tap", 300)]}
        after = {"Alpha": [], "Delta": [("d1.tap", 300), ("D2.TAP", 200)]}
        cached = [L.state_of(g, before[g["folder"]]) for g in games]
        self.assertEqual(cached, [(1, 0, 1), (0, 0, 2)])
        shown, now = L.open_states(games, cached, after)
        self.assertEqual(shown, cached)                         # the list opens as the cache has it,
        self.assertEqual(now, [(0, 0, 1), (1, 0, 0)])           # then the pass puts both right
        shown, now = L.open_states(games, None, after)
        self.assertEqual(shown, now)                            # with none, the scan's from the start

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
