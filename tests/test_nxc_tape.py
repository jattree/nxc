"""Tape targets and TAP1 through tools/nxc.py, on the made-up game in tape_game.py: the data blocks of a .tap and a .tzx, the
table and every rule a reader checks in it, the clash fix off, several releases, the structure checks and the keying, and
that a patch holds none of the tape. Needs the zx0 compressor (NXC_ZX0_DIR)."""
from __future__ import annotations

import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

import tape_game as G
import test_nexclash_dot as T

nxc = T.nxc
ROOT = T.ROOT
TMP = os.environ.get("TMPDIR")


def needs(cls):
    cls = unittest.skipUnless(nxc is not None, "tools/nxc.py cannot be imported")(cls)
    return unittest.skipUnless(T.ZX0_TOOL.exists(), "the zx0 compressor is missing: set NXC_ZX0_DIR")(cls)


def made(is128: bool = True, tzx_too: bool = True, tape_banks=(20,), residual_max=None, banks=None, trainers=()):
    """(patch, .nex, .tap, .tzx, start .z80, start banks) for the made-up game, the .tzx added as a second release. Its
    level blocks go in the extra bank tape_banks names, 20 if none; trainers: more TRN1 blocks after Lives."""
    blocks = G.data_blocks()
    start = banks or G.start_banks(blocks, is128)
    at = tape_banks[0] if tape_banks else 20
    nex, extra = G.build(start, blocks, nxc.ORDER, at)
    if not is128 or not tape_banks:
        nex = without_bank(nex, at)
    tap, tzx, z80 = G.tap(blocks), G.tzx(blocks), G.start_z80(start)
    with tempfile.TemporaryDirectory(dir=TMP) as d:
        tmp = Path(d)
        (tmp / "game.tap").write_bytes(tap)
        (tmp / "start.z80").write_bytes(z80)
        (tmp / "o.nex").write_bytes(nex)
        patch, _ = nxc.make(str(tmp / "game.tap"), str(tmp / "o.nex"), dict(title="Tape Game", file="game.tap"), dict(build="t", publisher="T, 2026"),
                            trainer_blocks=[nxc.trn1("Lives", [(2, 0x2010, 0xAB)])] + list(trainers), start=str(tmp / "start.z80"),
                            tape_banks=list(tape_banks) if is128 else [], residual_max=residual_max)
    if tzx_too:
        patch = nxc.add_target(patch, tap, tzx, nxc.KIND_TZX, dict(file="game.tzx"))
    return patch, nex, tap, tzx, z80, start


def plain_banks(out: bytes, banks) -> dict:
    """A plain .nex's banks of those in banks, after checking its stub's bank: the stub, then the start header at
    PLAIN_STUB_HEAD, and zeros."""
    nb = nxc.nex_banks(out)
    stub = nb[out[139]]
    head = stub[nxc.PLAIN_STUB_HEAD:nxc.PLAIN_STUB_HEAD + 55]
    assert stub == nxc.PLAIN_STUB + bytes(nxc.PLAIN_STUB_HEAD - len(nxc.PLAIN_STUB)) + head + bytes(16384 - nxc.PLAIN_STUB_HEAD - 55)
    assert out[12:16] == b"\xfe\xdf\x00\xc0" and out[:8] == b"NextV1.2"
    return {b: nb[b] for b in banks}


def without_bank(nex: bytes, bank: int) -> bytes:
    head = bytearray(nex[:512])
    if not head[18 + bank]:
        return nex
    at = 512 + 16384 * sum(1 for b in nxc.ORDER[:nxc.ORDER.index(bank)] if head[18 + b])
    head[18 + bank] = 0
    head[9] -= 1
    return bytes(head) + nex[512:at] + nex[at + 16384:]


def table_of(patch: bytes, game: bytes, stream: int = 0) -> bytes:
    _, bl, st, _ = T.unlocked(patch, game)
    for t, d in bl:
        if t == nxc.TAPE_TAG and d[0] == stream:
            return nxc.tape_table_of(st, nxc.parse_tap1(d))
    raise AssertionError("no such table")


def with_table(patch: bytes, game: bytes, table: bytes, head: bytes | None = None) -> bytes:
    """The patch with its first TAP1's table replaced, re-encrypted and re-checked, as someone who owns the game can do."""
    def edit(bl, st):
        for e in bl:
            if e[0] == nxc.TAPE_TAG:
                old = nxc.parse_tap1(e[1])
                e[1] = (head if head is not None else e[1][:nxc.TAPE_FIXED + len(old["targets"])]) + st.block(nxc.TAPE_TAG, old["stream"])(nxc.zx0(table))
                return
    return T.rekey(patch, game, edit)


def without_tail_place(patch: bytes, tap: bytes, banks: dict, sp: int) -> tuple[bytes, bytes]:
    """The patch with its start's SP set to sp and a byte put at 0x5B00 by a site, so that the plain .nex's tail has no
    place, as in New Zealand Story (SP 0xFFFC) and Rick Dangerous 2 (SP 0x0000), patches made before the plain .nex;
    and that start's .z80, which the clash fix off then writes. Its first table only: for the .tap."""
    parts = nxc.parse_tape_table(table_of(patch, tap), nxc.tape_blocks(tap, nxc.KIND_TAP))
    head = bytearray(parts["header"])
    head[8:10] = struct.pack("<H", sp)
    sites = sorted(parts["sites"] + [(5, 0x1B00, b"\x01")], key=lambda x: (nxc.ORDER.index(x[0]), x[1]))
    five = bytearray(banks[5])
    five[0x1B00] = 1
    start = {**banks, 5: bytes(five)}
    crc = zlib.crc32(nxc.start_snapshot(bytes(head), start))
    table = nxc.tape_table(bytes(head), crc, parts["copies"], sites, parts["maps"])
    return with_table(patch, tap, table), nxc.start_snapshot(bytes(head), start)


def with_extra_bank(patch: bytes, tap: bytes, bank: int = 20) -> bytes:
    """The patch with one more copy in its first table, a byte of the first block into bank, as a table that keeps a
    level in memory does. The extra banks are not in the CRC."""
    parts = nxc.parse_tape_table(table_of(patch, tap), nxc.tape_blocks(tap, nxc.KIND_TAP))
    copies = parts["copies"] + [(parts["copies"][0][0], 0, 1, bank, 0)]
    return with_table(patch, tap, nxc.tape_table(parts["header"], parts["crc"], copies, parts["sites"], parts["maps"]))


