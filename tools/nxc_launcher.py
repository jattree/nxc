#!/usr/bin/env python3
"""The NXC Games launcher's rules, as firmware/nxc.asm (c:/dot/NXC, `.nxc`) follows them on the Next: the reference
its tests compare it with. Python 3 and its standard library only.

- nxcgame_bas: the hand-off file it writes on ENTER, c:/tmp/nxcgame.bas, for the main menu's item to MERGE;
- read_games: nxc/_games/GAMES.TXT (tools/make_release.py, games_index) as the launcher reads it;
- ready: whether a game's files are in its folder, by name and length alone, as the loader would find them;
- news: c:/nxc/NEWS.TXT's marks; loader_date: the date in c:/dot/NXCLOAD (sdcard/dot/NEXCLASH here);
- list_title, title_lines, publisher_line, needs_lines: how its texts are cut to fit;
- picture: a ULA screen box-filtered to 160 x 120 in Layer 2's colours (RGB332), byte for byte as the launcher does;
- the scan's cache, c:/nxc/LAUNCH.DAT: games_key, folders_key, state_of, cache_bytes, read_cache;
- the show: the tape-style reveal (load_order, rows_done, two_colour), the card for a game with no picture (card,
  initial, big_glyph), the counts on open (catalogue, count_at), the glow of NEW and UPDATED (glow), the ident.

    python3 tools/nxc_launcher.py preview SCREEN.scr OUT.png     the picture a screen gives, four times the size
"""
import struct, sys

GAMES_MAGIC = 'NXC games 1'
FIELDS = ('title', 'folder', 'name', 'publisher', 'version', 'screen', 'badges', 'trainers', 'accepts')
LINE_MAX = 1023                 # what is kept of a line of GAMES.TXT: its first eight fields must be within it
LINE_SIZE = 3072                # they, and the files it accepts after them, read from the card when wanted: at most this
GAMES_MAX = 4096; TEXT_PAGES = 96
TARGETS_MAX, ITEMS_MAX = 32, 64  # of one game: its targets, and the files they name
LIST_COLS = 16                  # a title in the list with a NEW or UPDATED mark after it
LIST_COLS_BARE = 17             # and without one
PANEL_COLS = 19                 # a line under the picture (to x 310: clear of a TV's right edge)
ELLIPSIS = '\x7f'               # the launcher's glyph for a title cut short


def nxcgame_bas(folder, name):
    """A +3DOS BASIC file of no lines and two string variables, d$ the folder and p$ the patch's name, for the main
    menu's item to MERGE: MERGE keeps the variables it brings, where LOAD would clear them."""
    var = lambda letter, text: bytes((0x40 | (ord(letter) - 0x60),)) + struct.pack('<H', len(text)) + text.encode('latin-1')
    data = var('d', folder) + var('p', name) + b'\x80'
    head = bytearray(128)
    head[0:11] = b'PLUS3DOS\x1a\x01\x00'
    head[11:15] = struct.pack('<I', 128 + len(data))
    head[15] = 0
    head[16:22] = struct.pack('<HHH', len(data), 0x8000, 0)
    head[127] = sum(head[:127]) & 255
    return bytes(head) + data


def handoff_for(game):
    """The hand-off for a game of read_games: c:/nxc/FOLDER and the patch's name in double quotes."""
    return nxcgame_bas('c:/nxc/' + game['folder'], '"%s"' % game['name'])


def read_games(data):
    """The games GAMES.TXT lists, in its order, each a dict of FIELDS and its targets: a list of lists of (name,
    length). None if it is not a games list of this version. A line of other than nine fields, or whose first eight
    are not within LINE_MAX, is skipped; at most GAMES_MAX are read, and as many as TEXT_PAGES pages of 8K hold (a
    game takes its first eight fields and 9 bytes, all in one page). A folder starting with _ is no game's. Of a line
    longer than LINE_SIZE the targets that are whole within it are kept, and of those the first TARGETS_MAX, naming
    ITEMS_MAX files at most. A game's 'line' is the checksum of its whole line, its end with it (sum32): what tells the
    scan's cache that a game is as it was in the list before."""
    lines = data.split(b'\r\n')
    if lines[0] != GAMES_MAGIC.encode():
        return None
    out, pages, used = [], 0, 8192
    for i, line in enumerate(lines[1:], 2):
        parts = line.split(b'\t')
        if len(parts) != len(FIELDS) or line[:LINE_MAX].count(b'\t') != len(FIELDS) - 1 or parts[1][:1] == b'_':
            continue
        size = len(line) - len(parts[-1]) + 9
        if used + size > 8192:
            if pages == TEXT_PAGES:
                break
            pages, used = pages + 1, 0
        used += size
        g = dict(zip(FIELDS, (p.decode('latin-1') for p in parts)))
        g['line'] = sum32(line + (b'\r\n' if i < len(lines) else b''))
        room = LINE_SIZE - 1 - sum(len(p) + 1 for p in parts[:-1])
        if len(parts[-1]) >= room:
            g['accepts'] = g['accepts'][:room].rpartition('|')[0]
        g['targets'] = [[(f.rsplit('*', 1)[0], int(f.rsplit('*', 1)[1])) for f in t.split(';')]
                        for t in g['accepts'].split('|') if t][:TARGETS_MAX]
        while sum(map(len, g['targets'])) > ITEMS_MAX:
            g['targets'].pop()
        out.append(g)
        if len(out) == GAMES_MAX:
            break
    return out


