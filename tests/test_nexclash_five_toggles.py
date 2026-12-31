"""Five toggles, and the place of a main line that is not there, on the Z80 harness: a patch with five toggles, a colour
set, four trainers and INF1's main_line=none has ten lines and a key for each; each toggle alone, all together and with
everything else, byte for byte what tools/nxc.py makes, bare and with its menu; with a main line there is room for three
trainers; the loader before (26.12.30) offers the first four toggles and plays on without the fifth; and the tool lets no
rule name the fifth, which that loader would refuse. Controls put mistakes back and show the tests catch them."""
from __future__ import annotations

import unittest

import test_nexclash_dot as T
import test_nexclash_ram as RAM
import test_nxc_toggle as TG
import nex_harness as NH

H = T.H
nxc = T.nxc
NEX = T.NEX
BEFORE = "8dace89b"                                              # main with the loader of 26.12.30
NAMES = ("Painted scenery", "Enhanced movement", "Atari ST music", "Enhanced speed", "Arcade speech")
CHANGES = {n: [(0x2100 + 16 * i, 0x11 + i), (0x2101 + 16 * i, 0x91 + i)] for i, n in enumerate(NAMES)}
PAINT = [(0x2050, 0x5A)]
POKES = [(0x2010 + i, 0xA0 + i) for i in range(4)]
TRAINERS = [("Cheat %d" % (i + 1), [(2, o, v)]) for i, (o, v) in enumerate(POKES)]
ALL = [c for n in NAMES for c in CHANGES[n]]


