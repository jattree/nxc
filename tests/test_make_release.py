"""tools/make_release.py: the folder and zip a player copies to the card, with INSTALL.NEX (which carries the two files
it installs, the nxc folder's README and the ident), README-INSTALL.txt, every published patch and the two lists, and
never a game file."""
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
import zlib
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
        """INSTALL.NEX, README-INSTALL.txt, the two lists and the patch folders: nothing else."""
        release = self.build()
        got = files(release)
        self.assertEqual(release.name, "nxc-install")
        self.assertEqual(got["INSTALL.NEX"], (ROOT / "firmware" / "INSTALL.NEX").read_bytes())
        carried = make_release.tail_files(got["INSTALL.NEX"])
        self.assertEqual(carried["dot/NXCLOAD"], (ROOT / "sdcard" / "dot" / "NEXCLASH").read_bytes())
        self.assertEqual(carried["nextzxos/NXCHAND.BAS"], (ROOT / "sdcard" / "nextzxos" / "NXCHAND.BAS").read_bytes())
        self.assertEqual(carried["nxc/README.txt"], (ROOT / "sdcard" / "nxc" / "README.txt").read_bytes())
        rows = manifest_rows(ROOT / "patches")
        self.assertTrue(rows)
        for row in rows:
            nxc = (ROOT / "patches" / row[0])
            self.assertEqual(got["nxc/" + row[0]], nxc.read_bytes())
            self.assertEqual(got["nxc/" + row[0][:-4] + ".nfo"], nxc.with_suffix(".nfo").read_bytes())
        self.assertEqual(sorted(k for k in got if "/" not in k),
                         ["INSTALL.NEX", "KNOWN.TXT", "README-INSTALL.txt", "RELEASE.TXT"])
        self.assertEqual(sorted(p.name for p in release.iterdir() if p.is_dir()), ["nxc"])
        self.assertFalse([k for k in got if k.startswith("nxc/") and k.count("/") != 2 and
                          not k.startswith("nxc/_games/SHOW/")])                       # only patch folders, and clips
        show = [k for k in got if k.startswith("nxc/_games/SHOW")]                  # and the launcher's clips
        self.assertEqual(len(got), 4 + 1 + 2 * len(rows) + len(show))              # and the games index
        self.assertEqual(sorted(p.name for p in (ROOT / "patches").glob("*/*.nxc")),
                         sorted(Path(k).name for k in got if k.endswith(".nxc")))
        self.assertFalse([k for k in got if k.lower().endswith(GAME_TYPES) and k != "INSTALL.NEX"])

    def test_the_games_index(self):
        """nxc/_games/GAMES.TXT: a line for each patch, by title, with what the launcher shows and the files it needs."""
        release = self.build(make_zip=False)
        lines = (release / "nxc" / "_games" / "GAMES.TXT").read_bytes().split(b"\r\n")
        self.assertEqual(lines[0], b"NXC games 1")
        rows = [x.decode("ascii").split("\t") for x in lines[1:-1]]
        self.assertEqual(len(rows), len(manifest_rows(ROOT / "patches")))
        self.assertEqual([r[0].lower() for r in rows], sorted(r[0].lower() for r in rows))
        stock = next(r for r in rows if r[0] == "3D Stock Car Championship")
        self.assertEqual(stock[1:], ["3D Stock Car Championship (1988)(Firebird Software)",
                                     "3D Stock Car Championship (1988)(Firebird Software).nxc", "Ace Software, 1988",
                                     stock[4], "nex", "EB", "3",
                                     "3D Stock Car Championship (1988)(Firebird Software).z80*41412"])
        for r in rows:
            self.assertTrue((release / "nxc" / r[1] / r[2]).is_file(), r[2])

    def test_the_release_list(self):
        release = self.build(make_zip=False, date="2026-11-29")
        lines = (release / "RELEASE.TXT").read_bytes().split(b"\r\n")
        self.assertEqual(lines[-1], b"")
        head, body = lines[0].decode(), lines[1:-1]
        self.assertRegex(head, r"^NXC release 2026-11-29 [0-9a-f]{7}$")
        self.assertEqual(head.split()[-1], hashlib.sha1(b"".join(x + b"\r\n" for x in body)).hexdigest()[:7])
        paths = []
        for line in body:
            crc, size, path = line.decode().split(" ", 2)
            data = make_release.release_file(str(release), path)     # (the first four: those INSTALL.NEX carries)
            self.assertEqual((int(crc, 16), int(size)), (zlib.crc32(data), len(data)), path)
            self.assertRegex(crc, r"^[0-9a-f]{8}$")
            paths.append(path)
        self.assertEqual(paths[:4], ["dot/NXCLOAD", "nextzxos/NXCHAND.BAS", "dot/NXC", "nxc/README.txt"])
        patches = [tuple(p.split("/")[1:]) for p in paths[4:]]
        self.assertEqual(patches, sorted(patches, key=lambda f: (f[0].lower(), f[1].lower())))
        self.assertEqual(sorted(paths[4:]), sorted(k for k in files(release) if k.startswith("nxc/")))
        again = self.out / "again"
        again.mkdir()
        other = Path(make_release.build(str(again), say=lambda s: None, make_zip=False, date="2026-11-29"))
        self.assertEqual((other / "RELEASE.TXT").read_bytes(), (release / "RELEASE.TXT").read_bytes())

    def test_known_holds_the_earlier_releases(self):
        release = self.build(make_zip=False)
        lines = (release / "KNOWN.TXT").read_bytes().split(b"\r\n")
        self.assertEqual(lines[0], b"NXC known")
        known = {make_release.parse_line(x + b"\r\n") for x in lines[1:-1]}
        now = {make_release.parse_line(x + b"\r\n") for x in (release / "RELEASE.TXT").read_bytes().split(b"\r\n")[1:-1]}
        self.assertFalse(known & now)
        history = make_release.history()
        self.assertEqual(known, history - now)
        self.assertTrue(all(p.startswith("nxc/") and p.endswith((".nxc", ".nfo", "README.txt")) for p, _, _ in known))
        # every earlier form of a patch this release still has is there: its CRC differs, its path does not
        current = {p for p, _, _ in now}
        self.assertTrue(any(p in current for p, _, _ in known))
        self.assertEqual(make_release.history(str(self.out)), set())          # (not a repository: none)

    def test_the_ident_is_in_install_nex(self):
        release = self.build(make_zip=False)
        carried = make_release.tail_files((release / "INSTALL.NEX").read_bytes())
        for name in ("IDENT.GIN", "IDENT.GMS"):
            self.assertEqual(carried["fogjaw/" + name], (ROOT / "firmware" / "fogjaw" / name).read_bytes())
        self.assertEqual(carried["fogjaw/IDENT.GIN"][:2], b"GN")
        self.assertEqual(carried["fogjaw/IDENT.GMS"][:2], b"GM")
        self.assertFalse((release / "fogjaw").exists())

    def test_refuses_an_install_nex_that_carries_other_files(self):
        """One assembled before sdcard/ or the ident last changed: the release would put old files on the card."""
        root = self.out / "repo"
        for part in ("firmware/INSTALL.NEX", "firmware/fogjaw/IDENT.GIN", "firmware/fogjaw/IDENT.GMS",
                     "sdcard/dot/NEXCLASH", "sdcard/nextzxos/NXCHAND.BAS", "sdcard/nxc/README.txt"):
            (root / part).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / part, root / part)
        (root / "sdcard" / "dot" / "NEXCLASH").write_bytes(b"a newer loader")
        with self.assertRaisesRegex(make_release.Refused, "does not carry dot/NXCLOAD"):
            self.build(root=str(root), patches=str(self.fake_patches()), with_history=False)

    def test_a_release_folder_of_the_older_kind(self):
        """Before INSTALL.NEX carried them, a release folder held the loader, its hand-off and the README itself: a
        file there is the one read, and an INSTALL.NEX with no tail carries nothing."""
        old = self.out / "old"
        (old / "dot").mkdir(parents=True)
        (old / "dot" / "NEXCLASH").write_bytes(b"an older loader")
        nex = (ROOT / "firmware" / "INSTALL.NEX").read_bytes()
        (old / "INSTALL.NEX").write_bytes(nex[:512 + 2 * 16384])
        self.assertEqual(make_release.tail_files((old / "INSTALL.NEX").read_bytes()), {})
        self.assertEqual(make_release.release_file(str(old), "dot/NEXCLASH"), b"an older loader")
        self.assertIsNone(make_release.release_file(str(old), "nextzxos/NXCHAND.BAS"))
        (old / "INSTALL.NEX").write_bytes(nex)
        self.assertEqual(make_release.release_file(str(old), "nextzxos/NXCHAND.BAS"),
                         (ROOT / "sdcard" / "nextzxos" / "NXCHAND.BAS").read_bytes())
        self.assertIsNone(make_release.release_file(str(old), "fogjaw/IDENT.GIN"))      # not a file for the card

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
                          "nxc/Game Two (1985)(Y)[128K]/Game Two [a2].nxc", "nxc/_games/GAMES.TXT"])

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

    def test_refuses_a_name_too_long_for_nextzxos(self):
        """NextZXOS takes no whole name over 193 characters in one call, and a release folder is at c:/nxc-install:
        the longest that fits is built, one more character is refused before anything is written (issue 65)."""
        folder = "Long (1986)(Z)"
        fits = make_release.NEXT_NAME_MAX - len("c:/nxc-install/nxc/%s/.nxc" % folder)
        for extra, built in ((0, True), (1, False)):
            with self.subTest(extra=extra):
                patches = self.fake_patches()
                name = "L" * (fits + extra) + ".nxc"
                (patches / folder).mkdir()
                (patches / folder / name).write_bytes(b"long")
                (patches / folder / (name[:-4] + ".nfo")).write_bytes(b"nfo long")
                with (patches / "manifest.tsv").open("a") as g:
                    g.write(f"{folder}/{name}\tTitle\tGame.z80\t{hashlib.md5(b'long').hexdigest()}\n")
                if built:
                    release = self.build(patches=str(patches), make_zip=False)
                    self.assertEqual(len("c:/nxc-install/nxc/%s/%s" % (folder, name)), make_release.NEXT_NAME_MAX)
                    self.assertEqual((release / "nxc" / folder / name).read_bytes(), b"long")
                    shutil.rmtree(release)
                else:
                    with self.assertRaisesRegex(make_release.Refused, "over 193 characters.*the longest 194: "
                                                "c:/nxc-install/nxc/Long"):
                        self.build(patches=str(patches))
                    self.assertFalse((self.out / "nxc-install").exists())
                shutil.rmtree(patches)

    def test_every_published_file_fits_nextzxos(self):
        """The catalogue as it is: no file of the release is over the limit from c:/nxc-install."""
        rows = manifest_rows(ROOT / "patches")
        names = ["c:/nxc-install/nxc/" + row[0][:-4] + ext for row in rows for ext in make_release.PATCH_TYPES]
        self.assertLessEqual(max(map(len, names)), make_release.NEXT_NAME_MAX, max(names, key=len))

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