def readable(target):
    """A target the loader reads: not a .sna (it reads .z80, .tap and .tzx)."""
    return not target[0][0].lower().endswith('.sna')


def ready(game, files):
    """Whether the game can be played from what its folder holds, files being (name, length) of each file there:
    for a target of one file, any file of the length of one (the loader tries the listed names, then any file of a
    listed length); for a set, every one of its files, by its name without regard to case, at its own length."""
    singles = {t[0][1] for t in game['targets'] if len(t) == 1 and readable(t)}
    if any(size in singles for _, size in files):
        return True
    have = {(n.lower(), s) for n, s in files}
    return any(len(t) > 1 and readable(t) and all((n.lower(), s) in have for n, s in t) for t in game['targets'])


def game_files(game, files):
    """The file or files the loader would take as the game, in order, or None: for a target of one file, one of a
    listed name at a listed length, else the first in the folder's order of a listed length; for a set, its files."""
    singles = [t[0] for t in game['targets'] if len(t) == 1 and readable(t)]
    lengths = {s for _, s in singles}
    names = {n.lower(): n for n, s in files if s in lengths}
    for n, _ in singles:
        if n.lower() in names:
            return [names[n.lower()]]
    for n, s in files:
        if s in lengths:
            return [n]
    have = {(n.lower(), s) for n, s in files}
    for t in game['targets']:
        if len(t) > 1 and readable(t) and all((n.lower(), s) in have for n, s in t):
            return [n for n, _ in t]
    return None


def news(data):
    """{folder: 'N' or 'U'} from NEWS.TXT's CRLF lines "N folder" and "U folder"; the first line for a folder counts."""
    out = {}
    for line in data.split(b'\r\n'):
        if len(line) > 2 and line[:1] in (b'N', b'U') and line[1:2] == b' ':
            out.setdefault(line[2:].decode('latin-1'), line[:1].decode())
    return out


def loader_date(data):
    """The first dd.dd.dd followed by a 0 byte in the loader's file, or None."""
    shape = b'99.99.99\0'
    for i in range(len(data) - len(shape) + 1):
        if all((c == 0x39 and 0x30 <= b <= 0x39) or (c != 0x39 and b == c) for c, b in zip(shape, data[i:i + 9])):
            return data[i:i + 8].decode()
    return None


# ---- texts cut to fit

def drop_bracket(t):
    """The text without a bracketed part at its end, such as (128K), or None if it has none to drop."""
    if t[-1:] in (')', ']'):
        i = t.rfind('(' if t[-1] == ')' else '[')
        if i > 0 and t[:i].strip():
            return t[:i].rstrip()
    return None


def cut_words(t, w):
    """The words of t that fit in w - 1 columns, without the punctuation they end in, then an ellipsis; a first word
    longer than that is cut in it."""
    head = t[:w - 1]
    if t[w - 1:w] != ' ' and ' ' in head:
        head = head[:head.rfind(' ')]
    head = head.rstrip(' :,;-/.')
    return (head or t[:w - 1]) + ELLIPSIS


def shorten(t, w):
    """t in w columns: as it is if it fits, else without its bracketed ends, else cut at a word with an ellipsis."""
    while len(t) > w:
        less = drop_bracket(t)
        if less is None:
            return cut_words(t, w)
        t = less
    return t


def list_title(game, marked=False, fav=False):
    """A title in the list: a column less with NEW's or UPDATED's mark after it, two less for a favourite (its mark
    left of where NEW's goes, with it or not)."""
    return shorten(game['title'], LIST_COLS_BARE - 2 if fav else LIST_COLS if marked else LIST_COLS_BARE)


def split_line(t, w):
    """(the first line of t's words in w columns, the rest): at the last space that fits, or w if there is none."""
    if len(t) <= w:
        return t, ''
    i = t.rfind(' ', 0, w + 1)
    if i <= 0:
        return t[:w], t[w:].lstrip(' ')
    return t[:i].rstrip(' '), t[i:].lstrip(' ')


def title_lines(game):
    """The title under the picture: two lines of PANEL_COLS at most, the second cut as shorten cuts."""
    first, rest = split_line(game['title'], PANEL_COLS)
    return [first] + ([shorten(rest, PANEL_COLS)] if rest else [])


