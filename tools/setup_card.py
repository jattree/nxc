#!/usr/bin/env python3
"""Sets up a NextZXOS SD card for .nxc patches, keeps it up to date, or takes nxc off it again, from a computer: the
same three jobs, with the same results byte for byte, as INSTALL.NEX does on the Next itself. Python 3 and its
standard library only; Windows, macOS or Linux.

    python3 tools/setup_card.py SDCARD_ROOT [--release DIR] [--patches] [--dry-run]
    python3 tools/setup_card.py SDCARD_ROOT --update [--release DIR] [--dry-run]
    python3 tools/setup_card.py SDCARD_ROOT --remove [--delete-patches] [--release DIR] [--dry-run]

SDCARD_ROOT is the card's top folder, as your computer mounts it: E:\\ on Windows, /Volumes/NEXT on a Mac,
/media/you/NEXT on Linux. The files come from a release folder (tools/make_release.py) given with --release, the
loader, its hand-off and the nxc folder's README from inside its INSTALL.NEX (or from the folder itself, if it is an
older release that holds them); without it, the first form takes them from this repository's sdcard/ folder and
--update and --remove from a release built from this repository. Setting up (the first form):

1. checks it is a NextZXOS card: NEXTZXOS/BROWSER.CFG and MACHINES/NEXT/ENNEXTZX.ROM are there;
2. copies the loader, DOT/NXCLOAD (its name until 26.12.03, DOT/NEXCLASH, deleted), and its hand-off, NEXTZXOS/NXCHAND.BAS, overwriting those two files and nothing
   else, and NXC/README.txt if the card has none;
3. keeps a copy of BROWSER.CFG as BROWSER.CFG.bak-pre-nxc, the first time only;
4. adds the NXC line to BROWSER.CFG just before the first Z80,SNA line, or replaces the NXC line already there;
5. makes the NXC/ folder, for one folder per game, and TMP/ if the card lacks it;
6. with --patches, copies the release's patch folders to NXC/, skipping each file already there and the same;
7. keeps a record of the files nxc put on the card in NXC/INSTALLED.TXT.

--update brings the card up to the release: the two files and the line as above, then each patch file that is new or
changed copied, and each one nxc put there that the release no longer has deleted, with a folder deleted only once it
is empty. --remove takes the loader, the hand-off and the NXC line off the card (every other line of BROWSER.CFG as it
was), and the launcher's favourites and recently played (NXC/_GAMES/FAVS.TXT and RECENT.TXT, and their .NEW), and
with --delete-patches the patch files nxc put there too. Neither ever touches a file nxc did not put on the card: a
file is nxc's if NXC/INSTALLED.TXT lists it with its size, or if its name, size and CRC are those of a file this
release or an earlier one published (RELEASE.TXT, KNOWN.TXT). --update leaves the launcher's lists as they are.

What an update over Wi-Fi left (NXCUPD/, spec/UPDATE-PROTOCOL.md, "INSTALL.NEX and c:/nxcupd"): setting up and
--update, as their first change, delete its unfinished update (PLAN.TXT first, then every .OBJ, .PRT and .STG, PLAN.NEW,
FILES.TXT and KNOWN.TXT, and DONE.TXT last), keeping STATE.TXT, U1.TXT and the rest; --remove deletes all of NXCUPD/,
and refuses, changing nothing, while PLAN.TXT is there. Each deletes the update's temporary names where it finds them
(DOT/NXC.NEW, NXC.OLD, ...).

--dry-run says what it would do and changes nothing. Names on the card are matched without regard to case, as FAT
does. The same steps by hand are in README.md, "One-time card setup".
"""
import argparse, os, shutil, string, sys, tempfile, zlib

HERE = os.path.dirname(os.path.abspath(__file__))
SDCARD = os.path.join(os.path.dirname(HERE), 'sdcard')
sys.path.insert(0, HERE)
import make_release  # noqa: E402

# The browser.cfg line, as firmware/README.md's "Card setup" gives it: each 0x7F byte is replaced by the Browser
# with c:/nextzxos/. CRLF ends it, as it ends every line of the card's own file.
NXC_LINE = (b'NXC:clear 65367:load "\x7fsnapload.bas":f$="c:/tmp/nexclash.z80":adj=0:merge "\x7fnxchand.bas":'
            b'.nxcload "|":cd "c:/tmp":goto 0')
BACKUP_SUFFIX = '.bak-pre-nxc'
COPIED = (('dot', 'NXCLOAD'), ('nextzxos', 'NXCHAND.BAS'), ('dot', 'NXC'))
LOADER = ('dot/NXCLOAD', 'nextzxos/NXCHAND.BAS', 'dot/NXC')      # the loader, its hand-off and the launcher
OLD_LOADER = 'dot/NEXCLASH'                  # the loader's name until 26.12.03: deleted, and out of the record
CACHE = '_cache'                            # c:/nxc/_cache, the loader's build cache: derived, nobody's files
CLIPS = 'nxc/_games/show'                   # the launcher's gameplay clips: SHOW.IDX and SHOW/L/NAME.PAK in c:/nxc/_games,
                                            # nxc's own as the loader is, put on by INSTALL and UPDATE, off by REMOVE


def is_clip(path):
    return path.lower().startswith(CLIPS)


LISTS = ('nxc/_games/favs.txt', 'nxc/_games/favs.new', 'nxc/_games/recent.txt', 'nxc/_games/recent.new')
# the launcher's favourites and recently played (tools/nxc_launcher.py), its own as NEWS.TXT is: the scans pass over
# them, UPDATE leaves them, REMOVE deletes them with the launcher


def is_list(path):
    return path.lower() in LISTS
