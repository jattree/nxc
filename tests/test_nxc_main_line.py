"""INF1's main_line=none through tools/nxc.py, on the made-up tape game: a menu with no main line (the patch is always the
NexClash build), what a reader takes as none, what a writer refuses, that trainers keep their places and keys, the
menu description, and that the builds are those of the same patch with the line. Needs the zx0 compressor
(NXC_ZX0_DIR)."""
from __future__ import annotations

import unittest

import test_nexclash_dot as T
import test_nxc_label as L
import test_nxc_tape as TT
import test_nxc_toggle as TG

nxc = T.nxc
TRAINERS = [("Infinite lives", [(5, 0x0100, 0)]), ("No enemies", [(5, 0x0101, 0xC9)])]


@TT.needs
class MainLine(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.with_line, cls.nex, cls.tap = TG.build({}, trainers=TRAINERS, info=dict(publisher="Ocean, 1989"))
        cls.patch = TG.build({}, trainers=TRAINERS, info=dict(publisher="Ocean, 1989", main_line="none"))[0]

    def test_no_main_line(self) -> None:
        self.assertFalse(nxc.has_main_line(self.patch))
        self.assertTrue(nxc.has_main_line(self.with_line))
        kinds = [k for k, *_ in nxc.menu_lines(self.patch)]
        self.assertNotIn(1, kinds)
        self.assertEqual([(k, n, h) for k, n, h, _ in nxc.menu_lines(self.patch)],
                         [(k, n, h) for k, n, h, _ in nxc.menu_lines(self.with_line) if k != 1])

    def test_the_description_has_no_main_line(self) -> None:
        d = nxc.menu_description(self.patch, presets={})[0]
        self.assertEqual(d[2], len(nxc.menu_lines(self.patch)))
        self.assertEqual(nxc.menu_description(self.with_line, presets={})[0][2], len(nxc.menu_lines(self.patch)) + 1)

    def test_the_builds_are_the_same(self) -> None:
        self.assertEqual(nxc.apply(self.patch, game=self.tap), self.nex)
        for name, _ in TRAINERS:
            self.assertEqual(nxc.apply(self.patch, game=self.tap, chosen=(name,)),
                             nxc.apply(self.with_line, game=self.tap, chosen=(name,)))

    def test_a_writer_puts_it_among_the_menu_names(self) -> None:
        text = dict(nxc.blocks(self.patch)[1])[b"INF1"]
        self.assertTrue(text.startswith(b"publisher=Ocean, 1989\nmain_line=none\n"), text)

    def test_a_writer_refuses(self) -> None:
        for bad in ("off", "None", "yes", "none "):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "main_line"):
                TG.build({}, info=dict(main_line=bad))
        with self.assertRaisesRegex(ValueError, "first 252"):
            TG.build({}, info=dict(publisher="P" * 120, patch_by="N" * 125, main_line="none"))
        with self.assertRaisesRegex(Exception, "main_line"):
            nxc.check_field("main_line", "off")
        nxc.check_field("main_line", "none")
        nxc.check_field("main_line", "")

    def test_a_reader_takes_only_none(self) -> None:
        for body, want in ((b"publisher=x\n", True),
                           (b"main_line=none\n", False),
                           (b"main_line=\n", True),
                           (b"main_line=off\n", True),
                           (b"publisher=" + b"p" * 238 + b"\nmain_line=none\n", True)):      # cut off at 252
            with self.subTest(body=body[:40]):
                self.assertEqual(nxc.has_main_line(L.with_inf1(self.with_line, self.tap, body)), want)


if __name__ == "__main__":
    unittest.main()
