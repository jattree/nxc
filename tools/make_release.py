#!/usr/bin/env python3
"""Builds the release a player copies to a Next's SD card: a folder, and a zip of it, holding INSTALL.NEX,
README-INSTALL.txt, nxc/ with every published patch, each .nxc with its .nfo (and its .nxb, the picture pack, when its
INF1 names one), and two lists. What does not change from
one release to the next is inside INSTALL.NEX itself, after its banks (firmware/install.asm, "the tail"): the loader
and its hand-off that it installs, the nxc folder's README, and the Fogjaw ident it plays. Python 3 and its standard
library only.

    python3 tools/make_release.py OUT_DIR [--name nxc-install] [--no-zip] [--date YYYY-MM-DD] [--no-history] [--no-show]
                                          [--sign KEY_FILE]

It writes OUT_DIR/nxc-install/ and OUT_DIR/nxc-install.zip. The published patches are those patches/manifest.tsv lists,
each checked against the MD5 there. A patch whose INF1 names a picture pack (nxb=GAME_ID FITS CHOICE BANK:OFFSET,
spec/NXB-FORMAT.md) ships its .nxb beside it: the manifest's fifth column, "pack md5", gives the pack's MD5, and the
pack must be there, have that MD5, pass the menu's check against the patch's nxb line (tools/nxc.py nxb-check) and the
whole check spec/NXB-FORMAT.md gives tools (check_pack), or the release is refused. No game file is ever included:
only the files named here go in, and the finished folder is checked for anything else before the zip is made.

The lists, which INSTALL.NEX and setup_card.py read (CRLF lines, ASCII):

- RELEASE.TXT: "NXC release DATE HASH", then a line for each file the release puts on a card, those INSTALL.NEX
  carries first, "CRC SIZE PATH": the
  file's CRC-32 in eight lower-case hex digits, its length in decimal, and its path from the card's top, such as
  nxc/Cobra (1986)(Ocean)/Cobra (1986)(Ocean).nxc. DATE is the day of the repository's last commit in UTC (or
  --date) and HASH the first seven hex digits of the SHA-1 of the file lines, so the same files give the same id.
The launcher's gameplay clips go in every release, in nxc/_games/ beside GAMES.TXT: SHOW.IDX and a file for each clip
in SHOW/<letter>/, packed by tools/show_pack.py from the clip files in show/ for the games this release lists
(spec/SHOW-FORMAT.md). They hold rendered pixels only. --no-show leaves them out.

- KNOWN.TXT: "NXC known", then a line, in the same form, for each file an earlier release published that this one
  does not have in that form: every .nxc that patches/manifest.tsv listed at any commit, its .nfo, its .nxb if the
  manifest gave a pack MD5 for it there, and the nxc folder's README.txt, from the repository's history. A card set up before INSTALL.NEX kept a record has its own
  files recognised by these.

For updates over Wi-Fi (spec/UPDATE-PROTOCOL.md) a release also has a file list, FILES.TXT, which the updates site
holds and the release folder does not: every file above, each with its BLAKE2s-256 (files_list). --sign KEY_FILE
signs it (tools/nxc_sign.py): OUT_DIR/nxc-update.txt is the announcement the site serves as nxc/u1.
"""
import argparse, hashlib, json, os, re, shutil, struct, subprocess, sys, time, zipfile, zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
NAME = 'nxc-install'
INSTALL_NEX = os.path.join('firmware', 'INSTALL.NEX')
SHOW_INDEX_MAX = 65536                      # firmware/launch_show.asm seeks in it with 16 bits
FIXED = (('dot', 'NXCLOAD'), ('nextzxos', 'NXCHAND.BAS'), ('dot', 'NXC'), ('nxc', 'README.txt'))  # sdcard/'s, in INSTALL.NEX
SOURCE = {('dot', 'NXCLOAD'): ('dot', 'NEXCLASH')}  # the loader is installed as .nxcload; its file here keeps its name
CARRIED_BEFORE = {'dot/NEXCLASH'}           # what an older INSTALL.NEX carried under another name: still read from it
PATCH_TYPES = ('.nxc', '.nfo')
PACK_TYPE = '.nxb'                  # the picture pack, beside a patch whose INF1 names one (spec/NXB-FORMAT.md)
LIST = 'RELEASE.TXT'
KNOWN = 'KNOWN.TXT'
IDENT = (('fogjaw', 'IDENT.GIN'), ('fogjaw', 'IDENT.GMS'))          # firmware/fogjaw/'s, in INSTALL.NEX
TAIL_MAGIC = b'NXC tail\0'
GAMES = ('_games', 'GAMES.TXT')     # in nxc/: the games index the launcher reads, a folder of its own (games_index)
FILES = 'FILES.TXT'                 # the signed file list: on the updates site, not in the release folder
RELEASE_ONLY = ('INSTALL.NEX', 'README-INSTALL.txt', LIST, KNOWN)   # in the release folder, not put on a card
ANNOUNCE = 'nxc-update.txt'         # beside the zip: the signed announcement (--sign)
PATH_MAX = 240
NEXT_NAME_MAX = 193                 # the longest whole name, drive and folders included, NextZXOS v2.09 takes in one
                                    # call (firmware/README.md, "What NextZXOS v2.09 was seen to do")