README = 'nxc/README.txt'
RECORD = 'INSTALLED.TXT'                    # in c:/nxc
NEWS = 'NEWS.TXT'                           # in c:/nxc: the games the last job added or changed, for the launcher
LAUNCH = 'LAUNCH.DAT'                       # in c:/nxc: the launcher's cache of what each game folder holds
# The NextZXOS main menu's item for the launcher, after Browser in menu 0 of c:/nextzxos/enMenus.cfg: .nxc sets %g to 1
# when a game is chosen, writing c:/tmp/nxcgame.bas (its folder in d$, its name in p$), and the rest is browser.cfg's
# NXC line with them.
MENU_ITEM = (b'NX_C Games:b.nxc:if %g then clear 65367:load "c:/nextzxos/snapload.bas":f$="c:/tmp/nexclash.z80":adj=0:'
             b'merge "c:/nextzxos/nxchand.bas":merge "c:/tmp/nxcgame.bas":cd d$:.$ nxcload p$:cd "c:/tmp":goto 0')
MENU_ITEMS_MAX = 10                         # NextZXOS takes 1 to 10 items in a menu
MENU_MAX = 8192                             # INSTALL.NEX reads enMenus.cfg into one 8K page: a bigger one is left alone
ROOM = 128 * 1024                           # free space every job wants beyond what it writes
# c:/nxcupd, the Wi-Fi update's own folder (spec/UPDATE-PROTOCOL.md): its plan, what marks the plan's steps done, and
# what else of an update INSTALL and UPDATE delete (with every .OBJ, .PRT and .STG); STATE.TXT, U1.TXT and the rest stay
STAGE, STAGE_PLAN, STAGE_DONE = 'nxcupd', 'PLAN.TXT', 'DONE.TXT'
STAGE_NAMES = ('PLAN.NEW', 'FILES.TXT', 'KNOWN.TXT')
STAGE_KINDS = ('.OBJ', '.PRT', '.STG')
# the files the update swaps in whole, each beside its temporary names: its extension made NEW and OLD
SWAPPED = ('dot/NXC', 'dot/NXCLOAD', 'nextzxos/NXCHAND.BAS', 'nxc/INSTALLED.TXT', 'nxc/NEWS.TXT')


def temp_names():
    """The update's temporary names, as tools/nxc_update_ref.py's temp_name makes them: dot/NXC.NEW, dot/NXC.OLD,
    dot/NXCLOAD.NEW, ... nxc/NEWS.OLD."""
    return [p.split('.')[0] + '.' + ext for p in SWAPPED for ext in ('NEW', 'OLD')]


class Refused(Exception):
    pass


def find(root, *parts):
    """The path of root/parts on the card, matching each name without regard to case, or None if it is not there."""
    path = root
    for part in parts:
        if not os.path.isdir(path): return None
        hit = os.path.join(path, part)
        if not os.path.exists(hit):
            hit = next((os.path.join(path, n) for n in sorted(os.listdir(path)) if n.lower() == part.lower()), None)
            if hit is None: return None
        path = hit
    return path


def place(root, *parts):
    """Where root/parts is or would go: the card's own spelling of each name that exists, ours for the rest."""
    path = root
    for part in parts:
        path = find(path, part) or os.path.join(path, part)
    return path


def extensions(line):
    """The upper-cased extensions a browser.cfg line is for: those before its first ':'."""
    head = line.split(b':', 1)[0] if b':' in line else b''
    return [e.strip().upper() for e in head.split(b',')]


def with_nxc_line(cfg):
    """browser.cfg's bytes with the NXC line in: in place of the NXC line already there (any others dropped), or else
    just before the first Z80,SNA line. Every other line, and its ending, is kept as it was."""
    lines = cfg.splitlines(keepends=True)
    new = NXC_LINE + b'\r\n'
    nxc = [i for i, line in enumerate(lines) if b'NXC' in extensions(line)]
    if nxc:
        out = [line for i, line in enumerate(lines) if i not in nxc[1:]]
        out[nxc[0]] = new
        return b''.join(out)
    for i, line in enumerate(lines):
        if b'Z80' in extensions(line) and b'SNA' in extensions(line):
            return b''.join(lines[:i] + [new] + lines[i:])
    raise Refused('browser.cfg has no Z80,SNA line to put the NXC line before: add it by hand (README.md, '
                  '"One-time card setup")')


# ---- enMenus.cfg: the main menu's item

def is_menu_line(line):
    """Does this enMenus.cfg line start a menu: "=N", spaces, tabs, VT and FF stripped?"""
    return line.strip()[:1] == b'=' and line.strip()[1:].isdigit()


def menu_section(lines, number=0):
    """(first, end) of menu number's lines, from its "=N" line to the next menu's, or None."""
    starts = [i for i, l in enumerate(lines) if is_menu_line(l)]
    for k, i in enumerate(starts):
        if int(lines[i].strip()[1:]) == number:
            return i, starts[k + 1] if k + 1 < len(starts) else len(lines)
    return None


def action_is(line, word):
    """Is an enMenus.cfg option's action (what follows its first ':', without spaces, in lower case) the word, alone
    or followed by ':'?"""
    action = line.partition(b':')[2].rstrip(b'\r\n').replace(b' ', b'').lower()
    return action == word or action.startswith(word + b':')


def is_menu_item(line):
    """Is this an enMenus.cfg line of NXC's: an option whose action runs .nxc."""
    return action_is(line, b'b.nxc')


def stock_menu(example):
    """Menu 0 of the card's enMenus-example.cfg, its lines as they are, or None."""
    if example is None or len(example) > MENU_MAX:
        return None
    lines = example.splitlines(keepends=True)
    at = menu_section(lines)
    return b''.join(lines[at[0]:at[1]]) if at else None


