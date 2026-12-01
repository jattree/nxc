#!/usr/bin/env python3
"""The NXC Games launcher's show pack: gameplay reels, clash wipes and cards for the preview panel, in two files on the
card, c:/nxc/_games/SHOW.IDX and SHOW.PAK (spec/SHOW-FORMAT.md). This is the encoder, the packer and the reference
decoder the launcher's Z80 player is checked against. Python 3 and its standard library only (zx0 compression, when
asked for, uses the compressor nxc.py uses: NXC_ZX0_DIR).

    show_pack.py pack SOURCE_DIR... --games GAMES.TXT -o OUT_DIR [--zx0] [--rate auto|25|12.5] [--budget KIB]
    show_pack.py check OUT_DIR --games GAMES.TXT
    show_pack.py info OUT_DIR
    show_pack.py decode OUT_DIR --row N -o PNG_DIR      (every frame of the row's entries, as the player shows them)

A SOURCE_DIR is one entry's rendered frames, as tools/show_capture.py writes them: show.json and 0000.png, 0001.png
and so on, nothing else. The packer takes only those: pixels in the Next's colours and a few named fields. Game files,
snapshots, recordings and memory dumps are refused by name and by content, and nothing from a source reaches the pack
but the pixels, re-encoded.
"""
import argparse, json, os, struct, sys, zlib

HERE = os.path.dirname(os.path.abspath(__file__))

IDX_MAGIC, PAK_MAGIC, VERSION = b'NXSH', b'NXSP', 1
IDX_HEADER, ENTRY_SIZE, PAK_HEADER = 32, 32, 16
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
                   b'\x1f\x8b', b'NXSH', b'NXSP')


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
    data = open(path, 'rb').read()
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
        raise Wrong(str(e))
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


# ---- the index and the pack

def entry_bytes(e):
    return struct.pack('<HBBBBBBHBBIIIIHBB', e['row'], e['type'], e['flags'], e['width'], e['height'], e['x'], e['y'],
                       e['frames'], e['period'], e['palette'], e['offset'], e['length'], e['sum'], e['loop'],
                       e['largest'], e['build'], 0)


ENTRY_FIELDS = ('row', 'type', 'flags', 'width', 'height', 'x', 'y', 'frames', 'period', 'palette', 'offset', 'length',
                'sum', 'loop', 'largest', 'build', 'reserved')


def write_pack(games_txt, entries):
    """entries: [{row, type, flags, width, height, x, y, frames, period, build, data, loop, largest}] -> (idx, pak)."""
    rows = len(catalogue(games_txt))
    entries = sorted(entries, key=lambda e: (e['row'], e['type']))
    pak = bytearray(PAK_MAGIC + bytes((VERSION, 0, 0, 0)) + struct.pack('<II', len(games_txt), sum32(games_txt)))
    table, flags = [NO_ENTRY] * rows, 0
    for i, e in enumerate(entries):
        if table[e['row']] == NO_ENTRY:
            table[e['row']] = i
        e.update(offset=len(pak), length=len(e['data']), sum=sum32(e['data']), palette=0)
        pak += e['data']
        if e['flags'] & E_ZX0:
            flags |= P_ZX0
    head = IDX_MAGIC + struct.pack('<BBBBIIHHIIBBH', VERSION, IDX_HEADER, ENTRY_SIZE, flags, len(games_txt),
                                   sum32(games_txt), rows, len(entries), len(pak), sum32(pak), PANEL_W, PANEL_H, 0)
    idx = head + struct.pack('<%dH' % rows, *table) + b''.join(entry_bytes(e) for e in entries)
    return idx + struct.pack('<I', sum32(idx)), bytes(pak)


