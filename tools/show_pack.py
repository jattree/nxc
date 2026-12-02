#!/usr/bin/env python3
"""The NXC Games launcher's show pack: gameplay reels, clash wipes and cards for the preview panel, as files on the card
in c:/nxc/_games/: SHOW.IDX, and a file for each game's clips in SHOW/<letter>/ (spec/SHOW-FORMAT.md). This is the encoder, the
packer and the reference decoder the launcher's Z80 player is checked against. Python 3 and its standard library only
(zx0 compression, when asked for, uses the compressor nxc.py uses: NXC_ZX0_DIR).

    show_pack.py encode SOURCE_DIR... [-o show/] [--zx0] [--rate auto|25|12.5] [--budget KIB]
    show_pack.py pack --games GAMES.TXT -o OUT_DIR [--show show/]
    show_pack.py check|info DIR [--games GAMES.TXT]
    show_pack.py decode DIR --row N -o PNG_DIR [--scale 2]     (every frame of a game's clips, as the launcher shows them)

Two steps. `encode` turns a SOURCE_DIR, one entry's rendered frames as tools/show_capture.py writes them (show.json and
0000.png, 0001.png and so on, nothing else), into a clip file in the repository's show/ folder. `pack`, which
make_release.py runs for every release, puts the clips of the games GAMES.TXT lists into SHOW.IDX and SHOW/. Only
rendered frames are taken: pixels in the Next's colours and a few named fields. Game files, snapshots, recordings and
memory dumps are refused by name and by content, and nothing from a source reaches a clip but the pixels, re-encoded.
"""
import argparse, json, os, re, struct, sys, zlib

HERE = os.path.dirname(os.path.abspath(__file__))

IDX_MAGIC, FILE_MAGIC, CLIP_MAGIC, VERSION = b'NXSH', b'NXSP', b'NXSC', 1
IDX_HEADER, ENTRY_SIZE, FILE_HEADER, CLIP_HEADER = 32, 48, 16, 32
BUDGET = 64 * 1024                          # bytes a second a reel may read at 25 fps, else it is made 12.5
PANEL_W, PANEL_H = 160, 120                 # the launcher's picture (firmware/launch_view.asm PIC_W, PIC_H)
RECORD_MAX = 8192                           # a record, its header too, fits one 8K media page
DECODED_MAX = 8192                          # and a zx0 record's decoded payload another
REC_HEAD = 5                                # size (2), flags (1), check (2)
NO_ENTRY = 0xFFFF
END = 0xFF                                  # after a frame's last column
SPAN_MAX = 127

TYPES = {'reel': 1, 'wipe': 2, 'card': 3, 'wipe_reel': 4}
TYPE_NAMES = {v: k for k, v in TYPES.items()}
BUILDS = {'default': 0, 'enhanced': 1, 'original': 2, 'both': 3}
E_LOOPS, E_ZX0, E_PALETTE = 1, 2, 4         # entry flags
R_KEY, R_ZX0, R_LOOP, R_MORE = 1, 2, 4, 8   # record flags
P_ZX0 = 1                                   # pack flags: some record is zx0
TRANSPARENT = 0x05                          # the launcher's transparent index (launch_ui.asm L_CLEAR): never a pixel
TRANSPARENT_TO = 0x01                       # what a pixel of that colour becomes (0, 0, 1: the nearest it can show)
NEXT_LEVELS = (0, 36, 72, 109, 145, 182, 218, 255)   # a 3-bit channel as 8 bits, as OverSpec and the Next show it

SOURCE_KEYS = {'folder': str, 'patch': str, 'type': str, 'build': str, 'fps': int, 'frames': int, 'width': int,
               'height': int, 'x': int, 'y': int, 'rate': (int, float, str), 'origin': str, 'note': str,
               'loops': bool}
GAME_EXTENSIONS = ('.z80', '.sna', '.szx', '.slt', '.tap', '.tzx', '.pzx', '.csw', '.rzx', '.nex', '.nxc', '.snx',
                   '.scr', '.bin', '.rom', '.dsk', '.trd', '.scl', '.mgt', '.img', '.mdr', '.sav', '.jns', '.dck',
                   '.mem', '.dump', '.raw', '.zip', '.gz', '.7z', '.rar')
GAME_SIGNATURES = (b'RZX!', b'NXC1', b'Next', b'ZXTape!', b'ZXST', b'MV - CPC', b'EXTENDED', b'PK\x03\x04',
                   b'\x1f\x8b', b'NXSH', b'NXSP', b'NXSC')


class Wrong(Exception):
    pass


# ---- the launcher's checksum (tools/nxc_launcher.py sum32) and the catalogue

def sum32(data, a=0, b=0):
    """Two 16-bit sums, a of the bytes and b of a after each, as b << 16 | a (the launcher's, LAUNCH.DAT's)."""
    for x in data:
        a = (a + x) & 0xFFFF
        b = (b + a) & 0xFFFF
    return b << 16 | a


def check16(data):
    """A record's check: sum32's two halves XORed."""
    s = sum32(data)
    return (s ^ (s >> 16)) & 0xFFFF


def catalogue(games_txt):
    """GAMES.TXT (make_release.py games_index) -> {(folder, patch): row}, rows from 0 after the version line."""
    lines = games_txt.split(b'\r\n')
    if not lines or lines[0] != b'NXC games 1':
        raise Wrong('GAMES.TXT is not "NXC games 1"')
    rows = {}
    for i, line in enumerate(x for x in lines[1:] if x):
        f = line.decode('ascii').split('\t')
        rows[(f[1], f[2])] = i
    return rows


# ---- colours: the launcher's Layer 2 palette is index = RGB332 (launch_ui.asm), so a pixel is its colour

