"""The browser.cfg line and the main menu's item (tools/setup_card.py NXC_LINE, MENU_ITEM) as NextBASIC runs them.

A model of NextBASIC's one-line IF, as JNext and OverSpec showed it running a browser.cfg line or an enMenus.cfg item on
NextZXOS v2.09 and 2.10 (firmware/README.md, "The hand-off"): an IF that is false ends the line, unless it is the IFELSE
token (0x83), which goes on after the next ELSE; an ELSE reached in the line ends it. v2.09 gives the text "if" the
plain IF; 2.10 makes it IFELSE when an ELSE follows anywhere on the line. Each test runs the line for the loader's
answer, %x 1 (a .nex) or 2 (a .z80), and for the launcher's %g, and checks what runs.
"""
from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import nxc  # noqa: E402
import setup_card  # noqa: E402

IFELSE = 0x83
VERSIONS = ("2.09", "2.10")
SNAP = b'load "\x7fsnapload.bas"'
NEXLOAD = b".nexload nexclash.nex"


def statements(line):
    """A command line's statements, split at each ':' outside quotes."""
    out, cur, quoted = [], b"", False
    for ch in line:
        c = bytes([ch])
        if c == b'"':
            quoted = not quoted
        if c == b":" and not quoted:
            out.append(cur.strip())
            cur = b""
        else:
            cur += c
    return out + [cur.strip()]


def is_if(s):
    return s[:1] == bytes([IFELSE]) or s[:3].lower() == b"if "


def is_else(s):
    return s[:4].lower() == b"else" and (len(s) == 4 or s[4:5] == b" ")


def true(cond, var):
    m = re.fullmatch(rb"%([a-z])(?:=(\d+))?", cond.strip())
    assert m, cond
    value = var.get(m.group(1).decode(), 0)
    return value == int(m.group(2)) if m.group(2) else value != 0


def run(commands, version, var, answer=None):
    """The statements a command line runs, in order, to the first that does not return (GOTO, .nexload) or its end.
    answer: what the loader leaves in %x; the launcher's %g is in var."""
    todo = statements(commands)
    done, i = [], 0
    while i < len(todo):
        s = todo[i]
        if is_if(s):
            ifelse = s[0] == IFELSE or (version != "2.09" and any(is_else(t) for t in todo[i + 1:]))
            cond, then = re.split(rb"\s+then\s+", s[1:] if s[0] == IFELSE else s[3:], maxsplit=1)
            if true(cond, var):
                todo[i] = then
                continue
            nxt = next((j for j in range(i + 1, len(todo)) if is_else(todo[j])), None) if ifelse else None
            if nxt is None:
                break
            todo[nxt] = todo[nxt][4:].strip()
            i = nxt
            continue
        if is_else(s):
            break
        done.append(s)
        m = re.fullmatch(rb"%([a-z])=(\d+)", s)
        if m:
            var[m.group(1).decode()] = int(m.group(2))
        if s.startswith((b".nexclash", b".$ nexclash")):
            var["x"] = answer
        if s.startswith((b"goto", NEXLOAD)):
            break
        i += 1
    return done


def browser(line, version, answer):
    head, sep, commands = line.partition(b":")
    assert head == b"NXC" and sep
    return run(commands, version, {}, answer)


def item(line, version, chosen, answer):
    name, _, action = line.partition(b":")
    assert action[:1] == b"b"
    return run(action[1:], version, {"g": 1 if chosen else 0}, answer)


class TheLine(unittest.TestCase):
    def test_the_loader_runs_first(self):
        """Nothing is read from the card before the loader: no LOAD or MERGE before .nexclash, on any route."""
        for version in VERSIONS:
            for answer in (1, 2):
                done = browser(setup_card.NXC_LINE, version, answer)
                self.assertEqual(done[:2], [b"clear 65367", b'.nexclash "|"'], (version, answer))

    def test_a_nex_goes_to_nexload_alone(self):
        for version in VERSIONS:
            done = browser(setup_card.NXC_LINE, version, 1)
            self.assertEqual(done, [b"clear 65367", b'.nexclash "|"', b'cd "c:/tmp"', b"cls", NEXLOAD], version)

    def test_a_z80_goes_to_the_snapshot_loader_as_the_cards_own_line_does(self):
        """The ELSE: the snapshot loader with f$ the .z80 and adj 0, as the card's first Z80,SNA line with f$ given."""
        stock = b'Z80,SNA:clear 65367:load "\x7fsnapload.bas":f$="|":adj=0:goto 1'
        for version in VERSIONS:
            done = browser(setup_card.NXC_LINE, version, 2)
            self.assertEqual(done[3:], statements(stock.partition(b":")[2].replace(b'"|"', b'"c:/tmp/nexclash.z80"'))[1:],
                             version)
            self.assertNotIn(NEXLOAD, done)

    def test_the_if_is_the_ifelse_byte(self):
        """With the text "if", v2.09 ends the line when %x is 2: the .z80 would never start (JNext, 2026-12-01)."""
        text = setup_card.NXC_LINE.replace(bytes([IFELSE]), b"if ")
        self.assertEqual(setup_card.NXC_LINE.count(bytes([IFELSE])), 1)
        self.assertNotIn(SNAP, b"".join(browser(text, "2.09", 2)))
        self.assertIn(SNAP, b"".join(browser(text, "2.10", 2)))

    def test_the_nex_route_is_the_old_hand_offs(self):
        """CLS, then .nexload of c:/tmp's .nex: what NXCHAND.BAS's line 0 does for the old line."""
        hand = nxc.handoff_bas()[128:]
        self.assertEqual(hand[:2], b"\0\0")                              # line 0
        self.assertEqual(hand[4:], b"\xfa%x=1\xcb\xfb:" + NEXLOAD + b"\r")  # IF %x=1 THEN CLS:.nexload nexclash.nex
        self.assertEqual(browser(setup_card.NXC_LINE, "2.10", 1)[-2:], [b"cls", NEXLOAD])

    def test_the_old_line_still_runs_the_loader_and_its_hand_off(self):
        """Cards that keep the line used until 2026-12-01: the loader, then goto 0 into the merged NXCHAND.BAS, whose
        %x is the same."""
        for version in VERSIONS:
            for answer in (1, 2):
                done = browser(setup_card.NXC_LINE_OLD, version, answer)
                self.assertEqual(done[-3:], [b'.nexclash "|"', b'cd "c:/tmp"', b"goto 0"])
                self.assertIn(b'merge "\x7fnxchand.bas"', done)
        self.assertEqual((ROOT / "sdcard" / "nextzxos" / "NXCHAND.BAS").read_bytes(), nxc.handoff_bas())


