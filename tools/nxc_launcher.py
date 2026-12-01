#!/usr/bin/env python3
"""The NXC Games launcher's rules, as firmware/nxc.asm (c:/dot/NXC, `.nxc`) follows them on the Next: the reference
its tests compare it with. Python 3 and its standard library only.

- nxcgame_bas: the hand-off file it writes on ENTER, c:/tmp/nxcgame.bas, for the main menu's item to MERGE;
- read_games: nxc/_games/GAMES.TXT (tools/make_release.py, games_index) as the launcher reads it;
- ready: whether a game's files are in its folder, by name and length alone, as the loader would find them;
- news: c:/nxc/NEWS.TXT's marks; loader_date: the date in c:/dot/NEXCLASH;
- list_title, title_lines, publisher_line, needs_lines: how its texts are cut to fit;
- picture: a ULA screen box-filtered to 160 x 120 in Layer 2's colours (RGB332), byte for byte as the launcher does.

    python3 tools/nxc_launcher.py preview SCREEN.scr OUT.png     the picture a screen gives, four times the size
"""
import struct, sys

GAMES_MAGIC = 'NXC games 1'
FIELDS = ('title', 'folder', 'name', 'publisher', 'version', 'screen', 'badges', 'trainers', 'accepts')
LINE_MAX = 1023                 # a longer line of GAMES.TXT is skipped
GAMES_MAX = 400
LIST_COLS = 16                  # a title in the list with a NEW or UPDATED mark after it
LIST_COLS_BARE = 17             # and without one
PANEL_COLS = 20                 # a line under the picture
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
    length). None if it is not a games list of this version. A line of other than nine fields, or longer than
    LINE_MAX, is skipped; at most GAMES_MAX are read."""
    lines = data.split(b'\r\n')
    if lines[0] != GAMES_MAGIC.encode():
        return None
    out = []
    for line in lines[1:]:
        parts = line.split(b'\t')
        if len(line) > LINE_MAX or len(parts) != len(FIELDS):
            continue
        g = dict(zip(FIELDS, (p.decode('latin-1') for p in parts)))
        g['targets'] = [[(f.rsplit('*', 1)[0], int(f.rsplit('*', 1)[1])) for f in t.split(';')]
                        for t in g['accepts'].split('|') if t]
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


def list_title(game, marked=False):
    return shorten(game['title'], LIST_COLS if marked else LIST_COLS_BARE)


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


def publisher_line(game):
    """The publisher and year in PANEL_COLS: whole if it fits; else without the comma before the year (", 1986");
    else with the publisher's last words dropped before it; else cut as shorten cuts."""
    p = game['publisher']
    if len(p) <= PANEL_COLS:
        return p
    name, comma, year = p.rpartition(', ')
    if comma and year.isdigit() and len(year) <= 4:
        if len(name) + 1 + len(year) <= PANEL_COLS:
            return name + ' ' + year
        while ' ' in name:
            name = name[:name.rfind(' ')].rstrip(' :,;-/')
            if name and len(name) + 2 + len(year) <= PANEL_COLS:
                return name + ', ' + year
    return shorten(p, PANEL_COLS)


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
