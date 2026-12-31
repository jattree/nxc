#!/usr/bin/env python3
"""The update client's rules, as the NXC Games launcher (c:/dot/NXC) is to follow them on the Next
(spec/UPDATE-PROTOCOL.md): the reference its Z80 code will be checked against. Python 3 and its standard library only,
and mtools for a card that is a FAT image.

    python3 tools/nxc_update_ref.py check CARD [--site URL] [--pub FILE] [--today YYYY-MM-DD] [--manual]
    python3 tools/nxc_update_ref.py update CARD [--site URL] [--pub FILE]
    python3 tools/nxc_update_ref.py start CARD                  what the launcher does as it opens
    python3 tools/nxc_update_ref.py serve SITE_DIR [--port 8080] the site over HTTP, with byte ranges

CARD is a card's top folder, or a FAT image (a file: mtools reads and writes it). --site is the updates site
(default http://updates.fogjaw.com), --pub the release key (default keys/release-public.txt). check is the daily
check, update what U does: check, plan, fetch only what changed into c:/nxcupd (resuming what a dropped connection
left), check every file's hash, then apply the plan with its journal; start finishes an update cut short.

Everything the client writes outside the release's own files is in c:/nxcupd, which no INSTALL, UPDATE or REMOVE of
today looks at. A power cut at any moment leaves the card as it was or, once the plan is on the card, a plan that the
next start finishes: the card INSTALL.NEX's UPDATE would leave, record and all.
"""
import argparse, http.server, os, re, shutil, socket, socketserver, subprocess, sys, tempfile, threading, zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import nxc_sign  # noqa: E402

HOST = 'updates.fogjaw.com'
SITE = 'http://' + HOST
DEFAULT_PUB = os.path.join(ROOT, 'keys', 'release-public.txt')
ANNOUNCE_PATH = '/nxc/u1'
NO_UPDATE = 'No update available.'          # the announcement answers 404: none published yet
CLIENT = 2                              # this client's level: an announcement that needs more is not for it
STAGE = 'nxcupd'                        # c:/nxcupd: the client's own folder
STATE = STAGE + '/STATE.TXT'
ANNOUNCE_COPY = STAGE + '/U1.TXT'       # the last genuine announcement, so it is not checked again
FILES_COPY = STAGE + '/FILES.TXT'       # its file list
KNOWN_COPY = STAGE + '/KNOWN.TXT'
PLAN = STAGE + '/PLAN.TXT'
PLAN_NEW = STAGE + '/PLAN.NEW'
DONE = STAGE + '/DONE.TXT'
RECORD_STAGED = 'RECORD.STG'
NEWS_STAGED = 'NEWS.STG'
RECORD = 'nxc/INSTALLED.TXT'
NEWS = 'nxc/NEWS.TXT'
LAUNCH = 'nxc/LAUNCH.DAT'
LOADER = ('dot/NXCLOAD', 'nextzxos/NXCHAND.BAS', 'dot/NXC')    # the loader, its hand-off, the launcher
LAUNCHER = 'dot/NXC'
OLD_LOADER = 'dot/NEXCLASH'             # the loader's name until 26.12.03: deleted, and out of the record
CACHE = 'nxc/_cache'                    # the loader's build cache: nobody's, cleared when the loader or a patch changes
PIECE = 1460                            # a body goes to the card in pieces of this many bytes (Site.give)
CLIPS = 'nxc/_games/show'               # the launcher's clips (SHOW.IDX, SHOWnn.PAK): nxc's own, as the loader is
SHOW = 'nxc/_games/SHOW'                # their folders, SHOW/<letter>/: UPDATE removes one a clip going empties
KNOWN_KINDS = ('.nxc', '.nfo', '.nxb')  # the only files KNOWN.TXT lists, with nxc/README.txt
README = 'nxc/README.txt'
CHECK_EVERY = 4                         # with no clock, the check is made every 4th open
ROOM = 128 * 1024                       # free space wanted beyond what the update writes
ENTRIES_MAX = 8192                      # files in a list
FILES_MAX = 2 << 20                     # bytes of a list
TRIES = 3                               # connections in a row that bring nothing new, before giving up


class Failed(Exception):
    """The client stops: its one line says why, as the launcher shows it."""


class PowerCut(Exception):
    """A test's power cut: the card keeps what was written up to it."""


class Dropped(Exception):
    """The connection ended before the whole answer came."""


class NoAnswer(Failed):
    """No connection, or no answer in time."""


def is_clip(path):
    return path.lower().startswith(CLIPS)


# ---- the card