README = """\
NXC patches for the ZX Spectrum Next
====================================

What is here
  INSTALL.NEX      sets up your Next's SD card for .nxc patches, keeps it
                   up to date, and takes nxc off it again. It carries the
                   loader and its hand-off that it puts on the card
  nxc              every published patch, one folder for each game: its
                   .nxc, its .nfo, and its .nxb picture pack if it has one
  RELEASE.TXT     this release: its id, then every file, its size and CRC
  KNOWN.TXT        the files earlier releases published, so that INSTALL.NEX
                   can tell its own files from yours on any card

No game files are included, ever. You need your own copy of each game.

1. Copy this whole folder, {name}, to the top of your Next's SD card.

2. On the Next, open the Browser, go into {name} and choose INSTALL.NEX.
   After the ident (any key skips it) it shows what is on the card and
   what this folder offers, and the options below (I shows who made what).
   Press 5 (or C on the pad) to choose the game-library drive.
   The default is C:/nxc.
   To put the library on your second card, choose its drive and run INSTALL.
   The OS files stay on C:. Keep the selected card inserted when playing,
   updating or removing NXC. INSTALL pairs the card using NXCLIB.ID.
   If upgrading a drive-letter-only install, run INSTALL once to pair it.

   INSTALL  copies the loader (dot/NXCLOAD), its hand-off
            (nextzxos/NXCHAND.BAS) and the launcher (dot/NXC), keeps a
            copy of nextzxos/browser.cfg as browser.cfg.bak-pre-nxc, adds
            one line to browser.cfg, puts NXC Games in the main menu after
            Browser (nextzxos/enMenus.cfg, kept first as
            enMenus.cfg.bak-pre-nxc), and makes the nxc and tmp folders.
            Choose Y at the initial patch prompt to include the patch
            folders. INSTALL checks the files and space before copying.
            A main menu that has ten items already is
            left alone: the Browser still opens every .nxc.
   UPDATE   brings a card set up from an older release up to this one:
            the loader, its hand-off and the launcher replaced by this
            release's, new patches added, changed ones replaced, and the
            ones this release no longer has removed. It says "Loader:
            updated" and "Launcher: updated" (or "up to date"), then how
            many games are new, updated and removed.
   REMOVE   takes nxc off the card: the loader, the hand-off, the
            launcher, the browser.cfg line, the main menu's item
            (enMenus.cfg as it was before INSTALL) and the launcher's
            favourites and recently played. It asks first whether to
            delete the patch files too (N keeps them).
   QUIT     restarts the Next.

   Each checks the card first, and if anything is wrong it changes
   nothing and says what to do. Your own files are never changed or
   deleted: only the files nxc put there, which it lists in
   nxc/INSTALLED.TXT on the card, and a folder only once it is empty.
   Press any key at the end: the Next restarts.

3. Put your own copy of each game beside its .nxc, in the nxc folder
   at the top of the SD card, which INSTALL made. On the Next that is
   the selected drive's /nxc folder. On a PC it is on that card's drive,
   not the PC's C: drive. It is not the nxc folder inside nxc-install:
   INSTALL copies only its own files, so a game left in nxc-install
   stays there and NXC Games does not see it. The .nfo beside each
   patch names the game file it needs and its MD5. Any name will do.

4. Choose NXC Games in the main menu: it lists the games whose files
   are on the card, each with its loading screen. 0 steps through the
   views: all of them (with what a missing one needs), favourites,
   played lately, then the ready ones again. F makes a game a
   favourite, I shows its patch's details, C who made what, and U asks
   the updates site (over the Next's Wi-Fi) whether there is a newer
   release. Choosing a .nxc in the Browser works too.

A new release
  Copy its folder to the card, open its INSTALL.NEX and choose UPDATE.

After a NextZXOS update
  An update can replace browser.cfg, and .nxc files then stop opening.
  Open INSTALL.NEX again: it puts the line back, as INSTALL or UPDATE.
  Running it again never changes what is already right.

This INSTALL.NEX: installer {installer}
  Its menu shows it under THIS FOLDER, and the end of each job under
  "Done". When you report anything, quote it with the release (its id
  is on the menu too, and in RELEASE.TXT's first line). This installer
  counts the time left in the work still to do (it said "a few seconds
  left" through the clips), and copies the clips with fewer searches
  of the card's folders.

Needs NextZXOS 2.09 or later. The other ways to set up a card, and
everything else: https://github.com/jattree/nxc
"""


class Refused(Exception):
    pass


def installer_version(root=ROOT):
    """INSTALL.NEX's own version, INSTALL_DATE in firmware/install.asm (year.month.day, as the loader's)."""
    with open(os.path.join(root, 'firmware', 'install.asm'), encoding='ascii') as g:
        m = re.search(r'^\s*define\s+INSTALL_DATE\s+"(\d\d\.\d\d\.\d\d)"', g.read(), re.M)
    if not m:
        raise Refused('firmware/install.asm defines no INSTALL_DATE')
    return m.group(1)


def md5(path):
    with open(path, 'rb') as g:
        return hashlib.md5(g.read()).hexdigest()