class TheItem(unittest.TestCase):
    def test_no_game_chosen_ends_the_line(self):
        for version in VERSIONS:
            self.assertEqual(item(setup_card.MENU_ITEM, version, False, None), [b".nxc", b"%g=0"], version)

    def test_a_game_chosen_runs_the_browsers_line_with_its_folder_and_patch(self):
        for version in VERSIONS:
            lead = [b".nxc", b"clear 65367", b'merge "c:/tmp/nxcgame.bas"', b"cd d$", b".$ nexclash p$", b'cd "c:/tmp"']
            self.assertEqual(item(setup_card.MENU_ITEM, version, True, 1), lead + [b"cls", NEXLOAD], version)
            done = item(setup_card.MENU_ITEM, version, True, 2)
            self.assertEqual(done[:len(lead)], lead)
            self.assertEqual(done[len(lead):], [s.replace(b"\x7f", b"c:/nextzxos/")
                                                for s in browser(setup_card.NXC_LINE, version, 2)[3:]])

    def test_the_text_if_would_start_the_snapshot_loader_on_2_10(self):
        """"if %g then" before the second IF's ELSE: on 2.10, no game chosen took that ELSE and started the snapshot
        loader on whatever .z80 c:/tmp had (JNext and OverSpec, 2026-12-01). So both IFs are 0x83."""
        text = setup_card.MENU_ITEM.replace(bytes([IFELSE]) + b"%g=0 then %g=0:else ", b"if %g then ")
        self.assertNotEqual(text, setup_card.MENU_ITEM)
        self.assertEqual(item(text, "2.09", False, None), [b".nxc"])
        self.assertIn(b'load "c:/nextzxos/snapload.bas"', item(text, "2.10", False, None))
        self.assertEqual(setup_card.MENU_ITEM.count(bytes([IFELSE])), 2)

    def test_the_old_item_still_runs(self):
        for version in VERSIONS:
            self.assertEqual(item(setup_card.MENU_ITEM_OLD, version, False, None), [b".nxc"])
            self.assertEqual(item(setup_card.MENU_ITEM_OLD, version, True, 1)[-3:],
                             [b".$ nexclash p$", b'cd "c:/tmp"', b"goto 0"])

    def test_the_item_is_still_found_as_nxcs(self):
        """UPDATE knows the old item and the new one as its own, and replaces the old."""
        self.assertTrue(setup_card.is_menu_item(setup_card.MENU_ITEM + b"\r\n"))
        self.assertTrue(setup_card.is_menu_item(setup_card.MENU_ITEM_OLD + b"\r\n"))
        menu = b"=0\r\nNextZXOS\r\nB_rowser:i10\r\n" + setup_card.MENU_ITEM_OLD + b"\r\nM_ore...:m1\r\n"
        new, how = setup_card.with_menu_item(menu, None)
        self.assertEqual(how, "replaced")
        self.assertEqual(new, menu.replace(setup_card.MENU_ITEM_OLD, setup_card.MENU_ITEM))


class Update(unittest.TestCase):
    def test_update_replaces_the_old_line(self):
        cfg = (b"TXT,CFG:.browse |\r\n" + setup_card.NXC_LINE_OLD + b"\r\n"
               b'Z80,SNA:clear 65367:load "\x7fsnapload.bas":f$="|":adj=0:goto 1\r\n')
        self.assertEqual(setup_card.with_nxc_line(cfg), cfg.replace(setup_card.NXC_LINE_OLD, setup_card.NXC_LINE))


if __name__ == "__main__":
    unittest.main()
