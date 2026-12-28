"""INSTALL.NEX's progress line against the time a step really takes, on the Z80 harness with a card whose calls take
time (install_harness's card_cost: a card about as quick as the owner's KS3 was on 2026-12-01, which wrote 13.1 MB of
clips at about 44K a second, each call to open, close, look up or make a file or folder a thirtieth of a second).

UPDATE from a release whose clips nearly all changed, as 96bde72 to d979040 did (143 of 145 files written): the Clips
step counted files while copy_data added the bytes it wrote to the same count, so the bar was full and the line said
"a few seconds left" through nearly all of it. And INSTALL (Y) on a card with the game files already in their folders,
as a tester does from the full package: the patch folders' copy and the clips, the two long steps.

The rule for the line, from its first draw to its last: "working out the time left" until there is something to go
on; never "a few seconds left" while more than 10 s remain; and once a tenth of the step has gone, a time within 35%
or 10 s (whichever is more) of the time really left."""
from __future__ import annotations

import os
import random
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "tools"))
sys.path.insert(0, str(HERE))
import install_harness as ih  # noqa: E402
from test_install_nex import CFG, HAVE_ALL, REL, make_card  # noqa: E402
from test_install_jobs import PATCHES_A, PATCHES_B, known_lines, put_release  # noqa: E402

CALL = 1 / 30                   # a card call that is not a read or a write, in seconds
WRITE = 44_000                  # bytes a second written
READ = 400_000                  # bytes a second read
CHANGES = (0x9A, 0x9B, 0x9F, 0xA1, 0xA2, 0xA3, 0xA4, 0xA9, 0xAA, 0xAB, 0xAC, 0xAD, 0xAE, 0xAF, 0xB0)


def ks3_card(function: int, count: int) -> float:
    if function == 0x9E:
        return 0.004 + count / WRITE
    if function == 0x9D:
        return 0.002 + count / READ
    return CALL if function in CHANGES else 0.0


