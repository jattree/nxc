#!/usr/bin/env python3
"""A test of the update over Wi-Fi on a real Next, with no public release: this repository's release, signed with a
TEST key (never the release key), laid out as the updates site and served on this computer, and a test build of the
launcher, NXCT, that trusts only that test key and asks this computer in place of updates.fogjaw.com
(c:/nxcupd/SITE.TXT, read by test builds only).

    python3 tools/upd_test_site.py OUT_DIR [--port 8080] [--no-serve] [--change N] [--serve-only]

OUT_DIR gets: NXCT (copy it to c:/dot/NXCT on the Next and run `.nxct check`, or `.nxct` for the list), SITE.TXT (copy
it to c:/nxcupd/SITE.TXT: this computer's address and port), site/ (what is served), release/ (the release built).
Then it serves site/ until Ctrl+C, with byte ranges, as GitHub Pages does. With --change N, for a test of U: the card is
first brought to release A by INSTALL.NEX's UPDATE from OUT_DIR/release/nxc-install.zip, and the site offers release B,
the same but for N .nfo files with a line added (a few K to fetch, a small plan, nothing a game needs).

The test key is fixed and public (TEST_SEED below), so a test build can be checked again later; a release build holds
only keys/release-public.txt, and nothing signed with this key is accepted by it."""
import argparse, datetime, hashlib, os, shutil, socket, subprocess, sys, tempfile, zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import make_release  # noqa: E402
import nxc_sign  # noqa: E402
import nxc_update_ref as ref  # noqa: E402

TEST_SEED = hashlib.sha256(b'NXC update test key: for test builds only, never a release').digest()


def lan_address():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(('192.0.2.1', 9))          # (no packet is sent: only the route is looked up)
        return s.getsockname()[0]
    except OSError:
        return '127.0.0.1'
    finally:
        s.close()


def test_build(pub_file, out, defines=('UPD_TEST',), commit='HEAD'):
    """NXC assembled from firmware/ as the commit has it (the work tree's with commit None), its upd_key.asm made for
    the test key: the file at out."""
    with tempfile.TemporaryDirectory() as d:
        fw = os.path.join(d, 'firmware')
        if commit:
            tar = subprocess.run(['git', '-C', ROOT, 'archive', commit, 'firmware', 'sdcard'], check=True,
                                 capture_output=True).stdout
            subprocess.run(['tar', '-x', '-C', d], input=tar, check=True)
        else:
            shutil.copytree(os.path.join(ROOT, 'firmware'), fw)
        subprocess.run([sys.executable, os.path.join(HERE, 'nxc_sign.py'), 'next-key', '--pub', pub_file, '-o',
                        os.path.join(fw, 'upd_key.asm')], check=True, capture_output=True)
        cmd = ['sjasmplus', '--nologo', '--raw=' + os.path.abspath(out)] + ['-D' + x for x in defines]
        subprocess.run(cmd + [os.path.join(fw, 'nxc.asm')], check=True, capture_output=True, cwd=fw)


def derive(a_folder, b_folder, n):
    """Release B from release A's folder: n of its .nfo files changed (a line added), RELEASE.TXT given their CRCs and
    sizes and a later id (A's date a day on, a short hash of the change). B's id."""
    shutil.copytree(a_folder, b_folder)
    head, entries = make_release.read_list(os.path.join(b_folder, make_release.LIST))
    date, short = head[len('NXC release '):].split()
    nfos = [p for p, _, _ in entries if p.lower().endswith('.nfo')][:n]
    changed = {}
    for p in nfos:
        host = os.path.join(b_folder, *p.split('/'))
        with open(host, 'rb') as g:
            data = g.read() + b'updated_by=a test of the update over Wi-Fi\r\n'
        with open(host, 'wb') as g:
            g.write(data)
        changed[p] = (zlib.crc32(data), len(data))
    day = (datetime.date.fromisoformat(date) + datetime.timedelta(days=1)).isoformat()
    rid = '%s %s' % (day, hashlib.sha1(('%s %d' % (short, n)).encode()).hexdigest()[:7])
    lines = ['NXC release %s' % rid]
    for p, c, size in entries:
        c, size = changed.get(p, (c, size))
        lines.append('%08x %d %s' % (c, size, p))
    with open(os.path.join(b_folder, make_release.LIST), 'wb') as g:
        g.write(('\r\n'.join(lines) + '\r\n').encode('ascii'))
    return rid, nfos