def with_menu_item(cfg, example):
    """enMenus.cfg's bytes with NXC's item in menu 0, and what was done: (bytes, 'added' | 'already in' | 'replaced'
    | 'full' | 'no menu' | 'too big'). The item goes after the Browser (or first, if there is none), with the line
    ending of menu 0's "=0" line; any other NXC item there is dropped. A file without menu 0 gets the card's stock
    menu 0, from enMenus-example.cfg, before its first menu (or at its end); no file, a new one of just that. A menu
    0 with 10 items is left as it is ('full'); one with no title, or none to start from, too ('no menu'). Over 8K:
    left alone."""
    if cfg is not None and len(cfg) > MENU_MAX:
        return cfg, 'too big'
    lines = cfg.splitlines(keepends=True) if cfg is not None else []
    at = menu_section(lines)
    if at is None:
        stock = stock_menu(example)
        if stock is None:
            return cfg, 'no menu'
        first = next((i for i, l in enumerate(lines) if is_menu_line(l)), len(lines))
        if first == len(lines) and lines and lines[-1].rstrip(b'\r\n') == lines[-1]:
            return cfg, 'no menu'               # (a last line with no ending: nothing safe to add after)
        lines = lines[:first] + stock.splitlines(keepends=True) + lines[first:]
        at = menu_section(lines)
    first, end = at
    if end - first < 2:
        return cfg, 'no menu'                   # (no title)
    item = MENU_ITEM + lines[first][len(lines[first].rstrip(b'\r\n')):]
    ours = [i for i in range(first + 2, end) if is_menu_item(lines[i])]
    if ours:
        if len(ours) == 1 and lines[ours[0]] == item:
            return cfg, 'already in'
        out = [l for i, l in enumerate(lines) if i not in ours[1:]]
        out[ours[0]] = item
        return b''.join(out), 'replaced'
    items = [i for i in range(first + 2, end) if lines[i].strip()]
    if len(items) >= MENU_ITEMS_MAX:
        return cfg, 'full'
    ended = lambda i: lines[i].rstrip(b'\r\n') != lines[i]
    browser = next((i for i in items if action_is(lines[i], b'i10')), None)
    if browser is not None:
        at_line = browser + 1 if ended(browser) else browser      # (a last line with no ending: the item before it)
    elif ended(first + 1):
        at_line = first + 2
    else:
        return cfg, 'no menu'                   # (a title alone, with no line ending)
    return b''.join(lines[:at_line] + [item] + lines[at_line:]), 'added'


def without_menu_item(cfg, backup, example):
    """enMenus.cfg's bytes with NXC's items taken out of menu 0, or None if the file is then to go. All of menu 0
    goes if NXC made it: without them it is the stock one, and the rest of the file is what was there before INSTALL
    (the backup, or nothing). The file goes if that leaves nothing and there was none before."""
    if len(cfg) > MENU_MAX:
        return cfg
    lines = cfg.splitlines(keepends=True)
    at = menu_section(lines)
    if at is not None:
        first, end = at
        menu = [l for i, l in enumerate(lines[first:end], first) if not (i >= first + 2 and is_menu_item(l))]
        rest = lines[:first] + lines[end:]
        if b''.join(menu) == stock_menu(example) and b''.join(rest) == (backup or b''):
            lines = rest
        else:
            lines = lines[:first] + menu + lines[end:]
    out = b''.join(lines)
    return None if not out and backup is None else out


def without_nxc_lines(cfg):
    """browser.cfg's bytes with every NXC line taken out, every other line and its ending as it was."""
    return b''.join(line for line in cfg.splitlines(keepends=True) if b'NXC' not in extensions(line))


def write_atomic(path, data):
    folder = os.path.dirname(path)
    fd, tmp = tempfile.mkstemp(dir=folder, prefix='.nxc-')
    try:
        with os.fdopen(fd, 'wb') as g: g.write(data)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp): os.remove(tmp)
        raise


def read(path):
    with open(path, 'rb') as g:
        return g.read()


def write_file(path, data):
    """A file of these bytes, made again if it is there, as shutil.copyfile makes a copy."""
    with open(path, 'wb') as g:
        g.write(data)


def crc_of(path):
    return zlib.crc32(read(path))


def line(path, crc, size):
    return b'%08x %d %s\r\n' % (crc, size, path.encode('ascii', 'replace'))


# ---- the release and the record

class Release:
    """A release folder: its files and its lists. The repository's sdcard/ folder, which has no list, is given one
    from its files."""

    def __init__(self, folder):
        self.folder = folder
        listed = os.path.join(folder, make_release.LIST)
        if os.path.isfile(listed):
            head, self.entries = make_release.read_list(listed)
            if not head.startswith('NXC release ') or not self.entries:
                raise Refused('%s is not a release list' % listed)
            self.id = head[len('NXC release '):]
        elif os.path.normcase(os.path.abspath(folder)) == os.path.normcase(os.path.abspath(SDCARD)):
            lines = make_release.list_lines(folder)
            self.entries = [make_release.parse_line(x) for x in lines]
            self.id = make_release.release_id(lines, make_release.repo_date())
        else:
            raise Refused('%s has no %s: give a whole release folder (tools/make_release.py)'
                          % (folder, make_release.LIST))
        known = os.path.join(folder, make_release.KNOWN)
        self.known = make_release.read_list(known)[1] if os.path.isfile(known) else []
        self.by_path = {p.lower(): (p, c, n) for p, c, n in self.entries}
        for need in LOADER:
            if need.lower() not in self.by_path:
                raise Refused('%s does not list %s' % (listed, need))

    def source(self, path):
        return os.path.join(self.folder, *path.split('/'))

    def read(self, path):
        """A release file's bytes: the folder's, or for the loader, its hand-off and the README, those INSTALL.NEX
        carries. None if it has neither."""
        return make_release.release_file(self.folder, path)

    def patches(self):
        """The list's entries for patch folders, nxc/FOLDER/NAME, in its order: the clips' files are not patches."""
        return [e for e in self.entries if e[0].count('/') == 2 and e[0].lower().startswith('nxc/') and not is_clip(e[0])]

    def clips(self):
        """The list's entries for the launcher's clips, in its order."""
        return [e for e in self.entries if is_clip(e[0])]

    def candidates(self, path, size):
        """The CRCs a file of this path and size has if this release or an earlier one published it."""
        key = path.lower()
        return {c for p, c, n in list(self.entries) + list(self.known) if n == size and p.lower() == key}


