"""The Next's Wi-Fi chip (an ESP-01 with AT firmware 1.x, one connection, no flow control) and the Next's UART, by
time, serving a site folder as GitHub Pages does: for the update's network part (firmware/net.asm) on the Z80
harness.

Time is the Z80's, in T-states at 28 MHz, given by the caller (`now`). The UART carries a byte every 10 bits at
115200 (about 2,430 T-states); what the chip sends goes on the wire in order, each answer's pieces no sooner than
the site and the chip have them, into the Next's 512-byte receive buffer. A byte that arrives when the buffer is
full is lost, as on the Next, and counted (`lost`), so a client that reads too slowly loses bytes here too.

The site: GET with Range (206 and Content-Range) or without (200), a Content-Length always, a head of about 700
bytes as GitHub Pages sends, the answer in +IPD,N: pieces of the sizes asked for, then CLOSED (Connection: close).
Faults, each a dict in `faults`, used up as they fire (`times`, default 1; 0 for always):

    {"kind": "drop", "at": N}        the connection ends after file byte N-1 (the pieces up to it, then CLOSED)
    {"kind": "corrupt", "at": N}     file byte N arrives changed
    {"kind": "stall", "at": N, "ms": T}   the piece holding file byte N comes T ms late
    {"kind": "silent"}               the request gets no answer at all
    {"kind": "refuse"}               AT+CIPSTART fails
    {"kind": "ignore_range"}         a Range is answered 200, the whole file
    {"kind": "wrong_range"}          206 with a Content-Range one byte on
    {"kind": "wrong_total"}          206 with another total
    {"kind": "chunked"}              Transfer-Encoding: chunked, no Content-Length
    {"kind": "no_length"}            no Content-Length
    {"kind": "status", "code": C}    status C, an HTML page
    {"kind": "no_close"}             no CLOSED after the answer (the server keeps the connection)

`path` in a fault limits it to one path, `from` to requests from that one on (0 the first). `log` has each request: path, the Range's first and last (or None), the
status, and the body bytes put on the wire.
"""
from __future__ import annotations

import random
from collections import deque
from pathlib import Path

CPU = 28_000_000
WAITS = 1.1                             # the 28 MHz wait state: the Z80 does about 1/1.1 of its T-states. The wiki's
                                        # 1.23 for core 3.0.5 is too slow for what the owner's KS3 did (2026-12-01:
                                        # 1.1 MB at the wire's full speed in one GET, the hash keeping up); 1.23 still
                                        # works, ending answers to let the hash catch up (tests use both)
T_BYTE = CPU / WAITS * 10 / 115200      # in the emulator's T-states, which have no waits: so a byte comes sooner
MS = int(CPU / WAITS) // 1000
KS3_PIECES = [1456, (8, 1456)]          # the owner's KS3 on updates.fogjaw.com: pieces of 8 to 1,456, 1,021 on average
FIFO = 512
NEAR = 384

GMR = (b"AT version:1.2.0.0(Jul  1 2016 20:04:45)\r\nSDK version:1.5.4.1(39cb9a32)\r\n"
       b"Ai-Thinker Technology Co. Ltd.\r\nDec  2 2016 14:21:16\r\nOK\r\n")


class Item:
    __slots__ = ("at", "data", "pos", "answer", "closes")

    def __init__(self, at: float, data: bytes, answer: int | None, closes: bool = False) -> None:
        self.at, self.data, self.pos, self.answer, self.closes = at, data, 0, answer, closes