def published(patches, packs=None):
    """(folder, file name) of each published patch, from manifest.tsv, each checked against its MD5 there, and its
    picture pack, if its INF1 names one, against its pack MD5 there and the patch's nxb line (check_pack). packs, a set
    if given, gets the (folder, file name) of each patch that ships a pack."""
    manifest = os.path.join(patches, 'manifest.tsv')
    with open(manifest, encoding='utf-8') as g:
        rows = manifest_rows(g.read())
    out = []
    for row in rows:
        rel, want = row[0], row[3]
        folder, name = rel.split('/')
        if not name.endswith('.nxc') or os.path.basename(folder) != folder:
            raise Refused('manifest.tsv lists %r, which is not FOLDER/NAME.nxc' % rel)
        if not rel.isascii():
            raise Refused('manifest.tsv lists %r, which is not plain ASCII' % rel)
        path = os.path.join(patches, folder, name)
        if not os.path.isfile(path):
            raise Refused('%s is listed in manifest.tsv but missing' % path)
        if md5(path) != want:
            raise Refused('%s does not have the MD5 manifest.tsv gives' % path)
        if not os.path.isfile(path[:-4] + '.nfo'):
            raise Refused('%s has no .nfo beside it' % path)
        if check_pack(path, pack_md5(row)) and packs is not None:
            packs.add((folder, name))
        out.append((folder, name))
    return out


def manifest_rows(text):
    return [line.rstrip('\r\n').split('\t') for line in text.splitlines()[1:] if line.strip()]


def pack_md5(row):
    """A manifest row's fifth column, the MD5 of the patch's picture pack: '' for a patch without one."""
    return row[4].strip() if len(row) > 4 else ''


def patch_types(folder, name, packs=()):
    """The extensions of a published patch's files in a release: the .nxc and .nfo, and the .nxb if it ships one."""
    return PATCH_TYPES + ((PACK_TYPE,) if (folder, name) in packs else ())


# ---- the picture pack beside a patch (spec/NXB-FORMAT.md)

def check_pack(path, want):
    """Refuses a published patch (path, its .nxc) whose picture pack is not right: with an nxb line in its INF1, its .nxb
    must be beside it, have the MD5 want (the manifest's), pass the menu's check against the line (tools/nxc.py
    nxb-check: the first 512 bytes and the length) and the whole check below, and have the SHA-256 and size the .nxcr
    beside it gives for it, if that names it. Without one, the manifest must give no pack MD5 and no .nxb may be
    beside it. True if the patch ships a pack."""
    sys.path.insert(0, HERE)
    import nxc
    with open(path, 'rb') as g:
        f = g.read()
    try:
        line = nxc.pack_of(f)
    except Exception:                               # (not a patch nxc.py reads: it names no pack)
        line = None
    pack = path[:-4] + PACK_TYPE
    if line is None:
        if want:
            raise Refused('manifest.tsv gives a pack MD5 for %s, whose INF1 names no picture pack (no nxb line)' % path)
        if os.path.exists(pack):
            raise Refused('%s is beside %s, whose INF1 names no picture pack (no nxb line): take it away, or give the '
                          'patch its nxb line' % (pack, path))
        return False
    if not os.path.isfile(pack):
        raise Refused('%s names a picture pack (nxb=%s %s) but has no %s beside it' % (path, line['game_id'],
                                                                                      line['fits'], PACK_TYPE))
    if not want:
        raise Refused('%s names a picture pack, and manifest.tsv gives no pack MD5 for it (its fifth column)' % path)
    with open(pack, 'rb') as g:
        data = g.read()
    if hashlib.md5(data).hexdigest() != want:
        raise Refused('%s does not have the pack MD5 manifest.tsv gives' % pack)
    why = nxc.nxb_check(data, line)
    if why:
        raise Refused('%s fails the menu\'s check against its patch\'s nxb line (nxb=%s %s): %s, "%s"'
                      % (pack, line['game_id'], line['fits'], why, nxc.PACK_HELP[why]))
    why = pack_whole(data)
    if why:
        raise Refused('%s is damaged: %s' % (pack, why))
    recipe = path[:-4] + '.nxcr'
    if os.path.isfile(recipe):
        try:
            with open(recipe, 'rb') as g:
                listed = json.loads(g.read()).get('packs') or []
        except ValueError:
            listed = []
        for entry in listed:
            if isinstance(entry, dict) and entry.get('file') == os.path.basename(pack):
                if entry.get('size') != len(data) or entry.get('sha256') != hashlib.sha256(data).hexdigest():
                    raise Refused('%s is not the pack %s records (its size and SHA-256)' % (pack, recipe))
    return True


NXB_TEXTS = (('target_system', 24, 64), ('game_id', 88, 128), ('fits', 216, 64), ('codec', 280, 64))


