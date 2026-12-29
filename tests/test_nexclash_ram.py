"""The .NEXCLASH dot command with a SET3 (an option that needs more memory and adds banks of its own), on the Z80
harness, with NextZXOS saying 2MB (224 8K banks) and 1MB (96): on 2MB the option is offered and makes exactly what
tools/nxc.py makes, alone, with each alternative, with a set of the other kind, with toggles and with a trainer, in every
combination, the SET3 a colour set or a language, and SPACE writes the bare .nex as ENTER does; on 1MB its line reads N/A
with the help "Needs a 2MB Next", its key does nothing and the base is made; damage in its table, or another set
changing a bank it adds, is refused before any file is made; and the loader before SET3 shows no line and makes the
base. Controls break the loader and show the tests catch it."""
from __future__ import annotations

import os
import subprocess
import unittest

import test_nexclash_dot as T
import test_nxc_ram as R

H = T.H
nxc = T.nxc
NEX, Z80 = T.NEX, T.Z80
LIVES = [(0x2010, 0xAB)]


def old_loader(commit: str):
    """The dot command as it was at a commit, assembled with its own menu.asm and stubs beside it."""
    import re, tarfile, io, tempfile
    from pathlib import Path
    tar = subprocess.run(["git", "-C", str(T.ROOT), "archive", commit, "firmware"], capture_output=True, check=True).stdout
    with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as d:
        tarfile.open(fileobj=io.BytesIO(tar)).extractall(d, filter="data")
        src = Path(d) / "firmware" / "nexclash.asm"; out = Path(d) / "NEXCLASH"; sym = Path(d) / "nexclash.sym"
        subprocess.run(["sjasmplus", "--nologo", f"--raw={out}", f"--sym={sym}", str(src)], check=True, capture_output=True, cwd=src.parent)
        symbols = {m.group(1): int(m.group(2), 16) & 0xFFFF for m in re.finditer(r"(\S+): EQU 0x([0-9A-Fa-f]+)", sym.read_text())}
        return out.read_bytes(), symbols


def added_chunk() -> bytes:
    """A chunk for R.ADDED[0] that changes only a byte the SET3 leaves at zero there (offset 206: (50 + 206) & 255 is 0)."""
    bitmap = bytearray(nxc.BITMAP)
    bitmap[206 >> 3] = 0x80 >> (206 & 7)
    return bytes(bitmap) + b"\x99"


def big_language():
    """(patch, tap) with a language that adds banks (a SET3 of kind 2), a colour set and a toggle, any together."""
    import tempfile
    from pathlib import Path
    import tape_game as G
    blocks = G.data_blocks()
    start = G.start_banks(blocks)
    nex, extra = G.build(start, blocks, nxc.ORDER)
    with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as d:
        tmp = Path(d)
        files = {"game.tap": G.tap(blocks), "start.z80": G.start_z80(start), "o.nex": nex, "big.nex": R.big_build(nex, ((0x2300, 0x31),)),
                 "red.nex": R.variant(nex, [(0x2400, 0x44)]), "smooth.nex": R.variant(nex, [(0x2500, 0x55)])}
        for name, data in files.items():
            (tmp / name).write_bytes(data)
        patch, _ = nxc.make(str(tmp / "game.tap"), str(tmp / "o.nex"), dict(title="Tape Game", file="game.tap"), dict(build="t"),
                            start=str(tmp / "start.z80"), tape_banks=extra, colours={"Red": str(tmp / "red.nex")},
                            languages={"Big": str(tmp / "big.nex")}, toggles={"Smooth": (str(tmp / "smooth.nex"), False)}, rules=[])
    return patch, files["game.tap"]