class Card:
    """A card as the client sees it: paths from its top, '/' between names, names matched without regard to case as
    FAT matches them. Every change goes through tick(), where a test can cut the power: a write then keeps only part
    of its bytes."""

    def __init__(self):
        self.changes = 0
        self.cut_at = None

    def tick(self, kind, path, data=b'', partial=None):
        if self.cut_at is not None and self.changes == self.cut_at:
            self.changes += 1
            if partial is not None and data:
                partial(data[:len(data) // 2])
            raise PowerCut('%s %s' % (kind, path))
        self.changes += 1

    def find(self, path):
        """The card's own spelling of path, or None if it is not there."""
        at = ''
        for part in path.split('/'):
            names = self.names(at) if at == '' or self.isdir(at) else None
            if names is None:
                return None
            hit = next((n for n in names if n == part), None) or \
                next((n for n in names if n.lower() == part.lower()), None)
            if hit is None:
                return None
            at = hit if at == '' else at + '/' + hit
        return at

    def place(self, path):
        """Where path is or would go: the card's spelling of each name that is there, path's for the rest."""
        parts, at = path.split('/'), ''
        for i, part in enumerate(parts):
            here = self.find(part if at == '' else at + '/' + part)
            if here is None:
                return '/'.join([at] + parts[i:]) if at else path
            at = here
        return at

    def exists(self, path):
        return self.find(path) is not None

    def read(self, path):
        raise NotImplementedError

    def crc(self, path):
        return zlib.crc32(self.read(path))

    def makedirs(self, folder):
        parts, at = folder.split('/'), ''
        for part in parts:
            at = part if at == '' else at + '/' + part
            hit = self.find(at)
            if hit is None:
                self.mkdir(at)
            else:
                at = hit


class HostCard(Card):
    """A card that is a folder on this computer."""

    def __init__(self, root):
        super().__init__()
        self.root = root

    def host(self, path):
        return os.path.join(self.root, *path.split('/')) if path else self.root

    def names(self, folder):
        return sorted(os.listdir(self.host(folder)))

    def isdir(self, path):
        return os.path.isdir(self.host(path))

    def size(self, path):
        return os.path.getsize(self.host(path))

    def listdir(self, folder):
        """(name, is a folder, size) of each entry."""
        out = []
        for n in self.names(folder):
            h = os.path.join(self.host(folder), n)
            out.append((n, os.path.isdir(h), 0 if os.path.isdir(h) else os.path.getsize(h)))
        return out

    def read(self, path):
        with open(self.host(path), 'rb') as g:
            return g.read()

    def _put(self, path, data, mode):
        with open(self.host(path), mode) as g:
            g.write(data)

    def write(self, path, data):
        self.tick('write', path, data, lambda d: self._put(path, d, 'wb'))
        self._put(path, data, 'wb')

    def append(self, path, data):
        self.tick('append', path, data, lambda d: self._put(path, d, 'ab'))
        self._put(path, data, 'ab')

    def delete(self, path):
        self.tick('delete', path)
        os.remove(self.host(path))

    def rename(self, path, name):
        """Renames a file in its own folder (as F_RENAME does on the Next; never over a name that is there)."""
        self.tick('rename', path)
        new = os.path.join(os.path.dirname(self.host(path)), name)
        if os.path.exists(new):
            raise OSError('%s is there' % name)
        os.rename(self.host(path), new)

    def mkdir(self, path):
        self.tick('mkdir', path)
        os.mkdir(self.host(path))

    def rmdir(self, path):
        self.tick('rmdir', path)
        os.rmdir(self.host(path))

    def free(self):
        return shutil.disk_usage(self.root).free


class ImageCard(Card):
    """A card that is a FAT image, read and written through mtools."""

    # an mdir line; its time has a one-digit hour before 10:00 (" 0:04")
    ENTRY = re.compile(r'^(.{8}) (.{3})\s+(<DIR>|\d+)\s+(\d{4}-\d\d-\d\d)\s+\d?\d:\d\d(?:  (.+)| ?)$')

    def __init__(self, image):
        super().__init__()
        self.image = image
        self.env = dict(os.environ, MTOOLS_SKIP_CHECK='1', LC_ALL='C')
        self.cache = {}

    def run(self, *args, data=None):
        r = subprocess.run(list(args[:1]) + ['-i', self.image] + list(args[1:]), input=data, capture_output=True,
                           env=self.env)
        if r.returncode:
            raise OSError('%s: %s' % (' '.join(args), r.stderr.decode(errors='replace').strip()))
        return r.stdout

    def m(self, path):
        return '::/' + path

    def listdir(self, folder):
        if folder in self.cache:
            return self.cache[folder]
        out = []
        listing = self.run('mdir', '-a', '-f', self.m(folder) + ('/' if folder else ''))
        for line in listing.decode('latin-1').splitlines():
            e = self.ENTRY.match(line)
            if not e:
                continue
            short, ext = e.group(1).rstrip(), e.group(2).rstrip()
            name = e.group(5) or (short + ('.' + ext if ext else ''))
            if name in ('.', '..'):
                continue
            out.append((name, e.group(3) == '<DIR>', 0 if e.group(3) == '<DIR>' else int(e.group(3))))
        self.cache[folder] = out
        return out

    def names(self, folder):
        return [n for n, _, _ in self.listdir(folder)]

    def entry(self, path):
        folder, _, name = path.rpartition('/')
        return next((e for e in self.listdir(folder) if e[0].lower() == name.lower()), None)

    def isdir(self, path):
        e = self.entry(path)
        return bool(e and e[1])

    def size(self, path):
        return self.entry(path)[2]

    def changed(self, path):
        self.cache.pop(path.rpartition('/')[0], None)
        self.cache.pop(path, None)

    def read(self, path):
        return self.run('mcopy', '-n', self.m(path), '-')

    def _put(self, path, data):
        with tempfile.NamedTemporaryFile(delete=False) as t:
            t.write(data)
        try:
            self.run('mcopy', '-o', '-n', t.name, self.m(path))
        finally:
            os.remove(t.name)
        self.changed(path)

    def write(self, path, data):
        self.tick('write', path, data, lambda d: self._put(path, d))
        self._put(path, data)

    def append(self, path, data):
        old = self.read(path) if self.exists(path) else b''
        self.tick('append', path, data, lambda d: self._put(path, old + d))
        self._put(path, old + data)

    def delete(self, path):
        self.tick('delete', path)
        self.run('mdel', self.m(path))
        self.changed(path)

    def rename(self, path, name):
        self.tick('rename', path)
        if self.entry(path.rpartition('/')[0] + '/' + name if '/' in path else name):
            raise OSError('%s is there' % name)
        self.run('mren', self.m(path), name)
        self.changed(path)

    def mkdir(self, path):
        self.tick('mkdir', path)
        self.run('mmd', self.m(path))
        self.changed(path)

    def rmdir(self, path):
        self.tick('rmdir', path)
        self.run('mrd', self.m(path))
        self.changed(path)

    def free(self):
        text = self.run('mdir', '-a', '::/').decode('latin-1')
        m = re.search(r'([\d ]+) bytes free', text)
        return int(m.group(1).replace(' ', '')) if m else 0


def open_card(path):
    return ImageCard(path) if os.path.isfile(path) else HostCard(path)


def replace(card, path, data):
    """A small file of the client's written whole, then swapped in: NAME.NEW written, NAME renamed NAME.OLD, NAME.NEW
    renamed NAME, NAME.OLD deleted. read_replaced finds it again after a cut at any point."""
    new, old = temp_name(path, 'NEW'), temp_name(path, 'OLD')
    if card.exists(new):
        card.delete(card.find(new))
    card.write(new, data)
    if card.exists(old):
        card.delete(card.find(old))
    if card.exists(path):
        card.rename(card.find(path), old.rsplit('/', 1)[-1])
    card.rename(new, path.rsplit('/', 1)[-1])
    if card.exists(old):
        card.delete(card.find(old))


def read_replaced(card, path):
    """A file replace() writes: itself, or, cut between its renames, NAME.OLD (NAME.NEW may be cut short)."""
    for p in (path, temp_name(path, 'OLD')):
        if card.exists(p):
            return card.read(card.find(p))
    return None


def temp_name(path, ext):
    """NAME.EXT for a temporary copy beside path: its extension, if any, made EXT (dot/NXC -> dot/NXC.NEW,
    nxc/INSTALLED.TXT -> nxc/INSTALLED.NEW)."""
    folder, _, name = path.rpartition('/')
    stem = name.rsplit('.', 1)[0] if '.' in name else name
    return (folder + '/' if folder else '') + stem + '.' + ext


# ---- the site

class Site:
    """The updates site over plain HTTP/1.1, asked as the Next asks it: a connection for each request, GET with Host and
    Connection: close, and Range: bytes=FIRST-LAST to go on with a file. The answer must have a Content-Length and no
    Transfer-Encoding; a 206 must have the Content-Range asked for."""

    def __init__(self, url=SITE, timeout=20.0):
        m = re.fullmatch(r'http://([^/:]+)(?::(\d+))?(/.*)?', url.rstrip('/'))
        if not m:
            raise Failed('%s is not a plain http:// address' % url)
        self.host, self.port, self.prefix = m.group(1), int(m.group(2) or 80), (m.group(3) or '').rstrip('/')
        self.timeout = timeout
        self.log = []                   # (path, first byte or None, body bytes that came)
        self.drop = None                # a test's hook: drop(n, path, first) -> bytes of body to pass on, or None

    def request(self, path, first=None, last=None):
        r = 'GET %s%s HTTP/1.1\r\nHost: %s\r\n' % (self.prefix, path, self.host)
        if first is not None:
            r += 'Range: bytes=%d-%d\r\n' % (first, last)
        return (r + 'Connection: close\r\n\r\n').encode('ascii')

    def stream(self, path, sink, first=None, last=None, on_head=None):
        """GETs path, each piece of the body to sink as it comes; head(status, first byte, the whole file's length)
        first, if given. Returns (status, first byte, length). Dropped if the connection ends early (sink has had what
        came)."""
        n = len(self.log)
        cut = self.drop(n, path, first) if self.drop else None
        self.log.append([path, first, 0])
        try:
            s = socket.create_connection((self.host, self.port), timeout=self.timeout)
        except OSError:
            raise NoAnswer('No answer from %s' % HOST)
        with s:
            s.sendall(self.request(path, first, last))
            head = b''
            while b'\r\n\r\n' not in head:
                try:
                    more = s.recv(1460)
                except OSError:
                    more = b''
                if not more or len(head) > 8192:
                    raise NoAnswer('No answer from %s' % HOST)
                head += more
            head, _, body = head.partition(b'\r\n\r\n')
            status, length, start, total = self.parse_head(head)
            if status not in (200, 206):
                raise Failed('%s says %d' % (HOST, status))
            if on_head is not None:
                on_head(status, start, total)
            got, held = 0, body[:length]                # given to sink; come but not given yet
            while True:
                if cut is not None and got + len(held) >= cut:
                    self.give(sink, held[:cut - got], n)
                    raise Dropped(path)
                whole = len(held) if got + len(held) >= length else len(held) // PIECE * PIECE
                if whole:
                    self.give(sink, held[:whole], n)
                    got, held = got + whole, held[whole:]
                if got >= length:
                    return status, start, total
                try:
                    more = s.recv(1460)
                except OSError:
                    more = b''
                if not more:
                    self.give(sink, held, n)
                    raise Dropped(path)
                held += more[:length - got - len(held)]

    def give(self, sink, data, n):
        """data to sink PIECE bytes at a time, counted from the body's start, so the card's writes (and a test's cut
        at each) are the same in every run, whatever pieces the network brought the body in."""
        for i in range(0, len(data), PIECE):
            sink(data[i:i + PIECE])
            self.log[n][2] += len(data[i:i + PIECE])

    @staticmethod
    def parse_head(head):
        lines = head.split(b'\r\n')
        m = re.match(rb'^HTTP/1\.\d (\d{3})', lines[0])
        if not m:
            raise Failed('No answer from %s' % HOST)
        status, length, start, total = int(m.group(1)), None, 0, None
        for line in lines[1:]:
            name, _, value = line.partition(b':')
            name, value = name.strip().lower(), value.strip()
            if name == b'content-length':
                length = int(value)
            elif name == b'transfer-encoding':
                raise Failed('The answer came in pieces')
            elif name == b'content-range':
                r = re.fullmatch(rb'bytes (\d+)-(\d+)/(\d+)', value)
                if not r:
                    raise Failed('A wrong range came back')
                start, total = int(r.group(1)), int(r.group(3))
        if status in (200, 206) and length is None:
            raise Failed('The answer has no length')
        if status == 206 and total is None:
            raise Failed('A wrong range came back')
        if status == 200:
            total = length
        return status, length or 0, start, total

    def get(self, path, limit=1 << 20):
        """A whole small file (200)."""
        parts = []
        try:
            self.stream(path, parts.append)
        except Dropped:
            raise NoAnswer('No answer from %s' % HOST)
        data = b''.join(parts)
        if len(data) > limit:
            raise Failed('%s is too long' % path)
        return data


def object_path(digest):
    """The site's name for the file of this hash: /nxc/o/ and its first 16 hex digits."""
    return '/nxc/o/%s' % digest.hex()[:16]


def files_path(release):
    return '/nxc/%s/FILES.TXT' % release.replace(' ', '-')


def staged_name(digest):
    """A downloaded file's name in c:/nxcupd: the first 8 hex digits of its hash, .OBJ when whole and checked, .PRT
    while it comes."""
    return digest.hex()[:8].upper()


# ---- lists

def lines_of(data):
    out = data.split(b'\n')
    if out and out[-1] == b'':
        out.pop()
    return [l[:-1] if l.endswith(b'\r') else l for l in out]


def read_record(card):
    """The card's record, c:/nxc/INSTALLED.TXT: (release id, {path lower: (path, crc, size)} in its order), or None."""
    path = card.find(RECORD)
    if path is None:
        return None
    lines = lines_of(card.read(path))
    m = re.fullmatch(rb'NXC installed (\d{4}-\d\d-\d\d [0-9a-f]{7})', lines[0] if lines else b'')
    if not m:
        return None
    out = {}
    for line in lines[1:]:
        e = re.fullmatch(rb'([0-9a-f]{8}) (\d+) (.+)', line)
        if e:
            p = e.group(3).decode('ascii', 'replace')
            out.setdefault(p.lower(), (p, int(e.group(1), 16), int(e.group(2))))
    return m.group(1).decode(), out


LINE_RE = re.compile(rb'([0-9a-f]{64}) ([0-9a-f]{8}) (\d{1,10}) ([cr]) ([ -~]{1,240})')


def parse_files(data, release):
    """A file list (FILES.TXT) as rows (hash, crc, size, kind, path), every line checked; Failed if any is wrong."""
    lines = lines_of(data)
    if not lines or lines[0] != b'NXC files 1 ' + release.encode() or len(lines) > ENTRIES_MAX + 1:
        raise Failed('The file list is not one')
    rows, seen = [], set()
    for line in lines[1:]:
        m = LINE_RE.fullmatch(line)
        if not m:
            raise Failed('The file list is not one')
        path = m.group(5).decode('ascii')
        parts = path.split('/')
        if any(p in ('', '.', '..') or p != p.strip() for p in parts) or any(c in path for c in '\\:*?"<>|') or \
                path.lower() in seen:
            raise Failed('The file list is not one')
        if m.group(4) == b'c' and not (path.lower().startswith('nxc/') or path in LOADER):
            raise Failed('The file list is not one')
        seen.add(path.lower())
        rows.append((bytes.fromhex(m.group(1).decode()), int(m.group(2), 16), int(m.group(3)), m.group(4).decode(),
                     path))
    return rows


# ---- the state and the daily check

class State:
    """c:/nxcupd/STATE.TXT: the largest seq of a genuine announcement seen, the date of the last check (by the clock;
    0000-00-00 if none), the opens since it (with no clock), and what the banner says, if an update is ready."""

    def __init__(self, seen='0' * 14, day='0000-00-00', opens=0, ready=None):
        self.seen, self.day, self.opens, self.ready = seen, day, opens, ready

    def bytes(self):
        ready = ' '.join(str(x) for x in self.ready) if self.ready else '-'
        return ('NXC update state 1\r\nseen %s\r\nday %s\r\nopens %d\r\nready %s\r\n'
                % (self.seen, self.day, self.opens, ready)).encode('ascii')

    @classmethod
    def parse(cls, data):
        m = re.fullmatch(rb'NXC update state 1\r\nseen (\d{14})\r\nday (\d{4}-\d\d-\d\d)\r\nopens (\d+)\r\n'
                         rb'ready (-|\d{4}-\d\d-\d\d [0-9a-f]{7} \d+ [01] [01] \d+ \d+)\r\n', data or b'')
        if not m:
            return None
        ready = None
        if m.group(4) != b'-':
            w = m.group(4).decode().split()
            ready = (w[0] + ' ' + w[1],) + tuple(int(x) for x in w[2:])
        return cls(m.group(1).decode(), m.group(2).decode(), int(m.group(3)), ready)


def read_state(card):
    return State.parse(read_replaced(card, STATE)) or State()


def write_state(card, state):
    card.makedirs(STAGE)
    replace(card, STATE, state.bytes())


def due(state, today, fresh):
    """Is the daily check due at this open? By the clock's date when it has one (once a date), otherwise every
    CHECK_EVERY opens; always on a card that has no state yet. A failed check does not count, so the next open tries
    again."""
    if fresh:
        return True
    if today:
        return state.day != today
    return state.opens + 1 >= CHECK_EVERY


def banner(ready):
    """The launcher's line for an update that is ready: what it brings, from what state holds."""
    if not ready:
        return None
    _, games, launcher, loader, clips, _ = ready
    what = []
    if games:
        what.append('%d game%s' % (games, '' if games == 1 else 's'))
    if launcher:
        what.append('launcher')
    if loader:
        what.append('loader')
    if clips:
        what.append('clips')
    return 'Update ready: %s. Press U' % ', '.join(what) if what else 'Update ready. Press U'


def summary(rows, record):
    """What an update would bring, from its list against the record alone (no card read): (games, launcher, loader,
    clips, bytes to fetch). A game is a folder of nxc/ (not one starting with _) with a file new, changed or gone."""
    card = [(h, c, n, p) for h, c, n, k, p in rows if k == 'c']
    want = {p.lower() for _, _, _, p in card}
    changed = [(p, n) for _, c, n, p in card if record.get(p.lower(), (None, None, None))[1:] != (c, n)]
    gone = [e[0] for k, e in record.items() if k not in want]
    touched = [p for p, _ in changed] + gone
    games = {p.split('/')[1].lower() for p in touched if p.count('/') == 2 and p.lower().startswith('nxc/')
             and not p.split('/')[1].startswith('_')}
    return (len(games), int(any(p.lower() == LAUNCHER.lower() for p in touched)),
            int(any(p.lower() in (LOADER[0].lower(), LOADER[1].lower()) for p in touched)),
            sum(1 for p in touched if is_clip(p)), sum(n for _, n in changed))


def is_current(offered, installed):
    """Is the card at least at the release offered: the same id, or a later date (a card set up from a newer zip)?"""
    return offered == installed or offered.split()[0] < installed.split()[0]


def fetch_announcement(card, site, pub, state):
    """The site's announcement, checked: its fields. Failed if it is not genuine, or older than one seen; "No update
    available." if the site has none (404: nothing published yet)."""
    try:
        data = site.get(ANNOUNCE_PATH, limit=4096)
    except NoAnswer:
        raise
    except Failed as e:
        if str(e) == '%s says 404' % HOST:
            raise Failed(NO_UPDATE) from None
        raise
    fields = nxc_sign.parse_announcement(data)
    if fields is None:
        raise Failed('The update is not genuine')
    kept = card.read(card.find(ANNOUNCE_COPY)) if card.exists(ANNOUNCE_COPY) else None
    if kept != data and not nxc_sign.verify(pub, fields['body'], fields['sig']):
        raise Failed('The update is not genuine')
    if fields['seq'] < state.seen:
        raise Failed('The site offers an older update')
    if kept != data:
        card.makedirs(STAGE)
        replace(card, ANNOUNCE_COPY, data)
    return fields


def fetch_files(card, site, fields):
    """The release's file list, checked against the announcement; kept in c:/nxcupd. Its rows."""
    if fields['files_size'] > FILES_MAX:
        raise Failed('The file list is not one')
    kept = card.read(card.find(FILES_COPY)) if card.exists(FILES_COPY) else None
    want = (fields['files_size'], fields['files_hash'])
    if kept is None or (len(kept), nxc_sign.file_hash(kept)) != want:
        kept = site.get(files_path(fields['release']), limit=fields['files_size'])
        if (len(kept), nxc_sign.file_hash(kept)) != want:
            raise Failed('The file list is not the one signed')
        replace(card, FILES_COPY, kept)
    return parse_files(kept, fields['release'])


def check(card, site, pub, today=None, manual=False):
    """The check as the launcher makes it when it opens (manual: U, or `.nxc check`, which always asks). Returns its
    line (None: not due, no line). The state is kept in c:/nxcupd/STATE.TXT."""
    raw = read_replaced(card, STATE)
    state = State.parse(raw) or State()
    if not manual and not due(state, today, raw is None):
        if not today:
            state.opens += 1
            write_state(card, state)
        ready = state.ready
        if ready:                       # the card at that release since (INSTALL.NEX's UPDATE): no banner for it
            rec = read_record(card)
            if rec is not None and is_current(ready[0], rec[0]):
                ready = None
        return banner(ready)
    rec = read_record(card)
    if rec is None:
        return 'No record: c:/nxc/INSTALLED.TXT'
    fields = fetch_announcement(card, site, pub, state)
    state.seen = max(state.seen, fields['seq'])
    if is_current(fields['release'], rec[0]):
        state.ready, line = None, 'Up to date'
    elif fields['needs'] > CLIENT:
        state.ready, line = None, 'A new release needs INSTALL.NEX: see github.com/jattree/nxc'
    else:
        rows = fetch_files(card, site, fields)
        state.ready = (fields['release'],) + summary(rows, rec[1])
        line = banner(state.ready)
    state.day, state.opens = today or '0000-00-00', 0
    write_state(card, state)
    return line


# ---- the plan: what UPDATE would do, worked out before anything is changed

class Plan:
    def __init__(self, release):
        self.release = release
        self.steps = []                 # (kind, source in c:/nxcupd or '-', path on the card)
        self.objects = {}               # staged name: (hash, size, path)
        self.record = b''
        self.news = None
        self.games = {'new': 0, 'updated': 0, 'removed': 0}
        self.written = 0                # bytes the steps copy into place

    def need(self, row):
        digest, _, size, _, path = row
        name = staged_name(digest)
        if self.objects.setdefault(name, (digest, size, path))[0] != digest:
            raise Failed('Two files of the release have one name in c:/nxcupd')
        self.written += size
        return name + '.OBJ'

    def text(self):
        out = ['NXC plan 1 %s' % self.release]
        out += ['%s %s %s' % s for s in self.steps]
        return ('\r\n'.join(out + ['end']) + '\r\n').encode('ascii')


class CardFile:
    def __init__(self, folder, name, size):
        self.folder, self.name, self.size = folder, name, size      # folder None: c:/nxc itself
        self.path = 'nxc/%s%s' % (folder + '/' if folder is not None else '', name)
        self.ours, self.crc = False, None


def unchanged(card_rows, record):
    """The folders of nxc/ (in lower case) of whose files, but the clips, the list and the record say the same: each
    path, CRC and size. An update has nothing to do there and does not look into them (NextZXOS searches c:/nxc for each
    folder opened, longer the more there are); what a player has done to a file there stays until the release changes
    that game. INSTALL.NEX's UPDATE looks into every folder."""
    want, have = {}, {}
    for out, files in ((want, [(p, c, n) for _, c, n, _, p in card_rows]), (have, record.values())):
        for p, c, n in files:
            if p.count('/') == 2 and p.lower().startswith('nxc/') and not is_clip(p):
                out.setdefault(p.split('/')[1].lower(), set()).add((p.lower(), c, n))
    return {f for f, files in want.items() if have.get(f) == files}


def scan(card, but=()):
    """Every file in c:/nxc and in each folder in it, but the record, NEWS.TXT, LAUNCH.DAT, the clips, the loader's
    build cache (c:/nxc/_cache) and the folders of but, as UPDATE looks at them; and how many entries each folder holds
    (its . and .. not counted)."""
    top = card.find('nxc')
    files, entries = [], {}
    if top is None or not card.isdir(top):
        return files, entries
    for name, is_dir, size in card.listdir(top):
        if is_dir and (name.lower() == CACHE.split('/')[1] or name.lower() in but):
            continue
        if is_dir:
            inside = card.listdir(top + '/' + name)
            entries[name] = len(inside)
            for n, d, s in inside:
                if not d and not is_clip('nxc/%s/%s' % (name, n)):
                    files.append(CardFile(name, n, s))
        elif name.lower() not in ('installed.txt', 'news.txt', 'launch.dat'):
            files.append(CardFile(None, name, size))
    return files, entries


def make_plan(card, rows, rid, record, known):
    """The plan of an update to the release of these rows on this card: the steps INSTALL.NEX's UPDATE takes
    (tools/setup_card.py, update), in its order, with the launcher's own file last; and the record and NEWS.TXT it
    writes. UPDATE's work on browser.cfg, enMenus.cfg and the top folders is not the client's: INSTALL.NEX has left
    them so on a card whose launcher has the client (spec/UPDATE-PROTOCOL.md, needs). known() gives KNOWN.TXT's
    (path, crc, size), fetched only if a file needs it."""
    plan = Plan(rid)
    card_rows = [r for r in rows if r[3] == 'c']
    entries = [(p, c, n) for _, c, n, _, p in card_rows]
    by_path = {p.lower(): r for r in card_rows for p in [r[4]]}
    same_there = unchanged(card_rows, record)
    files, counts = scan(card, same_there)
    got_known = []

    def candidates(path, size):
        out = {c for p, c, n in entries if n == size and p.lower() == path.lower()}
        kind = path.lower().endswith(KNOWN_KINDS) or path.lower() == README.lower()
        if kind:
            if not got_known:
                got_known.append(known())
            out |= {c for p, c, n in got_known[0] if n == size and p.lower() == path.lower()}
        return out

    for f in files:
        rec = record.get(f.path.lower())
        if rec and rec[2] == f.size:
            target = by_path.get(f.path.lower())
            if (target and target[1:3] == rec[1:]) or card.crc(card.find(f.path)) == rec[1]:
                f.ours, f.crc = True, rec[1]
            continue
        want = candidates(f.path, f.size)
        if want:
            crc = card.crc(card.find(f.path))
            if crc in want:
                f.ours, f.crc = True, crc
    on_card = {f.path.lower(): f for f in files}
    writes, deletes, keep = [], [], []
    for p, c, n in entries:
        if p in LOADER or is_clip(p):
            continue
        if p.count('/') == 2 and p.split('/')[1].lower() in same_there:
            keep.append(p.lower())
            continue
        f = on_card.get(p.lower())
        if f is None:
            writes.append((p, card.place(p), True))
        elif not f.ours:
            continue
        elif f.crc == c and f.size == n:
            keep.append(p.lower())
        else:
            writes.append((p, card.find(f.path), False))
    deletes = [f for f in files if f.ours and f.path.lower() not in by_path]
    # the loader and its hand-off, whoever put them there, if not the release's; then the loader's old name deleted
    loaders = False
    for p in LOADER:
        row = by_path.get(p.lower())
        if row is None or p == LAUNCHER:
            continue
        if not same(card, p, row[1], row[2]):
            plan.steps.append(('S', plan.need(row), card.place(p)))
            loaders = True
    old = card.find(OLD_LOADER)
    if old is not None and not card.isdir(old):
        plan.steps.append(('D', '-', old))
    left = {}
    for f in deletes:
        plan.steps.append(('D', '-', card.find(f.path)))
        if f.folder is not None:
            left[f.folder.lower()] = left.get(f.folder.lower(), counts[f.folder]) - 1
    for p, where, added in writes:
        plan.steps.append(('C', plan.need(by_path[p.lower()]), where))
        if added and p.count('/') == 2 and p.split('/')[1].lower() in left:
            left[p.split('/')[1].lower()] += 1
    for folder, count in left.items():
        if count == 0:
            plan.steps.append(('R', '-', card.find('nxc/' + folder)))
    # the clips: those gone (each a file); if one went, each folder of nxc/_games/SHOW named 0 or a letter that holds
    # nothing but files deleted, then SHOW if each thing in it went so; then each clip not the release's (drop_clips,
    # then copy_clips: a folder removed here is made again by a C step that writes into it)
    clip_rows = [r for r in card_rows if is_clip(r[4])]
    gone = {e[0].lower(): e[0] for k, e in record.items() if is_clip(e[0])}
    for k in [r[4].lower() for r in clip_rows]:
        gone.pop(k, None)
    dropped = set()
    for p in gone.values():
        here = card.find(p)
        if here is not None and not card.isdir(here):
            plan.steps.append(('D', '-', here))
            dropped.add(here)
    show = card.find(SHOW) if dropped else None
    if show is not None and card.isdir(show):
        left = []
        for name, is_dir, _ in card.listdir(show):
            sub = show + '/' + name
            if is_dir and len(name) == 1 and name.upper() in '0ABCDEFGHIJKLMNOPQRSTUVWXYZ' and \
                    all(sub + '/' + n in dropped for n, _, _ in card.listdir(sub)):
                plan.steps.append(('R', '-', sub))
            else:
                left.append(name)
        if not left:
            plan.steps.append(('R', '-', show))
    for row in clip_rows:
        rec = record.get(row[4].lower())
        if not same(card, row[4], row[1], row[2], rec):
            plan.steps.append(('C', plan.need(row), card.place(row[4])))
    # the loader's build cache, stale if the loader, its hand-off or a patch file changed: each file, then the folder
    # if that leaves it empty
    patch_written = any(p.count('/') == 2 and p.lower().startswith('nxc/') for p, _, _ in writes)
    cache = card.find(CACHE)
    if (loaders or deletes or patch_written) and cache is not None and card.isdir(cache):
        inside = card.listdir(cache)
        for name, is_dir, _ in inside:
            if not is_dir:
                plan.steps.append(('D', '-', cache + '/' + name))
        if not any(is_dir for _, is_dir, _ in inside):
            plan.steps.append(('R', '-', cache))
    written = {p.lower() for p, _, _ in writes}
    plan.record = b'NXC installed %s\r\n' % rid.encode() + b''.join(
        b'%08x %d %s\r\n' % (c, n, p.encode('ascii')) for p, c, n in entries
        if p in LOADER or is_clip(p) or p.lower() in written or p.lower() in keep)
    kinds = {}
    plan.games = games(files, deletes, [p for p, _, _ in writes], kinds)
    order = []
    for p, _, _ in entries:
        if p.count('/') == 2 and p.split('/')[1] not in order:
            order.append(p.split('/')[1])
    marks = [('N' if kinds[f.lower()] == 'new' else 'U', f) for f in order
             if kinds.get(f.lower()) in ('new', 'updated')]
    news = b''.join(b'%s %s\r\n' % (k.encode(), f.encode('ascii')) for k, f in marks)
    if news and read_or_none(card, NEWS) != news:
        plan.news = news
        plan.steps.append(('S', NEWS_STAGED, card.place(NEWS)))
    if read_or_none(card, RECORD) != plan.record:
        plan.steps.append(('S', RECORD_STAGED, card.place(RECORD)))
    row = by_path.get(LAUNCHER.lower())
    if row is not None and not same(card, LAUNCHER, row[1], row[2]):
        plan.steps.append(('S', plan.need(row), card.place(LAUNCHER)))
    return plan


def same(card, path, crc, size, rec=None):
    """Is the card's file at path this one? By its size, then the record's CRC if the record has it at that size and
    the release's CRC (no read), or else its CRC read."""
    p = card.find(path)
    if p is None or card.isdir(p) or card.size(p) != size:
        return False
    if rec and rec[1:] == (crc, size):
        return True
    return card.crc(p) == crc


def read_or_none(card, path):
    p = card.find(path)
    return card.read(p) if p else None


def games(files, deletes, written, kinds):
    """New, updated and removed games, as UPDATE counts them (tools/setup_card.py, games)."""
    before, changed = {}, set()
    for f in files:
        if f.folder is not None and f.ours:
            before[f.folder.lower()] = before.get(f.folder.lower(), 0) + 1
    after = dict(before)
    for f in deletes:
        if f.folder is not None:
            after[f.folder.lower()] -= 1
            changed.add(f.folder.lower())
    ours = {f.path.lower() for f in files if f.folder is not None and f.ours}
    for p in written:
        if p.count('/') == 2:
            folder = p.split('/')[1].lower()
            if p.lower() not in ours:
                after[folder] = after.get(folder, 0) + 1
            changed.add(folder)
    out = {'new': 0, 'updated': 0, 'removed': 0}
    for folder in set(before) | set(after):
        if folder.startswith('_'):
            continue
        b, a = before.get(folder, 0), after.get(folder, 0)
        kind = 'new' if b == 0 and a > 0 else 'removed' if b > 0 and a == 0 else \
            'updated' if b > 0 and folder in changed else None
        if kind:
            out[kind] += 1
            kinds[folder] = kind
    return out


# ---- fetching: only what changed, each file checked, a dropped connection gone on with

def download(card, site, plan, say=print):
    """Each object the plan needs, into c:/nxcupd as NAME.PRT while it comes, then NAME.OBJ once its length and hash
    are right. What a cut or a dropped connection left is gone on with by a Range; a wrong file is fetched again once,
    from its start."""
    names = sorted(plan.objects, key=lambda k: [s[1] for s in plan.steps].index(k + '.OBJ'))
    total = sum(plan.objects[k][1] for k in names if not card.exists('%s/%s.OBJ' % (STAGE, k)))
    done = 0
    for name in names:
        digest, size, path = plan.objects[name]
        obj, part = '%s/%s.OBJ' % (STAGE, name), '%s/%s.PRT' % (STAGE, name)
        if card.exists(obj):
            cached = card.find(obj)
            if card.size(cached) == size and nxc_sign.file_hash(card.read(cached)) == digest:
                continue
            card.delete(cached)
            raise Failed('Staged copy of %s is damaged. Retry the update.' % path)
        if size == 0:
            card.write(obj, b'')
            continue
        for attempt in (1, 2):
            have = card.size(card.find(part)) if card.exists(part) else 0
            if have > size:
                card.delete(card.find(part))
                have = 0
            idle = 0
            while have < size:
                before = have
                try:
                    have = fetch_part(card, site, digest, part, have, size)
                except (Dropped, NoAnswer):
                    have = card.size(card.find(part)) if card.exists(part) else 0
                idle = 0 if have > before else idle + 1
                if idle >= TRIES:
                    raise Failed('No answer from %s' % HOST)
            if nxc_sign.file_hash(card.read(card.find(part))) == digest:
                card.rename(card.find(part), name + '.OBJ')
                break
            card.delete(card.find(part))
            if attempt == 2:
                raise Failed('The site sent a wrong copy of %s' % path.rsplit('/', 1)[-1])
        done += size
        say('fetched %s (%d of %d bytes)' % (path, done, total))


def fetch_part(card, site, digest, part, have, size):
    """One GET of an object into its .PRT: all of it when the card has none of it, or with a Range from the byte the
    card has. A server that ignores the Range sends all of it (200): the .PRT is then begun again with that. Returns
    how many bytes the .PRT holds after it; Dropped if the connection ended early (what came is kept)."""
    at = {'n': have, 'fresh': have == 0}

    def head(status, first, total):
        if total != size:
            raise Failed('The site sent a wrong copy')
        if status == 200:
            at['n'], at['fresh'] = 0, True
        elif first != have:
            raise Failed('A wrong range came back')

    def sink(piece):
        if at['fresh']:
            card.write(card.place(part), piece)
            at['fresh'] = False
        else:
            card.append(card.find(part), piece)
        at['n'] += len(piece)

    site.stream(object_path(digest), sink, have if have else None, size - 1, head)
    return at['n']


# ---- applying: the journal

def write_plan(card, plan):
    """The plan made durable: the record and NEWS.TXT it writes staged, any old progress gone, then PLAN.NEW written
    and renamed PLAN.TXT, the moment the update is committed."""
    card.write('%s/%s' % (STAGE, RECORD_STAGED), plan.record)
    if plan.news is not None:
        card.write('%s/%s' % (STAGE, NEWS_STAGED), plan.news)
    if card.exists(DONE):
        card.delete(card.find(DONE))
    if card.exists(PLAN_NEW):
        card.delete(card.find(PLAN_NEW))
    card.write(PLAN_NEW, plan.text())
    card.rename(card.find(PLAN_NEW), 'PLAN.TXT')


STEP_RE = re.compile(rb'(?:([DR]) (-)|([CS]) ([0-9A-F]{8}\.OBJ|[A-Z]{1,8}\.STG)) ([ -~]{1,240})')


def read_plan(card):
    """The committed plan's steps, or None if there is none or it is not one. Every line is checked before any step
    is taken: its first line, each step a letter D, C, R or S, its source (- for D and R, a staged file for C and S)
    and a path of printable ASCII, and end last."""
    p = card.find(PLAN)
    if p is None:
        return None
    lines = lines_of(card.read(p))
    if len(lines) < 2 or not re.fullmatch(rb'NXC plan 1 \d{4}-\d\d-\d\d [0-9a-f]{7}', lines[0]) or lines[-1] != b'end':
        return None
    steps = []
    for line in lines[1:-1]:
        m = STEP_RE.fullmatch(line)
        if not m:
            return None
        kind, source, path = (m.group(1) or m.group(3)), (m.group(2) or m.group(4)), m.group(5)
        steps.append((kind.decode(), source.decode(), path.decode()))
    return steps


def apply(card, say=print):
    """Takes the committed plan's steps from the first not done (DONE.TXT holds a byte for each done), each one safe
    to take again; then clears c:/nxcupd. Returns how many steps were taken. Failed, and nothing taken, if PLAN.TXT
    is not a plan."""
    if not card.exists(PLAN):
        return 0
    steps = read_plan(card)
    if steps is None:
        raise Failed('The plan is not one')
    done = card.size(card.find(DONE)) if card.exists(DONE) else 0
    for kind, source, path in steps[done:]:
        step(card, kind, source, path)
        if card.exists(DONE):
            card.append(card.find(DONE), b'.')
        else:
            card.write(DONE, b'.')
    clean(card)
    return len(steps) - done


def step(card, kind, source, path):
    src = '%s/%s' % (STAGE, source)
    if kind == 'D':
        if card.exists(path):
            card.delete(card.find(path))
    elif kind == 'R':
        p = card.find(path)
        if p is not None and card.isdir(p) and not card.listdir(p):
            card.rmdir(p)
    elif kind == 'C':
        folder = path.rpartition('/')[0]
        if folder:
            card.makedirs(folder)
        card.write(card.place(path), card.read(card.find(src)))
    elif kind == 'S':
        swap(card, src, path)
    else:
        raise Failed('The plan is not one')


def swap(card, src, path):
    """A file swapped in whole: copied beside it as NAME.NEW, NAME renamed NAME.OLD, NAME.NEW renamed NAME, NAME.OLD
    deleted. The launcher's own NXC.OLD is kept: it is the file the launcher runs from, and the next start deletes
    it. Safe to take again from the start after a cut anywhere in it; a file that is the staged one already is left
    as it is (so a launcher that has just started is never renamed again)."""
    new, old = temp_name(path, 'NEW'), temp_name(path, 'OLD')
    data = card.read(card.find(src))
    here = card.find(path)
    if here is not None and card.size(here) == len(data) and card.read(here) == data:
        if path.lower() != LAUNCHER.lower() and card.exists(old):
            card.delete(card.find(old))
        if card.exists(new):
            card.delete(card.find(new))
        return
    card.write(card.place(new), data)
    if card.exists(old):
        card.delete(card.find(old))
    if card.exists(path):
        card.rename(card.find(path), old.rsplit('/', 1)[-1])
    card.rename(card.find(new), path.rsplit('/', 1)[-1])
    if path.lower() != LAUNCHER.lower() and card.exists(old):
        card.delete(card.find(old))


def clean(card):
    """c:/nxcupd after an update: the plan first (so that nothing is taken again), then every staged file, PLAN.NEW,
    FILES.TXT and KNOWN.TXT, and DONE.TXT last, so that a cut in the clean-up leaves DONE.TXT for the next start to
    clean up again. The state, the last announcement and anything else are kept."""
    if card.exists(PLAN):
        card.delete(card.find(PLAN))
    stage = card.find(STAGE)
    if stage is None:
        return
    for name, is_dir, _ in card.listdir(stage):
        if not is_dir and (name.upper().endswith(('.OBJ', '.PRT', '.STG')) or
                           name.upper() in ('PLAN.NEW', 'FILES.TXT', 'KNOWN.TXT')):
            card.delete(stage + '/' + name)
    if card.exists(DONE):
        card.delete(card.find(DONE))


def start(card, say=print):
    """What the launcher does as it opens, before its list: the last launcher's NXC.OLD deleted, a committed plan
    finished (Failed if PLAN.TXT is not a plan, nothing taken), a clean-up cut short (DONE.TXT with no PLAN.TXT) done
    again, or a plan never committed (PLAN.NEW alone) deleted. Returns how many of the plan's steps were taken."""
    old = temp_name(LAUNCHER, 'OLD')
    if card.exists(old):
        card.delete(card.find(old))
    if card.exists(PLAN):
        n = apply(card, say)
        say('Finishing the update (%d steps)' % n)
        return n
    if card.exists(DONE):
        clean(card)
    elif card.exists(PLAN_NEW):
        card.delete(card.find(PLAN_NEW))
    return 0


def rescue_launcher(card):
    """What .nxcload (or the player, in the Browser) does if the power went between the launcher's two renames:
    c:/dot/NXC is not there and NXC.NEW is, whole. Renames it NXC."""
    new = temp_name(LAUNCHER, 'NEW')
    if not card.exists(LAUNCHER) and card.exists(new):
        card.rename(card.find(new), 'NXC')
        return True
    return False


def update(card, site, pub, say=print):
    """What U does: start's recovery, the check, the plan, the fetch, the plan written, then applied. Returns the
    line the launcher shows at the end."""
    start(card, say)
    rec = read_record(card)
    if rec is None:
        return 'No record: c:/nxc/INSTALLED.TXT'
    if card.find(LOADER[0]) is None:                # (also a card with only the old name: its NXC line calls .nexclash)
        return 'nxc is not set up on this card: use INSTALL.NEX'
    state = read_state(card)
    fields = fetch_announcement(card, site, pub, state)
    if is_current(fields['release'], rec[0]):
        return 'Up to date'
    if fields['needs'] > CLIENT:
        return 'A new release needs INSTALL.NEX: see github.com/jattree/nxc'
    rows = fetch_files(card, site, fields)

    def known():
        row = next((r for r in rows if r[3] == 'r' and r[4] == 'KNOWN.TXT'), None)
        if row is None:
            return []
        data = site.get(object_path(row[0]), limit=row[2])
        if nxc_sign.file_hash(data) != row[0]:
            raise Failed('The site sent a wrong copy of KNOWN.TXT')
        out = []
        for line in lines_of(data)[1:]:
            m = re.fullmatch(rb'([0-9a-f]{8}) (\d+) (.+)', line)
            if m:
                out.append((m.group(3).decode('ascii', 'replace'), int(m.group(1), 16), int(m.group(2))))
        return out

    plan = make_plan(card, rows, fields['release'], rec[1], known)
    staged = sum(n for k, (_, n, _) in plan.objects.items() if not card.exists('%s/%s.OBJ' % (STAGE, k)))
    if card.free() < staged + plan.written + ROOM:
        return 'The card is nearly full: %d K more needed' % ((staged + plan.written + ROOM - card.free()) // 1024 + 1)
    card.makedirs(STAGE)
    download(card, site, plan, say)
    # the banner cleared before the commit, so that none ever offers an update a start is finishing
    state = read_state(card)
    state.seen, state.ready = max(state.seen, fields['seq']), None
    write_state(card, state)
    write_plan(card, plan)
    apply(card, say)
    g = plan.games
    return 'Updated to %s: %d new, %d updated, %d removed. Open NXC Games again' % (
        fields['release'], g['new'], g['updated'], g['removed'])


# ---- a site on this computer, as GitHub Pages serves it (byte ranges, a Content-Length always)

class SiteHandler(http.server.BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    root = '.'
    faults = {}                         # path: bytes to serve instead (a test's tampering)
    hits = []

    def log_message(self, *args):
        pass

    def do_GET(self):
        path = self.path.split('?')[0]
        self.hits.append((path, self.headers.get('Range')))
        if path in self.faults:
            data = self.faults[path]
        else:
            host = os.path.normpath(os.path.join(self.root, *[p for p in path.split('/') if p not in ('', '..')]))
            if not host.startswith(os.path.abspath(self.root)) or not os.path.isfile(host):
                body = b'<html>Not found</html>'
                self.send_response(404)
                self.send_header('Content-Length', str(len(body)))
                self.send_header('Connection', 'close')
                self.end_headers()
                self.wfile.write(body)
                return
            with open(host, 'rb') as g:
                data = g.read()
        rng = re.fullmatch(r'bytes=(\d+)-(\d*)', self.headers.get('Range') or '')
        if rng and int(rng.group(1)) < len(data):
            first = int(rng.group(1))
            last = min(int(rng.group(2)) if rng.group(2) else len(data) - 1, len(data) - 1)
            self.send_response(206)
            self.send_header('Content-Range', 'bytes %d-%d/%d' % (first, last, len(data)))
            data = data[first:last + 1]
        elif rng:
            self.send_response(416)
            self.send_header('Content-Range', 'bytes */%d' % len(data))
            data = b''
        else:
            self.send_response(200)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Accept-Ranges', 'bytes')
        self.send_header('Connection', 'close')
        self.end_headers()
        self.wfile.write(data)
        self.close_connection = True


class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def serve(root, port=0):
    """A site folder served on this computer (on a free port with 0). Returns the server; its thread runs it."""
    handler = type('Handler', (SiteHandler,), {'root': os.path.abspath(root), 'faults': {}, 'hits': []})
    server = Server(('127.0.0.1', port), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


# ---- the command line

def main(argv=None):
    ap = argparse.ArgumentParser(prog='nxc_update_ref.py', description='The update client, as the Next runs it.')
    sub = ap.add_subparsers(dest='cmd', required=True)
    for name in ('check', 'update', 'start'):
        p = sub.add_parser(name)
        p.add_argument('card', metavar='CARD')
        p.add_argument('--site', default=SITE)
        p.add_argument('--pub', default=DEFAULT_PUB)
        if name == 'check':
            p.add_argument('--today', help='the clock\'s date, YYYY-MM-DD (none: a Next with no clock)')
            p.add_argument('--manual', action='store_true', help='as U: check whether due or not')
    s = sub.add_parser('serve')
    s.add_argument('root', metavar='SITE_DIR')
    s.add_argument('--port', type=int, default=8080)
    a = ap.parse_args(argv)
    try:
        if a.cmd == 'serve':
            server = serve(a.root, a.port)
            print('serving %s on http://127.0.0.1:%d (Ctrl-C stops it)' % (a.root, server.server_address[1]))
            threading.Event().wait()
        card = open_card(a.card)
        if a.cmd == 'start':
            start(card)
            return 0
        pub = nxc_sign.read_public(a.pub)
        site = Site(a.site)
        if a.cmd == 'check':
            print(check(card, site, pub, a.today, a.manual) or 'no check due')
        else:
            print(update(card, site, pub))
    except (Failed, nxc_sign.Refused, OSError) as e:
        print(str(e), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
