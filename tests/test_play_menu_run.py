"""firmware/nxcplay.asm on a Z80 emulator: the G+H menu as tools/play_menu.py puts it in a build, opened from a made-up
game with everything about the machine compared with a run in which it is not opened: registers, the stack, IFF, the MMU,
NextREGs and the one selected, Layer 2's port, the sound chip's volumes and every bank but for the cheats switched. Needs
the z80 package and the zx0 compressor; skips without them."""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import nex_harness as N  # noqa: E402
import test_play_menu as T  # noqa: E402

Z80N = {0x23, 0x24, 0x27, 0x28, 0x29, 0x2A, 0x2B, 0x2C, 0x30, 0x31, 0x32, 0x33, 0x34, 0x35, 0x36, 0x8A, 0x90, 0x91, 0x92, 0x93, 0x94, 0x95, 0x98}
REGS = dict(af=0x1245, bc=0x5678, de=0x9ABC, hl=0xDEF0, ix=0x1111, iy=0x2222, alt_af=0x3333, alt_bc=0x4444, alt_de=0x5555,
            alt_hl=0x6666, i=0x3F)
START = {0x06: 0xBB, 0x07: 0x00, 0x14: 0x00, 0x15: 0x03, 0x26: 5, 0x27: 9, 0x40: 7, 0x43: 0x21, 0x62: 0xC0, 0x68: 0x08, 0x69: 0x80, 0x6B: 0x81, 0x8C: 0x80}


OWN, EIGHT = "in its own place", "in eight bytes"


