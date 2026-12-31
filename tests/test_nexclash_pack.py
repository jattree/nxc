"""The packed .nex (spec, "A packed .nex", "PAK1"): what the .NEXCLASH dot command writes on ENTER, on the Z80 harness,
is what tools/nxc.py writes with --bare --packed, byte for byte; and that file, started as .nexload starts it
(tests/nex_harness.py), reaches the build's first instruction in exactly the state the bare .nex does: every bank its
header lists, the registers, the MMU. With PAK1 and without; with a set, a toggle and a trainer chosen; with a SET3
chosen, its chunks on the banks it adds by the stub, one such bank holding its own chunk's stream; the bare .nex when it
cannot be packed; a PAK1 or PKS1 whose values are not the patch's refused. On a game made here, and on Hysteria when
its game is to hand. Needs the zx0 compressor (NXC_ZX0_DIR)."""
from __future__ import annotations

import os
import random
import struct
import subprocess
import tempfile
import unittest
import zlib
from pathlib import Path

import nex_harness as N
import test_nexclash_dot as T

H = T.H
nxc = T.nxc
NEX = T.NEX
REGS = dict(af=0x1234, bc=0x5678, de=0x9ABC, hl=0xDEF0, ix=0x1111, iy=0x2222, alt_af=0x3333, alt_bc=0x4444,
            alt_de=0x5555, alt_hl=0x6666, i=0x3F)
HYS = "Hysteria (1987)(Software Projects)"
HYS_PATCH = T.ROOT / "patches" / HYS / (HYS + ".nxc")
HYS_GAME = Path(os.environ.get("NXC_HYSTERIA", "/home/jon/Dev_Projects/nexclash/test/Hysteria 1.1 test/%s.z80" % HYS))


BIG_ADDED = {40: "runs", 41: 9000, 42: 16384, 43: "zeros", 44: "runs", 45: 12000}


def made_up(seed=5, pc=0xC000, sp=0xDFFE, extra=range(8, 40), toggle_bank=12, info=None, big=False, **make):
    """(patch, game): a 128K game made here, with banks the patch adds: most runs of a few bytes (small streams), some
    noise (written whole), some all zeros, some 5,000 bytes of noise (streams that fill regions); a colour set on banks 9
    and 20 and the game's, a toggle on 12 (all zeros, so no stream of its own), a trainer on 30. With big, the colour set
    is Enhanced instead, a SET3 that also adds banks 40 to 45 (BIG_ADDED): runs (small chunks), 9,000 and 12,000 bytes of
    noise (chunks of 9K and 12K), 16,384 (a chunk over 16K) and zeros (no chunk)."""
    rng = random.Random(seed)
    banks = {b: T.random_bank(rng, b) for b in range(8)}
    game = T.snapshot_paged(banks, 54, 4)
    out = dict(banks)
    for b in extra:
        kind = b % 7
        if kind == 3:
            data = bytes(rng.randrange(256) for _ in range(16384))
        elif kind == 5:
            data = bytes(16384)
        elif kind == 6:
            data = bytes(rng.randrange(256) for _ in range(5000)).ljust(16384, b"\0")
        else:
            data = bytes((b * 3 + (i >> 9)) & 255 for i in range(16384))
        out[b] = data
    head = bytearray(512)
    head[0:8] = b"NextV1.2"
    head[9] = len(out)
    for b in out:
        head[18 + b] = 1
    struct.pack_into("<HH", head, 12, sp, pc)
    head[139] = 0
    nex = bytes(head) + b"".join(out[b] for b in nxc.ORDER if b in out)
    with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as d:
        tmp = Path(d)
        (tmp / "game.z80").write_bytes(game)
        (tmp / "out.nex").write_bytes(nex)
        painted = bytearray(nex)
        for b, at in ((9, 100), (20, 9000), (2, 300)):
            o = 512 + 16384 * [x for x in nxc.ORDER if head[18 + x]].index(b) + at
            painted[o:o + 40] = bytes(rng.randrange(256) for _ in range(40))
        (tmp / "red.nex").write_bytes(bytes(painted))
        colours = {"Red": str(tmp / "red.nex")}
        if big:
            more = bytearray(painted[:512])
            added = b""
            for b, what in sorted(BIG_ADDED.items()):
                more[18 + b] = 1
                if what == "zeros":
                    added += bytes(16384)
                elif what == "runs":
                    added += bytes((b * 5 + (i >> 8)) & 255 for i in range(16384))
                else:
                    added += bytes(rng.randrange(1, 256) for _ in range(what)).ljust(16384, b"\0")
            more[9] += len(BIG_ADDED)
            (tmp / "enhanced.nex").write_bytes(bytes(more) + painted[512:] + added)
            colours = {"Enhanced": str(tmp / "enhanced.nex")}
        toggled = bytearray(nex)
        o = 512 + 16384 * [x for x in nxc.ORDER if head[18 + x]].index(toggle_bank) + 77
        toggled[o:o + 8] = b"TOGGLED!"
        (tmp / "t.nex").write_bytes(bytes(toggled))
        patch, _ = nxc.make(str(tmp / "game.z80"), str(tmp / "out.nex"), dict(title="Made Up", file="game.z80", length=len(game)),
                            dict(build="test", publisher="Tester, 2026", **(info or {})), colours=colours,
                            toggles={"Smooth": (str(tmp / "t.nex"), False)},
                            trainer_blocks=[nxc.trn1("Lives", [(30, 0x0123, 0xAB)])], rules=[], **make)
    return patch, game


