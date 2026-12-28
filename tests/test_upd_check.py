"""CHECK, part 6 of c:/dot/NXC (firmware/upd_check.asm): the update's check on the Z80 harness against
tools/nxc_update_ref.py's check(), card for card, byte for byte: STATE.TXT, U1.TXT and FILES.TXT as the reference
leaves them, and the line it says. The chip (NET, part 2) and the signature (VER1, part 4) are stood in for here by
Python (the harness's traps) against a site in a dict and a key made for the test; HASH (part 3) and CHECK run as they
are. Needs sjasmplus and the `z80` package.
"""
from __future__ import annotations

import hashlib
import shutil
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(HERE))
import nxc_harness as nh  # noqa: E402
import nxc_sign  # noqa: E402
import nxc_update_ref as ref  # noqa: E402
from install_harness import Card  # noqa: E402

HAVE = shutil.which("sjasmplus") is not None and nh.z80 is not None
SEED = bytes(range(32))                              # the test's own key: never the release key
PUB = nxc_sign.public_key(SEED)
NET_AT, VER_AT = 40960, 40960 + 2 * 8192            # parts 2 and 4 in the file
E = {"OK": 0, "NO_RECORD": 1, "NO_ANSWER": 2, "STATUS": 3, "NOT_GENUINE": 7, "OLDER": 8, "LIST_SIGNED": 9,
     "LIST_FORM": 10, "NEEDS": 12, "UP_TO_DATE": 20, "READY": 21, "LONG": 22, "NO_UPDATE": 27}
OLD, NEW = "2026-11-30 5085c54", "2026-12-04 abcd123"
CHECK_X, CHECK_Y = 16, 80                           # U's line (launch_view.asm)


def build() -> tuple[bytes, dict[str, int]]:
    """NXC as built, with NET and VER1 made stand-ins: each entry jumps to a place the test traps."""
    binary, symbols = nh.assemble()
    b = bytearray(binary)
    net = bytearray(8192)
    for k in range(4):
        net[3 * k:3 * k + 3] = bytes((0xC3,)) + (0x7F00 + 3 * k).to_bytes(2, "little")
    net[-4:] = b"NXN2"
    b[NET_AT:NET_AT + 8192] = net
    for k in range(2):
        b[VER_AT + 3 * k:VER_AT + 3 * k + 3] = bytes((0xC3,)) + (0x5F00 + 3 * k).to_bytes(2, "little")
    return bytes(b), symbols


def files_list(rid: str, files: dict[str, bytes], extra: bytes = b"") -> bytes:
    lines = [b"NXC files 1 " + rid.encode()]
    for path, data in files.items():
        lines.append(b"%s %08x %d c %s" % (hashlib.blake2s(data).hexdigest().encode(), zlib.crc32(data), len(data),
                                           path.encode()))
    return b"\r\n".join(lines) + b"\r\n" + extra


def record(rid: str, files: dict[str, bytes]) -> bytes:
    lines = [b"NXC installed " + rid.encode()]
    lines += [b"%08x %d %s" % (zlib.crc32(d), len(d), p.encode()) for p, d in files.items()]
    return b"\r\n".join(lines) + b"\r\n"


class FakeSite:
    """The site as the reference reads it."""

    def __init__(self, paths: dict[str, bytes]) -> None:
        self.paths = paths
        self.gets: list[str] = []

    def get(self, path, limit=1 << 20):
        self.gets.append(path)
        if path not in self.paths:
            raise ref.Failed("%s says 404" % ref.HOST)
        data = self.paths[path]
        if isinstance(data, int):                     # an HTTP status the site answers with
            raise ref.Failed("%s says %d" % (ref.HOST, data))
        if len(data) > limit:
            raise ref.Failed("%s is too long" % path)
        return data


