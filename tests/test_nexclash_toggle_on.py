"""The .NEXCLASH dot command with INF1's toggle_on_N (spec, "INF1"), on the Z80 harness: the toggle line of choice N
shows that name and reads [ ON] with its set not chosen and [OFF] with it chosen, the other way round, while the build
is unchanged: chosen, exactly what tools/nxc.py makes with the set; not, the base. A toggle of another choice, and a
patch without the key, are as before (the menu's text the same as the loader's before it). With rules, the help's
"Also on" / "Also off" for that line says it under its name, the other way round. A broken loader is caught."""
from __future__ import annotations

import subprocess
import unittest

import test_nexclash_dot as T
import test_nexclash_ram as RAM
import test_nxc_ram as R

H = T.H
nxc = T.nxc
NEX = T.NEX


@T.needs_tools
@unittest.skipUnless(T.ZX0_TOOL.exists(), "the zx0 compressor is missing: set NXC_ZX0_DIR")
class ToggleOn(T.Base):
    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        # Lines: 1 Lives, 2 the fix, 3 Music off (choice 1), 4 Quiet (choice 2).
        cls.plain, cls.nex, cls.tap, _ = R.build(big=False, toggles={"Music off": [(0x2500, 0x55)], "Quiet": [(0x2600, 0x66)]},
                                               trainers=[("Lives", [(2, 0x2010, 0xAB)])])
        cls.patch = nxc.set_field(cls.plain, cls.tap, "toggle_on_1", "Music")
        assert [l[1] for l in nxc.menu_lines(cls.patch)] == ["Lives", "Colour clash fix", "Music", "Quiet"]

    def go(self, keys, patch=None, binary=None, symbols=None):
        m = self.machine({"patch.nxc": patch or self.patch, "game.tap": self.tap}, keys=keys, binary=binary, symbols=symbols)
        failed, message = m.run('"patch.nxc"')
        self.assertFalse(failed, message)
        self.assertEqual(m.clean(), [])
        return m

    def test_the_name_and_the_other_way_round(self) -> None:
        m = self.go(["enter"])
        self.assertIn(T.row("3", "Music", "[ ON]"), m.screens[1])
        self.assertIn(T.row("4", "Quiet", "[OFF]"), m.screens[1])
        self.assertNotIn("Music off", m.screens[1])
        self.assertEqual(bytes(m.written[NEX]), nxc.apply(self.patch, game=self.tap))
        self.assertEqual(bytes(m.written[NEX]), self.nex)
        m = self.go(["3", "enter"])
        self.assertIn(T.row("3", "Music", "[OFF]"), m.screens[-2])
        self.assertEqual(bytes(m.written[NEX]), nxc.apply(self.patch, game=self.tap, toggles=["Music off"]))
        self.assertNotEqual(bytes(m.written[NEX]), self.nex)
        m = self.go(["3", "3", "enter"])
        self.assertIn(T.row("3", "Music", "[ ON]"), m.screens[-2])
        self.assertEqual(bytes(m.written[NEX]), self.nex)
        for keys, toggles in ((["4", "enter"], ["Quiet"]), (["3", "4", "enter"], ["Music off", "Quiet"]), (["1", "3", "enter"], ["Music off"])):
            with self.subTest(keys=keys):
                m = self.go(keys)
                self.assertIn(T.row("4", "Quiet", "[ ON]" if "4" in keys else "[OFF]"), m.screens[-2])
                self.assertEqual(bytes(m.written[NEX]), nxc.apply(self.patch, game=self.tap, toggles=toggles,
                                                                  chosen=[1] if "1" in keys else None))

    def test_another_choice(self) -> None:
        patch = nxc.set_field(self.plain, self.tap, "toggle_on_2", "Hush")
        m = self.go(["4", "enter"], patch=patch)
        self.assertIn(T.row("3", "Music off", "[OFF]"), m.screens[1])
        self.assertIn(T.row("4", "Hush", "[ ON]"), m.screens[1])
        self.assertIn(T.row("4", "Hush", "[OFF]"), m.screens[-2])
        self.assertEqual(bytes(m.written[NEX]), nxc.apply(patch, game=self.tap, toggles=["Quiet"]))

    def test_without_the_key_as_before(self) -> None:
        binary, symbols = RAM.old_loader("HEAD")
        old_date = next(l for l in subprocess.run(["git", "-C", str(T.ROOT), "show", "HEAD:firmware/nexclash.asm"], capture_output=True,
                                                    check=True, text=True).stdout.splitlines() if "define  LOADER_DATE" in l).split('"')[1]
        for keys in (["enter"], ["3", "enter"], ["4", "3", "enter"]):
            with self.subTest(keys=keys):
                new = self.go(keys, patch=self.plain)
                old = self.go(keys, patch=self.plain, binary=binary, symbols=symbols)
                self.assertEqual([s.replace(old_date, T.LOADER_DATE) for s in old.screens], new.screens)
                self.assertEqual(bytes(new.written[NEX]), bytes(old.written[NEX]))
                self.assertIn(T.row("3", "Music off", "[ ON]" if "3" in keys else "[OFF]"), new.screens[-2])

    def test_with_rules(self) -> None:
        # Quiet excludes Music off: Music off chosen (Music [OFF]), then Quiet on turns its set off, and the help says
        # so under its name, the other way round.
        plain, _, tap, _ = R.build(big=False, toggles={"Music off": [(0x2500, 0x55)], "Quiet": [(0x2600, 0x66)]},
                                   rules=[(nxc.RULE_EXCLUDES, "Quiet", "Music off")])
        patch = nxc.set_field(plain, tap, "toggle_on_1", "Music")
        m = self.go(["2", "3", "enter"], patch=patch)            # lines: 1 the fix, 2 Music, 3 Quiet
        self.assertIn("Also on: Music", m.screens[-2])
        self.assertNotIn("Also off: Music off", m.screens[-2])
        self.assertIn(T.row("2", "Music", "[ ON]"), m.screens[-2])
        self.assertEqual(bytes(m.written[NEX]), nxc.apply(patch, game=tap, toggles=["Quiet"]))

    def test_a_broken_loader(self) -> None:
        # The line's value not turned round: [OFF] with its set not chosen, which the test sees.
        binary, symbols = H.assemble([("""        ld      a,c
        ret     z
        ifndef MENU_FIX_KEY
""", """        ld      a,c
        ret
        ifndef MENU_FIX_KEY
""")])
        m = self.go(["enter"], binary=binary, symbols=symbols)
        self.assertNotIn(T.row("3", "Music", "[ ON]"), m.screens[1])
        self.assertIn(T.row("3", "Music", "[OFF]"), m.screens[1])
        # Its name not taken: the set's own.
        binary, symbols = H.assemble([("""        call    mp_ton_note
""", "")])
        m = self.go(["enter"], binary=binary, symbols=symbols)
        self.assertIn(T.row("3", "Music off", "[OFF]"), m.screens[1])


if __name__ == "__main__":
    unittest.main()