class PlayMachine(N.NexMachine):
    KEYS = {**N.NexMachine.KEYS, "g": (0xFD, 4), "h": (0xBF, 4), "break": (0xFE, 0)}

    def __init__(self, nex, iff, keys):
        self.l2, self.picture = 0, []
        super().__init__(nex, REGS, keys, iff)
        self.nextregs = dict(START)
        self.selected, self.l2, self.ay_reg, self.ay = 0x4B, 0x03, 7, {8: 15, 9: 3, 10: 0x10}
        self.clip, self.clip_at = [3, 250, 5, 180], 2
        self.pal = {(p, i): (i * 7 + p * 41) & 511 for p in range(8) for i in range(256)}; self.second = False
        self.opening, self.polls, self.up, self.roms = bool(keys), 0, [], []

    def alias(self):
        super().alias(); self.m.mark_addrs(0, 0x4000, self.m.WRITE_MARK)      # every write there comes to on_write

    def on_write(self, addr, value):
        """With Layer 2 mapped for writing (port 0x123B, bit 0), as a colour engine has it while it draws, a write below
        0x4000 goes to the picture and never to the bank that is there."""
        if addr < 0x4000 and self.l2 & 1: self.picture.append(addr)
        else: super().on_write(addr, value)

    def nextreg(self, reg, value):
        if reg == 0x1A: self.clip[self.clip_at] = value; self.clip_at = (self.clip_at + 1) & 3
        elif reg == 0x1C: self.clip_at = 0 if value & 4 else self.clip_at
        elif reg in (0x41, 0x44):
            at = (self.nextregs[0x43] >> 4 & 7, self.nextregs[0x40])
            if reg == 0x44 and self.second: self.pal[at] = self.pal[at] & 0x1FE | value & 1
            elif reg == 0x44: self.pal[at] = value << 1 | self.pal[at] & 1
            else: self.pal[at] = value << 1 | int(value & 3 > 0)
            self.second = reg == 0x44 and not self.second
            if not self.second and not self.nextregs[0x43] & 0x80: self.nextregs[0x40] = (self.nextregs[0x40] + 1) & 255
        else:
            if reg in (0x40, 0x43): self.second = False
            if reg == 0x51 and value == N.ROM_PAGE: self.roms.append(self.nextregs[0x8C])
            super().nextreg(reg, value)

    def read(self, reg):
        at = (self.nextregs[0x43] >> 4 & 7, self.nextregs[0x40])
        if 0x50 <= reg <= 0x57: return self.mmu[reg - 0x50]
        return {0x1A: self.clip[self.clip_at], 0x1C: self.clip_at << 4, 0x41: self.pal[at] >> 1, 0x44: self.pal[at] & 1}.get(reg, self.nextregs.get(reg, 0))

    def output(self, port, value):
        if port == 0x123B: self.l2 = value
        elif port == 0xFFFD: self.ay_reg = value
        elif port == 0xBFFD: self.ay[self.ay_reg] = value
        else: super().output(port, value)

    def input(self, port):
        if port == 0x243B: return self.selected
        if port == 0x253B: return self.read(self.selected)
        if port == 0x123B: return self.l2
        if port == 0xFFFD: return self.ay.get(self.ay_reg, 0)
        return super().input(port)

    def keyboard(self, row_mask):
        if self.opening:
            self.polls += 1
            if self.polls > 60: self.opening = False
            return 0xE0 | (0x1F & ~sum(1 << b for r, b in (self.KEYS["g"], self.KEYS["h"]) if not row_mask & (r ^ 0xFF)))
        self.up.append((self.l2, self.nextregs[0x14], self.nextregs[0x06] & 0x18, self.nextregs[0x62], tuple(self.ay.values())))
        return super().keyboard(row_mask)

    def poke(self, bank, at, value):
        n = 2 * bank + (at >> 13); self.page(n)[at & 0x1FFF] = value
        for slot, page in self.mmu.items():
            if page == n: self.m.memory[slot * N.PAGE + (at & 0x1FFF)] = value

    def go(self, bank, hook, to):
        m = self.m; page = {0: 2 * bank, 1: 2 * bank + 1}
        code = bytes(self.page(2 * bank)) + bytes(self.page(2 * bank + 1)) + bytes(2)
        for a in range(0x2000):
            if code[a] == 0xED and code[a + 1] in Z80N: m.set_breakpoint(a)
        for a in (*range(0x5B80, 0x5B80 + 27), 0xA100, *range(0x5C00, 0x5C10), 0xA110, 0xA200, *range(hook, hook + 8), m.sp - 14): m.set_breakpoint(a)
        m.set_breakpoint(to); m.pc = hook
        for _ in range(4_000_000):
            m.ticks_to_stop = 5_000_000; m.run(); pc = m.pc
            if pc == to and self.mmu[0] == N.ROM_PAGE: return self
            op = bytes(m.memory[pc:pc + 4])
            if op[0] == 0xED and op[1] in Z80N:
                if op[1] == 0x91: m.pc = pc + 4; self.nextreg(op[2], op[3])
                elif op[1] == 0x92: m.pc = pc + 3; self.nextreg(op[2], m.a)
                elif op[1] == 0x8A:
                    m.pc = pc + 4; m.sp = (m.sp - 2) & 0xFFFF; self.on_write(m.sp, op[3]); self.on_write(m.sp + 1, op[2])
                elif op[1] == 0x23: m.pc = pc + 2; m.a = (m.a >> 4 | m.a << 4) & 255
                elif op[1] == 0x30: m.pc = pc + 2; m.de = m.d * m.e
                elif op[1] == 0x31: m.pc = pc + 2; m.hl = (m.hl + m.a) & 0xFFFF
                elif op[1] == 0x32: m.pc = pc + 2; m.de = (m.de + m.a) & 0xFFFF
                else: raise AssertionError("ED %02X at %04X is not modelled" % (op[1], pc))
            else: m.step_over_breakpoint()
        raise AssertionError("the game was not reached again, at %04X" % m.pc)

    def all(self):
        got = self.state(range(8)); got.pop("speed")
        return {**got, "nextregs": dict(self.nextregs), "selected": self.selected, "l2": self.l2, "ay": dict(self.ay),
                "clip": (list(self.clip), self.clip_at), "palettes": dict(self.pal), "picture": list(self.picture)}


