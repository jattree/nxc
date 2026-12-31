"""The launcher with a pad alone (firmware/launch.asm, launch_box.asm, launch_box0.asm), on the Z80 harness: a Kempston
joystick or a Mega Drive pad in Kempston mode does everything the keyboard does, with its directions and FIRE alone.
In the list FIRE plays as it is let go, and held HOLD_FRAMES opens the actions box (START opens it at once); the box
reaches the detail card, a favourite, the view, a jump by letter, the credits, the update and the main menu. The hints
name the keys of whichever was used last, keyboard or pad, where both do not fit; the card's and the box's show both.
The pad that chose a game is handed to the loader in NextREG $7F. No joystick ($FF), opposite directions ($1F) and a
button stuck down make nothing happen by themselves on any screen."""
from __future__ import annotations

import re
import shutil
import sys
import unittest

import test_nxc_launcher as TL
from test_nxc_launcher import KEYS1_Y, KEYS2_Y, INFO_KEYS_Y, read

PIC_X, PIC_Y = TL.PIC[0], TL.PIC[1]
BX_X, BX_Y, BX_STEP = PIC_X + 8, PIC_Y + 9, 13
KEYBOARD_1 = "ENTER play 0 all F fav BREAK menu"
KEYBOARD_2 = "A-Z jump 6 7 move 5 8 page I info"
PAD_1 = "FIRE play  hold FIRE or START actions"
PAD_2 = "↑↓ move ←→ page A info C menu"
CARD_1 = "6 7 ↑↓ scroll 5 8 ←→ page"
CARD_2 = "C A credits BREAK FIRE C back"
BOX_1 = "6 7 ↑↓ choose 5 8 ←→ change"
BOX_2 = "ENTER FIRE do BREAK C close"
PRESS_ANY = "Press any key or button to go back"


def box(rows) -> list[str]:
    """The actions box's lines, words and key, as they read; none if it is not up (no line in the bar)."""
    if marked(rows) is None:
        return []
    out = []
    for i in range(8):
        y = BX_Y + BX_STEP * i
        text = read(rows, BX_X, y, 18)
        if not text:
            break
        out.append(re.sub(r" {2,}", "  ", text))
    return out


def marked(rows) -> int | None:
    """The box's line in the lime bar."""
    for i in range(8):
        y = BX_Y + BX_STEP * i
        if rows[y + 8][PIC_X + 4] == TL.LIME:
            return i
    return None


def hold_frames() -> int:
    text = (TL.ROOT / "firmware" / "launch.asm").read_text()
    return int(re.search(r"^HOLD_FRAMES\s+equ (\d+)", text, re.M).group(1))


class Base(TL.Base):
    WANT = TL.TestInfo.WANT

    def one(self):
        return TL.TestEnd.one(self)

    def many(self, n=40):
        lines, files = TL.TestList.many(self, n)
        return self.card(lines, files)