class Stand:
    """NET and VER1 for the Z80, from the same site; what each was asked."""

    def __init__(self, site: dict[str, bytes], symbols: dict[str, int], open_ok=True, steps=3) -> None:
        self.site = site
        self.s = symbols
        self.open_ok = open_ok
        self.steps = steps
        self.calls: list[str] = []
        self.verified = 0

    def install(self, launcher: nh.Launcher) -> None:
        for k, fn in enumerate((self.net_open, self.net_close, self.net_get_mem, self.net_fetch)):
            launcher.trap(0x7F00 + 3 * k, fn)
        launcher.trap(0x5F00, self.v_start)
        launcher.trap(0x5F03, self.v_step)

    def text(self, l, name):
        return l.string(self.s[name])

    def net_open(self, l):
        self.calls.append("open %d" % l.m.c)
        l.m.a = 0 if self.open_ok else E["NO_ANSWER"]

    def net_close(self, l):
        self.calls.append("close")

    def net_get_mem(self, l):
        m = l.m
        path = self.text(l, "upd_url")
        self.calls.append("get " + path)
        status = 404 if path not in self.site else self.site[path]
        if isinstance(status, int):
            m.a = E["STATUS"]
            m.set_memory_block(self.s["upd_status"], status.to_bytes(2, "little"))
            return
        data = self.site[path]
        if len(data) > m.bc:
            m.a = E["LONG"]
            return
        m.set_memory_block(m.de, data)
        m.bc = len(data)
        m.a = 0

    def net_fetch(self, l):
        m = l.m
        path, into = self.text(l, "upd_url"), self.text(l, "upd_file")
        size = int.from_bytes(bytes(m.memory[self.s["upd_size"]:self.s["upd_size"] + 4]), "little")
        want = bytes(m.memory[self.s["upd_hash"]:self.s["upd_hash"] + 32])
        self.calls.append("fetch %s %s" % (path, into))
        if path not in self.site:
            m.a = E["STATUS"]
            return
        data = self.site[path]
        if len(data) != size or hashlib.blake2s(data).digest() != want:
            m.a = 11                                  # E_WRONG_COPY
            return
        folder, leaf = l.card.parent_and_name(into)
        (folder / leaf).write_bytes(data)
        m.a = 0

    def v_start(self, l):
        self.u1 = bytes(l.m.memory[l.m.de:l.m.de + 289])
        self.left = self.steps
        l.m.a = 0

    def v_step(self, l):
        if self.left:
            self.left -= 1
            l.m.a = 0
            return
        self.verified += 1
        f = nxc_sign.parse_announcement(self.u1)
        l.m.a = 1 if f and nxc_sign.verify(PUB, f["body"], f["sig"]) else 2


