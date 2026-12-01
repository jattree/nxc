"""The .NEXCLASH dot command on the Z80 harness with the published R-Type tape patch (1.2) and the player's own dumps: a
plain tape, a Speedlock tape (byte maps) and a two-tape set each give the .nex nxc.apply gives, the one the patch's INF1
names; every one of its 7 targets, with every choice of its 4 toggles the menu allows (Music and AY effects, no music never
together) and with the trainers, gives what nxc.apply gives; a dump the patch's REJ1 names is refused with its message. The dumps are game data, never in this repository:
they are found by MD5 under NXC_REFERENCE, and the test is skipped without them. Needs the zx0 compressor (NXC_ZX0_DIR)."""
from __future__ import annotations

import glob
import hashlib
import itertools
import unittest
from pathlib import Path

import test_nexclash_dot as T

nxc = T.nxc
PATCH = T.ROOT / "patches" / "R-Type (1988)(Electric Dreams Software)" / "R-Type (1988)(Electric Dreams Software).nxc"
DUMPS = {
    "plain": ["2d1e17efa08a303dc4bb783278f8cfd9"],                                         # [a2].tap
    "speedlock": ["2096d83692994086a98e1e5856c477ff"],                                     # Electric Dreams .tzx, byte maps
    "set": ["9d87b903a12ebea32b575494ae1e275e", "123545eb9a7cce74379add94c06fe5e7"],      # MCM side A + side B
    "known bad": ["6c73a1d254e1a9509047e460ea69d87f"],                                     # [h Paco]: level 8 damaged
}


def target_md5s(patch: bytes) -> list[list[str]]:
    """Each target's files' MD5s, in order, from its TGT1."""
    out = []
    for t in nxc.targets(patch):
        lines = dict(l.partition(b"=")[::2] for l in t["text"].split(b"\n") if b"=" in l)
        out.append([lines[b"md5"].decode()] + [lines[b"md5_%d" % k].decode() for k in range(2, len(t["files"]) + 1)])
    return out


def find() -> dict[str, Path]:
    wanted = {m for ms in DUMPS.values() for m in ms} | {m for ms in target_md5s(PATCH.read_bytes()) for m in ms}
    found: dict[str, Path] = {}
    for pattern in ("*.tap", "*.tzx"):
        for path in glob.glob(str(T.REFERENCE / "**" / pattern), recursive=True):
            p = Path(path)
            if p.stat().st_size > 200000:
                continue
            md5 = hashlib.md5(p.read_bytes()).hexdigest()
            if md5 in wanted:
                found.setdefault(md5, p)
    return found


