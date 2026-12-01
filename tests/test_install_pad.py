"""INSTALL.NEX with a pad alone (firmware/inst_pad.asm), on the Z80 harness: the ident, the menu, every question and
every "press any key" by a Kempston joystick's directions and FIRE (a Mega Drive pad's A for the info page, C for No),
each job leaving the card byte for byte as the same job by the keyboard does. The menu's bar starts on UPDATE when nxc
is on the card, else INSTALL; a question that adds starts on Yes, one that takes away on No, and REMOVE asks once more
whether to take nxc off at all. The bars appear from the pad's first touch; the keyboard's keys are as they were.
No joystick ($FF), opposite directions ($1F) and FIRE stuck down make nothing happen by themselves."""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import install_harness as ih  # noqa: E402
import test_install_jobs as J  # noqa: E402
import test_nxc_launcher as TL  # noqa: E402
from test_install_nex import HAVE_ALL, flat  # noqa: E402

LIME = 1                                                # install_art.asm's C_LIME, Layer 2's index
OPT_Y, OPT_STEP, OPT_TEXT_X, FOOT_Y = 128, 22, 136, 236
MENU_FOOT = "1-4 or ↑↓ FIRE choose  I A info"
ASK_KEYS = "Y or N, or ↑↓ and FIRE"


