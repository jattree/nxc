#!/usr/bin/env python3
"""Release signing for NXC's updates over Wi-Fi (spec/UPDATE-PROTOCOL.md): the key pair, the signed announcement, and
Ed25519 itself (RFC 8032), written out here so that the tools need only Python 3 and its standard library.

    python3 tools/nxc_sign.py keygen [--key FILE]                 make a key pair (the private key never printed)
    python3 tools/nxc_sign.py public [--key FILE] [-o FILE]       the public key, 64 hex digits
    python3 tools/nxc_sign.py announce RELEASE_DIR -o FILE [--key FILE | --key-env NAME] [--seq N] [--needs N]
    python3 tools/nxc_sign.py verify ANNOUNCE --pub FILE [--release RELEASE_DIR]
    python3 tools/nxc_sign.py cost                                 the Next's verify, counted in field operations

The private key file (default ~/.config/nxc/release-signing.key) is made with mode 600 in a folder of mode 700, never
inside a git work tree, and never over an existing file. --key-env reads the same 64 hex digits from an environment
variable instead, for a build machine that keeps the key as a secret. Nothing here ever prints or logs the private key.

The announcement (nxc/u1 on the site) is a fixed 289 bytes, CRLF lines, ASCII:

    NXC update 1
    seq YYYYMMDDHHMMSS            when it was signed, UTC: a later announcement always has a larger one
    release DATE SHORT            the release's id, as RELEASE.TXT's first line has it
    files SIZE HASH               the release's file list (nxc/DATE-SHORT/FILES.TXT): its length, 10 digits, and its
                                  BLAKE2s-256, 64 hex digits
    needs NN                      the lowest update client that can install it (01 now)
    sig SIG                       Ed25519 over every byte before "sig ", 128 hex digits
"""
import argparse, datetime, hashlib, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_KEY = os.path.join(os.path.expanduser('~'), '.config', 'nxc', 'release-signing.key')
KEY_HEAD = 'NXC release signing key 1'
ANNOUNCE_SIZE = 289
NEEDS = 1                       # the update client this protocol version is (spec/UPDATE-PROTOCOL.md, "needs")


class Refused(Exception):
    pass


# ---- Ed25519 (RFC 8032, section 5.1), for signing and as the reference for the Next's verify

