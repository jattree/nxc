"""The .NEXCLASH dot command with tape targets, on the Z80 harness: the made-up game of tape_game.py from a .tap and a .tzx,
the clash fix on and off, trainers, a set, a 48K game, and every refusal of a damaged table, each against tools/nxc.py byte
for byte. A control after each kind restores a mistake in the loader's source and shows that the test catches it."""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

import tape_game as G
import test_nexclash_dot as T
import test_nxc_tape as P

H = T.H
nxc = T.nxc
NEX, Z80 = T.NEX, T.Z80
TMP = os.environ.get("TMPDIR")
DAMAGED = "Patch damaged: get it again"
LEVEL = T.LEVEL
WRONG = "Wrong game file for this patch"
GAME_BAD = "Game file is damaged"


def with_colours(patch_args=None):
    """The made-up game with a colour set, so that a tape's pages come after a set's."""
    blocks = G.data_blocks()
    start = G.start_banks(blocks)
    nex, extra = G.build(start, blocks, nxc.ORDER)
    painted = bytearray(nex)
    painted[512 + 16384 + 0x2050] ^= 0x5A                     # bank 2, which the tape fills
    with tempfile.TemporaryDirectory(dir=TMP) as d:
        tmp = Path(d)
        for name, data in (("game.tap", G.tap(blocks)), ("start.z80", G.start_z80(start)), ("o.nex", nex), ("p.nex", bytes(painted))):
            (tmp / name).write_bytes(data)
        patch, _ = nxc.make(str(tmp / "game.tap"), str(tmp / "o.nex"), dict(title="Tape Game", file="game.tap"), dict(build="t", publisher="T, 2026"),
                            colours={"Painted": str(tmp / "p.nex")}, trainer_blocks=[nxc.trn1("Lives", [(2, 0x2010, 0xAB)])],
                            start=str(tmp / "start.z80"), tape_banks=extra)
    return patch, nex, bytes(painted), G.tap(blocks)