@T.needs_tools
@unittest.skipUnless(T.ZX0_TOOL.exists(), "the zx0 compressor is missing: set NXC_ZX0_DIR")
class FiveToggles(T.Base):
    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        def build(info):
            return TG.build({n: (CHANGES[n], False) for n in NAMES}, colours={"Colour": PAINT}, trainers=TRAINERS, info=info, rules=[])
        cls.patch, cls.nex, cls.tap = build(dict(publisher="Ocean, 1989", main_line="none"))
        cls.main, _, _ = build(dict(publisher="Ocean, 1989"))

    def go(self, keys, patch=None, **options):
        m = self.machine({"patch.nxc": patch or self.patch, "game.tap": self.tap}, keys=keys, **options)
        failed, message = m.run('"patch.nxc"')
        return m, failed, message

    def lines(self):
        return ([T.row(str(i + 1), "Cheat %d" % (i + 1), "[OFF]") for i in range(4)] + [T.row("5", "Enhanced colours", "[OFF]")]
                + [T.row(str((6 + i) % 10), n, "[OFF]") for i, n in enumerate(NAMES)])

    def test_ten_lines_and_none_is_lost(self) -> None:
        m, failed, message = self.go(["enter"])
        self.assertFalse(failed, message)
        for line in self.lines():
            self.assertIn(line, m.screens[1])
        self.assertEqual(len(nxc.menu_lines(self.patch)), 10)
        self.assertEqual(bytes(m.written[NEX]), nxc.apply(self.patch, game=self.tap))
        self.assertEqual(bytes(m.written[NEX]), self.nex)

    def test_each_and_all_together(self) -> None:
        for i, n in enumerate(NAMES):
            with self.subTest(toggle=n):
                m, failed, message = self.go([str((6 + i) % 10), "enter"])
                self.assertFalse(failed, message)
                self.assertEqual(m.clean(), [])
                self.assertEqual(bytes(m.written[NEX]), TG.variant(self.nex, CHANGES[n]))
                self.assertEqual(bytes(m.written[NEX]), nxc.apply(self.patch, game=self.tap, toggles=[n]))
        keys = [str(k % 10) for k in range(1, 11)]
        everything = dict(colours="Colour", toggles=list(NAMES))
        m, failed, message = self.go(keys + ["enter"])
        self.assertFalse(failed, message)
        self.assertEqual(m.clean(), [])
        self.assertEqual(bytes(m.written[NEX]), TG.variant(self.nex, ALL + PAINT + POKES))
        self.assertEqual(bytes(m.written[NEX]), nxc.apply(self.patch, game=self.tap, chosen=[1, 2, 3, 4], **everything))
        m, failed, message = self.go(keys + ["0", "4", "enter"])                       # the last toggle and trainer off again
        self.assertEqual(bytes(m.written[NEX]), nxc.apply(self.patch, game=self.tap, chosen=[1, 2, 3], colours="Colour", toggles=list(NAMES[:4])))

    def test_the_nex_that_carries_its_menu(self) -> None:
        for keys, kw in ((("space",), {}), (("0", "space"), dict(toggles=[NAMES[4]])),
                         (("4", "5", "6", "7", "8", "9", "0", "space"), dict(chosen=["4"], colours="Colour", toggles=list(NAMES)))):
            with self.subTest(keys=keys):
                m, failed, message = self.go(list(keys))
                self.assertFalse(failed, message)
                self.assertEqual(bytes(m.written[NEX]), nxc.apply_menu(self.patch, self.tap, **kw))
        bare = nxc.apply(self.patch, game=self.tap)
        nexm = NH.NexMachine(nxc.apply_menu(self.patch, self.tap), {}, keys=("0", "enter"))
        nexm.final_entry = bare[139]
        nexm.run_to(int.from_bytes(bare[14:16], "little"))
        self.assertIn(T.row("0", NAMES[4], "[ ON]"), nexm.screens[-1])

    def test_with_a_main_line_three_trainers(self) -> None:
        m, failed, message = self.go(["enter"], patch=self.main)
        self.assertFalse(failed, message)
        menu = m.screens[1]
        self.assertNotIn("Cheat 4", menu)
        self.assertIn(T.row("3", "Cheat 3", "[OFF]"), menu)
        self.assertIn("4 Colour clash fix", menu)
        self.assertIn(T.row("0", NAMES[4], "[OFF]"), menu)
        self.assertEqual([l[1] for l in nxc.menu_lines(self.main) if l[0] == 0], ["Cheat 1", "Cheat 2", "Cheat 3"])
        m, failed, message = self.go(["0", "3", "enter"], patch=self.main)
        self.assertFalse(failed, message)
        self.assertEqual(bytes(m.written[NEX]), nxc.apply(self.main, game=self.tap, chosen=[3], toggles=[NAMES[4]]))

    def test_the_loader_before(self) -> None:
        binary, symbols = RAM.old_loader(BEFORE)
        m, failed, message = self.go(["9", "enter"], binary=binary, symbols=symbols)
        self.assertFalse(failed, message)
        self.assertIn(NAMES[3], m.screens[1])
        self.assertNotIn(NAMES[4], m.screens[1])
        self.assertEqual(bytes(m.written[NEX]), nxc.apply(self.patch, game=self.tap, toggles=[NAMES[3]]))

    def test_no_rule_names_the_fifth(self) -> None:
        with self.assertRaisesRegex(nxc.Wrong, "after the fourth"):
            nxc.set_rules(self.patch, self.tap, [(nxc.RULE_EXCLUDES, NAMES[0], NAMES[4])])
        kept = nxc.set_rules(self.patch, self.tap, [(nxc.RULE_EXCLUDES, NAMES[0], NAMES[3])], check_all=False)
        self.assertEqual(len(nxc.rules_of(kept)), 1)
        binary, symbols = RAM.old_loader(BEFORE)                                        # what the refusal is for
        real = nxc.TOGGLES_OLD
        try:
            nxc.TOGGLES_OLD = nxc.TOGGLES_MAX
            named = nxc.set_rules(self.patch, self.tap, [(nxc.RULE_EXCLUDES, NAMES[0], NAMES[4])], check_all=False)
        finally:
            nxc.TOGGLES_OLD = real
        m, failed, message = self.go(["enter"], patch=named, binary=binary, symbols=symbols)
        self.assertTrue(failed)

    def test_controls(self) -> None:
        # Four at most, as before: the fifth line is missing.
        binary, symbols = H.assemble([("        cp      TOGGLES_MAX\n        ret     nc\n        ld      hl,tg_kind\n",
                                       "        cp      4\n        ret     nc\n        ld      hl,tg_kind\n")])
        m, _, _ = self.go(["enter"], binary=binary, symbols=symbols)
        self.assertNotIn(NAMES[4], m.screens[1])
        # The trainer not taken back: eleven lines with a main line.
        binary, symbols = H.assemble([("        ld      hl,trainer_count\n        dec     (hl)\n.fits:\n", ".fits:\n")])
        m, _, _ = self.go(["enter"], patch=self.main, binary=binary, symbols=symbols)
        self.assertIn("Cheat 4", m.screens[1])


if __name__ == "__main__":
    unittest.main()
