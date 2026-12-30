"""The .NEXCLASH dot command's menu as it opens: every line off, the main line (the clash fix) too, so that ENTER alone
plays the player's own game, byte for byte. A set's or a toggle's key turns the main line on with it; the main line off
turns them all off; a trainer leaves it as it is. Through the Z80 harness against tools/nxc.py, for tapes
(a snapshot is in test_nexclash_dot.py), with INF1's colours_on, toggle_on_N, game_language_name and main_line=none, a set the machine has no memory for,
and a trainer that only the rebuilt game has the bank for. Controls: a loader whose main line starts on, one that does
not turn it on with a set, and one that leaves the sets on. Every other loader test opens its menu with the main line
on (nexclash_harness.py, fix_on)."""
from __future__ import annotations

import unittest

import test_nexclash_dot as T
import test_nxc_ram as R
import test_nxc_tape as P

H = T.H
nxc = T.nxc
NEX = T.NEX
Z80 = T.Z80
LIVES = ("Lives", [(2, 0x2010, 0xAB)])
SMOOTH = {"Smooth": [(0x2500, 0x55)], "Quiet": [(0x2600, 0x66)]}


def value(screen: str, label: str) -> str:
    line = next(x for x in screen.split("\n") if x[2:].startswith(label))
    return line[line.rindex("["):]