@T.needs_tools
@unittest.skipUnless(T.ZX0_TOOL.exists(), "the zx0 compressor is missing: set NXC_ZX0_DIR")
@unittest.skipUnless(PATCH.exists(), "the R-Type patch is not here")
class RType(T.Base):
    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.found = find()
        cls.targets = target_md5s(PATCH.read_bytes())
        if not all(m in cls.found for ms in list(DUMPS.values()) + cls.targets for m in ms):
            raise unittest.SkipTest("the R-Type dumps are not under NXC_REFERENCE")
        cls.patch = PATCH.read_bytes()
        cls.want = T.text_of(cls.patch, b"INF1")["nex_md5"]

    def files(self, case):
        paths = [self.found[m] for m in (DUMPS[case] if isinstance(case, str) else case)]
        return {p.name.lower(): p.read_bytes() for p in paths}, paths

    def run_case(self, case, keys=("enter",)):
        files, paths = self.files(case)
        m = self.machine({"patch.nxc": self.patch, **files}, keys=keys)
        for address in (0x5C8D, 0x5C48):                    # ATTR_P and BORDCR: the loading screen at ENTER (SCR1) sets them
            m.m.unmark_addr(address, m.m.WRITE_MARK)
        failed, message = m.run('"patch.nxc"', limit_seconds=900)
        return m, failed, message, paths

    def test_each_kind_of_target_builds_the_patch_s_nex(self) -> None:
        for case in ("plain", "speedlock", "set"):
            with self.subTest(case):
                m, failed, message, paths = self.run_case(case)
                self.assertFalse(failed, message)
                if case == "set":                                   # a set's screen is not shown before its check
                    self.assertEqual(m.clean(), [])
                else:
                    self.assertEqual(m.clean(), ["the caller's page 10 changed"])     # those two, as test_nexclash_build_screen
                    self.assertEqual((m.m.memory[0x5C8D], m.m.memory[0x5C48]), (7, 7))
                got = bytes(m.written[T.NEX])
                if len(paths) == 1:
                    game = paths[0].read_bytes()
                else:
                    game = nxc.FileSet([p.read_bytes() for p in paths], [nxc.kind_of_name(str(p)) for p in paths])
                bare = nxc.apply(self.patch, game=game)
                self.assertEqual(got, nxc.apply_enter(self.patch, game))           # packed, since 26.12.04, its stub in
                self.assertEqual(got[139], 11)                                     # bank 11, which the build does not list
                self.assertLess(len(got), len(bare))
                self.assertEqual(hashlib.md5(bare).hexdigest(), self.want)

    def game(self, paths):
        if len(paths) == 1:
            return paths[0].read_bytes()
        return nxc.FileSet([p.read_bytes() for p in paths], [nxc.kind_of_name(str(p)) for p in paths])

    def test_every_target_with_every_choice_the_menu_allows(self) -> None:
        # menu keys: 1-4 the trainers, 5 the clash fix, 6 Advanced intro screen, 7 Music, 8 AY effects, no music, 9 Kempston mouse
        keys = {"Advanced intro screen": "6", "Music": "7", "AY effects, no music": "8", "Kempston mouse": "9"}
        self.assertEqual([n for n, _ in nxc.toggles_of(self.patch)], list(keys))
        choices = [on for k in range(5) for on in itertools.combinations(keys, k)
                   if not ("Music" in on and "AY effects, no music" in on)]
        self.assertEqual(len(choices), 12)
        for md5s in self.targets:
            for on in choices:
                with self.subTest(target=md5s[0], on=on):
                    m, failed, message, paths = self.run_case(md5s, keys=[keys[n] for n in on] + ["enter"])
                    self.assertFalse(failed, message)
                    menu = next(x for x in m.screens if "OPTIONS" in x).splitlines()
                    for n, k in keys.items():
                        self.assertIn(T.row(k, n, "[OFF]"), menu)
                    self.assertEqual(bytes(m.written[T.NEX]), nxc.apply(self.patch, game=self.game(paths), toggles=list(on)))

    def test_the_two_sounds_turn_each_other_off_and_the_trainers_go_with_them(self) -> None:
        for keys, on in ((["7", "8", "9", "6"], ["AY effects, no music", "Kempston mouse", "Advanced intro screen"]),
                         (["8", "7", "9"], ["Music", "Kempston mouse"])):
            with self.subTest(keys=keys):
                m, failed, message, paths = self.run_case(self.targets[0], keys=keys + ["1", "2", "3", "4", "enter"])
                self.assertIn("Also off: " + ("Music" if keys[0] == "7" else "AY effects, no music"), m.screens[3])   # as the second key comes
                self.assertFalse(failed, message)
                want = nxc.apply(self.patch, game=self.game(paths), toggles=on, chosen=["1", "2", "3", "4"])
                self.assertEqual(bytes(m.written[T.NEX]), want)

    def test_a_known_bad_dump_is_refused_with_its_reason(self) -> None:
        m, failed, message, paths = self.run_case("known bad")
        self.assert_refused(m, failed, message, "This dump is known not to work")
        said = nxc.reject_for(self.patch, paths[0].read_bytes())
        said = said.decode() if isinstance(said, bytes) else said
        printed = m.printed.decode("latin-1")
        self.assertIn(said[:32], printed)
        self.assertIn(said[32:], printed)


if __name__ == "__main__":
    import unittest as u
    u.main()