def index_of(rgb):
    """An RGB colour (8 bits a channel) -> the launcher's palette index: RGB332, its transparent index moved off."""
    r, g, b = rgb[:3]
    i = (r >> 5) << 5 | (g >> 5) << 2 | b >> 6
    return TRANSPARENT_TO if i == TRANSPARENT else i


def rgb_of(i):
    """A palette index -> the colour the launcher shows for it (blue's low bit as the Next's own palette; 0xFF ivory)."""
    if i == 0xFF:
        return (255, 255, 218)
    b3 = (i & 3) << 1 | (1 if i & 3 else 0)
    return NEXT_LEVELS[i >> 5], NEXT_LEVELS[(i >> 2) & 7], NEXT_LEVELS[b3]


# ---- PNG, 8-bit and not interlaced: what the capture writes and the decoder shows

def read_png(path):
    """-> (width, height, list of (r, g, b) rows of pixels as bytes, 3 a pixel). Refuses anything else."""
    with open(path, 'rb') as f:
        data = f.read()
    if data[:8] != b'\x89PNG\r\n\x1a\n':
        raise Wrong('%s is not a PNG' % path)
    i, idat, plte, ihdr = 8, b'', None, None
    while i + 8 <= len(data):
        n, kind = struct.unpack_from('>I4s', data, i)
        body = data[i + 8:i + 8 + n]
        if kind == b'IHDR':
            ihdr = struct.unpack('>IIBBBBB', body)
        elif kind == b'PLTE':
            plte = body
        elif kind == b'IDAT':
            idat += body
        elif kind == b'IEND':
            break
        i += 12 + n
    if not ihdr:
        raise Wrong('%s has no header' % path)
    w, h, depth, ctype, _, _, interlace = ihdr
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(ctype)
    if depth != 8 or interlace or channels is None or (ctype == 3 and plte is None):
        raise Wrong('%s: only 8-bit, not interlaced' % path)
    raw, stride = zlib.decompress(idat), w * channels
    rows, prev = [], bytearray(stride)
    for y in range(h):
        f, line = raw[y * (stride + 1)], bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        for x in range(stride):
            a = line[x - channels] if x >= channels else 0
            b, c = prev[x], prev[x - channels] if x >= channels else 0
            if f == 1:
                line[x] = (line[x] + a) & 255
            elif f == 2:
                line[x] = (line[x] + b) & 255
            elif f == 3:
                line[x] = (line[x] + (a + b) // 2) & 255
            elif f == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                line[x] = (line[x] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
            elif f:
                raise Wrong('%s: bad filter' % path)
        prev = line
        if ctype == 2:
            rows.append(bytes(line))
        elif ctype == 6:
            if any(line[x] != 255 for x in range(3, stride, 4)):
                raise Wrong('%s: a pixel is see-through' % path)
            rows.append(bytes(v for x, v in enumerate(line) if x % 4 != 3))
        elif ctype == 3:
            rows.append(b''.join(plte[3 * v:3 * v + 3] for v in line))
        else:
            g = line[::channels]
            rows.append(bytes(v for x in g for v in (x, x, x)))
    return w, h, rows


def write_png(path, w, h, rgb_rows, scale=1):
    """Write an RGB PNG of rows of (r, g, b) bytes, each pixel scale x scale."""
    out = bytearray()
    for row in rgb_rows:
        line = b''.join(row[3 * x:3 * x + 3] * scale for x in range(w))
        out += (b'\0' + line) * scale
    def chunk(kind, body):
        return struct.pack('>I', len(body)) + kind + body + struct.pack('>I', zlib.crc32(kind + body))
    png = b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w * scale, h * scale, 8, 2, 0, 0, 0))
    png += chunk(b'IDAT', zlib.compress(bytes(out), 9)) + chunk(b'IEND', b'')
    with open(path, 'wb') as f:
        f.write(png)


def frame_of_png(path, w, h):
    """A source PNG -> its frame: w*h palette indices, row by row. Every pixel must be a colour the Next makes."""
    pw, ph, rows = read_png(path)
    if (pw, ph) != (w, h):
        raise Wrong('%s is %dx%d, not %dx%d' % (path, pw, ph, w, h))
    levels = set(NEXT_LEVELS)
    out = bytearray()
    for row in rows:
        for x in range(0, len(row), 3):
            px = row[x:x + 3]
            if px[0] not in levels or px[1] not in levels or px[2] not in levels:
                raise Wrong('%s: %r is not a colour the Next shows' % (path, tuple(px)))
            out.append(index_of(px))
    return bytes(out)


def png_of_frame(path, frame, w, h, scale=1):
    write_png(path, w, h, [b''.join(bytes(rgb_of(frame[y * w + x])) for x in range(w)) for y in range(h)], scale)


# ---- the encoder: frames as column records (the launcher's Layer 2 is a column at a time)

def columns(frame, w, h):
    """Row-major w*h -> list of w columns, each h bytes."""
    return [bytes(frame[y * w + x] for y in range(h)) for x in range(w)]


def spans_of(run, y0):
    """Pixels from line y0 -> spans [(y, data, fill)]: equal stretches of 4 or more as fills, the rest copies."""
    out, i, n = [], 0, len(run)
    copy_start = 0
    while i < n:
        j = i
        while j < n and run[j] == run[i]:
            j += 1
        if j - i >= 4:
            if copy_start < i:
                out.append((y0 + copy_start, run[copy_start:i], False))
            out.append((y0 + i, run[i:j], True))
            copy_start = j
        i = j
    if copy_start < n:
        out.append((y0 + copy_start, run[copy_start:n], False))
    split = []
    for y, data, fill in out:                    # at most SPAN_MAX pixels a span
        for k in range(0, len(data), SPAN_MAX):
            split.append((y + k, data[k:k + SPAN_MAX], fill))
    return split


GAP = 2                                          # unchanged pixels between two changed ones sent again rather than a span