@T.needs_tools
@unittest.skipUnless(T.ZX0_TOOL.exists(), "the zx0 compressor is missing: set NXC_ZX0_DIR")
class BigLoader(T.Base):
    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.patch, cls.nex, cls.tap, cls.big = R.build(trainers=[("Lives", [(2, 0x2010, 0xAB)])])
        cls.patch2, cls.nex2, _, cls.big2 = R.build(language={"Deutsch": [(0x2400, 0x44)]})

    def go(self, keys, patch=None, total_pages=224, **options):
        m = self.machine({"patch.nxc": patch or self.patch, "game.tap": self.tap}, keys=keys, total_pages=total_pages, **options)
        failed, message = m.run('"patch.nxc"')
        return m, failed, message

    def test_2mb_offers_it(self) -> None:
        m, failed, message = self.go(["enter"])
        self.assertFalse(failed, message)
        self.assertIn(T.row("3", "Enhanced colours", "[OFF]"), m.screens[1])
        self.assertEqual(bytes(m.written[NEX]), self.nex)
        for keys, args in ((["3", "enter"], dict(colours="Enhanced")), (["1", "3", "enter"], dict(colours="Enhanced", chosen=[1])),
                           (["3", "space"], dict(colours="Enhanced")), (["3", "3", "enter"], dict())):
            with self.subTest(keys=keys):
                m, failed, message = self.go(keys)
                self.assertFalse(failed, message)
                self.assertEqual(m.clean(), [])
                self.assertEqual(bytes(m.written[NEX]), nxc.apply(self.patch, game=self.tap, ram_top=111, **args))
        m, failed, message = self.go(["3", "enter"])
        self.assertEqual(bytes(m.written[NEX]), self.big)

    def test_1mb_shows_it_and_makes_the_base(self) -> None:
        m, failed, message = self.go(["3", "enter"], total_pages=96)
        self.assertFalse(failed, message)
        self.assertEqual(m.clean(), [])
        self.assertIn(T.row("3", "Enhanced colours", "[N/A]"), m.screens[-2])
        self.assertIn("Needs a 2MB Next", m.screens[-2])
        self.assertEqual(bytes(m.written[NEX]), self.nex)
        m, failed, message = self.go(["1", "3", "enter"], total_pages=96)
        self.assertFalse(failed, message)
        self.assertEqual(bytes(m.written[NEX]), nxc.apply(self.patch, game=self.tap, chosen=[1], ram_top=47))

    def test_too_little_memory_found_only_at_the_end(self) -> None:
        # NextZXOS not saying before the menu: offered; then the check at ENTER refuses with 1MB.
        m, failed, message = self.go(["3", "enter"], total_pages=None)
        self.assertFalse(failed, message)
        self.assertEqual(bytes(m.written[NEX]), self.big)

    def test_with_another_set(self) -> None:
        for keys, args in ((["2", "3", "enter"], dict(colours="Enhanced", language="Deutsch")),
                           (["2", "enter"], dict(colours="Enhanced")), (["3", "enter"], dict(language="Deutsch"))):
            with self.subTest(keys=keys):
                m, failed, message = self.go(keys, patch=self.patch2)
                self.assertFalse(failed, message)
                self.assertEqual(m.clean(), [])
                self.assertEqual(bytes(m.written[NEX]), nxc.apply(self.patch2, game=self.tap, ram_top=111, **args))

    def test_every_combination(self) -> None:
        # Its alternatives, the other kind's set, two toggles and a trainer, any together (OPR1 with no rules): each one
        # what nxc.py makes. Lines: 1 Lives, 2 the fix, 3 Enhanced colours (Enhanced, Orig. pace), 4 Language, 5 Smooth, 6 Quiet.
        patch, _, tap, _ = R.build(language={"Deutsch": [(0x2400, 0x44)]}, toggles={"Smooth": [(0x2500, 0x55)], "Quiet": [(0x2600, 0x66)]},
                                   trainers=[("Lives", [(2, 0x2010, 0xAB)])], rules=[], alt=lambda n: R.big_build(n, ((0x2300, 0x66),)))
        self.assertEqual([l[1] for l in nxc.menu_lines(patch)], ["Lives", "Colour clash fix", "Enhanced colours", "Language", "Smooth", "Quiet"])
        n = 0
        for colours in (None, "Enhanced", "Orig. pace"):
            for language in (None, "Deutsch"):
                for toggles in ((), ("Smooth",), ("Quiet",), ("Smooth", "Quiet")):
                    lives = n % 2 == 1
                    n += 1
                    keys = ["1"] * lives + ["3"] * [None, "Enhanced", "Orig. pace"].index(colours) + ["4"] * bool(language)
                    keys += ["5"] * ("Smooth" in toggles) + ["6"] * ("Quiet" in toggles) + ["enter"]
                    with self.subTest(keys=keys):
                        m, failed, message = self.go(keys, patch=patch)
                        self.assertFalse(failed, message)
                        self.assertEqual(m.clean(), [])
                        self.assertEqual(bytes(m.written[NEX]), nxc.apply(patch, game=tap, colours=colours, language=language, toggles=toggles,
                                                                          chosen=[1] if lives else [], ram_top=111))

    def test_a_language_with_banks_of_its_own(self) -> None:
        # The SET3 in the second slot, after a colour set that comes first: its table's term for the colours is taken before
        # its own CRC is seen. Lines: 1 the fix, 2 Enhanced colours, 3 Language (Big), 4 Smooth.
        patch, tap = big_language()
        for keys, args in ((["3", "enter"], dict(language="Big")), (["2", "3", "enter"], dict(colours="Red", language="Big")),
                           (["3", "4", "enter"], dict(language="Big", toggles=["Smooth"])),
                           (["2", "3", "4", "enter"], dict(colours="Red", language="Big", toggles=["Smooth"])),
                           (["2", "4", "enter"], dict(colours="Red", toggles=["Smooth"]))):
            with self.subTest(keys=keys):
                m, failed, message = self.go(keys, patch=patch)
                self.assertFalse(failed, message)
                self.assertEqual(m.clean(), [])
                self.assertEqual(bytes(m.written[NEX]), nxc.apply(patch, game=tap, ram_top=111, **args))

    def test_damage_in_its_table(self) -> None:
        # A chosen set the SET3's table has no entry for, or two; another set changing a bank the SET3 adds; an alternative
        # whose count of banks is not the first's. Each refused, as nxc.py refuses it: the chunk on an added bank as the
        # banks are written, so that the file is deleted, the rest before any file is made.
        patch, _, tap, _ = R.build(language={"Deutsch": [(0x2400, 0x44)]}, toggles={"Smooth": [(0x2500, 0x55)]},
                                   alt=lambda n: R.big_build(n, ((0x2300, 0x66),)))
        deutsch = next(e for e in nxc.sets(patch) if e["name"] == b"Deutsch")["stream"]

        def table(change):
            def edit(bl, st):
                for b in bl:
                    if b[0] == nxc.BIG_TAG:
                        e = nxc.parse_set(b[1], True)
                        at = nxc.SET_FIXED + len(e["name"]) + 3 + len(e["added"])
                        b[1] = b[1][:at] + bytes(change(e["table"])) + b[1][at + len(e["table"]):]
            return edit

        def added_bank(bl, st):
            for b in bl:
                if b[0] == nxc.SET_TAG and nxc.parse_set(b[1])["stream"] == deutsch:
                    chunk = added_chunk()
                    stream = nxc.set_use(st, deutsch, R.ADDED[0])(nxc.zx0(chunk))
                    b[1] += bytes((R.ADDED[0],)) + len(stream).to_bytes(2, "little") + stream

        def alt_k(bl, st):
            e = [b for b in bl if b[0] == nxc.BIG_TAG][1]
            at = nxc.SET_FIXED + len(nxc.parse_set(e[1], True)["name"]) + 1
            e[1] = e[1][:at] + bytes((e[1][at] - 1,)) + e[1][at + 1:]

        for name, edit, keys in (("no entry", table(lambda t: [200 if x == deutsch else x for x in t]), ["2", "3", "enter"]),
                                 ("twice", table(lambda t: [deutsch] * len(t)), ["2", "3", "enter"]),
                                 ("an added bank", added_bank, ["2", "3", "enter"]), ("an added bank, alone", added_bank, ["3", "enter"]),
                                 ("an alternative's k", alt_k, ["2", "2", "enter"])):
            with self.subTest(name):
                bad = T.rekey(patch, tap, edit)
                args = dict(colours="Orig. pace" if keys.count("2") == 2 else "Enhanced" if "2" in keys else None,
                            language="Deutsch" if "3" in keys else None)
                with self.assertRaises(nxc.Wrong):
                    nxc.apply(bad, game=tap, **args)
                m, failed, message = self.go(keys, patch=bad)
                self.assertTrue(failed)
                self.assertEqual(message, "Patch damaged: get it again")
                self.assertEqual(m.clean(), [])
                self.assertNotIn(NEX, m.written)
                if "added bank" in name:                # left over at the end, as the banks are written: the file deleted
                    self.assertIn(NEX, m.deleted)
                else:                                   # before any file is made
                    self.assertNotIn(NEX, m.deleted)

    def test_alternatives(self) -> None:
        patch, nex, tap, big = R.build(alt=lambda n: R.big_build(n, ((0x2300, 0x66),)))
        for keys, name in ((["2", "enter"], "Enhanced"), (["2", "2", "enter"], "Orig. pace"), (["2", "2", "2", "enter"], None)):
            with self.subTest(keys=keys):
                m, failed, message = self.go(keys, patch=patch)
                self.assertFalse(failed, message)
                self.assertEqual(m.clean(), [])
                self.assertEqual(bytes(m.written[NEX]), nxc.apply(patch, game=tap, colours=name))
        m, failed, message = self.go(["2", "2", "enter"], patch=patch)
        self.assertIn(T.row("2", "Enhanced colours", "[Orig. pace]"), m.screens[-2])
        m, failed, message = self.go(["2", "enter"], patch=patch, total_pages=96)
        self.assertIn(T.row("2", "Enhanced colours", "[N/A]"), m.screens[-2])
        self.assertEqual(bytes(m.written[NEX]), nex)

    def test_the_loader_before_set3(self) -> None:
        binary, symbols = old_loader("ea2a22f")
        m = self.machine({"patch.nxc": self.patch, "game.tap": self.tap}, keys=["3", "enter"], binary=binary, symbols=symbols)
        failed, message = m.run('"patch.nxc"')
        self.assertFalse(failed, message)
        self.assertNotIn("Enhanced", m.screens[1])
        self.assertEqual(bytes(m.written[NEX]), self.nex)

    def test_controls(self) -> None:
        # The added banks not made from zeros: the build is refused (no source) and nothing is written.
        binary, symbols = H.assemble([("""        call    big_has                     ; a bank the chosen SET3 adds: from zeros
        jr      nz,.ok
""", "")])
        m = self.machine({"patch.nxc": self.patch, "game.tap": self.tap}, keys=["3", "enter"], binary=binary, symbols=symbols, total_pages=224)
        failed, message = m.run('"patch.nxc"')
        self.assertTrue(failed)
        self.assertNotIn(NEX, m.written)
        # The length not grown: the output fails its check and is deleted.
        binary, symbols = H.assemble([("""        ld      hl,want+4
        ld      de,work32
        call    add32
""", "")])
        m = self.machine({"patch.nxc": self.patch, "game.tap": self.tap}, keys=["3", "enter"], binary=binary, symbols=symbols, total_pages=224)
        failed, message = m.run('"patch.nxc"')
        self.assertTrue(failed)
        self.assertEqual(m.clean(), [])
        # The memory never asked: on 1MB the line is offered and the build refused only at ENTER.
        binary, symbols = H.assemble([("""        ld      a,1
        ld      (big_off),a
""", "")])
        m = self.machine({"patch.nxc": self.patch, "game.tap": self.tap}, keys=["3", "enter"], binary=binary, symbols=symbols, total_pages=96)
        failed, message = m.run('"patch.nxc"')
        self.assertTrue(failed)
        self.assertIn("RAM", message)

    def test_controls_with_another_set(self) -> None:
        # The other set's CRC taken in as without the SET3, or the SET3's own counted however many others there are: the
        # output fails its check and is deleted. Another set's chunk let into a bank the SET3 adds: made, then deleted.
        def run(binary, symbols, keys, patch):
            m = self.machine({"patch.nxc": patch, "game.tap": self.tap}, keys=keys, binary=binary, symbols=symbols)
            failed, message = m.run('"patch.nxc"')
            return m, failed, message
        for old, new in (("""        ld      ix,big_term                 ; with a SET3 chosen, its table's term
        call    big_call
""", ""), ("""        bit     0,c
        ret     nz
""", "        ret\n")):
            binary, symbols = H.assemble([(old, new)])
            m, failed, message = run(binary, symbols, ["2", "3", "enter"], self.patch2)
            self.assertTrue(failed)
            self.assertEqual(message, "Rebuild failed: patch damaged")
            self.assertEqual(m.clean(), [])
            self.assertIn(NEX, m.deleted)
            m, failed, message = run(binary, symbols, ["2", "enter"], self.patch2)
            self.assertEqual(bytes(m.written[NEX]), self.big2)
        deutsch = next(e for e in nxc.sets(self.patch2) if e["name"] == b"Deutsch")["stream"]

        def added_bank(bl, st):
            for b in bl:
                if b[0] == nxc.SET_TAG:
                    chunk = added_chunk()
                    stream = nxc.set_use(st, deutsch, R.ADDED[0])(nxc.zx0(chunk))
                    b[1] += bytes((R.ADDED[0],)) + len(stream).to_bytes(2, "little") + stream
        binary, symbols = H.assemble([("""        call    big_has
        jr      z,.yes
""", "        jr      .yes\n")])
        m, failed, message = run(binary, symbols, ["2", "3", "enter"], T.rekey(self.patch2, self.tap, added_bank))
        self.assertTrue(failed)
        self.assertEqual(message, "Rebuild failed: patch damaged")       # not refused as damage: made, and its CRC wrong
        self.assertIn(NEX, m.deleted)