def pack_whole(data):
    """Why a .nxb fails what spec/NXB-FORMAT.md has tools on a computer check beyond the menu's check (nxc.nxb_check):
    the entry table against table_crc, its keys ascending and its entries in place, every entry's CRC-32, the text
    fields, the revision, and every byte that is not a field, a table entry or an entry's data zero. None if it
    passes."""
    if len(data) < 512:
        return 'shorter than its header'
    count, esize, table_crc, revision = struct.unpack_from('<HHIH', data, 12)
    end = 512 + 16 * count
    if count < 1 or esize != 16 or len(data) < end:
        return 'no entry table'
    if zlib.crc32(data[512:end]) != table_crc:
        return 'its entry table does not have its table_crc'
    if revision < 1:
        return 'its revision is 0'
    for name, at, size in NXB_TEXTS:
        raw = data[at:at + size]
        text = raw.split(b'\0', 1)[0]
        if not text or len(text) == size or any(raw[len(text):]) or not all(0x21 <= c <= 0x7E for c in text):
            return 'its %s is not printable ASCII ended by zeros' % name
    used = [(0, 22 if data[5] == 0 else 24)] + [(at, at + size) for _, at, size in NXB_TEXTS] + \
        [(508 if data[5] == 0 else 344, end)]     # (a later minor version may use the header's zero bytes)
    last = None
    for i in range(count):
        key, at, length, crc = struct.unpack_from('<IIII', data, 512 + 16 * i)
        if last is not None and key <= last:
            return 'its keys are not ascending (entry %d)' % i
        if at < used[-1][1] or length < 1 or at + length > len(data):
            return 'entry %d (key %08x) is out of place' % (i, key)
        if zlib.crc32(data[at:at + length]) != crc:
            return 'entry %d (key %08x) does not have its CRC-32' % (i, key)
        used.append((at, at + length))
        last = key
    at = 0
    for start, stop in used:
        if any(data[at:start]):
            return 'a byte that should be zero, at %d to %d, is not' % (at, start)
        at = max(at, stop)
    if any(data[at:]):
        return 'a byte after the last entry is not zero'
    return None


def card_name(name, rel):
    """A release file's whole name on a card, the release folder at its top, as README-INSTALL.txt says to put it."""
    return 'c:/%s/%s' % (name, rel)


def check_names(name, files):
    """Refuses a release holding a file whose whole name on the card is over NEXT_NAME_MAX. INSTALL.NEX reads and
    writes a longer one (it makes the file's folder the current one and passes only the last part), but other programs
    on the Next need not: on one player's card the only two files over the limit, Dizzy 6's at 201, were there under
    shortened names, and INSTALL and UPDATE stopped at them (issue 65)."""
    long = sorted(((len(card_name(name, rel)), rel) for rel in files if len(card_name(name, rel)) > NEXT_NAME_MAX),
                  reverse=True)
    if long:
        raise Refused('%d of the release\'s files would have a name over %d characters on the card, the longest %d: '
                      '%s. NextZXOS takes no longer name in one call: give the patch a shorter file name'
                      % (len(long), NEXT_NAME_MAX, long[0][0], card_name(name, long[0][1])))


def expected(patch_list, show=(), packs=()):
    """Every file the release holds, by its path in it. show: the clips' paths from nxc/_games/; packs: the patches
    that ship a picture pack (published)."""
    files = {'INSTALL.NEX', 'README-INSTALL.txt', LIST, KNOWN, 'nxc/%s/%s' % GAMES}
    files |= {'nxc/%s/%s' % (GAMES[0], n) for n in show}
    for folder, name in patch_list:
        for ext in patch_types(folder, name, packs):
            files.add('nxc/%s/%s' % (folder, name[:-4] + ext))
    return files


# ---- the games index

def games_index(release_nxc, patch_list):
    """nxc/_games/GAMES.TXT, for the launcher (c:/dot/NXC), so that it need not open every patch to list them.
    ASCII, CRLF lines: "NXC games 1" (the format's version), then one line for each patch, by title without regard to case, its fields
    separated by tabs: title, folder, patch file, publisher, version, screen (build_screen: nex, an offset, or empty),
    badges (E colour sets or colour toggles, B a set that needs more memory, L languages), trainers (how many), and
    the files it accepts: each target separated by |, each file of a target "name*length", files of a set by ;."""
    sys.path.insert(0, HERE)
    import nxc
    rows = []
    for folder, name in patch_list:
        with open(os.path.join(release_nxc, folder, name), 'rb') as handle:
            f = handle.read()
        try:
            info, found = nxc.text_fields(f, b'INF1'), nxc.targets(f)
        except Exception:                           # (not a patch nxc.py reads: listed by its folder's name alone)
            info, found, f = {}, [], None
        title = next((t['title'].decode('ascii', 'replace') for t in found if t.get('title')), folder.split(' (')[0])
        badges = ''
        if f and (nxc.colour_sets(f) or [t for t in nxc.toggles_of(f) if not t[1]]):
            badges += 'E'
        if f and nxc.big_sets(f):
            badges += 'B'
        if f and nxc.languages(f):
            badges += 'L'
        accepts = '|'.join(';'.join('%s*%d' % (n, size) for n, _, size in t['files']) for t in found)
        fields = (title, folder, name, info.get('publisher', ''), info.get('version', ''), info.get('build_screen', ''),
                  badges, str(len(nxc.trainers(f)) if f else 0), accepts)
        for field in fields:
            if '\t' in field or not field.isascii():
                raise Refused('%s/%s: %r cannot go in the games index' % (folder, name, field))
        rows.append(fields)
    rows.sort(key=lambda r: (r[0].lower(), r[1].lower()))
    return b'NXC games 1\r\n' + b''.join(('\t'.join(r) + '\r\n').encode('ascii') for r in rows)