class SiteESP:
    def __init__(self, site, *, pieces=KS3_PIECES, gap_ms=(0, 0), ttfb_ms=40, connect_ms=120, seed=1,
                 echo=True, faults=(), on_request=None, waits=WAITS) -> None:
        self.waits = waits
        self.t_byte = CPU / waits * 10 / 115200
        self.ms = int(CPU / waits) // 1000
        self.site = site                        # a folder, or {path: bytes}
        self.pieces = list(pieces)              # sizes, in turn; a (low, high) tuple in it: a random size
        self.gap_ms = gap_ms
        self.ttfb_ms = ttfb_ms
        self.connect_ms = connect_ms
        self.rng = random.Random(seed)
        self.echo = echo
        self.echo_at_start = echo
        self.faults = [dict(f) for f in faults]
        self.on_request = on_request            # on_request(n, path, first): a test's hook as each request comes
        self.rx: deque[int] = deque()
        self.queue: deque[Item] = deque()
        self.wire_t = 0.0
        self.lost = 0
        self.fifo_max = 0
        self.line = bytearray()
        self.send_left = 0
        self.request = bytearray()
        self.connected = False
        self.answer_n = 0
        self.commands: list[bytes] = []
        self.log: list[dict] = []
        self.requests_raw: list[bytes] = []

    # ---- the UART, as the Next sees it

    def advance(self, now: float) -> None:
        q = self.queue
        while q:
            item = q[0]
            start = max(item.at, self.wire_t)
            n = int((now - start) // self.t_byte)
            if n <= 0:
                return
            n = min(n, len(item.data) - item.pos)
            chunk = item.data[item.pos:item.pos + n]
            room = FIFO - len(self.rx)
            if n > room:
                self.lost += n - room
                chunk = chunk[:room]
            self.rx.extend(chunk)
            self.fifo_max = max(self.fifo_max, len(self.rx))
            item.pos += n
            self.wire_t = start + n * self.t_byte
            if item.pos < len(item.data):
                return
            q.popleft()
            if item.closes:
                self.connected = False

    def status(self, now: float) -> int:
        self.advance(now)
        n = len(self.rx)
        return (1 if n else 0) | (4 if n >= FIFO else 0) | (8 if n >= NEAR else 0)

    def read(self, now: float) -> int:
        self.advance(now)
        return self.rx.popleft() if self.rx else 0

    def send(self, now: float, data: bytes, ms: float = 1, answer: int | None = None) -> float:
        at = now + ms * self.ms
        self.queue.append(Item(at, bytes(data), answer))
        return at

    def write(self, now: float, b: int) -> None:
        if self.send_left:
            self.request.append(b)
            self.send_left -= 1
            if not self.send_left:
                self.sent(now)
            return
        if self.echo:
            self.send(now, bytes((b,)), 0)
        self.line.append(b)
        if self.line.endswith(b"\r\n"):
            self.command(now, bytes(self.line[:-2]))
            self.line.clear()

    # ---- the AT commands

    def fault(self, kind: str, path: str | None = None, covers=None):
        """The first fault of this kind that applies, used up; None if none."""
        n = len(self.log) - (0 if kind == "refuse" else 1)    # this request's number
        for f in self.faults:
            if f["kind"] != kind or f.get("path", path) != path or n < f.get("from", 0):
                continue
            if covers is not None and not covers(f["at"]):
                continue
            times = f.get("times", 1)
            if times == 0:
                return f
            f["times"] = times - 1
            if f["times"] == 0:
                self.faults.remove(f)
            return f
        return None

    def command(self, now: float, c: bytes) -> None:
        self.commands.append(c)
        ok, error = b"\r\nOK\r\n", b"\r\nERROR\r\n"
        if c in (b"AT", b"AT+CIPMUX=0"):
            self.send(now, ok)
        elif c == b"ATE0":
            self.echo = False
            self.send(now, ok)
        elif c == b"ATE1":
            self.echo = True
            self.send(now, ok)
        elif c == b"AT+GMR":
            self.send(now, GMR, 2)
        elif c.startswith(b"AT+CIPSTART="):
            if self.connected:
                self.send(now, b"ALREADY CONNECTED\r\n" + error)
            elif self.fault("refuse"):
                self.send(now, b"DNS Fail\r\n" + error, self.connect_ms)
            else:
                self.connected = True
                self.send(now, b"CONNECT\r\n" + ok, self.connect_ms)
        elif c.startswith(b"AT+CIPSEND="):
            if self.connected:
                self.send_left = int(c[11:])
                self.request.clear()
                self.send(now, ok + b"> ")
            else:
                self.send(now, b"link is not valid" + error)
        elif c == b"AT+CIPCLOSE":
            if self.connected:
                self.connected = False
                n = self.answer_n                     # what of the answer has not begun is never sent
                self.queue = deque(i for i in self.queue if i.answer != n or i.pos)
                self.send(now, b"CLOSED" + ok)
            else:
                self.send(now, error)
        else:
            self.send(now, error)

    # ---- the site

    def file(self, path: str) -> bytes | None:
        if isinstance(self.site, dict):
            return self.site.get(path)
        p = Path(self.site) / path.lstrip("/")
        return p.read_bytes() if p.is_file() else None

    def sent(self, now: float) -> None:
        req = bytes(self.request)
        self.requests_raw.append(req)
        self.send(now, b"\r\nRecv %d bytes\r\n\r\nSEND OK\r\n" % len(req), 2)
        self.answer_n += 1
        lines = req.split(b"\r\n")
        path = lines[0].split(b" ")[1].decode() if lines[0].count(b" ") >= 2 else ""
        first = last = None
        for line in lines[1:]:
            if line.lower().startswith(b"range: bytes="):
                a, _, b = line[13:].partition(b"-")
                first, last = int(a), (int(b) if b else None)
        if self.on_request:
            self.on_request(len(self.log), path, first)
        entry = {"path": path, "first": first, "last": last, "status": None, "body": 0, "ms": round(now / self.ms)}
        self.log.append(entry)
        if self.fault("silent", path):
            return
        data = self.file(path)
        status_fault = self.fault("status", path)
        headers = []
        if status_fault or data is None:
            code = status_fault["code"] if status_fault else 404
            body = b"<!DOCTYPE html>\n<html><head><title>%d</title></head><body>Not here</body></html>\n" % code
            start, status = 0, code
        elif first is not None and not self.fault("ignore_range", path):
            last = len(data) - 1 if last is None or last >= len(data) else last
            body, start, status = data[first:last + 1], first, 206
            shown_first, total = first, len(data)
            if self.fault("wrong_range", path):
                shown_first += 1
            if self.fault("wrong_total", path):
                total += 1
            headers.append(b"Content-Range: bytes %d-%d/%d" % (shown_first, last, total))
        else:
            body, start, status = data, 0, 200
        entry["status"] = status
        reason = {200: b"OK", 206: b"Partial Content", 404: b"Not Found"}.get(status, b"Error")
        chunked = self.fault("chunked", path)
        no_length = self.fault("no_length", path)
        if chunked:
            sent_body = b"%x\r\n" % len(body) + body + b"\r\n0\r\n\r\n"
        else:
            sent_body = body
        head = [b"HTTP/1.1 %d %s" % (status, reason), b"Connection: close"]
        if chunked:
            head.append(b"Transfer-Encoding: chunked")
        elif not no_length:
            head.append(b"Content-Length: %d" % len(body))
        head += [b"Server: GitHub.com", b"Content-Type: application/octet-stream",
                 b"Last-Modified: Tue, 01 Dec 2026 02:53:22 GMT", b"Access-Control-Allow-Origin: *",
                 b'ETag: "6b0e36a2-11d071"', b"expires: Tue, 01 Dec 2026 07:41:59 GMT", b"Cache-Control: max-age=600",
                 b"x-proxy-cache: MISS", b"X-GitHub-Request-Id: CB48:3DA39E:DD616:F5739:6B0E77EF"]
        head += headers
        head += [b"Accept-Ranges: bytes", b"Age: 0", b"Date: Tue, 01 Dec 2026 07:31:59 GMT", b"Via: 1.1 varnish",
                 b"X-Served-By: cache-sjc10032-SJC", b"X-Cache: MISS", b"X-Cache-Hits: 0",
                 b"X-Timer: S1764574319.123456,VS0,VE88", b"Vary: Accept-Encoding",
                 b"X-Fastly-Request-ID: 0123456789abcdef0123456789abcdef01234567"]
        head_bytes = b"\r\n".join(head) + b"\r\n\r\n"
        body = bytearray(sent_body)
        in_body = lambda at: status in (200, 206) and not chunked and start <= at < start + len(body)
        bad = self.fault("corrupt", path, in_body)
        if bad:
            body[bad["at"] - start] ^= 0x5A
        cut = None
        drop = self.fault("drop", path, in_body)
        if drop:
            cut = drop["at"] - start
            body = body[:cut]
        stream = head_bytes + bytes(body)
        entry["body"] = len(body)
        t = now + (self.ttfb_ms + 2) * self.ms
        i, k = 0, 0
        while i < len(stream):
            size = self.pieces[k % len(self.pieces)]
            if isinstance(size, tuple):
                size = self.rng.randint(*size)
            k += 1
            piece = stream[i:i + size]
            body_from = start + max(0, i - len(head_bytes))
            body_to = start + max(0, i + len(piece) - len(head_bytes))
            stall = self.fault("stall", path, lambda at: status in (200, 206) and body_from <= at < body_to)
            if stall:
                t += stall["ms"] * self.ms
            self.queue.append(Item(t, b"\r\n+IPD,%d:" % len(piece) + piece, self.answer_n))
            i += len(piece)
            lo, hi = self.gap_ms
            t += self.rng.uniform(lo, hi) * self.ms
        if not self.fault("no_close", path):
            self.queue.append(Item(t, b"CLOSED\r\n", self.answer_n, closes=True))