def publisher_line(game, w=PANEL_COLS):
    """The publisher and year in w columns: whole if it fits; else without the comma before the year (", 1986");
    else with the publisher's last words dropped before it; else cut as shorten cuts."""
    p = game['publisher']
    if len(p) <= w:
        return p
    name, comma, year = p.rpartition(', ')
    if comma and year.isdigit() and len(year) <= 4:
        if len(name) + 1 + len(year) <= w:
            return name + ' ' + year
        while ' ' in name:
            name = name[:name.rfind(' ')].rstrip(' :,;-/')
            if name and len(name) + 2 + len(year) <= w:
                return name + ', ' + year
    return shorten(p, w)


def wrap_name(name, w=PANEL_COLS):
    """A file's name in lines of w: each broken before the last ( or [, or after the last space, that leaves
    something on the line; else at w."""
    out = []
    while len(name) > w:
        cut = 0
        for i in range(1, w + 1):
            if name[i] in '([' or name[i - 1] == ' ':
                cut = i
        cut = cut or w
        out.append(name[:cut].rstrip(' '))
        name = name[cut:]
    return out + [name]


def missing(game, files):
    """The files a game not ready still needs: of the targets the loader reads, the one with the fewest not found
    (the first of them on a tie), as ready finds them: a target of one file by a file of a listed length, a set's
    files each by name, without regard to case, and length. None read: the first target, all of it."""
    singles = {t[0][1] for t in game['targets'] if len(t) == 1 and readable(t)}
    single_found = any(size in singles for _, size in files)
    have = {(n.lower(), s) for n, s in files}
    best = None
    for t in game['targets']:
        if not readable(t):
            continue
        if len(t) == 1:
            miss = [] if single_found else list(t)
        else:
            miss = [f for f in t if (f[0].lower(), f[1]) not in have]
        if best is None or len(miss) < len(best):
            best = miss
    if best is None:
        best = list(game['targets'][0]) if game['targets'] else []
    return best


def needs_lines(game, files=()):
    """What a game not ready needs: "needs:", then each file missing() gives, wrapped. files: (name, length) of each
    file in its folder."""
    out = ['needs:']
    for n, _ in missing(game, files):
        out += wrap_name(n)
    return out


# ---- favourites, recently played, the view (c:/nxc/_games/FAVS.TXT and RECENT.TXT; launch_det.asm)

FAVS_NAME, RECENT_NAME = 'nxc/_games/FAVS.TXT', 'nxc/_games/RECENT.TXT'
FAVS_MAGIC, RECENT_MAGIC = b'NXC favourites 1', b'NXC recent 1'
RECENT_MAX = 10
D_LINE_MAX = 255                    # a line's bytes kept
VIEWS = ('ready', 'all', 'favs', 'recent')          # 0 steps through them, in this order


def game_key(game):
    """A game as the two files name it: its folder and its patch, a tab between."""
    return '%s\t%s' % (game['folder'], game['name'])


def read_list(data, magic, games, recent=False):
    """FAVS.TXT or RECENT.TXT as the launcher reads it: lines ended by LF, every CR left out, the first D_LINE_MAX
    bytes of each kept; the first its magic, else none. RECENT.TXT's second line the view it keeps ("view N", N 0 to
    3; another N, view 0), and if it is not "view " at all, no games either. Then [game index] of the lines naming a
    game GAMES.TXT has (a line naming none, or a game twice, passed over; RECENT_MAX at most for RECENT.TXT). A patch
    no longer there by that name: the one game of its folder, if the folder has one only (an update may rename a patch,
    never its folder). Not there: none, view 0."""
    if data is None:
        return [], 0
    lines = data.split(b'\n')
    if lines[-1] == b'':
        lines.pop()                                     # (after the last LF: no line)
    lines = [l.replace(b'\r', b'')[:D_LINE_MAX] for l in lines]
    if not lines or lines[0] != magic:
        return [], 0
    view, rest = 0, lines[1:]
    if recent:
        if not rest or rest[0][:5] != b'view ':
            return [], 0
        if rest[0][5:] in (b'0', b'1', b'2', b'3'):
            view = int(rest[0][5:])
        rest = rest[1:]
    keys = {game_key(g).encode('latin-1'): i for i, g in enumerate(games)}
    alone = {}
    for i, g in enumerate(games):
        f = g['folder'].encode('latin-1')
        alone[f] = None if f in alone else i
    out = []
    for line in rest:
        i = keys.get(line)
        if i is None and b'\t' in line:
            i = alone.get(line.split(b'\t')[0])
        if i is not None and i not in out:
            out.append(i)
            if recent and len(out) == RECENT_MAX:
                break
    return out, view


