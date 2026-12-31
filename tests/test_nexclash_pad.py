"""The loader's menu with a joystick or a Mega Drive pad on the Kempston port, $1F (firmware/nexclash.asm, pad_idle and
the rest after it, in the cache check's page): up and down move a marker over the numbered lines, then PLAY and BACK;
fire does what the marked line's key does, or ENTER on PLAY, BREAK on BACK; left and right step a line of more than two
values; START plays, C goes back, A shows the marked line's help. A button counts only once seen up, so the fire held from
NXC Games, or a stuck one, does nothing. A port that reads as no joystick ($FF, $1F) does nothing, and the menu is as
before; a pad at rest has the keys' row name its buttons too. NextREG $7F at $50 (NXC Games' last key was the pad's)
opens the menu in the pad's view; $50 or $4C (a game NXC Games started) has BREAK, C and BACK end the command with no
error and %X 3, for NXC Games to start again. NextREG $7F is read once at the start and put back to $FF. While the menu
is up joystick 1 is a Mega Drive pad (NextREG $05, MD 1), whatever the owner set it to, and put back after; in I/O mode
it is left alone and never read. The keyboard works as before throughout.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "tools"))
import nexclash_harness as H  # noqa: E402
import nxc  # noqa: E402
import test_nexclash_dot as T  # noqa: E402
import test_nxc_format as F  # noqa: E402

V = HERE / "vectors"
NEX = T.NEX
PATCH = (V / "vector.nxc").read_bytes()
GAME = (V / "game_v3.z80").read_bytes()
CANCELLED = "Cancelled"
BACK_TO_GAMES = 3       # %X after BREAK at the menu of a game NXC Games started

# The vector's menu: TRAINER 3, Lives 4, OPTIONS 6, the fix 7, colours 8, language 9; PLAY in the blank row 10 and BACK
# in the keys' row 11.
LINE_ROWS = [4, 7, 8, 9]
PLAY_ROW, KEYS_ROW = 10, 11
KEYS_TODAY = "ENTER play   BREAK exit"
KEYS_BOTH = "ENTER/FIRE play   BREAK/C back"
PLAY_TEXT = "  PLAY               ENTER/START"
BACK_TEXT = "  BACK                   BREAK/C"
A_ON, A_OFF, A_TEXT, A_PAD = 0x44, 0x42, 0x47, 0x60


def marked(attrs: list[bytes]) -> list[int]:
    """The rows (3 to 21) with the marker on: a cell with blue paper, as no line, head or key has."""
    return [r for r in range(3, 22) if any(a & 0x38 == 0x08 for a in attrs[r])]


def rows(text: str) -> list[str]:
    out = text.split("\n")
    return out + [""] * (24 - len(out))


@T.needs_tools
class Pad(T.Base):
    def run_menu(self, keys, pad=0x00, last_pad=0xFF, patch=PATCH, **options):
        m = self.machine({"patch.nxc": patch, "game_v3.z80": GAME}, keys=keys, pad=pad, last_pad=last_pad, **options)
        failed, message = m.run('"patch.nxc"')
        self.assertEqual(m.clean(), [])
        return m, failed, message

    def view(self, m, i):
        """The screen and attributes just before the i-th key or press."""
        name, text, attrs = m.at_keys[i]
        return rows(text), attrs

    def assert_keyboard_view(self, text, attrs, keys_row=KEYS_BOTH):
        self.assertEqual(text[KEYS_ROW], keys_row)
        self.assertEqual(text[PLAY_ROW], "")
        self.assertEqual(marked(attrs), [])

    def assert_pad_view(self, text, attrs, mark_row):
        self.assertEqual(text[PLAY_ROW], PLAY_TEXT)
        self.assertEqual(text[KEYS_ROW], BACK_TEXT)
        self.assertEqual(marked(attrs), [mark_row])

    def test_no_joystick_does_nothing(self):
        # $FF (nothing on the port) and $1F (right and left at once): no joystick. Nothing pressed there acts, nothing
        # is drawn, and the keyboard does as before.
        plain, failed, message = self.run_menu(["1", "enter"], pad=0xFF)
        want = nxc.apply_enter(PATCH, GAME, chosen=["1"])
        self.assertEqual(bytes(plain.written[NEX]), want)
        for pad in (0xFF, 0x1F):
            with self.subTest(pad=pad):
                keys = ["pad:fire", "pad:up", "pad:down", "pad:start", "pad:c", "pad:a", "pad:left+fire", "1", "enter"]
                m, failed, message = self.run_menu(keys, pad=pad)
                self.assertFalse(failed, message)
                self.assertEqual(bytes(m.written[NEX]), want)
                for i in range(len(keys)):
                    text, attrs = self.view(m, i)
                    self.assertEqual(text[KEYS_ROW], KEYS_TODAY)
                    self.assertEqual(marked(attrs), [])
                self.assertEqual(m.screens[1:], plain.screens[1:])
                self.assertEqual(m.menu_attrs, plain.menu_attrs)
                self.assertEqual(m.nextregs[0x7F], 0xFF)

    def test_a_pad_at_rest_names_both_and_the_keyboard_works_as_before(self):
        plain, _, _ = self.run_menu(["3", "1", "enter"], pad=0xFF)
        m, failed, message = self.run_menu(["3", "1", "enter"], pad=0x00)
        self.assertFalse(failed, message)
        self.assertEqual(bytes(m.written[NEX]), bytes(plain.written[NEX]))
        self.assertEqual(bytes(m.written[NEX]), nxc.apply_enter(PATCH, GAME, chosen=["1"], colours="Painted"))
        for i in range(3):
            text, attrs = self.view(m, i)
            before, before_attrs = self.view(plain, i)
            self.assert_keyboard_view(text, attrs)
            self.assertEqual([t for r, t in enumerate(text) if r != KEYS_ROW], [t for r, t in enumerate(before) if r != KEYS_ROW])
            self.assertEqual([a for r, a in enumerate(attrs) if r != KEYS_ROW], [a for r, a in enumerate(before_attrs) if r != KEYS_ROW])
            # ENTER and BREAK as before, FIRE and C black on bright green, the first cell green for menu_busy.
            want = bytes([A_ON] * 6 + [A_PAD] * 4 + [A_ON] * 5 + [A_TEXT] * 3 + [A_OFF] * 6 + [A_PAD] + [A_OFF] * 5 + [A_TEXT] * 2)
            self.assertEqual(attrs[KEYS_ROW], want)

    def test_fire_held_on_entry_waits_for_its_release(self):
        # The fire that chose the game in NXC Games is still down: the pad's view, marker on PLAY, and nothing until
        # it has been let go; then fire plays with the choices as they are.
        m, failed, message = self.run_menu(["pad:fire", "pad:fire", "padrest:00", "pad:fire"], pad=0x10)
        self.assertFalse(failed, message)
        for i in range(3):
            self.assert_pad_view(*self.view(m, i), PLAY_ROW)
        self.assertEqual(bytes(m.written[NEX]), nxc.apply_enter(PATCH, GAME))

    def test_a_stuck_fire_never_acts(self):
        # Fire down all along: it never plays or changes a line; the other buttons and the keyboard still work.
        m, failed, message = self.run_menu(["pad:fire", "pad:up", "pad:fire", "pad:up", "pad:fire", "enter"], pad=0x10)
        self.assertFalse(failed, message)
        self.assertEqual(marked(self.view(m, 2)[1]), [LINE_ROWS[3]])
        self.assertEqual(marked(self.view(m, 5)[1]), [LINE_ROWS[2]])
        self.assertEqual(bytes(m.written[NEX]), nxc.apply_enter(PATCH, GAME))
        self.assertEqual(m.menu_draws, 1)

    def test_the_marker_goes_round(self):
        keys = ["pad:down", "pad:down", "pad:up", "pad:up", "pad:up", "pad:up", "pad:up", "pad:up", "pad:up", "pad:c"]
        m, failed, message = self.run_menu(keys)
        self.assertEqual((failed, message), (True, CANCELLED))
        self.assert_keyboard_view(*self.view(m, 0))                       # until the first press
        want = [KEYS_ROW, LINE_ROWS[0], KEYS_ROW, PLAY_ROW, *LINE_ROWS[::-1], KEYS_ROW]
        for i, row in enumerate(want, 1):
            with self.subTest(press=i):
                self.assert_pad_view(*self.view(m, i), row)
        self.assertEqual(m.menu_draws, 1)                                  # moving it draws nothing but the marker
        self.assertNotIn(NEX, m.written)

    def test_fire_on_a_line_is_its_number_key(self):
        pad = ["pad:up", "pad:up", "pad:fire", "pad:up", "pad:up", "pad:fire", "pad:down", "pad:down", "pad:down",
               "pad:down", "pad:fire"]
        m, failed, message = self.run_menu(pad)
        k, _, _ = self.run_menu(["3", "1", "enter"])
        self.assertFalse(failed, message)
        self.assertEqual(bytes(m.written[NEX]), nxc.apply_enter(PATCH, GAME, chosen=["1"], colours="Painted"))
        self.assertEqual(bytes(m.written[NEX]), bytes(k.written[NEX]))
        # The same screens as the keys drew, but for PLAY, BACK and the marker.
        strip = lambda s: [t for r, t in enumerate(rows(s)) if r not in (PLAY_ROW, KEYS_ROW)]  # noqa: E731
        self.assertEqual([strip(s) for s in m.screens[1:]], [strip(s) for s in k.screens[1:]])
        self.assert_pad_view(*self.view(m, 3), LINE_ROWS[2])            # the marker stays on the line it changed
        self.assertIn(T.row("3", "Enhanced colours", "[ ON]"), self.view(m, 3)[0])

    def test_play_back_start_and_c(self):
        for keys, plays in ((["pad:fire"], True),                       # in NXC Games: fire, let go, fire
                            (["pad:down", "pad:fire"], False),          # BACK
                            (["pad:up", "pad:start"], True),            # START on a line
                            (["pad:start"], True),
                            (["pad:up", "pad:up", "pad:c"], False),     # C on a line
                            (["pad:c"], False)):
            with self.subTest(keys=keys):
                m, failed, message = self.run_menu(keys)
                if plays:
                    self.assertFalse(failed, message)
                    self.assertEqual(bytes(m.written[NEX]), nxc.apply_enter(PATCH, GAME))
                else:
                    self.assertEqual((failed, message), (True, CANCELLED))
                    self.assertNotIn(NEX, m.written)
        m, failed, message = self.run_menu(["caps+space"])
        self.assertEqual((failed, message), (True, CANCELLED))          # as BREAK says it

    def test_a_shows_the_help_and_changes_nothing(self):
        f = nxc.set_help(PATCH, GAME, {"trainer_1": "Lives stay at three, whatever happens to you.", "fix": "The sprite build."})
        keys = ["pad:up", "pad:a", "pad:up", "pad:up", "pad:a", "pad:down", "pad:down", "pad:a", "pad:down", "pad:a", "pad:fire"]
        m, failed, message = self.run_menu(keys, patch=f)
        self.assertFalse(failed, message)
        self.assertEqual(bytes(m.written[NEX]), nxc.apply_enter(f, GAME))       # nothing changed
        first = self.view(m, 0)[0]
        self.assertIn("Lives stay at three, whatever", "\n".join(first))      # line 1's help, as the menu opens
        self.assertEqual(self.view(m, 2)[0], self.view(m, 1)[0])            # A on the language: no help, nothing
        text, attrs = self.view(m, 5)                                       # A on the fix: its help, still ON
        self.assertIn("The sprite build.", "\n".join(text))
        self.assertNotIn("Lives stay at three", "\n".join(text))
        self.assertIn(T.row("2", "Colour clash fix", "[ ON]"), text)
        self.assert_pad_view(text, attrs, LINE_ROWS[1])
        self.assertEqual(self.view(m, 8)[0][13:16], text[13:16])            # A on the language: nothing
        self.assertEqual(self.view(m, 10)[0][13:16], text[13:16])           # nor on PLAY
        self.assertEqual(m.menu_draws, 2)

    def test_nextreg_7f_opens_the_pads_view(self):
        # NXC Games leaves $50 in NextREG $7F when its game was chosen with the pad; anything else (power on: $FF, the
        # keyboard's $4C) opens the keyboard's view. Read once and put back to $FF; it only changes what shows first, and
        # acts on nothing.
        for last, pad_view in ((0x50, True), (0x4C, False), (0xFF, False), (0x00, False)):
            with self.subTest(last=last):
                m, failed, message = self.run_menu(["pad:c" if pad_view else "caps+space"], last_pad=last)
                if pad_view:
                    self.assert_pad_view(*self.view(m, 0), PLAY_ROW)
                else:
                    self.assert_keyboard_view(*self.view(m, 0))
                self.assertEqual(m.nextregs[0x7F], 0xFF)
        # A stale $50 with no joystick: the pad's view, and the keyboard as before; nothing on the port acts.
        m, failed, message = self.run_menu(["pad:fire", "pad:start", "pad:up", "1", "enter"], pad=0xFF, last_pad=0x50)
        self.assertFalse(failed, message)
        for i in range(4):
            self.assert_pad_view(*self.view(m, i), PLAY_ROW)
        self.assertEqual(bytes(m.written[NEX]), nxc.apply_enter(PATCH, GAME, chosen=["1"]))
        self.assertEqual(m.nextregs[0x7F], 0xFF)

    def test_patching_shows_where_the_keys_were(self):
        # After PLAY from the pad's view, menu_busy's Patching... goes in the keys' row as before, PLAY's row blank.
        m = self.machine({"patch.nxc": PATCH, "game_v3.z80": GAME}, keys=["pad:up", "pad:down", "pad:fire"], pad=0x00)
        seen = []
        m.callbacks["chosen"] = lambda: seen.append((rows(m.ula_text()), m.ula_attrs()))
        m.set_phases(["chosen"])
        failed, message = m.run('"patch.nxc"')
        self.assertFalse(failed, message)
        self.assertEqual(m.clean(), [])
        text, attrs = seen[0]
        self.assertEqual(text[KEYS_ROW], "Patching...")
        self.assertEqual(set(attrs[KEYS_ROW][:23]), {0xC6})
        self.assertEqual(set(attrs[KEYS_ROW][23:]), {A_TEXT})
        self.assertEqual(text[PLAY_ROW], "")
        self.assertEqual(marked(attrs), [])

    def test_no_page_no_pad(self):
        # With too little memory for the check's page there is no joystick in the menu, as before; NextREG $7F is still
        # taken, and BREAK still goes back to NXC Games.
        m = self.machine({"patch.nxc": PATCH, "game_v3.z80": GAME}, keys=["pad:up", "pad:fire", "caps+space"], pad=0x00,
                         last_pad=0x50, free_pages=2)
        failed, message = m.run('"patch.nxc"')
        self.assertEqual((failed, message), (False, ""))
        self.assertEqual(m.integer_vars[23], BACK_TO_GAMES)
        self.assertEqual(m.clean(), [])
        for i in range(3):
            self.assert_keyboard_view(*self.view(m, i), keys_row=KEYS_TODAY)
        self.assertEqual(m.nextregs[0x7F], 0xFF)

    def test_break_goes_back_to_nxc_games_quietly(self):
        # A game NXC Games started ($50 or $4C in NextREG $7F): BREAK, C and fire on BACK end the command with no error,
        # nothing written and %X 3, which its hand-off takes to start NXC Games again. From the Browser ($FF, or anything
        # else) they stop with Cancelled as before; ENTER and SPACE are as before either way.
        for last in (0x50, 0x4C, 0xFF, 0x41):
            for keys in (["caps+space"], ["pad:c"], ["pad:down", "pad:fire"]):
                with self.subTest(last=last, keys=keys):
                    m, failed, message = self.run_menu(keys, last_pad=last)
                    self.assertNotIn(NEX, m.written)
                    self.assertEqual(m.nextregs[0x7F], 0xFF)
                    if last in (0x50, 0x4C):
                        self.assertEqual((failed, message), (False, ""))
                        self.assertEqual(m.integer_vars[23], BACK_TO_GAMES)
                    else:
                        self.assertEqual((failed, message), (True, CANCELLED))
                        self.assertNotIn(23, m.integer_vars)
        m, failed, message = self.run_menu(["pad:fire"], last_pad=0x4C)
        self.assertFalse(failed, message)
        self.assertEqual(bytes(m.written[NEX]), nxc.apply_enter(PATCH, GAME))
        self.assertEqual(m.integer_vars[23], 1)

    def test_a_refusal_takes_nextreg_7f_too(self):
        # NextREG $7F is taken before anything can refuse, so a value NXC Games left for a game that was refused is
        # never seen by the next start, from the Browser.
        m = self.machine({"patch.nxc": PATCH}, keys=[], last_pad=0x4C)
        failed, message = m.run('"patch.nxc"')
        self.assertTrue(failed)
        self.assertNotEqual(message, CANCELLED)
        self.assertEqual(m.clean(), [])
        self.assertEqual(m.nextregs[0x7F], 0xFF)

    def test_joystick_1_a_mega_drive_pad_while_the_menu_is_up(self):
        # Joystick 1 in any mode (the owner's cards: cursor keys, $81) is MD 1 while the menu is up, its other bits as
        # they were, so START (bit 7, which only MD 1 passes) plays; NextREG $05 exactly as it was after.
        for modes in (0x81, 0x85, 0x40, 0x00, 0x5B, 0x13):
            with self.subTest(modes=hex(modes)):
                m, failed, message = self.run_menu(["pad:up", "pad:start"], joy_modes=modes)
                self.assertFalse(failed, message)
                self.assertEqual(bytes(m.written[NEX]), nxc.apply_enter(PATCH, GAME))
                self.assertEqual(m.joy_at_keys, [(modes & 0x37) | 0x48] * 2)
                self.assertEqual(m.nextregs[0x05], modes)
        # A cancel puts it back too.
        m, failed, message = self.run_menu(["pad:c"], joy_modes=0x81)
        self.assertEqual((failed, message), (True, CANCELLED))
        self.assertEqual(m.nextregs[0x05], 0x81)
        # I/O mode (joystick 1 111): its pins are another device's. Left alone and never read: the keyboard's menu as
        # before, even with NXC Games' $50.
        m, failed, message = self.run_menu(["pad:fire", "pad:start", "1", "enter"], pad=0x00, last_pad=0x50, joy_modes=0xC9)
        self.assertFalse(failed, message)
        self.assertEqual(bytes(m.written[NEX]), nxc.apply_enter(PATCH, GAME, chosen=["1"]))
        self.assertEqual(m.pad_reads, 0)
        self.assertEqual(m.joy_at_keys, [0xC9] * 4)
        self.assertEqual(m.nextregs[0x05], 0xC9)
        for i in range(4):
            self.assert_keyboard_view(*self.view(m, i), keys_row=KEYS_TODAY)

    def test_negative_controls(self):
        # Loaders broken on purpose, each caught by what the tests above check.
        def broken(replace, keys, **options):
            binary, symbols = H.assemble(replace)
            m = self.machine({"patch.nxc": PATCH, "game_v3.z80": GAME}, keys=keys, binary=binary, symbols=symbols, **options)
            failed, message = m.run('"patch.nxc"')
            return m, failed, message
        # A held fire counts: the menu ends at once, before the fire from NXC Games is let go.
        m, _, _ = broken([("pad_prev:       db $ff", "pad_prev:       db 0")], ["pad:fire", "pad:fire", "padrest:00", "pad:fire"],
                         pad=0x10)
        self.assertLess(len(m.at_keys), 3, "a loader that takes a held fire passed")
        # Any port a joystick: $FF has the keys' row name the pad's buttons.
        m, _, _ = broken([("""        and     $03
        cp      $03
        jr      z,.none
        ld      a,e
        and     $0c
        cp      $0c
        ld      a,e
        ret     nz