def read_index(idx, pak, games_txt=None):
    """Check a pack pair as the launcher must before it uses it -> (header dict, rows table, entries). Wrong if the pair
    is damaged, of another version, or (games_txt given) made for another catalogue."""
    if len(idx) < IDX_HEADER + 4 or idx[:4] != IDX_MAGIC:
        raise Wrong('SHOW.IDX: not a show index')
    if struct.unpack_from('<I', idx, len(idx) - 4)[0] != sum32(idx[:-4]):
        raise Wrong('SHOW.IDX: its checksum fails')
    (ver, hsize, esize, flags, glen, gsum, rows, count, plen, psum, pw, ph, _) = struct.unpack_from(
        '<BBBBIIHHIIBBH', idx, 4)
    if ver != VERSION or hsize != IDX_HEADER or esize != ENTRY_SIZE:
        raise Wrong('SHOW.IDX: version %d, sizes %d/%d' % (ver, hsize, esize))
    if len(idx) != IDX_HEADER + 2 * rows + ENTRY_SIZE * count + 4:
        raise Wrong('SHOW.IDX: %d bytes for %d rows and %d entries' % (len(idx), rows, count))
    if games_txt is not None and (glen, gsum) != (len(games_txt), sum32(games_txt)):
        raise Wrong('SHOW.IDX: made for another GAMES.TXT (stale)')
    if len(pak) != plen or pak[:4] != PAK_MAGIC or pak[4] != VERSION:
        raise Wrong('SHOW.PAK: not the one SHOW.IDX was made with')
    if struct.unpack_from('<II', pak, 8) != (glen, gsum):
        raise Wrong('SHOW.PAK: made for another GAMES.TXT')
    table = list(struct.unpack_from('<%dH' % rows, idx, IDX_HEADER))
    entries, base = [], IDX_HEADER + 2 * rows
    for i in range(count):
        e = dict(zip(ENTRY_FIELDS, struct.unpack_from('<HBBBBBBHBBIIIIHBB', idx, base + i * ENTRY_SIZE)))
        if e['row'] >= rows or e['type'] not in TYPE_NAMES:
            raise Wrong('entry %d: row %d, type %d' % (i, e['row'], e['type']))
        if not (0 < e['width'] and e['x'] + e['width'] <= pw and 0 < e['height'] and e['y'] + e['height'] <= ph):
            raise Wrong('entry %d: %dx%d at %d,%d leaves the panel' % (i, e['width'], e['height'], e['x'], e['y']))
        if e['offset'] < PAK_HEADER or e['offset'] + e['length'] > plen or e['loop'] > e['length']:
            raise Wrong('entry %d: its bytes leave SHOW.PAK' % i)
        if e['largest'] > DECODED_MAX or e['palette'] or e['flags'] & ~(E_LOOPS | E_ZX0 | E_PALETTE):
            raise Wrong('entry %d: largest %d, palette %d, flags %02x' % (i, e['largest'], e['palette'], e['flags']))
        if sum32(pak[e['offset']:e['offset'] + e['length']]) != e['sum']:
            raise Wrong('entry %d: its checksum fails' % i)
        entries.append(e)
    for r, first in enumerate(table):
        if first != NO_ENTRY and (first >= count or entries[first]['row'] != r or
                                  (first and entries[first - 1]['row'] == r)):
            raise Wrong('row %d: its first entry is wrong' % r)
    if psum != sum32(pak):
        raise Wrong('SHOW.PAK: its checksum fails')
    head = {'version': ver, 'flags': flags, 'games_length': glen, 'games_sum': gsum, 'rows': rows, 'entries': count,
            'pak_length': plen, 'panel': (pw, ph)}
    return head, table, entries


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


