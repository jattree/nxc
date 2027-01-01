"""The list's touches on the Z80 harness. The glide and the glint (firmware/launch_touch.asm, launch_touch0.asm): the
lime bar glides from row to row while the cursor itself moves at once, a held key scrolls as fast as it did and a page
snaps; the glint that runs along the header's rule now and then touches nothing but the rule, which it leaves as it
was. Favourites, recently played and the four views, and the detail card (firmware/launch_det.asm, part 10): each as
tools/nxc_launcher.py has it."""
from __future__ import annotations

import struct
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_nxc_launcher as TL  # noqa: E402

L, read, games_line = TL.L, TL.read, TL.games_line

LIME, BLACK, IVORY = TL.LIME, TL.BLACK, TL.IVORY
PALE = 0xDD
LIST_Y, ROW_H = TL.LIST_Y, TL.ROW_H
BAR_COL = 9                                       # a column of the bar (BAR_X is 8) left of the titles
RULE_X, RULE_W, RULE_Y = 16, 288, 52
REPEAT_DELAY, REPEAT_RATE = 18, 3
MARK_X = 140                                      # NEW's mark; a favourite's is the 8 columns before it
ICON_FAV = (0x0E, 0x1F, 0x3F, 0x7E, 0x7E, 0x3F, 0x1F, 0x0E)
COUNT_RIGHT, OF_Y = 304, 38                       # the count's words, right to this column
KEYS1_Y, KEYS2_Y = TL.KEYS1_Y, TL.KEYS2_Y
FAVS, RECENT = "nxc/_games/FAVS.TXT", "nxc/_games/RECENT.TXT"
PATCHES = TL.ROOT / "patches"


def bar_rows(rows) -> list[int]:
    """The screen rows the lime bar covers, in the bar's column."""
    return [y for y in range(LIST_Y - 1, LIST_Y - 1 + TL.ROWS * ROW_H) if rows[y][BAR_COL] == LIME]