@T.needs_tools
@unittest.skipUnless(T.ZX0_TOOL.exists(), "the zx0 compressor is missing: set NXC_ZX0_DIR")
class StartsOff(T.Base):
    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        # Lines: 1 Lives, 2 the fix, 3 colours (one set), 4 Smooth, 5 Quiet.
        cls.patch, cls.nex, cls.tap, _ = R.build(big=False, colours={"Painted": [(0x2400, 0x44)]}, toggles=SMOOTH, trainers=[LIVES])
        assert [l[1] for l in nxc.menu_lines(cls.patch)] == ["Lives", "Colour clash fix", "Enhanced colours", "Smooth", "Quiet"]

    def go(self, keys, patch=None, game=None, **options):
        m = self.machine({"patch.nxc": patch or self.patch, "game.tap": game or self.tap}, keys=keys, fix_on=False, **options)
        failed, message = m.run('"patch.nxc"')
        self.assertEqual(m.clean(), [])
        return m, failed, message

    def original(self, m, failed, message, patch=None, game=None, chosen=()) -> None:
        """What was written is the player's own game and nothing else."""
        self.assertFalse(failed, message)
        want = nxc.original_with_pokes(patch or self.patch, game or self.tap, list(chosen))
        self.assertEqual({k: bytes(v) for k, v in m.written.items()}, {T.fix_off_name(want): want})

    def test_enter_alone_plays_the_original(self) -> None:
        for key in ("enter", "space"):
            with self.subTest(key=key):
                m, failed, message = self.go([key])
                self.assertEqual([value(m.screens[1], l[1]) for l in nxc.menu_lines(self.patch)], ["[OFF]"] * 5)
                self.original(m, failed, message)

    def test_a_tape_with_its_blocks_kept(self) -> None:
        patch, nex, tap, tzx, z80, banks = P.made(tzx_too=False, tape_banks=(60,), trainers=[nxc.trn1("Level", [(60, 0x3F05, 0x42)])])
        m, failed, message = self.go(["enter"], patch, tap)
        self.original(m, failed, message, patch, tap)
        self.assertEqual(list(m.written), [NEX])                       # the plain .nex
        line = str(1 + [l[1] for l in nxc.menu_lines(patch)].index("Level"))
        m, failed, message = self.go([line, "enter"], patch, tap)      # a trainer in a bank the tape's blocks are kept in
        self.assertEqual(value(m.screens[-2], "Colour clash fix"), "[OFF]")
        self.original(m, failed, message, patch, tap, ["Level"])

    def test_a_trainer_leaves_it_off(self) -> None:
        m, failed, message = self.go(["1", "enter"])
        self.assertEqual([value(m.screens[-2], x) for x in ("Lives", "Colour clash fix")], ["[ ON]", "[OFF]"])
        self.original(m, failed, message, chosen=[1])

    def test_each_choice_turns_it_on(self) -> None:
        for keys, args in ((["2"], {}), (["3"], dict(colours="Painted")), (["4"], dict(toggles=["Smooth"])), (["5"], dict(toggles=["Quiet"])),
                           (["3", "5"], dict(colours="Painted", toggles=["Quiet"])), (["1", "4"], dict(toggles=["Smooth"], chosen=[1])),
                           (["4", "4"], {}), (["4", "2", "2"], {}), (["4", "2", "5"], dict(toggles=["Quiet"]))):
            with self.subTest(keys=keys):
                m, failed, message = self.go([*keys, "enter"])
                self.assertFalse(failed, message)
                self.assertEqual(value(m.screens[-2], "Colour clash fix"), "[ ON]")
                self.assertEqual({k: bytes(v) for k, v in m.written.items()}, {NEX: nxc.apply(self.patch, game=self.tap, **args)})

    def test_it_off_turns_them_off(self) -> None:
        m, failed, message = self.go(["1", "3", "4", "2", "enter"])
        self.assertEqual([value(m.screens[-3], l[1]) for l in nxc.menu_lines(self.patch)], ["[ ON]", "[ ON]", "[ ON]", "[ ON]", "[OFF]"])
        self.assertEqual([value(m.screens[-2], l[1]) for l in nxc.menu_lines(self.patch)], ["[ ON]"] + ["[OFF]"] * 4)
        self.original(m, failed, message, chosen=[1])

    def test_a_third_set_is_still_refused(self) -> None:
        m, failed, message = self.go(["3", "4", "5", "enter"])
        self.assertEqual([value(m.screens[-2], x) for x in ("Enhanced colours", "Smooth", "Quiet")], ["[ ON]", "[ ON]", "[OFF]"])
        self.assertEqual(bytes(m.written[NEX]), nxc.apply(self.patch, game=self.tap, colours="Painted", toggles=["Smooth"]))

    def test_the_lines_that_read_the_other_way_round(self) -> None:
        for field, name, label, line, args in (("toggle_on_1", "Music", "Music", "4", dict(toggles=["Smooth"])),
                                               ("colours_on", "Bright", "Bright", "3", dict(colours="Painted"))):
            with self.subTest(field):
                patch = nxc.set_field(self.patch, self.tap, field, name)
                m, failed, message = self.go(["enter"], patch)
                self.assertEqual(value(m.screens[1], label), "[OFF]")
                self.original(m, failed, message, patch)
                m, failed, message = self.go([line, "enter"], patch)      # its key: the fix on, and with it this line
                self.assertEqual([value(m.screens[-2], x) for x in ("Colour clash fix", label)], ["[ ON]", "[ ON]"])
                self.assertEqual(bytes(m.written[NEX]), self.nex)
                m, failed, message = self.go([line, line, "enter"], patch)
                self.assertEqual([value(m.screens[-2], x) for x in ("Colour clash fix", label)], ["[ ON]", "[OFF]"])
                self.assertEqual(bytes(m.written[NEX]), nxc.apply(patch, game=self.tap, **args))

    def test_the_games_own_language(self) -> None:
        plain, nex, tap, _ = R.build(big=False, language={"English": [(0x2400, 0x44)]})
        patch = nxc.set_field(plain, tap, "game_language_name", "Spanish")
        m, failed, message = self.go(["enter"], patch, tap)
        self.assertEqual(value(m.screens[1], "Language"), "[Spanish]")
        self.original(m, failed, message, patch, tap)
        m, failed, message = self.go(["2", "enter"], patch, tap)
        self.assertEqual([value(m.screens[-2], x) for x in ("Colour clash fix", "Language")], ["[ ON]", "[English]"])
        self.assertEqual(bytes(m.written[NEX]), nxc.apply(patch, game=tap, language="English"))
        m, failed, message = self.go(["2", "1", "enter"], patch, tap)
        self.assertEqual(value(m.screens[-2], "Language"), "[Spanish]")
        self.original(m, failed, message, patch, tap)

    def test_no_main_line(self) -> None:
        patch = nxc.set_field(self.patch, self.tap, "main_line", "none")
        m, failed, message = self.go(["enter"], patch)
        self.assertFalse(failed, message)
        self.assertEqual(bytes(m.written[NEX]), self.nex)

    def test_a_set_with_too_little_memory(self) -> None:
        patch, nex, tap, _ = R.build(trainers=[LIVES])                 # lines: 1 Lives, 2 the fix, 3 Enhanced, a SET3 for 2 MB
        m, failed, message = self.go(["3", "enter"], patch, tap, total_pages=96)
        self.assertEqual([value(m.screens[-2], x) for x in ("Colour clash fix", "Enhanced colours")], ["[OFF]", "[N/A]"])
        self.original(m, failed, message, patch, tap)

    def test_a_trainer_that_needs_it(self) -> None:
        extra = next(b for b in range(8, 48) if self.nex[18 + b])
        patch, nex, tap, _ = R.build(big=False, trainers=[("Only there", [(extra, 0x3F05, 0x42)])])
        m, failed, message = self.go(["1", "enter"], patch, tap)
        self.assertTrue(failed)
        self.assertEqual(message, "Cheat needs fix ON")
        m, failed, message = self.go(["1", "2", "enter"], patch, tap)
        self.assertFalse(failed, message)
        self.assertEqual(bytes(m.written[NEX]), nxc.apply(patch, game=tap, chosen=[1]))

    def test_controls(self) -> None:
        def broken(old, new, keys):
            binary, symbols = H.assemble([(old, new)])
            m = self.machine({"patch.nxc": self.patch, "game.tap": self.tap}, keys=keys, fix_on=False, binary=binary, symbols=symbols)
            m.run('"patch.nxc"')
            return m
        m = broken("""        ld      (de),a
        inc     de
        xor     a
        ld      (de),a
        inc     de
        ld      (de),a
        inc     de
        ret
""", """        ld      (de),a
        inc     de
        ld      a,1
        ld      (de),a
        inc     de
        dec     a
        ld      (de),a
        inc     de
        ret
""", ["enter"])
        self.assertNotEqual(bytes(m.written[NEX]), nxc.original_with_pokes(self.patch, self.tap, []), "a menu that starts with its lines on passed")
        m = broken("        call    z,md_fix_with           ; the main line is off: on with this one\n", "", ["3", "enter"])
        self.assertNotEqual(bytes(m.written[NEX]), nxc.apply(self.patch, game=self.tap, colours="Painted"),
                            "a set that does not turn the fix on passed")
        m = broken("        jp      md_rules.fail           ; the main line off: every set and toggle off\n", "        ret\n", ["3", "2", "enter"])
        self.assertEqual(value(m.screens[-2], "Enhanced colours"), "[ ON]", "the sets left on passed")


if __name__ == "__main__":
    unittest.main()
