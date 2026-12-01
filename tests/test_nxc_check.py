"""`.nxc check` (firmware/net.asm, part 2 of c:/dot/NXC) on the Z80 harness with a fake Wi-Fi chip
(tests/nxc_harness.py, FakeESP), against tools/nxc_check.py: the record read, the chip's AT dialogue and its echo put
back, the GETs as they are sent, the answers taken as +IPD pieces, the release's list counted against the record (new,
updated, removed), and each way it can fail, with BASIC as it was after. The list is a real one, as
tools/make_release.py makes it. Needs sjasmplus and the `z80` package.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(HERE))
import nxc_check as C  # noqa: E402
import nxc_harness as nh  # noqa: E402
import test_nxc_launcher as T  # noqa: E402
from install_harness import Card  # noqa: E402

ID = ("2026-11-30", "5085c54")
LATEST = b"2026-11-30-5085c54\r\n292 files\r\n11120286 bytes\r\n"
CHECK_Y = 80


def release_list() -> bytes:
    """The release's RELEASE.TXT as make_release.py writes it, its first line given this test's id."""
    with tempfile.TemporaryDirectory() as d:
        subprocess.run([sys.executable, str(ROOT / "tools" / "make_release.py"), d, "--no-zip", "--no-history"],
                       check=True, capture_output=True)
        data = (Path(d) / "nxc-install" / "RELEASE.TXT").read_bytes()
    return b"NXC release %s %s\r\n" % (ID[0].encode(), ID[1].encode()) + data.split(b"\r\n", 1)[1]


RELEASE = release_list() if shutil.which("sjasmplus") else b""


def record_of(release: bytes, rid=ID) -> bytes:
    return b"NXC installed %s %s\r\n" % (rid[0].encode(), rid[1].encode()) + release.split(b"\r\n", 1)[1]


def older(release: bytes) -> bytes:
    """A record of an older release: two files it no longer has, three of another CRC or size, one the release does
    not have, and a path of a different case."""
    lines = release.split(b"\r\n")[1:-1]
    keep = lines[2:]                                   # (the release's first two: new to this card)
    keep[0] = b"00000000" + keep[0][8:]
    keep[5] = keep[5].replace(b" ", b" 1", 1)          # another size: 1 before its digits
    keep[9] = keep[9][:9] + b"7" + keep[9][10:]
    keep.append(b"12345678 99 nxc/Gone (1985)(Nobody)/Gone (1985)(Nobody).nxc")
    keep[20] = keep[20][:18] + keep[20][18:].upper()
    return b"NXC installed 2026-11-24 1234567\r\n" + b"\r\n".join(keep) + b"\r\n"


class Base(T.Base):
    def run_check(self, record: bytes | None, esp: nh.FakeESP | None, steps=(("wait", 400), ("key", "x")),
                  argument="check", **kw) -> nh.Launcher:
        files = {} if record is None else {"nxc/INSTALLED.TXT": record}
        shutil.rmtree(self.tmp / "card", ignore_errors=True)
        root = self.card([], files)
        m = nh.Launcher(self.binary, self.symbols, Card(root), steps=list(steps), esp=esp, **kw).start(argument)
        self.assertEqual(m.clean(), [])
        return m

    def page(self, m, at=-1) -> list[str]:
        """The check page's lines as shown, and its last line, the card's release."""
        rows = m.shots[at]
        lines = [T.read(rows, 16, CHECK_Y + 12 * k, 38) for k in range(3)]
        return [l for l in lines if l], T.read(rows, 16, CHECK_Y + 48, 38)

    def says(self, record, esp) -> list[str]:
        """What tools/nxc_check.py says of the same card and site."""
        def fetch(path):
            esp2 = nh.FakeESP(files=esp.files, answers=esp.answers)
            esp2.connected = True
            esp2.send_left = 0
            esp2.request = bytearray(C.request(path))
            esp2.sent()
            raw = bytes(esp2.rx)
            out, i = b"", 0
            while True:                                    # the +IPD pieces back to the answer
                i = raw.find(b"+IPD,", i)
                if i < 0:
                    return out
                j = raw.index(b":", i)
                n = int(raw[i + 5:j])
                out += raw[j + 1:j + 1 + n]
                i = j + 1 + n
        return C.says(record, fetch)


class TestReference(unittest.TestCase):
    def test_latest(self) -> None:
        self.assertEqual(C.parse_latest(LATEST), ID)
        for bad in (b"<!DOCTYPE html>\n<html>", b"2026-11-30-5085c54\r\n", b"2026-11-30-5085C54\r\n1 files\r\n2 bytes\r\n",
                    b"2026-11-30-5085c54\r\n1 bytes\r\n2 files\r\n"):
            with self.assertRaises(C.Failed):
                C.parse_latest(bad)

    def test_http(self) -> None:
        self.assertEqual(C.parse_http(b"HTTP/1.1 200 OK\r\nContent-Length: 3\r\n\r\nabcdef"), (200, b"abc"))
        self.assertEqual(C.parse_http(b"HTTP/1.1 404 Not Found\r\n\r\n<html>")[0], 404)
        for bad in (b"HTTP/1.1 200 OK\r\nContent-Length: 9\r\n\r\nabc", b"junk", b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n3\r\nabc"):
            with self.assertRaises(C.Failed):
                C.parse_http(bad)

    def test_compare(self) -> None:
        rel = {b"a": (1, 1), b"b": (2, 2), b"c": (3, 3)}
        rec = {b"b": (2, 2), b"c": (3, 4), b"d": (5, 5)}
        self.assertEqual(C.compare(rel, rec), (1, 1, 1))

    def test_request(self) -> None:
        self.assertEqual(C.request("/nxc/latest"),
                         b"GET /nxc/latest HTTP/1.1\r\nHost: updates.fogjaw.com\r\nConnection: close\r\n\r\n")


class TestCheck(Base):
    def site(self, **kw) -> nh.FakeESP:
        return nh.FakeESP(files={"/nxc/latest": LATEST, "/nxc/%s-%s/RELEASE.TXT" % ID: RELEASE}, **kw)

    def test_up_to_date(self) -> None:
        esp = self.site()
        record = record_of(RELEASE)
        m = self.run_check(record, esp)
        lines, card = self.page(m)
        self.assertEqual(lines, self.says(record, esp))
        self.assertEqual(lines, ["Up to date", "release 2026-11-30 5085c54"])
        self.assertEqual(card, "This card: release 2026-11-30 5085c54")
        self.assertEqual(esp.requests, [C.request("/nxc/latest")])
        self.assertEqual(esp.echo, esp.echo_at_start)          # its echo as it was
        self.assertIn(b"ATE0", esp.commands)
        self.assertEqual(m.integer_vars, {6: 0})

    def test_what_an_update_brings(self) -> None:
        esp = self.site(echo=False)
        record = older(RELEASE)
        m = self.run_check(record, esp)
        lines, card = self.page(m)
        want = self.says(record, esp)
        self.assertEqual(want, ["Update available:", "release 2026-11-30 5085c54", "2 new, 3 updated, 1 removed"])
        self.assertEqual(lines, want)
        self.assertEqual(card, "This card: release 2026-11-24 1234567")
        self.assertEqual(esp.requests, [C.request("/nxc/latest"), C.request("/nxc/2026-11-30-5085c54/RELEASE.TXT")])
        self.assertNotIn(b"ATE0", esp.commands)                 # its echo was off: left so

    def test_a_release_with_a_clip_file_a_game_fits(self) -> None:
        """The table holds 656 of the record's files: a release with a clip file for each of 141 games (about 440
        files) is counted as tools/nxc_check.py counts it; a record of 657 says it is too long."""
        clips = b"".join(b"%08x %d nxc/_games/SHOW/%s/%08X.PAK\r\n" % (n * 7919, 4000 + n, b"ABCDEFGH"[n % 8:n % 8 + 1], n)
                         for n in range(141))
        big = RELEASE + clips
        self.assertGreater(big.count(b"\r\n"), 430)
        esp = nh.FakeESP(files={"/nxc/latest": LATEST, "/nxc/%s-%s/RELEASE.TXT" % ID: big}, echo=False)
        record = older(big)
        lines, _ = self.page(self.run_check(record, esp))
        self.assertEqual(lines, self.says(record, esp))
        self.assertEqual(lines[0], "Update available:")
        full = b"NXC installed 2026-11-24 1234567\r\n" + b"".join(
            b"%08x 1 nxc/x/%d.nxc\r\n" % (n, n) for n in range(C.ENTRIES_MAX + 1))
        esp = nh.FakeESP(files={"/nxc/latest": LATEST, "/nxc/%s-%s/RELEASE.TXT" % ID: big}, echo=False)
        lines, _ = self.page(self.run_check(full, esp))
        self.assertEqual(lines, self.says(full, esp))
        self.assertEqual(lines, ["c:/nxc/INSTALLED.TXT is too long"])

    def test_small_pieces(self) -> None:
        """The answer in pieces of 100 bytes, as a slow chip might send it."""
        esp = self.site()
        record = older(RELEASE)
        import nxc_check
        frames = nxc_check.esp_frames
        try:
            nxc_check.esp_frames = lambda raw: frames(raw, 100)
            m = self.run_check(record, esp)
        finally:
            nxc_check.esp_frames = frames
        self.assertEqual(self.page(m)[0], self.says(record, esp))

    def test_failures(self) -> None:
        record = record_of(RELEASE, ("2026-11-01", "abcdef0"))
        html = b"<!DOCTYPE html>\n<html>\n</html>\n"
        cases = [
            ("no chip", None, ["The Wi-Fi chip does not answer"]),
            ("no connection", nh.FakeESP(files={"/nxc/latest": LATEST}, connect=False), ["Cannot reach updates.fogjaw.com"]),
            ("404", nh.FakeESP(files={}), ["updates.fogjaw.com says 404"]),
            ("not a release", nh.FakeESP(files={"/nxc/latest": html}), ["The site does not name a release"]),
            ("its list 404", nh.FakeESP(files={"/nxc/latest": LATEST}), ["updates.fogjaw.com says 404"]),
            ("not its list", nh.FakeESP(files={"/nxc/latest": LATEST, "/nxc/%s-%s/RELEASE.TXT" % ID: record}),
             ["The release list is not one"]),
            ("cut short", nh.FakeESP(answers={"/nxc/latest": b"HTTP/1.1 200 OK\r\nContent-Length: 90\r\n\r\n" + LATEST}),
             ["No answer from updates.fogjaw.com"]),
            ("in pieces", nh.FakeESP(answers={"/nxc/latest": b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n"}),
             ["The answer came in pieces"]),
            ("no answer", nh.FakeESP(answers={"/nxc/latest": None}), ["No answer from updates.fogjaw.com"]),
        ]
        for name, esp, want in cases:
            with self.subTest(name):
                m = self.run_check(record, esp, steps=(("wait", 900), ("key", "x")))
                self.assertEqual(self.page(m)[0], want)
                if esp is not None and name not in ("no answer", "no connection"):     # (not the reference's)
                    self.assertEqual(self.says(record, esp), want)
                if esp is not None:
                    self.assertFalse(esp.connected)

    def test_no_record(self) -> None:
        esp = self.site()
        m = self.run_check(None, esp)
        self.assertEqual(self.page(m), (["No record: c:/nxc/INSTALLED.TXT"], ""))
        self.assertEqual(esp.commands, [])                      # nothing asked of the chip
        self.assertEqual(self.says(None, esp), ["No record: c:/nxc/INSTALLED.TXT"])

    def test_break_stops_it(self) -> None:
        m = self.run_check(record_of(RELEASE), None, steps=(("wait", 20), ("key", "caps+space", 20), ("wait", 300),
                                                              ("key", "x")))
        self.assertEqual(self.page(m)[0], ["Stopped"])

    def test_fire_goes_back(self) -> None:
        """The joystick's fire, as any key, ends the page; a button held all along does not."""
        m = self.run_check(record_of(RELEASE), self.site(), steps=(("wait", 400), ("key", "joy_fire")), pad=0x80)
        self.assertEqual(self.page(m)[0], ["Up to date", "release 2026-11-30 5085c54"])
        self.assertEqual(m.integer_vars, {6: 0})

    def test_u_in_the_launcher(self) -> None:
        esp = self.site()
        lines = [T.games_line("Alpha", "Alpha", "a.z80*10")]
        root = self.card(lines, {"nxc/Alpha/a.z80": bytes(10), "nxc/INSTALLED.TXT": record_of(RELEASE)})
        m = nh.Launcher(self.binary, self.symbols, Card(root), esp=esp,
                        steps=[("wait", 10), ("key", "u"), ("wait", 400), ("key", "x"), ("wait", 10),
                               ("key", "u"), ("wait", 400), ("key", "x"), ("wait", 10), ("key", "space")]).start()
        self.assertEqual(m.clean(), [])
        self.assertEqual(self.page(m, 3)[0], ["Up to date", "release 2026-11-30 5085c54"])
        self.assertEqual(self.page(m, 7)[0], ["Up to date", "release 2026-11-30 5085c54"])
        self.assertEqual(T.read(m.shots[5], T.LIST_X, T.LIST_Y, 17), "Alpha")
        self.assertEqual(len(m.esp.requests), 2)                # the part read once, run twice
        self.assertEqual(m.integer_vars, {6: 0})

    def test_the_uart_at_115200(self) -> None:
        """The prescaler for 115200 at this video timing (NextREG $11 0: 243), as NXCNET sets it."""
        m = self.run_check(record_of(RELEASE), self.site())
        self.assertEqual(m.uart_prescaler[:2], [243 & 0x7F, 0x80 | 243 >> 7])


if __name__ == "__main__":
    unittest.main()