def column_spans(old, new):
    """The spans that turn column old into new (old None: all of it)."""
    h = len(new)
    if old is None:
        return spans_of(new, 0)
    out, y = [], 0
    while y < h:
        if old[y] == new[y]:
            y += 1
            continue
        start, end, gap = y, y + 1, 0
        y += 1
        while y < h:
            if old[y] != new[y]:
                end, gap = y + 1, 0
            else:
                gap += 1
                if gap > GAP:
                    break
            y += 1
        out.extend(spans_of(new[start:end], start))
        y = end
    return out


def column_bytes(x, spans):
    out = bytearray((x, len(spans)))
    for y, data, fill in spans:
        out += bytes((y, 0x80 | len(data), data[0])) if fill else bytes((y, len(data))) + data
    return bytes(out)


def frame_columns(old_cols, new_cols):
    """[(x, column record)] for the columns that change (old_cols None: every column, a key frame)."""
    out = []
    for x, col in enumerate(new_cols):
        spans = column_spans(None if old_cols is None else old_cols[x], col)
        if spans:
            out.append((x, column_bytes(x, spans)))
    return out


def zx0_pack(data):
    sys.path.insert(0, HERE)
    import nxc
    return nxc.zx0(data)


def records_of(cols, flags, zx0=False):
    """A frame's column records -> its records: as many as it takes to keep each one within one media page."""
    limit = DECODED_MAX - 1 if zx0 else RECORD_MAX - REC_HEAD - 1
    groups, cur = [], bytearray()
    for _, c in cols:
        if len(cur) + len(c) > limit:
            groups.append(cur)
            cur = bytearray()
        cur += c
    groups.append(cur)
    out = []
    for i, g in enumerate(groups):
        payload, f = bytes(g) + bytes((END,)), flags | (R_MORE if i < len(groups) - 1 else 0)
        if zx0 and len(payload) > 64:
            packed = struct.pack('<H', len(payload)) + zx0_pack(payload)
            if len(packed) < len(payload) and len(packed) + REC_HEAD <= RECORD_MAX:
                payload, f = packed, f | R_ZX0
        if len(payload) + REC_HEAD > RECORD_MAX:
            raise Wrong('a record of %d bytes does not fit a page' % len(payload))
        out.append(struct.pack('<HBH', len(payload), f, check16(payload)) + payload)
    return out


def encode(frames, w, h, loops=True, zx0=False):
    """Frames (each w*h palette indices, row by row) -> (the entry's data, its loop offset, the largest decoded payload).
    Frame 0 is a key frame; each later frame the change from the one before; with loops, then the change from the
    last back to frame 0, after which the player goes on at the loop offset (frame 1's first record)."""
    if not frames:
        raise Wrong('no frames')
    cols = [columns(f, w, h) for f in frames]
    data, loop, largest = bytearray(), 0, 0
    for i, c in enumerate(cols):
        if i == 1:
            loop = len(data)
        recs = records_of(frame_columns(None if i == 0 else cols[i - 1], c), R_KEY if i == 0 else 0, zx0)
        for r in recs:
            data += r
    if loops and len(frames) > 1:
        for r in records_of(frame_columns(cols[-1], cols[0]), R_LOOP, zx0):
            data += r
    elif loops:
        loop = 0
    largest = max(decoded_size(r) for r in iter_records(bytes(data)))
    return bytes(data), loop, largest


# ---- the reference decoder: what the launcher's player must do, byte for byte

def iter_records(data, start=0, end=None):
    """Each record of an entry's data: (offset, flags, payload as stored)."""
    end = len(data) if end is None else end
    i = start
    while i < end:
        if i + REC_HEAD > end:
            raise Wrong('a record header runs past the entry')
        size, flags, check = struct.unpack_from('<HBH', data, i)
        if size + REC_HEAD > RECORD_MAX or i + REC_HEAD + size > end:
            raise Wrong('record at %d: %d bytes do not fit' % (i, size))
        payload = data[i + REC_HEAD:i + REC_HEAD + size]
        if check16(payload) != check:
            raise Wrong('record at %d: check fails' % i)
        if flags & ~(R_KEY | R_ZX0 | R_LOOP | R_MORE):
            raise Wrong('record at %d: unknown flags %02x' % (i, flags))
        yield i, flags, payload
        i += REC_HEAD + size


def payload_of(flags, payload):
    if not flags & R_ZX0:
        return payload
    if len(payload) < 2:
        raise Wrong('zx0 record too short')
    n = struct.unpack_from('<H', payload)[0]
    if n > DECODED_MAX:
        raise Wrong('zx0 record decodes to %d bytes' % n)
    sys.path.insert(0, HERE)
    import nxc
    try:
        out = nxc.unzx0(payload[2:], n)
    except nxc.Wrong as e:
        raise Wrong(str(e)) from None
    if len(out) != n:
        raise Wrong('zx0 record decodes to %d bytes, not %d' % (len(out), n))
    return out


def decoded_size(record):
    flags, payload = record[1], record[2]
    return struct.unpack_from('<H', payload)[0] if flags & R_ZX0 else len(payload)


def apply(canvas, payload, w, h):
    """Draw one record's columns on canvas (bytearray w*h, row by row) -> the set of pixels drawn."""
    i, drawn, last_x = 0, set(), -1
    while True:
        if i >= len(payload):
            raise Wrong('a payload ends without its end mark')
        x = payload[i]
        if x == END:
            if i != len(payload) - 1:
                raise Wrong('bytes after the end mark')
            return drawn
        if x >= w or x <= last_x:
            raise Wrong('column %d out of place' % x)
        last_x, n, i = x, payload[i + 1], i + 2
        last_y = -1
        for _ in range(n):
            y, c = payload[i], payload[i + 1]
            count = c & 0x7F
            if count == 0 or y <= last_y or y + count > h:
                raise Wrong('span %d+%d in column %d out of place' % (y, count, x))
            if c & 0x80:
                px, i = payload[i + 2:i + 3] * count, i + 3
            else:
                px, i = payload[i + 2:i + 2 + count], i + 2 + count
            if len(px) != count:
                raise Wrong('a span runs past its record')
            for k in range(count):
                canvas[(y + k) * w + x] = px[k]
                drawn.add((y + k) * w + x)
            last_y = y + count - 1