@T.needs_tools
@unittest.skipUnless(T.ZX0_TOOL.exists(), "the zx0 compressor is missing: set NXC_ZX0_DIR")
class TapeLoader(T.Base):
    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.patch, cls.nex, cls.tap, cls.tzx, cls.z80, cls.banks = P.made()

    def go(self, patch=None, files=None, keys=("enter",), **options):
        m = self.machine({"patch.nxc": self.patch if patch is None else patch, **(files if files is not None else {"game.tap": self.tap})},
                         keys=keys, **options)
        failed, message = m.run('"patch.nxc"')
        return m, failed, message

    def made_it(self, m, failed, message, name, want) -> None:
        self.assertFalse(failed, message)
        self.assertEqual(m.clean(), [])
        self.assertEqual(bytes(m.written[name]), want)

    def fixed_off(self, m, failed, message, want) -> None:
        """The clash fix off as tools/nxc.py writes it: the plain .nex when the table makes a bank above 7, else the .z80."""
        plain = want[:8] == b"NextV1.2"
        self.made_it(m, failed, message, NEX if plain else Z80, want)
        self.assertEqual(sorted(m.written), [NEX if plain else Z80])

    def test_the_nex_from_the_tap_and_from_the_tzx(self) -> None:
        for files in ({"game.tap": self.tap}, {"game.tzx": self.tzx}, {"game.tap": b"x" * 9, "game.tzx": self.tzx}):
            with self.subTest(files=sorted(files)):
                m, failed, message = self.go(files=files)
                self.made_it(m, failed, message, NEX, self.nex)

    def test_a_trainer_on_the_nex(self) -> None:
        m, failed, message = self.go(keys=["1", "enter"])
        self.made_it(m, failed, message, NEX, nxc.apply(self.patch, game=self.tap, chosen=[1]))

    def test_the_clash_fix_off_is_the_start_checked_with_or_without_a_trainer(self) -> None:
        for keys, chosen in ((["2", "enter"], []), (["1", "2", "enter"], [1])):
            for files, tape in (({"game.tap": self.tap}, self.tap), ({"game.tzx": self.tzx}, self.tzx)):
                with self.subTest(keys=keys, tape=sorted(files)):
                    m, failed, message = self.go(files=files, keys=keys)
                    want = nxc.original_with_pokes(self.patch, tape, chosen)
                    self.assertEqual(want[:8], b"NextV1.2")                  # bank 20: the plain .nex
                    self.fixed_off(m, failed, message, want)

    def test_the_clash_fix_off_without_a_bank_above_7_is_the_z80(self) -> None:
        patch, nex, tap, tzx, z80, banks = P.made(tzx_too=False, tape_banks=())
        for keys, chosen in ((["2", "enter"], []), (["1", "2", "enter"], [1])):
            with self.subTest(keys=keys):
                m, failed, message = self.go(patch, {"game.tap": tap}, keys=keys)
                want = nxc.original_with_pokes(patch, tap, chosen)
                self.assertEqual(want[:55], nxc.start_header(z80))
                self.fixed_off(m, failed, message, want)

    def test_no_place_for_the_tail_keeps_the_z80(self) -> None:
        """A start with no place for the plain .nex's tail (New Zealand Story's SP 0xFFFC, Rick Dangerous 2's 0x0000, and
        0x5B00 taken): the .z80, as before the plain .nex, byte for byte nxc.py's, with and without a trainer."""
        for sp in (0xFFFC, 0x0000):
            patch, z80 = P.without_tail_place(self.patch, self.tap, self.banks, sp)
            for keys, chosen in ((["2", "enter"], []), (["1", "2", "enter"], [1])):
                with self.subTest(sp=hex(sp), keys=keys):
                    m, failed, message = self.go(patch, {"game.tap": self.tap}, keys=keys)
                    want = nxc.original_with_pokes(patch, self.tap, chosen)
                    if not chosen:
                        self.assertEqual(want, z80)
                    self.fixed_off(m, failed, message, want)
                    self.assertEqual(sorted(m.written), [Z80])
        binary, symbols = H.assemble([("        jr      nc,.z80                     ; no place: the .z80, as a loader before the plain .nex\n", "        nop\n        nop\n")])
        m = self.machine({"patch.nxc": patch, "game.tap": self.tap}, keys=["2", "enter"], binary=binary, symbols=symbols)
        m.run('"patch.nxc"')
        self.assertNotIn(Z80, m.written, "control: a loader without the check writes the plain .nex")

    def test_a_48k_start_with_a_bank_above_7_keeps_the_z80(self) -> None:
        """A 48K start whose table makes a bank above 7 (Inferno, Super Tank Simulator): the .z80, byte for byte nxc.py's."""
        patch, nex, tap, tzx, z80, banks = P.made(is128=False, tzx_too=False)
        above = P.with_extra_bank(patch, tap)
        for keys, chosen in ((["2", "enter"], []), (["1", "2", "enter"], [1])):
            with self.subTest(keys=keys):
                m, failed, message = self.go(above, {"game.tap": tap}, keys=keys)
                want = nxc.original_with_pokes(above, tap, chosen)
                self.assertNotEqual(want[:8], b"NextV1.2")
                self.fixed_off(m, failed, message, want)
        check = "        ld      a,(z80_128)                 ; a 48K start keeps the .z80 (the spec's \"Clash fix off\")\n        or      a\n        jr      z,.z80\n"
        binary, symbols = H.assemble([(check, "        nop\n")])
        m = self.machine({"patch.nxc": above, "game.tap": tap}, keys=["2", "enter"], binary=binary, symbols=symbols)
        m.run('"patch.nxc"')
        self.assertNotIn(Z80, m.written, "control: a loader without the check writes the plain .nex")

    def test_the_plain_nex_with_a_poke_in_an_extra_bank_and_its_memory(self) -> None:
        patch, nex, tap, tzx, z80, banks = P.made(tzx_too=False, tape_banks=(60,), trainers=[nxc.trn1("Level", [(60, 0x3F05, 0x42)])])
        m, failed, message = self.go(patch, {"game.tap": tap}, keys=["2", "3", "enter"])
        self.fixed_off(m, failed, message, nxc.original_with_pokes(patch, tap, ["Level"]))
        self.assertEqual(nxc.nex_banks(bytes(m.written[NEX]))[60][0x3F05], 0x42)
        m, failed, message = self.go(patch, {"game.tap": tap}, keys=["3", "enter"], total_pages=122)   # banks 0 to 60: 122 8K pages
        self.fixed_off(m, failed, message, nxc.original_with_pokes(patch, tap, []))
        m, failed, message = self.go(patch, {"game.tap": tap}, keys=["3", "enter"], total_pages=120)
        self.assert_refused(m, failed, message, "Needs more RAM")

    def test_a_48k_game(self) -> None:
        patch, nex, tap, tzx, z80, banks = P.made(is128=False)
        m, failed, message = self.go(patch, {"game.tzx": tzx})
        self.made_it(m, failed, message, NEX, nex)
        m, failed, message = self.go(patch, {"game.tap": tap}, keys=["1", "2", "enter"])
        self.made_it(m, failed, message, Z80, nxc.original_with_pokes(patch, tap, [1]))

    def test_with_a_colour_set_the_pages_add_up(self) -> None:
        patch, nex, painted, tap = with_colours()
        self.assertEqual(nxc.apply(patch, game=tap, colours="Painted"), painted)
        m, failed, message = self.go(patch, {"game.tap": tap}, keys=["3", "enter"])
        self.made_it(m, failed, message, NEX, painted)
        self.assertEqual(m.peak_pages, 13)                     # (and one to pack the .nex, while there is room)
        m, failed, message = self.go(patch, {"game.tap": tap}, keys=["3", "enter"], free_pages=11)
        self.assert_refused(m, failed, message, "Needs 96K free RAM")

    def test_not_enough_ram_for_the_table(self) -> None:
        m, failed, message = self.go(free_pages=8)
        self.assert_refused(m, failed, message, "Needs 72K free RAM")

    def test_the_wrong_tape(self) -> None:
        wrong = bytearray(self.tap)
        wrong[-1] ^= 1
        m, failed, message = self.go(files={"game.tap": bytes(wrong)})
        self.assert_refused(m, failed, message, WRONG)

    def test_every_damaged_table_is_refused_with_nothing_written(self) -> None:
        rules = P.TableRules("test_every_rule")
        P.TableRules.setUpClass()
        r = P.TableRules
        c, s, h = list(r.parts["copies"]), list(r.parts["sites"]), r.parts["header"]
        k, src, n, b, o = c[0]
        tables = {
            "past the last block": r.remade(rules, copies=[(len(r.blocks), 0, 1, b, o)] + c[1:]),
            "past the block's end": r.remade(rules, copies=[(k, r.blocks[k][1] - n + 1, n, b, o)] + c[1:]),
            "the 1025th block": r.remade(rules, copies=[(1024, 0, 1, b, o)] + c[1:]),
            "a bank of 112": r.remade(rules, copies=c + [(k, 0, 1, 112, 0)]),
            "a length of 0": r.remade(rules, copies=[(k, src, 0, b, o)] + c[1:]),
            "past the bank's end": r.remade(rules, copies=[(k, 0, 17, b, 16380)] + c[1:]),
            "copies out of order": r.remade(rules, copies=c[1:2] + c[:1] + c[2:]),
            "sites out of order": r.remade(rules, sites=s[::-1]),
            "a site of length 0": r.remade(rules, sites=[(s[0][0], s[0][1], b"")] + s[1:]),
            "a site past its bank": r.remade(rules, sites=s + [(1, 16383, b"ab")]),
            "the wrong CRC": r.remade(rules, crc=r.parts["crc"] ^ 1),
            "a header saying version 3": r.remade(rules, header=h[:30] + b"\x36\x00" + h[32:]),
            "a header with a PC in it": r.remade(rules, header=h[:6] + b"\x01\x00" + h[8:]),
            "hardware mode 4": r.remade(rules, header=h[:34] + b"\x04" + h[35:]),
            "a byte left over": r.remade(rules) + b"\0",
            "cut short": r.remade(rules)[:-1],
            "too short for its counts": r.remade(rules)[:62],
        }
        listed = P.with_table(self.patch, self.tap, r.remade(rules, copies=c + [(k, 0, 1, 30, 0)]))
        for name, table in tables.items():
            patch = P.with_table(self.patch, self.tap, table)
            for keys in (["enter"], ["2", "enter"]):
                with self.subTest(name, keys=keys):
                    with self.assertRaises(nxc.Wrong):
                        nxc.apply(patch, game=self.tap)
                    m, failed, message = self.go(patch, keys=keys)
                    self.assert_refused(m, failed, message, DAMAGED)
        m, failed, message = self.go(listed)
        self.assert_refused(m, failed, message, DAMAGED)
        m, failed, message = self.go(listed, keys=["2", "enter"])      # with the fix off, a bank above OPT1's: damage too
        self.assert_refused(m, failed, message, DAMAGED)
        with self.assertRaises(nxc.Wrong):
            nxc.original_with_pokes(listed, self.tap, [])

    def test_the_structure_before_the_menu(self) -> None:
        s = P.Structure("test_the_clear_head")
        P.Structure.setUpClass()
        def heads(new):
            def edit(bl, st):
                for e in bl:
                    if e[0] == nxc.TAPE_TAG:
                        e[1] = new + nxc.parse_tap1(e[1])["data"]
            return edit
        def opt(value):
            def edit(bl, st):
                for e in bl:
                    if e[0] == b"OPT1":
                        e[1] = value
            return edit
        def drop(bl, st):
            bl[:] = [e for e in bl if e[0] != nxc.TAPE_TAG]
        def split(bl, st):
            for n, e in enumerate(bl):
                if e[0] == nxc.TAPE_TAG:
                    data = nxc.parse_tap1(e[1])["data"]
                    bl[n:n + 1] = [[e[0], b"\0\x01\0" + data], [e[0], b"\0\x01\x01" + data]]
                    return
        cases = {"a target missing": (heads(b"\0\x01\0"), DAMAGED), "a target twice": (heads(b"\0\x03\0\x01\x01"), DAMAGED),
                 "a target that is not there": (heads(b"\0\x03\0\x01\x02"), DAMAGED), "no targets": (heads(b"\0\0"), DAMAGED),
                 "no table": (drop, DAMAGED), "a stream twice": (split, DAMAGED), "no tape flag": (opt(b"\x01\x00\x14"), DAMAGED),
                 "an unknown flag": (opt(b"\x01\x11\x14"), LEVEL), "the rules flag without OPR1": (opt(b"\x01\x05\x14"), DAMAGED)}
        for name, (edit, said) in cases.items():
            with self.subTest(name):
                patch = T.rekey(self.patch, self.tap, edit)
                with self.assertRaises(nxc.Wrong):
                    nxc.apply(patch, game=self.tap)
                m, failed, message = self.go(patch)
                self.assert_refused(m, failed, message, said)
                self.assertEqual(m.opened, ["patch.nxc"])

    def test_a_tape_and_a_snapshot_of_its_start(self) -> None:
        patch, nex, tap, tzx, z80, banks = P.made(tzx_too=False, tape_banks=())
        both = nxc.add_target(patch, tap, z80, nxc.KIND_Z80, dict(file="start.z80"))
        for files in ({"start.z80": z80}, {"game.tap": tap}):
            with self.subTest(files=sorted(files)):
                m, failed, message = self.go(both, files)
                self.made_it(m, failed, message, NEX, nex)

    def test_a_cut_or_mixed_file_stops_before_anything_is_written(self) -> None:
        said = "NEXCLASH cut or mixed: recopy it"
        one = H.FIRST_PART + self.symbols["ov_size"]
        two = one + self.symbols["tape1_size"]
        menu_at = self.symbols["FILE_MENU_AT"]         # the menu's part, then the menu .nex's writer, follow the tape parts
        writer_end = self.symbols["FILE_STUB1_AT"]     # then the two stubs, each with its tag
        stub_end = self.symbols["FILE_STUB2_AT"]
        pstub_end = self.symbols["FILE_PSTUB_AT"] + self.symbols["PSTUB_LEN"] + 4   # the plain .nex's stub, before the known-dumps part
        for name, binary, key_sets in (("no tape parts", self.binary[:one], None), ("the first cut short", self.binary[:two - 1], None),
                                       ("the first mixed", self.binary[:two - 4] + b"XXXX" + self.binary[two:], None),
                                       ("the third mixed", self.binary[:menu_at - 4] + b"XXXX" + self.binary[menu_at:], None),
                                       ("the writer cut short", self.binary[:writer_end - 1], (["space"],)),
                                       ("the writer mixed", self.binary[:writer_end - 4] + b"XXXX" + self.binary[writer_end:], (["space"],)),
                                       ("its stub mixed", self.binary[:stub_end - 4] + b"XXXX" + self.binary[stub_end:], (["space"],)),
                                       ("the plain stub mixed", self.binary[:pstub_end - 4] + b"XXXX" + self.binary[pstub_end:], (["2", "enter"],))):
            for keys in key_sets or (["enter"], ["2", "enter"]):
                with self.subTest(name, keys=keys):
                    m = self.machine({"patch.nxc": self.patch, "game.tap": self.tap}, keys=keys, binary=binary)
                    failed, message = m.run('"patch.nxc"')
                    self.assertEqual((failed, message), (True, said))
                    self.assertEqual(m.written, {})
                    self.assertEqual(m.clean(), [])

    def test_a_tape_with_byte_maps(self) -> None:
        patch, nex, tap, tzx, z80, banks = P.made_mapped()
        for files, tape in (({"game.tap": tap}, tap), ({"game.tzx": tzx}, tzx)):
            with self.subTest(files=sorted(files)):
                m, failed, message = self.go(patch, files)
                self.made_it(m, failed, message, NEX, nex)
                m, failed, message = self.go(patch, files, keys=["1", "2", "enter"])
                self.fixed_off(m, failed, message, nxc.original_with_pokes(patch, tape, [1]))

    def test_every_damaged_map_list_is_refused(self) -> None:
        r = P.ByteMaps
        r.setUpClass()
        t = P.ByteMaps("test_steps")
        maps = sorted(r.parts["maps"].items())
        c0, s0 = maps[0]
        X, ROL = P.X, P.ROL
        tables = {
            "an empty list": t.remade([]) + b"\0\0",
            "a copy that is not there": t.remade(maps + [(len(r.parts["copies"]), s0)]),
            "a copy twice": t.remade([maps[0], maps[0]] + maps[1:]),
            "copies out of order": t.remade(maps[::-1]),
            "no steps": t.remade([(c0, ())] + maps[1:]),
            "nine steps": t.remade([(c0, ((X, 1),) * 9)] + maps[1:]),
            "an op of 0": t.remade([(c0, ((0, 1),))] + maps[1:]),
            "an op of 4": t.remade([(c0, ((4, 1),))] + maps[1:]),
            "a rotation of 0": t.remade([(c0, ((ROL, 0),))] + maps[1:]),
            "a rotation of 8": t.remade([(c0, ((ROL, 8),))] + maps[1:]),
            "a byte left over": r.table + b"\0",
            "cut short": r.table[:-1],
            "a well-formed map that is wrong": t.remade([(c0, ((X, 0x01),) + s0[1:])] + maps[1:]),
        }
        for name, table in tables.items():
            patch = P.with_table(r.patch, r.tap, table)
            for keys in (["enter"], ["2", "enter"]):
                with self.subTest(name, keys=keys):
                    with self.assertRaises(nxc.Wrong):
                        nxc.apply(patch, game=r.tap)
                    m, failed, message = self.go(patch, {"game.tap": r.tap}, keys=keys)
                    self.assert_refused(m, failed, message, DAMAGED)

    def test_measure(self) -> None:
        m, failed, message = self.go()
        self.assertFalse(failed, message)
        print("\nTape, the made-up game: %d T-states from start to end, %d pages at most" % (m.ticks, m.peak_pages))

    def test_controls(self) -> None:
        """Each mistake, put back in the loader, is caught by a test above."""
        def run(replace, **kw):
            binary, symbols = H.assemble(replace)
            m = self.machine({"patch.nxc": kw.get("patch", self.patch), **kw.get("files", {"game.tap": self.tap})}, keys=kw.get("keys", ("enter",)),
                             binary=binary, symbols=symbols)
            try:
                failed, message = m.run('"patch.nxc"')
            except H.Hung as e:
                return True, str(e), m
            return failed, message, m
        r = P.TableRules
        r.setUpClass()
        rules = P.TableRules("test_every_rule")
        c = list(r.parts["copies"])
        order = P.with_table(self.patch, self.tap, r.remade(rules, copies=c[1:2] + c[:1] + c[2:]))
        crc = P.with_table(self.patch, self.tap, r.remade(rules, crc=r.parts["crc"] ^ 1))
        controls = {
            "no order check": ([("        jr      c,.later\n        jp      nz,bad_patch\n", "        jr      .later\n        jp      nz,bad_patch\n")], dict(patch=order)),
            "no CRC check": ([("        cpl\n        cp      (hl)\n        jp      nz,bad_patch\n        inc     hl\n        inc     de\n        djnz    .c\n        ret",
                               "        cpl\n        cp      (hl)\n        nop\n        nop\n        nop\n        inc     hl\n        inc     de\n        djnz    .c\n        ret")], dict(patch=crc)),
        }
        for name, (replace, kw) in controls.items():
            with self.subTest(name):
                failed, message, m = run(replace, **kw)
                self.assertFalse(failed, f"{name}: the broken loader was still refused: {message}")
        b = P.ByteMaps
        b.setUpClass()
        maps = sorted(b.parts["maps"].items())
        twice = P.with_table(b.patch, b.tap, P.ByteMaps("test_steps").remade([maps[0], maps[0]] + maps[1:]))
        with self.subTest("no check that map copies rise"):
            failed, message, m = run([("        sbc     hl,de\n        jp      c,bad_patch\n        add     hl,de\n        ld      de,(tap_count)\n",
                                       "        sbc     hl,de\n        nop\n        nop\n        nop\n        add     hl,de\n        ld      de,(tap_count)\n")],
                                     patch=twice, files={"game.tap": b.tap})
            self.assertFalse(failed, f"the broken loader was still refused: {message}")
        with self.subTest("no byte maps applied"):                # the good patch then fails its CRC
            failed, message, m = run([("        pop     hl\n        call    copy_map\n", "        pop     hl\n        nop\n        nop\n        nop\n")],
                                     patch=b.patch, files={"game.tap": b.tap})
            self.assertEqual((failed, message), (True, DAMAGED))
        with self.subTest("a loader without byte maps"):         # says it needs a newer one, before the menu
            failed, message, m = run([("OPT_RULES | OPT_TAPE_MAPS) & $ff", "OPT_RULES) & $ff")], patch=b.patch, files={"game.tap": b.tap})
            self.assertEqual((failed, message), (True, LEVEL))
            self.assertEqual(m.written, {})



