"""NET, the update's network part (firmware/net.asm, part 2 of c:/dot/NXC), on the Z80 harness through DLTEST
(firmware/dltest.asm), against the fake Wi-Fi chip by time (tests/fake_esp.py): bytes at 115200 into a 512-byte
receive buffer that drops what overflows, with the 28 MHz wait state counted, card writes taking the time they take
on a Next. spec/UPDATE-PROTOCOL.md, "The fetch", and spec/UPDATE-PARTS.md, "NET, part 2": the file on the card byte
for byte, the hash checked as the bytes come, a Range from the file's length after anything that ends an answer
early, no byte fetched twice, every failure's code, BREAK keeping what came. Needs sjasmplus and the `z80` package.
"""
from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "tools"))
try:
    import z80  # noqa: F401
except ImportError:
    z80 = None

import fake_esp as fe  # noqa: E402

E_OK, E_NO_ANSWER, E_STATUS, E_PIECES, E_NO_LENGTH, E_RANGE = 0, 2, 3, 4, 5, 6
E_WRONG_COPY, E_STOPPED, E_LONG = 11, 14, 22
PATH = "/f.bin"
URL = "http://10.0.0.2" + PATH
PRT = ("nxcupd", "DLTEST.PRT")
READY = shutil.which("sjasmplus") is not None and z80 is not None
if READY:
    import dl_harness as dh
    from install_harness import Card
    BINARY, SYMBOLS = dh.assemble()


class TestFakeESP(unittest.TestCase):
    """The fake chip itself: the wire's time, the buffer's overflow, the site's answers."""

    def test_wire_and_buffer(self) -> None:
        esp = fe.SiteESP({})
        esp.send(0, bytes(600), ms=0)
        self.assertEqual(esp.status(fe.T_BYTE * 10 + 1) & 1, 1)
        self.assertEqual(len(esp.rx), 10)                    # ten bytes in ten byte times
        esp.advance(fe.T_BYTE * 600 + 1)                     # nobody reads: 512 kept, the rest lost
        self.assertEqual((len(esp.rx), esp.lost), (512, 88))
        self.assertEqual(esp.status(fe.T_BYTE * 600 + 2) & 12, 12)

    def answer(self, esp: fe.SiteESP, request: bytes) -> bytes:
        """What the chip sends for a request, read as it comes, the +IPD pieces' bytes joined."""
        esp.connected = True
        esp.request = bytearray(request)
        esp.sent(0)
        raw, t = bytearray(), 0.0
        while esp.queue or esp.rx:
            t += fe.T_BYTE
            while esp.status(t) & 1:
                raw.append(esp.read(t))
        raw = bytes(raw)
        self.assertEqual(esp.lost, 0)
        self.assertTrue(raw.endswith(b"CLOSED\r\n"))
        out, i = b"", 0
        while True:
            i = raw.find(b"+IPD,", i)
            if i < 0:
                return out
            j = raw.index(b":", i)
            n = int(raw[i + 5:j])
            out += raw[j + 1:j + 1 + n]
            i = j + 1 + n

    def test_range(self) -> None:
        esp = fe.SiteESP({PATH: bytes(range(256)) * 4}, pieces=[100])
        got = self.answer(esp, b"GET /f.bin HTTP/1.1\r\nRange: bytes=1000-1023\r\n\r\n")
        head, _, body = got.partition(b"\r\n\r\n")
        self.assertTrue(head.startswith(b"HTTP/1.1 206 Partial Content"))
        self.assertIn(b"Content-Range: bytes 1000-1023/1024", head)
        self.assertIn(b"Content-Length: 24", head)
        self.assertEqual(body, (bytes(range(256)) * 4)[1000:])
        self.assertGreater(len(head), 600)                    # about GitHub Pages' 700


