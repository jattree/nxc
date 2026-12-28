"""tools/nxc_update_ref.py, the update client as the Next is to run it (spec/UPDATE-PROTOCOL.md), against a site served
on this computer: the daily check and its state; the plan against tools/setup_card.py --update (INSTALL.NEX's UPDATE),
file for file and the record byte for byte; fetching only what changed, resuming a dropped connection, refusing what is
not genuine; and a power cut at every change the client makes to the card, after which the next start leaves the card
as it was or as UPDATE would leave it. Also the owner's card as it is (release 2026-11-30 573c08e, its loader still
c:/dot/NEXCLASH), which U leaves to INSTALL.NEX, and after INSTALL.NEX's UPDATE on to a release with a new loader, a
new launcher, changed patches and clips, then to one with changed clip chunks; and a FAT image through mtools."""
from __future__ import annotations

import hashlib
import re
import shutil
import subprocess
import sys
import unittest
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import update_fixtures as F  # noqa: E402

ref = F.ref
PUB = F.TEST_PUB
GAMES = ("Alpha (1984)(A)", "Beta (1985)(B)", "Gamma (1986)(C)", "Delta (1987)(D)", "Zeta (1988)(E)")


def fake_patches(root: Path, versions: dict[str, bytes]) -> Path:
    p = root / "patches"
    rows = []
    for folder, data in versions.items():
        (p / folder).mkdir(parents=True)
        name = folder + ".nxc"
        (p / folder / name).write_bytes(data)
        (p / folder / (folder + ".nfo")).write_bytes(b"nfo of " + data)
        rows.append("%s/%s\tT\tG.z80\t%s" % (folder, name, hashlib.md5(data).hexdigest()))
    (p / "manifest.tsv").write_text("patch\ttitle\tgame file (target)\tpatch md5\n" + "\n".join(rows) + "\n")
    return p