def clip_set(seed: int, keep: dict[str, bytes] | None = None, same: tuple[int, ...] = ()) -> dict[str, bytes]:
    """40 clip files of 20K to 280K at paths as a release has them (SHOW/L/8 hex digits.PAK), and SHOW.IDX. keep: an
    earlier set, whose files at the places in `same` are kept as they are; the rest of its paths get new contents of
    other lengths, and two new files come after."""
    rnd = random.Random(seed)
    names = sorted("_games/SHOW/%s/%08X.PAK" % (rnd.choice("0ABCDGJKMPRST"), rnd.getrandbits(32)) for _ in range(40))
    if keep:
        names = sorted(p for p in keep if p.endswith(".PAK"))
    out = {}
    for i, path in enumerate(names):
        if keep and i in same:
            out[path] = keep[path]
            continue
        size = rnd.randrange(20_000, 280_000)
        out[path] = bytes(rnd.getrandbits(8) for _ in range(64)) * (size // 64)
    if keep:
        for letter in "WY":
            out["_games/SHOW/%s/%08X.PAK" % (letter, rnd.getrandbits(32))] = bytes([seed]) * rnd.randrange(50_000, 150_000)
    out["_games/SHOW.IDX"] = bytes([seed]) * (1000 + 48 * len(names))
    return out


def seconds_said(text: str) -> float | None:
    m = re.fullmatch(r"about (?:(\d+) min)? ?(?:(\d+) s)? left", text)
    if not m:
        return None
    return int(m.group(1) or 0) * 60 + int(m.group(2) or 0)


def step_lines(machine: ih.InstallMachine, what: int) -> tuple[list[tuple[float, str]], float]:
    """The step's time lines as (seconds in, text), and its length in seconds."""
    lines = machine.progress_lines
    start = next(t for t, w, x in lines if x == "start" and w == what)
    end = next(t for t, w, x in lines if x == "end" and w == what and t >= start)
    said = [((t - start) / 28e6, x) for t, w, x in lines if w == what and start <= t <= end and x not in ("start", "end")]
    return said, (end - start) / 28e6


class Honest(unittest.TestCase):
    """What the line says, judged."""

    def judge(self, said: list[tuple[float, str]], length: float, step: str) -> None:
        self.assertGreater(length, 30, step)                    # (a step long enough to judge)
        self.assertTrue(said, step)
        self.assertEqual(said[0][1], "working out the time left", step)
        wrong = []
        for t, text in said:
            left = length - t
            if text == "a few seconds left" and left > 10:
                wrong.append("%.1f s in, %.1f s left: %r" % (t, left, text))
            secs = seconds_said(text)
            if secs is not None and t > length / 10 and abs(secs - left) > max(10, 0.35 * left):
                wrong.append("%.1f s in, %.1f s left: %r" % (t, left, text))
        self.assertEqual(wrong[:5], [], "%s: %d of %d lines wrong" % (step, len(wrong), len(said)))


@unittest.skipUnless(HAVE_ALL, "needs sjasmplus and the z80 package")
class Progress(Honest):
    nex = symbols = None

    @classmethod
    def setUpClass(cls):
        cls.nex, cls.symbols = ih.assemble()

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR"))
        self.base = Path(self.dir.name)

    def tearDown(self):
        self.dir.cleanup()

    def run_nex(self, root: Path, keys, **kw) -> ih.InstallMachine:
        machine = ih.InstallMachine(self.nex, self.symbols, ih.Card(root), keys=list(keys), **kw).run(600)
        self.assertEqual(machine.clean(), [])
        return machine

    def test_update_writing_nearly_every_clip(self):
        """96bde72 to d979040 on the owner's card, small: 38 of 40 clip files written over, 2 new, 2 the same."""
        root = self.base / "card"
        make_card(root, CFG, release=False)
        (root / "TMP").mkdir()
        clips_a = clip_set(1)
        put_release(root, {**PATCHES_A, **clips_a})
        self.run_nex(root, ["1", "y", "enter"])
        clips_b = clip_set(2, keep=clips_a, same=(9, 24))
        put_release(root, {**PATCHES_B, **clips_b}, known=known_lines(PATCHES_A))
        machine = self.run_nex(root, ["2", "enter"], card_cost=ks3_card, watch_progress=True)
        for path, data in clips_b.items():
            self.assertEqual(ih.Card(root).find("nxc/" + path).read_bytes(), data, path)
        said, length = step_lines(machine, self.symbols["l_clips"])
        self.judge(said, length, "UPDATE's Clips")

    def test_install_from_the_full_package(self):
        """INSTALL (Y) with the game files already on the card: the patch folders' copy, then the clips."""
        root = self.base / "card"
        make_card(root, CFG, release=False)
        (root / "TMP").mkdir()
        rnd = random.Random(3)
        patches = dict(PATCHES_A)
        for i in range(60):                     # games of a release's sizes: a patch and its .nfo a folder
            folder = "Game %02d (1986)(Somebody)" % i
            patches["%s/Game %02d.nxc" % (folder, i)] = bytes([i]) * rnd.randrange(20_000, 90_000)
            patches["%s/Game %02d.nfo" % (folder, i)] = b"title=Game %02d\r\n" % i
            game = root / "nxc" / folder
            game.mkdir(parents=True)
            (game / ("Game %02d.z80" % i)).write_bytes(bytes(49179))
        put_release(root, {**patches, **clip_set(4)})
        machine = self.run_nex(root, ["1", "y", "enter"], card_cost=ks3_card, watch_progress=True)
        for what, step in (("t_copying", "INSTALL's patch folders"), ("l_clips", "INSTALL's Clips")):
            said, length = step_lines(machine, self.symbols[what])
            self.judge(said, length, step)

    def test_update_to_a_release_that_changes_most_files(self):
        """UPDATE reads what the record lists and the release changes (the player may have edited it), then the
        release's own files, before it changes anything. In OverSpec with 240 patches that was 25 s behind a full bar
        and 63 s with nothing on the screen (2026-12-28): each has its bar, its file's name and an honest time. So has
        KNOWN.TXT, which grows with every release, read in between for the file the player edited."""
        root = self.base / "card"
        make_card(root, CFG, release=False)
        (root / "TMP").mkdir()
        rnd = random.Random(5)

        def games(version: int) -> dict[str, bytes]:
            out = {}
            for i in range(70):
                folder = "Game %02d (1986)(Somebody)" % i
                size = 20_000 + (i * 7919) % 90_000
                out["%s/Game %02d.nxc" % (folder, i)] = bytes([i, version]) * (size // 2)
                out["%s/Game %02d.nfo" % (folder, i)] = b"title=Game %02d\r\nversion=%d\r\n" % (i, version)
            return out
        first, clips = {**PATCHES_A, **games(1)}, clip_set(6)
        put_release(root, {**first, **clips})
        self.run_nex(root, ["1", "y", "enter"])
        edited = root / "nxc" / "Game 07 (1986)(Somebody)" / "Game 07.nxc"
        mine = b"mine" * (edited.stat().st_size // 4) + edited.read_bytes()[edited.stat().st_size // 4 * 4:]
        edited.write_bytes(mine)                                # (its length kept: only reading it tells)
        put_release(root, {**PATCHES_B, **games(2), **clip_set(7, keep=clips, same=(3, 30))},
                    known=known_lines(first) + known_lines({"Other %05d/Other.nxc" % i: b"%d" % i for i in range(20_000)}))
        machine = self.run_nex(root, ["2", "enter"], card_cost=ks3_card, watch_progress=True)
        for what, step in (("t_own_read", "the card's files"), ("t_known", "KNOWN.TXT"), ("t_preflight", "the new files")):
            start = next(t for t, w, x in machine.progress_lines if x == "start" and w == self.symbols[what])
            end = next(t for t, w, x in machine.progress_lines if x in ("start", "end") and t > start)
            said = [((t - start) / 28e6, x) for t, w, x in machine.progress_lines
                    if w == self.symbols[what] and start <= t <= end and x not in ("start", "end")]
            self.judge(said, (end - start) / 28e6, step)
        self.assertEqual(edited.read_bytes(), mine)             # the player's edit left alone
        self.assertEqual((root / "nxc" / "Game 08 (1986)(Somebody)" / "Game 08.nxc").read_bytes()[:2], bytes([8, 2]))


class Judge(Honest):
    """The judge itself, on lines like the owner's photo and like an honest line."""

    def test_the_owners_line_fails(self):
        said = [(t, "working out the time left" if t < 1 else "a few seconds left") for t in range(0, 300, 5)]
        with self.assertRaises(AssertionError):
            self.judge(said, 300, "the photo")

    def test_an_honest_line_passes(self):
        said = [(0, "working out the time left")] + [(t, "about %d min %d s left" % divmod((300 - t) // 10 * 10, 60))
                                                     for t in range(30, 300, 30)] + [(296, "a few seconds left")]
        said = [(t, x.replace("about 0 min ", "about ").replace(" 0 s left", " left")) for t, x in said]
        self.judge(said, 300, "honest")


if __name__ == "__main__":
    unittest.main()