def check_fits(index, patch_list, release=None):
    """Refuses a release whose games the launcher would not all list: GAMES.TXT (index) as it reads it
    (tools/nxc_launcher.py, read_games) must give every patch, with every file it accepts; and, given the release's
    folder, its clips' index must be one the launcher reads (below 64K). Until 2026-12-28 a list too long for the
    launcher lost its last games with nothing said, here or on the Next."""
    sys.path.insert(0, HERE)
    import nxc_launcher
    games = nxc_launcher.read_games(index)
    listed = {(g['folder'], g['name']) for g in games}
    lost = [name for folder, name in patch_list if (folder, name) not in listed]
    if lost:
        raise Refused('the launcher would not list %d of the %d patches (it holds %d, in %dK; tools/nxc_launcher.py): %s'
                      % (len(lost), len(patch_list), nxc_launcher.GAMES_MAX, 8 * nxc_launcher.TEXT_PAGES,
                         ', '.join(lost[:5])))
    whole = {tuple(line.split('\t')[1:3]): line.split('\t')[8] for line in index.decode('ascii').split('\r\n')[1:-1]}
    cut = [g['name'] for g in games if len(g['targets']) != len([t for t in whole[g['folder'], g['name']].split('|') if t])]
    if cut:
        raise Refused('more game files than the launcher reads for one patch (LINE_SIZE, TARGETS_MAX and ITEMS_MAX, '
                      'tools/nxc_launcher.py): ' + ', '.join(cut[:5]))
    show = os.path.join(release, 'nxc', GAMES[0], 'SHOW.IDX') if release else ''
    if show and os.path.isfile(show) and os.path.getsize(show) >= SHOW_INDEX_MAX:
        raise Refused('SHOW.IDX is %d bytes: the launcher reads one below %d (firmware/launch_show.asm, show_index)'
                      % (os.path.getsize(show), SHOW_INDEX_MAX))


# ---- what INSTALL.NEX carries

def check_update(files):
    """The release's file list is one the launcher's update can read (tools/nxc_update_ref.py's limits, which are its
    own), else Refused."""
    sys.path.insert(0, HERE)
    import nxc_update_ref as ref
    try:
        if len(files) > ref.FILES_MAX:
            raise ref.Failed('its file list is %d bytes, more than %d' % (len(files), ref.FILES_MAX))
        ref.parse_files(files, files.split(b'\r\n', 1)[0].decode('ascii')[len('NXC files 1 '):])
    except ref.Failed as e:
        raise Refused('the launcher could not update to this release: %s' % e) from None


INSTALL_FILES, INSTALL_FOLDERS = 32 * 256, 16 * 256     # INSTALL.NEX's tables (TAB_PAGES and F_PAGES, firmware/install.asm)
INSTALL_SPARE = 1024                                    # of each, left for the player's own


def check_install(files):
    """The release is one INSTALL.NEX can install and update to, with room for the player's own files and folders beside
    it, else Refused. (What its memory holds is less: some 1,000 games on a 1MB Next. It says so, and changes nothing.)"""
    paths = [line.split(b' ', 4)[4] for line in files.split(b'\r\n')[1:] if line and line.split(b' ', 4)[3] == b'c']
    folders = {p.rsplit(b'/', 1)[0] for p in paths if b'/' in p}
    for what, n, most in (('files', len(paths), INSTALL_FILES), ('folders', len(folders), INSTALL_FOLDERS)):
        if n > most - INSTALL_SPARE:
            raise Refused('INSTALL.NEX could not install this release: %d %s, and it holds %d with %d kept for the '
                          "player's own (firmware/install.asm)" % (n, what, most, INSTALL_SPARE))


def tail_files(nex):
    """{path: bytes} of the files INSTALL.NEX carries after its banks, by its tail's list (firmware/install.asm, "the
    tail"). Empty if it has none: an INSTALL.NEX from before releases carried them."""
    banks = sum(1 for b in nex[18:130] if b)
    if nex[:4] != b'Next':
        return {}
    tail = nex[512 + banks * 16384:]
    if not tail.startswith(TAIL_MAGIC):
        return {}
    out, i = {}, len(TAIL_MAGIC)
    while True:
        at, size = int.from_bytes(tail[i:i + 4], 'little'), int.from_bytes(tail[i + 4:i + 8], 'little')
        end = tail.index(b'\0', i + 8)
        name = tail[i + 8:end].decode('ascii')
        if not name:
            break
        if at + size > len(tail):
            raise Refused('INSTALL.NEX is cut short: %s is not all there' % name)
        out[name] = tail[at:at + size]
        i = end + 1
    return out


def release_file(release, path):
    """The bytes of a release file: the release folder's, or else, for a file INSTALL.NEX carries, its. None if it
    has neither (a folder from before INSTALL.NEX carried them has its own)."""
    host = os.path.join(release, *path.split('/'))
    if not os.path.isfile(host) and tuple(path.split('/')) in SOURCE:      # (sdcard/: the loader's own file name)
        host = os.path.join(release, *SOURCE[tuple(path.split('/'))])
    if os.path.isfile(host):
        with open(host, 'rb') as g:
            return g.read()
    nex = os.path.join(release, 'INSTALL.NEX')
    if (path in {'%s/%s' % f for f in FIXED} or path in CARRIED_BEFORE) and os.path.isfile(nex):
        with open(nex, 'rb') as g:
            return tail_files(g.read()).get(path)
    return None