def favs_bytes(games, favs):
    """FAVS.TXT for the games favs (indexes), in the list's order."""
    return FAVS_MAGIC + b'\r\n' + b''.join(game_key(games[i]).encode('latin-1') + b'\r\n' for i in sorted(favs))


def recent_bytes(games, recent, view):
    """RECENT.TXT: the view, then the games recent names, newest first."""
    return (RECENT_MAGIC + b'\r\nview %d\r\n' % view +
            b''.join(game_key(games[i]).encode('latin-1') + b'\r\n' for i in recent))


def played(recent, i):
    """recent with game i started: at the top, once, at most RECENT_MAX."""
    return ([i] + [x for x in recent if x != i])[:RECENT_MAX]


def view_games(games, view, ready, favs, recent):
    """The games a view lists, as indexes: ready (those ready), all, favourites (in the list's order), recent (newest
    first)."""
    if view == 0:
        return [i for i in range(len(games)) if i in ready]
    if view == 1:
        return list(range(len(games)))
    if view == 2:
        return sorted(favs)
    return list(recent)


# ---- the patch's detail card (I) and the credits (C): lines as the launcher's info page draws them

HEAD_X, BODY_X, HELP_X = 16, 32, 48     # a heading's column, a line's, a help line's
CARD_COLS = 34                          # a line's characters from BODY_X (to column 304)
HEAD_GAP = 5                            # the rows above a heading, more than a line's 10
LIME, IVORY, DIM, RED = 0xBC, 0xFF, 0x70, 0xE8
TEXT_READ = 252                         # what the menu reads of INF1 (spec, "Text blocks")
HELP_READ, HELP_MAX = 1024, 64
NAME_MAX = 25                           # a trainer's or a toggle's name (tools/nxc.py TRAINER_NAME_MAX, SET_NAME_MAX)
FIX_LABEL, COLOURS_LABEL = 'Colour clash fix', 'Enhanced colours'
NOTHING = 'Nothing more is known of this patch.'      # (36: one line)


def printable(v):
    return ''.join(chr(c) if 32 <= c < 127 else '?' for c in v)


def wrap(text, cols=CARD_COLS):
    """text in lines of at most cols: a word that would cross the end starts the next line; a word longer than a line
    is cut at its end. Spaces between words as they were, but at a break."""
    out, line = [], ''
    for word in text.split(' '):
        while len(word) > cols:
            if line:
                out.append(line)
                line = ''
            out.append(word[:cols])
            word = word[cols:]
        if not line:
            line = word
        elif len(line) + 1 + len(word) <= cols:
            line += ' ' + word
        else:
            out.append(line)
            line = word
    if line:
        out.append(line)
    return out


def nxc_blocks(data):
    """The patch's blocks, (tag, data), as the launcher walks them: from byte 38 while a block fits in the file."""
    out, i = [], 38
    while i + 8 <= len(data):
        tag, n = data[i:i + 4], struct.unpack_from('<I', data, i + 4)[0]
        if i + 8 + n > len(data):
            break
        out.append((tag, data[i + 8:i + 8 + n]))
        i += 8 + n
    return out


def text_fields(body, limit=None):
    """key=value lines (each ended by a newline) as a dict, the first of a key taken; with limit, only lines that end
    within it."""
    if limit is not None:
        body = body[:limit]
    out, start = {}, 0
    while True:
        end = body.find(b'\n', start)
        if end < 0:
            return out
        k, eq, v = body[start:end].partition(b'=')
        if eq and k not in out:
            out[k] = v
        start = end + 1


def menu_names(blocks, inf_menu):
    """The patch menu's option lines as the loader names them, in its order: [(name, help key)] for the main line (none
    with INF1's main_line=none),
    the colours line, the language line and the toggles; and the trainers' names, as many as the menu shows."""
    sets2 = [(d[1], d[3], d[5:5 + d[4]]) for t, d in blocks if t == b'SET2' and len(d) >= 5]
    sets3 = [(d[1], d[3], d[5:5 + d[4]]) for t, d in blocks if t == b'SET3' and len(d) >= 5]
    big = [e for e in sets3 if e[1] == 1 and e[0] in (1, 2)]
    big = [e for e in big if e[0] == big[0][0]] if big else []
    def offered(kind):
        b = [e for e in big if e[0] == kind]
        return b if b else [e for e in sets2 if e[0] == kind and e[1] == 1]
    out = [(printable(inf_menu.get(b'fix_label', b'')[:25]) or FIX_LABEL, 'fix')]
    main = inf_menu.get(b'main_line') != b'none'                  # main_line=none: no main line (spec, INF1)
    colours = offered(1)
    if colours:
        on = printable(inf_menu.get(b'colours_on', b'')[:16]) if len(colours) == 1 else ''
        name = on or printable(inf_menu.get(b'colours_label', b'')[:16]) or COLOURS_LABEL
        out.append((name, 'colours_on' if on else 'colours'))
    if offered(2):
        out.append(('Language', 'language'))
    toggles = [e for e in sets2 if e[0] in (3, 4) and e[1] == 1][:5]
    out += [(printable(e[2][:NAME_MAX]), 'toggle_%d' % (n + 1)) for n, e in enumerate(toggles)]
    trainers = [printable(d[2:2 + d[1]][:NAME_MAX]) for t, d in blocks if t == b'TRN1' and len(d) >= 3]
    out = out if main else out[1:]
    return out, trainers[:min(8, 10 - len(out))]                 # as nxc.py menu_lines