@T.needs_tools
@unittest.skipUnless(T.ZX0_TOOL.exists(), "the zx0 compressor is missing: set NXC_ZX0_DIR")
class Packed(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.binary, cls.symbols = H.assemble()
        cls.patch, cls.game = made_up()
        cls.pak = nxc.with_pak(cls.patch, cls.game)
        # Lines: 1 Lives, 2 the fix, 3 Enhanced colours (Red), 4 Smooth
        assert [l[1] for l in nxc.menu_lines(cls.patch)] == ["Lives", "Colour clash fix", "Enhanced colours", "Smooth"]

    def run_it(self, patch, keys=(), game=None, **options):
        options.setdefault("total_pages", 224)
        m = H.Machine(self.binary, self.symbols, {"patch.nxc": patch, "game.z80": game or self.game},
                      keys=list(keys) + ["enter"], **options)
        failed, message = m.run('"patch.nxc"')
        return m, failed, message

    def choices(self, keys):
        return dict(chosen=[1] if "1" in keys else None, colours="Red" if "3" in keys else None,
                    toggles=["Smooth"] if "4" in keys else ())

    def check(self, patch, keys=(), packed=True):
        m, failed, message = self.run_it(patch, keys)
        self.assertFalse(failed, message)
        self.assertEqual(m.clean(), [])
        got = bytes(m.written[NEX])
        bare = nxc.apply(patch, game=self.game, **self.choices(keys))
        want = nxc.apply_packed(patch, self.game, **self.choices(keys))
        self.assertEqual(want is not None, packed)
        self.assertEqual(got, want or bare)
        if want is not None:
            self.assertLess(len(got), len(bare))
            a, _ = N.start_state(bare, REGS)
            b, _ = N.start_state(got, REGS, bare_header=bare[:512])
            self.assertEqual(a, b)
        return m

    def test_the_stub_is_its_source(self) -> None:
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as d:
            out = Path(d) / "pakstub.bin"
            subprocess.run(["sjasmplus", "--nologo", f"--raw={out}", "pakstub.asm"], cwd=T.ROOT / "firmware", check=True, capture_output=True)
            self.assertEqual(out.read_bytes(), open(nxc.PAK_STUB, "rb").read())
            self.assertEqual(self.symbols["PAKSTUB_LEN"], len(out.read_bytes()))

    def test_packed_with_pak1_and_without(self) -> None:
        for name, patch in (("PAK1", self.pak), ("none", self.patch)):
            for keys in ("", "1", "3", "4", "34", "134"):
                with self.subTest(patch=name, keys=keys):
                    self.check(patch, keys)

    def test_pak_again_is_the_same(self) -> None:
        # `nxc.py pak` is run over every patch at a release, so a patch that has PAK1 must come out unchanged.
        self.assertNotEqual(self.pak, self.patch)
        self.assertEqual(nxc.with_pak(self.pak, self.game), self.pak)

    def test_pak1_decodes_nothing_it_leaves_out(self) -> None:
        with_pak = self.check(self.pak)
        without = self.check(self.patch)
        self.assertLess(with_pak.ticks, without.ticks)

    def test_layout_meets_every_case(self) -> None:
        # The made-up banks give regions holding several streams, streams in M0, banks written whole for their noise,
        # and banks of zeros left out with no stream.
        got = nxc.apply_packed(self.pak, self.game)
        head = got[:512]
        listed = [b for b in range(112) if head[18 + b]]
        m0 = head[139]
        self.assertEqual(m0, max(listed))
        stub = open(nxc.PAK_STUB, "rb").read()
        at = 512 + nxc.screen_size(head[10]) + 16384 * listed.index(m0)
        n = got[at + len(stub)]
        entries = [struct.unpack_from("<BBHH", got, at + len(stub) + 1 + 6 * i) for i in range(n)]
        pages = {p for _, p, o, _ in entries if o != 0xFFFF}
        self.assertIn(2 * m0 + 1, pages)                     # M0's second page
        self.assertTrue(any(p != 2 * m0 + 1 for p in pages))  # and regions
        self.assertTrue(any(o == 0xFFFF for _, _, o, _ in entries))
        self.assertTrue(all(c == 0xFFFF for _, _, _, c in entries))   # no chunks with nothing chosen
        self.assertTrue(any(b % 7 == 3 and head[18 + b] for b in range(8, 40)))   # noise written whole

    def listing(self, got):
        """{bank: (page, offset, chunk's offset)} of a packed .nex's list, and the stub's three pages for a chunk."""
        head = got[:512]
        m0 = head[139]
        listed = [b for b in range(112) if head[18 + b]]
        stub = open(nxc.PAK_STUB, "rb").read()
        at = 512 + nxc.screen_size(head[10]) + 16384 * listed.index(m0)
        n = got[at + len(stub)]
        entries = {e[0]: e[1:] for e in (struct.unpack_from("<BBHH", got, at + len(stub) + 1 + 6 * i) for i in range(n))}
        return entries, tuple(got[at + len(stub) - 3:at + len(stub)])

    def test_the_stub_applies_chunks(self) -> None:
        # Red's chunks on 9 and 20 and Smooth's on 12, a bank of zeros with no stream of its own, follow their banks'
        # streams; the stub decodes each into two banks the build does not list (8 and 40 are listed, M0 is 40: so 41
        # and 42), and its start is the bare .nex's (check).
        for keys in ("3", "4", "34"):
            with self.subTest(keys=keys):
                self.check(self.pak, keys)
                got = nxc.apply_packed(self.pak, self.game, **self.choices(keys))
                entries, pages = self.listing(got)
                banks = ([9, 20] if "3" in keys else []) + ([12] if "4" in keys else [])
                for b in banks:
                    self.assertNotEqual(entries[b][2], 0xFFFF)
                self.assertEqual(entries[12][1] == 0xFFFF, True)          # zeros: no stream, only the chunk if any
                self.assertEqual(pages, (82, 83, 84))
                self.assertFalse(any(got[18 + b] for b in (41, 42)))

    def test_chunks_the_stub_does_not_apply(self) -> None:
        # Written whole as before: with no PKS1; with two chunks on one bank (Smooth on 9 too); with the trainer's bank;
        # with no bank to spare for a chunk (a Next whose highest bank is 40, M0); with one, 41, and the shadow in M0's
        # second page (a stack at 0xFFFE), which the stub would otherwise decode a chunk over.
        no_pks = nxc.seal(self.pak[:nxc.CHECK_AT], [[t, d] for t, d in nxc.blocks(self.pak)[1] if t != nxc.PKS_TAG],
                          nxc.check_key(self.pak, self.game)[0])
        two, game2 = made_up(toggle_bank=9)
        two = nxc.with_pak(two, game2)
        high, game3 = made_up(sp=0xFFFE)
        high = nxc.with_pak(high, game3)
        for name, patch, game, keys, options, whole in (("no PKS1", no_pks, self.game, "3", {}, [9, 20]),
                                                         ("two on 9", two, game2, "34", {}, [9]),
                                                         ("no banks", self.pak, self.game, "3", {"total_pages": 82}, [9, 20]),
                                                         ("shadow high", high, game3, "34", {"total_pages": 84}, [9, 12, 20])):
            with self.subTest(name):
                m, failed, message = self.run_it(patch, keys, game=game, **options)
                self.assertFalse(failed, message)
                top = options["total_pages"] // 2 - 1 if "total_pages" in options else None
                want = nxc.apply_packed(patch, game, ram_top=top, **self.choices(keys))
                self.assertEqual(bytes(m.written[NEX]), want)
                entries, _ = self.listing(want)
                for b in whole:
                    self.assertNotIn(b, entries)
                    self.assertTrue(want[18 + b])
        m, failed, message = self.run_it(self.pak, "13")                       # the trainer on 30: 30 whole, 9 and 20 not
        self.assertFalse(failed, message)
        entries, _ = self.listing(bytes(m.written[NEX]))
        self.assertNotIn(30, entries)
        self.assertNotEqual(entries[9][2], 0xFFFF)

    def test_a_forged_pks1_is_refused(self) -> None:
        # PKS1 under the patch's own key: a chunk's stream CRC wrong, then its term.
        st, bl = nxc.check_key(self.pak, self.game)[:2]
        for what in ("stream", "term"):
            with self.subTest(what=what):
                out = []
                for tg, d in bl:
                    x = nxc.parse_pak(st.block(nxc.PKS_TAG, d[0])(d[1:])) if tg == nxc.PKS_TAG else {}
                    if 9 in x:                                                   # Red's
                        t, c = x[9]
                        x[9] = (t, c ^ 1) if what == "stream" else (t ^ 1, c)
                        d = d[:1] + st.block(nxc.PKS_TAG, d[0])(nxc.pak_bytes(x))
                    out.append([tg, d])
                forged = nxc.seal(self.pak[:nxc.CHECK_AT], out, st)
                m, failed, message = self.run_it(forged, "3")
                self.assertTrue(failed)
                self.assertIn(message, ("Patch damaged: get it again", "Rebuild failed: patch damaged"))
                self.assertNotIn(NEX, m.written)
                self.assertEqual(m.clean(), [])

    def test_not_packed(self) -> None:
        # SPACE, a 1MB Next for a build that uses bank 47, no page to spare, a start outside the entry bank: the bare .nex.
        m, failed, message = self.run_it(self.pak, ["space"])
        self.assertFalse(failed, message)
        patch, game = made_up(extra=range(8, 48))             # bank 47 its own: M0 would be 48
        m, failed, message = self.run_it(patch, game=game, total_pages=96)
        self.assertFalse(failed, message)
        self.assertEqual(bytes(m.written[NEX]), nxc.apply(patch, game=game))
        m, failed, message = self.run_it(self.pak, free_pages=7)       # the menu's, then six: none to spare
        self.assertFalse(failed, message)
        self.assertEqual(bytes(m.written[NEX]), nxc.apply(self.pak, game=self.game))
        patch, game = made_up(pc=0x8000)                                 # its start outside its entry bank
        m, failed, message = self.run_it(patch, game=game)
        self.assertEqual(bytes(m.written[NEX]), nxc.apply(patch, game=game))

    def m0_second_page(self, got):
        head = got[:512]
        listed = [b for b in range(112) if head[18 + b]]
        at = 512 + nxc.screen_size(head[10]) + 16384 * listed.index(head[139]) + 8192
        return got[at:at + 8192]

    def test_one_bank_and_m0s_second_page(self) -> None:
        # A Next whose highest bank is 41, M0 being 40: one bank to spare, 41, for a chunk's pages, so (since 26.12.05) its
        # two pages and M0's second (82, 83 and 81) are the stub's three, the shadow being in M0's first page; no stream
        # is put in M0's second page, and the chunks are the stub's to apply, as with two banks.
        for keys in ("3", "4", "34", "134"):
            with self.subTest(keys=keys):
                m, failed, message = self.run_it(self.pak, keys, total_pages=84)
                self.assertFalse(failed, message)
                self.assertEqual(m.clean(), [])
                bare = nxc.apply(self.pak, game=self.game, **self.choices(keys))
                want = nxc.apply_packed(self.pak, self.game, ram_top=41, **self.choices(keys))
                self.assertEqual(bytes(m.written[NEX]), want)
                entries, pages = self.listing(want)
                self.assertEqual(pages, (82, 83, 81))
                self.assertEqual(want[139], 40)
                for b in ([9, 20] if "3" in keys else []) + ([12] if "4" in keys else []):
                    self.assertNotEqual(entries[b][2], 0xFFFF)
                self.assertFalse(any(p == 81 and o != 0xFFFF for p, o, _ in entries.values()))
                self.assertEqual(self.m0_second_page(want), bytes(8192))
                self.assertFalse(want[18 + 41])
                a, _ = N.start_state(bare, REGS)
                b, _ = N.start_state(want, REGS, bare_header=bare[:512])
                self.assertEqual(a, b)
        # With nothing chosen, no chunk: M0's second page holds streams as before.
        got = nxc.apply_packed(self.pak, self.game, ram_top=41)
        self.assertEqual(self.listing(got)[1], (0, 0, 0))
        self.assertNotEqual(self.m0_second_page(got), bytes(8192))
        m, failed, message = self.run_it(self.pak, "", total_pages=84)
        self.assertEqual(bytes(m.written[NEX]), got)

    def test_m0_in_a_bank_the_build_does_not_list(self) -> None:
        # A Next whose highest bank is 39, the build's last: M0 goes in the lowest bank from 8 it does not list (14), in
        # its own place in .nex order, and the chunks' two banks are the next (15 and 21).
        patch, game = made_up(extra=[b for b in range(8, 40) if b not in (14, 15, 21)])
        patch = nxc.with_pak(patch, game)
        for keys in ("", "3", "13"):
            with self.subTest(keys=keys):
                m, failed, message = self.run_it(patch, keys, game=game, total_pages=80)
                self.assertFalse(failed, message)
                want = nxc.apply_packed(patch, game, ram_top=39, **self.choices(keys))
                self.assertEqual(bytes(m.written[NEX]), want)
                self.assertEqual(want[139], 14)
                bare = nxc.apply(patch, game=game, **self.choices(keys))
                a, _ = N.start_state(bare, REGS)
                b, _ = N.start_state(want, REGS, bare_header=bare[:512])
                self.assertEqual(a, b)
        self.assertEqual(self.listing(want)[1], (30, 31, 42))

    def test_the_first_walk_noted(self) -> None:
        # The bank index's walk notes SCR1, PAK1 and PKS1 for the packed part, so the screen's check and the PAK1 and
        # PKS1 walks seek straight to them: the same files, far fewer seeks than a loader that does not note them.
        patch = nxc.with_pak(self.patch, self.game)
        unnoted, _ = H.assemble([("""        dec     a
        ld      (walk_tag),a
""", "")])
        for keys in ("", "3"):
            with self.subTest(keys=keys):
                seeks = []
                for binary, symbols in ((self.binary, self.symbols), (unnoted, _)):
                    m = H.Machine(binary, symbols, {"patch.nxc": patch, "game.z80": self.game}, keys=list(keys) + ["enter"],
                                  total_pages=224)
                    calls = []
                    esxdos = m.esxdos
                    m.esxdos = lambda code, m=m, calls=calls, esxdos=esxdos: (calls.append(code), esxdos(code))[1]
                    failed, message = m.run('"patch.nxc"')
                    self.assertFalse(failed, message)
                    self.assertEqual(bytes(m.written[NEX]), nxc.apply_packed(patch, self.game, **self.choices(keys)))
                    seeks.append(calls.count(0x9F))
                self.assertLess(seeks[0] + len(nxc.blocks(patch)[1]), seeks[1], seeks)   # (PAK1 and PKS1 ahead of the banks since 26.12.05)

    def test_streams_in_a_spare_bank(self) -> None:
        # Banks 25 to 27 not in the build either, below its highest: 27 and on down keep streams of banks above them,
        # listed, never decoded into; 14 is M0 and 15 and 21 stay free for a chunk's pages.
        patch, game = made_up(extra=[b for b in range(8, 40) if b not in (14, 15, 21, 25, 26, 27)])
        patch = nxc.with_pak(patch, game)
        for keys in ("", "3"):
            with self.subTest(keys=keys):
                m, failed, message = self.run_it(patch, keys, game=game, total_pages=80)
                self.assertFalse(failed, message)
                want = nxc.apply_packed(patch, game, ram_top=39, **self.choices(keys))
                self.assertEqual(bytes(m.written[NEX]), want)
                self.assertEqual([b for b in (14, 15, 21, 25, 26, 27) if want[18 + b]], [14, 27])
                bare = nxc.apply(patch, game=game, **self.choices(keys))
                a, _ = N.start_state(bare, REGS)
                b, _ = N.start_state(want, REGS, bare_header=bare[:512])
                self.assertEqual(a, b)

    def test_shadow_and_jump(self) -> None:
        for pc, sp in ((0xDE00, 0xDFFE), (0xC000, 0xFFFE), (0xC123, 0x0000)):
            with self.subTest(pc=hex(pc), sp=hex(sp)):
                patch, game = made_up(pc=pc, sp=sp)
                self.game_saved = self.game
                m, failed, message = self.run_it(patch, game=game)
                self.assertFalse(failed, message)
                bare = nxc.apply(patch, game=game)
                want = nxc.apply_packed(patch, game) or bare
                self.assertEqual(bytes(m.written[NEX]), want)
                a, _ = N.start_state(bare, REGS)
                b, _ = N.start_state(want, REGS, bare_header=bare[:512])
                self.assertEqual(a, b)

    def test_a_forged_pak1_is_refused(self) -> None:
        # PAK1 under the patch's own key, so past the keyed check: a stream's CRC wrong, then a bank's term.
        st, bl = nxc.check_key(self.patch, self.game)[:2]
        entries = nxc.pak_entries(st, bl)
        packed = nxc.apply_packed(self.pak, self.game)
        head = packed[:512]
        some = next(b for b in sorted(entries) if not head[18 + b])     # one left out
        for what in ("stream", "term"):
            with self.subTest(what=what):
                bad = dict(entries)
                t, c = bad[some]
                bad[some] = (t, c ^ 1) if what == "stream" else (t ^ 1, c)
                out = [[tg, d] for tg, d in bl if tg != nxc.PAK_TAG]
                out.append([nxc.PAK_TAG, st.block(nxc.PAK_TAG)(nxc.pak_bytes(bad))])
                forged = nxc.seal(self.patch[:nxc.CHECK_AT], out, st)
                m, failed, message = self.run_it(forged)
                self.assertTrue(failed)
                self.assertIn(message, ("Patch damaged: get it again", "Rebuild failed: patch damaged"))
                self.assertNotIn(NEX, m.written)
                self.assertEqual(m.clean(), [])

    @unittest.skipUnless(HYS_GAME.exists(), "Hysteria's game is not to hand (NXC_HYSTERIA)")
    def test_hysteria(self) -> None:
        patch = HYS_PATCH.read_bytes()
        game = HYS_GAME.read_bytes()
        pak = nxc.with_pak(patch, game)
        for f in (pak, patch):
            for keys, colours in (("", None), ("4", "Enhanced"), ("14", "Enhanced")):
                with self.subTest(pak=f is pak, keys=keys):
                    m = H.Machine(self.binary, self.symbols, {"patch.nxc": f, "game.z80": game}, keys=list(keys) + ["enter"],
                                  total_pages=224)
                    for address in (0x5C8D, 0x5C48):
                        m.m.unmark_addr(address, m.m.WRITE_MARK)
                    failed, message = m.run('"patch.nxc"', limit_seconds=900)
                    self.assertFalse(failed, message)
                    chosen = [1] if "1" in keys else None
                    bare = nxc.apply(f, game=game, colours=colours, chosen=chosen)
                    want = nxc.apply_packed(f, game, colours=colours, chosen=chosen)
                    self.assertEqual(bytes(m.written[NEX]), want)
                    a, _ = N.start_state(bare, REGS)
                    b, _ = N.start_state(want, REGS, bare_header=bare[:512])
                    self.assertEqual(a, b)


@T.needs_tools
@unittest.skipUnless(T.ZX0_TOOL.exists(), "the zx0 compressor is missing: set NXC_ZX0_DIR")
class PackedSet3(unittest.TestCase):
    """A chosen SET3's chunks on the banks it adds (since 26.12.04): each one's PKS1 entry lets the stub apply it over
    zeros, the bank having no stream of its own, and a bank no region has room for holds its own chunk's stream. Its
    chunks on BNK1 banks (since 26.12.05) by the stub too, over the bank's own stream, as a SET2's. The made-up game with
    Enhanced (made_up(big=True)): banks 40 to 45 added, 45's chunk (12K) in itself, and chunks on BNK1 banks 9 and 20."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.binary, cls.symbols = H.assemble()
        cls.patch, cls.game = made_up(big=True)
        cls.pak = nxc.with_pak(cls.patch, cls.game)
        # Lines: 1 Lives, 2 the fix, 3 Enhanced colours (the SET3), 4 Smooth
        assert [l[1] for l in nxc.menu_lines(cls.patch)] == ["Lives", "Colour clash fix", "Enhanced colours", "Smooth"]
        assert nxc.big_sets(cls.patch)[0]["added"] == sorted(BIG_ADDED)

    def choices(self, keys):
        return dict(chosen=[1] if "1" in keys else None, colours="Enhanced" if "3" in keys else None,
                    toggles=["Smooth"] if "4" in keys else ())

    def check(self, patch, keys, **options):
        """The loader's file against nxc.py's, and the packed one started against the bare one. The packed file."""
        options.setdefault("total_pages", 224)
        top = {224: None, 96: nxc.NEXT_1MB}[options["total_pages"]]
        m = H.Machine(self.binary, self.symbols, {"patch.nxc": patch, "game.z80": self.game}, keys=list(keys) + ["enter"],
                      **options)
        failed, message = m.run('"patch.nxc"')
        self.assertFalse(failed, message)
        self.assertEqual(m.clean(), [])
        bare = nxc.apply(patch, game=self.game, ram_top=top, **self.choices(keys))
        want = nxc.apply_packed(patch, self.game, ram_top=top, **self.choices(keys))
        self.assertIsNotNone(want)
        self.assertEqual(bytes(m.written[NEX]), want)
        a, _ = N.start_state(bare, REGS)
        b, _ = N.start_state(want, REGS, bare_header=bare[:512])
        self.assertEqual(a, b)
        return want

    def test_the_set3_chosen(self) -> None:
        st, bl = nxc.check_key(self.pak, self.game)[:2]
        pks_only = nxc.seal(self.pak[:nxc.CHECK_AT], [[t, d] for t, d in bl if t != nxc.PAK_TAG], st)   # its banks decoded
        for name, patch in (("PAK1", self.pak), ("none", self.patch), ("PKS1 alone", pks_only)):
            for keys in ("3", "34", "13", "134"):
                with self.subTest(patch=name, keys=keys):
                    self.check(patch, keys)

    def test_its_banks_by_the_stub(self) -> None:
        # 40, 41, 44 and 45 by the stub, each its chunk alone; 45, which no region had room for, holds its own chunk's
        # stream; 42 (a chunk over 16K) and 43 (zeros, no chunk) whole. 9 and 20, BNK1 banks, by the stub with the SET3's
        # chunks on them (since 26.12.05), each chunk's stream after the bank's. M0 is 46, the chunk's pages 47 and 48.
        for keys in ("3", "34"):
            with self.subTest(keys=keys):
                got = self.check(self.pak, keys)
                entries, pages = Packed.listing(None, got)
                for b in (40, 41, 44, 45):
                    self.assertEqual(entries[b][1], 0xFFFF)
                    self.assertNotEqual(entries[b][2], 0xFFFF)
                self.assertEqual(entries[45][0], 2 * 45)
                self.assertTrue(got[18 + 45])
                for b in (9, 20):
                    self.assertNotEqual(entries[b][1], 0xFFFF)
                    self.assertGreater(entries[b][2], entries[b][1])
                    self.assertFalse(got[18 + b])
                for b in (42, 43):
                    self.assertNotIn(b, entries)
                    self.assertTrue(got[18 + b])
                self.assertEqual(pages, (94, 95, 96))
                if "4" in keys:
                    self.assertNotEqual(entries[12][2], 0xFFFF)              # Smooth's too, a SET2's

    def test_its_pks1(self) -> None:
        # An entry for each bank it adds that its chunk is on, the term of the bank with the chunk over zeros; and (since
        # 26.12.05) for each BNK1 bank its chunk is on, 9 and 20, the term of the bank with the chunk XOR without, as a
        # SET2's; none for 2, a bank of the game's. Each with the CRC-32 of the chunk's stream.
        st, bl = nxc.check_key(self.pak, self.game)[:2]
        e = nxc.big_sets(self.pak)[0]
        streams = {}
        chunks = dict(nxc.read_set(st, e, streams)[1])
        d = next(x for t, x in bl if t == nxc.PKS_TAG and x[0] == e["stream"])
        x = nxc.parse_pak(st.block(nxc.PKS_TAG, e["stream"])(d[1:]))
        self.assertEqual(sorted(x), [9, 20, 40, 41, 42, 44, 45])
        self.assertIn(2, chunks)
        own = {}
        for tg, b_ in bl:
            if tg == b"BNK1":
                b, n = struct.unpack_from("<BH", b_)
                own[b] = (nxc.unzx0(st.block(b"BNK1", b)(b_[3:]), n) if n else b"").ljust(16384, b"\0")
        for b, (term, crc) in x.items():
            before = own.get(b, bytes(16384))
            bank = bytearray(before)
            for place, o in enumerate(nxc.chunk_offsets(chunks[b]), nxc.BITMAP):
                bank[o] = chunks[b][place]
            self.assertEqual(term, nxc.crc_term(bytes(bank)) ^ nxc.crc_term(before))
            self.assertEqual(crc, zlib.crc32(streams[b]))

    def test_its_pks1_before_26_12_05(self) -> None:
        # A patch paked by 26.12.04's nxc.py: the SET3's PKS1 gives only the banks it adds, so its chunks on BNK1 banks 9
        # and 20 are written whole, as before, and the banks it adds are still the stub's.
        st, bl = nxc.check_key(self.pak, self.game)[:2]
        e = nxc.big_sets(self.pak)[0]
        out = []
        for tg, d in bl:
            if tg == nxc.PKS_TAG and d[0] == e["stream"]:
                x = nxc.parse_pak(st.block(nxc.PKS_TAG, d[0])(d[1:]))
                d = d[:1] + st.block(nxc.PKS_TAG, d[0])(nxc.pak_bytes({b: v for b, v in x.items() if b in BIG_ADDED}))
            out.append([tg, d])
        old = nxc.seal(self.pak[:nxc.CHECK_AT], out, st)
        got = self.check(old, "34")
        entries, _ = Packed.listing(None, got)
        for b in (9, 20):
            self.assertNotIn(b, entries)
            self.assertTrue(got[18 + b])
        self.assertTrue(all(b in entries for b in (40, 41, 44, 45)))

    def test_without_its_pks1(self) -> None:
        # A patch from before 26.12.04's nxc.py pak: no PKS1 for the SET3, so every bank it adds is written whole.
        st, bl = nxc.check_key(self.pak, self.game)[:2]
        e = nxc.big_sets(self.pak)[0]
        old = nxc.seal(self.pak[:nxc.CHECK_AT], [[t, d] for t, d in bl if not (t == nxc.PKS_TAG and d[0] == e["stream"])], st)
        got = self.check(old, "34")
        entries, _ = Packed.listing(None, got)
        self.assertFalse(any(b in entries for b in BIG_ADDED))
        self.assertNotEqual(entries[12][2], 0xFFFF)

    def test_on_a_1mb_next(self) -> None:
        # Its banks to 45 fit a 1MB Next, M0 46 and 47 free: one bank for a chunk's pages, not two, so (since 26.12.05) the
        # stub decodes a chunk into 47's two pages and M0's second (94, 95 and 93), and nothing is put in that page. Its
        # chunks are the stub's as on a 2MB Next, and the file needs no more than a 1MB Next (byte 8 clear).
        for keys in ("3", "34"):
            with self.subTest(keys=keys):
                got = self.check(self.pak, keys, total_pages=96)
                entries, pages = Packed.listing(None, got)
                self.assertEqual(pages, (94, 95, 93))
                for b in (40, 41, 44, 45, 9, 20):
                    self.assertNotEqual(entries[b][2], 0xFFFF)
                self.assertFalse(any(p == 93 and o != 0xFFFF for p, o, _ in entries.values()))
                self.assertEqual(Packed.m0_second_page(None, got), bytes(8192))
                self.assertEqual(got[8], 0)

    def test_on_a_1mb_next_with_the_shadow_in_m0s_second_page(self) -> None:
        # The same with the build's stack at 0xFFFE: the shadow, the entry bank's 16 bytes below it, is in M0's second
        # page, which the stub would decode a chunk over, so with one bank to spare no chunk is the stub's.
        patch, game = made_up(big=True, sp=0xFFFE)
        pak = nxc.with_pak(patch, game)
        self.game, saved = game, self.game
        try:
            got = self.check(pak, "3", total_pages=96)
        finally:
            self.game = saved
        entries, pages = Packed.listing(None, got)
        self.assertEqual(pages, (0, 0, 0))
        self.assertFalse(any(c != 0xFFFF for _, _, c in entries.values()))

    def test_a_forged_pks1_is_refused(self) -> None:
        # The SET3's PKS1 under the patch's own key: bank 45's stream CRC wrong, then its term.
        st, bl = nxc.check_key(self.pak, self.game)[:2]
        e = nxc.big_sets(self.pak)[0]
        for what in ("stream", "term"):
            with self.subTest(what=what):
                out = []
                for tg, d in bl:
                    if tg == nxc.PKS_TAG and d[0] == e["stream"]:
                        x = nxc.parse_pak(st.block(nxc.PKS_TAG, d[0])(d[1:]))
                        t, c = x[45]
                        x[45] = (t, c ^ 1) if what == "stream" else (t ^ 1, c)
                        d = d[:1] + st.block(nxc.PKS_TAG, d[0])(nxc.pak_bytes(x))
                    out.append([tg, d])
                forged = nxc.seal(self.pak[:nxc.CHECK_AT], out, st)
                m = H.Machine(self.binary, self.symbols, {"patch.nxc": forged, "game.z80": self.game}, keys=["3", "enter"],
                              total_pages=224)
                failed, message = m.run('"patch.nxc"')
                self.assertTrue(failed)
                self.assertIn(message, ("Patch damaged: get it again", "Rebuild failed: patch damaged"))
                self.assertNotIn(NEX, m.written)
                self.assertEqual(m.clean(), [])


@T.needs_tools
@unittest.skipUnless(T.ZX0_TOOL.exists(), "the zx0 compressor is missing: set NXC_ZX0_DIR")
class PackedCache(unittest.TestCase):
    """The build cache keeps a packed .nex: its .KEY holds the file's own length and CRC, as written, and any trainer goes
    in at a later start, as every bank a trainer changes is written whole."""
    CACHE = "$/nxc/_cache/"

    @classmethod
    def setUpClass(cls) -> None:
        cls.binary, cls.symbols = H.assemble()
        patch, cls.game = made_up()
        cls.pak = nxc.with_pak(patch, cls.game)

    def start(self, card, keys="", built=None, gap=None):
        m = H.Machine(self.binary, self.symbols, card, keys=list(keys) + ["enter"], total_pages=224,
                      system_dirs=("/tmp", "/nxc"))
        if gap is not None:
            m.key_gap = gap                                     # the menu's wait before each key, in polls
        failed, message = m.run('"patch.nxc"')
        self.assertFalse(failed, message)
        self.assertEqual(m.clean(), [])
        if built is not None:
            self.assertEqual(NEX in m.created, built, "built" if built else "not built")
        after = {k: bytes(v) for k, v in m.files.items()}
        after.update({k: bytes(v) for k, v in m.written.items()})
        return m, after

    def want(self, keys):
        return nxc.apply_packed(self.pak, self.game, **Packed.choices(None, keys))

    def test_a_packed_build_is_kept(self) -> None:
        card = {"patch.nxc": self.pak, "game.z80": self.game}
        m1, card = self.start(card, built=True)
        self.assertEqual(card[NEX], self.want(""))
        self.assertLess(len(card[NEX]), len(nxc.apply(self.pak, game=self.game)))
        for keys in ("", "1", "", "1"):                         # the trainer on bank 30, written whole, put in and out
            with self.subTest(keys=keys):
                m2, card = self.start(card, keys, built=False)
                self.assertEqual(card[NEX], self.want(keys))
                self.assertLess(m2.ticks, m1.ticks)
        for keys, built in (("3", True), ("3", False), ("31", False), ("", True)):   # Red: its chunks the stub's
            with self.subTest(keys=keys):
                _, card = self.start(card, keys, built=built)
                self.assertEqual(card[NEX], self.want(keys))

    def key_crc(self, card):
        key = next(v for k, v in card.items() if k.startswith(self.CACHE) and k.endswith(".key"))
        at = 4 + self.symbols["KEY_SIZE"] + 4                 # "NXK2", the key, the .nex's length, then its CRC
        return key[at:at + 4]

    def test_its_crc_is_worked_out_in_a_later_menu(self) -> None:
        # Kept with its CRC not known (0); a menu with the time to read it: its CRC into the .KEY, and the build used.
        card = {"patch.nxc": self.pak, "game.z80": self.game}
        m1, card = self.start(card, built=True)
        self.assertEqual(self.key_crc(card), bytes(4))
        m2, card = self.start(card, built=False)
        self.assertEqual(self.key_crc(card), (zlib.crc32(card[NEX])).to_bytes(4, "little"))
        m3, card = self.start(card, "1", built=False)
        self.assertEqual(card[NEX], self.want("1"))
        self.assertLess(m3.ticks, m1.ticks)

    def test_or_at_enter(self) -> None:
        # ENTER as the menu is still reading it: read through at ENTER rather than built again, its CRC into the .KEY;
        # and the next start checks it against that.
        card = {"patch.nxc": self.pak, "game.z80": self.game}
        m1, card = self.start(card, built=True)
        m2, card = self.start(card, built=False, gap=3100)
        self.assertEqual(self.key_crc(card), (zlib.crc32(card[NEX])).to_bytes(4, "little"))
        self.assertLess(m2.ticks, m1.ticks)
        head = card[NEX][:512]
        listed = [b for b in range(112) if head[18 + b]]
        bad = dict(card)
        b = bytearray(bad[NEX]); b[512 + 16384 * (len(listed) - 2) + 9000] ^= 1; bad[NEX] = bytes(b)
        _, after = self.start(bad, built=True, gap=3100)                # damaged since: its CRC found wrong at ENTER
        self.assertEqual(after[NEX], self.want(""))

    def test_a_damaged_packed_build_is_not_used(self) -> None:
        card = {"patch.nxc": self.pak, "game.z80": self.game}
        _, card = self.start(card, built=True)
        _, card = self.start(card, built=False)                         # its CRC worked out in this menu
        head = card[NEX][:512]
        listed = [b for b in range(112) if head[18 + b]]
        for at in (100, 512 + 16384 * (len(listed) - 2) + 9000, len(card[NEX]) - 1):   # the header, a region, M0
            with self.subTest(at=at):
                bad = dict(card)
                b = bytearray(bad[NEX]); b[at] ^= 1; bad[NEX] = bytes(b)
                _, after = self.start(bad, "1", built=True)
                self.assertEqual(after[NEX], self.want("1"))


if __name__ == "__main__":
    unittest.main()
