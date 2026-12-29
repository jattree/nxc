"""R-Type 1.2's Music, AY sound effects and Kempston mouse options (tools/mods/rtype_gt.py, rtype_gt.asm).

The glue on a Z80: it never writes 7FFD, maps the sound bank (bank 26) in only around the player's own calls, on its
own stack, and puts bank 0 back; each tune start gives the player the tune the mod starts at that moment, after doing
the instruction its CALL took the place of; level 8's boss tune plays once a level load; the pause quietens the AY. The
mouse's two pagings are MMU writes of the same length. The published patch keeps Music and AY effects, no music apart and
has Dean's 1.1 recipe; since 1.3 it also has the G+H menu, and with that taken out it is the same build to the byte. With the
player's own files (the plain tape and RTYPE_GT.SCL, found by MD5 under NXC_REFERENCE)
the builder makes again the very builds the patch rebuilds. Needs sjasmplus and the z80 package; the files are game and
mod data, never in this repository, and the tests that need them skip without them."""
from __future__ import annotations

import glob
import hashlib
import itertools
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

import test_nexclash_dot as T

sys.path.insert(0, str(T.ROOT / "tools" / "mods"))
import rtype_gt as R  # noqa: E402
import play_menu  # noqa: E402

nxc = T.nxc
PATCH = T.ROOT / "patches" / "R-Type (1988)(Electric Dreams Software)" / "R-Type (1988)(Electric Dreams Software).nxc"
MENU_MD5 = "8131fcd8ff6c3a208923569620b9bd6c"        # Dean's build (R.BASE_MD5) with the G+H menu in it
HOOK = (2, 0x3E31, b"\x21\x60\xBE")                   # what the menu's JP took the place of; its way in is in empty memory


def without_menu(nex: bytes) -> bytes:
    """The build with the G+H menu taken out: its bank, its JP and its way in, and nothing else."""
    offs, out = play_menu.offsets(nex), bytearray(nex)
    bank = next(b for b, at in play_menu.places(nex) if at is None)
    for b, at in play_menu.places(nex) - {(bank, None)}:
        out[offs[b] + at] = HOOK[2][at - HOOK[1]] if b == HOOK[0] and 0 <= at - HOOK[1] < 3 else 0
    out[9] -= 1; out[18 + bank] = 0
    del out[offs[bank]:offs[bank] + nxc.BANK]
    return bytes(out)


try:
    import z80
except ImportError:
    z80 = None
HAVE = z80 is not None and shutil.which("sjasmplus") is not None
STUBS = {0xC684: "init", 0xC220: "tick", 0xC253: "tune", 0xC2C5: "line clear", 0x8BAE: "life start",
         0x8696: "title start", 0xFDF0: "fill"}
BACK = 0x0100                                # where a test's call returns to
GAME_SP = 0xFFF0


class Glue:
    """The glue on the z80 package, NEXTREG done here (the package has no Z80N instructions), every routine the glue
    calls a stub that is noted with the MMU, L, SP and C00C as it is called, and returns."""

    def __init__(self, code: bytes, syms: dict[str, int]) -> None:
        self.syms = syms
        self.m = m = z80.Z80Machine()
        m.set_memory_block(syms["pause"], code)
        self.mmu = {6: 0, 7: 1}
        self.ports: list[tuple[int, int]] = []
        self.nextregs: list[tuple[int, int]] = []
        self.calls: list[tuple] = []
        m.set_output_callback(lambda port, value: self.ports.append((port, value)))

    def call(self, name: str, **regs) -> None:
        m = self.m
        m.sp = GAME_SP - 2
        m.set_memory_block(m.sp, BACK.to_bytes(2, "little"))
        m.pc = self.syms[name]
        m.iff1 = m.iff2 = 1
        for k, v in regs.items():
            setattr(m, k, v)
        for _ in range(100000):
            pc = m.pc
            if pc == BACK:
                return
            mem = m.memory
            if pc in STUBS:
                self.calls.append((STUBS[pc], self.mmu[6], self.mmu[7], m.l, m.sp, mem[0xC00C]))
                m.pc = mem[m.sp] | mem[m.sp + 1] << 8
                m.sp += 2
                continue
            if mem[pc] == 0xED and mem[pc + 1] in (0x91, 0x92):
                reg = mem[pc + 2]
                value = mem[pc + 3] if mem[pc + 1] == 0x91 else m.a
                self.nextregs.append((reg, value))
                if 0x50 <= reg <= 0x57:
                    self.mmu[reg - 0x50] = value
                m.pc = pc + (4 if mem[pc + 1] == 0x91 else 3)
                continue
            m.ticks_to_stop = 1
            m.run()
        raise AssertionError("%s did not return" % name)

    def byte(self, name: str) -> int:
        return self.m.memory[self.syms[name]]