P = 2 ** 255 - 19
L = 2 ** 252 + 27742317777372353535851937790883648493
D = -121665 * pow(121666, P - 2, P) % P
SQRT_M1 = pow(2, (P - 1) // 4, P)
ZERO = (0, 1, 1, 0)             # extended coordinates (X, Y, Z, T), x = X/Z, y = Y/Z, xy = T/Z


def _inv(x):
    return pow(x, P - 2, P)


def _recover_x(y, sign):
    if y >= P:
        return None
    x2 = (y * y - 1) * _inv(D * y * y + 1) % P
    if x2 == 0:
        return None if sign else 0
    x = pow(x2, (P + 3) // 8, P)
    if (x * x - x2) % P:
        x = x * SQRT_M1 % P
    if (x * x - x2) % P:
        return None
    return P - x if x & 1 != sign else x


_BY = 4 * _inv(5) % P
_BX = _recover_x(_BY, 0)
B = (_BX, _BY, 1, _BX * _BY % P)


def _add(p, q):
    a = (p[1] - p[0]) * (q[1] - q[0]) % P
    b = (p[1] + p[0]) * (q[1] + q[0]) % P
    c = 2 * p[3] * q[3] * D % P
    d = 2 * p[2] * q[2] % P
    e, f, g, h = b - a, d - c, d + c, b + a
    return e * f % P, g * h % P, f * g % P, e * h % P


def _times(k, p):
    q = ZERO
    while k:
        if k & 1:
            q = _add(q, p)
        p = _add(p, p)
        k >>= 1
    return q


def _encode(p):
    zi = _inv(p[2])
    x, y = p[0] * zi % P, p[1] * zi % P
    return (y | (x & 1) << 255).to_bytes(32, 'little')


def _decode(s):
    if len(s) != 32:
        return None
    y = int.from_bytes(s, 'little')
    x = _recover_x(y & (1 << 255) - 1, y >> 255)
    if x is None:
        return None
    y &= (1 << 255) - 1
    return x, y, 1, x * y % P


def _h(*parts):
    return int.from_bytes(hashlib.sha512(b''.join(parts)).digest(), 'little')


def _secret(seed):
    h = hashlib.sha512(seed).digest()
    a = int.from_bytes(h[:32], 'little') & (1 << 254) - 8 | 1 << 254
    return a, h[32:]


def public_key(seed):
    """The 32-byte public key of a 32-byte private seed."""
    return _encode(_times(_secret(seed)[0], B))


def sign(seed, message):
    """The 64-byte Ed25519 signature of message."""
    a, prefix = _secret(seed)
    pub = _encode(_times(a, B))
    r = _h(prefix, message) % L
    big_r = _encode(_times(r, B))
    s = (r + _h(big_r, pub, message) % L * a) % L
    return big_r + s.to_bytes(32, 'little')


def verify(pub, message, sig):
    """Ed25519 as the Next checks it: S below L, the key a point, and [S]B - [k]A encoded byte for byte as R."""
    if len(sig) != 64 or len(pub) != 32:
        return False
    a = _decode(pub)
    s = int.from_bytes(sig[32:], 'little')
    if a is None or s >= L:
        return False
    k = _h(sig[:32], pub, message) % L
    minus_a = ((P - a[0]) % P, a[1], 1, (P - a[3]) % P)
    return _encode(_add(_times(s, B), _times(k, minus_a))) == sig[:32]


# ---- the Next's verify, counted: what its time is made of

class Counted:
    """Field arithmetic mod P that counts its operations, for the cost of the Next's verify."""

    def __init__(self):
        self.ops = {'mul': 0, 'sq': 0, 'add': 0, 'sub': 0}

    def mul(self, a, b):
        self.ops['mul'] += 1
        return a * b % P

    def sq(self, a):
        self.ops['sq'] += 1
        return a * a % P

    def add(self, a, b):
        self.ops['add'] += 1
        return (a + b) % P

    def sub(self, a, b):
        self.ops['sub'] += 1
        return (a - b) % P


def niels(p):
    """A point as the Next's tables hold it: y+x, y-x and 2dxy, of its affine x and y (96 bytes)."""
    zi = _inv(p[2])
    x, y = p[0] * zi % P, p[1] * zi % P
    return (y + x) % P, (y - x) % P, 2 * D * x * y % P


def next_tables(pub):
    """The two tables the Next's verify reads, made on a computer: j times B and j times -A for j = 0 to 15, each
    point as niels() has it, 32-byte little-endian numbers: 2 x 16 x 96 = 3,072 bytes. The B table is the same for
    every key; the -A table goes in the launcher with its key."""
    a = _decode(pub)
    if a is None:
        raise Refused('the public key is not a point')
    minus_a = ((P - a[0]) % P, a[1], 1, (P - a[3]) % P)
    out = []
    for base in (B, minus_a):
        q = ZERO
        for _ in range(16):
            out.append(niels(q))
            q = _add(q, base)
    return out


def _double(f, p, with_t):
    """dbl-2008-hwcd for a = -1: 4 squares and 3 multiplies, 4 if T is wanted (the next step adds)."""
    x, y, z = p[0], p[1], p[2]
    a, b, c = f.sq(x), f.sq(y), f.sq(z)
    c = f.add(c, c)
    h = f.add(a, b)
    e = f.sub(h, f.sq(f.add(x, y)))
    g = f.sub(a, b)
    ff = f.add(c, g)
    return f.mul(e, ff), f.mul(g, h), f.mul(ff, g), f.mul(e, h) if with_t else None


def _madd(f, p, q):
    """p plus a table point (niels): 7 multiplies."""
    a = f.mul(f.sub(p[1], p[0]), q[1])
    b = f.mul(f.add(p[1], p[0]), q[0])
    c = f.mul(p[3], q[2])
    d = f.add(p[2], p[2])
    e, ff, g, h = f.sub(b, a), f.sub(d, c), f.add(d, c), f.add(b, a)
    return f.mul(e, ff), f.mul(g, h), f.mul(ff, g), f.mul(e, h)


def _invert(f, z):
    """z^(P-2) by the usual chain: 254 squares and 11 multiplies."""
    def sqn(v, n):
        for _ in range(n):
            v = f.sq(v)
        return v
    z2 = f.sq(z)
    z9 = f.mul(sqn(z2, 2), z)
    z11 = f.mul(z9, z2)
    z_5_0 = f.mul(f.sq(z11), z9)
    z_10_0 = f.mul(sqn(z_5_0, 5), z_5_0)
    z_20_0 = f.mul(sqn(z_10_0, 10), z_10_0)
    z_40_0 = f.mul(sqn(z_20_0, 20), z_20_0)
    z_50_0 = f.mul(sqn(z_40_0, 10), z_10_0)
    z_100_0 = f.mul(sqn(z_50_0, 50), z_50_0)
    z_200_0 = f.mul(sqn(z_100_0, 100), z_100_0)
    z_250_0 = f.mul(sqn(z_200_0, 50), z_50_0)
    return f.mul(sqn(z_250_0, 5), z11)


def next_verify(tables, pub, message, sig, f=None):
    """The verify the Next runs, step for step, on the tables of next_tables: S and k in 4-bit digits from the top,
    four doublings then a table point of each between digits, one inversion at the end. Gives the same answer as
    verify(); f (a Counted) counts what it did."""
    f = f or Counted()
    if len(sig) != 64:
        return False
    s = int.from_bytes(sig[32:], 'little')
    if s >= L:
        return False
    k = _h(sig[:32], pub, message) % L
    tb, ta = tables[:16], tables[16:]
    q = None
    for i in range(63, -1, -1):
        ds, dk = s >> 4 * i & 15, k >> 4 * i & 15
        if q is not None:
            for n in range(4):
                q = _double(f, q, n == 3)
        for digit, table in ((ds, tb), (dk, ta)):
            if digit:
                if q is None:
                    y_plus_x, y_minus_x, t2d = table[digit]
                    x = (y_plus_x - y_minus_x) * _inv(2) % P
                    y = (y_plus_x + y_minus_x) * _inv(2) % P
                    q = (x, y, 1, x * y % P)        # (a table entry, copied: no arithmetic on the Next)
                else:
                    q = _madd(f, q, table[digit])
    if q is None:
        q = ZERO
    zi = _invert(f, q[2])
    x, y = f.mul(q[0], zi), f.mul(q[1], zi)
    return (y | (x & 1) << 255).to_bytes(32, 'little') == sig[:32]


# ---- keys

def in_git_tree(path):
    folder = os.path.dirname(os.path.abspath(path))
    while not os.path.isdir(folder):
        folder = os.path.dirname(folder)
    r = subprocess.run(['git', '-C', folder, 'rev-parse', '--is-inside-work-tree'], capture_output=True, text=True)
    return r.returncode == 0 and r.stdout.strip() == 'true'


def write_key(path, seed):
    """Writes a private key file: mode 600, its folder 700, never in a git work tree, never over a file."""
    if in_git_tree(path):
        raise Refused('%s is inside a git work tree: keep the private key outside every repository' % path)
    if os.path.exists(path):
        raise Refused('%s is there already: it is not replaced' % path)
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, mode=0o700, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w') as g:
        g.write('%s\n%s\n' % (KEY_HEAD, seed.hex()))


def seed_from_text(text, where):
    lines = text.split()
    words = [w for w in lines if re.fullmatch(r'[0-9a-f]{64}', w)]
    if len(words) != 1:
        raise Refused('%s does not hold a key' % where)
    return bytes.fromhex(words[0])


def read_key(path=None, env=None):
    """The private seed, from a key file or an environment variable (never echoed)."""
    if env:
        value = os.environ.get(env, '').strip().lower()
        if not value:
            raise Refused('%s is not set' % env)
        return seed_from_text(value, env)
    path = path or DEFAULT_KEY
    if not os.path.isfile(path):
        raise Refused('%s is not there: make one with "nxc_sign.py keygen"' % path)
    if os.name == 'posix' and os.stat(path).st_mode & 0o077:
        raise Refused('%s can be read by others: chmod 600 it' % path)
    with open(path) as g:
        return seed_from_text(g.read(), path)


def read_public(path):
    with open(path) as g:
        words = re.findall(r'\b[0-9a-f]{64}\b', g.read())
    if len(words) != 1:
        raise Refused('%s does not hold a public key' % path)
    return bytes.fromhex(words[0])


# ---- the announcement

def file_hash(data):
    """The hash every file of the protocol is known by: BLAKE2s-256."""
    return hashlib.blake2s(data).digest()


def seq_now():
    return datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d%H%M%S')


def announcement_body(seq, release_id, files, needs=NEEDS):
    """The signed part of the announcement for a release id ("DATE SHORT") and its file list's bytes."""
    if not re.fullmatch(r'\d{14}', seq):
        raise Refused('seq must be 14 digits, YYYYMMDDHHMMSS')
    if not re.fullmatch(r'\d{4}-\d\d-\d\d [0-9a-f]{7}', release_id):
        raise Refused('%r is not a release id' % release_id)
    if not 1 <= needs <= 99:
        raise Refused('needs is 1 to 99')
    return (b'NXC update 1\r\nseq %s\r\nrelease %s\r\nfiles %010d %s\r\nneeds %02d\r\n'
            % (seq.encode(), release_id.encode(), len(files), file_hash(files).hex().encode(), needs))


def announce(seed, seq, release_id, files, needs=NEEDS):
    body = announcement_body(seq, release_id, files, needs)
    out = body + b'sig ' + sign(seed, body).hex().encode() + b'\r\n'
    assert len(out) == ANNOUNCE_SIZE
    return out


ANNOUNCE_RE = re.compile(rb'NXC update 1\r\nseq (\d{14})\r\nrelease (\d{4}-\d\d-\d\d [0-9a-f]{7})\r\n'
                         rb'files (\d{10}) ([0-9a-f]{64})\r\nneeds (\d\d)\r\n')


def parse_announcement(data):
    """The fields of an announcement, or None if it is not one byte for byte (its signature is not checked here)."""
    if len(data) != ANNOUNCE_SIZE:
        return None
    m = ANNOUNCE_RE.fullmatch(data[:155])
    tail = re.fullmatch(rb'sig ([0-9a-f]{128})\r\n', data[155:])
    if not m or not tail:
        return None
    return {'seq': m.group(1).decode(), 'release': m.group(2).decode(), 'files_size': int(m.group(3)),
            'files_hash': bytes.fromhex(m.group(4).decode()), 'needs': int(m.group(5)), 'body': data[:155],
            'sig': bytes.fromhex(tail.group(1).decode())}


def check_announcement(data, pub):
    """The fields of an announcement whose signature the key makes, or None."""
    a = parse_announcement(data)
    if a is None or not verify(pub, a['body'], a['sig']):
        return None
    return a


# ---- the command line

def main(argv=None):
    ap = argparse.ArgumentParser(prog='nxc_sign.py', description='Sign NXC releases for updates over Wi-Fi.')
    sub = ap.add_subparsers(dest='cmd', required=True)
    k = sub.add_parser('keygen', help='make a key pair')
    k.add_argument('--key', default=DEFAULT_KEY, help='where the private key goes (default %(default)s)')
    k.add_argument('--pub', help='also write the public key here')
    p = sub.add_parser('public', help='the public key of a private key')
    p.add_argument('--key', default=DEFAULT_KEY)
    p.add_argument('--key-env')
    p.add_argument('-o', '--out')
    a = sub.add_parser('announce', help='sign a release folder: write its announcement')
    a.add_argument('release')
    a.add_argument('-o', '--out', required=True)
    a.add_argument('--key', default=DEFAULT_KEY)
    a.add_argument('--key-env', help='read the private key from this environment variable instead')
    a.add_argument('--seq', help='YYYYMMDDHHMMSS (default: now, UTC)')
    a.add_argument('--needs', type=int, default=NEEDS)
    v = sub.add_parser('verify', help='check an announcement, and a release folder against it')
    v.add_argument('announce')
    v.add_argument('--pub', required=True)
    v.add_argument('--release')
    sub.add_parser('cost', help="count the field operations of the Next's verify")
    args = ap.parse_args(argv)
    try:
        if args.cmd == 'keygen':
            seed = os.urandom(32)
            write_key(args.key, seed)
            pub = public_key(seed).hex()
            if args.pub:
                with open(args.pub, 'w') as g:
                    g.write(pub + '\n')
            print('private key written to %s (mode 600)' % args.key)
            print('public key %s' % pub)
        elif args.cmd == 'public':
            pub = public_key(read_key(args.key, args.key_env)).hex()
            if args.out:
                with open(args.out, 'w') as g:
                    g.write(pub + '\n')
            print(pub)
        elif args.cmd == 'announce':
            sys.path.insert(0, HERE)
            import make_release
            try:
                make_release.sign_release(args.release, args.out, args.key, args.key_env, args.seq, args.needs)
            except make_release.Refused as e:
                raise Refused(str(e)) from None
        elif args.cmd == 'verify':
            with open(args.announce, 'rb') as g:
                fields = check_announcement(g.read(), read_public(args.pub))
            if fields is None:
                raise Refused('%s is not an announcement this key signed' % args.announce)
            print('genuine: seq %(seq)s, release %(release)s' % fields)
            if args.release:
                sys.path.insert(0, HERE)
                import make_release
                try:
                    files = make_release.files_list(args.release)
                except make_release.Refused as e:
                    raise Refused(str(e)) from None
                if (len(files), file_hash(files)) != (fields['files_size'], fields['files_hash']):
                    raise Refused('%s is not the release the announcement names' % args.release)
                print('the release folder is the one it names')
        elif args.cmd == 'cost':
            seed = bytes(range(32))
            pub = public_key(seed)
            message = announcement_body('20261201000000', '2026-12-01 0123456', b'x')
            f = Counted()
            assert next_verify(next_tables(pub), pub, message, sign(seed, message), f)
            print('one verify: %(mul)d multiplies, %(sq)d squares, %(add)d adds, %(sub)d subtracts' % f.ops)
    except (Refused, OSError) as e:
        print('Refused: %s' % e, file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