def check_tail(nex_path, root=ROOT):
    """Refuses an INSTALL.NEX that does not carry the files it should, as they are in the repository now."""
    with open(nex_path, 'rb') as g:
        have = tail_files(g.read())
    for folder, fname in FIXED + IDENT:
        src = os.path.join(root, 'sdcard' if (folder, fname) in FIXED else 'firmware', *SOURCE.get((folder, fname), (folder, fname)))
        if not os.path.isfile(src):
            raise Refused('%s is missing' % src)
        with open(src, 'rb') as g:
            if have.get('%s/%s' % (folder, fname)) != g.read():
                raise Refused('%s does not carry %s/%s as %s has it: assemble it again (firmware/README.md, '
                              '"INSTALL.NEX")' % (nex_path, folder, fname, src))


# ---- the lists

def list_line(path, data):
    """A list's line for a file: its CRC-32, its length and its path from the card's top."""
    return b'%08x %d %s\r\n' % (zlib.crc32(data), len(data), path.encode('ascii'))


def card_files(release):
    """The paths, from the card's top, of the files a release folder puts on a card, in its list's order: the two
    files and the nxc folder's README, which INSTALL.NEX carries, then each folder's files in nxc/, folders and files in
    order without regard to case: a patch folder's own, and in _games the games index, the clip files in SHOW/<letter>/
    and SHOW.IDX after them."""
    out = ['%s/%s' % f for f in FIXED]
    top = os.path.join(release, 'nxc')
    folders = sorted((f for f in os.listdir(top) if os.path.isdir(os.path.join(top, f))), key=str.lower)
    for folder in folders:
        found = []
        for here, _, names in os.walk(os.path.join(top, folder)):
            rel = os.path.relpath(here, top).replace(os.sep, '/')
            found += ['%s/%s' % (rel, n) for n in names]
        out += ['nxc/' + p for p in sorted(found, key=lambda p: tuple(x.lower() for x in p.split('/')))]
    return out


def list_lines(release):
    lines = []
    for path in card_files(release):
        if not path.isascii():
            raise Refused('%s is not a plain ASCII name' % path)
        data = release_file(release, path)
        if data is None:
            raise Refused('%s has no %s, and its INSTALL.NEX does not carry it' % (release, path))
        lines.append(list_line(path, data))
    return lines


def repo_date(root=ROOT):
    """The day of the repository's last commit in UTC, or today's if it is not a repository. In UTC because the Next takes
    a release of an earlier date than its own for an old one, and a commit's own zone is its author's: a merge in
    California after one in Sydney would go back a day."""
    r = subprocess.run(['git', '-C', root, 'log', '-1', '--date=format-local:%Y-%m-%d', '--format=%cd'],
                       capture_output=True, text=True, env=dict(os.environ, TZ='UTC'))
    return r.stdout.strip() if r.returncode == 0 and r.stdout.strip() else time.strftime('%Y-%m-%d', time.gmtime())


def release_id(lines, date):
    return '%s %s' % (date, hashlib.sha1(b''.join(lines)).hexdigest()[:7])


def write_lists(release, date=None, history=(), root=ROOT):
    """Writes RELEASE.TXT and KNOWN.TXT into a release folder from the files it holds. history: (path, crc, size)
    of files earlier releases published. Returns the release's id."""
    lines = list_lines(release)
    rid = release_id(lines, date or repo_date(root))
    with open(os.path.join(release, LIST), 'wb') as g:
        g.write(b'NXC release %s\r\n' % rid.encode() + b''.join(lines))
    have = {parse_line(line) for line in lines}
    known = sorted({h for h in history if h not in have}, key=lambda h: (h[0].lower(), h[0], h[1], h[2]))
    with open(os.path.join(release, KNOWN), 'wb') as g:
        g.write(b'NXC known\r\n' + b''.join(b'%08x %d %s\r\n' % (c, n, p.encode('ascii')) for p, c, n in known))
    return rid


def parse_line(line):
    """(path, crc, size) of a list's line."""
    crc, size, path = line.rstrip(b'\r\n').split(b' ', 2)
    return path.decode('ascii'), int(crc, 16), int(size)


def read_list(path):
    """A list file: (its first line's words after NXC, as text, [(path, crc, size), ...]). Lines that are not of
    the form are left out."""
    with open(path, 'rb') as g:
        data = g.read()
    lines = data.splitlines()
    head = lines[0].decode('ascii', 'replace') if lines else ''
    out = []
    for line in lines[1:]:
        try:
            p = parse_line(line)
        except ValueError:
            continue
        if len(line.split(b' ', 2)[0]) == 8:
            out.append(p)
    return head, out


# ---- the file list for updates over Wi-Fi

