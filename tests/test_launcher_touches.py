"""The list's touches (firmware/launch_touch.asm, launch_touch0.asm), on the Z80 harness: the lime bar glides from
row to row while the cursor itself moves at once, a held key scrolls as fast as it did and a page snaps; and the glint
that runs along the header's rule now and then touches nothing but the rule, which it leaves as it was."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_nxc_launcher as TL  # noqa: E402

LIME, BLACK, IVORY = TL.LIME, TL.BLACK, TL.IVORY
PALE = 0xDD
LIST_Y, ROW_H = TL.LIST_Y, TL.ROW_H
BAR_COL = 9                                       # a column of the bar (BAR_X is 8) left of the titles
RULE_X, RULE_W, RULE_Y = 16, 288, 52
REPEAT_DELAY, REPEAT_RATE = 18, 3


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


if __name__ == "__main__":
    unittest.main()