@needs
class DataBlocks(unittest.TestCase):
    def test_a_tap_and_a_tzx_give_the_same_blocks(self) -> None:
        blocks = G.data_blocks()
        for kind, tape in ((nxc.KIND_TAP, G.tap(blocks)), (nxc.KIND_TZX, G.tzx(blocks))):
            with self.subTest(kind=kind):
                found = nxc.tape_blocks(tape, kind)
                self.assertEqual([tape[a:a + n] for a, n in found], blocks)

    def test_the_limit_stops_the_walk(self) -> None:
        blocks = G.data_blocks()
        self.assertEqual(len(nxc.tape_blocks(G.tzx(blocks), nxc.KIND_TZX, 3)), 3)
        self.assertEqual(len(nxc.tape_blocks(G.tap(blocks) + b"\x05", nxc.KIND_TAP, 7)), 7)

    def test_damage_and_blocks_no_target_may_hold(self) -> None:
        blocks = G.data_blocks()
        tzx = G.tzx(blocks)
        bad = {"a .tap length past the end": (nxc.KIND_TAP, G.tap(blocks)[:-1]), "a .tap cut in a length": (nxc.KIND_TAP, G.tap(blocks) + b"\x01"),
               "another magic": (nxc.KIND_TZX, b"ZXTape?" + tzx[7:]), "major version 2": (nxc.KIND_TZX, tzx[:8] + b"\x02" + tzx[9:]),
               "a .tzx cut short": (nxc.KIND_TZX, tzx[:-3]), "a block head cut short": (nxc.KIND_TZX, tzx + b"\x11\x00"),
               "a skipped block cut short": (nxc.KIND_TZX, tzx + b"\x35" + bytes(10))}
        for bid in (0x16, 0x17, 0x34, 0x40, 0x00, 0x29, 0x5B, 0xFF):
            bad["ID 0x%02X" % bid] = (nxc.KIND_TZX, tzx + bytes((bid,)) + bytes(64))
        for name, (kind, tape) in bad.items():
            with self.subTest(name):
                with self.assertRaises(nxc.Wrong):
                    nxc.tape_blocks(tape, kind)

    def test_every_skipped_id_is_in_the_made_up_tzx(self) -> None:
        tzx = G.tzx(G.data_blocks())
        i, seen = 10, set()
        while i < len(tzx):
            bid = tzx[i]
            seen.add(bid)
            before = len(nxc.tape_blocks(tzx[:i], nxc.KIND_TZX))
            i += 1
            if bid in nxc.TZX_DATA:
                head, at, size = nxc.TZX_DATA[bid]
                i += head + int.from_bytes(tzx[i + at:i + at + size], "little")
            else:
                head, at, size, unit = nxc.TZX_SKIP[bid]
                i += head + (0 if at is None else int.from_bytes(tzx[i + at:i + at + size], "little") * unit)
            self.assertGreaterEqual(len(nxc.tape_blocks(tzx[:i], nxc.KIND_TZX)), before)
        self.assertEqual(seen, set(nxc.TZX_DATA) | set(nxc.TZX_SKIP))