def load_record(root):
    """The record, c:/nxc/INSTALLED.TXT: {path lower: (path, crc, size)} in its order, or None if there is none or it
    is not one."""
    path = find(root, 'nxc', RECORD)
    if path is None or not os.path.isfile(path):
        return None
    head, entries = make_release.read_list(path)
    if not head.startswith('NXC installed '):
        return None
    out = {}
    for p, c, n in entries:
        out.setdefault(p.lower(), (p, c, n))
    return out


def record_bytes(rid, entries):
    return b'NXC installed %s\r\n' % rid.encode('ascii', 'replace') + b''.join(line(*e) for e in entries)


# ---- the card's patch folders

class CardFile:
    def __init__(self, folder, name, host, size):
        self.folder, self.name, self.host, self.size = folder, name, host, size     # folder None: c:/nxc itself
        self.path = 'nxc/%s%s' % (folder + '/' if folder is not None else '', name)
        self.ours, self.crc = False, None


def scan(root, release, record, removing=False):
    """Every file in c:/nxc and in each folder in it, but the record and the clips (which the jobs see to as the
    loader's), each marked as nxc's (with its CRC) or not. Returns (files, {folder: count of entries}) with folders by
    their card names."""
    top = find(root, 'nxc')
    files, entries = [], {}
    if top is None or not os.path.isdir(top):
        return files, entries
    for name in sorted(os.listdir(top)):
        host = os.path.join(top, name)
        if os.path.isdir(host) and name.lower() == CACHE:
            continue                            # (the loader's build cache: the jobs see to it)
        if os.path.isdir(host):
            inside = sorted(os.listdir(host))
            entries[name] = len(inside)
            for n in inside:
                if os.path.isfile(os.path.join(host, n)) and not is_clip('nxc/%s/%s' % (name, n)) and \
                        not is_list('nxc/%s/%s' % (name, n)):
                    files.append(CardFile(name, n, os.path.join(host, n), os.path.getsize(os.path.join(host, n))))
        elif name.lower() not in (RECORD.lower(), NEWS.lower(), LAUNCH.lower()):
            files.append(CardFile(None, name, host, os.path.getsize(host)))
    for f in files:
        rec = (record or {}).get(f.path.lower())
        if rec and rec[2] == f.size:
            target = release.by_path.get(f.path.lower())
            if (not removing and target and target[1:] == rec[1:]) or crc_of(f.host) == rec[1]:
                f.ours, f.crc = True, rec[1]
            continue
        want = release.candidates(f.path, f.size)
        if want:
            crc = crc_of(f.host)
            if crc in want:
                f.ours, f.crc = True, crc
    return files, entries


# ---- the jobs

