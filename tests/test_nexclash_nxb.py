"""A picture pack beside the patch (spec/NXC-FORMAT.md, INF1, "A picture pack beside the patch"), through the .NEXCLASH
dot command on the Z80 harness: the menu's check of the .nxb and the pack's absolute path written into the .nex after its
CRC, for ENTER with the pack's toggle on, for SPACE's .nex that carries its menu, and for a build the cache kept, its
patch moved since; the toggle's line [N/A], with why as its help, when the pack is missing, for another machine or other
pictures, damaged, or at a path too long; and a patch without the keys built byte for byte as the loader before them
builds it, which offers a patch with them its toggle as any other and writes no path. Each .nex is what tools/nxc.py
makes. Made on the made-up tape game (tape_game.py). Needs the zx0 compressor (NXC_ZX0_DIR)."""
from __future__ import annotations

import os
import re
import struct
import subprocess
import tempfile
import unittest
import zlib
from pathlib import Path

import test_nexclash_dot as T
import test_nxc_toggle as TG

H = T.H
nxc = T.nxc
NEX = T.NEX
TMP = os.environ.get("TMPDIR")
SMOOTH = [(0x2100, 0x11)]
PAINT = [(0x2200, 0x33), (0x2201, 0x44)]
LIVES = [(0x2010, 0xAB)]
GAME_ID, FITS, CODEC = "tape-game-1986", "tape-game.scenery.1", "nxc.layer2-320x256-zx0@1"
PLACE = "10:7588"           # bank 10, listed after banks 0-7: 512 + 8 x 16K + 7588 runs over an 8K and a 4K boundary
DIR = "c:/games/"
ARG = '"c:/games/Pack Game.nxc"'
PATH = "C:/GAMES/Pack Game.nxb"          # F_GETCWD's folder, in capitals, then the name as given, with .nxb
CACHE = "$/nxc/_cache/"
BEFORE = "4878336"         # the loader before picture packs (26.12.06)
PACK_HELP = nxc.PACK_HELP


def nxb(game_id=GAME_ID, fits=FITS, codec=CODEC, machine="spectrum-next,zx-spectrum-128", major=1, body=b"\x55" * 16,
        crc=True) -> bytes:
    """A .nxb: its 512-byte header, as tools/nxc.py nxb_check reads it, then an entry's worth of data."""
    h = bytearray(512)
    h[0:4] = b"NXBP"
    h[4] = major
    struct.pack_into("<HIHH", h, 6, 512, 512 + len(body), 1, 16)
    for off, text in ((24, machine), (88, game_id), (216, fits), (280, codec)):
        h[off:off + len(text)] = text.encode()
    struct.pack_into("<I", h, 508, zlib.crc32(bytes(h[:508])) & 0xFFFFFFFF)
    if not crc:
        h[508] ^= 1
    return bytes(h) + body


def with_keys(patch: bytes, tap: bytes, choice: int, place: str = PLACE) -> bytes:
    return nxc.set_field(patch, tap, "nxb", f"{GAME_ID} {FITS} {choice} {place}")


def with_inf1_line(patch: bytes, game: bytes, *lines: bytes) -> bytes:
    """The patch with these lines in INF1 right after the menu's, as they are, past nxc.py set's checks."""
    st, bl = nxc.check_key(patch, game)[:2]
    out = [[t, d] for t, d in bl]
    for entry in out:
        if entry[0] == b"INF1":
            old = [l + b"\n" for l in entry[1].split(b"\n") if l]
            menu = [l for l in old if l.partition(b"=")[0].decode() in nxc.MENU_KEYS]
            entry[1] = b"".join(menu + list(lines) + [l for l in old if l not in menu])
    return nxc.seal(patch[:nxc.CHECK_AT], out, st)


def assemble_old(rev: str):
    """The loader at rev, assembled against this tree's included files (which it shares)."""
    text = subprocess.run(["git", "-C", str(T.ROOT), "show", f"{rev}:firmware/nexclash.asm"], capture_output=True, text=True,
                          check=True).stdout
    with tempfile.TemporaryDirectory(dir=TMP) as d:
        src = Path(d) / "nexclash.asm"
        src.write_text(text)
        out, sym = Path(d) / "NEXCLASH", Path(d) / "nexclash.sym"
        subprocess.run(["sjasmplus", "--nologo", f"--inc={T.ROOT / 'firmware'}", f"--raw={out}", f"--sym={sym}", str(src)],
                       check=True, capture_output=True)
        symbols = {m.group(1): int(m.group(2), 16) & 0xFFFF
                   for m in re.finditer(r"(\S+): EQU 0x([0-9A-Fa-f]+)", sym.read_text())}
        return out.read_bytes(), symbols