@unittest.skipUnless(HAVE, "needs sjasmplus and the z80 package")
class GlueTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.code, cls.syms = R.glue()

    def setUp(self) -> None:
        self.g = Glue(self.code, self.syms)

    def tearDown(self) -> None:
        for port, value in self.g.ports:
            self.assertNotEqual(port & 0x8002, 0, "a 7FFD write: port %04X" % port)          # 128K paging decoding
            self.assertIn(port, (0xFFFD, 0xBFFD, 0x00FE, 0xFFFE), "port %04X" % port)
        for reg, value in self.g.nextregs:
            self.assertIn((reg, value), ((0x56, 52), (0x57, 53), (0x56, 0), (0x57, 1)))
        self.assertEqual(self.g.mmu, {6: 0, 7: 1}, "bank 0 is back at 0xC000")
        for name, mmu6, mmu7, l, sp, effect in self.g.calls:
            if name in ("init", "tick", "tune"):
                self.assertEqual((mmu6, mmu7), (52, 53), "the sound bank is in for the player's %s" % name)
                self.assertTrue(self.syms["stack"] <= sp < self.syms["stack_top"], "on the glue's own stack")
            else:
                self.assertEqual((mmu6, mmu7), (0, 1), "bank 0 is in for the game's own %s" % name)

    def tunes(self) -> list[int]:
        return [l for name, _, _, l, _, _ in self.g.calls if name == "tune"]

    def test_the_tick_initialises_once_and_hands_over_the_effect(self) -> None:
        g = self.g
        g.call("tick", a=0x5A, bc=0x1234, de=0x5678, hl=0x9ABC)
        self.assertEqual([c[0] for c in g.calls], ["init", "tune", "tick"])
        self.assertEqual(self.tunes(), [8])                          # the title tune, as the mod's loader started it
        self.assertEqual(g.m.hl, 0x7A8A)                             # what the CALL took the place of
        self.assertEqual(g.m.sp, GAME_SP)
        g.calls.clear()
        g.m.memory[self.syms["effect"]] = 0x05
        g.call("tick")
        self.assertEqual([(c[0], c[5]) for c in g.calls], [("tick", 0x05)])
        self.assertEqual(g.byte("effect"), 0)
        g.calls.clear()
        g.m.memory[self.syms["effect"]] = 0x17                       # the mod's own fold of the numbers past 15h
        g.call("tick")
        self.assertEqual([(c[0], c[5]) for c in g.calls], [("tick", 0x07)])

    def test_each_moment_starts_its_tune(self) -> None:
        g = self.g
        g.m.memory[self.syms["ready"]] = 1
        for name, regs, tune, before in (("title", {}, 8, "title start"), ("cleared", {}, 0x0B, None), ("over", {}, 0x0A, None),
                                         ("cont", {}, 0x0E, "fill"), ("boss", {"a": 0x77}, 0x0D, None)):
            with self.subTest(name):
                g.calls.clear()
                g.call(name, bc=0x1111, de=0x2222, hl=0x3333, **regs)
                self.assertEqual(self.tunes(), [tune])
                if before:
                    self.assertEqual(g.calls[0][0], before)          # the instruction the CALL replaced, first
                self.assertEqual((g.m.bc, g.m.de), (0x1111, 0x2222))
                self.assertTrue(g.m.iff1)
                self.assertEqual(g.m.sp, GAME_SP)
        self.assertEqual(g.m.memory[0x7A8E], 0x77)                    # boss: LD (7A8E),A done

    def test_a_life_starts_the_level_s_tune(self) -> None:
        g = self.g
        g.m.memory[self.syms["ready"]] = 1
        for digit in range(0x30, 0x3A):
            with self.subTest(level=chr(digit)):
                g.calls.clear()
                g.m.memory[0x719C] = digit
                g.call("life")
                self.assertEqual(g.calls[0][0], "life start")
                self.assertEqual(self.tunes(), [digit - 0x31] if 0x31 <= digit <= 0x38 else [])

    def test_the_player_is_initialised_before_a_first_tune(self) -> None:
        g = self.g
        g.call("cleared")
        self.assertEqual([c[0] for c in g.calls], ["init", "tune"])
        self.assertEqual(g.byte("ready"), 1)

    def test_level_8_s_boss_tune_once_a_level_load(self) -> None:
        g = self.g
        g.m.memory[self.syms["ready"]] = 1
        g.m.memory[0x9005] = 0x45
        g.call("l8", iy=0x9000)
        self.assertEqual(self.tunes(), [])                            # not before a level is loaded
        g.call("loaded", a=0x99)
        self.assertEqual((g.m.a, g.byte("l8_boss")), (0, 1))
        self.assertIn((0x00FE, 0), g.ports)                           # XOR A, OUT (FE),A: what the CALL replaced
        for _ in range(3):
            g.call("l8", iy=0x9000, bc=0x4444, de=0x5555, hl=0x6666)
            self.assertEqual(g.m.a, 0x45)                             # LD A,(IY+5): what the CALL replaced
            self.assertEqual((g.m.bc, g.m.de, g.m.hl), (0x4444, 0x5555, 0x6666))
        self.assertEqual(self.tunes(), [0x0F])

    def test_the_pause_quietens_the_ay(self) -> None:
        g = self.g
        g.call("pause", a=0x12, bc=0x3456)
        self.assertEqual(g.ports, [(0xFFFD, 8), (0xBFFD, 0), (0xFFFD, 9), (0xBFFD, 0), (0xFFFD, 10), (0xBFFD, 0)])
        self.assertEqual([c[0] for c in g.calls], ["line clear"])     # then the game's own CALL C2C5
        self.assertEqual((g.m.a, g.m.bc), (0x12, 0x3456))

    def test_the_glue_fits_its_room(self) -> None:
        self.assertEqual(self.syms["pause"], 0x3E40)                  # after the register block Dean's start-up writes
        self.assertLessEqual(self.syms["glue_end"], 0x4000)
        self.assertEqual(self.syms["pause_end"], self.syms["tick"])   # the pause alone, for AY sound effects