class Small(unittest.TestCase):
    """Five games. R0 on the card; R1: Alpha changed, Beta and Gamma gone (the player has a game in Beta's folder,
    Gamma's is left empty), Epsilon new, a new loader and launcher, three clip files; R2: Delta changed, one clip
    changed, one gone, one new."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = F.TempDir()
        w = cls.tmp.path
        patches = fake_patches(w / "p0", {g: g.encode() + b" v1" for g in GAMES})
        cls.r0 = Path(F.make_release.build(str(w / "r0"), patches=str(patches), make_zip=False, say=F.quiet,
                                           date="2026-12-01", with_history=False))
        cls.r1 = w / "r1" / "nxc-install"
        shutil.copytree(cls.r0, cls.r1)
        loader, launcher = F.carried(cls.r0, "dot/NXCLOAD"), F.carried(cls.r0, "dot/NXC")
        cls.r1_id = F.remake(cls.r1, "2026-12-02", loader=loader[:-6] + b"26.12.9", launcher=launcher + bytes(8192),
                             clips={"SHOW.IDX": b"NXSH idx 1", "SHOW01.PAK": F.clip_bytes(1, 1, 3000),
                                    "SHOW05.PAK": F.clip_bytes(5, 1, 2000)},
                             patches={"Alpha (1984)(A)/Alpha (1984)(A).nxc": b"Alpha v2, longer",
                                      "Epsilon (1990)(F)/Epsilon (1990)(F).nxc": b"Epsilon v1",
                                      "Epsilon (1990)(F)/Epsilon (1990)(F).nfo": b"nfo of Epsilon"},
                             drop=["Beta (1985)(B)", "Gamma (1986)(C)"])
        cls.r2 = w / "r2" / "nxc-install"
        shutil.copytree(cls.r1, cls.r2)
        cls.r2_id = F.remake(cls.r2, "2026-12-03", clips={"SHOW.IDX": b"NXSH idx 2", "SHOW01.PAK": F.clip_bytes(1, 2, 3100),
                                                          "SHOW07.PAK": F.clip_bytes(7, 1, 1500)},
                             drop_clips=["SHOW05.PAK"], patches={"Delta (1987)(D)/Delta (1987)(D).nxc": b"Delta v2"})
        cls.card0 = F.fake_card(w / "card0")
        F.install(cls.card0, cls.r0)
        F.add_games(cls.card0, ["Alpha (1984)(A)", "Beta (1985)(B)"])
        cls.site1 = F.site_for(cls.r1, w / "site1", "20261202100000")
        cls.site2 = F.site_for(cls.r2, w / "site2", "20261203100000", previous=None)
        cls.server1, cls.server2 = ref.serve(cls.site1), ref.serve(cls.site2)
        cls.oracle1, cls.summary1 = F.oracle(cls.card0, cls.r1, w / "oracle1")
        cls.n = 0

    @classmethod
    def tearDownClass(cls):
        cls.server1.shutdown()
        cls.server1.server_close()
        cls.server2.shutdown()
        cls.server2.server_close()
        cls.tmp.cleanup()

    def url(self, server) -> str:
        return "http://127.0.0.1:%d" % server.server_address[1]

    def site(self, server=None) -> ref.Site:
        return ref.Site(self.url(server or self.server1), timeout=5)

    def fresh(self, card=None) -> Path:
        Small.n += 1
        out = self.tmp.path / ("run%d" % Small.n)
        shutil.copytree(card or self.card0, out)
        return out

    def finished(self, root: Path, oracle: Path | None = None):
        """The card as UPDATE leaves it once the launcher has started again: every file, and the record."""
        ref.start(ref.HostCard(str(root)), say=F.quiet)
        oracle = oracle or self.oracle1
        self.assertEqual(F.diff(F.tree(root), F.tree(oracle)), [])
        self.assertEqual((root / "nxc" / "INSTALLED.TXT").read_bytes(), (oracle / "nxc" / "INSTALLED.TXT").read_bytes())

    # ---- the plan is UPDATE's

    def test_the_update_leaves_the_card_update_leaves(self):
        root = self.fresh()
        said = ref.update(ref.HostCard(str(root)), self.site(), PUB, say=F.quiet)
        self.assertEqual(said, "Updated to %s: 1 new, 1 updated, 2 removed. Open NXC Games again" % self.r1_id)
        self.assertEqual({k: self.summary1[k] for k in ("new", "updated", "removed")}, {"new": 1, "updated": 1, "removed": 2})
        self.assertTrue(setup_card_finds(root, "dot", "NXC.OLD"))      # kept until the next start
        self.finished(root)
        self.assertFalse(setup_card_finds(root, "nxc", "Gamma (1986)(C)"))
        self.assertTrue(setup_card_finds(root, "nxc", "Beta (1985)(B)", "My own copy 1.z80"))
        stage = sorted(p.name for p in (root / "nxcupd").iterdir())
        self.assertEqual(stage, ["STATE.TXT", "U1.TXT"])

    def test_on_to_the_next_release_only_what_changed_is_fetched(self):
        root = self.fresh()
        card = ref.HostCard(str(root))
        ref.update(card, self.site(), PUB, say=F.quiet)
        ref.start(card, say=F.quiet)
        before = self.fresh(root)
        oracle2, _ = F.oracle(before, self.r2, self.tmp.path / ("oracle2-%d" % Small.n))
        site = self.site(self.server2)
        ref.update(card, site, PUB, say=F.quiet)
        self.finished(root, oracle2)
        fetched = sorted(p for p, _, _ in site.log if p.startswith("/nxc/o/"))
        rows = ref.parse_files(F.make_release.files_list(str(self.r2)), self.r2_id)
        want = {ref.object_path(h): p for h, _, _, _, p in rows}
        self.assertEqual(sorted(want[p] for p in fetched),
                         ["nxc/Delta (1987)(D)/Delta (1987)(D).nxc", "nxc/_games/SHOW.IDX", "nxc/_games/SHOW01.PAK",
                          "nxc/_games/SHOW07.PAK"])
        self.assertFalse((root / "nxc" / "_games" / "SHOW05.PAK").exists())

    def test_the_launchers_lists_are_left_alone(self):
        """The launcher's favourites and recently played (c:/nxc/_games/FAVS.TXT, RECENT.TXT and a .NEW): as UPDATE
        leaves them, as they were."""
        lists = {"FAVS.TXT": b"NXC favourites 1\r\n", "RECENT.TXT": b"NXC recent 1\r\nview 1\r\n", "FAVS.NEW": b"x"}
        root = self.fresh()
        for name, data in lists.items():
            (root / "nxc" / "_games" / name).write_bytes(data)
        oracle, _ = F.oracle(root, self.r1, self.tmp.path / ("oracle-lists-%d" % Small.n))
        ref.update(ref.HostCard(str(root)), self.site(), PUB, say=F.quiet)
        self.finished(root, oracle)
        for name, data in lists.items():
            self.assertEqual((root / "nxc" / "_games" / name).read_bytes(), data, name)

    def test_a_file_of_the_players_where_a_patch_goes_is_left_alone(self):
        root = self.fresh()
        mine = root / "nxc" / "Epsilon (1990)(F)"
        mine.mkdir()
        (mine / "Epsilon (1990)(F).nxc").write_bytes(b"the player's own")
        oracle, _ = F.oracle(root, self.r1, self.tmp.path / ("o%d" % Small.n))
        ref.update(ref.HostCard(str(root)), self.site(), PUB, say=F.quiet)
        self.finished(root, oracle)
        self.assertEqual((mine / "Epsilon (1990)(F).nxc").read_bytes(), b"the player's own")

    def test_a_patch_of_an_older_release_not_in_the_record_needs_known_txt(self):
        """A card whose record lacks Delta's patch, which is R0's: only KNOWN.TXT says it is nxc's. The client
        fetches KNOWN.TXT for it, and only then; UPDATE replaces it, and so does the client."""
        root = self.fresh()
        rec = root / "nxc" / "INSTALLED.TXT"
        rec.write_bytes(b"".join(l for l in rec.read_bytes().splitlines(keepends=True) if b"Delta (1987)(D).nxc" not in l))
        (root / "nxc" / "Delta (1987)(D)" / "Delta (1987)(D).nxc").write_bytes(b"Delta v0")   # not R0's either
        r = self.tmp.path / ("rk%d" % Small.n) / "nxc-install"
        shutil.copytree(self.r1, r)
        rid = F.remake(r, "2026-12-05", patches={"Delta (1987)(D)/Delta (1987)(D).nxc": b"Delta v2"})
        known = (r / "KNOWN.TXT").read_bytes()
        (r / "KNOWN.TXT").write_bytes(known + b"%08x %d nxc/Delta (1987)(D)/Delta (1987)(D).nxc\r\n" % (
            F.make_release.zlib.crc32(b"Delta v0"), len(b"Delta v0")))
        site_dir = F.site_for(r, self.tmp.path / ("sk%d" % Small.n), "20261205100000")
        server = ref.serve(site_dir)
        try:
            oracle, _ = F.oracle(root, r, self.tmp.path / ("ok%d" % Small.n))
            site = ref.Site(self.url(server), timeout=5)
            ref.update(ref.HostCard(str(root)), site, PUB, say=F.quiet)
            self.finished(root, oracle)
            rows = ref.parse_files(F.make_release.files_list(str(r)), rid)
            known_path = ref.object_path(next(h for h, _, _, _, p in rows if p == "KNOWN.TXT"))
            self.assertIn(known_path, [p for p, _, _ in site.log])
            self.assertEqual((root / "nxc" / "Delta (1987)(D)" / "Delta (1987)(D).nxc").read_bytes(), b"Delta v2")
        finally:
            server.shutdown()
            server.server_close()

    def test_known_txt_is_not_fetched_when_no_file_needs_it(self):
        root = self.fresh()
        site = self.site()
        ref.update(ref.HostCard(str(root)), site, PUB, say=F.quiet)
        rows = ref.parse_files(F.make_release.files_list(str(self.r1)), self.r1_id)
        unfetched = {ref.object_path(h) for h, _, _, k, _ in rows if k == "r"}
        self.assertFalse(unfetched & {p for p, _, _ in site.log})

    # ---- the daily check

    def test_the_check_once_a_day_by_the_clock(self):
        root = self.fresh()
        card, site = ref.HostCard(str(root)), self.site()
        self.assertEqual(ref.check(card, site, PUB, today="2026-12-02"),
                         "Update ready: 4 games, launcher, loader, clips. Press U")
        n = len(site.log)
        self.assertEqual(ref.check(card, site, PUB, today="2026-12-02"),
                         "Update ready: 4 games, launcher, loader, clips. Press U")
        self.assertEqual(len(site.log), n)                          # not asked again that day
        ref.check(card, site, PUB, today="2026-12-03")
        self.assertEqual(len(site.log), n + 1)                      # the announcement alone: the list is kept

    def test_the_check_every_fourth_open_with_no_clock(self):
        root = self.fresh()
        card, site = ref.HostCard(str(root)), self.site()
        ref.check(card, site, PUB)                                  # no state yet: checked
        asked = [len(site.log)]
        for _ in range(8):
            ref.check(card, site, PUB)
            asked.append(len(site.log))
        self.assertEqual([b - a for a, b in zip(asked, asked[1:])], [0, 0, 0, 1, 0, 0, 0, 1])

    def test_no_update_available(self):
        """A site with nothing published (nxc/u1 answers 404): "No update available.", from U and behind the list. A
        404 for anything else keeps its number."""
        card = ref.HostCard(str(self.fresh()))
        empty = self.tmp.path / "empty-site"
        empty.mkdir(exist_ok=True)
        half = self.tmp.path / "half-site"
        if not half.exists():
            shutil.copytree(self.site1, half)
            for f in half.rglob("FILES.TXT"):
                f.unlink()
        servers = ref.serve(empty), ref.serve(half)
        try:
            site = ref.Site(self.url(servers[0]), timeout=5)
            for manual in (True, False):
                with self.assertRaisesRegex(ref.Failed, r"^No update available\.$"):
                    ref.check(card, site, PUB, manual=manual)
            with self.assertRaisesRegex(ref.Failed, r"^No update available\.$"):
                ref.update(card, site, PUB, say=F.quiet)
            with self.assertRaisesRegex(ref.Failed, r"^updates\.fogjaw\.com says 404$"):
                ref.check(ref.HostCard(str(self.fresh())), ref.Site(self.url(servers[1]), timeout=5), PUB, manual=True)
        finally:
            for s in servers:
                s.shutdown()
                s.server_close()

    def test_a_check_that_fails_is_tried_again_at_the_next_open(self):
        root = self.fresh()
        card = ref.HostCard(str(root))
        dead = ref.Site("http://127.0.0.1:9", timeout=1)
        with self.assertRaises(ref.Failed):
            ref.check(card, dead, PUB, today="2026-12-02")
        site = self.site()
        self.assertIsNotNone(ref.check(card, site, PUB, today="2026-12-02"))
        self.assertTrue(site.log)

    def test_up_to_date(self):
        root = self.fresh(self.oracle1)
        self.assertEqual(ref.check(ref.HostCard(str(root)), self.site(), PUB, manual=True), "Up to date")
        self.assertEqual(ref.update(ref.HostCard(str(root)), self.site(), PUB, say=F.quiet), "Up to date")
        self.assertEqual(F.tree(root), F.tree(self.oracle1))

    def test_a_card_newer_than_the_site_is_up_to_date(self):
        """A card set up from a newer zip than the site's release is never taken back to the site's."""
        newer, _ = F.oracle(self.card0, self.r2, self.tmp.path / ("newer%d" % Small.n))
        Small.n += 1
        self.assertEqual(ref.check(ref.HostCard(str(newer)), self.site(), PUB, manual=True), "Up to date")
        self.assertEqual(ref.update(ref.HostCard(str(newer)), self.site(), PUB, say=F.quiet), "Up to date")

    def test_the_banner_from_the_state_when_no_check_is_due(self):
        root = self.fresh()
        card = ref.HostCard(str(root))
        ref.check(card, self.site(), PUB, today="2026-12-02")
        offline = ref.Site("http://127.0.0.1:9", timeout=1)
        self.assertEqual(ref.check(card, offline, PUB, today="2026-12-02"),
                         "Update ready: 4 games, launcher, loader, clips. Press U")

    # ---- what is not genuine

    def tampered(self, path: str, data: bytes):
        self.server1.RequestHandlerClass.faults[path] = data

    def tearDown(self):
        self.server1.RequestHandlerClass.faults.clear()

    def test_an_announcement_changed_on_the_way_is_refused(self):
        good = (self.site1 / "nxc" / "u1").read_bytes()
        for i in (20, 40, 100, 200):
            bad = bytearray(good)
            bad[i] = ord("0") if bad[i] != ord("0") else ord("1")
            self.tampered("/nxc/u1", bytes(bad))
            root = self.fresh()
            with self.assertRaisesRegex(ref.Failed, "not genuine"):
                ref.update(ref.HostCard(str(root)), self.site(), PUB, say=F.quiet)
            self.assertEqual(F.tree(root), F.tree(self.card0))

    def test_an_announcement_of_another_key_is_refused(self):
        rid = self.r1_id
        other = F.nxc_sign.announce(bytes(32), "20261202100000", rid, F.make_release.files_list(str(self.r1)))
        self.tampered("/nxc/u1", other)
        with self.assertRaisesRegex(ref.Failed, "not genuine"):
            ref.check(ref.HostCard(str(self.fresh())), self.site(), PUB, manual=True)

    def test_an_older_announcement_than_one_seen_is_refused(self):
        root = self.fresh()
        card = ref.HostCard(str(root))
        ref.check(card, self.site(self.server2), PUB, manual=True)
        with self.assertRaisesRegex(ref.Failed, "older update"):
            ref.check(card, self.site(), PUB, manual=True)

    def test_a_file_list_changed_on_the_way_is_refused(self):
        path = "/nxc/%s/FILES.TXT" % self.r1_id.replace(" ", "-")
        files = (self.site1 / path.lstrip("/")).read_bytes()
        self.tampered(path, files.replace(b" c nxc/Alpha", b" c nxc/alpha"))
        root = self.fresh()
        with self.assertRaisesRegex(ref.Failed, "not the one signed"):
            ref.update(ref.HostCard(str(root)), self.site(), PUB, say=F.quiet)
        self.assertEqual(F.tree(root), F.tree(self.card0))

    def test_a_file_changed_on_the_way_is_fetched_again_then_refused(self):
        rows = ref.parse_files(F.make_release.files_list(str(self.r1)), self.r1_id)
        h, _, size, _, _ = next(r for r in rows if r[4] == "dot/NXCLOAD")
        self.tampered(ref.object_path(h), b"X" * size)
        root = self.fresh()
        site = self.site()
        with self.assertRaisesRegex(ref.Failed, "wrong copy of NXCLOAD"):
            ref.update(ref.HostCard(str(root)), site, PUB, say=F.quiet)
        self.assertEqual([p for p, _, _ in site.log].count(ref.object_path(h)), 2)
        self.assertEqual(F.tree(root), F.tree(self.card0))
        self.assertFalse(list((root / "nxcupd").glob("*.PRT")))
        del self.server1.RequestHandlerClass.faults[ref.object_path(h)]
        ref.update(ref.HostCard(str(root)), self.site(), PUB, say=F.quiet)
        self.finished(root)

    def test_an_announcement_that_needs_a_newer_client(self):
        rid = self.r1_id
        newer = F.nxc_sign.announce(F.TEST_SEED, "20261202100000", rid, F.make_release.files_list(str(self.r1)),
                                    needs=ref.CLIENT + 1)
        self.tampered("/nxc/u1", newer)
        root = self.fresh()
        self.assertIn("needs INSTALL.NEX", ref.update(ref.HostCard(str(root)), self.site(), PUB, say=F.quiet))
        self.assertEqual(F.tree(root), F.tree(self.card0))

    def test_answers_the_client_refuses(self):
        for head in (b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked", b"HTTP/1.1 200 OK\r\nX: y",
                     b"HTTP/1.1 206 Partial Content\r\nContent-Length: 3\r\nContent-Range: bytes 0-2"):
            with self.assertRaises(ref.Failed):
                ref.Site.parse_head(head)

    # ---- a dropped connection

    def test_a_dropped_connection_at_every_request_is_gone_on_with(self):
        clean = self.site()
        ref.update(ref.HostCard(str(self.fresh())), clean, PUB, say=F.quiet)
        total = sum(n for p, _, n in clean.log if p.startswith("/nxc/o/"))
        for k in range(len(clean.log)):
            root = self.fresh()
            site = self.site()
            site.drop = lambda n, path, first, k=k: (3 if n == k else None)
            try:
                ref.update(ref.HostCard(str(root)), site, PUB, say=F.quiet)
            except ref.Failed:
                self.assertIn(clean.log[k][0], ("/nxc/u1", "/nxc/%s/FILES.TXT" % self.r1_id.replace(" ", "-")))
                ref.update(ref.HostCard(str(root)), site, PUB, say=F.quiet)
            self.finished(root)
            got = sum(n for p, _, n in site.log if p.startswith("/nxc/o/"))
            self.assertEqual(got, total, "request %d: no byte of an object fetched twice" % k)

    def test_a_server_that_ignores_the_range_is_begun_again(self):
        root = self.fresh()
        site = self.site()
        site.drop = lambda n, path, first: (5 if path.startswith("/nxc/o/") and first is None and n < 4 else None)
        orig = self.server1.RequestHandlerClass.do_GET

        def no_range(handler):
            if "Range" in handler.headers:
                del handler.headers["Range"]
            return orig(handler)
        self.server1.RequestHandlerClass.do_GET = no_range
        try:
            ref.update(ref.HostCard(str(root)), site, PUB, say=F.quiet)
        finally:
            self.server1.RequestHandlerClass.do_GET = orig
        self.finished(root)

    # ---- the loader's name, and its build cache

    def planned(self, root: Path) -> list:
        """The steps of the plan U commits on this card."""
        steps = []
        orig = ref.write_plan

        def keep(card, plan):
            steps.extend(plan.steps)
            return orig(card, plan)
        ref.write_plan = keep
        try:
            ref.update(ref.HostCard(str(root)), self.site(), PUB, say=F.quiet)
        finally:
            ref.write_plan = orig
        return steps

    def not_set_up(self, root: Path):
        """U on this card says to use INSTALL.NEX and changes nothing, c:/nxcupd included."""
        before = F.tree(root, skip=())
        self.assertEqual(ref.update(ref.HostCard(str(root)), self.site(), PUB, say=F.quiet),
                         "nxc is not set up on this card: use INSTALL.NEX")
        self.assertEqual(F.tree(root, skip=()), before)

    def test_a_card_with_only_the_loaders_old_name_needs_install_nex(self):
        """A card a release from before 26.12.03 set up: its NXC line and menu item call .nexclash, which only
        INSTALL.NEX changes, so U leaves it to INSTALL.NEX."""
        root = self.fresh()
        F.as_older(root)
        self.not_set_up(root)

    def test_a_card_with_neither_loader_name_needs_install_nex(self):
        root = self.fresh()
        Path(F.setup_card.find(str(root), "dot", "NXCLOAD")).unlink()
        self.not_set_up(root)

    def old_loader_card(self) -> tuple[Path, Path]:
        """card0 with c:/dot/NEXCLASH left beside c:/dot/NXCLOAD, and the card UPDATE makes of it."""
        Small.n += 1
        card = self.tmp.path / ("leftover%d" % Small.n)
        shutil.copytree(self.card0, card)
        F.with_old_loader(card)
        oracle, _ = F.oracle(card, self.r1, self.tmp.path / ("leftover-oracle%d" % Small.n))
        return card, oracle

    def test_a_loader_left_under_its_old_name_is_deleted_as_update_deletes_it(self):
        """Deleted just after the loader's swap, as UPDATE deletes it after copying the loader, and out of the
        record: the card UPDATE leaves."""
        card, oracle = self.old_loader_card()
        self.assertFalse(setup_card_finds(oracle, "dot", "NEXCLASH"))
        root = self.fresh(card)
        steps = self.planned(root)
        self.finished(root, oracle)
        self.assertEqual(steps[:2], [("S", steps[0][1], "DOT/NXCLOAD"), ("D", "-", "DOT/NEXCLASH")])
        self.assertEqual(steps[-1][2], "DOT/NXC")
        self.assertNotIn(b"NEXCLASH", (root / "nxc" / "INSTALLED.TXT").read_bytes())
        self.assertEqual(sorted(p.name for p in (root / "nxcupd").iterdir()), ["STATE.TXT", "U1.TXT"])

    def test_a_power_cut_at_every_change_with_a_loader_left_under_its_old_name(self):
        self.cut_at_every_change(*self.old_loader_card())

    def test_the_loaders_build_cache_goes_when_the_loader_changes(self):
        root = self.fresh()
        cache = root / "nxc" / "_cache"
        cache.mkdir()
        (cache / "A1B2C3D4.BIN").write_bytes(b"a build" * 100)
        (cache / "INDEX.DAT").write_bytes(b"an index")
        oracle, _ = F.oracle(root, self.r1, self.tmp.path / ("oc%d" % Small.n))
        self.assertFalse((oracle / "nxc" / "_cache").exists())
        ref.update(ref.HostCard(str(root)), self.site(), PUB, say=F.quiet)
        self.finished(root, oracle)

    # ---- power cuts

    def changes(self, card0: Path | None = None) -> int:
        card = ref.HostCard(str(self.fresh(card0)))
        ref.update(card, self.site(), PUB, say=F.quiet)
        return card.changes

    def test_a_power_cut_at_every_change(self):
        """Cut at each change the update makes: the card is then as it was (nothing of the release in place yet) or,
        once the next start has run, as UPDATE leaves it; U again finishes it either way."""
        self.cut_at_every_change(self.card0, self.oracle1)

    def cut_at_every_change(self, card0: Path, oracle: Path):
        before = F.tree(card0)
        after = F.tree(oracle)
        committed = None
        for k in range(self.changes(card0)):
            root = self.fresh(card0)
            card = ref.HostCard(str(root))
            card.cut_at = k
            with self.assertRaises(ref.PowerCut):
                ref.update(card, self.site(), PUB, say=F.quiet)
            card.cut_at = None
            if not card.exists("dot/NXC"):
                self.assertTrue(ref.rescue_launcher(card), k)       # the launcher's window: .nxcload rescues it
            ref.start(card, say=F.quiet)                                # the next open finishes it
            self.assertTrue(F.tree(root) == before or set(F.diff(F.tree(root), after)) <= {"dot/nxc.old"}, k)
            ref.start(card, say=F.quiet)                                # and the one after drops NXC.OLD
            now = F.tree(root)
            self.assertTrue(now in (before, after), "cut %d: %s" % (k, F.diff(now, after)))
            if now == after:                                        # and nothing of the update left in c:/nxcupd
                self.assertEqual(sorted(p.name for p in (root / "nxcupd").iterdir()), ["STATE.TXT", "U1.TXT"], k)
            if now == after and committed is None:
                committed = k
            if now == before and committed is not None:
                self.fail("cut %d: the card went back after the plan was committed at %d" % (k, committed))
            ref.update(card, self.site(), PUB, say=F.quiet)
            self.finished(root, oracle)
        self.assertIsNotNone(committed)

    def committed(self) -> Path:
        """A card whose update was cut just after its commit, the banner shown before it."""
        root = self.fresh()
        card = ref.HostCard(str(root))
        self.assertIn("Update ready", ref.check(card, self.site(), PUB, today="2026-12-02"))
        orig = ref.write_plan

        def cut_after(c, plan):
            orig(c, plan)
            c.cut_at = c.changes                                    # the apply's first change
        ref.write_plan = cut_after
        try:
            with self.assertRaises(ref.PowerCut):
                ref.update(card, self.site(), PUB, say=F.quiet)
        finally:
            ref.write_plan = orig
        return root

    def test_from_the_commit_on_no_banner_offers_the_update(self):
        """STATE.TXT has its ready cleared before the commit, so a cut after it leaves no banner for an update the
        next start finishes."""
        root = self.committed()
        card = ref.HostCard(str(root))
        self.assertIsNone(ref.read_state(card).ready)
        self.assertIsNone(ref.check(card, self.site(), PUB, today="2026-12-02"))    # not due: STATE.TXT's banner
        ref.start(card, say=F.quiet)                                # the next open finishes it (NXC.OLD kept)
        self.finished(root)                                         # and the one after drops NXC.OLD

    def test_a_plan_that_is_not_one_is_never_taken(self):
        """PLAN.TXT is checked whole before any step: a wrong line anywhere, and the start and U say so and change
        nothing."""
        base = self.committed()
        plan = (base / "nxcupd" / "PLAN.TXT").read_bytes()
        self.assertTrue(plan.endswith(b"\r\nend\r\n"))
        head, end = plan[:-len(b"end\r\n")], b"end\r\n"
        wrong = {"a step of no kind": head + b"X - nxc/x\r\n" + end,
                 "a path not ASCII": head + b"D - nxc/caf\xe9\r\n" + end,
                 "a write from nothing": head + b"C - nxc/x\r\n" + end,
                 "a delete from a file": head + b"D 0A1B2C3D.OBJ nxc/x\r\n" + end,
                 "a source outside c:/nxcupd": head + b"S ../X.STG nxc/x\r\n" + end,
                 "a step with no path": head + b"S RECORD.STG\r\n" + end,
                 "no end": head,
                 "another first line": b"NXC plan 2" + plan[len(b"NXC plan 1"):]}
        for what, data in wrong.items():
            root = self.fresh(base)
            (root / "nxcupd" / "PLAN.TXT").write_bytes(data)
            before = F.tree(root, skip=())
            card = ref.HostCard(str(root))
            with self.assertRaisesRegex(ref.Failed, "^The plan is not one$", msg=what):
                ref.start(card, say=F.quiet)
            with self.assertRaisesRegex(ref.Failed, "^The plan is not one$", msg=what):
                ref.update(card, self.site(), PUB, say=F.quiet)
            self.assertEqual(F.diff(F.tree(root, skip=()), before), [], what)

    def test_the_launchers_own_window(self):
        """The one moment the launcher cannot start: c:/dot/NXC renamed NXC.OLD, NXC.NEW not yet NXC."""
        total = self.changes()
        for k in range(total):
            root = self.fresh()
            card = ref.HostCard(str(root))
            card.cut_at = k
            try:
                ref.update(card, self.site(), PUB, say=F.quiet)
            except ref.PowerCut:
                pass
            if not setup_card_finds(root, "dot", "NXC"):
                self.assertTrue(setup_card_finds(root, "dot", "NXC.NEW") and setup_card_finds(root, "dot", "NXC.OLD"))
                card.cut_at = None
                self.assertTrue(ref.rescue_launcher(card))
                ref.start(card, say=F.quiet)
                self.finished(root)
                return
        self.fail("no cut fell in the launcher's window")

    # ---- a FAT image

    @unittest.skipUnless(shutil.which("mcopy") and shutil.which("mkfs.fat"), "mtools and mkfs.fat are not installed")
    def test_a_fat_image(self):
        image = self.tmp.path / ("card%d.img" % Small.n)
        Small.n += 1
        subprocess.run(["mkfs.fat", "-F", "32", "-C", str(image), "65536"], check=True, capture_output=True)
        env = dict(F.os.environ, MTOOLS_SKIP_CHECK="1")
        for top in sorted(self.card0.iterdir()):
            subprocess.run(["mcopy", "-s", "-i", str(image), str(top), "::/"], check=True, env=env)
        card = ref.ImageCard(str(image))
        card.cut_at = self.changes() // 2
        with self.assertRaises(ref.PowerCut):
            ref.update(card, self.site(), PUB, say=F.quiet)
        card.cut_at = None
        ref.start(card, say=F.quiet)
        self.assertIn("Updated", ref.update(card, self.site(), PUB, say=F.quiet))
        ref.start(card, say=F.quiet)
        out = self.tmp.path / ("out%d" % Small.n)
        out.mkdir()
        subprocess.run(["mcopy", "-s", "-n", "-i", str(image), "::/*", str(out)], check=True, env=env)
        self.assertEqual(F.diff(F.tree(out), F.tree(self.oracle1)), [])


def show_clips(release: Path, date: str, put: dict[str, bytes], drop=()) -> str:
    """Clip files put in or taken out of a release's nxc/_games/SHOW/<letter>/, as make_release lays them out (a
    folder left empty taken out too), its lists made again. Returns its id."""
    for name, data in put.items():
        p = release / "nxc" / "_games" / "SHOW" / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    for name in drop:
        (release / "nxc" / "_games" / "SHOW" / name).unlink()
    for folder in sorted((release / "nxc" / "_games" / "SHOW").glob("*")):
        if folder.is_dir() and not any(folder.iterdir()):
            folder.rmdir()
    return F.remake(release, date)


class ClipFolders(unittest.TestCase):
    """Clips where releases put them, nxc/_games/SHOW/<letter>/NAME.PAK. R1: A's only clip gone (A empty), one of
    B's two gone, D's gone (the player keeps a file in D), E's gone and another for E new (E removed, then made
    again), F new. R2: every clip gone but SHOW.IDX: each letter folder left empty, and SHOW. R3: R0 with a patch
    changed, no clip gone. As UPDATE leaves the card (drop_clips: if a clip went, each empty folder of a letter, then
    SHOW)."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = F.TempDir()
        w = cls.tmp.path
        patches = fake_patches(w / "p0", {g: g.encode() + b" v1" for g in GAMES[:2]})
        cls.r0 = Path(F.make_release.build(str(w / "r0"), patches=str(patches), make_zip=False, say=F.quiet,
                                           date="2026-12-01", with_history=False, show=False))
        clip = lambda n, v=1: F.clip_bytes(n, v, 500 + 40 * n)
        (cls.r0 / "nxc" / "_games" / "SHOW.IDX").write_bytes(b"NXSH idx 0")
        show_clips(cls.r0, "2026-12-01", {"A/AAAA0001.PAK": clip(1), "B/BBBB0002.PAK": clip(2),
                                          "B/BBBB0003.PAK": clip(3), "D/DDDD0004.PAK": clip(4),
                                          "E/EEEE0005.PAK": clip(5)})
        cls.r1 = w / "r1" / "nxc-install"
        shutil.copytree(cls.r0, cls.r1)
        show_clips(cls.r1, "2026-12-02", {"E/EEEE0006.PAK": clip(6), "F/FFFF0007.PAK": clip(7)},
                   drop=["A/AAAA0001.PAK", "B/BBBB0002.PAK", "D/DDDD0004.PAK", "E/EEEE0005.PAK"])
        cls.r2 = w / "r2" / "nxc-install"
        shutil.copytree(cls.r1, cls.r2)
        show_clips(cls.r2, "2026-12-03", {}, drop=["B/BBBB0003.PAK", "E/EEEE0006.PAK", "F/FFFF0007.PAK"])
        cls.r3 = w / "r3" / "nxc-install"
        shutil.copytree(cls.r0, cls.r3)
        F.remake(cls.r3, "2026-12-04", patches={"%s/%s.nxc" % (GAMES[0], GAMES[0]): b"Alpha v2"})
        cls.card0 = F.fake_card(w / "card0")
        F.install(cls.card0, cls.r0)
        d = Path(F.setup_card.find(str(cls.card0), "nxc", "_games", "SHOW", "D"))
        (d / "my notes.txt").write_bytes(b"the player's own")
        cls.server1 = ref.serve(F.site_for(cls.r1, w / "site1", "20261202100000"))
        cls.server2 = ref.serve(F.site_for(cls.r2, w / "site2", "20261203100000"))
        cls.server3 = ref.serve(F.site_for(cls.r3, w / "site3", "20261204100000"))
        cls.n = 0

    @classmethod
    def tearDownClass(cls):
        for s in (cls.server1, cls.server2, cls.server3):
            s.shutdown()
            s.server_close()
        cls.tmp.cleanup()

    def site(self, server) -> ref.Site:
        return ref.Site("http://127.0.0.1:%d" % server.server_address[1], timeout=5)

    def fresh(self, card: Path) -> Path:
        ClipFolders.n += 1
        out = self.tmp.path / ("run%d" % ClipFolders.n)
        shutil.copytree(card, out)
        return out

    def planned(self, root: Path, server) -> list:
        steps = []
        orig = ref.write_plan

        def keep(card, plan):
            steps.extend(plan.steps)
            return orig(card, plan)
        ref.write_plan = keep
        try:
            ref.update(ref.HostCard(str(root)), self.site(server), PUB, say=F.quiet)
        finally:
            ref.write_plan = orig
        ref.start(ref.HostCard(str(root)), say=F.quiet)
        return steps

    def test_the_letter_folders_left_empty_go_as_update_removes_them(self):
        root = self.fresh(self.card0)
        oracle, _ = F.oracle(root, self.r1, self.tmp.path / "oracle1")
        steps = self.planned(root, self.server1)
        self.assertEqual(F.diff(F.tree(root), F.tree(oracle)), [])
        show = "nxc/_games/SHOW"
        self.assertEqual([s for s in steps if s[0] == "R" and s[2].startswith(show)],
                         [("R", "-", show + "/A"), ("R", "-", show + "/E")])
        self.assertTrue(setup_card_finds(root, "nxc", "_games", "SHOW", "E", "EEEE0006.PAK"))
        self.assertTrue(setup_card_finds(root, "nxc", "_games", "SHOW", "D", "my notes.txt"))
        self.assertFalse(setup_card_finds(root, "nxc", "_games", "SHOW", "A"))
        # on to R2: each letter folder empty but the player's D, so SHOW stays
        oracle2, _ = F.oracle(root, self.r2, self.tmp.path / "oracle2")
        steps = self.planned(root, self.server2)
        self.assertEqual(F.diff(F.tree(root), F.tree(oracle2)), [])
        self.assertEqual([s for s in steps if s[0] == "R"],
                         [("R", "-", show + "/B"), ("R", "-", show + "/E"), ("R", "-", show + "/F")])

    def test_show_itself_goes_once_nothing_is_left_in_it(self):
        card = self.fresh(self.card0)
        (card / "nxc" / "_games" / "SHOW" / "D" / "my notes.txt").unlink()
        root = self.fresh(card)
        oracle, _ = F.oracle(root, self.r2, self.tmp.path / "oracle-all")
        steps = self.planned(root, self.server2)
        self.assertEqual(F.diff(F.tree(root), F.tree(oracle)), [])
        self.assertFalse(setup_card_finds(root, "nxc", "_games", "SHOW"))
        self.assertIn(("R", "-", "nxc/_games/SHOW"), steps)

    def test_an_empty_folder_of_a_letter_goes_only_when_a_clip_does(self):
        card = self.fresh(self.card0)
        (card / "nxc" / "_games" / "SHOW" / "Q").mkdir()
        for server, release, there in ((self.server3, self.r3, True), (self.server1, self.r1, False)):
            root = self.fresh(card)
            oracle, _ = F.oracle(root, release, self.tmp.path / ("oracle-q%d" % ClipFolders.n))
            self.planned(root, server)
            self.assertEqual(F.diff(F.tree(root), F.tree(oracle)), [])
            self.assertEqual(setup_card_finds(root, "nxc", "_games", "SHOW", "Q"), there)

    def test_a_power_cut_at_every_change(self):
        root = self.fresh(self.card0)
        oracle, _ = F.oracle(root, self.r1, self.tmp.path / "oracle-cut")
        card = ref.HostCard(str(self.fresh(root)))
        ref.update(card, self.site(self.server1), PUB, say=F.quiet)
        before, after = F.tree(root), F.tree(oracle)
        for k in range(card.changes):
            run = self.fresh(root)
            c = ref.HostCard(str(run))
            c.cut_at = k
            with self.assertRaises(ref.PowerCut):
                ref.update(c, self.site(self.server1), PUB, say=F.quiet)
            c.cut_at = None
            if not c.exists("dot/NXC"):
                self.assertTrue(ref.rescue_launcher(c), k)
            ref.start(c, say=F.quiet)
            ref.start(c, say=F.quiet)
            self.assertIn(F.tree(run), (before, after), k)
            ref.update(c, self.site(self.server1), PUB, say=F.quiet)
            ref.start(c, say=F.quiet)
            self.assertEqual(F.diff(F.tree(run), after), [], k)
            shutil.rmtree(run)


