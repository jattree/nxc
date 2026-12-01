"""Lay out the updates site (updates.fogjaw.com, GitHub Pages) from a release folder:
    python tools/pages_site.py RELEASE_DIR OUT_DIR
Plain files a Spectrum Next can fetch over plain HTTP, every text file CRLF:
    nxc/latest              the current release id, its file count and total bytes
    nxc/<id>/INDEX.TXT      every file of the release: sha256, size, short name, path
    nxc/<id>/o/<short>      every file again under a short name (no spaces or brackets in a URL)
    nxc/<id>/<path>         the release folder as it is, for a PC
    test/hello.txt          a fixed small file for checking a Next can reach the site
    index.html              a short page for people
The signed announcement comes later; until then a Next must treat these files as unauthenticated."""
import hashlib, os, shutil, sys

def main(argv):
    rel, out = argv
    first = open(os.path.join(rel, 'RELEASE.TXT'), 'rb').readline().decode('ascii').split()
    rid = '%s-%s' % (first[2], first[3])                 # "NXC release 2026-11-30 91dcf66" -> 2026-11-30-91dcf66
    base = os.path.join(out, 'nxc', rid)
    shutil.copytree(rel, base)
    os.makedirs(os.path.join(base, 'o'))
    rows, total = [], 0
    for root, _, files in sorted(os.walk(rel)):
        for name in sorted(files):
            path = os.path.join(root, name)
            data = open(path, 'rb').read()
            digest = hashlib.sha256(data).hexdigest()
            short = digest[:16]
            open(os.path.join(base, 'o', short), 'wb').write(data)
            rows.append('%s %d %s %s' % (digest, len(data), short, os.path.relpath(path, rel).replace(os.sep, '/')))
            total += len(data)
    open(os.path.join(base, 'INDEX.TXT'), 'wb').write(('\r\n'.join(rows) + '\r\n').encode('utf-8'))
    open(os.path.join(out, 'nxc', 'latest'), 'wb').write(('%s\r\n%d files\r\n%d bytes\r\n' % (rid, len(rows), total)).encode('ascii'))
    os.makedirs(os.path.join(out, 'test'))
    open(os.path.join(out, 'test', 'hello.txt'), 'wb').write(b'nxc updates site: hello from GitHub Pages\r\n')
    open(os.path.join(out, '.nojekyll'), 'wb').write(b'')
    open(os.path.join(out, 'index.html'), 'w').write(
        '<!doctype html><meta charset="utf-8"><title>nxc updates</title>'
        '<body style="background:#000;color:#fff9e6;font-family:monospace;padding:2em">'
        '<h1 style="color:#c5f900">.nxc updates</h1><p>Release files for the ZX Spectrum Next. '
        'Current release: <a style="color:#c5f900" href="nxc/%s/">%s</a>. '
        'Patches and the installer: <a style="color:#c5f900" href="https://github.com/jattree/nxc">github.com/jattree/nxc</a>.</p>' % (rid, rid))
    print('site: release %s, %d files, %d bytes' % (rid, len(rows), total))

if __name__ == '__main__':
    main(sys.argv[1:])