class TestList(Base):
    def test_a_tap_of_fire_plays_as_it_is_let_go(self) -> None:
        """FIRE down for less than the hold, then let go: the game, as ENTER; NextREG $7F says the pad chose it."""
        root, line = self.one()
        m = self.run_it(root, [("wait", 10), ("key", "joy_fire", 3)])
        g = TL.L.read_games(("\r\n".join([TL.L.GAMES_MAGIC, line]) + "\r\n").encode())[0]
        self.assertEqual(m.handoff(), TL.L.handoff_for(g))
        self.assertEqual(m.integer_vars, {6: 1})
        self.assertEqual(m.nextregs.get(0x7F), 0x50)

    def test_enter_plays_and_says_the_keyboard(self) -> None:
        root, _ = self.one()
        m = self.run_it(root, [("wait", 10), ("key", "joy_down"), ("wait", 5), ("key", "enter")])
        self.assertEqual(m.integer_vars, {6: 1})
        self.assertEqual(m.nextregs.get(0x7F), 0x4C)                      # 'L': NXC Games chose it, by the keys

    def test_fire_does_nothing_until_it_is_let_go(self) -> None:
        """Held, FIRE has not played yet; held to the hold, it opens the box and never plays."""
        root, _ = self.one()
        h = hold_frames()
        m = self.run_it(root, [("wait", 10), ("key", "joy_fire", h + 20), ("wait", 10), ("key", "joy_c"), ("wait", 10),
                               ("key", "space")])
        self.assertEqual(box(m.shots[2])[0], "Info card  I")
        self.assertIsNone(m.handoff())
        self.assertEqual(m.integer_vars, {6: 0})

    def test_a_hold_just_short_still_plays(self) -> None:
        root, _ = self.one()
        m = self.run_it(root, [("wait", 10), ("key", "joy_fire", hold_frames() - 3)])
        self.assertEqual(m.integer_vars, {6: 1})
        self.assertEqual(m.nextregs.get(0x7F), 0x50)

    def test_start_opens_the_box_and_c_closes_it(self) -> None:
        root, _ = self.one()
        m = self.run_it(root, [("wait", 10), ("key", "joy_start"), ("wait", 10), ("key", "joy_c"), ("wait", 10),
                               ("key", "joy_start"), ("wait", 10), ("key", "joy_start"), ("wait", 10), ("key", "space")])
        self.assertEqual(box(m.shots[2]), ["Info card  I", "Fav: off  F", "View: ready  0", "Jump to: A  A-Z",
                                           "Credits  C", "Check updates  U", "Main menu", "Close"])
        self.assertEqual(marked(m.shots[2]), 0)
        self.assertEqual(read(m.shots[2], 8, KEYS1_Y, 37), BOX_1)
        self.assertEqual(read(m.shots[2], 8, KEYS2_Y, 37), BOX_2)
        self.assertEqual(box(m.shots[4]), [])                                  # closed: the list again
        self.assertEqual(read(m.shots[4], 8, KEYS1_Y, 37), PAD_1)
        self.assertEqual(box(m.shots[6])[0], "Info card  I")                   # START: the box again,
        self.assertEqual(box(m.shots[8]), [])                                  # and START closes it too
        self.assertEqual(m.integer_vars, {6: 0})

    def test_the_footer_names_the_keys_of_the_last_used(self) -> None:
        """The keyboard's lines as the launcher starts; the pad's once it is touched; the keyboard's again at a key."""
        root = self.many(40)
        m = self.run_it(root, [("wait", 10), ("key", "joy_down"), ("wait", 5), ("key", "6"), ("wait", 5),
                               ("key", "joy_right"), ("wait", 5), ("key", "space")])
        self.assertEqual([read(m.shots[i], 8, KEYS1_Y, 37) for i in (1, 3, 5, 7)],
                         [KEYBOARD_1, PAD_1, KEYBOARD_1, PAD_1])
        self.assertEqual([read(m.shots[i], 8, KEYS2_Y, 37) for i in (1, 3, 5, 7)],
                         [KEYBOARD_2, PAD_2, KEYBOARD_2, PAD_2])
        self.assertEqual([m.var("cursor", at=i) for i in (3, 5, 7)], [1, 2, 17])

    def test_c_goes_back_to_the_menu(self) -> None:
        root, _ = self.one()
        m = self.run_it(root, [("wait", 10), ("key", "joy_c")])
        self.assertIsNone(m.handoff())
        self.assertEqual(m.integer_vars, {6: 0})
        self.assertIsNone(m.error)

    def test_a_opens_the_card(self) -> None:
        root, _ = self.one()
        m = self.run_it(root, [("wait", 10), ("key", "joy_a"), ("wait", 10), ("key", "joy_c"), ("wait", 10),
                               ("key", "space")])
        self.assertEqual(read(m.shots[2], 16, 62, 10), "Alpha Game")
        self.assertEqual(read(m.shots[2], 8, KEYS1_Y, 37), CARD_1)
        self.assertEqual(read(m.shots[2], 8, KEYS2_Y, 37), CARD_2)
        self.assertEqual(read(m.shots[4], 8, KEYS1_Y, 37), PAD_1)              # C: back to the list
        self.assertEqual(m.integer_vars, {6: 0})