""", """        ld      a,e
        or      a
        ret     nz
""")], ["1", "enter"], pad=0xFF)
        self.assertNotEqual(self.view(m, 0)[0][KEYS_ROW], KEYS_TODAY, "a loader that takes $FF for a joystick passed")
        # NextREG $7F left as it was: a stale $50 would open the next menu in the pad's view too.
        m, _, _ = broken([("""        ld      a,$ff
        out     (c),a
""", "")], ["caps+space"], last_pad=0x50)
        self.assertEqual(m.nextregs[0x7F], 0x50, "a loader that leaves NextREG $7F passed")
        # NextREG $05 left at MD 1: the game would not get the owner's joystick.
        m, _, _ = broken([("""        ld      a,(pad_nr05)
        ld      e,a
        ld      a,NR_JOY
        call    nr_write
""", "")], ["caps+space"], joy_modes=0x81)
        self.assertNotEqual(m.nextregs[0x05], 0x81, "a loader that leaves joystick 1 in MD 1 passed")
        # BREAK from NXC Games as from the Browser: Cancelled.
        m, failed, message = broken([("""        jr      z,.back
        cp      LAST_KEYS
""", """        jr      z,.back
        cp      0
""")], ["caps+space"], last_pad=0x4C)
        self.assertEqual((failed, message), (True, CANCELLED), "a loader that cancels NXC Games' game with an error passed")


@T.needs_tools
@unittest.skipUnless(T.ZX0_TOOL.exists(), "the zx0 compressor is missing: set NXC_ZX0_DIR")
class PadSets(F.Case):
    """Left and right on lines of three values: colours Red and Blue, languages Deutsch and Espanol (as test_nxc_format's
    Sets); and ten lines in two sections, where PLAY and BACK share the keys' row."""

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.plain, cls.plain_nex = cls.build(cls.game, sets=False)
        offs = {b: 512 + i * 16384 for i, b in enumerate(b for b in nxc.ORDER if cls.plain_nex[18 + b])}

        def variant(*changes):
            d = bytearray(cls.plain_nex)
            for bank, offset, data in changes:
                d[offs[bank] + offset:offs[bank] + offset + len(data)] = data
            return bytes(d)
        cls.changes = {"Red": ((2, 100, b"\x11" * 8), (10, 50, b"\x22" * 4)), "Blue": ((2, 104, b"\x33" * 8),),
                       "Deutsch": ((5, 1000, b"HALLO"), (2, 500, b"\x44" * 3)), "Espanol": ((5, 1002, b"BUENOS"),)}
        cls.variant = staticmethod(variant)
        cls.patch2 = F.Sets.two_kinds.__func__(cls, variant)

    def want(self, colours=None, language=None) -> bytes:
        return self.variant(*(self.changes.get(colours) or ()), *(self.changes.get(language) or ()))

    def test_left_and_right(self):
        # Lines: 1 Lives, 2 the fix, 3 colours, 4 language; PLAY, BACK.
        keys = ["pad:up", "pad:up", "pad:up", "pad:left", "pad:right",                    # the fix: off, on
                "pad:down", "pad:down",
                "pad:right", "pad:right", "pad:left", "pad:left", "pad:left",             # the language
                "pad:up", "pad:left",                                                     # colours: off back to Blue
                "pad:up", "pad:up", "pad:right",                                          # Lives: on
                "pad:up", "pad:up", "pad:left", "pad:right", "pad:fire"]                  # BACK, PLAY: plays
        m, failed, message = self.go(self.patch2, keys=keys, pad=0x00)
        self.assertFalse(failed, message)
        self.assertEqual(m.clean(), [])
        def value(i, label):
            line = next(t for t in m.at_keys[i][1].split("\n") if label in t)
            return line[line.rindex("["):]
        self.assertEqual([value(i, "Language") for i in range(7, 13)], ["[OFF]", "[Deutsch]", "[Espanol]", "[Deutsch]", "[OFF]", "[Espanol]"])
        self.assertEqual([value(i, "Enhanced colours") for i in (13, 14)], ["[OFF]", "[Blue]"])
        self.assertEqual([value(i, "Colour clash fix") for i in (3, 4, 5)], ["[ ON]", "[OFF]", "[ ON]"])
        self.assertEqual([value(i, "Lives") for i in (16, 17)], ["[OFF]", "[ ON]"])
        self.assertEqual(bytes(m.written[NEX]), nxc.apply(self.patch2, game=self.game, colours="Blue", language="Espanol",
                                                          chosen=[1]))
        # Negative control: left stepping on, as right does.
        m, failed, message = self.control([(".down:  sub     2", ".down:  sub     0")], self.patch2, keys=keys, pad=0x00)
        self.assertNotEqual(bytes(m.written.get(NEX, b"")), nxc.apply(self.patch2, game=self.game, colours="Blue",
                                                                       language="Espanol", chosen=[1]),
                            "a loader whose left steps on passed")

    def test_ten_lines_in_two_sections(self):
        # Eight trainers, the fix and colours: the keys' row is the row after the lines (16), so PLAY and BACK share it,
        # half each, with room for one device's names only: the joystick's, or the keyboard's once a key was used last.
        # Up from PLAY is the tenth line, key 0.
        with tempfile.TemporaryDirectory(dir=F.TMP) as d:
            tmp = Path(d)
            (tmp / "game.z80").write_bytes(self.game)
            (tmp / "o.nex").write_bytes(self.nex)
            painted = bytearray(self.nex)
            painted[512 + 16384 + 7] ^= 0x55
            (tmp / "p.nex").write_bytes(bytes(painted))
            patch, _ = nxc.make(str(tmp / "game.z80"), str(tmp / "o.nex"), dict(title="Made Up", file="game.z80"),
                                dict(build="t", publisher="T, 2026"), colours={"Painted": str(tmp / "p.nex")},
                                trainer_blocks=[nxc.trn1("Trainer %d" % n, [(2, 16000 + n, n)]) for n in range(8)])
        keys = ["pad:down", "pad:up", "pad:up", "pad:fire", "0", "pad:down", "pad:down", "pad:fire"]
        m, failed, message = self.go(patch, keys=keys, pad=0x00)
        self.assertEqual((failed, message), (True, CANCELLED))
        self.assertEqual(m.clean(), [])
        pad_names, key_names = "  PLAY START      BACK C", "  PLAY ENTER      BACK BREAK"
        text, attrs = rows(m.at_keys[1][1]), m.at_keys[1][2]
        self.assertEqual(text[14:17], [T.row("9", "Colour clash fix", "[ ON]"), T.row("0", "Enhanced colours", "[OFF]"), pad_names])
        self.assertEqual(marked(attrs), [16])
        self.assertEqual([a & 0x38 for a in attrs[16][:16]], [0] * 7 + [0x20] * 5 + [0] * 4)   # BACK: the right half,
        self.assertEqual([a & 0x38 for a in attrs[16][16:]], [8] * 7 + [0x20] + [8] * 8)     # its C still green
        self.assertEqual([a & 0x38 for a in m.at_keys[2][2][16][:16]], [8] * 7 + [0x20] * 5 + [8] * 4)   # PLAY: the left
        self.assertEqual([a & 0x38 for a in m.at_keys[2][2][16][16:]], [0] * 7 + [0x20] + [0] * 8)
        self.assertEqual(marked(m.at_keys[3][2]), [15])
        self.assertIn(T.row("0", "Enhanced colours", "[ ON]"), rows(m.at_keys[4][1]))     # fire on line 10
        self.assertEqual(rows(m.at_keys[4][1])[16], pad_names)
        self.assertEqual(rows(m.at_keys[4][1])[17:20], ["", "", ""])
        text = rows(m.at_keys[5][1])                                                     # key 0: the keyboard's names
        self.assertIn(T.row("0", "Enhanced colours", "[OFF]"), text)
        self.assertEqual(text[16], key_names)
        self.assertEqual(marked(m.at_keys[5][2]), [15])
        self.assertEqual(rows(m.at_keys[6][1])[16], pad_names)                         # the joystick again: its names
        self.assertEqual(marked(m.at_keys[6][2]), [16])

if __name__ == "__main__":
    unittest.main()