def play(data, w, h, frames, loops):
    """Decode an entry's data as the player does -> the frames it shows, then (with loops) checks that the loop
    record brings back frame 0. Returns (frames, loop offset seen)."""
    canvas, shown, drawn, key = bytearray(w * h), [], set(), None
    loop_at = None
    recs = list(iter_records(data))
    for off, flags, payload in recs:
        if flags & R_LOOP:
            if loop_at is None:
                loop_at = off
        elif loop_at is not None:
            raise Wrong('a record after the loop')
        if key is None:
            key = bool(flags & R_KEY)
            if not key:
                raise Wrong('the first frame is not a key frame')
        drawn |= apply(canvas, payload_of(flags, payload), w, h)
        if not flags & R_MORE:
            if len(shown) == 0 and len(drawn) != w * h:
                raise Wrong('the key frame leaves %d pixels undrawn' % (w * h - len(drawn)))
            if flags & R_LOOP:
                if bytes(canvas) != shown[0]:
                    raise Wrong('the loop does not bring back frame 0')
            else:
                shown.append(bytes(canvas))
            drawn = set()
    if recs and recs[-1][1] & R_MORE:
        raise Wrong('the last record says more follows')
    if len(shown) != frames:
        raise Wrong('%d frames, the index says %d' % (len(shown), frames))
    if loops and frames > 1 and loop_at is None:
        raise Wrong('no loop record')
    return shown, loop_at


# ---- clips: one entry's encoded data, kept in the repository under show/ so that every release can carry it

def clip_bytes(e):
    """A clip file (.shw): a 32-byte header, then the entry's data, as the pack will hold it."""
    data = e['data']
    return CLIP_MAGIC + struct.pack('<BBBBBBBBHBBIHHII', VERSION, e['type'], e['flags'], e['build'], e['width'],
                                    e['height'], e['x'], e['y'], e['frames'], e['period'], 0, e['loop'], e['largest'],
                                    0, len(data), sum32(data)) + data


def clip_name(patch, kind):
    return '%s.%s.shw' % (patch[:-4], kind)


def read_clip(path):
    """A clip file -> its entry fields and data, decoded in full first: Wrong unless every frame plays."""
    with open(path, 'rb') as f:
        raw = f.read()
    if len(raw) < CLIP_HEADER or raw[:4] != CLIP_MAGIC:
        raise Wrong('%s is not a clip' % path)
    (ver, kind, flags, build, w, h, x, y, frames, period, _, loop, largest, _, length, total) = struct.unpack_from(
        '<BBBBBBBBHBBIHHII', raw, 4)
    data = raw[CLIP_HEADER:]
    if ver != VERSION or kind not in TYPE_NAMES or len(data) != length or sum32(data) != total:
        raise Wrong('%s: version %d, type %d, or its data is damaged' % (path, ver, kind))
    if not (0 < w and x + w <= PANEL_W and 0 < h and y + h <= PANEL_H) or build not in BUILDS.values():
        raise Wrong('%s: %dx%d at %d,%d, build %d' % (path, w, h, x, y, build))
    if flags & ~(E_LOOPS | E_ZX0):
        raise Wrong('%s: flags %02x' % (path, flags))
    e = {'type': kind, 'flags': flags, 'build': build, 'width': w, 'height': h, 'x': x, 'y': y, 'frames': frames,
         'period': period, 'loop': loop, 'largest': largest, 'data': data}
    play(data, w, h, frames, bool(flags & E_LOOPS))
    check_loop(data, e)
    if largest != max(decoded_size(r) for r in iter_records(data)):
        raise Wrong('%s: its largest payload is not %d' % (path, largest))
    return e


def check_loop(data, e):
    """The loop offset is frame 1's first record."""
    if e['flags'] & E_LOOPS and e['frames'] > 1:
        ends = [off for off, flags, p in iter_records(data) if not flags & R_MORE]
        first = next(off for off, flags, p in iter_records(data) if off > ends[0])
        if first != e['loop']:
            raise Wrong('loop offset %d, frame 1 is at %d' % (e['loop'], first))
    elif e['loop']:
        raise Wrong('a loop offset without a loop')


def show_clips(show_dir):
    """The clips under show_dir: [(folder, patch, kind, path)]. Refuses anything there but patch folders holding
    clip files named for their patch: the release packs only these."""
    out = []
    for folder in sorted(os.listdir(show_dir), key=lambda f: (f.lower(), f)):
        top = os.path.join(show_dir, folder)
        if folder in ('README.txt', 'COVERAGE.md', 'BUILD-DIFFERENCES.md', SAME) and os.path.isfile(top):
            continue
        if not os.path.isdir(top) or os.path.islink(top):
            raise Wrong('%s: only patch folders belong in %s' % (folder, show_dir))
        for name in sorted(os.listdir(top)):
            m = re.fullmatch(r'(.+)\.(reel|wipe|card|wipe_reel)\.shw', name)
            if not m or not os.path.isfile(os.path.join(top, name)):
                raise Wrong('%s/%s is not a clip file' % (folder, name))
            out.append((folder, m.group(1) + '.nxc', m.group(2), os.path.join(top, name)))
    return out


# ---- the index and the clip files on the card

def letter_of(folder):
    """The folder a game's clip files go in under SHOW/: its patch folder's first letter, A to Z, or 0."""
    c = folder[:1].upper()
    return c if 'A' <= c <= 'Z' else '0'