class TestBack(Base):
    """`.nxc back`, which NXCHAND.BAS runs when the loader's menu was left (BACK, C or BREAK): the list again, with no
    ident, on the game played last if the view has it."""

    def test_on_the_game_played_last(self):
        root = self.many(40)
        games = TL.L.read_games((root / "nxc" / "_games" / "GAMES.TXT").read_bytes())
        (root / "nxc" / "_games" / "RECENT.TXT").write_bytes(TL.L.recent_bytes(games, [25, 3], 1))
        m = self.run_it(root, [("wait", 10), ("key", "space")], argument="back", opts=1)
        self.assertEqual(m.var("ident_on", 1, at=1), 0)
        self.assertEqual(m.var("all_mode", 1, at=1), 1)
        self.assertEqual(m.var("cursor", at=1), 25)
        self.assertEqual(read(m.shots[1], TL.LIST_X, TL.LIST_Y + TL.ROW_H * (25 - m.var("top", at=1)), 12),
                         games[25]["title"][:12])
        self.assertEqual(m.integer_vars, {6: 0})

    def test_a_game_the_view_has_not(self):
        """Played last but not in the view shown (the ready view, and it is not ready): the first game."""
        lines, files = TL.TestList.many(self, 40, ready_every=2)
        root = self.card(lines, files)
        games = TL.L.read_games((root / "nxc" / "_games" / "GAMES.TXT").read_bytes())
        odd = next(i for i, g in enumerate(games) if not (root / "nxc" / g["folder"]).exists()
                   or not any((root / "nxc" / g["folder"]).iterdir()))
        (root / "nxc" / "_games" / "RECENT.TXT").write_bytes(TL.L.recent_bytes(games, [odd], 0))
        m = self.run_it(root, [("wait", 10), ("key", "space")], argument="back")
        self.assertEqual(m.var("cursor", at=1), 0)

    def test_nothing_played(self):
        root = self.many(10)
        m = self.run_it(root, [("wait", 10), ("key", "joy_down"), ("wait", 5), ("key", "joy_fire")], argument="back")
        self.assertEqual(m.var("cursor", at=1), 0)
        self.assertEqual(m.integer_vars, {6: 1})


class TestHandOff(unittest.TestCase):
    """sdcard/nextzxos/NXCHAND.BAS is tools/nxc.py's handoff_bas(): line 0 the .nex, lines 2 to 7 the
    snapshot loader's own defaults saved for a game with no options, so that its page does not show, and past them if
    .metadata is missing; line 1 the loader's menu left (%x=3) to 9000, which runs `.nxc back` and starts the game chosen there, or ends the program (9002)."""

    def test_its_lines(self):
        sys.path.insert(0, str(TL.ROOT / "tools"))
        import nxc
        data = (TL.ROOT / "sdcard" / "nextzxos" / "NXCHAND.BAS").read_bytes()
        self.assertEqual(data, nxc.handoff_bas())
        prog, lines, at = data[128:], {}, 0
        words = {0xfa: "IF ", 0xcb: " THEN ", 0xfb: "CLS", 0xec: "GO TO ", 0xd5: "MERGE ", 0xa0: "CD ",
                 0xe9: "DIM ", 0xd3: "OPEN #", 0xd4: "CLOSE #", 0xfe: "RETURN ", 0xcc: " TO ", 0x90: "ON ", 0x8f: "ERROR "}
        while at < len(prog):
            n, size = prog[at] << 8 | prog[at + 1], prog[at + 2] | prog[at + 3] << 8
            code, text, i = prog[at + 4:at + 4 + size], "", 0
            while i < len(code) - 1:
                if code[i] == 0x0E:
                    i += 6
                    continue
                text += words.get(code[i], chr(code[i]))
                i += 1
            lines[n] = text
            at += 4 + size
        self.assertEqual(lines, {
            0: 'IF %x=1 THEN CLS:.nexload nexclash.nex',
            1: 'IF %x=3 THEN GO TO 9000',
            2: 'ON ERROR CLOSE #2:ON ERROR :GO TO 8',
            3: 'DIM v$(100):OPEN #2,"v>v$"',
            4: '.metadata r "c:/tmp/nexclash.z80" LOAD',
            5: 'RETURN #2 TO n:CLOSE #2',
            6: 'IF n<10 THEN .metadata w "c:/tmp/nexclash.z80" LOAD l0001E0000 0',
            7: 'ON ERROR ',
            9000: '%x=0',
            9001: '.nxc back:IF %g THEN MERGE "c:/tmp/nxcgame.bas":CD d$:.$ nxcload p$:CD "c:/tmp":GO TO 0',
            9002: 'GO TO 9999'})