def detail_lines(data, game, ready):
    """The detail card of a game's patch (data: its .nxc, or None if it cannot be read), as (column, colour, gap,
    text) lines: title; publisher and version; who made it and its date (the newest of PRF1's *_when); the game file
    and whether it is ready; what it changes; the options and cheats as its menu names them, each with its help; how
    it was tested; its changes, newest first; its credits."""
    out = [(HEAD_X, LIME, 0, game['title'][:36])]
    pub, ver = game['publisher'], ('v' + game['version']) if game['version'] else ''
    room = 36 - len(ver) - (1 if ver else 0)
    out.append((HEAD_X, IVORY, 0, pub[:room].ljust(room) + (' ' + ver if ver else '')))
    blocks = nxc_blocks(data) if data else []
    inf = dict(blocks).get(b'INF1', b'')
    fields, menu = text_fields(inf), text_fields(inf, TEXT_READ)
    prf = text_fields(dict(blocks).get(b'PRF1', b''))
    dates = [v[:10] for k, v in prf.items() if k.endswith(b'_when') and len(v) >= 10]
    date = printable(max(dates)) if dates else ''
    who = printable(fields.get(b'patch_by', b'')[:24])
    line = ('Patch: ' + who) if who else ''
    line = line[:36 - len(date) - 1] if date else line
    if line or date:
        out.append((HEAD_X, IVORY, 0, line.ljust(36 - len(date)) + date if date else line))
    if not blocks:
        out.append((HEAD_X, IVORY, HEAD_GAP, NOTHING))
        return out
    out.append((HEAD_X, LIME, HEAD_GAP, 'Game file'))
    for name, _ in (game['targets'][0] if game['targets'] else []):
        out += [(BODY_X, IVORY, 0, x) for x in wrap(printable(name.encode('latin-1')))]
    out.append((BODY_X, LIME, 0, 'Ready to play') if ready else (BODY_X, RED, 0, 'Game needed'))
    def section(title, text):
        if text:
            out.append((HEAD_X, LIME, HEAD_GAP, title))
            out.extend((BODY_X, IVORY, 0, x) for x in wrap(printable(text)))
    section('What it changes', fields.get(b'notes', b''))
    helps = text_fields(dict(blocks).get(b'HLP1', b''), HELP_READ)
    options, trainers = menu_names(blocks, menu)
    def with_help(name, key):
        out.append((BODY_X, IVORY, 0, name))
        h = printable(helps.get(key.encode(), b'')[:HELP_MAX])
        out.extend((HELP_X, DIM, 0, x.rstrip()) for x in (h[:32], h[32:]) if x.strip())
    out.append((HEAD_X, LIME, HEAD_GAP, 'Options'))
    for name, key in options:
        with_help(name, key)
    if trainers:
        out.append((HEAD_X, LIME, HEAD_GAP, 'Cheats'))
        for n, name in enumerate(trainers):
            with_help('%d %s' % (n + 1, name), 'trainer_%d' % (n + 1))
    section('Tested', fields.get(b'tested', b''))
    changes = [c for c in fields.get(b'changes', b'').split(b' | ') if c]
    if changes:
        out.append((HEAD_X, LIME, HEAD_GAP, 'Changes'))
        for c in reversed(changes):
            out.extend((BODY_X, IVORY, 0, x) for x in wrap(printable(c)))
    credit = fields.get(b'credit', b'')
    colours_by = printable(fields.get(b'colours_by', b'')[:24])
    if who or colours_by or credit:
        out.append((HEAD_X, LIME, HEAD_GAP, 'Credits'))
        if who:
            out.append((BODY_X, IVORY, 0, 'Patch: ' + who))
        if colours_by:
            out.append((BODY_X, IVORY, 0, 'Colours: ' + colours_by))
        out.extend((BODY_X, IVORY, 0, x) for x in wrap(printable(credit)))
    return out


# ---- the scan's cache, c:/nxc/LAUNCH.DAT

CACHE_MAGIC = b'NXCLDAT2'           # its format, version 2: each game's line with its state
CACHE_NAME = 'nxc/LAUNCH.DAT'