def file_name(folder, patch):
    """A game's clip file's 8.3 name: 8 hex digits of the CRC-32 of "<patch folder>/<patch file>": the same from release
    to release, so an update copies it again only when one of its clips changes."""
    return '%08X' % (zlib.crc32(('%s/%s' % (folder, patch)).encode('utf-8')) & 0xFFFFFFFF)


def card_path(e):
    """Where a game's clip file goes, from the card's c:/nxc/_games/."""
    return 'SHOW/%s/%s.PAK' % (e['letter'], e['name'])


def entry_bytes(e):
    return struct.pack('<HBBBBBBHBBBBH8sIIIIII', e['row'], e['type'], e['flags'], e['width'], e['height'], e['x'],
                       e['y'], e['frames'], e['period'], 0, ord(e['letter']), e['build'], e['largest'],
                       e['name'].encode('ascii'), e['file_length'], e['file_sum'], e['offset'], e['length'], e['sum'],
                       e['loop'])


ENTRY_FIELDS = ('row', 'type', 'flags', 'width', 'height', 'x', 'y', 'frames', 'period', 'palette', 'letter', 'build',
                'largest', 'name', 'file_length', 'file_sum', 'offset', 'length', 'sum', 'loop')


def write_pack(games_txt, entries, shares=None):
    """entries: [{folder, patch, row, type, flags, width, height, x, y, frames, period, build, data, loop, largest}]
    -> (SHOW.IDX, {path under _games: a game's clip file}). A clip file holds nothing about the catalogue, so its
    bytes stay the same from release to release while its clips do; only SHOW.IDX changes every release. shares: {row:
    (folder, patch)}, a game that plays another's clips: its entries name that game's file, nothing is copied."""
    rows = len(catalogue(games_txt))
    games = {}
    for e in sorted(entries, key=lambda e: (e['folder'], e['patch'], e['type'])):
        games.setdefault((e['folder'], e['patch']), []).append(e)
    files, names = {}, {}
    for (folder, patch), es in games.items():
        name = file_name(folder, patch)
        if name in names:
            raise Wrong('%s and %s: the same clip file name %s' % (names[name], folder, name))
        names[name] = folder
        body = bytearray(FILE_MAGIC + bytes((VERSION,)) + bytes(FILE_HEADER - 5))
        for e in es:
            e.update(letter=letter_of(folder), name=name, offset=len(body), length=len(e['data']), sum=sum32(e['data']))
            body += e['data']
        for e in es:
            e.update(file_length=len(body), file_sum=sum32(body))
        files[card_path(es[0])] = bytes(body)
    for row, (folder, patch) in sorted((shares or {}).items()):   # another release of a game: its clips, its file
        for e in games.get((folder, patch), []):
            entries.append(dict(e, row=row))
    entries = sorted(entries, key=lambda e: (e['row'], e['type']))
    table, flags = [NO_ENTRY] * rows, 0
    for i, e in enumerate(entries):
        if table[e['row']] == NO_ENTRY:
            table[e['row']] = i
        if i and (entries[i - 1]['row'], entries[i - 1]['type']) == (e['row'], e['type']):
            raise Wrong('%s: two clips of one type' % e['folder'])
        if e['flags'] & E_ZX0:
            flags |= P_ZX0
    head = IDX_MAGIC + struct.pack('<BBBBIIHH2xBB8x', VERSION, IDX_HEADER, ENTRY_SIZE, flags, len(games_txt),
                                   sum32(games_txt), rows, len(entries), PANEL_W, PANEL_H)
    idx = head + struct.pack('<%dH' % rows, *table) + b''.join(entry_bytes(e) for e in entries)
    return idx + struct.pack('<I', sum32(idx)), files


def read_index(idx, games_txt=None):
    """Check SHOW.IDX as the launcher must before it uses it -> (header, row table, entries). Wrong if it is damaged,
    of another version, or (games_txt given) made for another catalogue: then the launcher shows no clip at all."""
    if len(idx) < IDX_HEADER + 4 or idx[:4] != IDX_MAGIC:
        raise Wrong('SHOW.IDX: not a show index')
    if struct.unpack_from('<I', idx, len(idx) - 4)[0] != sum32(idx[:-4]):
        raise Wrong('SHOW.IDX: its checksum fails')
    ver, hsize, esize, flags, glen, gsum, rows, count, pw, ph = struct.unpack_from('<BBBBIIHH2xBB', idx, 4)
    if ver != VERSION or hsize != IDX_HEADER or esize != ENTRY_SIZE or (pw, ph) != (PANEL_W, PANEL_H):
        raise Wrong('SHOW.IDX: version %d, sizes %d/%d' % (ver, hsize, esize))
    if len(idx) != IDX_HEADER + 2 * rows + ENTRY_SIZE * count + 4:
        raise Wrong('SHOW.IDX: %d bytes for %d rows and %d entries' % (len(idx), rows, count))
    if games_txt is not None and (glen, gsum) != (len(games_txt), sum32(games_txt)):
        raise Wrong('SHOW.IDX: made for another GAMES.TXT (stale)')
    table = list(struct.unpack_from('<%dH' % rows, idx, IDX_HEADER))
    entries, base = [], IDX_HEADER + 2 * rows
    for i in range(count):
        e = dict(zip(ENTRY_FIELDS, struct.unpack_from('<HBBBBBBHBBBBH8sIIIIII', idx, base + i * ENTRY_SIZE)))
        e['letter'], e['name'] = chr(e['letter']), e['name'].decode('ascii', 'replace')
        if e['row'] >= rows or e['type'] not in TYPE_NAMES or not (e['letter'] == '0' or 'A' <= e['letter'] <= 'Z'):
            raise Wrong('entry %d: row %d, type %d, folder %r' % (i, e['row'], e['type'], e['letter']))
        if not re.fullmatch(r'[0-9A-F]{8}', e['name']):
            raise Wrong('entry %d: file name %r' % (i, e['name']))
        if i and (entries[-1]['row'], entries[-1]['type']) >= (e['row'], e['type']):
            raise Wrong('entry %d: out of order' % i)
        if not (0 < e['width'] and e['x'] + e['width'] <= pw and 0 < e['height'] and e['y'] + e['height'] <= ph):
            raise Wrong('entry %d: %dx%d at %d,%d leaves the panel' % (i, e['width'], e['height'], e['x'], e['y']))
        if e['offset'] < FILE_HEADER or e['offset'] + e['length'] > e['file_length'] or e['loop'] > e['length']:
            raise Wrong('entry %d: its bytes leave its file' % i)
        same = [x for x in entries if x['name'] == e['name']]
        if same and (same[0]['letter'], same[0]['file_length'], same[0]['file_sum']) != (
                e['letter'], e['file_length'], e['file_sum']):
            raise Wrong('entry %d: its file is named otherwise by another entry' % i)
        if e['largest'] > DECODED_MAX or e['palette'] or e['flags'] & ~(E_LOOPS | E_ZX0 | E_PALETTE):
            raise Wrong('entry %d: largest %d, palette %d, flags %02x' % (i, e['largest'], e['palette'], e['flags']))
        entries.append(e)
    for r, first in enumerate(table):
        if first != NO_ENTRY and (first >= count or entries[first]['row'] != r or
                                  (first and entries[first - 1]['row'] == r)):
            raise Wrong('row %d: its first entry is wrong' % r)
    if sorted({e['row'] for e in entries}) != [r for r, f in enumerate(table) if f != NO_ENTRY]:
        raise Wrong('the row table misses a game')
    head = {'version': ver, 'flags': flags, 'games_length': glen, 'games_sum': gsum, 'rows': rows, 'entries': count}
    return head, table, entries