def build(out, port, address=None, change=0):
    os.makedirs(out, exist_ok=True)
    out = os.path.abspath(out)
    rel = os.path.join(out, 'release')
    shutil.rmtree(rel, ignore_errors=True)
    with tempfile.TemporaryDirectory() as d:                 # the release as the commit has it, not the work tree
        tree = os.path.join(d, 'tree')
        subprocess.run(['git', '-C', ROOT, 'worktree', 'add', '--detach', tree, 'HEAD'], check=True,
                       capture_output=True)
        try:
            subprocess.run([sys.executable, os.path.join(tree, 'tools', 'make_release.py'), rel],
                           check=True, capture_output=True)       # (its zip: INSTALL.NEX's UPDATE to release A)
        finally:
            subprocess.run(['git', '-C', ROOT, 'worktree', 'remove', '--force', tree], capture_output=True)
    folder = os.path.join(rel, make_release.NAME)
    rid = make_release.read_list(os.path.join(folder, make_release.LIST))[0][len('NXC release '):]
    if change:                                              # the site offers B; A's folder, to install from, stays
        b_folder = os.path.join(out, 'release-b', make_release.NAME)
        shutil.rmtree(os.path.dirname(b_folder), ignore_errors=True)
        rid, nfos = derive(folder, b_folder, change)
        folder = b_folder
        print('release B %s: %s changed' % (rid, ', '.join(nfos)))
    pub = os.path.join(out, 'test-public.txt')
    with open(pub, 'w') as g:
        g.write(nxc_sign.public_key(TEST_SEED).hex() + '\n')
    u1 = os.path.join(out, 'u1.txt')
    with open(u1, 'wb') as g:
        g.write(nxc_sign.announce(TEST_SEED, nxc_sign.seq_now(), rid, make_release.files_list(folder), 1))
    site = os.path.join(out, 'site')
    shutil.rmtree(site, ignore_errors=True)
    subprocess.run([sys.executable, os.path.join(HERE, 'pages_site.py'), folder, site, '--announce', u1, '--key', pub],
                   check=True, capture_output=True)
    test_build(pub, os.path.join(out, 'NXCT'))
    address = address or lan_address()
    with open(os.path.join(out, 'SITE.TXT'), 'w', newline='') as g:
        g.write('%s %d\r\n' % (address, port))
    return rid, address


def main(argv=None):
    ap = argparse.ArgumentParser(prog='upd_test_site.py', description=__doc__.split('\n')[0])
    ap.add_argument('out', metavar='OUT_DIR')
    ap.add_argument('--port', type=int, default=8080)
    ap.add_argument('--address', help='this computer\'s address on the Next\'s network (default: found)')
    ap.add_argument('--no-serve', action='store_true')
    ap.add_argument('--change', type=int, default=0, metavar='N',
                    help='offer release B: this release (A, in OUT_DIR/release, with its zip) with N .nfo files changed')
    ap.add_argument('--serve-only', action='store_true', help='serve OUT_DIR/site as it is, building nothing')
    a = ap.parse_args(argv)
    if a.serve_only:
        address = a.address or lan_address()
    else:
        rid, address = build(a.out, a.port, a.address, a.change)
        print('release %s, signed with the TEST key; the test launcher: %s' % (rid, os.path.join(a.out, 'NXCT')))
    print('c:/nxcupd/SITE.TXT on the Next: %s %d' % (address, a.port))
    if a.no_serve:
        return 0
    def said(self, fmt, *args):                 # each request on the terminal, so the test can be followed
        print('%s %s' % (self.address_string(), fmt % args), flush=True)
    handler = type('Handler', (ref.SiteHandler,), {'root': os.path.abspath(os.path.join(a.out, 'site')),
                                                    'faults': {}, 'hits': [], 'log_message': said})
    server = ref.Server(('0.0.0.0', a.port), handler)
    print('serving http://%s:%d/ (Ctrl+C stops it)' % (address, a.port))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == '__main__':
    sys.exit(main())