class Job:
    def __init__(self, root, release, dry_run, say):
        self.root, self.release, self.dry_run, self.say = root, release, dry_run, say
        self.done = []

    def do(self, what, act):
        self.done.append(what)
        self.say(('would ' if self.dry_run else '') + what)
        if not self.dry_run:
            act()

    def check_card(self):
        if not os.path.isdir(self.root): raise Refused('%s is not a folder' % self.root)
        cfg_path = find(self.root, 'nextzxos', 'browser.cfg')
        rom = find(self.root, 'machines', 'next', 'enNextZX.rom')
        if cfg_path is None or rom is None:
            raise Refused('%s does not look like a NextZXOS card: it needs NEXTZXOS/BROWSER.CFG and '
                          'MACHINES/NEXT/ENNEXTZX.ROM. Give the card\'s top folder.' % self.root)
        selector = find(self.root, 'nextzxos', 'NXCLIB.DRV') or find(self.root, 'nextzxos', 'NXCLIB.OLD')
        if selector and read(selector) != b'C':
            raise Refused('This card has a separate or unreadable game-library drive. Use INSTALL.NEX on the Next.')
        for path in LOADER:
            if self.release.read(path) is None:
                raise Refused('%s is missing from the release, and its INSTALL.NEX does not carry it'
                              % self.release.source(path))
        return cfg_path

    def check_folders(self):
        for folder in ('dot', 'nxc', 'tmp'):
            path = find(self.root, folder)
            if path is not None and not os.path.isdir(path):
                raise Refused('a file is in the way of the folder %s' % path)

    def check_room(self, size):
        if shutil.disk_usage(self.root).free < size + ROOM:
            raise Refused('the card is nearly full')

    def make_folders(self):
        for folder in ('dot', 'nxc', 'tmp'):
            if find(self.root, folder) is None:
                self.do('make %s' % os.path.join(self.root, folder), lambda f=folder: os.makedirs(os.path.join(self.root, f)))

    def copy_loader(self):
        """The loader, its hand-off and the launcher, each copied unless the card's is the same; the loader under its
        old name deleted. Returns the paths written."""
        written = []
        for folder, name in COPIED:
            data = self.release.read('%s/%s' % (folder, name)); dst = place(self.root, folder, name)
            if os.path.isfile(dst) and read(dst) == data:
                self.say('%s is up to date' % dst); continue
            self.do('copy %s/%s to %s' % (folder, name, dst), lambda b=data, d=dst: write_file(d, b))
            written.append('%s/%s' % (folder, name))
        old = find(self.root, *OLD_LOADER.split('/'))
        if old is not None and os.path.isfile(old):
            self.do('delete %s, the loader\'s old name' % old, lambda: os.remove(old))
        return written

    def changed_clips(self, record):
        for p, c, size in self.release.clips():
            dst = place(self.root, *p.split('/'))
            rec = (record or {}).get(p.lower())
            if os.path.isfile(dst) and os.path.getsize(dst) == size and (rec and rec[1] == c and rec[2] == size or
                                                                          crc_of(dst) == c):
                continue
            yield p, c, size, dst

    def copy_clips(self, record=None):
        """The release's clip files, each copied unless the card's is already the same, whoever put it there (they
        are nxc's, as the loader is), their folders made if need be. One the record lists at the release's CRC and
        size, at that size on the card, is taken to be the same unread, as a patch file is. Returns how many were
        written."""
        n = 0
        for p, c, size, dst in self.changed_clips(record):
            data = self.release.read(p)

            def put(d=dst, b=data):
                os.makedirs(os.path.dirname(d), exist_ok=True)
                write_file(d, b)
            self.do('copy %s to %s' % (p, dst), put)
            n += 1
        self.say('Clips: %s' % ('updated' if n else 'up to date'))
        return n

    def drop_clips(self, record, keep=None):
        """The clip files the record or the release names, but those in keep (paths in lower case: UPDATE's), deleted;
        then the folders c:/nxc/_games/SHOW/0 and A to Z, and SHOW, each deleted if it is left empty (in UPDATE only
        if a clip file went)."""
        paths = {p.lower(): p for p, _, _ in self.release.clips()}
        paths.update({k: e[0] for k, e in (record or {}).items() if is_clip(e[0])})
        gone = set()
        for key, p in paths.items():
            host = find(self.root, *p.split('/'))
            if key not in (keep or ()) and host is not None and os.path.isfile(host):
                self.do('delete %s' % host, lambda h=host: os.remove(h))
                gone.add(host)
        if keep is not None and not gone:
            return
        show = find(self.root, 'nxc', '_games', 'SHOW')
        if show is None or not os.path.isdir(show):
            return
        left = []
        for n in sorted(os.listdir(show)):
            h = os.path.join(show, n)
            if len(n) == 1 and (n == '0' or n.upper() in string.ascii_uppercase) and os.path.isdir(h) and \
                    not [x for x in os.listdir(h) if os.path.join(h, x) not in gone]:
                self.do('delete the empty folder %s' % h, lambda h=h: os.rmdir(h))
            else:
                left.append(n)
        if not left:
            self.do('delete the empty folder %s' % show, lambda: os.rmdir(show))

    def drop_cache(self):
        """c:/nxc/_cache, the loader's build cache: each file in it deleted, then the folder if that leaves it empty.
        Returns how many files."""
        top = find(self.root, 'nxc', CACHE)
        if top is None or not os.path.isdir(top):
            return 0
        names = sorted(os.listdir(top))
        files = [n for n in names if os.path.isfile(os.path.join(top, n))]
        for n in files:
            self.do('delete %s' % os.path.join(top, n), lambda h=os.path.join(top, n): os.remove(h))
        if len(files) == len(names):
            self.do('delete the folder %s' % top, lambda: os.rmdir(top))
        return len(files)

    def drop_lists(self):
        """The launcher's lists (LISTS), each deleted where it is there."""
        for path in LISTS:
            host = find(self.root, *path.split('/'))
            if host is not None and os.path.isfile(host):
                self.do('delete %s' % host, lambda h=host: os.remove(h))

    def plan_cut_short(self):
        """Is c:/nxcupd/PLAN.TXT there: an update over Wi-Fi committed and not yet finished?"""
        path = find(self.root, STAGE, STAGE_PLAN)
        return path is not None and os.path.isfile(path)

    def drop_update(self, everything=False):
        """What an update over Wi-Fi left. INSTALL's and UPDATE's (as their first change, so that an update cut short
        is never taken forward over theirs): c:/nxcupd's PLAN.TXT first, then every .OBJ, .PRT and .STG, PLAN.NEW,
        FILES.TXT and KNOWN.TXT, and DONE.TXT last, so that a cut leaves DONE.TXT for the launcher to clean up again, as
        its own clean-up does; STATE.TXT, U1.TXT and the rest stay. REMOVE's (everything): every file in c:/nxcupd,
        then the folder if that leaves it empty. Then the temporary names, wherever one is a file."""
        top = find(self.root, STAGE)
        if top is not None and os.path.isdir(top):
            names = sorted(os.listdir(top))
            files = [n for n in names if os.path.isfile(os.path.join(top, n))]
            if not everything:
                key = lambda n: n.upper()
                files = ([n for n in files if key(n) == STAGE_PLAN] +
                         [n for n in files if key(n).endswith(STAGE_KINDS) or key(n) in STAGE_NAMES] +
                         [n for n in files if key(n) == STAGE_DONE])
            for n in files:
                host = os.path.join(top, n)
                self.do('delete %s, of the Wi-Fi update' % host, lambda h=host: os.remove(h))
            if everything and len(files) == len(names):
                self.do('delete the folder %s' % top, lambda: os.rmdir(top))
        for p in temp_names():
            host = find(self.root, *p.split('/'))
            if host is not None and os.path.isfile(host):
                self.do('delete %s, left by an update cut short' % host, lambda h=host: os.remove(h))

    def put_line(self, cfg_path, cfg, new):
        backup = cfg_path + BACKUP_SUFFIX
        if find(self.root, 'nextzxos', os.path.basename(backup)) is None:
            self.do('keep a copy of %s as %s' % (cfg_path, backup), lambda: shutil.copyfile(cfg_path, backup))
        if new == cfg: self.say('%s already has the NXC line' % cfg_path)
        else:
            had = any(b'NXC' in extensions(x) for x in cfg.splitlines())
            self.do('%s the NXC line in %s' % ('replace' if had else 'add', cfg_path), lambda: write_atomic(cfg_path, new))

    def put_menu_item(self):
        """NXC's item in the NextZXOS main menu, c:/nextzxos/enMenus.cfg (with_menu_item); the file kept as
        enMenus.cfg.bak-pre-nxc the first time, when there was one."""
        path = find(self.root, 'nextzxos', 'enMenus.cfg')
        example = find(self.root, 'nextzxos', 'enMenus-example.cfg')
        cfg = read(path) if path is not None and os.path.isfile(path) else None
        new, how = with_menu_item(cfg, read(example) if example is not None and os.path.isfile(example) else None)
        self.menu = how
        if how in ('full', 'no menu', 'already in', 'too big'):
            self.say('the main menu: %s' % how)
            return
        target = path or place(self.root, 'nextzxos', 'enMenus.cfg')
        if cfg is not None and find(self.root, 'nextzxos', os.path.basename(target) + BACKUP_SUFFIX) is None:
            self.do('keep a copy of %s as %s' % (target, target + BACKUP_SUFFIX),
                    lambda: shutil.copyfile(target, target + BACKUP_SUFFIX))
        self.do('%s the NXC Games item in %s' % (how, target), lambda: write_atomic(target, new))

    def take_menu_item(self):
        """NXC's item out of the main menu again (without_menu_item), and the backup deleted if it is then the same."""
        path = find(self.root, 'nextzxos', 'enMenus.cfg')
        if path is None or not os.path.isfile(path):
            return
        backup = find(self.root, 'nextzxos', os.path.basename(path) + BACKUP_SUFFIX)
        example = find(self.root, 'nextzxos', 'enMenus-example.cfg')
        cfg = read(path)
        if len(cfg) > MENU_MAX:
            return
        new = without_menu_item(cfg, read(backup) if backup is not None else None,
                                read(example) if example is not None and os.path.isfile(example) else None)
        if new is None:
            self.do('delete %s, which NXC made' % path, lambda: os.remove(path))
        elif new != cfg:
            self.do('take the NXC Games item out of %s' % path, lambda: write_atomic(path, new))
        if backup is not None and new is not None and read(backup) == new:
            self.do('delete %s, the same as %s now' % (backup, path), lambda: os.remove(backup))

    def write_news(self, marks):
        """c:/nxc/NEWS.TXT, the launcher's NEW and UPDATED marks for what UPDATE brought: a line "N FOLDER" or
        "U FOLDER" for each game (marks: [(letter, folder)] in the release's order). An UPDATE that brings no game
        leaves the marks of the last one that did."""
        path = place(self.root, 'nxc', NEWS)
        data = b''.join(b'%s %s\r\n' % (k.encode(), f.encode('ascii', 'replace')) for k, f in marks)
        if data and not (os.path.isfile(path) and read(path) == data):
            self.do('write %s (%d games new or updated)' % (path, len(marks)), lambda: write_atomic(path, data))

    def write_record(self, entries):
        new = record_bytes(self.release.id, entries)
        path = place(self.root, 'nxc', RECORD)
        if os.path.isfile(path) and read(path) == new:
            self.say('%s is up to date' % path)
            return
        self.do('write the record %s (%d files)' % (path, len(entries)), lambda: write_atomic(path, new))

    def checked_source(self, entry):
        data = self.release.read(entry[0])
        if data is None or len(data) != entry[2] or zlib.crc32(data) != entry[1]:
            raise Refused('%s is not the file the release lists: copy the whole release folder again'
                          % self.release.source(entry[0]))
        return data

    def preflight(self, record, entries):
        # Space for the new record, browser.cfg backup and its replacement.
        total = len(record_bytes(self.release.id, self.release.entries))
        if record:
            total += len(record_bytes(self.release.id, record.values()))
        cfg = find(self.root, 'nextzxos', 'browser.cfg')
        total += 2 * os.path.getsize(cfg)
        for entry in entries + [clip[:3] for clip in self.changed_clips(record)]:
            self.checked_source(entry)
            total += entry[2]
        for folder, name in COPIED:
            entry = self.release.by_path[(folder + '/' + name).lower()]
            self.checked_source(entry)
            path = find(self.root, folder, name)
            old = os.path.getsize(path) if path and os.path.isfile(path) else 0
            total += max(0, entry[2] - old)
        self.check_room(total)

    def copy(self, entry, dst):
        data = self.checked_source(entry)
        def act():
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            write_file(dst, data)
        self.do('copy %s to %s' % (entry[0], dst), act)