def file_ok(e, data):
    """Whether a game's clip file is the one its entries name (the launcher: there, and its length; tools: its sum
    too). One that is not turns off that game's clips, and only that game's."""
    return (data is not None and len(data) == e['file_length'] and sum32(data) == e['file_sum'] and
            data[:4] == FILE_MAGIC and data[4] == VERSION)


def entries_for(table, entries, row):
    """A row's entries, as the launcher finds them: from its first, while the row is the same."""
    first = table[row]
    if first == NO_ENTRY:
        return []
    out = []
    for e in entries[first:]:
        if e['row'] != row:
            break
        out.append(e)
    return out


def decode_entry(data, e):
    """An entry's frames from its game's clip file, checked as the player checks them."""
    if not file_ok(e, data):
        raise Wrong('%s is not the file SHOW.IDX names' % card_path(e))
    data = data[e['offset']:e['offset'] + e['length']]
    if sum32(data) != e['sum']:
        raise Wrong('the %s of row %d: its checksum fails' % (TYPE_NAMES[e['type']], e['row']))
    shown, _ = play(data, e['width'], e['height'], e['frames'], bool(e['flags'] & E_LOOPS))
    check_loop(data, e)
    return shown


def read_pack(folder, games_txt=None):
    """A pack as the launcher finds it in c:/nxc/_games: (header, row table, entries, {path: a game's clip file, or None
    when it is missing or not the one named}). Raises Wrong only for SHOW.IDX itself."""
    with open(os.path.join(folder, 'SHOW.IDX'), 'rb') as f:
        head, table, entries = read_index(f.read(), games_txt)
    files = {}
    for e in entries:
        if card_path(e) in files:
            continue
        path, data = os.path.join(folder, *card_path(e).split('/')), None
        if os.path.isfile(path):
            with open(path, 'rb') as f:
                data = f.read()
        files[card_path(e)] = data if file_ok(e, data) else None
    return head, table, entries, files


def panel(frame, e, back=0):
    """An entry's frame placed in the 160x120 panel as the launcher places it (the rest black)."""
    out = bytearray([back]) * (PANEL_W * PANEL_H)
    for y in range(e['height']):
        o = (e['y'] + y) * PANEL_W + e['x']
        out[o:o + e['width']] = frame[y * e['width']:(y + 1) * e['width']]
    return bytes(out)


# ---- sources: what the capture writes, and the allowlist

def check_source(path):
    """An entry's source folder -> its show.json fields. Refuses a folder holding anything but show.json and its
    frames, any field not in the list, and any file that is or looks like game data."""
    names = sorted(os.listdir(path))
    for n in names:
        full = os.path.join(path, n)
        low = n.lower()
        if os.path.isdir(full) or os.path.islink(full):
            raise Wrong('%s: %s is not a frame' % (path, n))
        if low.endswith(GAME_EXTENSIONS):
            raise Wrong('%s: %s is game data, never in a show pack' % (path, n))
        with open(full, 'rb') as f:
            head = f.read(16)
        if any(head.startswith(s) for s in GAME_SIGNATURES):
            raise Wrong('%s: %s looks like game data' % (path, n))
    if 'show.json' not in names:
        raise Wrong('%s: no show.json' % path)
    try:
        with open(os.path.join(path, 'show.json')) as f:
            meta = json.load(f)
    except ValueError as e:
        raise Wrong('%s: show.json: %s' % (path, e)) from None
    if not isinstance(meta, dict):
        raise Wrong('%s: show.json is not an object' % path)
    for k, v in meta.items():
        if k not in SOURCE_KEYS or not isinstance(v, SOURCE_KEYS[k]) or (isinstance(v, str) and len(v) > 200):
            raise Wrong('%s: show.json: %s is not a field it may have' % (path, k))
    for k in ('folder', 'patch', 'type', 'frames', 'width', 'height'):
        if k not in meta:
            raise Wrong('%s: show.json needs %s' % (path, k))
    if meta['type'] not in TYPES or meta.get('build', 'default') not in BUILDS or not meta['patch'].endswith('.nxc'):
        raise Wrong('%s: type %r, build %r, patch %r' % (path, meta['type'], meta.get('build'), meta['patch']))
    if '/' in meta['folder'] + meta['patch'] or '\\' in meta['folder'] + meta['patch'] or meta['folder'][:1] in '._':
        raise Wrong('%s: folder %r' % (path, meta['folder']))
    if not (0 < meta['width'] <= PANEL_W and 0 < meta['height'] <= PANEL_H and 0 < meta['frames'] <= 4000):
        raise Wrong('%s: %dx%d, %d frames' % (path, meta['width'], meta['height'], meta['frames']))
    want = {'show.json'} | {'%04d.png' % i for i in range(meta['frames'])}
    if set(names) != want:
        raise Wrong('%s: holds %s' % (path, sorted(set(names) ^ want)[:6]))
    return meta