class TestCard(Base):
    def test_its_keys_both_ways(self) -> None:
        """The card's footer names both; I opens it, A goes on to the credits, FIRE goes back from the card and any
        button from the credits."""
        root, _ = self.one()
        m = self.run_it(root, [("wait", 10), ("key", "i"), ("wait", 10), ("key", "joy_a"), ("wait", 10),
                               ("key", "joy_fire"), ("wait", 10), ("key", "joy_a"), ("wait", 10), ("key", "joy_fire"),
                               ("wait", 10), ("key", "space")])
        self.assertEqual(read(m.shots[2], 8, KEYS1_Y, 37), CARD_1)
        self.assertEqual(read(m.shots[2], 8, KEYS2_Y, 37), CARD_2)
        TL.TestInfo.check_page(self, m.shots[4])                               # A: the credits
        self.assertEqual(read(m.shots[4], 24, KEYS2_Y, 34), PRESS_ANY)
        self.assertEqual(read(m.shots[6], 8, KEYS1_Y, 37), PAD_1)              # any button: the list
        self.assertEqual(read(m.shots[8], 16, 62, 10), "Alpha Game")           # A in the list: the card
        self.assertEqual(read(m.shots[10], 8, KEYS1_Y, 37), PAD_1)             # FIRE: back, and no play
        self.assertIsNone(m.handoff())
        self.assertEqual(m.integer_vars, {6: 0})