@unittest.skipUnless(HAVE, "needs sjasmplus and the z80 package")
class MousePaging(unittest.TestCase):
    def test_the_pagings_are_mmu_writes_of_the_same_length(self) -> None:
        for old, new in (R.TO_BANK4, R.BACK_LONG, R.BACK_SHORT):
            self.assertEqual(len(old), len(new))
            self.assertIn(b"\xED\x79", old)                           # OUT (C),A with BC = 7FFD
            self.assertNotIn(b"\xED\x79", new)
            self.assertEqual(new[:3], b"\xED\x91\x57")                 # NEXTREG 57h,n
            self.assertEqual(new[4:], bytes(len(new) - 4))            # then NOPs
        self.assertEqual((R.TO_BANK4[1][3], R.BACK_LONG[1][3], R.BACK_SHORT[1][3]), (9, 1, 1))

    def test_a_changed_byte_is_refused(self) -> None:
        with self.assertRaises(nxc.Wrong):
            R.no_7ffd(bytes(25), 0x8B3E, [(1, R.TO_BANK4)])


@unittest.skipUnless(PATCH.exists(), "the R-Type patch is not here")
class Published(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.f = PATCH.read_bytes()

    def test_the_toggles_and_their_rule(self) -> None:
        self.assertEqual(nxc.toggles_of(self.f), [(R.INTRO, False), (R.MUSIC, True), (R.EFFECTS, True), (R.MOUSE, True)])
        self.assertEqual([nxc.rule_text(self.f, r) for r in nxc.rules_of(self.f)], ["%s excludes %s" % (R.MUSIC, R.EFFECTS)])
        lines = nxc.menu_lines(self.f)
        counts = {i: (len(l[3]) if l[0] == 2 else 1) for i, l in enumerate(lines) if l[0] in (2, 3)}
        lr = nxc.line_rules(self.f, nxc.rules_of(self.f))
        names = [l[1] for l in lines]
        for first, second in ((R.MUSIC, R.EFFECTS), (R.EFFECTS, R.MUSIC)):
            states = [0] * len(lines); states[0] = 1
            for name in (first, second, R.MOUSE, R.INTRO):
                nxc.menu_key(states, names.index(name), counts, lr)
            on = {names[i] for i, v in enumerate(states) if i in counts and v}
            self.assertEqual(on, {second, R.MOUSE, R.INTRO})          # the second turns the first off

    def test_dean_s_recipe_and_the_credits(self) -> None:
        inf, prf = nxc.text_fields(self.f, b"INF1"), nxc.text_fields(self.f, b"PRF1")
        self.assertEqual((inf["version"], inf["patch_by"], inf["build_screen"], inf["nex_md5"]), ("1.3", "Bleugh", "nex", MENU_MD5))
        self.assertIn("Goodboy & Tiboh", inf["credit"])
        self.assertIn("Goodboy & Tiboh", inf["notes"])
        for n in (1, 2, 3):                                           # the logic toggles' proof lines, by choice
            self.assertIn("toggle_%d" % n, prf)
        self.assertEqual(set(nxc.help_texts(self.f)), {"toggle_2", "toggle_3", "toggle_4"})
        self.assertEqual([t[1] for t in nxc.trainers(self.f)], ["Infinite lives", "Immunity", "Absolute invincibility", "Immortality"])
        self.assertEqual(nxc.trainers(self.f)[0][2], [(2, 0x11FE, 0)])  # the mod's CHEAT, byte for byte
        self.assertEqual(len(nxc.targets(self.f)), 7)
        self.assertEqual(len(nxc.rejects_of(self.f)), 6)


def found_files() -> dict[str, Path]:
    wanted = {R.TAPE_MD5: None, R.SCL_MD5: None}
    for pattern in ("*.tap", "*.scl", "*.SCL"):
        for path in glob.glob(str(T.REFERENCE / "**" / pattern), recursive=True):
            p = Path(path)
            if p.stat().st_size < 200000:
                d = hashlib.md5(p.read_bytes()).hexdigest()
                if d in wanted and wanted[d] is None:
                    wanted[d] = p
    return wanted


@unittest.skipUnless(HAVE, "needs sjasmplus and the z80 package")
@unittest.skipUnless(PATCH.exists(), "the R-Type patch is not here")
class Rebuilt(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        files = found_files()
        if None in files.values():
            raise unittest.SkipTest("the plain R-Type tape and RTYPE_GT.SCL are not under NXC_REFERENCE")
        cls.tape, cls.scl = files[R.TAPE_MD5].read_bytes(), files[R.SCL_MD5].read_bytes()
        cls.f = PATCH.read_bytes()
        cls.made = None
        rel = str(PATCH.relative_to(T.ROOT))
        for rev in subprocess.run(["git", "-C", str(T.ROOT), "log", "--format=%H", "--", rel], capture_output=True, text=True).stdout.split():
            data = subprocess.run(["git", "-C", str(T.ROOT), "show", "%s:%s" % (rev, rel)], capture_output=True).stdout
            if hashlib.md5(data).hexdigest() == R.PATCH11_MD5:            # 1.1, from this repository's history
                cls.made = R.builds(data, cls.tape, cls.scl)
                break
        if cls.made is None:
            raise unittest.SkipTest("R-Type 1.1 is not in this repository's history")

    def test_the_patch_rebuilds_each_build(self) -> None:
        whole = nxc.apply(self.f, game=self.tape)
        self.assertEqual(hashlib.md5(whole).hexdigest(), MENU_MD5)
        self.assertEqual(hashlib.md5(without_menu(whole)).hexdigest(), R.BASE_MD5)
        self.assertEqual(without_menu(whole), self.made["base.nex"])
        for name, file in ((R.INTRO, "intro.nex"), (R.MUSIC, "music.nex"), (R.EFFECTS, "effects.nex"), (R.MOUSE, "mouse.nex")):
            with self.subTest(name):
                self.assertEqual(without_menu(nxc.apply(self.f, game=self.tape, toggles=[name])), self.made[file])

    def test_every_allowed_combination_is_the_builds_together(self) -> None:
        base = bytearray(self.made["base.nex"])
        names = {R.INTRO: "intro.nex", R.MUSIC: "music.nex", R.EFFECTS: "effects.nex", R.MOUSE: "mouse.nex"}
        for k in range(1, 5):
            for on in itertools.combinations(names, k):
                if R.MUSIC in on and R.EFFECTS in on:
                    continue
                with self.subTest(on=on):
                    want = bytearray(base)
                    for n in on:
                        b = self.made[names[n]]
                        for i in range(len(base)):
                            if b[i] != base[i]:
                                want[i] = b[i]
                    self.assertEqual(without_menu(nxc.apply(self.f, game=self.tape, toggles=list(on))), bytes(want))

    def test_the_music_build_holds_no_7ffd_paging_of_its_own(self) -> None:
        base = self.made["base.nex"]
        for name in ("music.nex", "effects.nex", "mouse.nex"):
            b = self.made[name]
            changed = [i for i in range(len(base)) if b[i] != base[i]]
            runs, start = [], None
            for i in changed + [None]:
                if start is not None and (i is None or i > prev + 8):
                    runs.append(b[start - 3:prev + 4]); start = None
                if i is None:
                    break
                if start is None:
                    start = i
                prev = i
            for r in runs:
                self.assertNotIn(b"\x01\xFD\x7F", r, name)            # LD BC,7FFD