class MdirLines(unittest.TestCase):
    """mdir's lines as ImageCard reads them, at any time of day (a one-digit hour before 10:00)."""

    def test_its_lines(self):
        e = ref.ImageCard.ENTRY
        self.assertEqual(e.match("DOT          <DIR>     2026-12-01   0:04 ").group(1, 3), ("DOT     ", "<DIR>"))
        self.assertEqual(e.match("NXCLOAD         8192 2026-12-01  23:59 ").group(3), "8192")
        m = e.match("INSTAL~1 TXT       120 2026-12-01   9:30  INSTALLED.TXT")
        self.assertEqual(m.group(3, 5), ("120", "INSTALLED.TXT"))


def setup_card_finds(root: Path, *parts) -> bool:
    return F.setup_card.find(str(root), *parts) is not None


ALPHA_PACK = "%s/%s.nxb" % (GAMES[0], GAMES[0])
OMEGA = "Omega (1991)(G)"


class Packs(unittest.TestCase):
    """A picture pack (.nxb) beside its patch, as a file of the release like the rest. R0: Alpha and Beta, no pack.
    R1: a pack for Alpha (its patch the same), and Omega new with its pack. R2: Alpha's pack repainted, Omega's gone.
    Each update fetches the pack with its patch and leaves the card as UPDATE does, the record byte for byte; a game
    whose pack alone changed counts as updated. A missing, damaged or other patch's pack on the site changes nothing."""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(HERE))
        import pack_fixtures as P
        cls.tmp = F.TempDir()
        w = cls.tmp.path
        cls.pack1, cls.pack2 = P.pack_bytes(), P.pack_bytes(entries=((1, b"\x66" * 60), (2, b"\x77" * 30)), revision=2)
        cls.omega_pack = P.pack_bytes(game_id="omega-1991", fits="omega.rooms.1")
        patches = fake_patches(w / "p0", {g: g.encode() + b" v1" for g in GAMES[:2]})
        cls.r0 = Path(F.make_release.build(str(w / "r0"), patches=str(patches), make_zip=False, say=F.quiet,
                                           date="2026-12-01", with_history=False, show=False))
        cls.r1 = w / "r1" / "nxc-install"
        shutil.copytree(cls.r0, cls.r1)
        cls.r1_id = F.remake(cls.r1, "2026-12-02", patches={
            ALPHA_PACK: cls.pack1, "%s/%s.nxc" % (OMEGA, OMEGA): b"Omega v1", "%s/%s.nfo" % (OMEGA, OMEGA): b"nfo O",
            "%s/%s.nxb" % (OMEGA, OMEGA): cls.omega_pack})
        cls.r2 = w / "r2" / "nxc-install"
        shutil.copytree(cls.r1, cls.r2)
        (cls.r2 / "nxc" / OMEGA / ("%s.nxb" % OMEGA)).unlink()
        cls.r2_id = F.remake(cls.r2, "2026-12-03", patches={ALPHA_PACK: cls.pack2})
        cls.card0 = F.fake_card(w / "card0")
        F.install(cls.card0, cls.r0)
        cls.site1 = F.site_for(cls.r1, w / "site1", "20261202100000")
        cls.site2 = F.site_for(cls.r2, w / "site2", "20261203100000", previous=None)
        cls.server1, cls.server2 = ref.serve(cls.site1), ref.serve(cls.site2)
        cls.oracle1, cls.summary1 = F.oracle(cls.card0, cls.r1, w / "oracle1")
        cls.n = 0

    @classmethod
    def tearDownClass(cls):
        for s in (cls.server1, cls.server2):
            s.shutdown()
            s.server_close()
        cls.tmp.cleanup()

    def tearDown(self):
        self.server1.RequestHandlerClass.faults.clear()

    def site(self, server=None) -> ref.Site:
        return ref.Site("http://127.0.0.1:%d" % (server or self.server1).server_address[1], timeout=5)

    def fresh(self, card=None) -> Path:
        Packs.n += 1
        out = self.tmp.path / ("run%d" % Packs.n)
        shutil.copytree(card or self.card0, out)
        return out

    def finished(self, root: Path, oracle: Path):
        ref.start(ref.HostCard(str(root)), say=F.quiet)
        self.assertEqual(F.diff(F.tree(root), F.tree(oracle)), [])
        self.assertEqual((root / "nxc" / "INSTALLED.TXT").read_bytes(), (oracle / "nxc" / "INSTALLED.TXT").read_bytes())

    def object_of(self, release: Path, rid: str, path: str) -> str:
        rows = ref.parse_files(F.make_release.files_list(str(release)), rid)
        return ref.object_path(next(h for h, _, _, _, p in rows if p == path))

    def test_the_pack_comes_with_its_patch(self):
        root = self.fresh()
        card, site = ref.HostCard(str(root)), self.site()
        self.assertEqual(ref.check(card, site, PUB, today="2026-12-02"), "Update ready: 2 games. Press U")
        said = ref.update(card, site, PUB, say=F.quiet)
        self.assertEqual(said, "Updated to %s: 1 new, 1 updated, 0 removed. Open NXC Games again" % self.r1_id)
        self.assertEqual({k: self.summary1[k] for k in ("new", "updated", "removed")}, {"new": 1, "updated": 1, "removed": 0})
        self.finished(root, self.oracle1)
        self.assertEqual((root / "nxc" / ALPHA_PACK).read_bytes(), self.pack1)
        self.assertEqual((root / "nxc" / OMEGA / ("%s.nxb" % OMEGA)).read_bytes(), self.omega_pack)
        fetched = {p for p, _, _ in site.log}
        for path in ("nxc/" + ALPHA_PACK, "nxc/%s/%s.nxb" % (OMEGA, OMEGA), "nxc/%s/%s.nxc" % (OMEGA, OMEGA)):
            self.assertIn(self.object_of(self.r1, self.r1_id, path), fetched, path)
        record = (root / "nxc" / "INSTALLED.TXT").read_bytes()
        self.assertIn(b"%08x %d nxc/%s\r\n" % (zlib.crc32(self.pack1), len(self.pack1), ALPHA_PACK.encode()), record)

    def updated_to_r1(self) -> Path:
        root = self.fresh()
        card = ref.HostCard(str(root))
        ref.update(card, self.site(), PUB, say=F.quiet)
        ref.start(card, say=F.quiet)
        ref.start(card, say=F.quiet)
        return root

    def test_a_pack_repainted_and_a_pack_gone(self):
        root = self.updated_to_r1()
        oracle, summary = F.oracle(root, self.r2, self.tmp.path / ("oracle2-%d" % Packs.n))
        self.assertEqual({k: summary[k] for k in ("new", "updated", "removed")}, {"new": 0, "updated": 2, "removed": 0})
        site = self.site(self.server2)
        said = ref.update(ref.HostCard(str(root)), site, PUB, say=F.quiet)
        self.assertEqual(said, "Updated to %s: 0 new, 2 updated, 0 removed. Open NXC Games again" % self.r2_id)
        self.finished(root, oracle)
        self.assertEqual((root / "nxc" / ALPHA_PACK).read_bytes(), self.pack2)
        self.assertFalse((root / "nxc" / OMEGA / ("%s.nxb" % OMEGA)).exists())
        self.assertTrue((root / "nxc" / OMEGA / ("%s.nxc" % OMEGA)).exists())
        fetched = sorted(p for p, _, _ in site.log if p.startswith("/nxc/o/"))
        self.assertEqual(fetched, [self.object_of(self.r2, self.r2_id, "nxc/" + ALPHA_PACK)])

    def test_an_earlier_pack_not_in_the_record_needs_known_txt(self):
        """A card whose record lacks Alpha's pack (put there by hand), which is R1's: only KNOWN.TXT says it is nxc's.
        The client fetches KNOWN.TXT for it and replaces it, as UPDATE does. A pack no release published is the
        player's: both leave it."""
        other = self.omega_pack[:-1] + b"\x01"
        for pack, ours in ((self.pack1, True), (other, False)):
            with self.subTest(ours=ours):
                root = self.updated_to_r1()
                (root / "nxc" / ALPHA_PACK).write_bytes(pack)
                rec = root / "nxc" / "INSTALLED.TXT"
                rec.write_bytes(b"".join(l for l in rec.read_bytes().splitlines(keepends=True) if b".nxb" not in l
                                         or OMEGA.encode() in l))
                oracle, _ = F.oracle(root, self.r2, self.tmp.path / ("ok%d" % Packs.n))
                site = self.site(self.server2)
                ref.update(ref.HostCard(str(root)), site, PUB, say=F.quiet)
                self.finished(root, oracle)
                self.assertIn(self.object_of(self.r2, self.r2_id, "KNOWN.TXT"), [p for p, _, _ in site.log])
                self.assertEqual((root / "nxc" / ALPHA_PACK).read_bytes(), self.pack2 if ours else other)

    def refused_and_unchanged(self, path: str, data: bytes | None, pattern: str):
        obj = self.object_of(self.r1, self.r1_id, path)
        root = self.fresh()
        if data is None:
            gone = self.site1 / obj.lstrip("/")
            saved = gone.read_bytes()
            gone.unlink()
        else:
            self.server1.RequestHandlerClass.faults[obj] = data
        try:
            with self.assertRaisesRegex(ref.Failed, pattern):
                ref.update(ref.HostCard(str(root)), self.site(), PUB, say=F.quiet)
        finally:
            if data is None:
                gone.write_bytes(saved)
        self.assertEqual(F.diff(F.tree(root), F.tree(self.card0)), [])          # nothing outside c:/nxcupd
        self.assertFalse((root / "nxcupd" / "PLAN.TXT").exists())
        self.server1.RequestHandlerClass.faults.clear()
        ref.update(ref.HostCard(str(root)), self.site(), PUB, say=F.quiet)       # and U again finishes it
        self.finished(root, self.oracle1)

    def test_a_pack_missing_from_the_site(self):
        self.refused_and_unchanged("nxc/" + ALPHA_PACK, None, "404")

    def test_a_damaged_pack(self):
        bad = bytearray(self.pack1)
        bad[600] ^= 1
        self.refused_and_unchanged("nxc/" + ALPHA_PACK, bytes(bad), "wrong copy of %s.nxb" % re.escape(GAMES[0]))

    def test_another_patchs_pack(self):
        self.refused_and_unchanged("nxc/" + ALPHA_PACK, self.omega_pack, "wrong copy of %s.nxb" % re.escape(GAMES[0]))

    def test_a_power_cut_at_every_change(self):
        before, after = F.tree(self.card0), F.tree(self.oracle1)
        probe = ref.HostCard(str(self.fresh()))
        ref.update(probe, self.site(), PUB, say=F.quiet)
        for k in range(probe.changes):
            root = self.fresh()
            card = ref.HostCard(str(root))
            card.cut_at = k
            with self.assertRaises(ref.PowerCut):
                ref.update(card, self.site(), PUB, say=F.quiet)
            card.cut_at = None
            if not card.exists("dot/NXC"):
                self.assertTrue(ref.rescue_launcher(card), k)
            ref.start(card, say=F.quiet)
            ref.start(card, say=F.quiet)
            self.assertIn(F.tree(root), (before, after), "cut %d: %s" % (k, F.diff(F.tree(root), after)))
            ref.update(card, self.site(), PUB, say=F.quiet)
            self.finished(root, self.oracle1)