class TestBox(Base):
    def test_its_lines_do_what_the_list_does(self) -> None:
        """Info card: the card; Credits: the credits; Main menu: back to the menu."""
        root, _ = self.one()
        m = self.run_it(root, [("wait", 10), ("key", "joy_start"), ("wait", 10), ("key", "joy_fire"), ("wait", 10),
                               ("key", "joy_c"), ("wait", 10), ("key", "joy_start"), ("wait", 10), ("key", "joy_up"),
                               ("wait", 5), ("key", "joy_up"), ("wait", 5), ("key", "joy_up"), ("wait", 5),
                               ("key", "joy_up"), ("wait", 5), ("key", "joy_fire"), ("wait", 10), ("key", "joy_fire"),
                               ("wait", 10), ("key", "joy_start"), ("wait", 10), ("key", "joy_up"), ("wait", 5),
                               ("key", "joy_up"), ("wait", 5), ("key", "joy_fire")])
        self.assertEqual(read(m.shots[4], 16, 62, 10), "Alpha Game")           # Info card
        self.assertEqual(marked(m.shots[10]), 7)                               # up from the first: round to Close,
        self.assertEqual(marked(m.shots[16]), 4)                               # then Main menu, Check, Credits
        TL.TestInfo.check_page(self, m.shots[18])
        self.assertEqual(read(m.shots[20], 8, KEYS1_Y, 37), PAD_1)             # any button: the list
        self.assertEqual(marked(m.shots[26]), 6)                               # Main menu
        self.assertIsNone(m.handoff())
        self.assertEqual(m.integer_vars, {6: 0})
        self.assertIsNone(m.error)

    def test_fav_and_view(self) -> None:
        """Fav: left, right or FIRE make the game a favourite or not, its line saying which; View: left and right
        step the view (the list following behind), as does FIRE; it is kept, as 0 keeps it."""
        root = self.many(10)
        m = self.run_it(root, [("wait", 10), ("key", "joy_start"), ("wait", 10), ("key", "joy_down"), ("wait", 5),
                               ("key", "joy_right"), ("wait", 10), ("key", "joy_fire"), ("wait", 10),
                               ("key", "joy_left"), ("wait", 10), ("key", "joy_down"), ("wait", 5),
                               ("key", "joy_right"), ("wait", 10), ("key", "joy_right"), ("wait", 10),
                               ("key", "joy_left"), ("wait", 10), ("key", "joy_fire"), ("wait", 10), ("key", "joy_c"),
                               ("wait", 10), ("key", "space")])
        self.assertEqual(box(m.shots[4])[1], "Fav: off  F")
        self.assertEqual(box(m.shots[6])[1], "Fav: on  F")
        self.assertEqual(box(m.shots[8])[1], "Fav: off  F")
        self.assertEqual(box(m.shots[10])[1], "Fav: on  F")
        self.assertEqual([box(m.shots[i])[2] for i in (12, 14, 16, 18, 20)],
                         ["View: ready  0", "View: all  0", "View: favs  0", "View: all  0", "View: favs  0"])
        self.assertEqual(m.var("all_mode", 1, at=20), 2)
        self.assertEqual(TL.read(m.shots[16], TL.LIST_X, TL.LIST_Y, 12), "AA Game 00")   # the favourite, behind
        favs = (root / "nxc" / "_games" / "FAVS.TXT").read_bytes()
        self.assertEqual(favs, b"NXC favourites 1\r\nF00\tF00.nxc\r\n")
        self.assertIn(b"view 2", (root / "nxc" / "_games" / "RECENT.TXT").read_bytes())
        self.assertEqual(m.integer_vars, {6: 0})

    def test_jump_by_letter_repeats_while_held(self) -> None:
        """Jump to: right steps to the next letter's first game, left back to the one before; held, it repeats."""
        root = self.many(40)
        m = self.run_it(root, [("wait", 10), ("key", "joy_start"), ("wait", 10), ("key", "joy_down"), ("wait", 5),
                               ("key", "joy_down"), ("wait", 5), ("key", "joy_down"), ("wait", 5),
                               ("key", "joy_right"), ("wait", 10), ("key", "joy_right", 60), ("wait", 10),
                               ("key", "joy_left"), ("wait", 10), ("key", "joy_fire"), ("wait", 10), ("key", "space")])
        titles = sorted("%s Game %02d" % ("ABCDEFGHIJKLMNOPQRSTUVWXYZ"[i % 26] * 2, i) for i in range(40))
        first = lambda letter: titles.index(next(t for t in titles if t[0] == letter))
        self.assertEqual(box(m.shots[8])[3], "Jump to: A  A-Z")
        self.assertEqual(m.var("cursor", at=10), first("B"))
        self.assertEqual(box(m.shots[10])[3], "Jump to: B  A-Z")
        held = m.var("cursor", at=12)
        letter = titles[held][0]
        self.assertGreater(ord(letter) - ord("B"), 5)                          # held a second: many letters on
        self.assertEqual(held, first(letter))
        self.assertEqual(m.var("cursor", at=14), first(chr(ord(letter) - 1)))  # left: the one before
        self.assertEqual(box(m.shots[16]), [])                                 # FIRE on Jump closes it there
        self.assertEqual(m.var("cursor", at=16), first(chr(ord(letter) - 1)))
        self.assertEqual(m.integer_vars, {6: 0})

    def test_the_keyboard_works_in_it(self) -> None:
        """6 7 choose, ENTER does, BREAK closes; a line's key does its line."""
        root = self.many(10)
        m = self.run_it(root, [("wait", 10), ("key", "joy_start"), ("wait", 10), ("key", "6"), ("wait", 5),
                               ("key", "f"), ("wait", 10), ("key", "0"), ("wait", 10), ("key", "space"),
                               ("wait", 10), ("key", "space")])
        self.assertEqual(marked(m.shots[4]), 1)
        self.assertEqual(box(m.shots[6])[1], "Fav: on  F")
        self.assertEqual(box(m.shots[8])[2], "View: all  0")
        self.assertEqual(box(m.shots[10]), [])
        self.assertEqual(read(m.shots[10], 8, KEYS1_Y, 37), "ENTER play 0 favs F fav BREAK menu")
        self.assertEqual(m.integer_vars, {6: 0})

    def test_an_empty_view_has_no_game_lines(self) -> None:
        """In the favourites view with none: View, Credits, Check updates, Main menu, Close; the list's second line
        says where, for the pad."""
        root = self.many(5)
        m = self.run_it(root, [("wait", 10), ("key", "0"), ("wait", 10), ("key", "0"), ("wait", 10),
                               ("key", "joy_start"), ("wait", 10), ("key", "joy_c"), ("wait", 10), ("key", "space")])
        self.assertEqual(read(m.shots[4], TL.LIST_X, TL.LIST_Y + TL.ROW_H, 17), "F marks a game.")
        self.assertEqual(box(m.shots[6]), ["View: favs  0", "Credits  C", "Check updates  U", "Main menu", "Close"])
        self.assertEqual(read(m.shots[8], TL.LIST_X, TL.LIST_Y + TL.ROW_H, 17), "Fav in actions")
        self.assertEqual(m.integer_vars, {6: 0})