def sum32(data, a=0, b=0):
    """The launcher's checksum: two 16-bit sums, a of the bytes and b of a after each, as b << 16 | a."""
    for x in data:
        a = (a + x) & 0xFFFF
        b = (b + a) & 0xFFFF
    return b << 16 | a


def games_key(data):
    """GAMES.TXT's part of the key: its length and the checksum of all of it (the launcher reads it all anyway, and
    a change anywhere in it may be a game's)."""
    return len(data), sum32(data)


def folders_key(names):
    """c:/nxc's part: how many folders it has, and the checksum of their names, in its own order, each with a 0 after it
    (not . and .., nor any other starting with a dot, nor nxc's own starting with _: _games, and _cache, the loader's
    build cache, which comes and goes). Files do not count, so that LAUNCH.DAT or NEWS.TXT coming or going changes
    nothing."""
    names = [n for n in names if not n.startswith(('.', '_'))]
    return len(names), sum32(b''.join(n.encode('latin-1') + b'\0' for n in names))


def state_of(game, files):
    """A game's state as the launcher keeps it: (ready, target, files missing as bits) for files (name, length) in
    its folder; the target is the one missing() names, its bits (a target of one file always its one bit), or 0 and
    all bits with none the loader reads."""
    have = {(n.lower(), s) for n, s in files}
    best, target, mask = 255, 0, 0xFF
    for i, t in enumerate(game['targets'][:32]):
        if not readable(t):
            continue
        bits = 1 if len(t) == 1 else sum(1 << k for k, (n, s) in enumerate(t) if (n.lower(), s) not in have)
        if bin(bits).count('1') < best:
            best, target, mask = bin(bits).count('1'), i, bits
    return int(ready(game, files)), target, mask


def cache_bytes(gkey, fkey, states, lines):
    """LAUNCH.DAT: the magic, GAMES.TXT's length and checksum, the folders' count and checksum, the games' count, each
    game's state (flags, bit 0 ready; target; missing bits) and its line's checksum (read_games, 'line'), then the
    checksum of all before it. Little-endian."""
    body = CACHE_MAGIC + struct.pack('<IIHIH', gkey[0], gkey[1], fkey[0], fkey[1], len(states))
    body += b''.join(struct.pack('<BBBI', *s, line) for s, line in zip(states, lines, strict=True))
    return body + struct.pack('<I', sum32(body))


def cache_games(data):
    """What LAUNCH.DAT holds, if it is whole: (GAMES.TXT's part of its key, the folders' part, [(state, line)])."""
    if data is None or len(data) < 28 or data[:8] != CACHE_MAGIC:
        return None
    if struct.unpack_from('<I', data, len(data) - 4)[0] != sum32(data[:-4]):
        return None
    g_len, g_hash, f_count, f_hash, n = struct.unpack_from('<IIHIH', data, 8)
    if len(data) != 28 + 7 * n:
        return None
    games = [struct.unpack_from('<BBBI', data, 24 + 7 * i) for i in range(n)]
    return (g_len, g_hash), (f_count, f_hash), [(g[:3], g[3]) for g in games]


def read_cache(data, gkey, fkey, lines):
    """The states LAUNCH.DAT gives the list's games (their lines' checksums in lines), None for one whose folder is
    looked at before the list is shown. Its key this card's (GAMES.TXT and c:/nxc's folders as they are now): every
    game's. Another GAMES.TXT, as after an update: those of the games whose lines are as they were, taken in the order
    of the list before, each from after the last one found. The same GAMES.TXT with other folders, or a file that is
    not whole: no game's."""
    held = cache_games(data)
    if held is None or (held[0] == tuple(gkey) and held[1] != tuple(fkey)):
        return [None] * len(lines)
    out, at = [None] * len(lines), 0
    for state, line in held[2]:
        if line in lines[at:]:
            at = lines.index(line, at) + 1
            out[at - 1] = state
    return out


def open_states(games, cached, folders):
    """(shown, after): the states the list opens with, and those once the launcher has looked at every folder again
    in its own time. cached: read_cache's answer; folders: {folder: [(name, length)]} as the card is now. The list
    waits for the scan of the games the cache does not have."""
    now = [state_of(g, folders.get(g['folder'], [])) for g in games]
    return [n if c is None else c for c, n in zip(cached, now, strict=True)], now


def enter_plays(game, files):
    """ENTER hands the game over only if its folder, looked at again then, has it: a game file gone since the cache
    was written is caught."""
    return ready(game, files)


# ---- the picture

ULA_LEVEL = (0, 5, 7)           # a channel off, on, on and bright, in Layer 2's three bits
WEIGHTS = (((0, 5), (1, 3)), ((1, 2), (2, 5), (3, 1)), ((3, 4), (4, 4)), ((4, 1), (5, 5), (6, 2)), ((6, 3), (7, 5)))


