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
2. copies the loader, DOT/NEXCLASH, and its hand-off, NEXTZXOS/NXCHAND.BAS, overwriting those two files and nothing
   else, and NXC/README.txt if the card has none;
3. keeps a copy of BROWSER.CFG as BROWSER.CFG.bak-pre-nxc, the first time only;
4. adds the NXC line to BROWSER.CFG just before the first Z80,SNA line, or replaces the NXC line already there;
5. makes the NXC/ folder, for one folder per game, and TMP/ if the card lacks it;
6. with --patches, copies the release's patch folders to NXC/, skipping each file already there and the same;
7. keeps a record of the files nxc put on the card in NXC/INSTALLED.TXT.

--update brings the card up to the release: the two files and the line as above, then each patch file that is new or
changed copied, and each one nxc put there that the release no longer has deleted, with a folder deleted only once it
is empty. --remove takes the loader, the hand-off and the NXC line off the card (every other line of BROWSER.CFG as it
was), and with --delete-patches the patch files nxc put there too. Neither ever touches a file nxc did not put on the
card: a file is nxc's if NXC/INSTALLED.TXT lists it with its size, or if its name, size and CRC are those of a file
this release or an earlier one published (RELEASE.TXT, KNOWN.TXT).

--dry-run says what it would do and changes nothing. Names on the card are matched without regard to case, as FAT
does. The same steps by hand are in README.md, "One-time card setup".
"""
import argparse, os, shutil, sys, tempfile, zlib

HERE = os.path.dirname(os.path.abspath(__file__))
SDCARD = os.path.join(os.path.dirname(HERE), 'sdcard')
sys.path.insert(0, HERE)
import make_release  # noqa: E402

# The browser.cfg line, as firmware/README.md's "Card setup" gives it: each 0x7F byte is replaced by the Browser
# with c:/nextzxos/. CRLF ends it, as it ends every line of the card's own file.
NXC_LINE = (b'NXC:clear 65367:load "\x7fsnapload.bas":f$="c:/tmp/nexclash.z80":adj=0:merge "\x7fnxchand.bas":'
            b'.nexclash "|":cd "c:/tmp":goto 0')
BACKUP_SUFFIX = '.bak-pre-nxc'
COPIED = (('dot', 'NEXCLASH'), ('nextzxos', 'NXCHAND.BAS'))
LOADER = ('dot/NEXCLASH', 'nextzxos/NXCHAND.BAS')
README = 'nxc/README.txt'
RECORD = 'INSTALLED.TXT'                    # in c:/nxc
ROOM = 128 * 1024                           # free space every job wants beyond what it writes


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
        """The list's entries for patch folders, nxc/FOLDER/NAME, in its order."""
        return [e for e in self.entries if e[0].count('/') == 2 and e[0].lower().startswith('nxc/')]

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