def load_source(path):
    meta = check_source(path)
    frames = [frame_of_png(os.path.join(path, '%04d.png' % i), meta['width'], meta['height'])
              for i in range(meta['frames'])]
    return meta, frames


def distinct(frames):
    return sum(1 for a, b in zip(frames, frames[1:]) if a != b)


def pick_rate(frames, w, h, fps, rate, budget, zx0):
    """Source frames at fps -> (period in 50 Hz ticks, the frames kept, data, loop, largest, bytes a second).
    'auto': 25 fps when its bytes a second are within budget, else 12.5; of each, the phase that shows the most
    changes."""
    tries = []
    for period in ((2, 4) if rate == 'auto' else ({25: 2, 12.5: 4, 50: 1}[float(rate)],)):
        step = max(1, period * fps // 50)
        best = None
        for phase in range(step):
            kept = frames[phase::step]
            if kept and (best is None or distinct(kept) > best[0]):
                best = (distinct(kept), kept)
        kept = best[1]
        data, loop, largest = encode(kept, w, h, True, zx0)
        per_s = len(data) * 50 / (period * len(kept))
        tries.append((period, kept, data, loop, largest, per_s))
        if rate == 'auto' and per_s <= budget:
            break
    return tries[-1]


def encode_source(path, rate='auto', budget=BUDGET, zx0=False):
    """A source folder -> (its show.json fields, the entry: data and fields, bytes a second)."""
    meta, frames = load_source(path)
    w, h, kind = meta['width'], meta['height'], TYPES[meta['type']]
    if kind in (TYPES['reel'], TYPES['wipe_reel']):
        period, kept, data, loop, largest, per_s = pick_rate(frames, w, h, meta.get('fps', 50), meta.get('rate', rate),
                                                             budget, zx0)
        flags = E_LOOPS
    elif kind == TYPES['wipe']:
        if len(frames) != 2:
            raise Wrong('%s: a wipe is two frames, the original and NexClash' % path)
        kept, period, flags, per_s = frames, 0, E_LOOPS, 0
        data, loop, largest = encode(frames, w, h, True, zx0)
    else:
        kept, period, flags, per_s = frames[:1], 0, 0, 0
        data, loop, largest = encode(kept, w, h, False, zx0)
    if any(r[1] & R_ZX0 for r in iter_records(data)):
        flags |= E_ZX0
    if play(data, w, h, len(kept), bool(flags & E_LOOPS))[0] != kept:
        raise Wrong('%s: the decoder does not give back the frames' % path)
    e = {'type': kind, 'flags': flags, 'width': w, 'height': h, 'x': meta.get('x', (PANEL_W - w) // 2),
         'y': meta.get('y', (PANEL_H - h) // 2), 'frames': len(kept), 'period': period,
         'build': BUILDS[meta.get('build', 'default')], 'data': data, 'loop': loop, 'largest': largest}
    return meta, e, per_s


def encode_sources(sources, show_dir, rate='auto', budget=BUDGET, zx0=False, say=print):
    """Source folders -> clip files in show_dir/<folder>/ (the repository's show/). -> [(path, entry, bytes a s)]."""
    out = []
    for path in sources:
        meta, e, per_s = encode_source(path, rate, budget, zx0)
        folder = os.path.join(show_dir, meta['folder'])
        os.makedirs(folder, exist_ok=True)
        name = os.path.join(folder, clip_name(meta['patch'], meta['type']))
        with open(name + '.part', 'wb') as f:
            f.write(clip_bytes(e))
        os.replace(name + '.part', name)
        read_clip(name)
        say('%-44s %-9s %3dx%-3d %4d frames %5s fps %8d bytes %6.1f KiB/s largest %d' % (
            meta['folder'][:44], meta['type'], e['width'], e['height'], e['frames'],
            '%g' % (50 / e['period']) if e['period'] else '-', len(e['data']), per_s / 1024, e['largest']))
        out.append((name, e, per_s))
    return out


SAME = 'same-video.json'     # in show/: patches that are other releases of one game play its clips


def same_videos(show_dir):
    """{(folder, patch) of a patch: (folder, patch) of the one whose clips it plays}, from show/same-video.json."""
    path = os.path.join(show_dir, SAME)
    if not os.path.isfile(path):
        return {}
    with open(path) as f:
        same = json.load(f).get('same', {})
    return {tuple(k.split('/', 1)): tuple(v.split('/', 1)) for k, v in same.items()}


def release_pack(games_txt, show_dir, out_dir, say=print):
    """The release's clips: the clip files under show_dir for the games this GAMES.TXT lists, as out_dir/SHOW.IDX and a
    file for each game, out_dir/SHOW/<letter>/<name>.PAK. A clip for a game the catalogue does not list is left out, with a line saying
    so. -> the paths written, from out_dir (none when there is no clip)."""
    rows = catalogue(games_txt)
    entries = []
    for folder, patch, kind, path in show_clips(show_dir):
        e = read_clip(path)                     # every clip is checked, the ones left out too
        if e['type'] != TYPES[kind]:
            raise Wrong('%s: holds a %s' % (path, TYPE_NAMES[e['type']]))
        if (folder, patch) not in rows:
            say('show: left out %s (%s is not in this release)' % (os.path.basename(path), folder))
            continue
        e.update(folder=folder, patch=patch, row=rows[(folder, patch)])
        entries.append(e)
    if not entries:
        return []
    shares = {}
    for sharer, primary in same_videos(show_dir).items():
        if sharer in rows and primary in rows and not any((e['folder'], e['patch']) == sharer for e in entries):
            shares[rows[sharer]] = primary
            say('show: %s plays the clips of %s' % (sharer[1], primary[1]))
    idx, files = write_pack(games_txt, entries, shares)
    head, table, read = read_index(idx, games_txt)
    for e in read:                              # each clip has been played in full by read_clip: its bytes suffice
        data = files[card_path(e)]
        if not file_ok(e, data) or sum32(data[e['offset']:e['offset'] + e['length']]) != e['sum']:
            raise Wrong('%s is not as SHOW.IDX names it' % card_path(e))
    for path, data in [('SHOW.IDX', idx)] + sorted(files.items()):
        full = os.path.join(out_dir, *path.split('/'))
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full + '.part', 'wb') as f:
            f.write(data)
        os.replace(full + '.part', full)
    say('show: %d clips for %d games, SHOW.IDX %d bytes and %d game files of %d bytes' % (
        len(entries), len({e['row'] for e in entries}), len(idx), len(files), sum(map(len, files.values()))))
    return ['SHOW.IDX'] + sorted(files)


def main(argv=None):
    ap = argparse.ArgumentParser(prog='show_pack.py', description=__doc__.split('\n\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('encode')
    p.add_argument('sources', nargs='+', help='source folders (show.json and frames), or folders of them')
    p.add_argument('-o', '--out', default=os.path.join(os.path.dirname(HERE), 'show'), help="the clips' folder")
    p.add_argument('--rate', default='auto', help='auto (default), 25 or 12.5')
    p.add_argument('--budget', type=float, default=BUDGET / 1024, help='KiB a second a reel may read at 25 fps')
    p.add_argument('--zx0', action='store_true', help='zx0-compress records where it saves bytes')
    p = sub.add_parser('pack')
    p.add_argument('--show', default=os.path.join(os.path.dirname(HERE), 'show'), help="the clips' folder")
    p.add_argument('--games', required=True, help="the release's nxc/_games/GAMES.TXT")
    p.add_argument('-o', '--out', required=True)
    for cmd in ('check', 'info', 'decode'):
        p = sub.add_parser(cmd)
        p.add_argument('dir', help='a folder holding SHOW.IDX and SHOW/ (a release\'s nxc/_games)')
        p.add_argument('--games', help='GAMES.TXT (default: the one in the folder)')
        if cmd == 'decode':
            p.add_argument('--row', type=int, required=True); p.add_argument('-o', '--out', required=True)
            p.add_argument('--scale', type=int, default=1)
    a = ap.parse_args(argv)
    try:
        if a.cmd == 'encode':
            srcs = []
            for s in a.sources:
                if os.path.isfile(os.path.join(s, 'show.json')):
                    srcs.append(s)
                else:
                    srcs.extend(os.path.join(s, d) for d in sorted(os.listdir(s))
                                if os.path.isfile(os.path.join(s, d, 'show.json')))
            encode_sources(srcs, a.out, a.rate, a.budget * 1024, a.zx0)
            return 0
        if a.cmd == 'pack':
            with open(a.games, 'rb') as f:
                names = release_pack(f.read(), a.show, a.out)
            print('wrote %s' % ', '.join(names) if names else 'no clips')
            return 0
        gpath = a.games or os.path.join(a.dir, 'GAMES.TXT')
        games = None
        if os.path.isfile(gpath):
            with open(gpath, 'rb') as f:
                games = f.read()
        head, table, entries, files = read_pack(a.dir, games)
        if a.cmd == 'check':
            bad = [p for p, d in files.items() if d is None]
            for e in entries:
                if files[card_path(e)] is not None:
                    decode_entry(files[card_path(e)], e)
            print('%s: %d entries for %d games%s' % (
                'ok' if not bad else 'partial', len(entries), len({e['row'] for e in entries}),
                '; missing or not as named: ' + ' '.join(bad) if bad else ', every frame decodes'))
            return 0 if not bad else 2
        if a.cmd == 'info':
            print('SHOW.IDX v%d, %d rows, %d entries, GAMES.TXT %d bytes sum %08x' % (
                head['version'], head['rows'], head['entries'], head['games_length'], head['games_sum']))
            for e in entries:
                print('row %3d %-9s build %d %3dx%-3d at %3d,%-3d %4d frames period %d %s at %d, %d bytes %s' % (
                    e['row'], TYPE_NAMES[e['type']], e['build'], e['width'], e['height'], e['x'], e['y'],
                    e['frames'], e['period'], card_path(e), e['offset'], e['length'],
                    'ok' if files[card_path(e)] else 'MISSING'))
            return 0
        os.makedirs(a.out, exist_ok=True)
        for e in entries_for(table, entries, a.row):
            if files[card_path(e)] is None:
                print('%s missing: the launcher shows the normal panel' % card_path(e))
                continue
            for i, f in enumerate(decode_entry(files[card_path(e)], e)):
                png_of_frame(os.path.join(a.out, '%s_%04d.png' % (TYPE_NAMES[e['type']], i)),
                             panel(f, e), PANEL_W, PANEL_H, a.scale)
        print('wrote %s' % a.out)
    except (Wrong, OSError) as e:
        print('show_pack: %s' % e, file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