def picture(screen):
    """A ULA screen (6,912 bytes, the bitmap then the attributes) as 120 rows of 160 bytes in RGB332: each 8x8 cell
    becomes 5x5 pixels, each the box filter of the 1.6 x 1.6 pixels it covers (weights in fifths, 64 a pixel), each
    channel (paper x (64 - N) + ink x N + 32) >> 6, where N is how much of it is ink, the ULA's colours 0, 5 and 7
    (bright) in each channel; blue keeps its top two bits."""
    rows = [bytearray(160) for _ in range(120)]
    for cy in range(24):
        for cx in range(32):
            a = screen[6144 + cy * 32 + cx]
            bright = 2 if a & 0x40 else 1
            ink = [bright if a >> bit & 1 else 0 for bit in (1, 2, 0)]            # red, green, blue
            paper = [bright if a >> (bit + 3) & 1 else 0 for bit in (1, 2, 0)]
            cell = [screen[((cy & 0x18) << 8) | (r << 8) | ((cy & 7) << 5) | cx] for r in range(8)]
            for ky in range(5):
                for kx in range(5):
                    n = sum(wy * wx for r, wy in WEIGHTS[ky] for i, wx in WEIGHTS[kx] if cell[r] >> (7 - i) & 1)
                    c = [(ULA_LEVEL[p] * (64 - n) + ULA_LEVEL[k] * n + 32) >> 6 for p, k in zip(paper, ink)]
                    rows[cy * 5 + ky][cx * 5 + kx] = c[0] << 5 | c[1] << 2 | c[2] >> 1
    return [bytes(r) for r in rows]


def picture_colours():
    """Every colour a picture can be drawn in: each blend of two of a cell's ULA colours, ink over paper, by any
    amount N of 64."""
    out = set()
    for bright in (1, 2):
        for ink in range(8):
            for paper in range(8):
                k = [bright if ink >> bit & 1 else 0 for bit in (1, 2, 0)]
                p = [bright if paper >> bit & 1 else 0 for bit in (1, 2, 0)]
                for n in range(65):
                    c = [(ULA_LEVEL[a] * (64 - n) + ULA_LEVEL[b] * n + 32) >> 6 for a, b in zip(p, k)]
                    out.add(c[0] << 5 | c[1] << 2 | c[2] >> 1)
    return sorted(out)


# ---- the panel's motion and cards (the video round)

# The tape-style reveal: a ULA screen loads its bitmap a pixel line at a time, the thirds in turn, in each the first
# line of its eight character rows, then the second, and so on; then its attributes, a character row at a time. In
# the panel the bitmap comes in two colours first (black ink on white paper, a screen just cleared), each of a cell's
# five rows of pixels once the last of the lines it is made of has come, with loading stripes in the rows still to
# come; then each character row in its own colours. A cursor that moved again within RAPID frames gets its picture
# in its own colours at once, RAPID_ROWS character rows a frame.
TWO_COLOUR = 0x38               # white paper, black ink
ROW_DONE = {1: 0, 3: 1, 4: 2, 6: 3, 7: 4}   # a cell's pixel line: the row of its five that it completes
PILOT_FRAMES = 10               # red and cyan stripes first, over the whole picture
LINES_A_FRAME = 4               # pixel lines loaded a frame (192 in all)
ATTR_ROWS_A_FRAME = 1           # character rows coloured a frame (24 in all)
RAPID = 25                      # frames between two moves that make them rapid
RAPID_ROWS = 6
STRIPE_PILOT = (0xA0, 0x16)     # red, cyan (the ULA's, as RGB332)
STRIPE_DATA = (0x02, 0xB4)      # blue, yellow


def load_order():
    """The bitmap's pixel lines in the order a tape loads them: (character row, line in it)."""
    return [(third * 8 + r, line) for third in range(3) for line in range(8) for r in range(8)]


def rows_done(lines):
    """The picture's rows (0-119) that the first `lines` pixel lines of load_order complete."""
    return {row * 5 + ROW_DONE[line] for row, line in load_order()[:lines] if line in ROW_DONE}


def two_colour(screen):
    """The picture in two colours, as the bitmap shows before its attributes come."""
    return picture(bytes(screen[:6144]) + bytes([TWO_COLOUR]) * 768)