@unittest.skipUnless(READY, "needs sjasmplus and the z80 package")
class Base(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        (self.tmp / "card").mkdir()

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def card_file(self) -> bytes | None:
        p = self.tmp / "card" / PRT[0] / PRT[1]
        return p.read_bytes() if p.exists() else None

    def put(self, data: bytes) -> None:
        (self.tmp / "card" / PRT[0]).mkdir(exist_ok=True)
        (self.tmp / "card" / PRT[0] / PRT[1]).write_bytes(data)

    def fetch(self, data: bytes, args: str = "-k", esp: fe.SiteESP | None = None, **kw) -> "dh.DotRun":
        esp = esp or fe.SiteESP({PATH: data})
        r = dh.DotRun(dh.with_file(BINARY, SYMBOLS, data), SYMBOLS, Card(self.tmp / "card"), esp, **kw)
        r.start(f"{args} {URL}", 1200)
        self.assertEqual(r.clean(), [])
        known = (b"AT", b"ATE0", b"ATE1", b"AT+CIPMUX=0", b"AT+GMR", b"AT+UART_CUR?", b"AT+CIPCLOSE")
        for c in esp.commands:                               # nothing but whole commands (no stray bytes)
            self.assertTrue(c in known or c.startswith((b"AT+CIPSTART=", b"AT+CIPSEND=")), c)
        r.esp_ = esp
        r.result = r.m.memory[SYMBOLS["r_fetch"]]
        return r

    def net(self, r, name: str, size: int = 1) -> int:
        return r.var("net." + name, size)

    def starts(self, esp: fe.SiteESP) -> list:
        return [e["first"] for e in esp.log]


class TestFetch(Base):
    def test_whole_file_no_byte_lost(self) -> None:
        data = dh.site_file(40000)
        r = self.fetch(data)
        self.assertEqual(r.result, E_OK)
        self.assertEqual(self.card_file(), data)
        self.assertEqual(self.starts(r.esp_), [None])         # one GET, no Range: nothing on the card before
        self.assertEqual(r.esp_.lost, 0)
        self.assertLess(r.esp_.fifo_max, 512)
        self.assertEqual(self.net(r, "n_lost"), 0)
        self.assertIn("Result: OK, hash right", r.printed)
        self.assertEqual(r.var("upd_got", 4), len(data))

    def test_the_40ms_rule_at_the_wires_speed(self) -> None:
        """The site as fast as the wire, pieces of every size, card writes of 30 ms now and then: nothing lost."""
        data = dh.site_file(60000)
        for kw in ({"gap_ms": (0, 0)}, {"gap_ms": (0, 0), "pieces": [(1, 1460)]}, {"gap_ms": (0, 5), "pieces": [(500, 2920)]}):
            with self.subTest(**{k: str(v) for k, v in kw.items()}):
                shutil.rmtree(self.tmp / "card" / "nxcupd", ignore_errors=True)
                esp = fe.SiteESP({PATH: data}, seed=3, **kw)
                r = self.fetch(data, esp=esp, slow_writes={i: 25 for i in range(0, 60, 7)})
                self.assertEqual(r.result, E_OK)
                self.assertEqual(self.card_file(), data)
                self.assertEqual(esp.lost, 0)
                self.assertEqual(self.net(r, "n_lost"), 0)
                gap, pc, _ = r.longest_look
                self.assertLess(gap, fe.FIFO * fe.T_BYTE)       # read before 512 bytes could come (44 ms)
                firsts = self.starts(esp)
                self.assertEqual(firsts, sorted(firsts, key=lambda f: f or 0))

    def test_the_echo_as_it_was(self) -> None:
        data = dh.site_file(3000)
        for echo in (True, False):
            with self.subTest(echo=echo):
                shutil.rmtree(self.tmp / "card" / "nxcupd", ignore_errors=True)
                esp = fe.SiteESP({PATH: data}, echo=echo)
                r = self.fetch(data, esp=esp)
                self.assertEqual(r.result, E_OK)
                self.assertEqual(esp.echo, echo)
                self.assertEqual(b"ATE0" in esp.commands, echo)
                self.assertIn(b"AT+CIPMUX=0", esp.commands)

    def test_no_chip(self) -> None:
        class Mute(fe.SiteESP):
            def command(self, now, c):
                self.commands.append(c)
        esp = Mute({})
        r = self.fetch(b"x", esp=esp)
        self.assertEqual(r.m.memory[SYMBOLS["r_open"]], E_NO_ANSWER)
        self.assertEqual(esp.commands, [b"AT", b"AT"])
        self.assertIn("No answer from the Wi-Fi chip", r.printed)

    def test_resume_from_a_partial_file(self) -> None:
        data = dh.site_file(30000)
        self.put(data[:12345])
        r = self.fetch(data)
        self.assertEqual(r.result, E_OK)
        self.assertEqual(self.card_file(), data)
        self.assertEqual(self.starts(r.esp_), [12345])        # Range from the file's length, its bytes hashed again
        self.assertEqual(r.esp_.log[0]["last"], len(data) - 1)
        self.assertEqual(r.esp_.log[0]["body"], len(data) - 12345)

    def test_a_partial_file_longer_than_the_file(self) -> None:
        data = dh.site_file(5000)
        self.put(dh.site_file(6000))
        r = self.fetch(data)
        self.assertEqual(r.result, E_OK)
        self.assertEqual(self.card_file(), data)
        self.assertEqual(self.starts(r.esp_), [None])

    def test_a_whole_partial_file_is_only_checked(self) -> None:
        data = dh.site_file(3000)
        self.put(data)
        r = self.fetch(data)
        self.assertEqual((r.result, r.esp_.log), (E_OK, []))

    def test_drops_go_on_from_the_byte_they_ended_at(self) -> None:
        """A connection that ends at any byte: the next GET asks from exactly there; no byte comes twice."""
        data = dh.site_file(24000)
        cuts = [1, 1459, 1460, 5000, 9999, 16384, 23999]
        esp = fe.SiteESP({PATH: data}, faults=[{"kind": "drop", "at": c} for c in cuts])
        r = self.fetch(data, esp=esp)
        self.assertEqual(r.result, E_OK)
        self.assertEqual(self.card_file(), data)
        self.assertEqual(self.starts(esp), [None] + cuts)
        self.assertEqual(sum(e["body"] for e in esp.log), len(data))      # no byte fetched twice

    def test_three_empty_answers_are_no_answer(self) -> None:
        data = dh.site_file(8000)
        for kind in ("silent", "refuse"):
            with self.subTest(kind=kind):
                shutil.rmtree(self.tmp / "card" / "nxcupd", ignore_errors=True)
                esp = fe.SiteESP({PATH: data}, faults=[{"kind": "drop", "at": 3000},
                                                       {"kind": kind, "times": 3, "from": 1}])
                r = self.fetch(data, esp=esp)
                self.assertEqual(r.result, E_NO_ANSWER)
                self.assertEqual(self.card_file(), data[:3000])  # what came is kept, as fetch_part keeps it
                self.assertEqual(r.var("upd_got", 4), 3000)

    def test_two_empty_answers_then_one(self) -> None:
        data = dh.site_file(8000)
        esp = fe.SiteESP({PATH: data}, faults=[{"kind": "drop", "at": 3000}, {"kind": "silent", "times": 2, "from": 1}])
        r = self.fetch(data, esp=esp)
        self.assertEqual(r.result, E_OK)
        self.assertEqual(self.starts(esp), [None, 3000, 3000, 3000])

    def test_quiet_and_a_short_stall(self) -> None:
        data = dh.site_file(12000)
        esp = fe.SiteESP({PATH: data}, faults=[{"kind": "stall", "at": 4000, "ms": 4000}])
        r = self.fetch(data, esp=esp)                         # 4 s: waited for (10 s in the foreground)
        self.assertEqual((r.result, self.starts(esp)), (E_OK, [None]))
        shutil.rmtree(self.tmp / "card" / "nxcupd")
        esp = fe.SiteESP({PATH: data}, faults=[{"kind": "stall", "at": 4000, "ms": 12000}])
        r = self.fetch(data, esp=esp)                         # 12 s: quiet, gone on with a Range
        self.assertEqual(r.result, E_OK)
        self.assertEqual(self.card_file(), data)
        self.assertEqual(len(esp.log), 2)
        self.assertEqual(self.net(r, "n_quiets"), 1)
        self.assertLessEqual(esp.log[1]["first"], 4000)

    def test_background_waits_are_shorter(self) -> None:
        data = dh.site_file(12000)
        esp = fe.SiteESP({PATH: data}, faults=[{"kind": "stall", "at": 4000, "ms": 7000}])
        r = self.fetch(data, args="-k -b", esp=esp)           # 7 s: past the background's 5 s
        self.assertEqual(r.result, E_OK)
        self.assertEqual(len(esp.log), 2)

    def test_a_wrong_copy_is_fetched_once_more(self) -> None:
        data = dh.site_file(10000)
        esp = fe.SiteESP({PATH: data}, faults=[{"kind": "corrupt", "at": 7777}])
        r = self.fetch(data, esp=esp)
        self.assertEqual(r.result, E_OK)
        self.assertEqual(self.card_file(), data)
        self.assertEqual(self.starts(esp), [None, None])      # deleted, then from its start
        esp = fe.SiteESP({PATH: data}, faults=[{"kind": "corrupt", "at": 5, "times": 2}])
        shutil.rmtree(self.tmp / "card" / "nxcupd")
        r = self.fetch(data, esp=esp)
        self.assertEqual(r.result, E_WRONG_COPY)
        self.assertIsNone(self.card_file())

    def test_a_200_to_a_range_begins_again_once(self) -> None:
        data = dh.site_file(9000)
        self.put(data[:4000])
        esp = fe.SiteESP({PATH: data}, faults=[{"kind": "ignore_range"}])
        r = self.fetch(data, esp=esp)
        self.assertEqual(r.result, E_OK)
        self.assertEqual(self.card_file(), data)
        self.put(data[:4000])
        esp = fe.SiteESP({PATH: data}, faults=[{"kind": "ignore_range", "times": 0}, {"kind": "drop", "at": 2000}])
        r = self.fetch(data, esp=esp)                         # a second 200 to a Range in one fetch
        self.assertEqual(r.result, E_RANGE)

    def test_answers_that_cannot_be_used(self) -> None:
        data = dh.site_file(6000)
        cases = [({"kind": "wrong_range"}, E_RANGE, True), ({"kind": "wrong_total"}, E_WRONG_COPY, True),
                 ({"kind": "chunked"}, E_PIECES, False), ({"kind": "no_length"}, E_NO_LENGTH, False),
                 ({"kind": "status", "code": 404}, E_STATUS, False), ({"kind": "status", "code": 503}, E_STATUS, True)]
        for fault, code, partial in cases:
            with self.subTest(fault=str(fault)):
                shutil.rmtree(self.tmp / "card" / "nxcupd", ignore_errors=True)
                if partial:
                    self.put(data[:100])
                esp = fe.SiteESP({PATH: data}, faults=[fault])
                r = self.fetch(data, esp=esp)
                self.assertEqual(r.result, code)
                if code == E_STATUS:
                    self.assertEqual(r.var("upd_status"), fault["code"])
                self.assertEqual(self.card_file(), data[:100] if partial else None)

    def test_a_wrong_length_is_a_wrong_copy(self) -> None:
        data = dh.site_file(6000)
        esp = fe.SiteESP({PATH: data + b"x"})
        r = self.fetch(data, esp=esp)
        self.assertEqual(r.result, E_WRONG_COPY)


class TestTask(Base):
    def test_the_launcher_ends_the_task(self) -> None:
        """task_yield's carry: E_CANCEL, the connection and the file closed, what came kept; task_yield then
        returns carry at once, and the clean-up's waits still run."""
        data = dh.site_file(30000)
        esp = fe.SiteESP({PATH: data})
        r = self.fetch(data, esp=esp, pokes={"cancel_after": 120})
        self.assertEqual(r.result, 19)                       # E_CANCEL
        self.assertEqual(r.handles.keys(), {dh.nh.OWN_HANDLE})
        self.assertEqual(esp.commands[-2:], [b"AT+CIPCLOSE", b"ATE1"])
        kept = self.card_file()
        self.assertTrue(0 < len(kept) < len(data))
        self.assertEqual(kept, data[:len(kept)])

    def test_stack(self) -> None:
        """NET's own use of the task's stack (spec/UPDATE-PARTS.md: 160 at most with NextZXOS's)."""
        data = dh.site_file(20000)
        esp = fe.SiteESP({PATH: data}, faults=[{"kind": "drop", "at": 7000}])
        r = self.fetch(data, esp=esp)
        used = dh.STACK_TOP - r.stack_low                    # (DLTEST's call to NET and the interrupt included)
        print("\nNET's stack use, the interrupt's and DLTEST's call included:", used, "bytes", file=sys.stderr)
        self.assertLessEqual(used, 64, used)


class TestSiteTxt(Base):
    def test_a_test_build_asks_the_site_in_site_txt(self) -> None:
        """With UPD_TEST: c:/nxcupd/SITE.TXT's "HOST PORT" in place of the site; without it, or without the file,
        the site as it was."""
        data = dh.site_file(2000)
        binary, symbols = dh.assemble("UPD_TEST")
        for text, host in ((b"192.168.1.20 8080\r\n", b'"192.168.1.20",8080'), (None, b'"10.0.0.2",80'),
                           (b"nonsense", b'"10.0.0.2",80'), (b"10.1.1.1 \r\n", b'"10.0.0.2",80')):
            with self.subTest(text=text):
                shutil.rmtree(self.tmp / "card" / "nxcupd", ignore_errors=True)
                (self.tmp / "card" / "nxcupd").mkdir()
                if text is not None:
                    (self.tmp / "card" / "nxcupd" / "SITE.TXT").write_bytes(text)
                esp = fe.SiteESP({PATH: data})
                r = dh.DotRun(dh.with_file(binary, symbols, data), symbols, Card(self.tmp / "card"), esp)
                r.start(f"-k {URL}", 600)
                self.assertEqual(r.clean(), [])
                self.assertEqual(r.m.memory[symbols["r_fetch"]], E_OK)
                start = next(c for c in esp.commands if c.startswith(b"AT+CIPSTART="))
                self.assertEqual(start, b'AT+CIPSTART="TCP",' + host)
                self.assertIn(b"Host: " + host.split(b'"')[1] + b"\r\n", esp.requests_raw[0])
        self.assertNotIn("net.site_txt", SYMBOLS)                 # not in a build without UPD_TEST


class TestReference(Base):
    def test_a_drop_leaves_the_file_as_fetch_part_does(self) -> None:
        """tools/nxc_update_ref.py's fetch_part against a site on this computer, the connection ending at the same
        byte: the partial file the same, byte for byte."""
        import hashlib
        import nxc_update_ref as ref
        data = dh.site_file(9000)
        site_dir = self.tmp / "site"
        (site_dir / "nxc" / "o").mkdir(parents=True)
        digest = hashlib.blake2s(data).digest()
        (site_dir / "nxc" / "o" / digest.hex()[:16]).write_bytes(data)
        server = ref.serve(str(site_dir))
        try:
            for cut in (1, 1460, 5000):
                with self.subTest(cut=cut):
                    refcard = self.tmp / ("ref%d" % cut)
                    (refcard / "nxcupd").mkdir(parents=True)
                    site = ref.Site("http://127.0.0.1:%d" % server.server_address[1])
                    site.drop = lambda n, path, first, cut=cut: cut if n == 0 else None
                    card = ref.open_card(str(refcard))
                    with self.assertRaises(ref.Dropped):
                        ref.fetch_part(card, site, digest, "nxcupd/DLTEST.PRT", 0, len(data))
                    want = (refcard / "nxcupd" / "DLTEST.PRT").read_bytes()
                    shutil.rmtree(self.tmp / "card" / "nxcupd", ignore_errors=True)
                    esp = fe.SiteESP({PATH: data}, faults=[{"kind": "drop", "at": cut},
                                                           {"kind": "silent", "times": 3, "from": 1}])
                    r = self.fetch(data, esp=esp)
                    self.assertEqual(r.result, E_NO_ANSWER)
                    self.assertEqual(self.card_file(), want)
        finally:
            server.shutdown()
            server.server_close()


class TestKS3(Base):
    """The owner's KS3 on updates.fogjaw.com (2026-12-01): the wire at its full speed (11,518 bytes a second), pieces
    of 8 to 1,456, card writes up to 29 ms. The harness's defaults are those numbers."""

    def test_its_numbers(self) -> None:
        """A GET for each 64K window, one after another; no card call while a piece can come, so nothing lost
        whatever the card does."""
        data = dh.site_file(1167473)
        esp = fe.SiteESP({PATH: data})
        r = self.fetch(data, esp=esp)
        self.assertEqual(r.result, E_OK)
        self.assertEqual(self.card_file(), data)
        self.assertEqual([(e["first"], e["last"]) for e in esp.log],
                         [(a, min(a + 65534, len(data) - 1)) for a in range(0, len(data), 65535)])
        self.assertEqual((esp.lost, self.net(r, "n_lost")), (0, 0))
        self.assertLess(esp.fifo_max, 384)                    # never three quarters full (the status's bit 3)
        rate = int(next(l for l in r.printed.split("\n") if "a second" in l).split()[0])
        self.assertGreater(rate, 9500)

    def test_a_slow_card_changes_only_the_time(self) -> None:
        """Every card write 120 ms (more than twice what the UART holds at full speed): still nothing lost, the
        same GETs, the file right; the writes only add their own time between GETs."""
        data = dh.site_file(150000)
        esp = fe.SiteESP({PATH: data})
        r = self.fetch(data, esp=esp, slow_writes=lambda k, d: 120)
        self.assertEqual(r.result, E_OK)
        self.assertEqual(self.card_file(), data)
        self.assertEqual((esp.lost, self.net(r, "n_lost")), (0, 0))
        self.assertEqual(len(esp.log), 3)

    def test_a_request_shorter_than_the_last(self) -> None:
        """A plain GET after a longer one with a Range: only its own bytes are sent."""
        data = dh.site_file(9000)
        self.put(data[:4000])
        esp = fe.SiteESP({PATH: data}, faults=[{"kind": "corrupt", "at": 6000}])
        r = self.fetch(data, esp=esp)
        self.assertEqual(r.result, E_OK)
        self.assertEqual(self.starts(esp), [4000, None])
        self.assertEqual(esp.requests_raw[1], b"GET /f.bin HTTP/1.1\r\nHost: 10.0.0.2\r\nConnection: close\r\n\r\n")


class TestOverflow(Base):
    """A client too slow loses bytes in the UART; NET notices (a piece not followed by what should follow it),
    drops that piece and goes on with a Range: the file still right."""

    def test_bytes_lost_cost_their_piece(self) -> None:
        """A launcher that once holds the CPU 80 ms while an answer comes: the UART overflows, the piece is
        dropped, and the next GET goes on from the last whole piece."""
        data = dh.site_file(40000)
        esp = fe.SiteESP({PATH: data}, gap_ms=(0, 0))
        r = self.fetch(data, esp=esp, pokes={"slow_yield": int(80 * fe.MS / 33), "slow_at": 40})
        self.assertGreater(esp.lost, 0)
        self.assertGreaterEqual(self.net(r, "n_lost"), 1)
        self.assertEqual(r.result, E_OK)
        self.assertEqual(self.card_file(), data)

    def test_a_launcher_slow_to_give_back(self) -> None:
        data = dh.site_file(20000)
        esp = fe.SiteESP({PATH: data}, gap_ms=(0, 0))
        r = self.fetch(data, esp=esp, pokes={"slow_yield": int(15 * fe.MS / 33)})
        self.assertEqual(r.result, E_OK)
        self.assertEqual(self.card_file(), data)

    def test_far_too_slow_gives_up(self) -> None:
        data = dh.site_file(20000)
        esp = fe.SiteESP({PATH: data}, gap_ms=(0, 0))
        r = self.fetch(data, esp=esp, pokes={"slow_yield": int(60 * fe.MS / 33)})
        self.assertEqual(r.result, E_NO_ANSWER)
        got = self.card_file() or b""
        self.assertEqual(got, data[:len(got)])                # only whole pieces reached the card


class TestBreak(Base):
    def test_break_keeps_what_came_and_the_next_run_goes_on(self) -> None:
        """BREAK at every request of a fetch that takes several: each time the file holds whole pieces only, and
        the run after asks for exactly the rest; in the end the file is right and no byte came twice."""
        data = dh.site_file(20000)
        cuts = [3000, 7000, 12000, 16000]
        for k in range(len(cuts) + 1):
            with self.subTest(request=k):
                shutil.rmtree(self.tmp / "card" / "nxcupd", ignore_errors=True)
                faults = [{"kind": "drop", "at": c} for c in cuts]
                esp = fe.SiteESP({PATH: data}, faults=faults)
                runs = {}

                def hook(n, path, first, k=k):
                    if n == k:
                        runs["r"].break_at = runs["r"].ticks + int(0.2 * dh.FRAME * 50)

                esp.on_request = hook
                r = dh.DotRun(dh.with_file(BINARY, SYMBOLS, data), SYMBOLS, Card(self.tmp / "card"), esp)
                runs["r"] = r
                r.start(f"-k {URL}", 600)
                self.assertEqual(r.clean(), [])
                self.assertEqual(r.m.memory[SYMBOLS["r_fetch"]], E_STOPPED)
                kept = self.card_file() or b""
                self.assertEqual(kept, data[:len(kept)])
                self.assertEqual(r.var("upd_got", 4), len(kept))
                esp2 = fe.SiteESP({PATH: data}, faults=[f for f in faults if f["at"] > len(kept)])
                r2 = self.fetch(data, esp=esp2)
                self.assertEqual(r2.result, E_OK)
                self.assertEqual(self.card_file(), data)
                self.assertEqual(esp2.log[0]["first"], len(kept) or None)


class TestMemory(Base):
    def test_into_memory(self) -> None:
        u1 = bytes(range(32, 127)) * 3 + b"0123"           # 289 bytes, as the announcement
        r = self.fetch(u1, args="-m")
        self.assertEqual(r.result, E_OK)
        self.assertEqual(r.var("upd_got"), 289)
        mem = r.page(r.allocated[2])[dh_membuf():dh_membuf() + 289]
        self.assertEqual(mem, u1)
        self.assertIsNone(self.card_file())

    def test_too_long_for_its_room(self) -> None:
        r = self.fetch(bytes(291), args="-m")
        self.assertEqual(r.result, E_LONG)

    def test_its_failures(self) -> None:
        for fault, code in (({"kind": "status", "code": 404}, E_STATUS), ({"kind": "chunked"}, E_PIECES),
                            ({"kind": "silent"}, E_NO_ANSWER), ({"kind": "drop", "at": 100}, E_NO_ANSWER)):
            with self.subTest(fault=str(fault)):
                esp = fe.SiteESP({PATH: bytes(289)}, faults=[fault])
                r = self.fetch(bytes(289), args="-m", esp=esp)
                self.assertEqual(r.result, code)


def dh_membuf() -> int:
    return SYMBOLS["MEMBUF"] - 0x8000


if __name__ == "__main__":
    unittest.main()