class TestJoystickMode(Base):
    """Joystick 1's mode (NextREG $05) as the card's configuration set it: a Mega Drive pad's A and START reach port
    $1F only in Mega Drive mode, so the launcher puts joystick 1 in it while it is up, whatever it was (cursor, as the
    owner's cards have it; Kempston; a Sinclair mode), and puts $05 back exactly as it was at its end, 50/60 Hz and the
    scandoubler untouched; in I/O mode it leaves it alone and reads no pad."""

    def test_every_mode(self) -> None:
        for nr05 in (0x81, 0x85, 0x41, 0x01, 0x49):           # cursor, cursor at 60 Hz, Kempston 1, Sinclair 2, MD 1
            with self.subTest(nr05=hex(nr05)):
                shutil.rmtree(self.tmp / "card", ignore_errors=True)
                root, _ = self.one()
                m = self.run_it(root, [("wait", 10), ("key", "joy_start"), ("wait", 10), ("key", "joy_c"),
                                       ("wait", 10), ("key", "joy_a"), ("wait", 10), ("key", "space"), ("wait", 10),
                                       ("key", "space")], nr05=nr05)
                self.assertEqual(box(m.shots[2])[0], "Info card  I")                    # START arrived
                self.assertEqual(read(m.shots[6], 16, 62, 10), "Alpha Game")            # and A
                self.assertEqual(m.nextregs[0x05], nr05)                                # put back
                self.assertEqual(m.integer_vars, {6: 0})

    def test_io_mode(self) -> None:
        root, _ = self.one()
        m = self.run_it(root, [("wait", 10), ("key", "joy_start"), ("wait", 10), ("key", "joy_fire"), ("wait", 10),
                               ("key", "space")], nr05=0xC9, pad=0)
        self.assertEqual(box(m.shots[2]), [])
        self.assertEqual(read(m.shots[2], 8, KEYS1_Y, 37), KEYBOARD_1)
        self.assertIsNone(m.handoff())
        self.assertEqual(m.nextregs[0x05], 0xC9)


class TestNoJoystick(Base):
    """No joystick ($FF), opposite directions ($1F) and FIRE stuck down ($10): nothing by itself on the list, the
    card, the credits or the check's page, and the keys work."""

    def test_nothing_acts_by_itself(self) -> None:
        for pad in (0xFF, 0x1F, 0x10):
            with self.subTest(pad=pad):
                shutil.rmtree(self.tmp / "card", ignore_errors=True)
                root = self.many(40)
                m = self.run_it(root, [("wait", 120), ("key", "6"), ("wait", 60), ("key", "i"), ("wait", 120),
                                       ("key", "space"), ("wait", 60), ("key", "c"), ("wait", 120), ("key", "x"),
                                       ("wait", 120), ("key", "space")], pad=pad)
                self.assertEqual(m.var("cursor", at=1), 0)
                self.assertEqual(box(m.shots[1]), [])
                self.assertEqual(read(m.shots[1], 8, KEYS1_Y, 37), KEYBOARD_1)
                self.assertEqual(m.var("cursor", at=3), 1)
                self.assertEqual(read(m.shots[5], 16, 62, 10), "AA Game 26")   # the card, still up
                self.assertEqual(read(m.shots[7], 8, KEYS1_Y, 37), KEYBOARD_1)
                TL.TestInfo.check_page(self, m.shots[9])                       # the credits, still up
                self.assertEqual(read(m.shots[11], 8, KEYS1_Y, 37), KEYBOARD_1)
                self.assertIsNone(m.handoff())
                self.assertEqual(m.integer_vars, {6: 0})


if __name__ == "__main__":
    unittest.main()