@T.needs_tools
@unittest.skipUnless(T.ZX0_TOOL.exists(), "the zx0 compressor is missing: set NXC_ZX0_DIR")
class PackLoader(T.Base):
    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.plain, cls.nex, cls.tap = TG.build({"Smooth scrolling": (SMOOTH, False), "Painted scenery": (PAINT, False)},
                                               trainers=[("Lives", [(2, 0x2010, 0xAB)])])
        choice = next(e["choice"] for e in nxc.sets(cls.plain) if e["name"] == b"Painted scenery")
        cls.patch = with_keys(cls.plain, cls.tap, choice)
        names = [line[1] for line in nxc.menu_lines(cls.patch)]
        cls.key = str(names.index("Painted scenery") + 1)
        cls.smooth_key = str(names.index("Smooth scrolling") + 1)
        p = nxc.pack_of(cls.patch)
        assert p and p["toggle"] == 1 and (p["bank"], p["offset"]) == (10, 7588), p

    def card(self, pack: bytes | None = None, patch: bytes | None = None, folder: str = DIR) -> dict[str, bytes]:
        out = {folder + "pack game.nxc": patch or self.patch, folder + "game.tap": self.tap}
        if pack is not None:
            out[folder + "pack game.nxb"] = pack
        return out

    def go(self, card, keys, arg=ARG, binary=None, symbols=None, **options):
        m = self.machine(card, keys=keys, binary=binary, symbols=symbols, **options)
        failed, message = m.run(arg)
        self.assertFalse(failed, message)
        self.assertEqual(m.clean(), [])
        return m

    def enter(self, toggles=(), chosen=None, path=None) -> bytes:
        """What the dot command writes on ENTER: the bare .nex, with the path when the pack's toggle is on and it passed."""
        nex = nxc.apply(self.patch, game=self.tap, toggles=list(toggles), chosen=chosen)
        return nxc.with_pack_toggle(self.patch, nex, list(toggles), path)

    def area(self, nex: bytes) -> bytes:
        at = 512 + 8 * 16384 + 7588
        return nex[at:at + 256]

    def test_enter_with_its_toggle_on_writes_the_path(self) -> None:
        m = self.go(self.card(nxb()), [self.key, "enter"])
        self.assertIn(T.row(self.key, "Painted scenery", "[OFF]"), m.screens[1])
        got = bytes(m.written[NEX])
        self.assertEqual(got, self.enter(["Painted scenery"], path=PATH))
        self.assertEqual(self.area(got), PATH.encode() + bytes(256 - len(PATH)))

    def test_with_its_toggle_off_or_another_on_no_path(self) -> None:
        for keys, toggles, chosen in (([], (), None), ([self.smooth_key], ["Smooth scrolling"], None),
                                      (["1", self.smooth_key], ["Smooth scrolling"], [1])):
            with self.subTest(keys=keys):
                m = self.go(self.card(nxb()), keys + ["enter"])
                got = bytes(m.written[NEX])
                self.assertEqual(got, self.enter(toggles, chosen))
                self.assertEqual(self.area(got), bytes(256))

    def test_with_a_trainer_and_both_toggles(self) -> None:
        m = self.go(self.card(nxb()), ["1", self.smooth_key, self.key, "enter"])
        self.assertEqual(bytes(m.written[NEX]), self.enter(["Smooth scrolling", "Painted scenery"], [1], PATH))

    def test_space_writes_the_path_whatever_the_toggle(self) -> None:
        for keys in ([], [self.key]):
            with self.subTest(keys=keys):
                m = self.go(self.card(nxb()), keys + ["space"])
                got = bytes(m.written[NEX])
                toggles = ["Painted scenery"] if keys else []
                self.assertEqual(got, nxc.apply_menu(self.patch, self.tap, toggles=toggles, pack_path=PATH))
                self.assertIn(PATH.encode() + b"\0", got)

    def test_not_right_is_n_a_with_why(self) -> None:
        for why, pack in (("missing", None), ("other", nxb(machine="zx-spectrum-128,zx-spectrum-48")),
                          ("other", nxb(machine="spectrum-nextx")), ("other", nxb(fits="tape-game.scenery.2")),
                          ("other", nxb(game_id="tape-game-1987")), ("other", nxb(game_id="tape-game-198")),
                          ("other", nxb(fits="tape-game.scenery.10")),
                          ("other", nxb(major=2)), ("damaged", nxb(crc=False)), ("damaged", nxb()[:-1]),
                          ("damaged", nxb()[:300]), ("damaged", b"NXBQ" + nxb()[4:])):
            with self.subTest(why=why, pack=None if pack is None else pack[:64]):
                if pack is not None:
                    self.assertEqual(nxc.nxb_check(pack, nxc.pack_of(self.patch)), why)
                m = self.go(self.card(pack), [self.key, "enter"])
                self.assertIn(T.row(self.key, "Painted scenery", "[N/A]"), m.screens[1])
                self.assertIn(T.row(self.key, "Painted scenery", "[N/A]"), m.screens[-2])   # its key did nothing
                self.assertEqual(bytes(m.written[NEX]), self.enter())
                m = self.go(self.card(pack), ["space"])
                got = bytes(m.written[NEX])
                self.assertEqual(got, nxc.apply_menu(self.patch, self.tap, pack_why=why))
                self.assertIn(PACK_HELP[why].encode() + b"\0", got)

    def test_the_codec_is_the_games_to_check(self) -> None:
        # The patch does not name the codec (its fits changes with it): a pack with another passes the menu's check.
        pack = nxb(codec="nxc.layer2-256x192-zx0@1")
        self.assertIsNone(nxc.nxb_check(pack, nxc.pack_of(self.patch)))
        m = self.go(self.card(pack), [self.key, "enter"])
        self.assertEqual(bytes(m.written[NEX]), self.enter(["Painted scenery"], path=PATH))

    def test_a_key_out_of_its_shape_is_no_pack(self) -> None:
        # The loader takes nxb= only as nxc.py's pack_of does: otherwise its toggle is any toggle, and no path is written,
        # with a pack there that would pass.
        choice = nxc.pack_of(self.patch)["choice"]
        key = f"nxb={GAME_ID} {FITS} {choice} {PLACE}\n".encode()
        inf1 = dict(nxc.blocks(self.plain)[1])[b"INF1"]
        menu = len(b"".join(l + b"\n" for l in inf1.split(b"\n")[:-1] if l.partition(b"=")[0].decode() in nxc.MENU_KEYS))
        filler = lambda past: b"notes=" + b"x" * (nxc.TEXT_READ - menu - len(key) - 7 + past) + b"\n"   # key ends `past` over
        bad = [f"{GAME_ID}  {FITS} {choice} {PLACE}", f"{GAME_ID} {FITS} {choice}", f"{GAME_ID} {FITS} {choice} {PLACE} ",
               f"{GAME_ID} {FITS} {choice} 112:0", f"{GAME_ID} {FITS} {choice} 10:16129", f"{GAME_ID} {FITS} 99 {PLACE}",
               f"{GAME_ID} {FITS} {choice + 256} {PLACE}", f"{GAME_ID} {FITS} {choice}  {PLACE}", f"{GAME_ID} {FITS} {choice} 10:",
               f" {GAME_ID} {FITS} {choice} {PLACE}", f"{GAME_ID} {FITS} {choice} {PLACE}x", f"{GAME_ID} {FITS} 1234 {PLACE}"]
        cases = [[f"nxb={v}\n".encode()] for v in bad] + [[filler(1), key]]
        for lines in cases:
            with self.subTest(lines=lines[-1]):
                patch = with_inf1_line(self.plain, self.tap, *lines)
                self.assertIsNone(nxc.pack_of(patch))
                m = self.go(self.card(nxb(), patch=patch), [self.key, "enter"])
                self.assertIn(T.row(self.key, "Painted scenery", "[ ON]"), m.screens[-2])
                got = bytes(m.written[NEX])
                self.assertEqual(got, nxc.apply(patch, game=self.tap, toggles=["Painted scenery"]))
                self.assertEqual(self.area(got), bytes(256))
        # In its shape: ending on the last byte read; leading zeros; and a GAME_ID and FITS outside nxc.py set's rules,
        # which the loader takes as they are (the pack's header has the same).
        for lines, pack in (([filler(0), key], nxb()),
                            ([f"nxb={GAME_ID} {FITS} {choice:03d} 010:0{PLACE.split(':')[1]}\n".encode()], nxb()),
                            ([f"nxb=Tape=Game x.1/2 {choice} {PLACE}\n".encode()], nxb(game_id="Tape=Game", fits="x.1/2"))):
            with self.subTest(lines=lines[-1]):
                patch = with_inf1_line(self.plain, self.tap, *lines)
                self.assertIsNotNone(nxc.pack_of(patch))
                m = self.go(self.card(pack, patch=patch), [self.key, "enter"])
                got = bytes(m.written[NEX])
                self.assertEqual(got, nxc.with_pack_toggle(patch, nxc.apply(patch, game=self.tap, toggles=["Painted scenery"]),
                                                           ["Painted scenery"], PATH))
                self.assertEqual(self.area(got), PATH.encode() + bytes(256 - len(PATH)))

    def test_nxc_py_set_checks_the_key(self) -> None:
        choice = nxc.pack_of(self.patch)["choice"]
        bare = nxc.apply(self.plain, game=self.tap)
        unlisted = next(b for b in range(8, 112) if not bare[18 + b])
        for value in (f"{GAME_ID}  {FITS} {choice} {PLACE}", f"{GAME_ID} {FITS} {choice}", f"Tape-Game-1986 {FITS} {choice} {PLACE}",
                      f"tape-game {FITS} {choice} {PLACE}", f"{GAME_ID} 1scenery {choice} {PLACE}", f"{GAME_ID} {FITS} 99 {PLACE}",
                      f"{GAME_ID} {FITS} {choice} 10:16129", f"{GAME_ID} {FITS} {choice} 112:0", f"{GAME_ID} {FITS} {choice} {unlisted}:0",
                      f"{'a' * nxc.TEXT_READ}-1986 {FITS} {choice} {PLACE}"):
            with self.subTest(value=value[:60]):
                with self.assertRaises(nxc.Wrong):
                    nxc.set_field(self.plain, self.tap, "nxb", value)
        p = nxc.pack_of(nxc.set_field(self.plain, self.tap, "nxb", f"{GAME_ID} {FITS} {choice} {PLACE}"))
        self.assertEqual((p["game_id"], p["fits"], p["choice"], p["bank"], p["offset"]), (GAME_ID, FITS, choice, 10, 7588))

    def test_a_path_too_long(self) -> None:
        name = "Pack Game.nxc"
        for room, why in ((255, None), (256, "long")):
            with self.subTest(length=room):
                part = room - len("C:/") - len("/Pack Game.nxb")
                folder = (("f" * 50 + "/") * 8)[:part]
                folder = folder[:-1] + "g" if folder.endswith("/") else folder
                full = H.resolve_folder(name, "/" + folder) + "Pack Game.nxb"     # as the harness's F_GETCWD gives it
                self.assertEqual(len(full), room)
                card = {name.lower(): self.patch, "game.tap": self.tap, full.lower(): nxb()}
                m = self.go(card, [self.key, "space"], arg='"%s"' % name, cwd="/" + folder)
                got = bytes(m.written[NEX])
                if why is None:
                    self.assertEqual(got, nxc.apply_menu(self.patch, self.tap, toggles=["Painted scenery"], pack_path=full))
                else:
                    self.assertEqual(got, nxc.apply_menu(self.patch, self.tap, pack_why=why))

    def start(self, card, keys, built, arg=ARG, gap=None, binary=None, symbols=None):
        """One start with the cache (/nxc on the card): ENTER after the keys, gap polls before each (short: ENTER before
        the menu's check of the cached .nex is done, which is then made at ENTER). The card after it."""
        m = self.machine(card, keys=keys + ["enter"], binary=binary, symbols=symbols, total_pages=224,
                         system_dirs=("/tmp", "/nxc"))
        if gap is not None:
            m.key_gap = gap
        failed, message = m.run(arg)
        self.assertFalse(failed, message)
        self.assertEqual(m.clean(), [])
        self.assertEqual(NEX in m.created, built, "built" if built else "not built")
        after = {k: bytes(v) for k, v in m.files.items()}
        after.update({k: bytes(v) for k, v in m.written.items()})
        return m, after

    def test_the_cache_writes_the_path_as_now(self) -> None:
        _, card = self.start(self.card(nxb()), [self.key], True)
        self.assertEqual(card[NEX], self.enter(["Painted scenery"], path=PATH))
        for keys, toggles, chosen, gap in (([self.key], ["Painted scenery"], None, None),
                                           (["1", self.key], ["Painted scenery"], [1], 3100),
                                           ([self.key], ["Painted scenery"], None, 3100),
                                           ([self.key], ["Painted scenery"], None, None)):
            with self.subTest(keys=keys, gap=gap):
                _, card = self.start(card, keys, False, gap=gap)    # its CRC taken with the path as zeros
                self.assertEqual(card[NEX], self.enter(toggles, chosen, PATH))
        # The patch and its pack moved to another folder: the same entry (the name's), its path as it is now.
        moved = {k.replace(DIR, "c:/more/"): v for k, v in card.items()}
        _, card = self.start(moved, [self.key], False, arg='"c:/more/Pack Game.nxc"')
        self.assertEqual(card[NEX], self.enter(["Painted scenery"], path="C:/MORE/Pack Game.nxb"))
        # Without the pack the line is N/A: off, another key, built again, with no path.
        del card["c:/more/pack game.nxb"]
        _, card = self.start(card, [self.key], True, arg='"c:/more/Pack Game.nxc"')
        self.assertEqual(card[NEX], self.enter())

    def test_the_menus_check_zeroes_the_path_as_enter_does(self) -> None:
        # Without ENTER's zeroing, the menu's check alone (its time to read the .nex through) keeps the build; with ENTER
        # before it is done, the build is made again: so each check is what keeps it in its case.
        binary, symbols = H.assemble([("""        call    c_note
        call    c_zero
""", """        call    c_note
""")])
        _, card = self.start(self.card(nxb()), [self.key], True, binary=binary, symbols=symbols)
        _, card = self.start(card, [self.key], False, binary=binary, symbols=symbols)
        self.assertEqual(card[NEX], self.enter(["Painted scenery"], path=PATH))
        _, card = self.start(card, [self.key], True, gap=3100, binary=binary, symbols=symbols)

    def test_a_patch_without_the_keys_as_the_loader_before(self) -> None:
        binary, symbols = assemble_old(BEFORE)
        for keys in ([], [self.key], ["1", self.smooth_key, self.key], ["space"], [self.key, "space"]):
            with self.subTest(keys=keys):
                card = {"patch.nxc": self.plain, "game.tap": self.tap}
                tail = [] if keys and keys[-1] == "space" else ["enter"]
                new = self.go(dict(card), keys + tail, arg='"patch.nxc"')
                old = self.go(dict(card), keys + tail, arg='"patch.nxc"', binary=binary, symbols=symbols)
                got, was = bytes(new.written[NEX]), bytes(old.written[NEX])
                # SPACE's .nex carries the menu, and with it the limit that went in 26.12.31; ENTER's has no menu.
                self.assertEqual(got, T.no_limit(was, got) if keys and keys[-1] == "space" else was)

    def test_the_loader_before_offers_the_toggle_and_writes_no_path(self) -> None:
        binary, symbols = assemble_old(BEFORE)
        m = self.go(self.card(nxb()), [self.key, "enter"], binary=binary, symbols=symbols)
        self.assertIn(T.row(self.key, "Painted scenery", "[ ON]"), m.screens[-2])
        got = bytes(m.written[NEX])
        self.assertEqual(got, self.enter(["Painted scenery"]))
        self.assertEqual(self.area(got), bytes(256))

    def test_controls(self) -> None:
        # Neither check zeroing the path: the next start builds again, as the cache test says it must not.
        binary, symbols = H.assemble([("""        call    c_note
        call    c_zero
""", """        call    c_note
"""), (""".crc:   call    ci_nbz
""", """.crc:
""")])
        _, card = self.start(self.card(nxb()), [self.key], True, binary=binary, symbols=symbols)
        _, card = self.start(card, [self.key], True, binary=binary, symbols=symbols)
        # The path not written on a cache hit: the moved patch's .nex keeps the old one.
        binary, symbols = H.assemble([("""        call    c_pack                      ; the picture pack's path, as now, if it is wanted
""", "")])
        _, card = self.start(self.card(nxb()), [self.key], True, binary=binary, symbols=symbols)
        moved = {k.replace(DIR, "c:/more/"): v for k, v in card.items()}
        _, card = self.start(moved, [self.key], False, arg='"c:/more/Pack Game.nxc"', binary=binary, symbols=symbols)
        self.assertNotEqual(card[NEX], self.enter(["Painted scenery"], path="C:/MORE/Pack Game.nxb"),
                            "a loader that does not write the path on a cache hit passed")
        # The toggle's key taken with the pack missing: the toggle on, and no path.
        binary, symbols = H.assemble([("""        jr      z,.yes
        push    hl
        sbc     hl,de                       ; (carry clear from the or)
""", """        jr      .yes
        push    hl
        sbc     hl,de                       ; (carry clear from the or)
""")])
        m = self.go(self.card(None), [self.key, "enter"], binary=binary, symbols=symbols)
        self.assertNotEqual(bytes(m.written[NEX]), self.enter(), "a loader that lets the toggle on without its pack passed")
        # The key's end not checked: nxb= with something after BANK:OFFSET taken as a pack.
        binary, symbols = H.assemble([("""        ld      a,5
        call    nb_dec
        ret     c
        ld      a,c
        or      a
        ret     nz
""", """        ld      a,5
        call    nb_dec
        ret     c
""")])
        choice = nxc.pack_of(self.patch)["choice"]
        patch = with_inf1_line(self.plain, self.tap, f"nxb={GAME_ID} {FITS} {choice} {PLACE}x\n".encode())
        m = self.go(self.card(nxb(), patch=patch), [self.key, "enter"], binary=binary, symbols=symbols)
        self.assertNotEqual(bytes(m.written[NEX]), nxc.apply(patch, game=self.tap, toggles=["Painted scenery"]),
                            "a loader that takes nxb= with more after it passed")
        # An empty word taken: nxb= with two spaces after GAME_ID taken as a pack (FITS empty, and so the header's).
        binary, symbols = H.assemble([(""".sp:    ld      a,b
        ld      (ix+2),a
        or      a
        ret     nz
        scf
        ret
""", """.sp:    ld      a,b
        ld      (ix+2),a
        or      a
        ret
""")])
        patch = with_inf1_line(self.plain, self.tap, f"nxb={GAME_ID}  {choice} {PLACE}\n".encode())
        self.assertIsNone(nxc.pack_of(patch))
        m = self.go(self.card(nxb(fits=""), patch=patch), [self.key, "enter"], binary=binary, symbols=symbols)
        self.assertNotEqual(bytes(m.written[NEX]), nxc.apply(patch, game=self.tap, toggles=["Painted scenery"]),
                            "a loader that takes an empty word passed")