def check_path(path, card):
    """Refuses a path the update client would refuse: plain printable ASCII, '/' between parts, no part empty, '.' or
    '..', no character FAT forbids, at most PATH_MAX; on the card, under nxc/ or one of the files INSTALL.NEX
    carries."""
    parts = path.split('/')
    bad = not path or len(path) > PATH_MAX or not all(32 <= ord(c) < 127 for c in path) or \
        any(c in path for c in '\\:*?"<>|') or any(p in ('', '.', '..') or p != p.strip() for p in parts)
    if not bad and card:
        bad = not (path.startswith('nxc/') or path in ['%s/%s' % f for f in FIXED])
    if bad:
        raise Refused('%r cannot go in the file list' % path)


def files_list(release):
    """FILES.TXT for a release folder (CRLF lines, ASCII): "NXC files 1 DATE SHORT", then a line for each file of
    RELEASE.TXT, in its order, "HASH CRC SIZE c PATH" (its BLAKE2s-256 in 64 hex digits, CRC-32 in 8, length in
    decimal, c for a file the card gets, its path from the card's top), then the same with r for each file the release
    folder holds that no card gets: INSTALL.NEX, README-INSTALL.txt, RELEASE.TXT and KNOWN.TXT. Each file's bytes are
    checked against RELEASE.TXT. No two different files may share the first 16 hex digits of their hash (the site's
    name for them) or the first 8 (the update client's, on the card)."""
    head, entries = read_list(os.path.join(release, LIST))
    if not re.fullmatch(r'NXC release \d{4}-\d\d-\d\d [0-9a-f]{7}', head):
        raise Refused('%s is not a release list' % os.path.join(release, LIST))
    out = [('NXC files 1 %s\r\n' % head[len('NXC release '):]).encode()]
    names = {}
    rows = [(p, 'c', release_file(release, p), c, n) for p, c, n in entries]
    for p in RELEASE_ONLY:
        host = os.path.join(release, p)
        if not os.path.isfile(host):
            raise Refused('%s is missing' % host)
        with open(host, 'rb') as g:
            data = g.read()
        rows.append((p, 'r', data, zlib.crc32(data), len(data)))
    seen = set()
    for path, kind, data, crc, size in rows:
        check_path(path, kind == 'c')
        if path.lower() in seen:
            raise Refused('%s is in the release twice' % path)
        seen.add(path.lower())
        if data is None or zlib.crc32(data) != crc or len(data) != size:
            raise Refused('%s is not the file RELEASE.TXT lists' % path)
        digest = hashlib.blake2s(data).hexdigest()
        for short in (digest[:16], digest[:8]):         # the site's name for it, and the Next's in c:/nxcupd
            if names.setdefault(short, digest) != digest:
                raise Refused('two files of the release share the name %s' % short)
        out.append(b'%s %08x %d %s %s\r\n' % (digest.encode(), crc, size, kind.encode(), path.encode('ascii')))
    return b''.join(out)


def history(root=ROOT):
    """(path, crc, size) of every file a release could have published, from the repository's history: each .nxc
    patches/manifest.tsv listed at any commit, with its .nfo and, if the row gave a pack MD5, its .nxb, and
    sdcard/nxc/README.txt. Empty outside a repository."""
    def git(*args, **kw):
        return subprocess.run(['git', '-C', root] + list(args), capture_output=True, **kw)
    r = git('rev-list', 'HEAD', '--', 'patches/manifest.tsv', 'sdcard/nxc/README.txt')
    if r.returncode:
        return set()
    want = set()                                    # (path on the card, blob)
    for commit in r.stdout.decode().split():
        tree = {}
        for entry in git('ls-tree', '-r', '-z', commit, 'patches', 'sdcard/nxc/README.txt').stdout.split(b'\0'):
            if b'\t' in entry:
                meta, path = entry.split(b'\t', 1)
                tree[path.decode('utf-8', 'replace')] = meta.split()[2].decode()
        if 'sdcard/nxc/README.txt' in tree:
            want.add(('nxc/README.txt', tree['sdcard/nxc/README.txt']))
        manifest = tree.get('patches/manifest.tsv')
        if not manifest:
            continue
        text = git('cat-file', 'blob', manifest).stdout.decode('utf-8', 'replace')
        for row in manifest_rows(text):
            rel = row[0]
            if not rel.endswith('.nxc') or rel.count('/') != 1 or not rel.isascii():
                continue
            for name in (rel, rel[:-4] + '.nfo') + ((rel[:-4] + PACK_TYPE,) if pack_md5(row) else ()):
                if 'patches/' + name in tree:
                    want.add(('nxc/' + name, tree['patches/' + name]))
    blobs = sorted({b for _, b in want})
    batch = git('cat-file', '--batch', input=b''.join(b.encode() + b'\n' for b in blobs)).stdout
    sums, at = {}, 0
    for blob in blobs:
        nl = batch.index(b'\n', at)
        size = int(batch[at:nl].split()[2])
        data = batch[nl + 1:nl + 1 + size]
        sums[blob] = (zlib.crc32(data), size)
        at = nl + 1 + size + 1
    return {(path, sums[blob][0], sums[blob][1]) for path, blob in want}


