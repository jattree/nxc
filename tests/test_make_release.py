"""tools/make_release.py: the folder and zip a player copies to the card, with INSTALL.NEX, the two files it installs,
README-INSTALL.txt and every published patch, and never a game file."""
from __future__ import annotations

import contextlib
import hashlib
import io
import os
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "tools"))
import make_release  # noqa: E402

GAME_TYPES = (".z80", ".sna", ".tap", ".tzx", ".rzx", ".nex", ".scr", ".dsk", ".trd")


def manifest_rows(patches: Path) -> list[list[str]]:
    lines = (patches / "manifest.tsv").read_text().splitlines()[1:]
    return [line.split("\t") for line in lines if line.strip()]


def files(folder: Path) -> dict[str, bytes]:
    return {str(p.relative_to(folder)).replace(os.sep, "/"): p.read_bytes() for p in sorted(folder.rglob("*"))
            if p.is_file()}


class Release(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR"))
        self.out = Path(self.dir.name)

    def tearDown(self):
        self.dir.cleanup()

    def build(self, **kw) -> Path:
        return Path(make_release.build(str(self.out), say=lambda s: None, **kw))

    def fake_patches(self) -> Path:
        """A patches folder of two published patches, with a game file and an unlisted patch beside them."""
        p = self.out / "patches"
        (p / "Game One (1984)(X)").mkdir(parents=True)
        (p / "Game Two (1985)(Y)[128K]").mkdir(parents=True)
        rows = []
        for folder, name, data in (("Game One (1984)(X)", "Game One.nxc", b"one"),
                                   ("Game Two (1985)(Y)[128K]", "Game Two [a2].nxc", b"two")):
            (p / folder / name).write_bytes(data)
            (p / folder / (name[:-4] + ".nfo")).write_bytes(b"nfo " + data)
            rows.append(f"{folder}/{name}\tTitle\tGame.z80\t{hashlib.md5(data).hexdigest()}")
        (p / "Game One (1984)(X)" / "Game One.z80").write_bytes(b"a player's own game")
        (p / "Game One (1984)(X)" / "Unlisted.nxc").write_bytes(b"not published")
        (p / "manifest.tsv").write_text("patch\ttitle\tgame file (target)\tpatch md5\n" + "\n".join(rows) + "\n")
        return p

    def test_the_release(self):
        release = self.build()
        got = files(release)
        self.assertEqual(release.name, "nxc-install")
        self.assertEqual(got["INSTALL.NEX"], (ROOT / "firmware" / "INSTALL.NEX").read_bytes())
        self.assertEqual(got["dot/NEXCLASH"], (ROOT / "sdcard" / "dot" / "NEXCLASH").read_bytes())
        self.assertEqual(got["nextzxos/NXCHAND.BAS"], (ROOT / "sdcard" / "nextzxos" / "NXCHAND.BAS").read_bytes())
        self.assertEqual(got["nxc/README.txt"], (ROOT / "sdcard" / "nxc" / "README.txt").read_bytes())
        rows = manifest_rows(ROOT / "patches")
        self.assertTrue(rows)
        for row in rows:
            nxc = (ROOT / "patches" / row[0])
            self.assertEqual(got["nxc/" + row[0]], nxc.read_bytes())
            self.assertEqual(got["nxc/" + row[0][:-4] + ".nfo"], nxc.with_suffix(".nfo").read_bytes())
        self.assertEqual(len(got), 5 + 2 * len(rows))
        self.assertEqual(sorted(p.name for p in (ROOT / "patches").glob("*/*.nxc")),
                         sorted(Path(k).name for k in got if k.endswith(".nxc")))
        self.assertFalse([k for k in got if k.lower().endswith(GAME_TYPES) and k != "INSTALL.NEX"])

    def test_the_zip_holds_the_folder(self):
        release = self.build()
        with zipfile.ZipFile(self.out / "nxc-install.zip") as z:
            zipped = {n: z.read(n) for n in z.namelist()}
        self.assertEqual(zipped, {"nxc-install/" + k: v for k, v in files(release).items()})

    def test_the_readme_says_what_to_do(self):
        text = (self.build(make_zip=False) / "README-INSTALL.txt").read_bytes()
        self.assertTrue(text.isascii())
        self.assertNotIn(b"\r\r", text)
        lines = text.split(b"\r\n")
        self.assertFalse([line for line in lines if b"\n" in line or len(line) > 78])
        words = b" ".join(text.split())
        for phrase in (b"Copy this whole folder, nxc-install, to the top of your Next's SD card",
                       b"open the Browser, go into nxc-install and choose INSTALL.NEX",
                       b"No game files are included, ever", b"your own copy of each game beside its .nxc",
                       b"Open INSTALL.NEX again: it puts the line back"):
            self.assertIn(phrase, words)

    def test_only_published_patches_and_never_a_game(self):
        release = self.build(patches=str(self.fake_patches()), make_zip=False)
        self.assertEqual(sorted(k for k in files(release) if k.startswith("nxc/")),
                         ["nxc/Game One (1984)(X)/Game One.nfo", "nxc/Game One (1984)(X)/Game One.nxc",
                          "nxc/Game Two (1985)(Y)[128K]/Game Two [a2].nfo",
                          "nxc/Game Two (1985)(Y)[128K]/Game Two [a2].nxc", "nxc/README.txt"])

    def test_refuses_a_patch_that_is_not_the_published_one(self):
        patches = self.fake_patches()
        (patches / "Game One (1984)(X)" / "Game One.nxc").write_bytes(b"changed")
        with self.assertRaisesRegex(make_release.Refused, "MD5"):
            self.build(patches=str(patches))
        self.assertFalse((self.out / "nxc-install").exists())

    def test_refuses_a_patch_without_its_nfo(self):
        patches = self.fake_patches()
        (patches / "Game Two (1985)(Y)[128K]" / "Game Two [a2].nfo").unlink()
        with self.assertRaisesRegex(make_release.Refused, "no .nfo"):
            self.build(patches=str(patches))

    def test_a_release_is_replaced_but_nothing_else(self):
        self.build(make_zip=False)
        (self.out / "nxc-install" / "stray.z80").write_bytes(b"x")
        release = self.build(make_zip=False)
        self.assertNotIn("stray.z80", files(release))
        other = self.out / "mine"
        other.mkdir()
        (other / "keep.txt").write_bytes(b"keep")
        with self.assertRaisesRegex(make_release.Refused, "not a release"):
            self.build(name="mine")
        self.assertEqual((other / "keep.txt").read_bytes(), b"keep")

    def test_the_command_line(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(make_release.main([str(self.out / "out"), "--no-zip"]), 0)
        self.assertTrue((self.out / "out" / "nxc-install" / "INSTALL.NEX").is_file())
        self.assertFalse((self.out / "out" / "nxc-install.zip").exists())


if __name__ == "__main__":
    unittest.main()
