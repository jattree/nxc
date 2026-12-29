"""tools/cut_release.py: the tag, the title and the notes of a release cut from main, and whether there is one to cut."""
from __future__ import annotations

import datetime
import json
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
        # a launcher from before that release cannot replace itself (issue #82): no word of U before saying so
        self.assertLess(text.index("INSTALL.NEX"), text.index("press U"))
        self.assertIn("is a release of %s or later: open NXC Games and press U" % C.WIFI_SINCE, text)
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

    def cut(self, site: str = "http://127.0.0.1:9", signed: str | None = "2026-12-27 fedcba9",
            tag: str = "v2026.12.27") -> list[str]:
        """signed: the id in the announcement of the newest release published, tag (None: it has none)."""
        def ask(*args: str) -> bytes:
            if args[0] == "api":
                def row(name: str, draft: bool = False, assets: tuple[str, ...] = ()) -> dict:
                    return {"tag_name": name, "draft": draft, "prerelease": False, "assets": [{"name": a} for a in assets]}
                return json.dumps([row("v2026.12.30", draft=True), row("cardbuilder-v9.9.9"), row("v2026.12.3"),
                                   row(tag, assets=("nxc-install.zip",) + (("nxc-update.txt",) if signed else ())),
                                   row("v2026.12.08")]).encode()
            self.assertEqual(args[:3], ("release", "download", tag))
            return b"NXC update 1\r\nseq 20261227000000\r\nrelease %s\r\nfiles 1 0\r\n" % (signed or "").encode()
        return C.cut(str(self.release), str(self.root / "notes.md"), site, DAY, "o/r", str(self.repo), ask)

    def site(self, latest: bytes) -> str:
        (self.root / "site" / "nxc").mkdir(parents=True)
        (self.root / "site" / "nxc" / "latest").write_bytes(latest)
        server = ref.serve(self.root / "site")
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return "http://127.0.0.1:%d" % server.server_address[1]

    def test_something_new(self) -> None:
        got = self.cut()
        self.assertEqual(got, ["new=yes", "tag=v2026.12.28", "title=NXC 2026.12.28: 1 new game, 1 changed"])
        text = (self.root / "notes.md").read_text()
        self.assertIn("**New (1):** Beta.", text)
        self.assertIn("**Changed (1):** Alpha.", text)
        self.assertIn("**Also new:** the launcher (NXC Games).", text)

    def test_after_a_release_that_was_not_signed(self) -> None:
        self.assertEqual(self.cut(signed=None)[0], "new=yes")

    def test_the_same_files_make_no_release(self) -> None:
        """The newest release has them, from an earlier day: the id's second part is made from the files."""
        site = self.site(b"2026-12-20-0123abc\r\n3 files\r\n3 bytes\r\n")
        self.assertEqual(self.cut(site, "2026-12-20 0123abc"), ["new=no"])
        self.assertFalse((self.root / "notes.md").exists())

    def test_a_site_behind_the_newest_release_is_laid_out_again(self) -> None:
        site = self.site(b"2026-12-19-1111111\r\n3 files\r\n3 bytes\r\n")
        self.assertEqual(self.cut(site, "2026-12-20 0123abc"), ["new=no", "site=v2026.12.27"])

    def test_what_the_site_says_is_not_what_counts(self) -> None:
        """Its answer may be old: a merge taken back is a release though the site still shows the one before."""
        site = self.site(b"2026-12-28-0123abc\r\n3 files\r\n3 bytes\r\n")
        self.assertEqual(self.cut(site)[0], "new=yes")

    def test_a_commit_older_than_the_newest_release_is_refused(self) -> None:
        """Approved after a newer one went out."""
        self.git("checkout", "-q", "-b", "newer")
        (self.repo / "patches" / "x").write_text("x")
        self.commit("v2026.12.28")
        self.git("checkout", "-q", "-")
        with self.assertRaisesRegex(C.Refused, "v2026.12.28 is published and is not in the history"):
            self.cut(tag="v2026.12.28")

    def test_no_answer_from_github_is_refused(self) -> None:
        def ask(*args: str) -> bytes:
            raise C.Refused("gh api: HTTP 502")
        with self.assertRaises(C.Refused):
            C.cut(str(self.release), str(self.root / "notes.md"), "", DAY, "o/r", str(self.repo), ask)

    def test_a_picture_pack_alone_is_a_change(self) -> None:
        old = C.games(HEAD + "A/a.nxc\tAlpha\tg.z80\t1\t7\nB/b.nxc\tBeta\tg.z80\t1\n")
        new = C.games(HEAD + "A/a.nxc\tAlpha\tg.z80\t1\t8\nB/b.nxc\tBeta\tg.z80\t1\t\n")
        self.assertEqual(C.changes(old, new), ([], ["Alpha"], []))


if __name__ == "__main__":
    unittest.main()