def build(out_dir, name=NAME, root=ROOT, patches=None, make_zip=True, say=print, date=None, with_history=True,
          show=True, show_dir=None):
    """Builds out_dir/name/ (and out_dir/name.zip), with the clips in show_dir (default root/show) unless show is
    false. Returns the folder's path."""
    patches = patches or os.path.join(root, 'patches')
    nex = os.path.join(root, INSTALL_NEX)
    if not os.path.isfile(nex):
        raise Refused('%s is missing: assemble it (firmware/README.md, "INSTALL.NEX")' % nex)
    check_tail(nex, root)
    packs = set()
    patch_list = published(patches, packs)
    check_names(name, expected(patch_list, packs=packs))
    release = os.path.join(out_dir, name)
    if os.path.exists(release):
        if not os.path.isfile(os.path.join(release, 'INSTALL.NEX')):
            raise Refused('%s is there and is not a release: give another folder' % release)
        shutil.rmtree(release)
    os.makedirs(release)
    shutil.copyfile(nex, os.path.join(release, 'INSTALL.NEX'))
    with open(os.path.join(release, 'README-INSTALL.txt'), 'w', newline='\r\n', encoding='ascii') as g:
        g.write(README.format(name=name, installer=installer_version(root)))
    for folder, fname in patch_list:
        os.makedirs(os.path.join(release, 'nxc', folder), exist_ok=True)
        for ext in patch_types(folder, fname, packs):
            f = fname[:-4] + ext
            shutil.copyfile(os.path.join(patches, folder, f), os.path.join(release, 'nxc', folder, f))
    os.makedirs(os.path.join(release, 'nxc', GAMES[0]))
    index = games_index(os.path.join(release, 'nxc'), patch_list)
    with open(os.path.join(release, 'nxc', *GAMES), 'wb') as g:
        g.write(index)
    clips = show_files(index, show_dir or os.path.join(root, 'show'), os.path.join(release, 'nxc', GAMES[0]),
                       say) if show else []
    check_fits(index, patch_list, release)
    rid = write_lists(release, date, history(root) if with_history else (), root)
    found = set()
    for top, _, files in os.walk(release):
        for f in files:
            found.add(os.path.relpath(os.path.join(top, f), release).replace(os.sep, '/'))
    if found != expected(patch_list, clips, packs):
        raise Refused('the release holds something it should not: %s' % sorted(found ^ expected(patch_list, clips,
                                                                                                packs)))
    check_names(name, found)
    check_update(files_list(release))
    check_install(files_list(release))
    if make_zip:
        archive = os.path.join(out_dir, name + '.zip')
        with zipfile.ZipFile(archive + '.part', 'w', zipfile.ZIP_DEFLATED) as z:
            for rel in sorted(found):
                z.write(os.path.join(release, rel), name + '/' + rel)
        os.replace(archive + '.part', archive)
        say('wrote %s' % archive)
    say('wrote %s: release %s, INSTALL.NEX and %d patches for %d games%s' % (
        release, rid, len(patch_list), len({f for f, _ in patch_list}),
        ', %d with a picture pack' % len(packs) if packs else ''))
    return release


def show_files(index, show_dir, games_dir, say=print):
    """The launcher's clips for this release's GAMES.TXT (index), written into games_dir: their paths from it, [] with
    none."""
    if not os.path.isdir(show_dir):
        return []
    sys.path.insert(0, HERE)
    import show_pack
    try:
        return show_pack.release_pack(index, show_dir, games_dir, say)
    except show_pack.Wrong as e:
        raise Refused('show: %s' % e) from None


def sign_release(release, out, key_file=None, key_env=None, seq=None, needs=None):
    """Writes the signed announcement of a release folder (tools/nxc_sign.py). Returns its bytes."""
    sys.path.insert(0, HERE)
    import nxc_sign
    try:
        seed = nxc_sign.read_key(key_file, key_env)
        rid = read_list(os.path.join(release, LIST))[0][len('NXC release '):]
        files = files_list(release)
        check_update(files)
        data = nxc_sign.announce(seed, seq or nxc_sign.seq_now(), rid, files, needs or nxc_sign.NEEDS)
    except nxc_sign.Refused as e:
        raise Refused(str(e)) from None
    with open(out, 'wb') as g:
        g.write(data)
    print('signed: %s' % out)
    return data


def main(argv=None):
    ap = argparse.ArgumentParser(prog='make_release.py', description='Build the folder and zip a player copies to '
                                 'a Next\'s SD card.')
    ap.add_argument('out', metavar='OUT_DIR', help='where to write the folder and the zip')
    ap.add_argument('--name', default=NAME, help='the folder\'s name (default %(default)s)')
    ap.add_argument('--no-zip', action='store_true', help='write the folder only')
    ap.add_argument('--date', help='the date in the release\'s id (default: the last commit\'s, in UTC)')
    ap.add_argument('--no-history', action='store_true', help='leave KNOWN.TXT empty (no earlier releases)')
    ap.add_argument('--no-show', action='store_true', help="leave the launcher's gameplay clips out")
    ap.add_argument('--sign', metavar='KEY_FILE', help='sign it for updates over Wi-Fi: write OUT_DIR/%s' % ANNOUNCE)
    a = ap.parse_args(argv)
    try:
        os.makedirs(a.out, exist_ok=True)
        release = build(a.out, a.name, make_zip=not a.no_zip, date=a.date, with_history=not a.no_history,
                        show=not a.no_show)
        if a.sign:
            sign_release(release, os.path.join(a.out, ANNOUNCE), a.sign)
    except (Refused, OSError) as e:
        print('Refused: %s' % e, file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