def scan(root, release, record):
    """Every file in c:/nxc and in each folder in it, but the record, each marked as nxc's (with its CRC) or not.
    Returns (files, {folder: count of entries}) with folders by their card names."""
    top = find(root, 'nxc')
    files, entries = [], {}
    if top is None or not os.path.isdir(top):
        return files, entries
    for name in sorted(os.listdir(top)):
        host = os.path.join(top, name)
        if os.path.isdir(host):
            inside = sorted(os.listdir(host))
            entries[name] = len(inside)
            for n in inside:
                if os.path.isfile(os.path.join(host, n)):
                    files.append(CardFile(name, n, os.path.join(host, n), os.path.getsize(os.path.join(host, n))))
        elif name.lower() != RECORD.lower():
            files.append(CardFile(None, name, host, os.path.getsize(host)))
    for f in files:
        rec = (record or {}).get(f.path.lower())
        if rec and rec[2] == f.size:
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
        for folder, name in COPIED:
            data = self.release.read('%s/%s' % (folder, name)); dst = place(self.root, folder, name)
            if os.path.isfile(dst) and read(dst) == data:
                self.say('%s is up to date' % dst); continue
            self.do('copy %s/%s to %s' % (folder, name, dst), lambda b=data, d=dst: write_file(d, b))

    def put_line(self, cfg_path, cfg, new):
        backup = cfg_path + BACKUP_SUFFIX
        if find(self.root, 'nextzxos', os.path.basename(backup)) is None:
            self.do('keep a copy of %s as %s' % (cfg_path, backup), lambda: shutil.copyfile(cfg_path, backup))
        if new == cfg: self.say('%s already has the NXC line' % cfg_path)
        else:
            had = any(b'NXC' in extensions(x) for x in cfg.splitlines())
            self.do('%s the NXC line in %s' % ('replace' if had else 'add', cfg_path), lambda: write_atomic(cfg_path, new))

    def write_record(self, entries):
        new = record_bytes(self.release.id, entries)
        path = place(self.root, 'nxc', RECORD)
        if os.path.isfile(path) and read(path) == new:
            self.say('%s is up to date' % path)
            return
        self.do('write the record %s (%d files)' % (path, len(entries)), lambda: write_atomic(path, new))

    def copy(self, entry, dst):
        data = self.release.read(entry[0])
        if data is None or len(data) != entry[2]:
            raise Refused('%s is not the file the release lists: copy the whole release folder again'
                          % self.release.source(entry[0]))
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
    if patches and rel.patches():
        copy_patches(job, record)
    entries = []
    for p, c, n in rel.entries:
        key = p.lower()
        if p in LOADER:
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
    entries += [e for k, e in (record or {}).items() if k not in rel.by_path]
    job.write_record(entries)
    return job.done


def copy_patches(job, record):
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
        plan.append(((p, c, n), dst or place(root, 'nxc', folder, name)))
    job.check_room(sum(e[2] for e, _ in plan))
    for entry, dst in plan:
        job.copy(entry, dst)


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
        if find(root, 'dot', 'NEXCLASH') is None:
            raise Refused('nxc is not on this card yet: set it up first (without --update)')
        record = load_record(root)
        files, entries = scan(root, rel, record)
        card = {f.path.lower(): f for f in files}
        writes, deletes, keep = [], [], []            # writes: (entry, where, a new file)
        wanted = {p.lower() for p, _, _ in rel.entries}
        for p, c, n in rel.entries:
            if p in LOADER:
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
        job.check_room(sum(e[2] for e, _, _ in writes))
        job.make_folders()
        job.copy_loader()
        job.put_line(cfg_path, cfg, new)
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
        job.write_record([e for e in rel.entries if e[0] in LOADER or e[0].lower() in written
                          or e[0].lower() in keep])
        summary = games(files, deletes, [e[0] for e, _, _ in writes])
        summary['left alone'] = sum(1 for f in files if not f.ours)
        say('%(new)d new games, %(updated)d updated, %(removed)d removed; %(left alone)d files left alone '
            '(not nxc\'s)' % summary)
        return summary


def games(files, deletes, written):
    """New, updated and removed games: folders in c:/nxc with nxc's files after and not before, with changes, and
    with none after."""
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
    for folder in set(before) | set(after):
        b, a = before.get(folder, 0), after.get(folder, 0)
        if b == 0 and a > 0: out['new'] += 1
        elif b > 0 and a == 0: out['removed'] += 1
        elif b > 0 and folder in changed: out['updated'] += 1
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
        files, entries = scan(root, job.release, record) if delete_patches else ([], {})
        if new != cfg:
            job.do('take the NXC line out of %s' % cfg_path, lambda: write_atomic(cfg_path, new))
        for folder, name in COPIED:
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
            summary['games'] = len(touched)
            for k in sorted(touched):
                if left[k] == 0:
                    host = find(root, 'nxc', k)
                    job.do('delete the empty folder %s' % host, lambda h=host: os.rmdir(h))
            rec = find(root, 'nxc', RECORD)
            if rec is not None:
                job.do('delete the record %s' % rec, lambda: os.remove(rec))
            top = find(root, 'nxc')
            if top is not None and os.path.isdir(top):
                rest = [n for n in os.listdir(top)] if not dry_run else None
                if rest == []:
                    job.do('delete the empty folder %s' % top, lambda: os.rmdir(top))
        elif record is not None:
            kept = [e for k, e in record.items() if e[0] not in LOADER]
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
