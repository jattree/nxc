"""tools/pages_site.py and make_release.py's file list: the updates site a Next reads (spec/UPDATE-PROTOCOL.md, "The
site"). The signed announcement goes up only if it signs this very release folder; every file is an object named by
its hash; the last signed release is carried over for one more release; and no game file ever reaches the site."""
from __future__ import annotations

import hashlib
import os
import shutil
import sys
import unittest
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import update_fixtures as F  # noqa: E402
from test_nxc_update_ref import fake_patches  # noqa: E402

make_release, pages_site, nxc_sign, ref = F.make_release, F.pages_site, F.nxc_sign, F.ref
GAME_TYPES = (".z80", ".sna", ".tap", ".tzx", ".rzx", ".scr", ".dsk", ".trd", ".szx", ".tsx")


def site_files(site: Path) -> dict[str, bytes]:
    return {str(p.relative_to(site)).replace(os.sep, "/"): p.read_bytes() for p in site.rglob("*") if p.is_file()}


class Site(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = F.TempDir()
        w = cls.tmp.path
        patches = fake_patches(w / "p", {"Alpha (1984)(A)": b"alpha", "Beta (1985)(B)": b"beta"})
        cls.release = Path(make_release.build(str(w / "r"), patches=str(patches), make_zip=False, say=F.quiet,
                                              date="2026-12-01", with_history=False))
        cls.rid = make_release.read_list(str(cls.release / "RELEASE.TXT"))[0][len("NXC release "):]
        cls.files = make_release.files_list(str(cls.release))
        cls.announce = nxc_sign.announce(F.TEST_SEED, "20261201100000", cls.rid, cls.files)
        cls.n = 0

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def out(self) -> Path:
        Site.n += 1
        return self.tmp.path / ("site%d" % Site.n)

    def copy(self) -> Path:
        Site.n += 1
        dst = self.tmp.path / ("rel%d" % Site.n) / "nxc-install"
        shutil.copytree(self.release, dst)
        return dst

    def test_the_layout(self):
        out = self.out()
        pages_site.lay_out(str(self.release), str(out), self.announce, F.TEST_PUB, say=F.quiet)
        got = site_files(out)
        dash = self.rid.replace(" ", "-")
        self.assertEqual(got["nxc/u1"], self.announce)
        self.assertEqual(got["nxc/%s/FILES.TXT" % dash], self.files)
        self.assertEqual(got["nxc/%s/RELEASE.TXT" % dash], (self.release / "RELEASE.TXT").read_bytes())
        self.assertTrue(got["nxc/latest"].startswith(dash.encode() + b"\r\n"))
        self.assertEqual(sorted(k for k in got if k.startswith("nxc/" + dash)),        # each file once, as an object
                         ["nxc/%s/FILES.TXT" % dash, "nxc/%s/RELEASE.TXT" % dash])
        self.assertEqual(got["test/hello.txt"], b"nxc updates site: hello from GitHub Pages\r\n")
        rows = ref.parse_files(self.files, self.rid)
        objects = {k: v for k, v in got.items() if k.startswith("nxc/o/")}
        self.assertEqual(sorted(objects), sorted("nxc/o/" + h.hex()[:16] for h, _, _, _, _ in rows))
        for h, crc, size, kind, path in rows:
            data = objects["nxc/o/" + h.hex()[:16]]
            self.assertEqual((nxc_sign.file_hash(data), zlib.crc32(data), len(data)), (h, crc, size), path)

    def test_no_announcement_no_u1(self):
        out = self.out()
        pages_site.lay_out(str(self.release), str(out), say=F.quiet)
        self.assertNotIn("nxc/u1", site_files(out))

    def test_an_announcement_that_does_not_sign_this_folder_is_refused(self):
        other = nxc_sign.announce(F.TEST_SEED, "20261201100000", self.rid, self.files + b"x")
        with self.assertRaisesRegex(pages_site.Refused, "built differently"):
            pages_site.lay_out(str(self.release), str(self.out()), other, F.TEST_PUB, say=F.quiet)
        wrong_key = nxc_sign.announce(bytes(32), "20261201100000", self.rid, self.files)
        with self.assertRaisesRegex(pages_site.Refused, "not one this key signed"):
            pages_site.lay_out(str(self.release), str(self.out()), wrong_key, F.TEST_PUB, say=F.quiet)
        other_release = nxc_sign.announce(F.TEST_SEED, "20261201100000", "2026-12-01 0000000", self.files)
        with self.assertRaisesRegex(pages_site.Refused, "for release"):
            pages_site.lay_out(str(self.release), str(self.out()), other_release, F.TEST_PUB, say=F.quiet)

    def test_the_last_signed_release_is_carried_over(self):
        first = self.out()
        pages_site.lay_out(str(self.release), str(first), self.announce, F.TEST_PUB, say=F.quiet)
        server = ref.serve(first)
        url = "http://127.0.0.1:%d" % server.server_address[1]
        try:
            r2 = self.copy()
            rid2 = F.remake(r2, "2026-12-02", patches={"Alpha (1984)(A)/Alpha (1984)(A).nxc": b"alpha 2"})
            a2 = nxc_sign.announce(F.TEST_SEED, "20261202100000", rid2, make_release.files_list(str(r2)))
            second = self.out()
            pages_site.lay_out(str(r2), str(second), a2, F.TEST_PUB, url, say=F.quiet)
            got = site_files(second)
            self.assertEqual(got["nxc/u1"], a2)
            dash = self.rid.replace(" ", "-")
            self.assertEqual(got["nxc/%s/FILES.TXT" % dash], self.files)
            self.assertEqual(got["nxc/%s/RELEASE.TXT" % dash], (self.release / "RELEASE.TXT").read_bytes())
            for h, _, _, _, _ in ref.parse_files(self.files, self.rid):
                self.assertIn("nxc/o/" + h.hex()[:16], got)
            third = self.out()                                      # no announcement: the last signed one stays
            pages_site.lay_out(str(r2), str(third), None, F.TEST_PUB, url, say=F.quiet)
            self.assertEqual(site_files(third)["nxc/u1"], self.announce)
        finally:
            server.shutdown()
            server.server_close()

    def test_an_unreadable_previous_site_is_left_out(self):
        said = []
        pages_site.lay_out(str(self.release), str(self.out()), self.announce, F.TEST_PUB, "http://127.0.0.1:9",
                           say=said.append)
        self.assertTrue(any("not carried" in s for s in said))

    def test_a_site_that_would_offer_nothing_is_refused(self):
        with self.assertRaisesRegex(pages_site.Refused, "would offer none"):
            pages_site.lay_out(str(self.release), str(self.out()), None, F.TEST_PUB, "http://127.0.0.1:9", say=F.quiet)

    def test_a_release_signed_before_the_one_offered_is_refused(self):
        first = self.out()
        later = nxc_sign.announce(F.TEST_SEED, "20991231235959", self.rid, self.files)
        pages_site.lay_out(str(self.release), str(first), later, F.TEST_PUB, say=F.quiet)
        server = ref.serve(first)
        try:
            with self.assertRaisesRegex(pages_site.Refused, "signed later"):
                pages_site.lay_out(str(self.release), str(self.out()), self.announce, F.TEST_PUB,
                                   "http://127.0.0.1:%d" % server.server_address[1], say=F.quiet)
        finally:
            server.shutdown()
            server.server_close()

    def test_a_game_file_never_goes_on_the_site(self):
        for name in ("nxc/Alpha (1984)(A)/Alpha.z80", "nxc/Alpha (1984)(A)/Alpha (1984)(A).tap", "game.sna",
                     "nxc/Beta (1985)(B)/notes.txt"):
            r = self.copy()
            (r / name).parent.mkdir(parents=True, exist_ok=True)
            (r / name).write_bytes(b"a game")
            with self.assertRaises(pages_site.Refused, msg=name):
                pages_site.lay_out(str(r), str(self.out()), say=F.quiet)


class FilesList(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = F.TempDir()
        patches = fake_patches(cls.tmp.path / "p", {"Alpha (1984)(A)": b"alpha"})
        cls.release = Path(make_release.build(str(cls.tmp.path / "r"), patches=str(patches), make_zip=False,
                                              say=F.quiet, date="2026-12-01", with_history=False))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_its_lines(self):
        data = make_release.files_list(str(self.release))
        head, entries = make_release.read_list(str(self.release / "RELEASE.TXT"))
        lines = data.split(b"\r\n")
        self.assertEqual(lines[0], b"NXC files 1 " + head[len("NXC release "):].encode())
        self.assertEqual(lines[-1], b"")
        rows = ref.parse_files(data, head[len("NXC release "):])
        self.assertEqual([(p, c, n) for _, c, n, k, p in rows if k == "c"], entries)
        self.assertEqual([p for _, _, _, k, p in rows if k == "r"], list(make_release.RELEASE_ONLY))
        for h, crc, size, kind, path in rows:
            data_ = make_release.release_file(str(self.release), path) if kind == "c" else \
                (self.release / path).read_bytes()
            self.assertEqual(h, hashlib.blake2s(data_).digest())
        self.assertEqual(make_release.files_list(str(self.release)), data)

    def test_paths_it_refuses(self):
        for path, card in (("../x", True), ("nxc/a\\b", True), ("dot/OTHER", True), ("nxc//x", True),
                           ("nxc/x ", True), ("nxc/" + "x" * 240, True), ("nxc/caf\xe9", True), ("a:b", False)):
            with self.assertRaises(make_release.Refused, msg=path):
                make_release.check_path(path, card)
        make_release.check_path("nxc/Arc of Yesod, The (1985)(Thor Computer Software)[128K]/x.nxc", True)
        make_release.check_path("INSTALL.NEX", False)

    def test_a_file_that_is_not_the_listed_one_is_refused(self):
        r = self.tmp.path / "bad" / "nxc-install"
        shutil.copytree(self.release, r)
        (r / "nxc" / "Alpha (1984)(A)" / "Alpha (1984)(A).nfo").write_bytes(b"changed")
        with self.assertRaisesRegex(make_release.Refused, "not the file RELEASE.TXT lists"):
            make_release.files_list(str(r))


class ThisRepositorysRelease(unittest.TestCase):
    """The site of the release this repository builds: only the release's own files, never a game's."""

    def test_no_game_file_on_the_site(self):
        tmp = F.TempDir()
        try:
            release = Path(make_release.build(str(tmp.path / "r"), make_zip=False, say=F.quiet))
            files = make_release.files_list(str(release))
            rid = make_release.read_list(str(release / "RELEASE.TXT"))[0][len("NXC release "):]
            announce = nxc_sign.announce(F.TEST_SEED, "20261201100000", rid, files)
            out = tmp.path / "site"
            pages_site.lay_out(str(release), str(out), announce, F.TEST_PUB, say=F.quiet)
            got = site_files(out)
            dash = rid.replace(" ", "-")
            for path in got:
                if path.startswith("nxc/%s/" % dash) and "/o/" not in path:
                    rel = path[len("nxc/%s/" % dash):]
                    self.assertFalse(rel.lower().endswith(GAME_TYPES) or (rel.lower().endswith(".nex")
                                                                         and rel != "INSTALL.NEX"), path)
            rows = ref.parse_files(files, rid)
            want = {"nxc/o/" + h.hex()[:16] for h, _, _, _, _ in rows}
            self.assertEqual({p for p in got if p.startswith("nxc/o/")}, want)
            for path in [p for _, _, _, _, p in rows]:
                self.assertFalse(path.lower().endswith(GAME_TYPES), path)
            self.assertEqual(len(rows), len(make_release.read_list(str(release / "RELEASE.TXT"))[1]) + 4)
        finally:
            tmp.cleanup()


if __name__ == "__main__":
    unittest.main()