def setup(root, dry_run=False, source=SDCARD, say=print, patches=False):
    """Sets up the card at root (INSTALL.NEX's INSTALL). Returns the list of what was done (or, dry, what would be)."""
    if not os.path.isdir(root): raise Refused('%s is not a folder' % root)
    job = Job(root, Release(source), dry_run, say)
    rel = job.release
    cfg_path = job.check_card()
    cfg = read(cfg_path)
    new = with_nxc_line(cfg)                    # refuses before anything is changed
    job.check_folders()
    job.check_room(0)
    record = load_record(root)
    copies = patch_copy_plan(job, record) if patches else []
    job.preflight(record, [entry for entry, _ in copies])
    job.drop_update()
    job.make_folders()
    job.copy_loader()
    readme = place(root, 'nxc', 'README.txt')
    readme_entry = rel.by_path.get(README.lower())
    copied_readme = False
    if not os.path.exists(readme) and readme_entry and rel.read(readme_entry[0]) is not None:
        job.do('copy the nxc folder\'s README.txt to %s' % readme,
               lambda: write_file(readme, rel.read(readme_entry[0])))
        copied_readme = True
    job.put_line(cfg_path, cfg, new)
    job.put_menu_item()
    for entry, dst in copies:
        job.copy(entry, dst)
    job.copy_clips(record)
    entries = []
    for p, c, n in rel.entries:
        key = p.lower()
        if p in LOADER or is_clip(p):
            entries.append((p, c, n))
        elif key == README.lower():
            card = find(root, 'nxc', 'README.txt')
            rec = (record or {}).get(key)
            if copied_readme:
                entries.append((p, c, n))
            elif card is not None and os.path.isfile(card):
                size = os.path.getsize(card)
                if rec and rec[2] == size:
                    entries.append((p, rec[1], rec[2]))
                elif size == n and crc_of(card) == c:
                    entries.append((p, c, n))
        elif patches and (p, c, n) in rel.patches():
            entries.append((p, c, n))
        elif record and key in record:
            entries.append((p, record[key][1], record[key][2]))
    entries += [e for k, e in (record or {}).items() if k not in rel.by_path and k != OLD_LOADER.lower()]
    job.write_record(entries)
    return job.done