def decode_entry(pak, e):
    """An entry's frames, checked as the player checks them."""
    data = pak[e['offset']:e['offset'] + e['length']]
    shown, loop_at = play(data, e['width'], e['height'], e['frames'], bool(e['flags'] & E_LOOPS))
    if e['flags'] & E_LOOPS and e['frames'] > 1:
        ends = [off for off, flags, p in iter_records(data) if not flags & R_MORE]
        first = next(off for off, flags, p in iter_records(data) if off > ends[0])     # frame 1's first record
        if first != e['loop']:
            raise Wrong('loop offset %d, frame 1 is at %d' % (e['loop'], first))
    return shown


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
        meta = json.load(open(os.path.join(path, 'show.json')))
    except ValueError as e:
        raise Wrong('%s: show.json: %s' % (path, e))
    if not isinstance(meta, dict):
        raise Wrong('%s: show.json is not an object' % path)
    for k, v in meta.items():
        if k not in SOURCE_KEYS or not isinstance(v, SOURCE_KEYS[k]) or (isinstance(v, str) and len(v) > 200):
            raise Wrong('%s: show.json: %s is not a field it may have' % (path, k))
    for k in ('folder', 'patch', 'type', 'frames', 'width', 'height'):
        if k not in meta:
            raise Wrong('%s: show.json needs %s' % (path, k))
    if meta['type'] not in TYPES or meta.get('build', 'default') not in BUILDS:
        raise Wrong('%s: type %r, build %r' % (path, meta['type'], meta.get('build')))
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
    """Source frames at fps -> (period in 50 Hz ticks, the frames kept, data, loop, largest). 'auto': 25 fps when
    its bytes a second are within budget, else 12.5; of each, the phase that shows the most changes."""
    tries = []
    for period in ((2, 4) if rate == 'auto' else ({25: 2, 12.5: 4, 50: 1}[float(rate)],)):
        step = max(1, period * fps // 50)
        best = None
        for phase in range(step):
            kept = frames[phase::step]
            if not kept:
                continue
            score = distinct(kept)
            if best is None or score > best[0]:
                best = (score, kept)
        kept = best[1]
        data, loop, largest = encode(kept, w, h, True, zx0)
        per_s = len(data) * 50 / (period * len(kept))
        tries.append((period, kept, data, loop, largest, per_s))
        if rate == 'auto' and per_s <= budget:
            break
    return tries[-1]


def build_entries(games_txt, sources, rate='auto', budget=64 * 1024, zx0=False, say=print):
    """Source folders -> pack entries (and a report line each). A source for a game GAMES.TXT does not list is left
    out, with a line saying so."""
    rows = catalogue(games_txt)
    out = []
    for path in sources:
        meta, frames = load_source(path)
        key = (meta['folder'], meta['patch'])
        if key not in rows:
            say('left out %s: %s/%s is not in GAMES.TXT' % (path, *key))
            continue
        w, h, kind = meta['width'], meta['height'], TYPES[meta['type']]
        if kind in (TYPES['reel'], TYPES['wipe_reel']):
            period, kept, data, loop, largest, per_s = pick_rate(frames, w, h, meta.get('fps', 50),
                                                                 meta.get('rate', rate), budget, zx0)
            flags, count = E_LOOPS, len(kept)
        elif kind == TYPES['wipe']:
            if len(frames) != 2:
                raise Wrong('%s: a wipe is two frames, the original and NexClash' % path)
            data, loop, largest = encode(frames, w, h, True, zx0)
            period, flags, count, per_s = 0, E_LOOPS, 2, 0
        else:
            data, loop, largest = encode(frames[:1], w, h, False, zx0)
            period, flags, count, per_s = 0, 0, 1, 0
        if any(r[1] & R_ZX0 for r in iter_records(data)):
            flags |= E_ZX0
        e = {'row': rows[key], 'type': kind, 'flags': flags, 'width': w, 'height': h,
             'x': meta.get('x', (PANEL_W - w) // 2), 'y': meta.get('y', (PANEL_H - h) // 2), 'frames': count,
             'period': period, 'build': BUILDS[meta.get('build', 'default')], 'data': data, 'loop': loop,
             'largest': largest, 'name': meta['folder'], 'per_s': per_s}
        shown = play(data, w, h, count, bool(flags & E_LOOPS))[0]
        if kind in (TYPES['reel'], TYPES['wipe_reel']):
            if shown != kept:
                raise Wrong('%s: the decoder does not give back the frames' % path)
        elif shown != frames[:count]:
            raise Wrong('%s: the decoder does not give back the frames' % path)
        say('%-44s %-9s %3dx%-3d %4d frames %5s fps %8d bytes %6.1f KiB/s largest %d' % (
            meta['folder'][:44], meta['type'], w, h, count, '%g' % (50 / period) if period else '-', len(data),
            per_s / 1024, largest))
        out.append(e)
    return out


def pack(games_txt, sources, out_dir, rate='auto', budget=64 * 1024, zx0=False, say=print):
    """Write out_dir/SHOW.IDX and SHOW.PAK for this GAMES.TXT from the source folders. -> (idx, pak)."""
    entries = build_entries(games_txt, sources, rate, budget, zx0, say)
    idx, pak = write_pack(games_txt, entries)
    read_index(idx, pak, games_txt)
    for e in read_index(idx, pak, games_txt)[2]:
        decode_entry(pak, e)
    for s in GAME_SIGNATURES[:6]:
        if s in pak[PAK_HEADER:] and s != b'Next':
            say('note: the bytes %r occur in the pack by chance (pixels)' % s)
    os.makedirs(out_dir, exist_ok=True)
    for name, data in (('SHOW.IDX', idx), ('SHOW.PAK', pak)):
        with open(os.path.join(out_dir, name + '.part'), 'wb') as f:
            f.write(data)
        os.replace(os.path.join(out_dir, name + '.part'), os.path.join(out_dir, name))
    say('wrote %s: SHOW.IDX %d bytes, SHOW.PAK %d bytes, %d entries' % (out_dir, len(idx), len(pak), len(entries)))
    return idx, pak


def main(argv=None):
    ap = argparse.ArgumentParser(prog='show_pack.py', description=__doc__.split('\n\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('pack')
    p.add_argument('sources', nargs='+', help='source folders (show.json and frames), or folders of them')
    p.add_argument('--games', required=True, help="the release's nxc/_games/GAMES.TXT")
    p.add_argument('-o', '--out', required=True)
    p.add_argument('--rate', default='auto', help='auto (default), 25 or 12.5')
    p.add_argument('--budget', type=float, default=64, help='KiB a second a reel may read at 25 fps (default 64)')
    p.add_argument('--zx0', action='store_true', help='zx0-compress records where it saves bytes')
    p = sub.add_parser('check')
    p.add_argument('dir'); p.add_argument('--games', required=True)
    p = sub.add_parser('info')
    p.add_argument('dir')
    p = sub.add_parser('decode')
    p.add_argument('dir'); p.add_argument('--row', type=int, required=True); p.add_argument('-o', '--out', required=True)
    p.add_argument('--scale', type=int, default=1)
    a = ap.parse_args(argv)
    try:
        if a.cmd == 'pack':
            srcs = []
            for s in a.sources:
                if os.path.isfile(os.path.join(s, 'show.json')):
                    srcs.append(s)
                else:
                    srcs.extend(os.path.join(s, d) for d in sorted(os.listdir(s))
                                if os.path.isfile(os.path.join(s, d, 'show.json')))
            pack(open(a.games, 'rb').read(), srcs, a.out, a.rate, a.budget * 1024, a.zx0)
            return 0
        idx = open(os.path.join(a.dir, 'SHOW.IDX'), 'rb').read()
        pak = open(os.path.join(a.dir, 'SHOW.PAK'), 'rb').read()
        games = open(a.games, 'rb').read() if getattr(a, 'games', None) else None
        head, table, entries = read_index(idx, pak, games)
        if a.cmd == 'check':
            for e in entries:
                decode_entry(pak, e)
            print('ok: %d entries for %d rows, every frame decodes' % (len(entries), head['rows']))
        elif a.cmd == 'info':
            print('SHOW.IDX v%d, %d rows, %d entries, SHOW.PAK %d bytes, GAMES.TXT %d bytes sum %08x' % (
                head['version'], head['rows'], head['entries'], head['pak_length'], head['games_length'],
                head['games_sum']))
            for e in entries:
                print('row %3d %-9s build %d %3dx%-3d at %3d,%-3d %4d frames period %d %7d bytes loop %d largest %d' % (
                    e['row'], TYPE_NAMES[e['type']], e['build'], e['width'], e['height'], e['x'], e['y'],
                    e['frames'], e['period'], e['length'], e['loop'], e['largest']))
        else:
            os.makedirs(a.out, exist_ok=True)
            for e in entries_for(table, entries, a.row):
                for i, f in enumerate(decode_entry(pak, e)):
                    png_of_frame(os.path.join(a.out, '%s_%04d.png' % (TYPE_NAMES[e['type']], i)),
                                 panel(f, e), PANEL_W, PANEL_H, a.scale)
            print('wrote %s' % a.out)
    except (Wrong, OSError) as e:
        print('show_pack: %s' % e, file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