def published_dumps(patch: bytes) -> tuple[dict[str, bytes], object] | None:
    """The first target of a published patch whose every file is under NXC_REFERENCE, found by the MD5s its TGT1 gives:
    ({name the target gives: bytes}, the game as nxc.py takes it), or None. The dumps are never in this repository."""
    import glob
    import hashlib
    wanted = {}
    for e in nxc.targets(patch):
        fields = dict(l.split("=", 1) for l in e["text"].decode("latin-1").splitlines() if "=" in l)
        md5s = [fields.get("md5" if k == 0 else "md5_%d" % (k + 1)) for k in range(len(e["files"]))]
        if all(md5s):
            wanted[e["index"]] = (e, md5s)
    sizes = {n for e, _ in wanted.values() for _, _, n in e["files"]}
    found = {}
    for pattern in ("*.tap", "*.tzx"):
        for path in glob.glob(str(T.REFERENCE / "**" / pattern), recursive=True):
            p = Path(path)
            if p.stat().st_size in sizes:
                found.setdefault(hashlib.md5(p.read_bytes()).hexdigest(), p.read_bytes())
    for e, md5s in wanted.values():
        if all(m in found for m in md5s):
            files = {name: found[m] for (name, _, _), m in zip(e["files"], md5s)}
            data = list(files.values())
            game = data[0] if len(data) == 1 else nxc.FileSet(data, [k for _, k, _ in e["files"]])
            return files, game
    return None