def patch_copy_plan(job, record):
    """INSTALL's patch folders: each file of the release's that is missing or not the same is copied."""
    rel, root = job.release, job.root
    plan = []
    for p, c, n in rel.patches():
        _, folder, name = p.split('/')
        dst = find(root, 'nxc', folder, name)
        if dst is not None and os.path.isfile(dst):
            size = os.path.getsize(dst)
            rec = (record or {}).get(p.lower())
            if size == n and ((rec and rec[1] == c and rec[2] == n) or crc_of(dst) == c):
                continue
            if rec and crc_of(dst) != rec[1]:
                raise Refused("Locally edited file. Move it before reinstalling: %s" % dst)
        plan.append(((p, c, n), dst or place(root, 'nxc', folder, name)))
    return plan


def is_game(folder):
    """A folder of c:/nxc is a game's unless its name starts with '_' (the launcher's games index, _games)."""
    return not folder.startswith('_')


def update(root, source=None, dry_run=False, say=print):
    """Brings the card at root up to the release (INSTALL.NEX's UPDATE). Returns the summary, a dict."""
    with built_release(source) as folder:
        if not os.path.isdir(root): raise Refused('%s is not a folder' % root)
        job = Job(root, Release(folder), dry_run, say)
        rel = job.release
        cfg_path = job.check_card()
        cfg = read(cfg_path)
        new = with_nxc_line(cfg)
        job.check_folders()
        if find(root, 'dot', 'NXCLOAD') is None and find(root, *OLD_LOADER.split('/')) is None:
            raise Refused('nxc is not on this card yet: set it up first (without --update)')
        record = load_record(root)
        files, entries = scan(root, rel, record)
        card = {f.path.lower(): f for f in files}
        writes, deletes, keep = [], [], []            # writes: (entry, where, a new file)
        wanted = {p.lower() for p, _, _ in rel.entries}
        for p, c, n in rel.entries:
            if p in LOADER or is_clip(p):
                continue
            f = card.get(p.lower())
            if f is None:
                writes.append(((p, c, n), place(root, *p.split('/')), True))
            elif not f.ours:
                continue
            elif f.crc == c and f.size == n:
                keep.append(p.lower())
            else:
                writes.append(((p, c, n), f.host, False))
        for f in files:
            if f.ours and f.path.lower() not in wanted:
                deletes.append(f)
        job.preflight(record, [entry for entry, _, _ in writes])
        job.drop_update()
        job.make_folders()
        loaders = job.copy_loader()
        job.put_line(cfg_path, cfg, new)
        job.put_menu_item()
        left = {}                                     # entries left in each folder something was deleted from
        for f in deletes:
            job.do('delete %s' % f.host, lambda h=f.host: os.remove(h))
            if f.folder is not None:
                left[f.folder.lower()] = left.get(f.folder.lower(), entries[f.folder]) - 1
        for entry, dst, added in writes:
            job.copy(entry, dst)
            if added and entry[0].count('/') == 2 and entry[0].split('/')[1].lower() in left:
                left[entry[0].split('/')[1].lower()] += 1
        for folder, count in left.items():
            if count == 0:
                host = find(root, 'nxc', folder)
                job.do('delete the empty folder %s' % host, lambda h=host: os.rmdir(h))
        written = {e[0].lower() for e, _, _ in writes}
        job.drop_clips(record, keep={e[0].lower() for e in rel.clips()})   # the clips: those gone, then the rest
        job.copy_clips(record)
        patch_set = set(rel.patches())
        if [p for p in loaders if p != 'dot/NXC'] or deletes or [e for e, _, _ in writes if e in patch_set]:
            job.drop_cache()                           # the loader or a patch changed: its build cache is stale
        job.write_record([e for e in rel.entries if e[0] in LOADER or is_clip(e[0]) or e[0].lower() in written
                          or e[0].lower() in keep])
        kinds = {}
        summary = games(files, deletes, [e[0] for e, _, _ in writes], kinds)
        summary['left alone'] = sum(1 for f in files if not f.ours)
        order = []
        for p, _, _ in rel.entries:
            if p.count('/') == 2 and p.split('/')[1] not in order:
                order.append(p.split('/')[1])
        job.write_news([('N' if kinds[f.lower()] == 'new' else 'U', f) for f in order
                        if kinds.get(f.lower()) in ('new', 'updated')])
        say('%(new)d new games, %(updated)d updated, %(removed)d removed; %(left alone)d files left alone '
            '(not nxc\'s)' % summary)
        return summary


def games(files, deletes, written, kinds=None):
    """New, updated and removed games: folders in c:/nxc with nxc's files after and not before, with changes, and
    with none after. kinds, if given, gets each folder's (in lower case) as 'new', 'updated' or 'removed'."""
    before, changed = {}, set()
    for f in files:
        if f.folder is not None and f.ours:
            before[f.folder.lower()] = before.get(f.folder.lower(), 0) + 1
    after = dict(before)
    for f in deletes:
        if f.folder is not None:
            after[f.folder.lower()] -= 1
            changed.add(f.folder.lower())
    for p in written:
        if p.count('/') == 2:
            folder = p.split('/')[1].lower()
            if not any(f.folder is not None and f.folder.lower() == folder and f.ours and f.path.lower() == p.lower()
                       for f in files):
                after[folder] = after.get(folder, 0) + 1
            changed.add(folder)
    out = {'new': 0, 'updated': 0, 'removed': 0}
    for folder in filter(is_game, set(before) | set(after)):
        b, a = before.get(folder, 0), after.get(folder, 0)
        kind = 'new' if b == 0 and a > 0 else 'removed' if b > 0 and a == 0 else \
            'updated' if b > 0 and folder in changed else None
        if kind:
            out[kind] += 1
            if kinds is not None:
                kinds[folder] = kind
    return out


