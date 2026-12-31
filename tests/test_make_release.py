"""tools/make_release.py: the folder and zip a player copies to the card, with INSTALL.NEX (which carries the two files
it installs, the nxc folder's README and the ident), README-INSTALL.txt, every published patch and the two lists, and
never a game file."""
from __future__ import annotations

import contextlib
import hashlib
import io
import os
import re
import shutil
import subprocess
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
import nxc_launcher  # noqa: E402
import pack_fixtures as P  # noqa: E402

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
        packs = [row for row in rows if make_release.pack_md5(row)]                 # and each picture pack
        for row in packs:
            self.assertEqual(got["nxc/" + row[0][:-4] + ".nxb"], (ROOT / "patches" / row[0]).with_suffix(".nxb").read_bytes())
        self.assertEqual(len(got), 4 + 1 + 2 * len(rows) + len(packs) + len(show))  # and the games index
        self.assertEqual(sorted(p.name for p in (ROOT / "patches").glob("*/*.nxc")),
                         sorted(Path(k).name for k in got if k.endswith(".nxc")))
        self.assertFalse([k for k in got if k.lower().endswith(GAME_TYPES) and k != "INSTALL.NEX"])

    def test_refuses_what_install_nex_does_not_hold(self):
        """As many files and folders as its tables (firmware/install.asm) hold, less room for the player's own."""
        L = make_release
        source = (ROOT / "firmware" / "install.asm").read_text()
        pages = lambda name: int(re.search(r"(?m)^%s +equ (\d+)" % name, source)[1])
        self.assertEqual((L.INSTALL_FILES, L.INSTALL_FOLDERS), (256 * pages("TAB_PAGES"), 256 * pages("F_PAGES")))
        line = lambda path, kind="c": "%s %08x 5 %s %s\r\n" % ("ab" * 32, 1, kind, path)
        head = "NXC files 1 2026-12-28 1234567\r\n"
        files = lambda n, folders: (head + "".join(line("nxc/F%d/g%d.nxc" % (i % folders, i)) for i in range(n))
                                    + line("INSTALL.NEX", "r")).encode()
        L.check_install(files(7168, 3072))
        with self.assertRaisesRegex(L.Refused, "7169 files, and it holds 8192"):
            L.check_install(files(7169, 3072))
        with self.assertRaisesRegex(L.Refused, "3073 folders, and it holds 4096"):
            L.check_install(files(7168, 3073))

    def test_refuses_games_the_launcher_would_not_list(self):
        """Every patch is one the launcher lists, with every file it accepts, and the clips' index one it reads."""
        L = make_release
        line = lambda i, accepts="g.tap*1": "\t".join(("T%05d" % i, "F%05d" % i, "p%d.nxc" % i, "", "", "", "", "0", accepts))
        index = lambda lines: ("NXC games 1\r\n" + "".join(l + "\r\n" for l in lines)).encode()
        patches = [("F%05d" % i, "p%d.nxc" % i) for i in range(4097)]
        L.check_fits(index(map(line, range(4096))), patches[:4096])
        with self.assertRaisesRegex(L.Refused, "would not list 1 of the 4097"):
            L.check_fits(index(map(line, range(4097))), patches)
        wide = [line(i).replace("T%05d" % i, "T%05d" % i + "t" * 200) for i in range(4096)]     # some 235 bytes a game:
        n = len(nxc_launcher.read_games(index(wide)))                                           # 34 or 35 a page
        self.assertTrue(34 * nxc_launcher.TEXT_PAGES <= n < 35 * nxc_launcher.TEXT_PAGES, n)
        L.check_fits(index(wide[:n]), patches[:n])
        with self.assertRaisesRegex(L.Refused, "would not list 1 of the %d " % (n + 1)):
            L.check_fits(index(wide[:n + 1]), patches[:n + 1])
        long = "|".join("a game's file, number %02d.tap*%d" % (i, i) for i in range(90))
        L.check_fits(index([line(0, "|".join(long.split("|")[:32]))]), patches[:1])
        with self.assertRaisesRegex(L.Refused, "more game files"):
            L.check_fits(index([line(0, "|".join(long.split("|")[:33]))]), patches[:1])     # (well within LINE_SIZE)
        L.check_fits(index([line(0, "")]), patches[:1])                                      # (a patch that names none)
        sets = "|".join(";".join("s%d-%d.tap*%d" % (i, j, 8 * i + j) for j in range(8)) for i in range(9))
        L.check_fits(index([line(0, sets.rpartition("|")[0])]), patches[:1])                # 64 files
        with self.assertRaisesRegex(L.Refused, "more game files"):
            L.check_fits(index([line(0, sets)]), patches[:1])                               # 72
        with self.assertRaisesRegex(L.Refused, "more game files"):
            L.check_fits(index([line(0, long + "|" + long)]), patches[:1])
        with self.assertRaisesRegex(L.Refused, "would not list 1"):
            L.check_fits(index([line(0).replace("T00000", "T" * 1100)]), patches[:1])
        games = self.out / "nxc" / "_games"
        games.mkdir(parents=True)
        (games / "SHOW.IDX").write_bytes(bytes(65536))
        with self.assertRaisesRegex(L.Refused, "SHOW.IDX is 65536"):
            L.check_fits(index([line(0)]), patches[:1], str(self.out))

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
                                     stock[4], "nex", "E", "3",
                                     "3D Stock Car Championship (1988)(Firebird Software).z80*41412|"
                                     "3D Stock Car Championship (1988)(Firebird).tap*49209|"
                                     "3D Stock Car Championship (1988)(Firebird Software)(2).z80*41442|"
                                     "3D Stock Car Championship (1988)(Firebird Software).sna*49179|"
                                     "3D Stock Car Championship (1988)(Firebird)[a].z80*41470|"
                                     "3D Stock Car Championship (1988)(Firebird)[a2].z80*41487|"
                                     "3D Stock Car Championship (1988)(Firebird)[a3].z80*42385|"
                                     "Hot Speed Championship (1989)(Special Playgames)(it).z80*41179|"
                                     "Hot Speed Championship (1989)(Special Playgames)(it)[a].z80*41179|"
                                     "3D Stock Car Championship (1988)(Firebird Software Ltd).sna*49179|"
                                     "3D Stock Car Championship (1988)(Firebird Software Ltd).z80*41038"])
        self.assertEqual(next(r for r in rows if r[0] == "Commando")[6], "EB")        # an option that needs a 2MB Next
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

    def test_the_date_is_the_commits_day_in_utc(self):
        """A merge in California after one in Sydney has the earlier day in its own zone; a Next would take its release
        for an old one."""
        repo = self.out / "repo"
        repo.mkdir()
        def commit(when):
            subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false",
                            "commit", "-q", "--allow-empty", "-m", "x"], check=True, capture_output=True,
                           env=dict(os.environ, GIT_COMMITTER_DATE=when, GIT_AUTHOR_DATE=when))
            return make_release.repo_date(str(repo))
        subprocess.run(["git", "init", "-q", str(repo)], check=True, capture_output=True)
        self.assertEqual(commit("2026-12-31T14:30:34+11:00"), "2026-12-31")
        self.assertEqual(commit("2026-12-30T19:48:24-08:00"), "2026-12-31")
        self.assertEqual(commit("2027-01-01T09:00:00+11:00"), "2026-12-31")

    def test_known_holds_the_earlier_releases(self):
        release = self.build(make_zip=False)
        lines = (release / "KNOWN.TXT").read_bytes().split(b"\r\n")
        self.assertEqual(lines[0], b"NXC known")
        known = {make_release.parse_line(x + b"\r\n") for x in lines[1:-1]}
        now = {make_release.parse_line(x + b"\r\n") for x in (release / "RELEASE.TXT").read_bytes().split(b"\r\n")[1:-1]}
        self.assertFalse(known & now)
        history = make_release.history()
        self.assertEqual(known, history - now)
        self.assertTrue(all(p.startswith("nxc/") and p.endswith((".nxc", ".nfo", ".nxb", "README.txt")) for p, _, _ in known))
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

    def test_the_loader_on_the_next_takes_every_patch(self):
        """No published patch is of level 3, the PC tool's alone: one .sna added to a patch of tapes makes it that, and
        the loader on the Next then refuses the patch with its tapes too."""
        import nxc
        for row in manifest_rows(ROOT / "patches"):
            level = dict(nxc.blocks((ROOT / "patches" / row[0]).read_bytes())[1])[b"OPT1"][0]
            with self.subTest(patch=row[0]):
                self.assertLessEqual(level, 2)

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
        names = ["c:/nxc-install/nxc/" + row[0][:-4] + ext for row in rows for ext in
                 make_release.PATCH_TYPES + ((make_release.PACK_TYPE,) if make_release.pack_md5(row) else ())]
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


