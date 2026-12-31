"""The .NEXCLASH dot command with toggles (SET2 kinds 3 and 4), on the Z80 harness: the menu's lines and numbering, each
toggle alone and with a colour set and a trainer, against tools/nxc.py byte for byte; the third choice refused at the menu;
[N/A] with the fix off; and the loader before toggles, which offers no line and makes the base. Controls restore a mistake
in the loader and show the tests catch it."""
from __future__ import annotations

import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

import test_nexclash_dot as T
import test_nxc_toggle as TG

H = T.H
nxc = T.nxc
NEX, Z80 = T.NEX, T.Z80
TMP = os.environ.get("TMPDIR")
SMOOTH = [(0x2100, 0x11), (0x2101, 0x22)]
LIFT = [(0x2200, 0x33)]
PAINT = [(0x2050, 0x5A)]
LIVES = [(0x2010, 0xAB)]


def assemble_text(text: str):
    """A loader's binary and symbols from its source text."""
    with tempfile.TemporaryDirectory(dir=TMP) as d:
        src = Path(d) / "nexclash.asm"; src.write_text(text)
        out, sym = Path(d) / "NEXCLASH", Path(d) / "nexclash.sym"
        subprocess.run(["sjasmplus", "--nologo", f"--raw={out}", f"--sym={sym}", str(src)], check=True, capture_output=True)
        symbols = {m.group(1): int(m.group(2), 16) & 0xFFFF for m in re.finditer(r"(\S+): EQU 0x([0-9A-Fa-f]+)", sym.read_text())}
        return out.read_bytes(), symbols


@T.needs_tools
@unittest.skipUnless(T.ZX0_TOOL.exists(), "the zx0 compressor is missing: set NXC_ZX0_DIR")
class ToggleLoader(T.Base):
    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.patch, cls.nex, cls.tap = TG.build({"Smooth scrolling": (SMOOTH, False), "Fix the lift": (LIFT, True)},
                                               colours={"Painted": PAINT}, trainers=[("Lives", [(2, 0x2010, 0xAB)])],
                                               proof={"toggle_1": "the lift no longer sticks"})

    def go(self, keys, patch=None, **options):
        m = self.machine({"patch.nxc": patch or self.patch, "game.tap": self.tap}, keys=keys, **options)
        failed, message = m.run('"patch.nxc"')
        return m, failed, message

    def want(self, *changes):
        return TG.variant(self.nex, [c for ch in changes for c in ch])

    def test_the_menu_lines(self) -> None:
        m, failed, message = self.go(["enter"])
        self.assertFalse(failed, message)
        menu = m.screens[1]
        for line in ("1 Lives", T.row("2", "Colour clash fix", "[ ON]"), T.row("3", "Enhanced colours", "[OFF]"),
                     T.row("4", "Smooth scrolling", "[OFF]"), T.row("5", "Fix the lift", "[OFF]")):
            self.assertIn(line, menu)
        self.assertEqual(bytes(m.written[NEX]), self.nex)

    def test_each_and_together(self) -> None:
        for keys, changes, apply_args in (
                (["4", "enter"], [SMOOTH], dict(toggles=["Smooth scrolling"])),
                (["5", "enter"], [LIFT], dict(toggles=["Fix the lift"])),
                (["4", "5", "enter"], [SMOOTH, LIFT], dict(toggles=["Smooth scrolling", "Fix the lift"])),
                (["3", "4", "enter"], [PAINT, SMOOTH], dict(toggles=["Smooth scrolling"], colours="Painted")),
                (["1", "4", "enter"], [SMOOTH, LIVES], dict(toggles=["Smooth scrolling"], chosen=[1])),
                (["4", "4", "enter"], [], dict())):
            with self.subTest(keys=keys):
                m, failed, message = self.go(keys)
                self.assertFalse(failed, message)
                self.assertEqual(m.clean(), [])
                self.assertEqual(bytes(m.written[NEX]), self.want(*changes))
                self.assertEqual(bytes(m.written[NEX]), nxc.apply(self.patch, game=self.tap, **apply_args))

    def test_a_third_choice(self) -> None:
        """No limit on how many are on, without an OPR1 too: until 26.12.30 the third key did nothing."""
        for keys in (["3", "4", "5"], ["4", "5", "3"]):
            with self.subTest(keys):
                m, failed, message = self.go([*keys, "enter"])
                self.assertFalse(failed, message)
                for line in (T.row("3", "Enhanced colours", "[ ON]"), T.row("4", "Smooth scrolling", "[ ON]"), T.row("5", "Fix the lift", "[ ON]")):
                    self.assertIn(line, m.screens[-2])
                self.assertEqual(bytes(m.written[NEX]), self.want(PAINT, SMOOTH, LIFT))
                self.assertEqual(bytes(m.written[NEX]), nxc.apply(self.patch, game=self.tap, colours="Painted", toggles=["Smooth scrolling", "Fix the lift"]))
        m, failed, message = self.go(["4", "5", "4", "3", "enter"])                # one off again
        self.assertEqual(bytes(m.written[NEX]), self.want(LIFT, PAINT))

    def test_the_fix_off_turns_it_off(self) -> None:
        m, failed, message = self.go(["4", "2", "enter"])
        self.assertFalse(failed, message)
        self.assertIn(T.row("4", "Smooth scrolling", "[OFF]"), m.screens[-2])
        want = nxc.original_with_pokes(self.patch, self.tap, [])
        self.assertEqual(list(m.written), [T.fix_off_name(want)])            # never the fixed build
        self.assertEqual(bytes(m.written[T.fix_off_name(want)]), want)

    def test_the_loader_before_toggles(self) -> None:
        old = subprocess.run(["git", "-C", str(T.ROOT), "show", "e018c42:firmware/nexclash.asm"], capture_output=True, text=True, check=True).stdout
        binary, symbols = assemble_text(old)
        m = self.machine({"patch.nxc": self.patch, "game.tap": self.tap}, keys=["4", "enter"], binary=binary, symbols=symbols)
        failed, message = m.run('"patch.nxc"')
        self.assertFalse(failed, message)
        self.assertNotIn("Smooth scrolling", m.screens[1])
        self.assertEqual(bytes(m.written[NEX]), self.nex)

    def test_controls(self) -> None:
        # The limit of two back: the third key does nothing.
        binary, symbols = H.assemble([("""        ld      a,255                       ; no limit""", """        ld      a,2                         ; no limit""")])
        m = self.machine({"patch.nxc": self.patch, "game.tap": self.tap}, keys=["3", "4", "5", "enter"], binary=binary, symbols=symbols)
        failed, message = m.run('"patch.nxc"')
        self.assertTrue(failed or bytes(m.written.get(NEX, b"")) != self.want(PAINT, SMOOTH, LIFT), "a loader refusing a third choice passed")
        # A toggle's slot left with the colours' kind: the wrong block found, or none.
        binary, symbols = H.assemble([("""        ld      hl,slot_kinds+KINDS
        add     hl,bc
        ld      (hl),a
""", """        ld      hl,slot_kinds+KINDS
        add     hl,bc
""")])
        m = self.machine({"patch.nxc": self.patch, "game.tap": self.tap}, keys=["4", "enter"], binary=binary, symbols=symbols)
        failed, message = m.run('"patch.nxc"')
        self.assertTrue(failed or bytes(m.written.get(NEX, b"")) != self.want(SMOOTH), "a loader not saying a slot's kind passed")


if __name__ == "__main__":
    unittest.main()