@unittest.skipUnless(N.z80 is not None and T.nxc is not None and T.ZX0.exists(), "the z80 package, tools/nxc.py or the zx0 compressor is missing")
class PlayMenuRun(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.addClassCleanup(T.PlayMenu.doClassCleanups)
        T.PlayMenu.setUpClass()
        cls.addClassCleanup(T.PlayMenu.tearDownClass)
        fix = T.PlayMenu(); cls.game = fix.game
        cls.kinds = {name: T.nxc.apply(fix.menu(patch, **more), game=fix.game) for name, patch, more in
                     (("in the ROM copy", fix.patch, {}), ("in memory", fix.patch, dict(way_at=0x5B80)), ("no ROM copy", fix.norom, dict(way_at=0x5B80)))}
        cls.kinds["in three places"] = T.nxc.apply(T.P.move_way(fix.menu(fix.patch, way_at=0x5B80), fix.game, 0x5C00, 0xA110, 0xA200)[0], game=fix.game)
        own = [T.nxc.apply(T.P.move_way(fix.menu(fix.patch, way_at=0x5B80), fix.game, code=T.WAS + T.MORE, ints=on)[0], game=fix.game) for on in (True, False)]
        cls.kinds[OWN], cls.own_off = own
        cls.kinds[EIGHT], cls.eight_off = [T.nxc.apply(T.P.move_way(fix.menu(fix.patch, way_at=0x5B80), fix.game, 0x5C00, ints=on)[0], game=fix.game) for on in (True, False)]

    def run_one(self, kind, keys, iff, there=()):
        nex = {OWN: self.own_off, EIGHT: self.eight_off}[kind] if kind in (OWN, EIGHT) and not iff else self.kinds[kind]; offs = T.offsets(nex)
        rom = bytearray(nex[offs[12]:][:0x4000] if kind != "no ROM copy" else N.ROM)
        with mock.patch.object(N, "ROM", rom):
            m = PlayMachine(nex, iff, keys); m.m.sp = 0xBF00
            for b, o, v in there: m.poke(b, o, v)
            return m.go(47, T.HOOK, T.HOOK + len(T.WAS + (T.MORE if kind == OWN else b"")))

    def test_not_opened_it_is_the_instructions_it_replaces(self):
        for kind in self.kinds:
            for iff in (False, True):
                with self.subTest(kind, iff=iff):
                    m = self.run_one(kind, (), iff); got = m.all()
                    want = {**REGS, "hl": 0x5C00, "sp": 0xBEFC, "pc": T.HOOK + len(T.WAS), "iff1": int(iff), "iff2": int(iff)}
                    if kind == OWN: want.update(pc=T.HOOK + len(T.WAS + T.MORE), de=REGS["de"] + 1, bc=REGS["bc"] - 1, ix=REGS["ix"] + 1)
                    self.assertEqual({k: int(v) for k, v in got["regs"].items()}, want)
                    self.assertEqual(bytes(m.m.memory[0xBEFC:0xBF00]), b"\xf0\xde\x45\x12")
                    game = bytes(self.kinds[kind][T.offsets(self.kinds[kind])[2]:][:0x4000])
                    self.assertLessEqual({0x8000 + i for i, (a, b) in enumerate(zip(game, got["banks"][2])) if a != b}, set(range(0xBEF2 if kind in (OWN, EIGHT) else 0xBEFA, 0xBF00)))  # the stack alone
                    self.assertEqual(got["picture"], [])           # nothing written where Layer 2 may be mapped
                    self.assertEqual((got["mmu"], got["nextregs"], got["selected"], got["l2"]), ({0: 255, 1: 255, 2: 10, 3: 11, 4: 4, 5: 5, 6: got["mmu"][6], 7: got["mmu"][7]}, START, 0x4B, 3))

    def test_opened_everything_is_as_it_was_but_the_cheats(self):
        cheats = dict(enumerate(T.PlayMenu.cheats, 1))
        for kind in self.kinds:
            for iff, keys, on in ((True, ("enter",), ()), (False, ("1", "enter"), (1,)), (True, ("3", "2", "1", "enter"), (1, 2, 3)),
                                  (True, ("1", "1", "enter"), ()), (False, ("1", "3", "caps+space"), ())):
                with self.subTest(kind, keys=keys):
                    plain, m = self.run_one(kind, (), iff).all(), self.run_one(kind, keys, iff); got = m.all()
                    want = {b: bytearray(v) for b, v in plain["banks"].items()}
                    for i in on:
                        for b, o, v in cheats[i][1]: want[b][o] = v
                    under = 0xBF00 - 0x8000                       # what is left below the game's stack is nobody's
                    for b in want:
                        x, y = bytearray(got["banks"][b]), want[b]
                        if b == 2: x[under - 64:under - 4] = y[under - 64:under - 4] = bytes(60)
                        self.assertEqual(x, y, "bank %d" % b)
                    for k in ("regs", "mmu", "nextregs", "selected", "l2", "ay", "clip", "palettes", "picture"): self.assertEqual(got[k], plain[k], k)
                    self.assertEqual(set(m.up), {(0, 0xE3, 0, 0, (0, 0, 0))})
                    self.assertEqual(m.roms, [0x30, 0x80] if kind == "no ROM copy" else [0x80])       # the 48K ROM for its font
                    shown = m.screens[-1]
                    for i in cheats: self.assertRegex(shown, r"%d %s +\[%s\]" % (i, cheats[i][0], " ON" if i in on or keys[-1] != "enter" and str(i) in keys else "OFF"))

    def test_a_cheat_is_not_written_over_something_else(self):
        cheats = dict(enumerate(T.PlayMenu.cheats, 1)); (b1, o1, _), (b2, o2, v2) = cheats[2][1]
        for kind in self.kinds:
            for there, on in (([(b2, o2, 0xEE)], (1,)), ([(b1, o1, 0xEE)], (1,)), ([(b2, o2, v2)], (1, 2))):
                with self.subTest(kind, there=there):
                    m = self.run_one(kind, ("1", "2", "enter"), True, there); got = m.all()["banks"]
                    want = {(b, o): v for i in (1, 2) for b, o, v in cheats[i][1]} if on == (1, 2) else {**{(b, o): self.own(kind, b, o) for b, o, _ in cheats[2][1]}, **{(b, o): v for b, o, v in there}, (2, 0x20): 0xC9}
                    self.assertEqual({(b, o): got[b][o] for b, o in want}, want)

    def test_the_short_way_in(self):
        fix = T.PlayMenu(); cheat = T.PlayMenu.cheats[0][1][0]
        for name, patch in (("in the ROM copy", fix.patch), ("no ROM copy", fix.norom)):
            plain = self.run_one(name, (), False).all()
            for menu in (fix.menu(patch, way_at=0x5B80, off=0xA100), T.P.move_way(fix.menu(patch, way_at=0x5B80), fix.game, 0x5C00, 0xA110)[0], T.P.move_way(fix.menu(patch, way_at=0x5B80, off=0xA100), fix.game, 0x5C00, 0xA110)[0]):
              with mock.patch.dict(self.kinds, {name: T.nxc.apply(menu, game=fix.game)}):
                for keys in ((), ("1", "enter")):
                    with self.subTest(name, keys=keys):
                        got = self.run_one(name, keys, False).all()
                        for k in ("regs", "mmu", "nextregs", "selected", "l2", "ay", "clip", "palettes", "picture"): self.assertEqual(got[k], plain[k], k)
                        self.assertEqual(got["banks"][2][cheat[1]], cheat[2] if keys else plain["banks"][2][cheat[1]])

    def test_a_hook_put_in_once_the_game_has_unpacked_itself(self):
        fix = T.PlayMenu(); (_, pokes), hook, was = T.PlayMenu.cheats[0], 0xA123, T.WAS; b, o = 2, hook - 0x8000
        for name, patch, more in (("in the ROM copy", fix.patch, {}), ("in memory", fix.patch, dict(way_at=0x5B80)), ("no ROM copy", fix.norom, dict(way_at=0x5B80))):
            self.kinds["late"] = T.nxc.apply(fix.menu(patch, hook=hook, was=was, late=(2, 0x0800, bytes(3), 0x8803), **more), game=fix.game)
            nex = self.kinds.pop("late"); rom = bytearray(nex[T.offsets(nex)[12]:][:0x4000] if name != "no ROM copy" else N.ROM); jump = b"\xc3" + (b"\x80\x5b" if more else b"\xac\x0e")
            for iff in (False, True):
                with self.subTest(name, iff=iff), mock.patch.object(N, "ROM", rom):
                    m = PlayMachine(nex, iff, ("1", "enter")); m.m.sp = 0xBF00; at = lambda a, n: bytes(m.m.memory[a:a + n])
                    regs = lambda: {**{k: v for k, v in m.all()["regs"].items()}, "pc": 0}
                    first = {**REGS, "sp": 0xBF00, "pc": 0, "iff1": int(iff), "iff2": int(iff)}
                    m.go(47, 0x8800, 0x8803)                       # not unpacked yet: nothing but the instructions
                    self.assertEqual((regs(), at(hook, 5), at(0x8800, 3), m.selected), (first, bytes(5), jump, 0x4B))
                    for i, v in enumerate(was): m.poke(b, o + i, v)
                    slots = dict(m.mmu); m.go(47, 0x8800, 0x8803)
                    self.assertEqual((regs(), at(hook, 5), at(0x8800, 3), m.selected, m.mmu), (first, jump + was[3:], bytes(3), 0x4B, slots))
                    m.go(47, hook, hook + 5)                       # and now the menu, with a cheat
                    self.assertEqual(at(0x8000 + pokes[0][1], 1), bytes((pokes[0][2],)))
                    self.assertEqual(regs(), {**first, "hl": 0x5C00, "sp": 0xBEFC})
                    self.assertEqual(at(0xBEFC, 4), b"\xf0\xde\x45\x12")

    def own(self, kind, bank, at):
        nex = self.kinds[kind]
        return nex[T.offsets(nex)[bank] + at]


if __name__ == "__main__":
    unittest.main()
