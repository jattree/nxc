"""tools/cut_release.py: the tag, the title and the notes of a release cut from main, and whether there is one to cut."""
from __future__ import annotations

import datetime
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import cut_release as C  # noqa: E402
import nxc_update_ref as ref  # noqa: E402

DAY = datetime.date(2026, 12, 28)
HEAD = "patch\ttitle\tgame file (target)\tpatch md5\n"


def manifest(*rows: tuple[str, str, str]) -> str:
    return HEAD + "".join("%s\t%s\tg.z80\t%s\n" % r for r in rows)


class Words(unittest.TestCase):
    def test_a_days_tags(self) -> None:
        self.assertEqual(C.next_tag(["v2026.12.27", "cardbuilder-v0.1.1"], DAY), "v2026.12.28")
        self.assertEqual(C.next_tag(["v2026.12.28"], DAY), "v2026.12.28.2")
        self.assertEqual(C.next_tag(["v2026.12.28", "v2026.12.28.9", "v2026.12.28.10"], DAY), "v2026.12.28.11")

    def test_the_games_new_changed_and_gone(self) -> None:
        old = C.games(manifest(("A/a.nxc", "Alpha", "1"), ("B/b.nxc", "beta", "1"), ("G/g.nxc", "Gamma", "1")))
        new = C.games(manifest(("A/a.nxc", "Alpha", "2"), ("B/b.nxc", "beta", "1"), ("B/c.nxc", "beta", "1"),
                               ("D/d.nxc", "Delta", "1")))
        self.assertEqual(C.changes(old, new), (["Delta"], ["Alpha", "beta"], ["Gamma"]))   # a second patch: changed

    def test_the_notes(self) -> None:
        new = C.games(manifest(*(("%d/a.nxc" % i, "Game %03d" % i, "1") for i in range(C.NAMES_MAX + 5))))
        text = C.notes("o/r", "v1", {}, new, True, False)
        self.assertIn("**New (65):** Game 000, ", text)
        self.assertIn(" and 5 more.", text)
        self.assertIn("**Also new:** the launcher (NXC Games).", text)
        self.assertNotIn("Changed", text)
        self.assertIn("65 patches for 65 games", text)
        self.assertIn("https://github.com/o/r/releases/download/v1/nxc-install.zip", text)
        self.assertNotIn("\u2014", text)


class Cut(unittest.TestCase):
    """A repository of its own with a release tagged, and a commit after it."""

    def setUp(self) -> None:
        self.dir = tempfile.TemporaryDirectory()
        self.root = Path(self.dir.name)
        self.addCleanup(self.dir.cleanup)
        repo = self.root / "repo"
        (repo / "patches").mkdir(parents=True)
        (repo / "sdcard" / "dot").mkdir(parents=True)
        (repo / "sdcard" / "dot" / "NXC").write_bytes(b"1")
        (repo / "sdcard" / "dot" / "NEXCLASH").write_bytes(b"1")
        (repo / "patches" / "manifest.tsv").write_text(manifest(("A/a.nxc", "Alpha", "1")))
        self.repo = repo
        self.git("init", "-q")
        self.commit("v2026.12.27")
        (repo / "sdcard" / "dot" / "NXC").write_bytes(b"2")
        (repo / "patches" / "manifest.tsv").write_text(manifest(("A/a.nxc", "Alpha", "2"), ("B/b.nxc", "Beta", "1")))
        self.commit()
        self.release = self.root / "nxc-install"
        self.release.mkdir()
        (self.release / "RELEASE.TXT").write_bytes(b"NXC release 2026-12-28 0123abc\r\n")

    def git(self, *args: str) -> None:
        subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@example.com",
                        "-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false", *args], check=True, capture_output=True)

    def commit(self, tag: str | None = None) -> None:
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "x")
        if tag:
            self.git("tag", tag)

    def cut(self, site: str) -> list[str]:
        return C.cut(str(self.release), str(self.root / "notes.md"), site, DAY, "o/r", str(self.repo))

    def site(self, latest: bytes) -> str:
        (self.root / "site" / "nxc").mkdir(parents=True)
        (self.root / "site" / "nxc" / "latest").write_bytes(latest)
        server = ref.serve(self.root / "site")
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return "http://127.0.0.1:%d" % server.server_address[1]

    def test_something_new(self) -> None:
        got = self.cut(self.site(b"2026-12-27-fedcba9\r\n3 files\r\n3 bytes\r\n"))
        self.assertEqual(got, ["new=yes", "tag=v2026.12.28", "title=NXC 2026.12.28: 1 new game, 1 changed"])
        text = (self.root / "notes.md").read_text()
        self.assertIn("**New (1):** Beta.", text)
        self.assertIn("**Changed (1):** Alpha.", text)
        self.assertIn("**Also new:** the launcher (NXC Games).", text)

    def test_the_same_files_make_no_release(self) -> None:
        """The site's release has the same files, on an earlier day: the id's second part is made from them."""
        self.assertEqual(self.cut(self.site(b"2026-12-20-0123abc\r\n3 files\r\n3 bytes\r\n")), ["new=no"])
        self.assertFalse((self.root / "notes.md").exists())

    def test_no_answer_from_the_site_is_something_new(self) -> None:
        self.assertEqual(self.cut("http://127.0.0.1:9")[0], "new=yes")


if __name__ == "__main__":
    unittest.main()