def menu_bar(rows) -> int | None:
    """The menu's stop in the bar: 0 to 3 a job's words, 4 the footer's info; None when there is none."""
    for i in range(4):
        if rows[OPT_Y + OPT_STEP * i + 8][OPT_TEXT_X - 2] == LIME:
            return i
    if rows[FOOT_Y + 8][(320 - 31 * 8) // 2 + 27 * 8 - 2] == LIME:
        return 4
    return None


def ask_bar(rows) -> int | None:
    """A question's line in the bar: 0 Yes, 1 No; None when there is none."""
    for i in range(2):
        if rows[192 + 12 * i + 8][17] == LIME:
            return i
    return None


@unittest.skipUnless(HAVE_ALL, "needs sjasmplus and the z80 package")
class Pad(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.nex, cls.symbols = ih.assemble()

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR"))
        self.base = Path(self.dir.name)

    def tearDown(self):
        self.dir.cleanup()

    stock = J.Jobs.stock
    copy = J.Jobs.copy
    to_b = J.Jobs.to_b

    def run_nex(self, root: Path, keys, quit=False, pad=0, **kw) -> ih.InstallMachine:
        machine = ih.InstallMachine(self.nex, self.symbols, ih.Card(root), keys=list(keys), pad=pad,
                                    pictures=True, **kw).run()
        self.assertEqual(machine.clean(), [])
        if not quit:
            self.assertIn("Press any key or button to restart", flat(machine))
        return machine

    def same_as_keyboard(self, root: Path, pad_keys, keys) -> tuple[ih.InstallMachine, ih.InstallMachine]:
        """The pad's keys on the card, the keyboard's on a copy: the same card after, and the same words said."""
        other = self.copy(root, root.name + "-keys")
        a = self.run_nex(root, pad_keys)
        b = self.run_nex(other, keys)
        self.assertEqual(J.card_tree(root), J.card_tree(other))
        self.assertEqual(flat(a), flat(b))
        return a, b

    def test_the_ident_skipped_by_fire(self):
        root = self.stock("ident")
        machine = ih.InstallMachine(self.nex, self.symbols, ih.Card(root), keys=["4"], pad=0, ident_pad=True)
        machine.run()
        self.assertEqual(machine.clean(), [])
        self.assertLess(machine.ident_reads, 10)

    def test_install_with_fire_twice(self):
        """A card without nxc: the bar starts on INSTALL; FIRE, then FIRE at its question (Yes: the patches copied),
        then FIRE to restart: as 1, Y, ENTER."""
        root = self.stock("install")
        a, _ = self.same_as_keyboard(root, ["joy_fire", "joy_fire", "joy_fire"], ["1", "y", "enter"])
        self.assertIsNone(menu_bar(a.pictures[0]))                          # (no bar until the pad is touched)
        self.assertEqual(TL.read(a.pictures[0], (320 - 31 * 8) // 2, FOOT_Y, 31), MENU_FOOT)
        self.assertEqual(ask_bar(a.pictures[1]), 0)                         # Yes, from the pad's touch
        self.assertEqual(TL.read(a.pictures[1], 24, 192, 20), "Y  Yes, copy them")
        self.assertEqual(TL.read(a.pictures[1], 24, 204, 20), "N  No")
        self.assertEqual(TL.read(a.pictures[1], 16, 218, 24), ASK_KEYS)
        self.assertIn("nxc/same (1985)(y)/same.nxc", J.card_tree(root))

    def test_install_without_the_patches(self):
        """Down to No and FIRE: as 1, N."""
        root = self.stock("nocopy")
        self.same_as_keyboard(root, ["joy_fire", "joy_down", "joy_fire", "joy_fire"], ["1", "n", "enter"])
        self.assertNotIn("nxc/same (1985)(y)", J.card_tree(root))

    def test_c_is_no(self):
        root = self.stock("c")
        self.same_as_keyboard(root, ["joy_fire", "joy_c", "joy_fire"], ["1", "n", "enter"])

    def test_update_on_an_installed_card(self):
        """nxc on the card: the bar starts on UPDATE; FIRE runs it."""
        root = self.stock("update")
        self.run_nex(root, ["1", "y", "enter"])
        self.to_b(root)
        a, _ = self.same_as_keyboard(root, ["joy_down", "joy_fire", "joy_fire"], ["2", "enter"])
        self.assertEqual(menu_bar(a.pictures[1]), 1)                        # (the first touch shows it, no move)

    def test_remove_asks_once_more(self):
        """REMOVE by the pad: down to it, FIRE; its first question's bar on No, FIRE: back to the menu, nothing
        changed; again, up to Yes, FIRE, then FIRE on the patches' question (No): as 3, Y, N."""
        root = self.stock("remove")
        self.run_nex(root, ["1", "y", "enter"])
        before = J.card_tree(root)
        m = self.run_nex(root, ["joy_down", "joy_down", "joy_fire", "joy_fire", "4"], quit=True)
        self.assertEqual(menu_bar(m.pictures[2]), 2)
        self.assertEqual(ask_bar(m.pictures[3]), 1)
        self.assertEqual(TL.read(m.pictures[3], 24, 192, 20), "Y  Yes, take it off")
        self.assertEqual(TL.read(m.pictures[3], 24, 204, 20), "N  No, leave it on")
        self.assertEqual(J.card_tree(root), before)
        self.assertIn("Take nxc off this card?", flat(m))
        self.same_as_keyboard(root, ["joy_down", "joy_down", "joy_fire", "joy_up", "joy_fire", "joy_fire",
                                     "joy_fire"], ["3", "y", "n", "enter"])
        self.assertNotIn("dot/nxcload", J.card_tree(root))
        self.assertIn("nxc/same (1985)(y)/same.nxc", J.card_tree(root))

    def test_remove_by_the_keyboard_asks_too(self):
        """3, then N (or ENTER): back to the menu, nothing changed."""
        root = self.stock("rkeys")
        self.run_nex(root, ["1", "y", "enter"])
        before = J.card_tree(root)
        for answer in ("n", "enter"):
            with self.subTest(answer=answer):
                m = self.run_nex(root, ["3", answer, "4"], quit=True, pad=0xFF)
                self.assertEqual(J.card_tree(root), before)
                self.assertIsNone(ask_bar(m.pictures[1]))                   # (no bar: the keyboard's screen)
                self.assertEqual(TL.read(m.pictures[1], 16, 218, 24), ASK_KEYS)

    def test_info_by_a_and_by_the_bar(self):
        """A: the info page; any button back; then the bar down to the footer's info, FIRE."""
        root = self.stock("info")
        m = self.run_nex(root, ["joy_a", "joy_fire", "joy_down", "joy_down", "joy_down", "joy_down", "joy_down",
                                "joy_fire", "joy_c", "4"], quit=True)
        self.assertEqual(TL.read(m.pictures[1], 24, FOOT_Y, 34), "Press any key or button to go back")
        self.assertEqual(menu_bar(m.pictures[2]), 0)                        # (back: the bar where it starts)
        self.assertEqual(menu_bar(m.pictures[7]), 4)
        self.assertEqual(TL.read(m.pictures[8], 24, FOOT_Y, 34), "Press any key or button to go back")

    def test_joystick_mode(self):
        """Joystick 1 in Mega Drive mode while INSTALL.NEX is up, so the pad's A arrives whatever the card set (cursor,
        as the owner's cards have it); NextREG $05 put back as it was before the Next restarts. In I/O mode, no pad."""
        for nr05 in (0x81, 0x41, 0x05):
            with self.subTest(nr05=hex(nr05)):
                root = self.stock("mode%d" % nr05)
                m = self.run_nex(root, ["joy_a", "joy_fire", "4"], quit=True, nr05=nr05)
                self.assertEqual(TL.read(m.pictures[1], 24, FOOT_Y, 34), "Press any key or button to go back")
                self.assertEqual(m.nextregs[0x05], nr05)
        root = self.stock("modeio")
        m = self.run_nex(root, ["joy_a", "4"], quit=True, nr05=0xC9)
        self.assertEqual(TL.read(m.pictures[1], (320 - 31 * 8) // 2, FOOT_Y, 31), MENU_FOOT)   # (no info page)
        self.assertEqual(m.nextregs[0x05], 0xC9)

    def test_nothing_acts_by_itself(self):
        """No joystick, opposite directions, FIRE stuck down: each job by the keyboard as without a pad, no bar."""
        for pad in (0xFF, 0x1F, 0x10):
            with self.subTest(pad=pad):
                root = self.stock("none%d" % pad)
                other = self.copy(root, "none%d-plain" % pad)
                a = self.run_nex(root, ["1", "y", "enter"], pad=pad)
                b = self.run_nex(other, ["1", "y", "enter"], pad=0xFF)
                self.assertEqual(J.card_tree(root), J.card_tree(other))
                self.assertEqual(flat(a), flat(b))
                self.assertIsNone(menu_bar(a.pictures[0]))
                self.assertIsNone(ask_bar(a.pictures[1]))


if __name__ == "__main__":
    unittest.main()
