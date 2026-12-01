#!/usr/bin/env python3
"""Lay out the updates site (updates.fogjaw.com, GitHub Pages) from a release folder (tools/make_release.py):

    python3 tools/pages_site.py RELEASE_DIR OUT_DIR [--announce FILE --key PUB_FILE] [--previous URL]

Plain files a Spectrum Next can fetch over plain HTTP, every text file CRLF (spec/UPDATE-PROTOCOL.md, "The site"):

    nxc/u1                  the signed announcement (tools/nxc_sign.py), only with --announce: checked first against
                            the public key and this release's FILES.TXT
    nxc/o/<h16>             every file of FILES.TXT, named by the first 16 hex digits of its BLAKE2s-256: the same
                            name for the same bytes in every release, so a Next fetches only what changed
    nxc/<id>/FILES.TXT      the release's file list (make_release.files_list), which the announcement signs
    nxc/<id>/RELEASE.TXT    and the rest of the release folder as it is, for a PC and for `.nxc check`
    nxc/<id>/INDEX.TXT      every file: sha256, size, short name, path (the NXCNET diagnostic reads it)
    nxc/<id>/o/<sha16>      every file again by that short name (for INDEX.TXT)
    nxc/latest              the current release id, its file count and total bytes (`.nxc check` reads it)
    test/hello.txt          a fixed small file for checking a Next can reach the site
    index.html              a short page for people

--previous URL (the live site) carries the release it signed last into the new site for one more release: its u1
when no --announce is given, its FILES.TXT and RELEASE.TXT, and its objects, each checked by its hash. A Next that
read the old u1 a moment before the new site went up (GitHub Pages caches each file up to 10 minutes) still finds
every file that u1 names. If the old site cannot be read, the new one is laid out without it.

Only the files of a release go on the site, and the release folder is checked first: nothing in it that is not a file
of the release, and nothing with a game file's extension."""
import argparse, hashlib, os, shutil, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import make_release  # noqa: E402
import nxc_sign  # noqa: E402

GAME_TYPES = ('.z80', '.sna', '.tap', '.tzx', '.rzx', '.nex', '.scr', '.dsk', '.trd', '.szx', '.tsx')


class Refused(Exception):
    pass


def check_public(release):
    """Refuses a release folder that holds anything but the files of its RELEASE.TXT and the four of the folder."""
    head, entries = make_release.read_list(os.path.join(release, make_release.LIST))
    allowed = {p.lower() for p, _, _ in entries} | {p.lower() for p in make_release.RELEASE_ONLY}
    for top, _, files in os.walk(release):
        for name in files:
            rel = os.path.relpath(os.path.join(top, name), release).replace(os.sep, '/')
            if rel.lower() not in allowed:
                raise Refused('%s is in the release folder but not in the release' % rel)
            if os.path.splitext(rel)[1].lower() in GAME_TYPES and rel != 'INSTALL.NEX':
                raise Refused('%s looks like a game file: it never goes on the site' % rel)


def object_rows(files):
    """(hash hex, crc, size, kind, path) of each line of a FILES.TXT."""
    out = []
    for line in files.split(b'\r\n')[1:]:
        if line:
            h, crc, size, kind, path = line.split(b' ', 4)
            out.append((h.decode(), int(crc, 16), int(size), kind.decode(), path.decode('ascii')))
    return out


def read(path):
    with open(path, 'rb') as g:
        return g.read()


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as g:
        g.write(data)


def carry_previous(url, out, pub, have, say):
    """The last signed release of the site at url, carried into out: its u1 (returned), FILES.TXT, RELEASE.TXT and the
    objects out has not, each checked by hash. None if there is none or it cannot be read."""
    import nxc_update_ref as ref
    try:
        site = ref.Site(url)
        data = site.get(ref.ANNOUNCE_PATH)
        fields = nxc_sign.check_announcement(data, pub)
        if fields is None:
            say('previous site: its u1 is not signed by this key: not carried')
            return None
        rid = fields['release'].replace(' ', '-')
        files = site.get('/nxc/%s/%s' % (rid, make_release.FILES))
        if (len(files), nxc_sign.file_hash(files)) != (fields['files_size'], fields['files_hash']):
            say('previous site: its FILES.TXT is not the one its u1 signs: not carried')
            return None
        rows = object_rows(files)
        got = {}
        for h, _, size, _, path in rows:
            if h[:16] in have or h[:16] in got:
                continue
            body = site.get(ref.object_path(bytes.fromhex(h)))
            if len(body) != size or nxc_sign.file_hash(body).hex() != h:
                say('previous site: %s is not what its FILES.TXT says: not carried' % path)
                return None
            got[h[:16]] = body
    except (ref.Failed, OSError, ValueError) as e:
        say('previous site: %s: not carried' % e)
        return None
    for name, body in got.items():
        write(os.path.join(out, 'nxc', 'o', name), body)
        have.add(name)
    write(os.path.join(out, 'nxc', rid, make_release.FILES), files)
    listed = next(h for h, _, _, kind, p in rows if kind == 'r' and p == make_release.LIST)
    release_txt = os.path.join(out, 'nxc', rid, make_release.LIST)
    if not os.path.exists(release_txt):
        shutil.copyfile(os.path.join(out, 'nxc', 'o', listed[:16]), release_txt)
    say('previous site: release %s carried (%d objects of its own)' % (fields['release'], len(got)))
    return data