PACK_FOLDER, PACK_NAME = "Pack Game (1986)(Z)", "Pack Game.nxc"


class Packs(unittest.TestCase):
    """A picture pack (.nxb) beside a patch whose INF1 names one: shipped with it, its MD5 the manifest's fifth column,
    listed in RELEASE.TXT, FILES.TXT and the zip, and in KNOWN.TXT once the history has an earlier one; refused when it
    is missing, damaged, for another patch, not the manifest's or the recipe's, or beside a patch that names none."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR"))
        self.out = Path(self.dir.name)
        self.patch, self.pack = P.patch_with_pack(), P.pack_bytes()

    def tearDown(self):
        self.dir.cleanup()

    def patches(self, pack: bytes | None = None, md5: str | None = None, patch: bytes | None = None,
                extra: str = "") -> Path:
        """Two published patches: Game One, which names no pack, and Pack Game, with its .nxb (pack, unless None is
        given as b"") and the pack MD5 md5 (by default pack's) in its row."""
        p = self.out / "patches"
        if p.exists():
            shutil.rmtree(p)
        (p / "Game One (1984)(X)").mkdir(parents=True)
        (p / PACK_FOLDER).mkdir(parents=True)
        (p / "Game One (1984)(X)" / "Game One.nxc").write_bytes(b"one")
        (p / "Game One (1984)(X)" / "Game One.nfo").write_bytes(b"nfo one")
        patch = self.patch if patch is None else patch
        pack = self.pack if pack is None else pack
        (p / PACK_FOLDER / PACK_NAME).write_bytes(patch)
        (p / PACK_FOLDER / "Pack Game.nfo").write_bytes(b"nfo pack")
        if pack:
            (p / PACK_FOLDER / "Pack Game.nxb").write_bytes(pack)
        md5 = hashlib.md5(pack).hexdigest() if md5 is None else md5
        rows = ["Game One (1984)(X)/Game One.nxc\tGame One\tGame.z80\t%s%s" % (hashlib.md5(b"one").hexdigest(), extra),
                "%s/%s\tPack Game\ttape.tap\t%s\t%s" % (PACK_FOLDER, PACK_NAME, hashlib.md5(patch).hexdigest(), md5)]
        (p / "manifest.tsv").write_text("patch\ttitle\tgame file (target)\tpatch md5\tpack md5\n" + "\n".join(rows) + "\n")
        return p

    def build(self, patches: Path, **kw) -> Path:
        return Path(make_release.build(str(self.out / "rel"), patches=str(patches), say=lambda s: None,
                                       with_history=False, show=False, **kw))

    def refused(self, patches: Path, pattern: str) -> None:
        with self.assertRaisesRegex(make_release.Refused, pattern):
            self.build(patches)
        self.assertFalse((self.out / "rel" / "nxc-install").exists())

    def test_the_pack_ships_beside_its_patch(self):
        release = self.build(self.patches())
        got = files(release)
        self.assertEqual(sorted(k for k in got if k.startswith("nxc/") and "_games" not in k),
                         ["nxc/Game One (1984)(X)/Game One.nfo", "nxc/Game One (1984)(X)/Game One.nxc",
                          "nxc/%s/Pack Game.nfo" % PACK_FOLDER, "nxc/%s/Pack Game.nxb" % PACK_FOLDER,
                          "nxc/%s/%s" % (PACK_FOLDER, PACK_NAME)])
        self.assertEqual(got["nxc/%s/Pack Game.nxb" % PACK_FOLDER], self.pack)
        listed = {p: (c, n) for p, c, n in make_release.read_list(str(release / "RELEASE.TXT"))[1]}
        self.assertEqual(listed["nxc/%s/Pack Game.nxb" % PACK_FOLDER], (zlib.crc32(self.pack), len(self.pack)))
        paths = [p for p, _, _ in make_release.read_list(str(release / "RELEASE.TXT"))[1]]
        at = paths.index("nxc/%s/%s" % (PACK_FOLDER, PACK_NAME))     # its folder's files together, by name
        self.assertEqual(paths[at - 2:at + 1], ["nxc/%s/Pack Game.nfo" % PACK_FOLDER,
                                                "nxc/%s/Pack Game.nxb" % PACK_FOLDER, "nxc/%s/%s" % (PACK_FOLDER, PACK_NAME)])
        line = [x for x in make_release.files_list(str(release)).split(b"\r\n") if x.endswith(b"Pack Game.nxb")]
        self.assertEqual(line, [b"%s %08x %d c nxc/%s/Pack Game.nxb" % (hashlib.blake2s(self.pack).hexdigest().encode(),
                                                                         zlib.crc32(self.pack), len(self.pack),
                                                                         PACK_FOLDER.encode())])
        with zipfile.ZipFile(self.out / "rel" / "nxc-install.zip") as z:
            self.assertEqual(z.read("nxc-install/nxc/%s/Pack Game.nxb" % PACK_FOLDER), self.pack)
        self.assertIn(b".nxb picture pack", (release / "README-INSTALL.txt").read_bytes())

    def test_refuses_a_missing_pack(self):
        self.refused(self.patches(pack=b"", md5=hashlib.md5(self.pack).hexdigest()), r"names a picture pack \(nxb="
                     r"tape-game-1986 tape-game.scenery.1\) but has no .nxb beside it")

    def test_refuses_a_pack_without_its_md5_in_the_manifest(self):
        self.refused(self.patches(md5=""), "manifest.tsv gives no pack MD5")

    def test_refuses_a_pack_that_is_not_the_manifests(self):
        self.refused(self.patches(md5=hashlib.md5(b"another").hexdigest()), "does not have the pack MD5 manifest.tsv")

    def test_refuses_a_damaged_pack(self):
        """Each with the manifest's MD5 the damaged pack's, so that only the checks of the pack itself refuse it."""
        good = self.pack
        table = bytearray(good)
        table[512 + 8] ^= 1                                   # an entry's length: the table's CRC fails
        entry = bytearray(good)
        entry[512 + 48 + 3] ^= 0x80                           # a byte of the first entry: its CRC fails
        for damage, pattern in (
                (good[:300], "fails the menu's check.*damaged"),                         # cut short
                (bytes([good[0] ^ 1]) + good[1:], "fails the menu's check.*damaged"),   # not NXBP
                (good[:100] + b"X" + good[101:], "fails the menu's check.*damaged"),     # the header's CRC fails
                (good + b"\0", "fails the menu's check.*damaged"),                       # not its file_length
                (bytes(table), "is damaged: its entry table does not have its table_crc"),
                (bytes(entry), r"is damaged: entry 0 \(key 00000001\) does not have its CRC-32"),
                (P.resealed(good, 400, 1), "is damaged: a byte that should be zero, at 344 to 508"),
                (P.resealed(good, 280 + 63, 0x41), "is damaged: its codec is not printable ASCII"),
                (P.resealed(good, 20, 0), "is damaged: its revision is 0")):
            with self.subTest(pattern=pattern):
                self.refused(self.patches(pack=damage), pattern)

    def test_refuses_a_pack_for_another_patch(self):
        for pack, why in ((P.pack_bytes(game_id="other-game-1990"), "other"),
                          (P.pack_bytes(fits="tape-game.scenery.2"), "other"),
                          (P.pack_bytes(machine="zx-spectrum-128"), "other")):
            with self.subTest(why=pack[24:300].replace(b"\0", b"")):
                self.refused(self.patches(pack=pack), "fails the menu's check against its patch's nxb line "
                             r"\(nxb=tape-game-1986 tape-game.scenery.1\): other, \"The .nxb is for another build\"")
        other = P.patch_with_pack(fits="tape-game.scenery.2")        # the patch names another build than the pack
        self.refused(self.patches(patch=other), r"nxb=tape-game-1986 tape-game.scenery.2\): other")

    def test_refuses_a_pack_md5_for_a_patch_that_names_none(self):
        self.refused(self.patches(extra="\t" + hashlib.md5(self.pack).hexdigest()),
                     "manifest.tsv gives a pack MD5 for .*Game One.nxc, whose INF1 names no picture pack")

    def test_refuses_a_pack_beside_a_patch_that_names_none(self):
        patches = self.patches()
        (patches / "Game One (1984)(X)" / "Game One.nxb").write_bytes(self.pack)
        self.refused(patches, "Game One.nxb is beside .*Game One.nxc, whose INF1 names no picture pack")
        patches = self.patches(patch=P.plain_patch(), md5="")
        self.refused(patches, "Pack Game.nxb is beside .*Pack Game.nxc, whose INF1 names no picture pack")

    def test_the_recipes_record_of_the_pack(self):
        """A .nxcr beside the patch that names the pack must give its size and SHA-256; one that names none is not
        read for it."""
        import json
        patches = self.patches()
        recipe = patches / PACK_FOLDER / "Pack Game.nxcr"
        right = {"file": "Pack Game.nxb", "size": len(self.pack), "sha256": hashlib.sha256(self.pack).hexdigest()}
        for packs, ok in (([right], True), ([dict(right, sha256="0" * 64)], False), ([dict(right, size=1)], False),
                          ([dict(right, file="Other.nxb", sha256="0" * 64)], True), ([], True)):
            with self.subTest(packs=packs):
                recipe.write_text(json.dumps({"format": "NXCR", "packs": packs}))
                if ok:
                    release = self.build(patches)
                    self.assertTrue((release / "nxc" / PACK_FOLDER / "Pack Game.nxb").is_file())
                    shutil.rmtree(release)
                else:
                    self.refused(patches, "Pack Game.nxb is not the pack .*Pack Game.nxcr records")

    def test_a_later_minor_version_may_use_the_headers_zero_bytes(self):
        later = P.resealed(P.resealed(self.pack, 5, 1), 400, 7)
        self.assertIsNone(make_release.pack_whole(later))
        self.assertIsNotNone(make_release.pack_whole(P.resealed(self.pack, 400, 7)))

    def test_the_history_knows_each_earlier_pack(self):
        """KNOWN.TXT: an earlier form of the pack, from a commit whose manifest gave its pack MD5, is known; the one
        the release has is in RELEASE.TXT instead."""
        repo = self.out / "repo"
        repo.mkdir()
        git = lambda *a: subprocess.run(["git", "-C", str(repo), *a], check=True, capture_output=True)
        git("init", "-q")
        git("config", "user.email", "t@t")
        git("config", "user.name", "t")
        old = P.pack_bytes(entries=((1, b"\x44" * 40),))
        for pack in (old, self.pack):
            shutil.copytree(self.patches(pack=pack), repo / "patches", dirs_exist_ok=True)
            git("add", "-A")
            git("commit", "-q", "-m", "pack")
        known = make_release.history(str(repo))
        path = "nxc/%s/Pack Game.nxb" % PACK_FOLDER
        self.assertEqual({k for k in known if k[0] == path},
                         {(path, zlib.crc32(old), len(old)), (path, zlib.crc32(self.pack), len(self.pack))})
        self.assertFalse([k for k in known if k[0].endswith("Game One.nxb")])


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