@unittest.skipUnless(HAVE, "needs sjasmplus and the z80 package")
class Check(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.binary, cls.symbols = build()

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def card(self, name: str, rec: bytes | None, extra: dict[str, bytes] | None = None) -> Path:
        root = self.tmp / name
        for sub in ("dot", "tmp", "nxc"):
            (root / sub).mkdir(parents=True)
        if rec is not None:
            (root / "nxc" / "INSTALLED.TXT").write_bytes(rec)
        for path, data in (extra or {}).items():
            p = root / path
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
        return root

    def site(self, rid=NEW, files=None, seq="20261204153000", needs=1, seed=SEED, list_extra=b"") -> dict[str, bytes]:
        files = files if files is not None else {"nxc/Alpha/Alpha.nxc": b"alpha 2", "nxc/Bravo/Bravo.nxc": b"bravo"}
        listing = files_list(rid, files, list_extra)
        u1 = nxc_sign.announce(seed, seq, rid, listing, needs)
        return {"/nxc/u1": u1, "/nxc/%s/FILES.TXT" % rid.replace(" ", "-"): listing}

    def tree(self, root: Path) -> dict[str, bytes]:
        """Every file of the card, but the launcher's own cache of the list."""
        return {str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob("*"))
                if p.is_file() and p.name != "LAUNCH.DAT"}

    def both(self, rec, site, extra=None, job="check", date=None, stand_kw=None):
        """The same card twice: the reference's check() on one, the Z80's on the other. Their lines and cards."""
        a, b = self.card("ref", rec, extra), self.card("z80", rec, extra)
        today = "%04d-%02d-%02d" % date if date else None
        try:
            line = ref.check(ref.HostCard(str(a)), FakeSite(dict(site)), PUB, today=today, manual=(job == "check"))
        except ref.Failed as e:
            line = str(e)
        stand = Stand(site, self.symbols, **(stand_kw or {}))
        m = nh.Launcher(self.binary, self.symbols, Card(b), steps=[("wait", 40)] * 12 + [("key", "space")])
        m.date = date
        stand.install(m)
        m.start("check")
        self.assertEqual(m.clean(), [])
        got = m.var("upd_result", 1)
        self.assertEqual(self.tree(b), self.tree(a))
        return line, got, stand, m

    def test_an_update_ready(self) -> None:
        """A new release, on a card with no state: the list fetched, checked and kept, the banner's counts."""
        old = {"nxc/Alpha/Alpha.nxc": b"alpha 1", "nxc/Gone/Gone.nxc": b"gone", "dot/NXC": b"launcher"}
        line, got, stand, m = self.both(record(OLD, old), self.site())
        self.assertEqual(line, "Update ready: 3 games, launcher. Press U")
        self.assertEqual(got, E["READY"])
        self.assertEqual(stand.verified, 1)
        self.assertIn("fetch /nxc/2026-12-04-abcd123/FILES.TXT c:/nxcupd/FILES.NEW", stand.calls)

    def test_kept_files_need_nothing_again(self) -> None:
        """A second check of the same release: U1.TXT is it (no verify), FILES.TXT is it (no fetch)."""
        old = {"nxc/Alpha/Alpha.nxc": b"alpha 1"}
        site = self.site()
        first = self.card("first", record(OLD, old))
        ref.check(ref.HostCard(str(first)), FakeSite(site), PUB, manual=True)
        extra = {str(p.relative_to(first)): p.read_bytes() for p in first.rglob("*") if p.is_file()}
        line, got, stand, m = self.both(None, site, extra)
        self.assertEqual(got, E["READY"])
        self.assertEqual(stand.verified, 0)
        self.assertFalse(any(c.startswith("fetch") for c in stand.calls))

    def test_up_to_date(self) -> None:
        line, got, stand, m = self.both(record(NEW, {}), self.site())
        self.assertEqual((line, got), ("Up to date", E["UP_TO_DATE"]))

    def test_no_update_available(self) -> None:
        """No announcement on the site yet (nxc/u1 answers 404): U says "No update available." and nothing else, in
        the launcher's green; any other status keeps its number. Nothing kept either way."""
        import test_nxc_launcher as TL
        site = self.site()
        del site["/nxc/u1"]
        line, got, stand, m = self.both(record(OLD, {}), site)
        self.assertEqual((line, got), ("No update available.", E["NO_UPDATE"]))
        said = [TL.read(s, CHECK_X, CHECK_Y, 37).strip() for s in m.shots]
        self.assertIn("No update available.", said)
        self.assertFalse(any("says" in s for s in said))
        for old in ("ref", "z80"):
            shutil.rmtree(self.tmp / old)
        line, got, stand, m = self.both(record(OLD, {}), dict(site, **{"/nxc/u1": 500}))
        self.assertEqual((line, got), ("updates.fogjaw.com says 500", E["STATUS"]))
        self.assertIn("updates.fogjaw.com says 500", [TL.read(s, CHECK_X, CHECK_Y, 37).strip() for s in m.shots])

    def test_a_404_for_the_file_list_keeps_its_number(self) -> None:
        site = self.site()
        del site["/nxc/2026-12-04-abcd123/FILES.TXT"]
        line, got, stand, m = self.both(record(OLD, {}), site)
        self.assertEqual((line, got), ("updates.fogjaw.com says 404", E["STATUS"]))

    def test_behind_the_list_no_update_available_says_nothing(self) -> None:
        import test_nxc_launcher as TL
        site = self.site()
        del site["/nxc/u1"]
        line, m, stand = self.bg(None, site=site)
        self.assertEqual(line, "No update available.")
        self.assertEqual(TL.read(m.shots[-1], 8, TL.KEYS1_Y, 38)[:5], "ENTER")

    def test_needs_install_nex(self) -> None:
        line, got, stand, m = self.both(record(OLD, {}), self.site(needs=3))
        self.assertEqual(got, E["NEEDS"])

    def test_a_release_for_this_client(self) -> None:
        """needs 02: too big for the launchers before this one, not for it."""
        line, got, stand, m = self.both(record(OLD, {}), self.site(needs=2))
        self.assertEqual(got, E["READY"])

    def test_not_genuine(self) -> None:
        """Signed by another key, or a byte changed: refused, nothing kept."""
        for site in (self.site(seed=bytes(32)), dict(self.site(), **{"/nxc/u1": self.site()["/nxc/u1"][:100] + b"9" +
                                                                    self.site()["/nxc/u1"][101:]})):
            with self.subTest():
                shutil.rmtree(self.tmp)
                self.tmp.mkdir()
                line, got, stand, m = self.both(record(OLD, {}), site)
                self.assertEqual((line, got), ("The update is not genuine", E["NOT_GENUINE"]))

    def test_older(self) -> None:
        state = b"NXC update state 1\r\nseen 20270101000000\r\nday 0000-00-00\r\nopens 0\r\nready -\r\n"
        line, got, stand, m = self.both(record(OLD, {}), self.site(), {"nxcupd/STATE.TXT": state})
        self.assertEqual(got, E["OLDER"])

    def test_list_not_signed(self) -> None:
        site = self.site()
        key = "/nxc/2026-12-04-abcd123/FILES.TXT"
        site[key] = site[key].replace(b"Bravo.nxc", b"Bravx.nxc")
        line, got, stand, m = self.both(record(OLD, {}), site)
        self.assertEqual(got, E["LIST_SIGNED"])

    def test_list_not_one(self) -> None:
        """Signed, but a line that breaks the rules: a path outside nxc/, a .. , a name twice."""
        for bad in ({"dot/OTHER": b"x"}, {"nxc/../x": b"x"}, {"nxc/a": b"1", "NXC/A": b"2"}):
            with self.subTest(bad=bad):
                shutil.rmtree(self.tmp)
                self.tmp.mkdir()
                line, got, stand, m = self.both(record(OLD, {}), self.site(files=bad))
                self.assertEqual((line, got), ("The file list is not one", E["LIST_FORM"]))

    def test_no_record(self) -> None:
        line, got, stand, m = self.both(None, self.site())
        self.assertEqual(got, E["NO_RECORD"])

    def update(self, rec, site, extra=None):
        """`.nxc update` on the Z80 and the reference's update() on a twin card: the line, the result, the card."""
        a, b = self.card("ref", rec, extra), self.card("z80", rec, extra)
        try:
            line = ref.update(ref.HostCard(str(a)), FakeSite(dict(site)), PUB, say=lambda *x: None)
        except ref.Failed as e:
            line = str(e)
        stand = Stand(site, self.symbols)
        m = nh.Launcher(self.binary, self.symbols, Card(b), steps=[("wait", 40)] * 12 + [("key", "space")])
        stand.install(m)
        m.start("update")
        self.assertEqual(m.clean(), [])
        return line, m.var("upd_result", 1), a, b

    def test_update_needs_the_loader(self) -> None:
        line, got, a, b = self.update(record(OLD, {}), self.site())
        self.assertEqual((line, got), ("nxc is not set up on this card: use INSTALL.NEX", 16))
        self.assertEqual(self.tree(b), self.tree(a))

    def test_update_up_to_date(self) -> None:
        line, got, a, b = self.update(record(NEW, {}), self.site(), {"dot/NXCLOAD": b"loader"})
        self.assertEqual((line, got), ("Up to date", E["UP_TO_DATE"]))
        self.assertEqual(self.tree(b), self.tree(a))

    def test_clips_and_loader(self) -> None:
        """The banner's other counts: the loader or its hand-off changed, each clip changed or gone."""
        old = {"dot/NXCLOAD": b"loader 1", "nxc/_games/SHOW.IDX": b"idx 1", "nxc/_games/SHOW01.PAK": b"pak 1"}
        new = {"dot/NXCLOAD": b"loader 2", "nxc/_games/SHOW.IDX": b"idx 2"}
        line, got, stand, m = self.both(record(OLD, old), self.site(files=new))
        self.assertEqual(line, "Update ready: loader, clips. Press U")

    def bg(self, state: bytes | None, date=None, site=None):
        """The check behind the list (UJ_CHECK_BG), against the reference's check() made as the launcher opens."""
        import test_nxc_launcher as TL
        rec = record(OLD, {"nxc/Alpha/Alpha.nxc": b"alpha 1"})
        games = "\r\n".join([TL.L.GAMES_MAGIC, TL.games_line("Alpha", "Alpha", "a.z80*10"), ""]).encode()
        extra = {"nxc/_games/GAMES.TXT": games, "nxc/Alpha/a.z80": bytes(10)}
        if state is not None:
            extra["nxcupd/STATE.TXT"] = state
        site = site or self.site()
        for old in ("ref", "z80"):
            shutil.rmtree(self.tmp / old, ignore_errors=True)
        a, b = self.card("ref", rec, extra), self.card("z80", rec, extra)
        today = "%04d-%02d-%02d" % date if date and 2026 <= date[0] <= 2099 else None     # (the RTC's years)
        try:
            line = ref.check(ref.HostCard(str(a)), FakeSite(dict(site)), PUB, today=today, manual=False)
        except ref.Failed as e:
            line = str(e)
        stand = Stand(site, self.symbols)
        m = nh.Launcher(self.binary, self.symbols, Card(b), steps=[("wait", 50)] * 6 + [("key", "space")])
        m.date = date
        stand.install(m)
        m.start(None)
        self.assertEqual(m.clean(), [])
        self.assertEqual(self.tree(b), self.tree(a))
        return line, m, stand

    def test_behind_the_list(self) -> None:
        """With no clock, every 4th open; with one, once a date. Not due: an open counted, the banner from STATE.TXT,
        no network. Due: the check, its banner over the footer."""
        import test_nxc_launcher as TL
        ready = b"ready 2026-12-04 abcd123 3 1 0 0 12"
        head = b"NXC update state 1\r\nseen 20261204153000\r\nday %s\r\nopens %d\r\n%s\r\n"
        line, m, stand = self.bg(head % (b"0000-00-00", 1, ready))
        self.assertEqual(stand.calls, [])
        self.assertEqual(line, "Update ready: 3 games, launcher. Press U")
        self.assertEqual(TL.read(m.shots[-1], 8, TL.KEYS1_Y, 38), "Update ready: 3 games, launcher.")
        self.assertEqual(TL.read(m.shots[-1], 8, TL.KEYS2_Y, 38), "Press U")
        line, m, stand = self.bg(head % (b"0000-00-00", 3, b"ready -"))
        self.assertEqual(stand.calls[:2], ["open 0", "get /nxc/u1"])
        self.assertEqual(TL.read(m.shots[-1], 8, TL.KEYS1_Y, 38), "Update ready: 2 games. Press U")
        line, m, stand = self.bg(head % (b"2026-12-05", 0, b"ready -"), date=(2026, 12, 5))
        self.assertEqual(stand.calls, [])
        line, m, stand = self.bg(head % (b"2026-12-04", 0, b"ready -"), date=(2026, 12, 5))
        self.assertIn("get /nxc/u1", stand.calls)
        line, m, stand = self.bg(None, date=(2025, 12, 5))       # a clock out of range: none
        self.assertIn("get /nxc/u1", stand.calls)

    def test_no_banner_for_a_release_the_card_has(self) -> None:
        """STATE.TXT's ready names the release the record has (INSTALL.NEX's UPDATE since): not due, and no banner."""
        import test_nxc_launcher as TL
        head = b"NXC update state 1\r\nseen 20261204153000\r\nday 0000-00-00\r\nopens 0\r\n%s\r\n"
        line, m, stand = self.bg(head % b"ready 2026-11-30 5085c54 3 1 0 0 12")      # the record's own release
        self.assertEqual((line, stand.calls), (None, []))
        self.assertEqual(TL.read(m.shots[-1], 8, TL.KEYS1_Y, 38)[:5], "ENTER")

    def test_behind_the_list_a_release_that_needs_install_nex(self) -> None:
        import test_nxc_launcher as TL
        line, m, stand = self.bg(None, site=self.site(needs=3))
        self.assertEqual(line, "A new release needs INSTALL.NEX: see github.com/jattree/nxc")
        self.assertEqual(TL.read(m.shots[-1], 8, TL.KEYS1_Y, 38), "A new release needs INSTALL.NEX: see")
        self.assertEqual(TL.read(m.shots[-1], 8, TL.KEYS2_Y, 38), "github.com/jattree/nxc")

    def test_behind_the_list_says_nothing_on_failure(self) -> None:
        import test_nxc_launcher as TL
        line, m, stand = self.bg(None, site=self.site(seed=bytes(32)))
        self.assertEqual(line, "The update is not genuine")
        self.assertEqual(TL.read(m.shots[-1], 8, TL.KEYS1_Y, 38)[:5], "ENTER")


if __name__ == "__main__":
    unittest.main()