class Show(unittest.TestCase):
    """The launcher's clips: in every release by default, from show/, listed in RELEASE.TXT; --no-show leaves them out;
    anything but clip files in show/ stops the build."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR"))
        self.out = Path(self.dir.name)
        sys.path.insert(0, str(ROOT / "tools"))
        import show_pack
        self.S = show_pack
        folder, name = manifest_rows(ROOT / "patches")[0][0].split("/")
        src = self.out / "src"
        src.mkdir()
        import json
        (src / "show.json").write_text(json.dumps({"folder": folder, "patch": name, "type": "reel", "frames": 3,
                                                   "width": 8, "height": 6}))
        for i in range(3):
            show_pack.png_of_frame(str(src / ("%04d.png" % i)), bytes([0x1C] * (8 * i) + [0x02] * (48 - 8 * i)), 8, 6)
        self.show = self.out / "show"
        show_pack.encode_sources([str(src)], str(self.show), say=lambda *a: None)
        self.folder, self.patch = folder, name

    def tearDown(self):
        self.dir.cleanup()

    def build(self, **kw) -> Path:
        return Path(make_release.build(str(self.out / "rel"), say=lambda s: None, show_dir=str(self.show), **kw))

    def test_in_the_release_and_its_list(self):
        release = self.build()
        games = release / "nxc" / "_games"
        clip = "SHOW/%s/%s.PAK" % (self.S.letter_of(self.folder), self.S.file_name(self.folder, self.patch))
        self.assertEqual(sorted(str(p.relative_to(games)) for p in games.rglob("*") if p.is_file()),
                         ["GAMES.TXT", "SHOW.IDX", clip])
        listed = {p: (c, size) for p, c, size in make_release.read_list(str(release / "RELEASE.TXT"))[1]}
        for name in ("SHOW.IDX", clip):
            data = (games / name).read_bytes()
            self.assertEqual(listed["nxc/_games/" + name], (zlib.crc32(data), len(data)))
        with zipfile.ZipFile(str(self.out / "rel" / "nxc-install.zip")) as z:
            self.assertIn("nxc-install/nxc/_games/SHOW.IDX", z.namelist())
        head, table, entries, files = self.S.read_pack(str(games), (games / "GAMES.TXT").read_bytes())
        self.assertEqual(len(entries), 1)
        self.assertEqual(len(self.S.decode_entry(files[clip], entries[0])), entries[0]["frames"])

    def test_no_show(self):
        release = self.build(make_zip=False, show=False)
        self.assertEqual([p.name for p in (release / "nxc" / "_games").iterdir()], ["GAMES.TXT"])

    def test_only_clip_files(self):
        (self.show / self.folder / "game.z80").write_bytes(b"\0" * 40)
        with self.assertRaises(make_release.Refused):
            self.build(make_zip=False)


if __name__ == "__main__":
    unittest.main()