def published_games() -> dict[str, tuple[bytes, str]]:
    """{published patch with a SET3: (its game, the name it is under)} for the games found through NXC_GAMES: a folder,
    searched for .z80, .tap and .tzx files in any case, or a file of paths, one per line. None of them is in this repository."""
    import glob
    import hashlib
    from pathlib import Path
    spec = os.environ.get("NXC_GAMES")
    if not spec:
        return {}
    p = Path(spec)
    files = sorted(p.rglob("*")) if p.is_dir() else [Path(line.strip()) for line in p.read_text().splitlines() if line.strip()]
    files = [x for x in files if x.suffix.lower() in (".z80", ".tap", ".tzx")]      # the loader takes no .sna
    wanted = {}
    for path in sorted(glob.glob(str(T.ROOT / "patches" / "*" / "*.nxc"))):
        f = Path(path).read_bytes()
        if nxc.big_offered(f):
            for e in nxc.targets(f):
                md5 = dict(l.split("=", 1) for l in e["text"].decode("latin-1").splitlines() if "=" in l).get("md5")
                if md5 and len(e["files"]) == 1:
                    wanted.setdefault((e["length"], md5), []).append((path, e["file"]))
    out = {}
    for path in files:
        try:
            size = path.stat().st_size
        except OSError:
            continue
        if any(k[0] == size for k in wanted):
            data = path.read_bytes()
            for patch, name in wanted.get((size, hashlib.md5(data).hexdigest()), []):
                out.setdefault(patch, (data, name))
    return out


