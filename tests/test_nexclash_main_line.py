"""The .NEXCLASH dot command with INF1's main_line=none, on the Z80 harness: the menu has no main line and every line
after the trainers moves up by one key; ENTER always writes the NexClash build, with each trainer, the colour set and
the toggle, byte for byte against tools/nxc.py; a value other than none, or the key cut off, is the line as before.
Controls: the loader ignoring the key shows the line again, and one that skips the line but still reads its state
from the line's old place takes the colours line for it."""
from __future__ import annotations

import unittest

import test_nexclash_dot as T
import test_nexclash_toggle as TL
import test_nxc_label as L
import test_nxc_toggle as TG
import nex_harness as NH

H = T.H
nxc = T.nxc
NEX = T.NEX
TRAINERS = [("Lives", [(2, 0x2010, 0xAB)])]
INFO = dict(publisher="Ocean, 1989", main_line="none")


@T.needs_tools
@unittest.skipUnless(T.ZX0_TOOL.exists(), "the zx0 compressor is missing: set NXC_ZX0_DIR")
class MainLineLoader(T.Base):
    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.patch, cls.nex, cls.tap = TG.build({"Smooth scrolling": (TL.SMOOTH, False)}, colours={"Painted": TL.PAINT},
                                               trainers=TRAINERS, info=INFO)

    def go(self, keys, patch=None, **options):
        m = self.machine({"patch.nxc": patch or self.patch, "game.tap": self.tap}, keys=keys, **options)
        failed, message = m.run('"patch.nxc"')
        return m, failed, message

    def test_the_menu(self) -> None:
        self.assertFalse(nxc.has_main_line(self.patch))
        m, failed, message = self.go(["enter"])
        self.assertFalse(failed, message)
        menu = m.screens[1]
        self.assertNotIn("Colour clash fix", menu)
        for line in (T.row("1", "Lives", "[OFF]"), T.row("2", "Enhanced colours", "[OFF]"),
                     T.row("3", "Smooth scrolling", "[OFF]")):
            self.assertIn(line, menu)
        self.assertEqual(bytes(m.written[NEX]), nxc.apply(self.patch, game=self.tap))

    def test_every_choice_is_the_nexclash_build(self) -> None:
        for keys, apply_args in ((["1", "enter"], dict(chosen=[1])),
                                 (["2", "enter"], dict(colours="Painted")),
                                 (["3", "enter"], dict(toggles=["Smooth scrolling"])),
                                 (["1", "2", "3", "enter"], dict(chosen=[1], colours="Painted", toggles=["Smooth scrolling"]))):
            with self.subTest(keys=keys):
                m, failed, message = self.go(keys)
                self.assertFalse(failed, message)
                self.assertEqual(list(m.written), [NEX])                              # never the player's original
                self.assertEqual(bytes(m.written[NEX]), nxc.apply(self.patch, game=self.tap, **apply_args))

    def test_the_nex_that_carries_its_menu(self) -> None:
        for keys, kw in ((("space",), {}), (("1", "space"), dict(chosen=["1"])), (("2", "space"), dict(colours="Painted")),
                         (("3", "space"), dict(toggles=["Smooth scrolling"]))):
            with self.subTest(keys=keys):
                m, failed, message = self.go(list(keys))
                self.assertFalse(failed, message)
                self.assertEqual(bytes(m.written[NEX]), nxc.apply_menu(self.patch, self.tap, **kw))
        bare = nxc.apply(self.patch, game=self.tap)
        pc = int.from_bytes(bare[14:16], "little")                                       # the build's first instruction
        for keys, value in ((("enter",), "[OFF]"), (("2", "enter"), "[ ON]")):           # its own menu: no main line
            with self.subTest(nex_keys=keys):
                nexm = NH.NexMachine(nxc.apply_menu(self.patch, self.tap), {}, keys=keys)
                nexm.final_entry = bare[139]
                nexm.run_to(pc)
                self.assertNotIn("Colour clash fix", nexm.screens[-1])
                self.assertIn(T.row("2", "Enhanced colours", value), nexm.screens[-1])

    def test_what_a_reader_takes_as_absent(self) -> None:
        for body in (b"publisher=Ocean, 1989\nmain_line=no\n", b"main_line=nonesuch\n",
                     b"publisher=" + b"p" * 236 + b"\nmain_line=none\n"):
            with self.subTest(body=body[-24:]):
                patch = L.with_inf1(self.patch, self.tap, body)
                self.assertTrue(nxc.has_main_line(patch))                              # the tool agrees
                m, failed, message = self.go(["enter"], patch=patch)
                self.assertFalse(failed, message)
                self.assertIn(T.row("2", "Colour clash fix", "[ ON]"), m.screens[1])

    def test_controls(self) -> None:
        # The loader ignoring the key: the line is back, and the test sees it.
        binary, symbols = H.assemble([("""        ld      de,key_main_line
        call    text_find
        ret     c
""", """        ret
""")])
        m = self.machine({"patch.nxc": self.patch, "game.tap": self.tap}, keys=["enter"], binary=binary, symbols=symbols)
        m.run('"patch.nxc"')
        self.assertIn("Colour clash fix", m.screens[1])
        # The line skipped in the menu but its state still read from its old place: the colours line, on, reads as the
        # fix off, so the player's original is written; the test sees it.
        binary, symbols = H.assemble([("""        ld      a,(hl)
        cp      1
        jr      nz,.afn
""", """        ld      a,(hl)
""")])
        m = self.machine({"patch.nxc": self.patch, "game.tap": self.tap}, keys=["2", "enter"], binary=binary, symbols=symbols)
        failed, _ = m.run('"patch.nxc"')
        self.assertTrue(failed or bytes(m.written.get(NEX, b"")) != nxc.apply(self.patch, game=self.tap, colours="Painted"),
                        "a loader reading the main line's state from its old place passed")


if __name__ == "__main__":
    unittest.main()