@T.needs_tools
@unittest.skipUnless(T.ZX0_TOOL.exists(), "the zx0 compressor is missing: set NXC_ZX0_DIR")
class PublishedKeepTheZ80(T.Base):
    """Published patches whose tables make banks above 7 but which keep the .z80 with the clash fix off, as before the
    plain .nex, byte for byte nxc.py's: New Zealand Story and Rick Dangerous 2, whose starts leave the tail no place (SP
    0xFFFC and 0x0000, 0x5B00 taken), and Inferno and Super Tank Simulator, 48K starts. Skipped for a game whose dumps
    are not under NXC_REFERENCE."""
    GAMES = ("New Zealand Story, The (1989)(Ocean)(48K-128K)", "Rick Dangerous 2 (1990)(Micro Style)(48K-128K)",
             "Inferno (1993)(Proxima Software)", "Super Tank Simulator (1989)(Codemasters)")

    def test_each(self) -> None:
        ran = 0
        for name in self.GAMES:
            patch = (T.ROOT / "patches" / name / (name + ".nxc")).read_bytes()
            dumps = published_dumps(patch)
            if dumps is None:
                continue
            files, game = dumps
            main = next(i for i, l in enumerate(nxc.menu_lines(patch, 111)) if l[0] == 1)
            with self.subTest(name):
                m = self.machine({"patch.nxc": patch, **files}, keys=[str((main + 1) % 10), "enter"])
                failed, message = m.run('"patch.nxc"', limit_seconds=900)
                self.assertFalse(failed, message)
                want = nxc.original_with_pokes(patch, game, [])
                self.assertNotEqual(want[:8], b"NextV1.2")
                self.assertEqual(sorted(m.written), [Z80])
                self.assertEqual(bytes(m.written[Z80]), want)
                ran += 1
        if not ran:
            self.skipTest("neither game's dumps are under NXC_REFERENCE")


if __name__ == "__main__":
    unittest.main()
