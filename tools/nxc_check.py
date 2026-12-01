#!/usr/bin/env python3
"""`.nxc check`'s rules, as firmware/net.asm follows them on the Next: the reference its tests compare it with. Python 3
and its standard library only.

The check is read-only. It reads the card's record, c:/nxc/INSTALLED.TXT ("NXC installed DATE SHORT", then "crc32hex
size path" lines, as tools/make_release.py's RELEASE.TXT), asks http://updates.fogjaw.com/nxc/latest for the current
release ("DATE-SHORT", "N files", "N bytes", CRLF lines), and if that is not the card's, reads that release's own
RELEASE.TXT (http://updates.fogjaw.com/nxc/DATE-SHORT/RELEASE.TXT) and counts the files an UPDATE would bring: new (a
path the record has not, without regard to case), updated (its CRC-32 or size not the record's) and removed (a path of
the record's the release has not).

    python3 tools/nxc_check.py RECORD [LATEST RELEASE]     what the check says, from files
"""
import re, sys

HOST = 'updates.fogjaw.com'
LATEST_PATH = '/nxc/latest'
ID_RE = re.compile(rb'^(\d{4}-\d\d-\d\d)-([0-9a-f]{7})$')
FILES_RE = re.compile(rb'^\d+ files$')
BYTES_RE = re.compile(rb'^\d+ bytes$')
ENTRY_RE = re.compile(rb'^([0-9a-f]{8}) (\d+) (.+)$')
ENTRIES_MAX = 400                   # the most the Next's table holds (firmware/net.asm)
NO_ANSWER = 'No answer from %s' % HOST


class Failed(Exception):
    """The check could not be made: its one line says why."""


def request(path):
    """The GET the check sends: HTTP/1.1, the host, and the connection closed after it."""
    return ('GET %s HTTP/1.1\r\nHost: %s\r\nConnection: close\r\n\r\n' % (path, HOST)).encode('ascii')


def release_path(rid):
    return '/nxc/%s-%s/RELEASE.TXT' % rid


def parse_http(raw):
    """(status, body) of an HTTP/1.x response: the body to its Content-Length, or all that came without one."""
    head, sep, body = raw.partition(b'\r\n\r\n')
    if not sep:
        raise Failed(NO_ANSWER)
    lines = head.split(b'\r\n')
    m = re.match(rb'^HTTP/1\.\d (\d{3})', lines[0])
    if not m:
        raise Failed(NO_ANSWER)
    status = int(m.group(1))
    for line in lines[1:]:
        name, _, value = line.partition(b':')
        if name.strip().lower() == b'content-length':
            n = int(value.strip())
            if len(body) < n:
                raise Failed(NO_ANSWER)
            body = body[:n]
        if name.strip().lower() == b'transfer-encoding':
            raise Failed('The answer came in pieces')
    return status, body


def lines_of(data):
    """CRLF (or LF) lines, the CRs gone; a last line without an end counts."""
    out = data.split(b'\n')
    if out and out[-1] == b'':
        out.pop()
    return [l[:-1] if l.endswith(b'\r') else l for l in out]


def parse_latest(body):
    """(date, short) of nxc/latest: three lines, "DATE-SHORT", "N files", "N bytes". Anything else (an HTML page from a
    404, say) is a failure."""
    lines = lines_of(body)
    if len(lines) < 3 or not ID_RE.match(lines[0]) or not FILES_RE.match(lines[1]) or not BYTES_RE.match(lines[2]):
        raise Failed('The site does not name a release')
    m = ID_RE.match(lines[0])
    return m.group(1).decode(), m.group(2).decode()


def parse_list(data, word):
    """(DATE, SHORT) and {path in lower case: (crc, size)} of a record ("NXC installed") or a release's list ("NXC
    release"): the first line "NXC WORD DATE SHORT", then "crc32hex size path" lines. The first of a path counts."""
    lines = lines_of(data)
    m = re.match(rb'^NXC ' + word.encode() + rb' (\d{4}-\d\d-\d\d) ([0-9a-f]{7})$', lines[0] if lines else b'')
    if not m:
        raise Failed('The release list is not one' if word == 'release' else 'c:/nxc/INSTALLED.TXT is not a record')
    files = {}
    for line in lines[1:]:
        e = ENTRY_RE.match(line)
        if not e:
            continue
        files.setdefault(e.group(3).lower(), (int(e.group(1), 16), int(e.group(2))))
    return (m.group(1).decode(), m.group(2).decode()), files


def compare(release, record):
    """(new, updated, removed): the release's files the record has not; those it has with another CRC or size; and the
    record's the release has not."""
    new = sum(1 for p in release if p not in record)
    updated = sum(1 for p, v in release.items() if p in record and record[p] != v)
    removed = sum(1 for p in record if p not in release)
    return new, updated, removed


def check(record, fetch):
    """What the check says, as its lines: record the card's INSTALLED.TXT (or None), fetch(path) a raw HTTP response."""
    if record is None:
        raise Failed('No record: c:/nxc/INSTALLED.TXT')
    rec_id, rec_files = parse_list(record, 'installed')
    if len(rec_files) > ENTRIES_MAX:
        raise Failed('c:/nxc/INSTALLED.TXT is too long')
    status, body = parse_http(fetch(LATEST_PATH))
    if status != 200:
        raise Failed('%s says %d' % (HOST, status))
    rid = parse_latest(body)
    if rid == rec_id:
        return ['Up to date', 'release %s %s' % rid]
    status, body = parse_http(fetch(release_path(rid)))
    if status != 200:
        raise Failed('%s says %d' % (HOST, status))
    got, files = parse_list(body, 'release')
    if got != rid:
        raise Failed('The release list is not one')
    new, updated, removed = compare(files, rec_files)
    return ['Update available:', 'release %s %s' % rid, '%d new, %d updated, %d removed' % (new, updated, removed)]


def says(record, fetch):
    try:
        return check(record, fetch)
    except Failed as e:
        return [str(e)]


def esp_frames(payload, size=1460):
    """What the Wi-Fi chip (AT firmware, single connection) sends for an answer of these bytes: +IPD,N: and N bytes, in
    pieces of at most size, then CLOSED."""
    out = b''
    for i in range(0, len(payload), size):
        part = payload[i:i + size]
        out += b'\r\n+IPD,%d:' % len(part) + part
    return out + b'CLOSED\r\n'


def main(argv):
    if len(argv) not in (1, 3):
        print(__doc__)
        return 2
    record = open(argv[0], 'rb').read()
    if len(argv) == 1:
        rid, files = parse_list(record, 'installed')
        print('record: release %s %s, %d files' % (rid + (len(files),)))
        return 0
    latest, release = open(argv[1], 'rb').read(), open(argv[2], 'rb').read()
    ok = lambda body: b'HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\n' % len(body) + body
    for line in says(record, lambda path: ok(latest) if path == LATEST_PATH else ok(release)):
        print(line)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