@T.needs_tools
class Published(T.Base):
    """Every published patch with a SET3 whose game is to hand (NXC_GAMES): each of its options with each toggle, with
    the other kind's sets, and with its first trainer, each what nxc.py makes with 2MB. Counts only."""

    def test_each_set3_with_each_toggle(self) -> None:
        import itertools
        games = published_games()
        if not games:
            self.skipTest("no games to hand: set NXC_GAMES to a folder holding them")
        runs = 0
        for path, (game, name) in sorted(games.items()):
            f = open(path, "rb").read()
            lines = nxc.menu_lines(f, 111)
            axes = [[(i, s) for s in range(len(l[3]) + 1)] if l[0] == 2 else [(i, 0), (i, 1)] for i, l in enumerate(lines) if l[0] >= 2]
            trainer = next((i for i, l in enumerate(lines) if l[0] == 0), None)
            for states in itertools.product(*axes):
                for lives in (False, True) if trainer is not None else (False,):
                    on = {i: s for i, s in states if s}
                    keys = [str((trainer + 1) % 10)] if lives else []
                    kw = dict(toggles=[], chosen=[1] if lives else [])
                    for i, s in sorted(on.items()):
                        keys += [str((i + 1) % 10)] * (s if lines[i][0] == 2 else 1)
                        if lines[i][0] == 2:
                            kw["colours" if lines[i][2] == "colours" else "language"] = lines[i][3][s - 1]["name"].decode()
                        else:
                            kw["toggles"].append(lines[i][1])
                    try:
                        nxc.menu_presets(f, ram_top=111, **kw)       # one the menu can be set to: its limit and rules
                    except nxc.Wrong:
                        continue
                    with self.subTest(path=os.path.basename(path), keys=keys):
                        m = self.machine({"patch.nxc": f, name: game}, keys=keys + ["enter"])
                        for address in (0x5C8D, 0x5C48):        # build_screen sets ATTR_P and BORDCR, as its own tests allow
                            m.m.unmark_addr(address, m.m.WRITE_MARK)
                        failed, message = m.run('"patch.nxc"', limit_seconds=300)
                        self.assertFalse(failed, message)
                        if (m.m.memory[0x5C8D], m.m.memory[0x5C48]) == (7, 7):
                            host = bytearray(m.host_hash[H.HOST_MMU[2]])
                            host[0x5C8D - 0x4000] = host[0x5C48 - 0x4000] = 7
                            m.host_hash[H.HOST_MMU[2]] = bytes(host)
                        self.assertEqual(m.clean(), [])
                        self.assertEqual(bytes(m.written[NEX]), nxc.apply_enter(f, game, ram_top=111, **kw))
                        runs += 1
        print(f"\nPublished patches with a SET3: {runs} combinations byte for byte, {len(games)} patches", flush=True)


if __name__ == "__main__":
    unittest.main()