def remove(root, source=None, delete_patches=False, dry_run=False, say=print):
    """Takes nxc off the card at root (INSTALL.NEX's REMOVE). Returns the summary, a dict."""
    with built_release(source) as folder:
        if not os.path.isdir(root): raise Refused('%s is not a folder' % root)
        job = Job(root, Release(folder), dry_run, say)
        cfg_path = job.check_card()
        cfg = read(cfg_path)
        new = without_nxc_lines(cfg)
        record = load_record(root)
        if job.plan_cut_short():
            raise Refused('an update over Wi-Fi was cut short (%s): open NXC Games once to finish it, then take nxc '
                          'off' % find(root, STAGE, STAGE_PLAN))
        job.drop_update(everything=True)               # c:/nxcupd and the temporary names, as the launcher goes
        job.drop_clips(record)                         # the clips, as the loader: whether the patches go or not
        job.drop_cache()                               # the loader's build cache, the same
        job.drop_lists()                               # the launcher's favourites and recently played, the same
        files, entries = scan(root, job.release, record, removing=True) if delete_patches else ([], {})
        if new != cfg:
            job.do('take the NXC line out of %s' % cfg_path, lambda: write_atomic(cfg_path, new))
        job.take_menu_item()
        for folder, name in COPIED + (tuple(OLD_LOADER.split('/')),):
            path = find(root, folder, name)
            if path is not None and os.path.isfile(path):
                job.do('delete %s' % path, lambda p=path: os.remove(p))
        backup = find(root, 'nextzxos', os.path.basename(cfg_path) + BACKUP_SUFFIX)
        if backup is not None and os.path.isfile(backup):
            if read(backup) == new:
                job.do('delete %s, the same as %s now' % (backup, cfg_path), lambda: os.remove(backup))
            else:
                say('%s is kept: it is not the same as %s now' % (backup, cfg_path))
        deletes = [f for f in files if f.ours]
        summary = {'deleted': len(deletes), 'games': 0, 'left alone': sum(1 for f in files if not f.ours)}
        if delete_patches:
            left = dict(entries)
            for f in deletes:
                job.do('delete %s' % f.host, lambda h=f.host: os.remove(h))
                if f.folder is not None:
                    left[f.folder] -= 1
            touched = {f.folder for f in deletes if f.folder is not None}
            summary['games'] = len([k for k in touched if is_game(k)])
            for k in sorted(touched):
                if left[k] == 0:
                    host = find(root, 'nxc', k)
                    job.do('delete the empty folder %s' % host, lambda h=host: os.rmdir(h))
            rec = find(root, 'nxc', RECORD)
            if rec is not None:
                job.do('delete the record %s' % rec, lambda: os.remove(rec))
            for own in (NEWS, LAUNCH):
                path = find(root, 'nxc', own)
                if path is not None:
                    job.do('delete %s' % path, lambda p=path: os.remove(p))
            top = find(root, 'nxc')
            if top is not None and os.path.isdir(top):
                rest = [n for n in os.listdir(top)] if not dry_run else None
                if rest == []:
                    job.do('delete the empty folder %s' % top, lambda: os.rmdir(top))
        elif record is not None:
            kept = [e for k, e in record.items() if e[0] not in LOADER and k != OLD_LOADER.lower() and not is_clip(e[0])]
            path = find(root, 'nxc', RECORD)
            head = make_release.read_list(path)[0]
            want = (head + '\r\n').encode('ascii', 'replace') + b''.join(line(*e) for e in kept)
            if read(path) != want:
                job.do('take the loader out of the record %s' % path, lambda: write_atomic(path, want))
        say('nxc is off the card; %(deleted)d patch files deleted (%(games)d games), %(left alone)d files left '
            'alone (not nxc\'s)' % summary)
        return summary


class built_release:
    """The release folder given, or one built from this repository into a temporary folder."""

    def __init__(self, source):
        self.source, self.tmp = source, None

    def __enter__(self):
        if self.source:
            return self.source
        self.tmp = tempfile.TemporaryDirectory()
        return make_release.build(self.tmp.name, make_zip=False, say=lambda s: None)

    def __exit__(self, *exc):
        if self.tmp:
            self.tmp.cleanup()


def main(argv=None):
    ap = argparse.ArgumentParser(prog='setup_card.py', description='Set up a NextZXOS SD card for .nxc patches, '
                                 'update it, or take nxc off it.')
    ap.add_argument('root', metavar='SDCARD_ROOT', help="the card's top folder, such as E:\\ or /Volumes/NEXT")
    ap.add_argument('--release', metavar='DIR', help='a release folder (tools/make_release.py) to take the files from')
    ap.add_argument('--patches', action='store_true', help='setting up: copy the patch folders too')
    ap.add_argument('--update', action='store_true', help='bring the card up to the release')
    ap.add_argument('--remove', action='store_true', help='take nxc off the card')
    ap.add_argument('--delete-patches', action='store_true', help='with --remove: delete the patch files too')
    ap.add_argument('--dry-run', action='store_true', help='say what would be done, and change nothing')
    a = ap.parse_args(argv)
    try:
        if a.update and a.remove:
            raise Refused('give --update or --remove, not both')
        if a.update:
            update(a.root, a.release, a.dry_run)
        elif a.remove:
            remove(a.root, a.release, a.delete_patches, a.dry_run)
        else:
            setup(a.root, a.dry_run, a.release or SDCARD, patches=a.patches)
    except (Refused, OSError) as e:
        print('Refused: %s' % e, file=sys.stderr); return 1
    if a.dry_run:
        print('Nothing was changed (dry run).')
    elif not a.update and not a.remove:
        print('Done. Put each game\'s folder in NXC/ on the card, with your own game file beside its .nxc.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
