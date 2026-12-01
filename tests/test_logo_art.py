"""The Fogjaw logo as tools/install_art.py draws it at the size it is shown: FOGJAW and GAMES must read as the owner's
name, each letter apart from the next and the holes in the O and the A open (his KS3, 2026-12-01: "mashed together"),
in INSTALL.NEX's and the launcher's header (52 wide) and in the launcher's ident (104 wide). The art in firmware/ is
what the tools make now. Needs Pillow; skips without it.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

try:
    import install_art as ia
    import launcher_art as la
except ImportError:                                     # (no Pillow)
    ia = None


@unittest.skipIf(ia is None, "Pillow is missing")
class LogoArt(unittest.TestCase):
    def word(self, width, gap):
        rows, (top, tall) = ia.logo_art(width, gap)
        return [[v == 2 for v in r] for r in rows[top:top + tall]]

    def test_fogjaw_is_six_letters_with_their_holes(self) -> None:
        for width, gap in ((ia.LOGO_W, ia.LOGO_GAP), (ia.IDENT_W, ia.IDENT_GAP)):
            with self.subTest(width=width):
                mask = self.word(width, gap)
                letters = sorted(ia.shapes(mask), key=lambda s: min(x for x, _ in s))
                self.assertEqual([ia.holes(s) for s in letters], list(ia.WORD_HOLES))
                for a, b in zip(letters, letters[1:]):          # the gap between neighbours, in clear columns
                    self.assertGreaterEqual(min(x for x, _ in b) - max(x for x, _ in a) - 1, gap)

    def test_games_is_five_letters_and_the_as_hole(self) -> None:
        ia.check_games([8 * i for i in range(5)])                # the header's, as the font sets it
        xs, _ = ia.games_at(ia.IDENT_W)
        ia.check_games(xs)                                       # the ident's, each under the picture's own
        self.assertTrue(all(b - a >= 9 for a, b in zip(xs, xs[1:])))

    def test_the_check_refuses_letters_that_touch(self) -> None:
        mask = self.word(ia.LOGO_W, ia.LOGO_GAP)
        letters = sorted(ia.shapes(mask), key=lambda s: min(x for x, _ in s))
        x = max(px for px, _ in letters[2]) + 1                  # G's right edge to J's left: filled
        for row in mask:
            row[x] = True
        with self.assertRaises(SystemExit):
            ia.check_letters(mask, "FOGJAW", ia.WORD_HOLES)
        mask = self.word(ia.LOGO_W, ia.LOGO_GAP)
        o = sorted(ia.shapes(mask), key=lambda s: min(x for x, _ in s))[1]
        x0, x1 = min(x for x, _ in o), max(x for x, _ in o)
        y0, y1 = min(y for _, y in o), max(y for _, y in o)
        for py in range(y0 + 1, y1):                             # the O filled in: its hole closed
            for px in range(x0 + 1, x1):
                mask[py][px] = True
        with self.assertRaises(SystemExit):
            ia.check_letters(mask, "FOGJAW", ia.WORD_HOLES)

    def test_the_art_files_are_the_tools(self) -> None:
        self.assertEqual((ROOT / "firmware" / "install_art.asm").read_text(), ia.make()[0])
        self.assertEqual((ROOT / "firmware" / "launcher_art.asm").read_text(), la.make()[0])


if __name__ == "__main__":
    unittest.main()