@T.needs_tools
@unittest.skipUnless(T.ZX0_TOOL.exists(), "the zx0 compressor is missing: set NXC_ZX0_DIR")
class PackedPack(unittest.TestCase):
    """A packed .nex (test_nexclash_pack.made_up) with pack_path in bank 13, which packing would otherwise leave as
    streams: written whole, the path written into it, and the build kept, its CRC (not known when it was built) worked
    out by the menu's check or at ENTER, each with the path as zeros, and each taken by the other at the next start."""

    @classmethod
    def setUpClass(cls) -> None:
        import test_nexclash_pack as P
        cls.binary, cls.symbols = H.assemble()
        patch, cls.game = P.made_up()
        choice = next(e["choice"] for e in nxc.sets(patch) if e["name"] == b"Smooth")
        patch = with_keys(patch, cls.game, choice, "13:8000")
        cls.pak = nxc.with_pak(patch, cls.game)
        assert nxc.pack_bank(cls.pak) == 13

    def start(self, card, keys, built, gap=None):
        m = H.Machine(self.binary, self.symbols, card, keys=list(keys) + ["enter"], total_pages=224,
                      system_dirs=("/tmp", "/nxc"))
        m.set_phases(T.PHASES)
        if gap is not None:
            m.key_gap = gap
        failed, message = m.run('"c:/games/Pack Game.nxc"')
        self.assertFalse(failed, message)
        self.assertEqual(m.clean(), [])
        self.assertEqual(NEX in m.created, built, "built" if built else "not built")
        after = {k: bytes(v) for k, v in m.files.items()}
        after.update({k: bytes(v) for k, v in m.written.items()})
        return m, after

    def test_written_whole_and_kept(self) -> None:
        want = nxc.apply_enter(self.pak, self.game, toggles=["Smooth"], pack_path=PATH)
        self.assertLess(len(want), len(nxc.apply(self.pak, game=self.game, toggles=["Smooth"])))     # packed
        for order in ((None, 3100, None), (3100, None, 3100)):
            with self.subTest(gaps=order):
                card = {"c:/games/pack game.nxc": self.pak, "c:/games/game.z80": self.game, "c:/games/pack game.nxb": nxb()}
                _, card = self.start(card, "4", True)
                self.assertEqual(card[NEX], want)
                for gap in order:
                    _, card = self.start(card, "4", False, gap=gap)
                    self.assertEqual(card[NEX], want)


if __name__ == "__main__":
    unittest.main()