class OwnersCard(unittest.TestCase):
    """The owner's KS3 as it is (release 2026-11-30 573c08e, INSTALL with the patches, his games beside some), which
    U leaves to INSTALL.NEX; brought to this repository's release by INSTALL.NEX's UPDATE (as a card gets the client),
    then by U to one with a new loader, a new launcher, a game new, two gone and the launcher's clips; then on to a
    release where two clip chunks change, one goes and one comes."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = F.TempDir()
        w = cls.tmp.path
        cls.old = F.build_old(w)
        if cls.old is None:
            raise unittest.SkipTest("this clone has no tag %s" % F.OLD_TAG)
        cls.card_old = F.fake_card(w / "card-old")
        F.install_old(cls.card_old, cls.old)
        F.add_games(cls.card_old, ["Cobra (1986)(Ocean)", "Gauntlet (1986)(US Gold)",
                                   "Hysteria (1987)(Software Projects)"])
        # The simulated December 4 update must be newer than the installed release.
        F.make_release.build(str(w / "new"), date="2026-12-03", make_zip=False, say=F.quiet)
        cls.r0 = w / "new" / "nxc-install"
        cls.card0 = w / "card0"
        shutil.copytree(cls.card_old, cls.card0)
        F.setup_card.update(str(cls.card0), str(cls.r0), say=F.quiet)
        cls.r1 = w / "r1" / "nxc-install"
        shutil.copytree(cls.r0, cls.r1)
        loader, launcher = F.carried(cls.r1, "dot/NXCLOAD"), F.carried(cls.r1, "dot/NXC")
        clips = {"SHOW.IDX": b"NXSH" + bytes(400)}
        clips.update({"SHOW%02d.PAK" % n: F.clip_bytes(n, 1, 9000 + 1500 * n) for n in range(27)})
        cls.r1_id = F.remake(cls.r1, "2026-12-04", loader=loader[:-4] + b"NEW!", launcher=launcher + bytes(8192),
                             clips=clips, patches={"New Game (1999)(Me)/New Game (1999)(Me).nxc": b"NXC1 a new patch",
                                                   "New Game (1999)(Me)/New Game (1999)(Me).nfo": b"its nfo"},
                             drop=["Cobra (1986)(Ocean)", "Atic Atac (1983)(Ultimate Play The Game)"])
        cls.r2 = w / "r2" / "nxc-install"
        shutil.copytree(cls.r1, cls.r2)
        cls.r2_id = F.remake(cls.r2, "2026-12-06", clips={"SHOW.IDX": b"NXSH" + bytes(410),
                                                          "SHOW03.PAK": F.clip_bytes(3, 2, 14000),
                                                          "SHOW19.PAK": F.clip_bytes(19, 2, 30000)},
                             drop_clips=["SHOW26.PAK"])
        cls.site1 = F.site_for(cls.r1, w / "site1", "20261204120000")
        cls.server1 = ref.serve(cls.site1)
        cls.oracle1, cls.summary1 = F.oracle(cls.card0, cls.r1, w / "oracle1")

    @classmethod
    def tearDownClass(cls):
        if hasattr(cls, "server1"):
            cls.server1.shutdown()
            cls.server1.server_close()
        cls.tmp.cleanup()

    def site(self, server=None) -> ref.Site:
        return ref.Site("http://127.0.0.1:%d" % (server or self.server1).server_address[1], timeout=5)

    def test_the_old_release_is_the_owners(self):
        self.assertEqual(F.make_release.read_list(str(self.old / "RELEASE.TXT"))[0], "NXC release " + F.OLD_ID)

    def test_the_owners_card_as_it_is_is_left_to_install_nex(self):
        root = self.tmp.path / "as-it-is"
        shutil.copytree(self.card_old, root)
        self.assertTrue(setup_card_finds(root, "dot", "NEXCLASH"))
        before = F.tree(root, skip=())
        self.assertEqual(ref.update(ref.HostCard(str(root)), self.site(), PUB, say=F.quiet),
                         "nxc is not set up on this card: use INSTALL.NEX")
        self.assertEqual(F.tree(root, skip=()), before)

    def test_the_owners_card_to_the_new_release_and_on(self):
        root = self.tmp.path / "card"
        shutil.copytree(self.card0, root)
        card = ref.HostCard(str(root))
        # New Game new, Cobra and Atic Atac gone
        s = self.summary1
        self.assertEqual((s["new"], s["removed"]), (1, 2))
        self.assertEqual(ref.check(card, self.site(), PUB, today="2026-12-04"),
                         "Update ready: %d games, launcher, loader, clips. Press U"
                         % (s["new"] + s["updated"] + s["removed"]))
        site = self.site()
        said = ref.update(card, site, PUB, say=F.quiet)
        self.assertIn("%(new)d new, %(updated)d updated, %(removed)d removed" % s, said)
        ref.start(card, say=F.quiet)
        self.assertEqual(F.diff(F.tree(root), F.tree(self.oracle1)), [])
        # only what changed: each file the release before did not have as it is, once
        old = {(p.lower(), c, n) for p, c, n in F.make_release.read_list(str(self.r0 / "RELEASE.TXT"))[1]}
        rows = ref.parse_files(F.make_release.files_list(str(self.r1)), self.r1_id)
        want = {ref.object_path(h): n for h, c, n, k, p in rows if k == "c" and (p.lower(), c, n) not in old}
        fetched = [(p, n) for p, _, n in site.log if p.startswith("/nxc/o/")]
        self.assertEqual(sorted(p for p, _ in fetched), sorted(want))
        self.assertEqual(sum(n for _, n in fetched), sum(want.values()))
        self.assertTrue(any("SHOW" in r[4] for r in rows if ref.object_path(r[0]) in want))
        # on to R2: the changed chunks alone, with SHOW.IDX and the record's own files
        before = self.tmp.path / "before2"
        shutil.copytree(root, before)
        oracle2, _ = F.oracle(before, self.r2, self.tmp.path / "oracle2")
        site_dir = F.site_for(self.r2, self.tmp.path / "site2", "20261206120000",
                              previous="http://127.0.0.1:%d" % self.server1.server_address[1])
        server2 = ref.serve(site_dir)
        try:
            site2 = self.site(server2)
            ref.update(card, site2, PUB, say=F.quiet)
            ref.start(card, say=F.quiet)
            self.assertEqual(F.diff(F.tree(root), F.tree(oracle2)), [])
            rows = ref.parse_files(F.make_release.files_list(str(self.r2)), self.r2_id)
            names = {ref.object_path(h): p for h, _, _, _, p in rows}
            self.assertEqual(sorted(names[p] for p, _, _ in site2.log if p.startswith("/nxc/o/")),
                             ["nxc/_games/SHOW.IDX", "nxc/_games/SHOW03.PAK", "nxc/_games/SHOW19.PAK"])
            self.assertFalse((root / "nxc" / "_games" / "SHOW26.PAK").exists())
        finally:
            server2.shutdown()
            server2.server_close()

    def test_a_power_cut_at_each_step_of_the_plan(self):
        """The plan's steps on the owner's card, cut at every third change from the commit on and at the last two:
        the next start finishes it, record and all. The cuts are counted from the commit, as the changes before it
        (the fetch's) depend on how the connection splits each answer."""
        root = self.tmp.path / "staged"
        shutil.copytree(self.card0, root)
        card = ref.HostCard(str(root))
        start_at = []
        orig = ref.write_plan

        def mark(c, plan):
            start_at.append(c.changes)
            return orig(c, plan)
        ref.write_plan = mark
        try:
            ref.update(card, self.site(), PUB, say=F.quiet)
        finally:
            ref.write_plan = orig
        span = card.changes - start_at[0]
        before, after = F.tree(self.card0), F.tree(self.oracle1)
        cuts = sorted(set(range(0, span, 3)) | {span - 2, span - 1})
        for k in cuts:
            run = self.tmp.path / ("cut%d" % k)
            shutil.copytree(self.card0, run)
            c = ref.HostCard(str(run))

            def cut(c2, plan, k=k):
                c2.cut_at = c2.changes + k
                return orig(c2, plan)
            ref.write_plan = cut
            try:
                with self.assertRaises(ref.PowerCut):
                    ref.update(c, self.site(), PUB, say=F.quiet)
            finally:
                ref.write_plan = orig
            c.cut_at = None
            if not c.exists("dot/NXC"):
                self.assertTrue(ref.rescue_launcher(c))
            ref.start(c, say=F.quiet)
            ref.start(c, say=F.quiet)
            now = F.tree(run)
            self.assertTrue(now in (before, after), "cut %d of %d after the commit: %s" % (k, span, F.diff(now, after)))
            if now == after:
                self.assertEqual(sorted(p.name for p in (run / "nxcupd").iterdir()), ["STATE.TXT", "U1.TXT"], k)
            if now == before:
                ref.update(c, self.site(), PUB, say=F.quiet)
                ref.start(c, say=F.quiet)
                self.assertEqual(F.diff(F.tree(run), after), [])
            shutil.rmtree(run)


if __name__ == "__main__":
    unittest.main()