class TestGlide(TL.Base):
    def card20(self) -> Path:
        lines, files = TL.TestList.many(self, 20)
        return self.card(lines, files)

    def test_the_bar_glides_to_the_next_row(self) -> None:
        """6: the cursor on row 1 at once; the bar on its way in the frames after (part of rows 0 and 1, ten rows of it),
        then on row 1 alone; never back."""
        m = self.run_it(self.card20(), [("wait", 20), ("key", "6", 1)] + [("wait", 1)] * 8 + [("key", "space")],
                        gap=0)
        self.assertEqual(m.var("cursor", at=2), 1)
        tops = []
        for k in range(2, 10):
            covered = bar_rows(m.shots[k])
            if covered == list(range(covered[0], covered[0] + ROW_H)):     # (a picture taken between two rows' drawing
                tops.append(covered[0])                                    # shows the step half made: passed over)
        start, end = LIST_Y - 1, LIST_Y - 1 + ROW_H
        self.assertTrue(any(start < t < end for t in tops), tops)          # on its way
        self.assertEqual(tops[-1], end)                                    # there
        self.assertEqual(tops, sorted(tops))                               # never back
        self.assertEqual(m.var("bar_y", 1, at=-2), end)

    def test_it_glides_while_the_key_is_still_down(self) -> None:
        """6 held 8 frames, as a tap is: the bar is on the next row before the key is let go (the glide does not wait
        for it)."""
        m = self.run_it(self.card20(), [("wait", 20), ("key", "6", 8), ("wait", 1), ("key", "space")], gap=0)
        self.assertEqual(m.var("cursor", at=2), 1)
        self.assertEqual(bar_rows(m.shots[2]), list(range(LIST_Y - 1 + ROW_H, LIST_Y - 1 + 2 * ROW_H)))

    def test_the_text_under_the_bar_is_black_and_ivory_elsewhere(self) -> None:
        """Half way: the titles' pixels black inside the bar, ivory outside it, in the same glyphs."""
        m = self.run_it(self.card20(), [("wait", 20), ("key", "6", 1), ("wait", 1), ("wait", 1), ("key", "space")],
                        gap=0)
        for k in (2, 3):
            rows = m.shots[k]
            covered = set(bar_rows(rows))
            if len(covered & set(range(LIST_Y - 1, LIST_Y - 1 + ROW_H))) in (0, ROW_H):
                continue                                                   # (not split in this frame)
            for y in range(LIST_Y - 1, LIST_Y - 1 + 2 * ROW_H):
                seen = {rows[y][x] for x in range(TL.LIST_X, TL.LIST_X + 120)}
                self.assertTrue(seen <= ({LIME, BLACK} if y in covered else {BLACK, IVORY}), (k, y, seen))

    def test_a_held_key_scrolls_as_fast_as_before(self) -> None:
        """6 held: the cursor moves once, then every REPEAT_RATE frames after REPEAT_DELAY, as next-release's launcher
        does (measured there the same way: 5 rows for 30 frames held, 15 for 60); the bar on the cursor's row a few
        frames after the key is let go."""
        root = self.card20()
        for hold, rows in ((30, 5), (60, 15)):
            with self.subTest(hold=hold):
                steps = [("wait", 20)] + [("key", "6", hold)] + [("wait", 1)] * 6 + [("key", "space")]
                m = self.run_it(root, steps, gap=0)
                moved = m.var("cursor", at=2)
                self.assertEqual(moved, rows)
                self.assertEqual(moved, 1 + (hold - 1 - REPEAT_DELAY) // REPEAT_RATE + 1)
                top = m.var("top", at=-2)
                self.assertEqual(bar_rows(m.shots[-2])[0], LIST_Y - 1 + (moved - top) * ROW_H)

    def test_a_page_snaps(self) -> None:
        """8: the next page drawn whole with the bar on the cursor's row: no bar anywhere between."""
        m = self.run_it(self.card20(), [("wait", 20), ("key", "8", 1)] + [("wait", 1)] * 4 + [("key", "space")],
                        gap=0)
        cursor, top = m.var("cursor", at=2), m.var("top", at=2)
        want = list(range(LIST_Y - 1 + (cursor - top) * ROW_H, LIST_Y - 1 + (cursor - top + 1) * ROW_H))
        self.assertEqual(m.var("bar_y", 1, at=2), want[0])                 # snapped
        for k in range(2, 7):
            self.assertIn(bar_rows(m.shots[k]), ([], want), k)            # (none while the page is drawn)
        self.assertEqual(bar_rows(m.shots[6]), want)


class TestGlint(TL.Base):
    def test_the_glint_runs_along_the_rule_and_nowhere_else(self) -> None:
        """Left alone, the rule shows the glint (cream at its middle, a pale lime either side) on its two rows, moving
        right, and puts itself back to lime; no other pixel of the header or the list changes meanwhile."""
        lines, files = TL.TestList.many(self, 12)
        root = self.card(lines, files)
        steps = [("wait", 280)] + [("wait", 2)] * 60 + [("key", "space")]
        m = self.run_it(root, steps, gap=0)
        base = m.shots[1]
        lefts = []
        for rows in m.shots[1:-1]:
            for y in (RULE_Y, RULE_Y + 1):
                xs = [x for x in range(320) if rows[y][x] in (IVORY, PALE)]
                if xs:
                    self.assertTrue(RULE_X <= xs[0] and xs[-1] < RULE_X + RULE_W, xs)
                    if y == RULE_Y:
                        lefts.append(xs[0])
            for y in list(range(0, RULE_Y)) + list(range(RULE_Y + 2, LIST_Y + TL.ROWS * ROW_H)):
                self.assertEqual(rows[y][:150], base[y][:150], y)        # the header's left and the list as they were
        self.assertGreater(len(lefts), 5)
        self.assertEqual(lefts, sorted(lefts))
        end = m.shots[-1]
        self.assertEqual({end[y][x] for y in (RULE_Y, RULE_Y + 1) for x in range(RULE_X, RULE_X + RULE_W)}, {LIME})


def heart(rows, row, fg, bg) -> bool:
    """A favourite's mark on the list's row: the heart, fg on bg."""
    y = LIST_Y + row * ROW_H
    return all(rows[y + r][MARK_X - 8 + c] == (fg if ICON_FAV[c] >> r & 1 else bg) for c in range(8) for r in range(8))


def lines(*keys) -> bytes:
    return b"".join(k + b"\r\n" for k in keys)


class Views(TL.Base):
    def games(self, n=5, ready_every=1, files=None):
        rows, data = TL.TestList.many(self, n, ready_every)
        data.update(files or {})
        root = self.card(rows, data)
        return root, L.read_games((root / "nxc" / "_games" / "GAMES.TXT").read_bytes())

    def key(self, games, i) -> bytes:
        return L.game_key(games[i]).encode("latin-1")

    def file(self, root, name):
        p = root / name
        return p.read_bytes() if p.exists() else None

    def favs_of(self, m, at, n) -> list[int]:
        return [i for i in range(n) if m.entry(i, at)[3] & 16]

    def view(self, m, at) -> list[int]:
        return [int.from_bytes(m.entry(i, at)[6:8], "little") for i in range(m.var("view_n", at=at))]

    def count_word(self, rows, word) -> str:
        return read(rows, COUNT_RIGHT - 8 * len(word), OF_Y, len(word))


class TestFavourites(Views):
    def test_f_marks_a_game_and_writes_the_file(self) -> None:
        """F: the cursor's game a favourite, its heart drawn (black on the bar, lime off it), its title cut a column
        shorter, FAVS.TXT written as favs_bytes; F again, not one. The next run reads them back."""
        root, games = self.games()
        steps = [("wait", 10), ("key", "f"), ("wait", 10), ("key", "6"), ("key", "6"), ("wait", 10), ("key", "f"),
                 ("wait", 10), ("key", "6"), ("wait", 10), ("key", "space")]
        m = self.run_it(root, steps)
        self.assertEqual(self.favs_of(m, 1, 5), [])
        self.assertEqual(self.favs_of(m, 3, 5), [0])
        self.assertTrue(heart(m.shots[3], 0, BLACK, LIME))                 # on the bar
        self.assertTrue(heart(m.shots[8], 2, BLACK, LIME))
        self.assertTrue(heart(m.shots[10], 0, LIME, BLACK))                # off it
        self.assertTrue(heart(m.shots[10], 2, LIME, BLACK))
        self.assertFalse(heart(m.shots[10], 1, LIME, BLACK))
        self.assertEqual(read(m.shots[10], TL.LIST_X, LIST_Y, 15), L.list_title(games[0], fav=True))
        self.assertEqual(self.file(root, FAVS), L.favs_bytes(games, [0, 2]))
        self.assertEqual(L.read_list(self.file(root, FAVS), L.FAVS_MAGIC, games), ([0, 2], 0))
        self.assertFalse((root / "nxc" / "_games" / "FAVS.NEW").exists())
        m = self.run_it(root, [("wait", 10), ("key", "f"), ("wait", 10), ("key", "space")])
        self.assertEqual(self.favs_of(m, 1, 5), [0, 2])                    # read at the open
        self.assertEqual(self.favs_of(m, 3, 5), [2])
        self.assertEqual(self.file(root, FAVS), L.favs_bytes(games, [2]))

    def test_it_waits_while_an_answer_comes_in(self) -> None:
        """F while an answer comes in over Wi-Fi (upd_rx, 30 frames of it here): the update's task has its turns
        first (idle), and FAVS.TXT is written only once the answer is in."""
        root, games = self.games()
        state = {"set": None, "calls": None, "written": None}
        frames = lambda launcher: int.from_bytes(launcher.m.memory[self.symbols["frames"]:self.symbols["frames"] + 2],
                                                 "little")

        def tick(launcher):
            now = frames(launcher)
            if state["set"] is None:
                if launcher.key_now and launcher.key_now[0] == "key" and launcher.key_now[1] == "f":
                    launcher.m.memory[self.symbols["upd_rx"]] = 1
                    state["set"], state["calls"] = now, len(launcher.calls)
                return
            if now - state["set"] >= 30:
                launcher.m.memory[self.symbols["upd_rx"]] = 0
            if state["written"] is None and any(f == "0x9a" and n.endswith("FAVS.NEW")
                                                for f, n in launcher.calls[state["calls"]:]):
                state["written"] = now - state["set"]

        m = TL.nh.Launcher(self.binary, self.symbols, TL.Card(root),
                           steps=[("wait", 10), ("key", "f"), ("wait", 50), ("key", "space")])
        m.trap(self.symbols["glint_tick"], tick)
        m.start(None)
        self.assertEqual(m.clean(), [])
        self.assertIsNotNone(state["set"])
        self.assertGreaterEqual(state["written"], 30, state)
        self.assertEqual(self.file(root, FAVS), L.favs_bytes(games, [0]))

    def test_a_long_title_with_both_marks(self) -> None:
        """A favourite's title is cut to clear its heart, with NEW's mark after it or not, as list_title cuts it."""
        title = "The Quite Remarkably Long Title"
        line = games_line(title, "Long", "long.z80*10")
        root = self.card([line], {"nxc/Long/long.z80": bytes(10)}, news=b"N Long\r\n")
        games = L.read_games((root / "nxc" / "_games" / "GAMES.TXT").read_bytes())
        (root / FAVS).write_bytes(L.favs_bytes(games, [0]))
        m = self.run_it(root, [("wait", 10), ("key", "6"), ("wait", 10), ("key", "space")])
        self.assertEqual(read(m.shots[1], TL.LIST_X, LIST_Y, 15), L.list_title(games[0], True, fav=True))
        self.assertTrue(heart(m.shots[1], 0, BLACK, LIME))

    def test_the_favourites_view(self) -> None:
        """FAVS.TXT read at the open: a game gone, a game twice, a line of nothing: passed over. 0 0: the favourites,
        in the list's order, counted; F there takes the game off at once, the cursor on the next one; the last, on
        the one before; none left, the view's two lines. The file written without the game gone."""
        root, games = self.games(6)
        (root / FAVS).write_bytes(lines(L.FAVS_MAGIC, self.key(games, 3), b"Gone\tGone.nxc", self.key(games, 1),
                                        self.key(games, 3), b"junk", self.key(games, 4)))
        steps = [("wait", 10), ("key", "0"), ("key", "0"), ("wait", 10), ("key", "f"), ("wait", 10), ("key", "6"),
                 ("wait", 10), ("key", "f"), ("wait", 10), ("key", "f"), ("wait", 10), ("key", "space")]
        m = self.run_it(root, steps)
        self.assertEqual(self.favs_of(m, 1, 6), [1, 3, 4])
        self.assertEqual(m.var("all_mode", 1, at=4), 2)
        self.assertEqual(self.view(m, 4), [1, 3, 4])
        rows = m.shots[4]
        self.assertEqual([read(rows, TL.LIST_X, LIST_Y + ROW_H * r, 15) for r in range(3)],
                         [L.list_title(games[i], fav=True) for i in (1, 3, 4)])
        self.assertEqual(self.count_word(rows, "favourites"), "favourites")
        self.assertEqual(read(rows, 8, KEYS1_Y, 37), "ENTER play 0 recent F fav BREAK menu")
        self.assertEqual((self.view(m, 6), m.var("cursor", at=6)), ([3, 4], 0))      # the next one
        self.assertEqual((self.view(m, 8), m.var("cursor", at=8)), ([3, 4], 1))
        self.assertEqual((self.view(m, 10), m.var("cursor", at=10)), ([3], 0))       # the last: the one before
        self.assertEqual(self.view(m, 12), [])
        rows = m.shots[12]
        self.assertEqual(read(rows, TL.LIST_X, LIST_Y, 17), "No favourites yet")
        self.assertEqual(read(rows, TL.LIST_X, LIST_Y + ROW_H, 17), "F marks a game.")
        self.assertEqual(bar_rows(rows), [])
        self.assertEqual(self.file(root, FAVS), L.favs_bytes(games, []))
        self.assertEqual(self.file(root, RECENT), L.recent_bytes(games, [], 2))      # the view, for the next run

    def test_a_patch_renamed_by_an_update(self) -> None:
        """A line whose patch is no longer there by that name: the one game of its folder, a favourite and recently
        played as before; a folder with two patches, or none: passed over. The next write has the new names."""
        titles = ("Alone", "Pair One", "Pair Two", "Other")
        folders = ("Alone", "Pair", "Pair", "Other")
        rows = [games_line(t, f, "g%d.z80*%d" % (i, 10 + i), name=t + ".nxc")
                for i, (t, f) in enumerate(zip(titles, folders))]
        root = self.card(rows, {"nxc/%s/g%d.z80" % (f, i): bytes(10 + i) for i, f in enumerate(folders)})
        games = L.read_games((root / "nxc" / "_games" / "GAMES.TXT").read_bytes())
        at = {g["title"]: i for i, g in enumerate(games)}
        old = (b"Pair\tGone.nxc", b"Alone\tOld name.nxc", b"Pair\tPair Two.nxc", b"Nowhere\tOld name.nxc")
        (root / FAVS).write_bytes(lines(L.FAVS_MAGIC, *old))
        (root / RECENT).write_bytes(lines(L.RECENT_MAGIC, b"view 1", b"Other\tBefore.nxc", *old))
        want = [at["Alone"], at["Pair Two"]]
        self.assertEqual(L.read_list((root / FAVS).read_bytes(), L.FAVS_MAGIC, games), (want, 0))
        self.assertEqual(L.read_list((root / RECENT).read_bytes(), L.RECENT_MAGIC, games, True),
                         ([at["Other"]] + want, 1))
        m = self.run_it(root, [("wait", 10), ("key", "0"), ("wait", 10), ("key", "0"), ("wait", 10), ("key", "0"),
                               ("key", "space")])
        self.assertEqual(self.favs_of(m, 1, 4), sorted(want))
        self.assertEqual(self.view(m, 2), sorted(want))
        self.assertEqual(self.view(m, 4), [at["Other"]] + want)
        self.assertEqual(self.file(root, RECENT), L.recent_bytes(games, [at["Other"]] + want, 0))

    def test_a_damaged_or_missing_file_is_as_if_empty(self) -> None:
        """Not the magic, not a text, empty, cut short, LF alone, a line too long: as read_list reads them, and no
        error; FAVS.NEW alone (a cut between the swap's steps) read in its place; FAVS.TXT first if both are."""
        cases = {
            "junk": (b"\x00\xff\x13 nothing", None, None),
            "empty": (b"", b"", None),
            "other version": (b"NXC favourites 2\r\n{k1}\r\n", b"NXC recent 2\r\nview 1\r\n{k2}\r\n", None),
            "no view line": (None, b"NXC recent 1\r\n{k2}\r\n{k1}\r\n", None),
            "view 7": (None, b"NXC recent 1\r\nview 7\r\n{k2}\r\n", None),
            "LF alone, no last LF": (b"NXC favourites 1\n{k2}\n{k1}", b"NXC recent 1\nview 3\n{k1}", None),
            "too long": (b"NXC favourites 1\r\n" + b"x" * 300 + b"\r\n{k2}\r\n", None, None),
            "NEW alone": (None, None, b"NXC favourites 1\r\n{k1}\r\n"),
            "TXT and NEW": (b"NXC favourites 1\r\n{k2}\r\n", None, b"NXC favourites 1\r\n{k1}\r\n"),
        }
        for name, (favs, recent, new) in cases.items():
            with self.subTest(name):
                TL.shutil.rmtree(self.tmp / "card", ignore_errors=True)
                root, games = self.games()
                fill = lambda b: b.replace(b"{k1}", self.key(games, 1)).replace(b"{k2}", self.key(games, 2))
                for path, data in ((FAVS, favs), (RECENT, recent), ("nxc/_games/FAVS.NEW", new)):
                    if data is not None:
                        (root / path).write_bytes(fill(data))
                m = self.run_it(root, [("wait", 10), ("key", "space")])
                f = favs if favs is not None else new
                want_f, _ = L.read_list(fill(f) if f is not None else None, L.FAVS_MAGIC, games)
                want_r, view = L.read_list(fill(recent) if recent is not None else None, L.RECENT_MAGIC, games, True)
                self.assertEqual(self.favs_of(m, 1, 5), sorted(want_f))
                self.assertEqual(m.var("all_mode", 1, at=1), view)
                page = m.mems[1][self.symbols["upd_pages"] + 10]
                n = m.pages_at[1][page][self.symbols["det.rc_n"] - 0x6000]
                at = self.symbols["det.rc_list"] - 0x6000
                got = [int.from_bytes(m.pages_at[1][page][at + 2 * k:at + 2 * k + 2], "little") for k in range(n)]
                self.assertEqual(got, want_r)
                self.assertIsNone(m.error)


class TestRecent(Views):
    def test_played_first_and_at_most_ten(self) -> None:
        """ENTER: the game first in RECENT.TXT, with the view, as played and recent_bytes have it: none there before;
        ten there, the oldest dropped; one already there, moved up."""
        root, games = self.games(12)
        m = self.run_it(root, [("wait", 10), ("key", "6"), ("wait", 10), ("key", "enter")])
        self.assertIsNotNone(m.handoff())
        self.assertEqual(self.file(root, RECENT), L.recent_bytes(games, [1], 0))
        ten = list(range(10))
        (root / RECENT).write_bytes(L.recent_bytes(games, ten, 1))
        m = self.run_it(root, [("wait", 10)] + [("key", "6")] * 11 + [("wait", 10), ("key", "enter")])
        self.assertEqual(m.var("all_mode", 1, at=1), 1)                     # the view kept
        self.assertEqual(self.file(root, RECENT), L.recent_bytes(games, L.played(ten, 11), 1))
        self.assertEqual(L.played(ten, 11), [11] + ten[:9])
        before = L.played(ten, 11)
        m = self.run_it(root, [("wait", 10), ("key", "0"), ("key", "0"), ("wait", 10), ("key", "6"), ("key", "6"),
                               ("wait", 10), ("key", "enter")])
        self.assertEqual(m.var("all_mode", 1, at=4), 3)
        self.assertEqual(self.view(m, 4), before)                           # newest first
        rows = m.shots[4]
        self.assertEqual([read(rows, TL.LIST_X, LIST_Y + ROW_H * r, 17) for r in range(10)],
                         [L.list_title(games[i]) for i in before])
        self.assertEqual(self.count_word(rows, "played lately"), "played lately")
        self.assertEqual(read(rows, 8, KEYS1_Y, 37), "ENTER play 0 ready F fav BREAK menu")
        self.assertEqual(self.file(root, RECENT), L.recent_bytes(games, L.played(before, before[2]), 3))

    def test_the_oldest_of_ten_played_again(self) -> None:
        """The last of a full list has nothing after it to move up: it goes to the top, and nothing else changes."""
        root, games = self.games(12)
        ten = list(range(1, 11))
        (root / RECENT).write_bytes(L.recent_bytes(games, ten, 3))
        m = self.run_it(root, [("wait", 10)] + [("key", "6")] * 9 + [("wait", 10), ("key", "enter")])
        self.assertIsNone(m.error)
        self.assertIsNotNone(m.handoff())
        self.assertEqual(self.file(root, RECENT), L.recent_bytes(games, L.played(ten, 10), 3))
        self.assertEqual(L.played(ten, 10), [10] + ten[:9])

    def test_the_views_in_turn_and_kept(self) -> None:
        """0 steps ready, all, favourites, recent, ready: each counted, the footer naming the next; an empty view
        shows its two lines; RECENT.TXT keeps the view each time, and the next run opens on it."""
        root, games = self.games(6, ready_every=2)
        steps = [("wait", 10)] + [("key", "0"), ("wait", 10)] * 4 + [("key", "space")]
        m = self.run_it(root, steps)
        want = [(0, "all", None), (1, "favs", "games"), (2, "recent", "favourites"), (3, "ready", "played lately"),
                (0, "all", None)]
        for k, (mode, nxt, word) in enumerate(want):
            rows = m.shots[1 + 2 * k]
            self.assertEqual(m.var("all_mode", 1, at=1 + 2 * k), mode)
            self.assertEqual(read(rows, 8, KEYS1_Y, 37), "ENTER play 0 %s F fav BREAK menu" % nxt)
            if word:
                self.assertEqual(self.count_word(rows, word), word)
            else:
                self.assertEqual(read(rows, COUNT_RIGHT - 160, OF_Y, 20).strip(), "ready, 3 need files")
        self.assertEqual(self.view(m, 3), list(range(6)))
        for k, two in ((5, ("No favourites yet", "F marks a game.")), (7, ("Nothing played", "from here yet."))):
            self.assertEqual(tuple(read(m.shots[k], TL.LIST_X, LIST_Y + ROW_H * r, 17) for r in (0, 1)), two)
        self.assertEqual(self.file(root, RECENT), L.recent_bytes(games, [], 0))
        (root / RECENT).write_bytes(L.recent_bytes(games, [], 3))
        m = self.run_it(root, [("wait", 10), ("key", "space")])
        self.assertEqual(m.var("all_mode", 1, at=1), 3)
        self.assertEqual(read(m.shots[1], TL.LIST_X, LIST_Y, 17), "Nothing played")


def strip_block(data: bytes, tag: bytes) -> bytes:
    """A patch without its blocks of one tag."""
    out, i = bytearray(data[:38]), 38
    while i + 8 <= len(data):
        n = struct.unpack_from("<I", data, i + 4)[0]
        if data[i:i + 4] != tag:
            out += data[i:i + 8 + n]
        i += 8 + n
    return bytes(out)


class TestCard(TL.Base):
    """I (or the pad's C): the detail card of the cursor's game's patch, as detail_lines has it, line for line, in
    part 10's page and on the screen; 6 7 scroll it, 5 8 page it; C goes on to the credits (the pad's own keys beside them). (0 first: the all view,
    where a game not ready is too.)"""
    WANT = TL.TestInfo.WANT

    def one(self, patch: bytes | None, title="R-Type", accepts="R-Type (1988)(Electric Dreams Software).tzx*48366",
            publisher="Electric Dreams, 1988", version="1.2", ready=False, extra=None):
        line = games_line(title, "Game", accepts, name="Game.nxc", publisher=publisher, version=version)
        files = dict(extra or {})
        if patch is not None:
            files["nxc/Game/Game.nxc"] = patch
        if ready:
            name, size = accepts.split("*")
            files["nxc/Game/" + name] = bytes(int(size))
        root = self.card([line], files)
        return root, L.read_games((root / "nxc" / "_games" / "GAMES.TXT").read_bytes())[0]

    def page_lines(self, m, at) -> list[tuple]:
        page = m.pages_at[at][m.var("det_page", 1, at=at)]
        out, i = [], 0
        while page[i]:
            end = page.index(0, i + 3)
            out.append((page[i], page[i + 1], page[i + 2], page[i + 3:end].decode("latin-1")))
            i = end + 1
        self.assertEqual(len(out), m.var("det_count", at=at))
        return out

    def check_screen(self, rows, want, first=0) -> None:
        y = self.symbols["INFO_TOP"]
        for x, colour, gap, text in want[first:]:
            y += gap
            if y > self.symbols["PG_BOTTOM"]:
                break
            self.assertEqual(read(rows, x, y, len(text) + 1), text.rstrip(), y)
            if text.strip():
                self.assertIn(colour, {rows[y + r][x + c] for r in range(8) for c in range(8 * len(text))}, text)
            y += 10
        self.assertEqual(read(rows, 8, KEYS1_Y, 37), "6 7 \u2191\u2193 scroll 5 8 \u2190\u2192 page")       # the keys and the pad's
        self.assertEqual(read(rows, 8, KEYS2_Y, 37), "C A credits BREAK FIRE C back")

    def card_of(self, root, ready=False):
        m = self.run_it(root, [("key", "0"), ("wait", 10), ("key", "i"), ("wait", 30), ("wait", 1), ("key", "x"),
                               ("wait", 10), ("key", "space")])
        return m, self.page_lines(m, 4)

    def test_real_patches_as_the_reference_has_them(self) -> None:
        cases = {
            "R-Type": PATCHES / "R-Type (1988)(Electric Dreams Software)" / "R-Type (1988)(Electric Dreams Software).nxc",
            "Bubble Bobble (an option ON)": PATCHES / "Bubble Bobble (1987)(Firebird Software)[48-128K]" /
            "Bubble Bobble (1987)(Firebird Software)[48-128K].nxc",
            "Abu Simbel (a language)": PATCHES / "Abu Simbel Profanation (1985)(Dinamic)(ES)" /
            "Abu Simbel Profanation (1985)(Dinamic)(ES).nxc",
            "Alien 8 (eight cheats)": PATCHES / "Alien 8 (1985)(Ultimate Play The Game)" /
            "Alien 8 (1985)(Ultimate Play The Game).nxc",
            "Head over Heels (no main line, eight cheats beside two options)": PATCHES /
            "Head over Heels (1987)(Ocean)(128K)" / "Head over Heels (1987)(Ocean)(128K).nxc",
            "Chase H.Q. (no main line, five options beside four cheats)": PATCHES / "Chase H.Q. (1989)(Ocean)(128K)" /
            "Chase H.Q. (1989)(Ocean)(128K).nxc",
        }
        for name, path in cases.items():
            for ready in (False, True):
                with self.subTest(name, ready=ready):
                    TL.shutil.rmtree(self.tmp / "card", ignore_errors=True)
                    data = path.read_bytes()
                    root, game = self.one(data, title=name, ready=ready)
                    m, got = self.card_of(root)
                    want = L.detail_lines(data, game, ready)
                    self.assertEqual(got, want)
                    self.check_screen(m.shots[4], want)
                    self.assertTrue(TL.list_rows(m.shots[6])[0])               # (back to the list)

    def test_every_patch_in_the_repo(self) -> None:
        """Each patch the release carries: its card as detail_lines has it, line for line."""
        paths = sorted(PATCHES.glob("*/*.nxc"))
        self.assertGreater(len(paths), 100)
        differ = []
        for path in paths:
            TL.shutil.rmtree(self.tmp / "card", ignore_errors=True)
            data = path.read_bytes()
            # a size no patch has: a patch of the accepted size would count as the game
            root, game = self.one(data, title=path.stem[:40], publisher="Somebody, 1987", version="1.0",
                                  accepts="Game.tzx*16777215")
            m, got = self.card_of(root)
            if got != L.detail_lines(data, game, False):
                differ.append(path.name)
        self.assertEqual(differ, [])

    def test_without_inf1_and_without_the_patch(self) -> None:
        """A patch with no INF1: its file, its options as the menu has them (the fix's own name), nothing else; no
        patch file at all (or one too short to have a block): the one line that nothing more is known."""
        vec = (TL.SET / "vector.nxc").read_bytes()
        for name, data in (("no INF1", strip_block(vec, b"INF1")), ("no PRF1", strip_block(vec, b"PRF1")),
                           ("none", None), ("too short", vec[:40])):
            with self.subTest(name):
                TL.shutil.rmtree(self.tmp / "card", ignore_errors=True)
                root, game = self.one(data, title="Vector", accepts="v.z80*49179", publisher="Nobody, 1982",
                                      version="")
                m, got = self.card_of(root)
                want = L.detail_lines(data, game, False)
                self.assertEqual(got, want)
                self.check_screen(m.shots[4], want)
                if data is None or name == "too short":
                    self.assertEqual(want[-1][3], L.NOTHING)

    def test_scroll_and_page(self) -> None:
        """6 7 a line, 5 8 a page (PG_ROWS lines), never before the first line or past the last; the pad's up, down,
        left and right the same."""
        data = (PATCHES / "R-Type (1988)(Electric Dreams Software)" /
                "R-Type (1988)(Electric Dreams Software).nxc").read_bytes()
        root, game = self.one(data)
        want = L.detail_lines(data, game, False)
        n, page = len(want), self.symbols["PG_ROWS"]
        moves = ["6", "6", "7", "7", "7", "8", "8", "5", "joy_down", "joy_right", "joy_left", "joy_up"] + ["8"] * 8
        steps = [("key", "0"), ("wait", 10), ("key", "i"), ("wait", 30)]
        for k in moves:
            steps += [("key", k), ("wait", 5)]
        steps += [("key", "x"), ("wait", 10), ("key", "space")]
        m = self.run_it(root, steps)
        first = 0
        for i, k in enumerate(moves):
            d = {"6": 1, "7": -1, "8": page, "5": -page, "joy_down": 1, "joy_up": -1, "joy_right": page,
                 "joy_left": -page}[k]
            first = max(0, min(n - 1, first + d))
            at = 5 + 2 * i
            self.assertEqual(m.var("pg_first", at=at), first, (i, k))
            self.check_screen(m.shots[at], want, first)
        self.assertEqual(first, n - 1)

    def test_c_from_the_card_the_credits_and_the_release(self) -> None:
        """C on the card: the credits page, its first footer line the loader's date and the release the card has;
        any key back to the list. U on the card does nothing to it but go back."""
        data = (TL.SET / "vector.nxc").read_bytes()
        root, game = self.one(data, extra={"nxc/INSTALLED.TXT": b"NXC installed 2026-12-01 9712cbf\r\nabc\r\n"})
        m = self.run_it(root, [("key", "0"), ("wait", 10), ("key", "i"), ("wait", 30), ("key", "c"), ("wait", 30),
                               ("wait", 1), ("key", "x"), ("wait", 10), ("key", "space")])
        TL.TestInfo.check_page(self, m.shots[6])
        date = L.loader_date((TL.ROOT / "sdcard" / "dot" / "NEXCLASH").read_bytes())
        self.assertEqual(read(m.shots[6], 8, KEYS1_Y, 37), "loader %s  2026-12-01 9712cbf" % date)
        self.assertEqual(TL.list_rows(m.shots[8])[0], "R-Type")
        self.assertEqual(m.integer_vars, {6: 0})


class TestTextPart(TL.Base):
    """What the launcher says is in part 11, a part of its own (launch_say.asm). With part 11 cut off, or its tag not
    there, the launcher draws none of it: it ends with the stub's own "NXC cut or mixed: recopy it", every page given
    back; the list, the credits and the check alike."""

    def test_a_cut_or_mixed_file(self) -> None:
        part11 = 8192 + 32768 + 8192 * 9
        cut = self.binary[:part11]
        notag = self.binary[:-4] + b"NXS0"
        root, _ = TL.TestEnd.one(self)
        for name, binary in (("cut", cut), ("no tag", notag)):
            for argument in (None, "info", "check"):
                with self.subTest(name, argument=argument):
                    m = TL.nh.Launcher(binary, self.symbols, TL.Card(root), steps=[("wait", 10), ("key", "space")])
                    try:
                        m.start(argument)
                    except TL.nh.Hung:
                        self.fail("hung")
                    self.assertEqual(m.clean(), [])
                    self.assertEqual(m.error, "NXC cut or mixed: recopy it")
                    self.assertEqual(m.integer_vars, {6: 0})


if __name__ == "__main__":
    unittest.main()