def reveal_frames():
    """Frames the reveal takes, from its start to the last character row coloured."""
    return PILOT_FRAMES + -(-192 // LINES_A_FRAME) + -(-24 // ATTR_ROWS_A_FRAME)


# The card in the frame for a game with no picture: its initial four times the font's size, its title and publisher
# beside it, a rule, then what it says: "Game needed" and the files the game still needs (missing()), wrapped, or
# "Ready to play" (a game that is there with no loading screen), or "Checking picture" while a long keyed check runs.
CARD_COLS = 13                  # the title and publisher beside the initial
CARD_FILE_COLS = 18             # a file's name under "Game needed"
CARD_FILE_ROWS = 6
INITIAL_SCALE = 4
CARD_SAYS = {'needed': ('Game needed', 'red'), 'ready': ('Ready to play', 'lime'),
             'checking': ('Checking picture', 'ivory')}


def initial(title):
    """The card's big letter: the title's first letter or digit, in capitals; ? with none."""
    for c in title:
        if c.isascii() and c.isalnum():
            return c.upper()
    return '?'


def card(game, says, files=()):
    """The card's texts: (x, y, colour, text), x and y from the picture's top left, and its initial's (x, y, char)."""
    first, rest = split_line(game['title'], CARD_COLS)
    out = [(44, 7, 'ivory', first)]
    if rest:
        out.append((44, 16, 'ivory', shorten(rest, CARD_COLS)))
    out.append((44, 28, 'dim', publisher_line(game, CARD_COLS)))
    text, colour = CARD_SAYS[says]
    out.append((6, 50, colour, text))
    if says == 'needed':
        lines = [l for name, _ in missing(game, files) for l in wrap_name(name, CARD_FILE_COLS)][:CARD_FILE_ROWS]
        out += [(6, 62 + 9 * k, 'ivory', l) for k, l in enumerate(lines)]
    return (6, 6, initial(game['title'])), out


def big_glyph(columns, scale=INITIAL_SCALE):
    """A font glyph (8 column bytes, bit 0 the top) as rows of booleans, each pixel scale x scale."""
    return [[bool(columns[x // scale] >> (y // scale) & 1) for x in range(8 * scale)] for y in range(8 * scale)]


# The counts the panel ticks up when the launcher opens, one after another, before the first game's picture.
COUNT_FRAMES = 20               # each count, from 0
COUNT_HOLD = 50                 # then held
COUNT_LABELS = (('games', ''), ('patches', ''), ('Enhanced', 'colours'), ('cheats', ''))


def catalogue(games):
    """(games, patches, patches with Enhanced colours, cheats) of GAMES.TXT: its folders (not those of _), its
    patches, those with the E badge, and every patch's trainers added up."""
    games = [g for g in games if not g['folder'].startswith('_')]
    cheats = sum(int(g['trainers']) for g in games if g['trainers'].isdigit())
    return len({g['folder'] for g in games}), len(games), sum('E' in g['badges'] for g in games), min(cheats, 65535)


def count_at(value, frame):
    """A count as it shows `frame` frames into its tick up."""
    return value if frame >= COUNT_FRAMES else value * frame // COUNT_FRAMES


# NEW and UPDATED glow: palette entries of their own, which no picture makes, each stepped through a ramp of 9-bit
# colours (RGB333), up and down, a step every GLOW_FRAMES frames.
G_NEW, G_UPD = 0xB9, 0xF9
GLOW_FRAMES = 4
GLOW_NEW = ((5, 7, 0), (5, 7, 0), (5, 7, 1), (6, 7, 1), (6, 7, 2), (6, 7, 3), (7, 7, 3), (7, 7, 4))
GLOW_UPD = ((5, 5, 4), (5, 5, 4), (6, 6, 4), (6, 6, 5), (7, 7, 5), (7, 7, 6), (7, 7, 6), (7, 7, 7))


def glow(frame):
    """(NEW's colour, UPDATED's) at a frame, as RGB333."""
    k = frame // GLOW_FRAMES & 15
    k = k if k < 8 else 15 - k
    return GLOW_NEW[k], GLOW_UPD[k]


# The Fogjaw ident on start: the logo twice its size with GAMES under it, a ring round it where loading stripes run
# for a moment (red and cyan, then blue and yellow), IDENT_FRAMES in all; any key skips it. It runs while the
# launcher reads GAMES.TXT, and alongside a first scan; a cached open waits for its end.
IDENT_FRAMES = 100
IDENT_PILOT = (8, 28)           # frames of each kind of stripe
IDENT_DATA = (28, 48)
IDENT_ART = (108, 36, 104, 88)  # the logo (drawn at its own size, 104 wide) and GAMES: x, y, width, height
IDENT_RING = 10


def rgb(index):
    """An RGB332 index as the Next shows it with its default palette (the ninth bit the OR of blue's two), but for
    0xFF, which the launcher makes ivory (7, 7, 6), the colour of its text."""
    r, g, b2 = index >> 5, index >> 2 & 7, index & 3
    b = 6 if index == 0xFF else b2 << 1 | (b2 != 0)
    return tuple(v * 255 // 7 for v in (r, g, b))


def main(argv):
    if len(argv) == 3 and argv[0] == 'preview':
        from PIL import Image
        rows = picture(open(argv[1], 'rb').read()[:6912])
        im = Image.new('RGB', (160, 120))
        im.putdata([rgb(v) for row in rows for v in row])
        im.resize((640, 480), Image.NEAREST).save(argv[2])
        return 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
