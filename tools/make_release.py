#!/usr/bin/env python3
"""Builds the release a player copies to a Next's SD card: a folder, and a zip of it, holding INSTALL.NEX, the two files
it installs, README-INSTALL.txt, and nxc/ with every published patch, each .nxc with its .nfo. Python 3 and its
standard library only.

    python3 tools/make_release.py OUT_DIR [--name nxc-install] [--no-zip]

It writes OUT_DIR/nxc-install/ and OUT_DIR/nxc-install.zip. The published patches are those patches/manifest.tsv lists,
each checked against the MD5 there. No game file is ever included: only the files named here go in, and the finished
folder is checked for anything else before the zip is made.
"""
import argparse, hashlib, os, shutil, sys, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
NAME = 'nxc-install'
INSTALL_NEX = os.path.join('firmware', 'INSTALL.NEX')
FIXED = (('dot', 'NEXCLASH'), ('nextzxos', 'NXCHAND.BAS'), ('nxc', 'README.txt'))   # from sdcard/, as the card has them
PATCH_TYPES = ('.nxc', '.nfo')

README = """\
NXC patches for the ZX Spectrum Next
====================================

What is here
  INSTALL.NEX      sets up your Next's SD card for .nxc patches
  dot, nextzxos    the two files INSTALL.NEX puts on the card
  nxc              every published patch, one folder for each game

No game files are included, ever. You need your own copy of each game.

1. Copy this whole folder, {name}, to the top of your Next's SD card.

2. On the Next, open the Browser, go into {name} and choose INSTALL.NEX.
   It checks the card first, and if anything is wrong it changes nothing
   and says what to do. Then it copies the loader (dot/NEXCLASH) and its
   hand-off (nextzxos/NXCHAND.BAS), keeps a copy of nextzxos/browser.cfg
   as browser.cfg.bak-pre-nxc, adds one line to browser.cfg, and makes the
   nxc and tmp folders. It shows each step on the screen.

3. It then offers to copy the patch folders to the card's nxc folder.
   Press Y. A patch already there and the same is skipped, and nothing
   else in those folders is touched. Press any key at the end: the Next
   restarts.

4. Put your own copy of each game beside its .nxc, in the card's nxc
   folder. The .nfo beside each patch names the game file it needs and
   its MD5. Any name will do.

5. Choose a .nxc in the Browser to play.

After a NextZXOS update
  An update can replace browser.cfg, and .nxc files then stop opening.
  Open INSTALL.NEX again: it puts the line back. Running it again never
  changes what is already right.

Needs NextZXOS 2.09 or later. The other ways to set up a card, and
everything else: https://github.com/jattree/nxc
"""


class Refused(Exception):
    pass


def md5(path):
    with open(path, 'rb') as g:
        return hashlib.md5(g.read()).hexdigest()


def published(patches):
    """(folder, file name) of each published patch, from manifest.tsv, each checked against its MD5 there."""
    manifest = os.path.join(patches, 'manifest.tsv')
    with open(manifest, encoding='utf-8') as g:
        rows = [line.rstrip('\r\n').split('\t') for line in g.read().splitlines()[1:] if line.strip()]
    out = []
    for row in rows:
        rel, want = row[0], row[3]
        folder, name = rel.split('/')
        if not name.endswith('.nxc') or os.path.basename(folder) != folder:
            raise Refused('manifest.tsv lists %r, which is not FOLDER/NAME.nxc' % rel)
        path = os.path.join(patches, folder, name)
        if not os.path.isfile(path):
            raise Refused('%s is listed in manifest.tsv but missing' % path)
        if md5(path) != want:
            raise Refused('%s does not have the MD5 manifest.tsv gives' % path)
        if not os.path.isfile(path[:-4] + '.nfo'):
            raise Refused('%s has no .nfo beside it' % path)
        out.append((folder, name))
    return out


def expected(patch_list):
    """Every file the release holds, by its path in it."""
    files = {'INSTALL.NEX', 'README-INSTALL.txt'} | {'%s/%s' % f for f in FIXED}
    for folder, name in patch_list:
        for ext in PATCH_TYPES:
            files.add('nxc/%s/%s' % (folder, name[:-4] + ext))
    return files


def build(out_dir, name=NAME, root=ROOT, patches=None, make_zip=True, say=print):
    """Builds out_dir/name/ (and out_dir/name.zip). Returns the folder's path."""
    patches = patches or os.path.join(root, 'patches')
    nex = os.path.join(root, INSTALL_NEX)
    if not os.path.isfile(nex):
        raise Refused('%s is missing: assemble it (firmware/README.md, "INSTALL.NEX")' % nex)
    patch_list = published(patches)
    release = os.path.join(out_dir, name)
    if os.path.exists(release):
        if not os.path.isfile(os.path.join(release, 'INSTALL.NEX')):
            raise Refused('%s is there and is not a release: give another folder' % release)
        shutil.rmtree(release)
    os.makedirs(release)
    shutil.copyfile(nex, os.path.join(release, 'INSTALL.NEX'))
    for folder, fname in FIXED:
        os.makedirs(os.path.join(release, folder), exist_ok=True)
        shutil.copyfile(os.path.join(root, 'sdcard', folder, fname), os.path.join(release, folder, fname))
    with open(os.path.join(release, 'README-INSTALL.txt'), 'w', newline='\r\n', encoding='ascii') as g:
        g.write(README.format(name=name))
    for folder, fname in patch_list:
        os.makedirs(os.path.join(release, 'nxc', folder), exist_ok=True)
        for ext in PATCH_TYPES:
            f = fname[:-4] + ext
            shutil.copyfile(os.path.join(patches, folder, f), os.path.join(release, 'nxc', folder, f))
    found = set()
    for top, _, files in os.walk(release):
        for f in files:
            found.add(os.path.relpath(os.path.join(top, f), release).replace(os.sep, '/'))
    if found != expected(patch_list):
        raise Refused('the release holds something it should not: %s' % sorted(found ^ expected(patch_list)))
    if make_zip:
        archive = os.path.join(out_dir, name + '.zip')
        with zipfile.ZipFile(archive + '.part', 'w', zipfile.ZIP_DEFLATED) as z:
            for rel in sorted(found):
                z.write(os.path.join(release, rel), name + '/' + rel)
        os.replace(archive + '.part', archive)
        say('wrote %s' % archive)
    say('wrote %s: INSTALL.NEX and %d patches for %d games' % (release, len(patch_list),
                                                               len({f for f, _ in patch_list})))
    return release


def main(argv=None):
    ap = argparse.ArgumentParser(prog='make_release.py', description='Build the folder and zip a player copies to '
                                 'a Next\'s SD card.')
    ap.add_argument('out', metavar='OUT_DIR', help='where to write the folder and the zip')
    ap.add_argument('--name', default=NAME, help='the folder\'s name (default %(default)s)')
    ap.add_argument('--no-zip', action='store_true', help='write the folder only')
    a = ap.parse_args(argv)
    try:
        os.makedirs(a.out, exist_ok=True)
        build(a.out, a.name, make_zip=not a.no_zip)
    except (Refused, OSError) as e:
        print('Refused: %s' % e, file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