def lay_out(release, out, announce=None, pub=None, previous=None, say=print):
    """Lays out the site in out (which must not exist yet). Returns the release's id, DATE-SHORT."""
    check_public(release)
    first = read(os.path.join(release, make_release.LIST)).split(b'\r\n')[0].decode('ascii').split()
    rid = '%s-%s' % (first[2], first[3])                 # "NXC release 2026-11-30 91dcf66" -> 2026-11-30-91dcf66
    try:
        files = make_release.files_list(release)
    except make_release.Refused as e:
        raise Refused(str(e)) from None
    signed = None
    if announce is not None:
        if pub is None:
            raise Refused('--announce needs --key, the public key to check it with')
        fields = nxc_sign.check_announcement(announce, pub)
        if fields is None:
            raise Refused('the announcement is not one this key signed')
        if fields['release'] != '%s %s' % (first[2], first[3]):
            raise Refused('the announcement is for release %s, not this one' % fields['release'])
        if (len(files), nxc_sign.file_hash(files)) != (fields['files_size'], fields['files_hash']):
            raise Refused('the announcement does not sign this release folder: it was built differently')
        signed = announce
    base = os.path.join(out, 'nxc', rid)
    shutil.copytree(release, base)
    write(os.path.join(base, make_release.FILES), files)
    have = set()
    for h, crc, size, kind, path in object_rows(files):
        data = make_release.release_file(release, path) if kind == 'c' else read(os.path.join(release, path))
        write(os.path.join(out, 'nxc', 'o', h[:16]), data)
        have.add(h[:16])
    os.makedirs(os.path.join(base, 'o'))
    rows, total = [], 0
    for root, _, names in sorted(os.walk(release)):
        for name in sorted(names):
            path = os.path.join(root, name)
            data = read(path)
            digest = hashlib.sha256(data).hexdigest()
            write(os.path.join(base, 'o', digest[:16]), data)
            rows.append('%s %d %s %s' % (digest, len(data), digest[:16], os.path.relpath(path, release).replace(os.sep, '/')))
            total += len(data)
    write(os.path.join(base, 'INDEX.TXT'), ('\r\n'.join(rows) + '\r\n').encode('utf-8'))
    write(os.path.join(out, 'nxc', 'latest'), ('%s\r\n%d files\r\n%d bytes\r\n' % (rid, len(rows), total)).encode('ascii'))
    if previous and pub is not None:
        old = carry_previous(previous, out, pub, have, say)
        if signed is None and old is not None:
            signed = old
            say('no announcement for this release: the site keeps offering the one it signed last')
    if signed is not None:
        write(os.path.join(out, 'nxc', 'u1'), signed)
    write(os.path.join(out, 'test', 'hello.txt'), b'nxc updates site: hello from GitHub Pages\r\n')
    write(os.path.join(out, '.nojekyll'), b'')
    with open(os.path.join(out, 'index.html'), 'w') as g:
        g.write('<!doctype html><meta charset="utf-8"><title>nxc updates</title>'
                '<body style="background:#000;color:#fff9e6;font-family:monospace;padding:2em">'
                '<h1 style="color:#c5f900">.nxc updates</h1><p>Release files for the ZX Spectrum Next. '
                'Current release: <a style="color:#c5f900" href="nxc/%s/">%s</a>. '
                'Patches and the installer: <a style="color:#c5f900" href="https://github.com/jattree/nxc">'
                'github.com/jattree/nxc</a>.</p>' % (rid, rid))
    say('site: release %s, %d files, %d bytes%s' % (rid, len(rows), total, ', signed' if signed else ''))
    return rid


def main(argv=None):
    ap = argparse.ArgumentParser(prog='pages_site.py', description='Lay out the updates site from a release folder.')
    ap.add_argument('release', metavar='RELEASE_DIR')
    ap.add_argument('out', metavar='OUT_DIR')
    ap.add_argument('--announce', metavar='FILE', help='the signed announcement of this release (nxc-update.txt)')
    ap.add_argument('--key', metavar='PUB_FILE', help='the public key that checks it')
    ap.add_argument('--previous', metavar='URL', help='the live site, to carry its last signed release over')
    a = ap.parse_args(argv)
    try:
        if os.path.exists(a.out):
            raise Refused('%s is there already' % a.out)
        announce = read(a.announce) if a.announce else None
        pub = nxc_sign.read_public(a.key) if a.key else None
        lay_out(a.release, a.out, announce, pub, a.previous)
    except (Refused, nxc_sign.Refused, OSError) as e:
        print('Refused: %s' % e, file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