@needs
class Rebuild(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.patch, cls.nex, cls.tap, cls.tzx, cls.z80, cls.banks = made()

    def test_both_releases_rebuild_the_build_and_share_a_table(self) -> None:
        self.assertEqual(nxc.apply(self.patch, game=self.tap), self.nex)
        self.assertEqual(nxc.apply(self.patch, game=self.tzx), self.nex)
        tables = [nxc.parse_tap1(d) for t, d in nxc.blocks(self.patch)[1] if t == nxc.TAPE_TAG]
        self.assertEqual([(e["stream"], e["targets"]) for e in tables], [(0, [0, 1])])
        self.assertEqual([t["kind"] for t in nxc.targets(self.patch)], [nxc.KIND_TAP, nxc.KIND_TZX])

    def test_options_say_tape_and_count_the_extra_bank(self) -> None:
        self.assertEqual(dict(nxc.blocks(self.patch)[1])[b"OPT1"], bytes((1, nxc.OPT_TAPE, 20)))

    def test_the_table_takes_the_start_from_the_tape(self) -> None:
        t = nxc.parse_tape_table(table_of(self.patch, self.tap), nxc.tape_blocks(self.tap, nxc.KIND_TAP))
        held = sum(len(d) for _, _, d in t["sites"])
        self.assertEqual(held, 256 + 100 + 32)                    # the screen line, the table, the variables
        self.assertEqual(sorted({c[3] for c in t["copies"]}), [0, 2, 3, 5, 7, 20])
        self.assertEqual(t["header"], nxc.start_header(self.z80))
        self.assertTrue(t["is128"])

    def test_the_clash_fix_off_is_the_start_whatever_the_release(self) -> None:
        extra = nxc.game_snapshot(nxc.check_key(self.patch, self.tap), self.tap).banks[20]   # as the table makes it
        want = nxc.plain_nex(nxc.start_header(self.z80), {**self.banks, 20: extra})   # a bank above 7: the plain .nex
        for tape in (self.tap, self.tzx):
            self.assertEqual(nxc.original_with_pokes(self.patch, tape, []), want)
        self.assertEqual(plain_banks(want, self.banks), self.banks)
        self.assertEqual(nxc.nex_banks(want)[20], extra)
        stub = nxc.nex_banks(want)[nxc.PLAIN_STUB_BANK]
        self.assertEqual(stub[nxc.PLAIN_STUB_HEAD:nxc.PLAIN_STUB_HEAD + 55], nxc.start_header(self.z80))   # the registers: the table's
        self.assertEqual(sorted(nxc.nex_banks(want)), [0, 1, 2, 3, 4, 5, 6, 7, nxc.PLAIN_STUB_BANK, 20])
        poked = nxc.original_with_pokes(self.patch, self.tzx, [1])
        self.assertEqual(nxc.nex_banks(poked)[2][0x2010], 0xAB)
        self.assertEqual(len(poked), len(want))

    def test_without_a_bank_above_7_the_fix_off_is_the_z80_as_before(self) -> None:
        patch, nex, tap, tzx, z80, banks = made(tape_banks=())
        head = nxc.start_header(z80)
        for chosen, poke in (([], None), ([1], (2, 0x2010, 0xAB))):
            want = bytearray(head)                               # the .z80 the format has always said: whole pages 3 to 10
            for b in range(8):
                page = bytearray(banks[b])
                if poke and poke[0] == b:
                    page[poke[1]] = poke[2]
                want += b"\xff\xff" + bytes((3 + b,)) + page
            for tape in (tap, tzx):
                self.assertEqual(nxc.original_with_pokes(patch, tape, chosen), bytes(want))
        self.assertEqual(nxc.original_with_pokes(patch, tap, []), nxc.start_snapshot(head, banks))

    def test_a_start_with_no_place_for_the_tail_needs_no_main_line(self) -> None:
        """A 128K start with SP at 0xFFF9 and 0x5B00 in use, and a bank above 7: refused, but for a patch with no main
        line, whose menu never offers the plain game; what it rebuilds is the build, as for any other."""
        blocks = G.data_blocks()
        start = {b: bytearray(d) for b, d in G.start_banks(blocks, True).items()}
        start[5][0x1B00:0x1B00 + nxc.PLAIN_TAIL_LEN] = bytes(range(1, nxc.PLAIN_TAIL_LEN + 1))
        start = {b: bytes(d) for b, d in start.items()}
        z80 = bytearray(G.start_z80(start))
        z80[8:10] = struct.pack("<H", 0xFFF9)
        nex, _ = G.build(start, blocks, nxc.ORDER, 20)
        with tempfile.TemporaryDirectory(dir=TMP) as d:
            tmp = Path(d)
            (tmp / "game.tap").write_bytes(G.tap(blocks))
            (tmp / "start.z80").write_bytes(z80)
            (tmp / "o.nex").write_bytes(nex)

            def make(**info):
                return nxc.make(str(tmp / "game.tap"), str(tmp / "o.nex"), dict(title="Tape Game", file="game.tap"), dict(build="t", publisher="T, 2026", **info),
                                start=str(tmp / "start.z80"), tape_banks=[20])[0]
            with self.assertRaisesRegex(nxc.Wrong, "no place for the plain .nex's start-up tail"):
                make()
            patch = make(main_line="none")
        self.assertFalse(nxc.has_main_line(patch))
        self.assertEqual(nxc.apply(patch, game=G.tap(blocks)), nex)

    def test_a_trainer_poke_in_an_extra_bank(self) -> None:
        patch, nex, tap, tzx, z80, banks = made(tzx_too=False, trainers=[nxc.trn1("Level", [(20, 0x3F05, 0x42), (2, 0x2011, 0x07)])])
        extra = nxc.game_snapshot(nxc.check_key(patch, tap), tap).banks[20]
        plain = nxc.nex_banks(nxc.original_with_pokes(patch, tap, []))
        out = nxc.nex_banks(nxc.original_with_pokes(patch, tap, ["Level"]))
        self.assertEqual(plain[20], extra)
        self.assertEqual((out[20][0x3F05], out[2][0x2011]), (0x42, 0x07))
        self.assertEqual(sum(a != b for k in plain for a, b in zip(plain[k], out[k])), 2)
        self.assertEqual(nxc.apply(patch, game=tap, chosen=["Level"])[512 + 16384 + 0x2011], 0x07)   # and with the fix on

    def test_the_memory_check(self) -> None:
        patch, nex, tap, tzx, z80, banks = made(tzx_too=False, tape_banks=(60,))
        self.assertEqual(dict(nxc.blocks(patch)[1])[b"OPT1"][2], 60)
        out = nxc.original_with_pokes(patch, tap, [], ram_top=nxc.NEXT_2MB)
        self.assertEqual(sorted(nxc.nex_banks(out)), [0, 1, 2, 3, 4, 5, 6, 7, nxc.PLAIN_STUB_BANK, 60])
        self.assertEqual(out[8], 1)                                               # a bank above a 1MB Next's
        self.assertEqual(nxc.original_with_pokes(patch, tap, []), out)
        with self.assertRaises(nxc.Wrong) as e:
            nxc.original_with_pokes(patch, tap, [], ram_top=nxc.NEXT_1MB)
        self.assertIn("2MB", str(e.exception))
        def less(bl, st):                                                         # OPT1 saying less than the table makes
            for b in bl:
                if b[0] == b"OPT1":
                    b[1] = b[1][:2] + b"\x0f"
        with self.assertRaises(nxc.Wrong) as e:
            nxc.original_with_pokes(T.rekey(patch, tap, less), tap, [])
        self.assertIn("less memory", str(e.exception))

    def test_the_stub_is_the_firmware_s(self) -> None:
        self.assertEqual(nxc.PLAIN_STUB, (ROOT / "firmware" / "plain_stub.bin").read_bytes())
        if shutil.which("sjasmplus") is None:
            self.skipTest("sjasmplus is not installed")
        with tempfile.TemporaryDirectory(dir=TMP) as d:
            r = subprocess.run(["sjasmplus", "--nologo", str(ROOT / "firmware" / "plain_stub.asm")], cwd=d, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertEqual((Path(d) / "plain_stub.bin").read_bytes(), nxc.PLAIN_STUB)
            self.assertIn("tail: %d" % nxc.PLAIN_TAIL_LEN, r.stdout + r.stderr)

    def test_the_stub_turns_divmmc_automap_off(self) -> None:
        # NextZXOS leaves NextReg $0A at 0x11, its bit 4 DivMMC's automap from core 3.01.10: left on, each interrupt
        # pages DivMMC over the ROM under the game, and a game reading its keys through the ROM sees none (Bubble
        # Bobble, fix off). The stub turns it off, as the toolkit's start-up code does for a fix-on build, and $06 bit
        # 4, its place before; the other bits of each stay as they were. Run on the Z80 model, NEXTREG done here.
        try:
            import nex_harness as N
        except ImportError:
            self.skipTest("the z80 package is not installed")

        class Next(N.NexMachine):
            def input(self, port):
                return self.nextregs.get(self.selected, 0) if port == 0x253B else super().input(port)

            def output(self, port, value):
                if port & 0xFF != 0xFE:                                     # the border: the tail sets it
                    super().output(port, value)

        nex = nxc.original_with_pokes(self.patch, self.tap, [])
        start = struct.unpack_from("<H", nxc.start_header(self.z80), 32)[0]
        m = Next(nex)
        m.nextregs.update({0x0A: 0x11, 0x06: 0x1A, 0x05: 0x04, 0x08: 0x10})
        z = m.m
        for _ in range(100_000):
            if z.pc == start:
                break
            op = bytes(z.memory[z.pc:z.pc + 4])
            if op[:2] == b"\xED\x91":                                       # NEXTREG n,n
                m.nextreg(op[2], op[3]); z.pc = (z.pc + 4) & 0xFFFF
            elif op[:2] == b"\xED\x92":                                     # NEXTREG n,A
                m.nextreg(op[2], z.a); z.pc = (z.pc + 3) & 0xFFFF
            else:
                z.ticks_to_stop = 1
                z.run()
        self.assertEqual(z.pc, start)
        self.assertEqual(m.nextregs[0x0A], 0x01)
        self.assertEqual(m.nextregs[0x06], 0x0A)

    def test_the_tail_s_place(self) -> None:
        head = bytearray(nxc.start_header(self.z80))
        five = bytearray(16384)
        self.assertEqual(nxc.plain_tail_at(head, five), 0x5B00)
        five[0x1B00 + nxc.PLAIN_TAIL_LEN - 1] = 1                                  # taken: below the start's SP
        head[8:10] = struct.pack("<H", 0xBF00)
        self.assertEqual(nxc.plain_tail_at(head, five), 0xBF00 - nxc.PLAIN_TAIL_LEN - nxc.PLAIN_TAIL_GAP)
        five[0x1B00 + nxc.PLAIN_TAIL_LEN] = 1; five[0x1B00 + nxc.PLAIN_TAIL_LEN - 1] = 0
        self.assertEqual(nxc.plain_tail_at(head, five), 0x5B00)                   # only its own bytes count
        five[0x1B00] = 1
        for sp in (0xFFF6, 0x5B10, 0x0000):                                       # past 0xBFFF, or below 0x5B00
            head[8:10] = struct.pack("<H", sp)
            with self.assertRaises(nxc.Wrong):
                nxc.plain_tail_at(head, five)

    def test_no_place_for_the_tail_keeps_the_z80(self) -> None:
        """With the 88 bytes at 0x5B00 taken and the start's SP above 0xC010 or below 0x5B68, the plain .nex's tail has no
        place: the clash fix off keeps the .z80, the machine's banks only, byte for byte what it was before the plain .nex
        (New Zealand Story and Rick Dangerous 2). make refuses such a start."""
        for sp in (0xFFFC, 0x0000, 0xC011, 0x5B67):
            with self.subTest(sp=hex(sp)):
                patch, z80 = without_tail_place(self.patch, self.tap, self.banks, sp)
                self.assertEqual(nxc.original_with_pokes(patch, self.tap, []), z80)
                poked = nxc.original_with_pokes(patch, self.tap, [1])
                self.assertEqual(poked[:55], z80[:55])
                self.assertEqual(nxc.snapshot_of(poked, nxc.KIND_Z80).banks[2][0x2010], 0xAB)
        for sp in (0xC010, 0x5B68):                                                    # the edges that still have a place
            with self.subTest(sp=hex(sp)):
                patch, z80 = without_tail_place(self.patch, self.tap, self.banks, sp)
                self.assertEqual(nxc.original_with_pokes(patch, self.tap, [])[:8], b"NextV1.2")

    def test_a_48k_start_with_a_bank_above_7_keeps_the_z80(self) -> None:
        """A 48K start whose table makes a bank above 7, as Inferno's and Super Tank Simulator's do: the .z80, the machine's
        banks only, as before the plain .nex. Started from NextZXOS, the plain .nex of a 48K start reset both games in
        OverSpec, where their .z80 reaches the game."""
        patch, nex, tap, tzx, z80, banks = made(is128=False, tzx_too=False)
        above = with_extra_bank(patch, tap)
        want = nxc.start_snapshot(nxc.start_header(z80), banks)
        self.assertEqual(nxc.original_with_pokes(above, tap, []), want)
        self.assertEqual(nxc.original_with_pokes(above, tap, []), nxc.original_with_pokes(patch, tap, []))

    def test_a_trainer_on_the_build(self) -> None:
        out = nxc.apply(self.patch, game=self.tap, chosen=[1])
        self.assertEqual(out[512 + 16384 + 0x2010], 0xAB)
        self.assertEqual(sum(a != b for a, b in zip(out, self.nex)), 1)

    def test_a_48k_game_and_no_extra_banks(self) -> None:
        patch, nex, tap, tzx, z80, banks = made(is128=False)
        self.assertEqual(nxc.apply(patch, game=tzx), nex)
        self.assertEqual(dict(nxc.blocks(patch)[1])[b"OPT1"][:2], bytes((1, nxc.OPT_TAPE)))
        self.assertEqual(nxc.snapshot_of(nxc.original_with_pokes(patch, tap, []), nxc.KIND_Z80).banks, banks)

    def test_a_tape_and_a_snapshot_of_its_start_in_one_patch(self) -> None:
        patch, nex, tap, tzx, z80, banks = made(tzx_too=False, tape_banks=())
        both = nxc.add_target(patch, tap, z80, nxc.KIND_Z80, dict(file="start.z80"))
        self.assertEqual(nxc.apply(both, game=z80), nex)
        self.assertEqual(dict(nxc.blocks(both)[1])[b"OPT1"][:2], b"\x01\x00")    # a snapshot target: no tape flag
        with self.assertRaises(nxc.Wrong):                                      # with an extra bank it cannot
            nxc.add_target(self.patch, self.tap, self.z80, nxc.KIND_Z80, dict(file="start.z80"))

    def test_a_lone_sna_does_not_shut_the_loader_out(self) -> None:
        """A .sna as the only snapshot makes a patch level 3, which the loader on the Next refuses with its tapes too."""
        from test_nxc_format import sna
        patch, nex, tap, tzx, z80, banks = made(is128=False, tape_banks=())
        snap = sna(banks)
        with self.assertRaises(nxc.Wrong) as e:
            nxc.add_target(patch, tap, snap, nxc.KIND_SNA, dict(file="game.sna"))
        self.assertIn("--pc-only", str(e.exception))
        alone = nxc.add_target(patch, tap, snap, nxc.KIND_SNA, dict(file="game.sna"), pc_only=True)
        self.assertEqual(dict(nxc.blocks(alone)[1])[b"OPT1"][0], nxc.DOT_LEVEL + 1)
        beside = nxc.add_target(patch, tap, z80, nxc.KIND_Z80, dict(file="start.z80"))      # a .z80 among them: it stays
        beside = nxc.add_target(beside, tap, snap, nxc.KIND_SNA, dict(file="game.sna"))
        self.assertLessEqual(dict(nxc.blocks(beside)[1])[b"OPT1"][0], nxc.DOT_LEVEL)
        for f in (alone, beside):
            self.assertEqual(nxc.apply(f, game=snap), nex)
        with tempfile.TemporaryDirectory(dir=TMP) as d:                                     # make looks once every file is in
            files = {n: Path(d) / n for n in ("game.tap", "start.z80", "o.nex", "game.sna")}
            for path, data in zip(files.values(), (tap, z80, nex, snap)):
                path.write_bytes(data)
            sna_, z80_ = ((str(files[n]), dict(file=n)) for n in ("game.sna", "start.z80"))

            def make(*more):
                return nxc.make(str(files["game.tap"]), str(files["o.nex"]), dict(file="game.tap"), dict(build="t", publisher="T, 2026"),
                                start=str(files["start.z80"]), more_dumps=more)[0]
            with self.assertRaises(nxc.Wrong) as e:
                make(sna_)
            self.assertIn("--pc-only", str(e.exception))
            for more in ((sna_, z80_), (z80_, sna_)):
                self.assertLessEqual(dict(nxc.blocks(make(*more))[1])[b"OPT1"][0], nxc.DOT_LEVEL)

    def test_a_release_laid_out_differently_gets_its_own_table(self) -> None:
        blocks = G.data_blocks()
        other = G.tzx(blocks, before=b"\x10" + struct.pack("<HH", 0, 5) + b"extra")
        three = nxc.add_target(self.patch, self.tap, other, nxc.KIND_TZX, dict(file="other.tzx"))
        tables = [nxc.parse_tap1(d) for t, d in nxc.blocks(three)[1] if t == nxc.TAPE_TAG]
        self.assertEqual([(e["stream"], e["targets"]) for e in tables], [(0, [0, 1]), (1, [2])])
        self.assertEqual(nxc.apply(three, game=other), self.nex)
        self.assertEqual(nxc.original_with_pokes(three, other, []), nxc.original_with_pokes(self.patch, self.tap, []))
        for t, d in nxc.blocks(three)[1]:                                    # the clear head and its own stream are all that changed
            if t == nxc.TAPE_TAG and d[0] == 0:
                self.assertEqual(d, dict(nxc.blocks(self.patch)[1])[nxc.TAPE_TAG])

    def test_two_kinds_of_one_length_are_refused(self) -> None:
        fake = bytes(len(self.tap))
        with self.assertRaises(nxc.Wrong) as e:
            nxc.add_target(self.patch, self.tap, fake, nxc.KIND_Z80, dict(file="same.z80"))
        self.assertIn("another kind with that length", str(e.exception))

    def test_a_release_without_the_extra_blocks_is_refused(self) -> None:
        blocks = G.data_blocks()
        short = G.tap(blocks[:6] + [G.rom_block(0x82, G.noise(b"another level", 2500))])
        with self.assertRaises(nxc.Wrong):
            nxc.add_target(self.patch, self.tap, short, nxc.KIND_TAP, dict(file="short.tap"))

    def test_a_trainer_from_a_pok_on_a_tape(self) -> None:
        pok = "NLives\nZ 8 41000 7 0\nNBank three\nZ 3 49408 9 0\nY\n"
        with tempfile.TemporaryDirectory(dir=TMP) as d:
            (Path(d) / "game.tzx").write_bytes(self.tzx)
            out = nxc.import_pok(self.patch, str(Path(d) / "game.tzx"), pok)
        self.assertEqual([t[2] for t in nxc.trainers(out)], [[(2, 41000 - 0x8000, 7)], [(3, 0x100, 9)]])
        self.assertEqual(nxc.apply(out, game=self.tap), self.nex)

    def test_nothing_of_the_tape_or_its_start_is_in_the_patch(self) -> None:
        for source in [self.tap, self.tzx] + list(self.banks.values()):
            for i in range(0, len(source) - 16, 8):
                piece = source[i:i + 16]
                if len(set(piece)) > 2:
                    self.assertNotIn(piece, self.patch)


@needs
class TableRules(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.patch, cls.nex, cls.tap, cls.tzx, cls.z80, cls.banks = made()
        cls.table = table_of(cls.patch, cls.tap)
        cls.blocks = nxc.tape_blocks(cls.tap, nxc.KIND_TAP)
        cls.parts = nxc.parse_tape_table(cls.table, cls.blocks)

    def remade(self, header=None, crc=None, copies=None, sites=None) -> bytes:
        p = self.parts
        return nxc.tape_table(p["header"] if header is None else header, p["crc"] if crc is None else crc,
                              p["copies"] if copies is None else copies, p["sites"] if sites is None else sites)

    def test_the_table_as_it_is_and_remade(self) -> None:
        self.assertEqual(self.remade(), self.table)
        self.assertEqual(nxc.apply(with_table(self.patch, self.tap, self.remade()), game=self.tap), self.nex)

    def test_every_rule(self) -> None:
        c, s, h = list(self.parts["copies"]), list(self.parts["sites"]), self.parts["header"]
        k, src, n, b, o = c[0]
        bad = {
            "past the last block": self.remade(copies=[(len(self.blocks), 0, 1, b, o)] + c[1:]),
            "past the block's end": self.remade(copies=[(k, self.blocks[k][1] - n + 1, n, b, o)] + c[1:]),
            "the 1025th block": self.remade(copies=[(1024, 0, 1, b, o)] + c[1:]),
            "a bank of 112": self.remade(copies=c + [(k, 0, 1, 112, 0)]),
            "a length of 0": self.remade(copies=[(k, src, 0, b, o)] + c[1:]),
            "past the bank's end": self.remade(copies=[(k, 0, 17, b, 16380)] + c[1:]),
            "copies out of order": self.remade(copies=c[1:2] + c[:1] + c[2:]),
            "copies overlapping": self.remade(copies=[c[0], (c[1][0], c[1][1], c[1][2], c[0][3], c[0][4] + c[0][2] - 1)] + c[2:]) if c[1][3] == c[0][3] else None,
            "sites out of order": self.remade(sites=s[::-1]),
            "a site of length 0": self.remade(sites=[(s[0][0], s[0][1], b"")] + s[1:]),
            "a site past its bank": self.remade(sites=s + [(1, 16383, b"ab")]),
            "the wrong CRC": self.remade(crc=self.parts["crc"] ^ 1),
            "a header saying version 3": self.remade(header=h[:30] + b"\x36\x00" + h[32:]),
            "a header with a PC in it": self.remade(header=h[:6] + b"\x01\x00" + h[8:]),
            "hardware mode 4": self.remade(header=h[:34] + b"\x04" + h[35:]),
            "a byte left over": self.remade() + b"\0",
            "cut short": self.remade()[:-1],
        }
        for name, table in bad.items():
            if table is None:
                continue
            with self.subTest(name):
                with self.assertRaises(nxc.Wrong):
                    nxc.apply(with_table(self.patch, self.tap, table), game=self.tap)
                with self.assertRaises(nxc.Wrong):
                    nxc.original_with_pokes(with_table(self.patch, self.tap, table), self.tap, [])

    def test_an_extra_bank_the_nex_does_not_list(self) -> None:
        k = self.parts["copies"][0][0]
        patch = with_table(self.patch, self.tap, self.remade(copies=sorted(self.parts["copies"] + [(k, 0, 1, 15, 0)], key=lambda c: (nxc.ORDER.index(c[3]), c[4]))))
        with self.assertRaises(nxc.Wrong):
            nxc.apply(patch, game=self.tap)
        old, new = nxc.nex_banks(nxc.original_with_pokes(self.patch, self.tap, [])), nxc.nex_banks(nxc.original_with_pokes(patch, self.tap, []))
        self.assertEqual({b: new[b] for b in old}, old)                     # the plain .nex has every bank the table makes
        self.assertEqual(sorted(set(new) - set(old)), [15])
        above = with_table(self.patch, self.tap, self.remade(copies=self.parts["copies"] + [(k, 0, 1, 30, 0)]))
        with self.assertRaises(nxc.Wrong) as e:                             # above OPT1's highest bank: the memory check
            nxc.original_with_pokes(above, self.tap, [])
        self.assertIn("less memory", str(e.exception))

    def test_a_copy_and_a_site_may_overlap_and_the_site_wins(self) -> None:
        k, src, n, b, o = self.parts["copies"][0]
        sites = sorted(self.parts["sites"] + [(b, o, b"\x99")], key=lambda x: (nxc.ORDER.index(x[0]), x[1]))
        banks = dict(self.banks)
        changed = bytearray(banks[b]); changed[o] = 0x99; banks[b] = bytes(changed)
        crc = zlib.crc32(nxc.start_snapshot(self.parts["header"], banks))
        out = nxc.original_with_pokes(with_table(self.patch, self.tap, self.remade(crc=crc, sites=sites)), self.tap, [])
        self.assertEqual(nxc.nex_banks(out)[b][o], 0x99)

    def test_a_reader_walks_only_as_far_as_the_table_needs(self) -> None:
        after = self.tzx + b"\x16" + bytes(40)                  # a block no target may hold, after the last one named
        last = max(c[0] for c in self.parts["copies"])
        self.assertEqual(nxc.TapeSnapshot(after, nxc.KIND_TZX, self.table).banks, nxc.TapeSnapshot(self.tzx, nxc.KIND_TZX, self.table).banks)
        cut = G.tap(G.data_blocks()[:last])                      # and one that ends before it
        with self.assertRaises(nxc.Wrong):
            nxc.TapeSnapshot(cut, nxc.KIND_TAP, self.table)
        with self.assertRaises(nxc.Wrong):
            nxc.tape_blocks(after, nxc.KIND_TZX)                 # a writer walks it all

    def test_a_table_too_long_for_a_loader(self) -> None:
        sites = self.parts["sites"] + [(1, n * 8, b"x" * 8) for n in range(1800)]
        with self.assertRaises(nxc.Wrong):
            nxc.apply(with_table(self.patch, self.tap, self.remade(sites=sites)), game=self.tap)


@needs
class Structure(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.patch, cls.nex, cls.tap, cls.tzx, cls.z80, cls.banks = made()

    def edited(self, edit) -> bytes:
        return T.rekey(self.patch, self.tap, edit)

    def refused(self, patch: bytes, said: str) -> None:
        with self.assertRaises(nxc.Wrong) as e:
            nxc.apply(patch, game=self.tap)
        self.assertIn(said, str(e.exception))

    def test_the_clear_head(self) -> None:
        def heads(*new):
            def edit(bl, st):
                for e in bl:
                    if e[0] == nxc.TAPE_TAG:
                        e[1] = new[0] + nxc.parse_tap1(e[1])["data"]
            return edit
        for name, head in (("a target missing", b"\0\x01\0"), ("a target twice", b"\0\x03\0\x01\x01"), ("a target that is not there", b"\0\x03\0\x01\x02"),
                           ("no targets", b"\0\0"), ("too many", b"\0\x21" + bytes(33))):
            with self.subTest(name):
                with self.assertRaises(nxc.Wrong):
                    nxc.apply(self.edited(heads(head)), game=self.tap)

    def test_no_table_two_tables_and_a_repeated_stream(self) -> None:
        def drop(bl, st):
            bl[:] = [e for e in bl if e[0] != nxc.TAPE_TAG]
        self.refused(self.edited(drop), "tape block")
        def split(bl, st):
            for n, e in enumerate(bl):
                if e[0] == nxc.TAPE_TAG:
                    data = nxc.parse_tap1(e[1])["data"]
                    bl[n:n + 1] = [[e[0], b"\0\x01\0" + data], [e[0], b"\0\x01\x01" + data]]
                    return
        self.refused(self.edited(split), "repeats a stream")

    def test_a_table_for_a_snapshot_target(self) -> None:
        patch, nex, tap, tzx, z80, banks = made(tzx_too=False, tape_banks=())
        both = nxc.add_target(patch, tap, z80, nxc.KIND_Z80, dict(file="start.z80"))
        def name_it(bl, st):
            for e in bl:
                if e[0] == nxc.TAPE_TAG:
                    e[1] = b"\0\x02\0\x01" + nxc.parse_tap1(e[1])["data"]
        with self.assertRaises(nxc.Wrong):
            nxc.apply(T.rekey(both, tap, name_it), game=z80)

    def test_the_tape_flag(self) -> None:
        def opt(value):
            def edit(bl, st):
                for e in bl:
                    if e[0] == b"OPT1":
                        e[1] = value
            return edit
        self.refused(self.edited(opt(b"\x01\x00\x14")), "only tape targets")
        self.refused(self.edited(opt(b"\x01\x21\x14")), "newer loader")
        self.refused(self.edited(opt(b"\x01\x05\x14")), "option rules")
        self.assertEqual(nxc.apply(self.edited(opt(b"\x01\x01\x14")), game=self.tap), self.nex)

    def test_a_reader_without_tapes_says_it_needs_a_newer_one(self) -> None:
        old = nxc.LOADER_FLAGS
        try:
            nxc.LOADER_FLAGS = 0
            self.refused(self.patch, "newer loader")
        finally:
            nxc.LOADER_FLAGS = old

    def test_the_keyed_check_covers_the_clear_head(self) -> None:
        at = self.patch.index(b"TAP1") + 8
        for offset in (0, 1, 2, 3):
            broken = bytearray(self.patch)
            broken[at + offset] ^= 1
            with self.subTest(offset=offset):
                with self.assertRaises(nxc.Wrong):
                    nxc.apply(bytes(broken), game=self.tap)

    def test_a_flipped_byte_in_the_table_never_reaches_the_decoder(self) -> None:
        at = self.patch.index(b"TAP1") + 8 + 4
        broken = bytearray(self.patch)
        broken[at + 10] ^= 0x40
        with self.assertRaises(nxc.Wrong) as e:
            nxc.apply(bytes(broken), game=self.tap)
        self.assertIn("damaged", str(e.exception))

    def test_the_wrong_tape_unlocks_nothing(self) -> None:
        wrong = bytearray(self.tap)
        wrong[-1] ^= 1
        with self.assertRaises(nxc.Wrong):
            nxc.apply(self.patch, game=bytes(wrong))
        with self.assertRaises(nxc.Wrong):
            nxc.original_with_pokes(self.patch, bytes(wrong), [])


@needs
class Writer(unittest.TestCase):
    def run_tool(self, *args) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, "-W", "ignore", str(ROOT / "tools/nxc.py"), *args], capture_output=True, text=True)

    def test_the_command_line(self) -> None:
        blocks = G.data_blocks()
        banks = G.start_banks(blocks)
        nex, _ = G.build(banks, blocks, nxc.ORDER)
        with tempfile.TemporaryDirectory(dir=TMP) as d:
            tmp = Path(d)
            for name, data in (("g.tap", G.tap(blocks)), ("g.tzx", G.tzx(blocks)), ("s.z80", G.start_z80(banks)), ("o.nex", nex)):
                (tmp / name).write_bytes(data)
            r = self.run_tool("make", str(tmp / "o.nex"), str(tmp / "g.tap"), "-o", str(tmp / "out.nxc"))
            self.assertIn("needs --start", r.stderr)
            r = self.run_tool("make", str(tmp / "o.nex"), str(tmp / "g.tap"), "--start", str(tmp / "s.z80"), "-o", str(tmp / "out.nxc"))
            self.assertIn("rebuilds it exactly", r.stdout + r.stderr)          # bank 20 then goes whole in BNK1
            r = self.run_tool("make", str(tmp / "o.nex"), str(tmp / "g.tap"), "--start", str(tmp / "s.z80"), "--tape-bank", "20", "-o", str(tmp / "out.nxc"), "--title", "T")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("388 bytes in", r.stdout)
            r = self.run_tool("add-target", str(tmp / "out.nxc"), str(tmp / "g.tap"), str(tmp / "g.tzx"), "-o", str(tmp / "two.nxc"))
            self.assertEqual(r.returncode, 0, r.stderr)
            r = self.run_tool(str(tmp / "two.nxc"), str(tmp / "g.tzx"), "--bare", "-o", str(tmp / "x.nex"))
            self.assertEqual((tmp / "x.nex").read_bytes(), nex)
            r = self.run_tool(str(tmp / "two.nxc"), str(tmp / "g.tzx"), "--original", "-o", str(tmp / "x.nex"))
            self.assertEqual(plain_banks((tmp / "x.nex").read_bytes(), banks), banks)       # with an extra bank: the plain .nex
            r = self.run_tool("make", str(tmp / "o.nex"), str(tmp / "s.z80"), "--start", str(tmp / "s.z80"), "-o", str(tmp / "y.nxc"))
            self.assertIn("for a tape target", r.stderr)
            r = self.run_tool("make", str(tmp / "o.nex"), str(tmp / "g.tap"), "--start", str(tmp / "s.z80"), "--tape-bank", "21", "-o", str(tmp / "y.nxc"))
            self.assertIn("not a bank the .nex lists", r.stderr)
            r = self.run_tool("make", str(tmp / "o.nex"), str(tmp / "g.tap"), "--start", str(tmp / "s.z80"), "--residual-max", "100", "-o", str(tmp / "y.nxc"))
            self.assertIn("not on the tape", r.stderr)
            self.assertFalse((tmp / "y.nxc").exists())

    def test_a_start_the_tape_does_not_hold_is_refused(self) -> None:
        blocks = G.data_blocks()
        banks = dict(G.start_banks(blocks))
        banks[4] = G.noise(b"unpacked at load", 16384)
        with self.assertRaises(nxc.Wrong) as e:
            made(banks=banks)
        self.assertIn("not on the tape", str(e.exception))
        self.assertEqual(nxc.apply(made(banks=banks, residual_max=20000)[0], game=G.tap(blocks)), made(banks=banks, residual_max=20000)[1])

    def test_a_writer_takes_every_run_of_16_from_the_tape(self) -> None:
        blocks = G.data_blocks()
        tap = G.tap(blocks)
        table, summary = nxc.make_tape_table(tap, nxc.KIND_TAP, G.start_z80(G.start_banks(blocks)))
        t = nxc.parse_tape_table(table, nxc.tape_blocks(tap, nxc.KIND_TAP))
        data = b"".join(blocks)
        for b, o, d in t["sites"]:
            for i in range(len(d) - 15):
                self.assertNotIn(d[i:i + 16], data)


X, A, ROL = 1, 2, 3                                                        # nxc.MAP_XOR, MAP_ADD, MAP_ROTATE
STEPS = {2: ((X, 0x5A), (A, 0x11), (X, 0x92)), 3: ((ROL, 3), (X, 0x0F))}   # made-up loader constants, for blocks 2 and 3


def made_mapped(tzx_too: bool = True):
    """(patch, .nex, .tap, .tzx, start .z80, start banks) for the made-up game with its code and data blocks stored as a
    loader that decodes them byte by byte would: the start state has them decoded."""
    plain = G.data_blocks()
    start = G.start_banks(plain)
    nex, extra = G.build(start, plain, nxc.ORDER)
    blocks = G.encoded(plain, STEPS, nxc.map_byte)
    tap, tzx, z80 = G.tap(blocks), G.tzx(blocks), G.start_z80(start)
    with tempfile.TemporaryDirectory(dir=TMP) as d:
        tmp = Path(d)
        (tmp / "game.tap").write_bytes(tap)
        (tmp / "start.z80").write_bytes(z80)
        (tmp / "o.nex").write_bytes(nex)
        patch, _ = nxc.make(str(tmp / "game.tap"), str(tmp / "o.nex"), dict(title="Tape Game", file="game.tap"), dict(build="t", publisher="T, 2026"),
                            trainer_blocks=[nxc.trn1("Lives", [(2, 0x2010, 0xAB)])], start=str(tmp / "start.z80"), tape_banks=extra,
                            tape_maps=dict(STEPS))
    if tzx_too:
        patch = nxc.add_target(patch, tap, tzx, nxc.KIND_TZX, dict(file="game.tzx"), tape_maps=dict(STEPS))
    return patch, nex, tap, tzx, z80, start


@needs
class ByteMaps(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.patch, cls.nex, cls.tap, cls.tzx, cls.z80, cls.banks = made_mapped()
        cls.table = table_of(cls.patch, cls.tap)
        cls.blocks = nxc.tape_blocks(cls.tap, nxc.KIND_TAP)
        cls.parts = nxc.parse_tape_table(cls.table, cls.blocks)

    def remade(self, maps) -> bytes:
        p = self.parts
        return nxc.tape_table(p["header"], p["crc"], p["copies"], p["sites"], maps)

    def test_steps(self) -> None:
        self.assertEqual(nxc.map_bytes(STEPS[2], bytes((0x00, 0xFF))), bytes((((0x00 ^ 0x5A) + 0x11) & 255 ^ 0x92, ((0xFF ^ 0x5A) + 0x11) & 255 ^ 0x92)))
        self.assertEqual(nxc.map_byte(((ROL, 3),), 0x81), 0x0C)
        self.assertEqual(nxc.steps_text(STEPS[2]), "xor:5A,add:11,xor:92")
        self.assertEqual(nxc.parse_steps("XOR:5a, add:11 ,xor:92"), STEPS[2])
        self.assertEqual(nxc.parse_tape_map("1:7=rol:3"), (1 << nxc.FILE_SHIFT | 7, ((ROL, 3),)))
        for bad in ("", "xor", "xor:100", "rol:0", "rol:8", "sub:1", ",".join(["xor:1"] * 9)):
            with self.subTest(bad):
                with self.assertRaises(nxc.Wrong):
                    nxc.parse_steps(bad)

    def test_both_releases_rebuild_through_one_table_with_its_maps(self) -> None:
        self.assertEqual(nxc.apply(self.patch, game=self.tap), self.nex)
        self.assertEqual(nxc.apply(self.patch, game=self.tzx), self.nex)
        self.assertEqual(len([t for t, _ in nxc.blocks(self.patch)[1] if t == nxc.TAPE_TAG]), 1)
        self.assertEqual(plain_banks(nxc.original_with_pokes(self.patch, self.tzx, []), self.banks), self.banks)
        mapped = {self.parts["copies"][c][0] for c in self.parts["maps"]}
        self.assertEqual(mapped, {2, 3})
        self.assertEqual({self.parts["maps"][c] for c in self.parts["maps"]}, set(STEPS.values()))

    def test_the_flag_and_the_older_loader(self) -> None:
        self.assertEqual(dict(nxc.blocks(self.patch)[1])[b"OPT1"][1], nxc.OPT_TAPE | nxc.OPT_TAPE_MAPS)
        old = nxc.LOADER_FLAGS
        try:
            nxc.LOADER_FLAGS = old & ~nxc.OPT_TAPE_MAPS
            with self.assertRaises(nxc.Wrong) as e:
                nxc.apply(self.patch, game=self.tap)
            self.assertIn("newer loader", str(e.exception))
        finally:
            nxc.LOADER_FLAGS = old
        plain = made(tzx_too=False)[0]                          # a table without maps is as before: no flag, no list
        self.assertEqual(dict(nxc.blocks(plain)[1])[b"OPT1"][1], nxc.OPT_TAPE)

    def test_without_the_maps_the_tape_does_not_hold_the_start(self) -> None:
        plain = G.data_blocks()
        tap = G.tap(G.encoded(plain, STEPS, nxc.map_byte))
        z80 = G.start_z80(G.start_banks(plain))
        _, without = nxc.make_tape_table(tap, nxc.KIND_TAP, z80)
        _, with_maps = nxc.make_tape_table(tap, nxc.KIND_TAP, z80, maps=STEPS)
        _, as_plain = nxc.make_tape_table(G.tap(plain), nxc.KIND_TAP, z80)
        self.assertGreater(without["residual"], nxc.RESIDUAL_MAX)
        self.assertEqual(with_maps["residual"], as_plain["residual"])
        self.assertGreater(with_maps["mapped"], 8000)
        with self.assertRaises(nxc.Wrong):
            nxc.make_tape_table(tap, nxc.KIND_TAP, z80, maps={40: STEPS[2]})

    def test_a_writer_finds_the_maps(self) -> None:
        found = nxc.find_tape_maps(self.tap, nxc.KIND_TAP, self.z80)
        self.assertEqual(set(found), {2, 3})
        for k, steps in found.items():
            data = self.tap[self.blocks[k][0]:self.blocks[k][0] + self.blocks[k][1]]
            self.assertEqual(nxc.map_bytes(steps, data), nxc.map_bytes(STEPS[k], data))
        self.assertEqual(nxc.find_tape_maps(G.tap(G.data_blocks()), nxc.KIND_TAP, self.z80), {})

    def test_a_block_whose_loader_changes_its_map_inside(self) -> None:
        first, second, turn = STEPS[2], ((X, 0x21), (ROL, 1)), 2500
        plain = G.data_blocks()
        whole = [G.encoded(plain, {2: m}, nxc.map_byte)[2] for m in (first, second)]
        blocks = list(plain)
        blocks[2] = whole[0][:turn] + whole[1][turn:]
        tap, z80 = G.tap(blocks), G.start_z80(G.start_banks(plain))
        found = nxc.find_tape_maps(tap, nxc.KIND_TAP, z80)
        self.assertEqual(set(found), {2})
        self.assertEqual([nxc.map_bytes(m, bytes(range(256))) for m in found[2]], [nxc.map_bytes(m, bytes(range(256))) for m in (first, second)])
        table, both = nxc.make_tape_table(tap, nxc.KIND_TAP, z80, maps=found)
        _, one = nxc.make_tape_table(tap, nxc.KIND_TAP, z80, maps={2: first})
        _, as_plain = nxc.make_tape_table(G.tap(plain), nxc.KIND_TAP, z80)
        self.assertGreater(one["residual"], both["residual"])
        self.assertLessEqual(both["residual"], as_plain["residual"])
        parts = nxc.parse_tape_table(table, nxc.tape_blocks(tap, nxc.KIND_TAP))
        self.assertEqual({parts["copies"][c][0] for c in parts["maps"]}, {2})
        self.assertEqual(set(parts["maps"].values()), set(found[2]))
        self.assertEqual(nxc.tape_maps_of(["2=" + nxc.steps_text(m) for m in found[2]]), found)      # as the command line takes them
        self.assertEqual(nxc.tape_maps_of(["2=xor:5A,add:11,xor:92", "3=rol:3"]), {2: first, 3: ((ROL, 3),)})
        with tempfile.TemporaryDirectory(dir=TMP) as d:
            tmp = Path(d)
            nex, _ = G.build(G.start_banks(plain), plain, nxc.ORDER)
            for name, data in (("g.tap", tap), ("s.z80", z80), ("o.nex", nex)):
                (tmp / name).write_bytes(data)
            r = Writer.run_tool(self, "tape-maps", str(tmp / "g.tap"), "--start", str(tmp / "s.z80"))
            maps = r.stdout.split()
            self.assertEqual(maps.count("--tape-map"), 2, r.stdout + r.stderr)
            r = Writer.run_tool(self, "make", str(tmp / "o.nex"), str(tmp / "g.tap"), "--start", str(tmp / "s.z80"), "--tape-bank", "20", *maps, "-o", str(tmp / "out.nxc"))
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(nxc.apply((tmp / "out.nxc").read_bytes(), game=tap), nex)

    def test_every_rule_of_the_map_list(self) -> None:
        maps = sorted(self.parts["maps"].items())
        c0, s0 = maps[0]
        last = len(self.parts["copies"])
        table = self.remade(maps)
        self.assertEqual(table, self.table)
        bad = {
            "an empty list": self.remade([]) + b"\0\0",
            "a copy that is not there": self.remade(maps + [(last, s0)]),
            "a copy twice": self.remade([maps[0], maps[0]] + maps[1:]),
            "copies out of order": self.remade(maps[::-1]),
            "no steps": self.remade([(c0, ())] + maps[1:]),
            "nine steps": self.remade([(c0, ((X, 1),) * 9)] + maps[1:]),
            "an op of 0": self.remade([(c0, ((0, 1),))] + maps[1:]),
            "an op of 4": self.remade([(c0, ((4, 1),))] + maps[1:]),
            "a rotation of 0": self.remade([(c0, ((ROL, 0),))] + maps[1:]),
            "a rotation of 8": self.remade([(c0, ((ROL, 8),))] + maps[1:]),
            "a byte left over": table + b"\0",
            "cut short": table[:-1],
            "a count alone": self.remade([]) + b"\x01",
        }
        for name, t in bad.items():
            with self.subTest(name):
                with self.assertRaises(nxc.Wrong):
                    nxc.parse_tape_table(t, self.blocks)
                with self.assertRaises(nxc.Wrong):
                    nxc.apply(with_table(self.patch, self.tap, t), game=self.tap)
        wrong = self.remade([(c0, ((X, 0x01),) + s0[1:])] + maps[1:])     # a map that is well formed but wrong: the CRC
        with self.assertRaises(nxc.Wrong) as e:
            nxc.apply(with_table(self.patch, self.tap, wrong), game=self.tap)
        self.assertIn("checksum", str(e.exception))

    def test_nothing_of_the_tape_or_its_start_is_in_the_patch(self) -> None:
        plain = b"".join(G.data_blocks())
        for data in (self.tap, plain, b"".join(self.banks.values())):
            for i in range(0, len(data) - 32, 97):
                run = data[i:i + 32]
                if len(set(run)) > 4:
                    self.assertNotIn(run, self.patch)

    def test_the_command_line(self) -> None:
        with tempfile.TemporaryDirectory(dir=TMP) as d:
            tmp = Path(d)
            plain = G.data_blocks()
            nex, _ = G.build(self.banks, plain, nxc.ORDER)
            for name, data in (("g.tap", self.tap), ("g.tzx", self.tzx), ("s.z80", self.z80), ("o.nex", nex)):
                (tmp / name).write_bytes(data)
            r = Writer.run_tool(self, "tape-maps", str(tmp / "g.tap"), "--start", str(tmp / "s.z80"))
            self.assertEqual(r.returncode, 0, r.stderr)
            args = [line.split()[1] for line in r.stdout.splitlines() if line.startswith("--tape-map")]
            self.assertEqual(len(args), 2)
            maps = sum((["--tape-map", a] for a in args), [])
            r = Writer.run_tool(self, "make", str(tmp / "o.nex"), str(tmp / "g.tap"), "--start", str(tmp / "s.z80"), "--tape-bank", "20", "-o", str(tmp / "out.nxc"))
            self.assertIn("not on the tape", r.stderr)
            r = Writer.run_tool(self, "make", str(tmp / "o.nex"), str(tmp / "g.tap"), "--start", str(tmp / "s.z80"), "--tape-bank", "20", *maps, "-o", str(tmp / "out.nxc"))
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("through byte maps", r.stdout)
            r = Writer.run_tool(self, "add-target", str(tmp / "out.nxc"), str(tmp / "g.tap"), str(tmp / "g.tzx"), *maps, "-o", str(tmp / "two.nxc"))
            self.assertEqual(r.returncode, 0, r.stderr)
            r = Writer.run_tool(self, str(tmp / "two.nxc"), str(tmp / "g.tzx"), "--bare", "-o", str(tmp / "x.nex"))
            self.assertEqual((tmp / "x.nex").read_bytes(), nex)
            r = Writer.run_tool(self, "make", str(tmp / "o.nex"), str(tmp / "s.z80"), "--tape-map", "2=xor:01", "-o", str(tmp / "y.nxc"))
            self.assertIn("for a tape target", r.stderr)


if __name__ == "__main__":
    unittest.main()
