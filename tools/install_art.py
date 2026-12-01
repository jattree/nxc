#!/usr/bin/env python3
"""Makes firmware/install_art.asm, the pictures and the font INSTALL.NEX draws on Layer 2, from assets/fogjaw/:

    python3 tools/install_art.py [--preview PNG]

Needs Pillow. The output is kept in the repository, so that building INSTALL.NEX needs only sjasmplus.

- the font: Press Start 2P (the pixel font of fogjawgames.com), characters 32 to 126, 8 by 8, a byte for each
  column, bit 0 the top row; all the small text, the credits too, is drawn in it, one solid colour a line;
- the headings, drawn in Lilita One (the site's label font): ".nxc" and the jobs' names, a pixel more between
  letters than the font has, so that none touch;
- the Fogjaw logo, small, from fogjaw-logo.png, at the size it is shown, in its own three colours: each pixel the one
  that covers most of that pixel's part of the picture, so that the wordmark has no edge of a shade between, and
  FOGJAW reduced a letter at a time and its letters put a pixel apart, each keeping its holes, so that it reads as the
  owner's name and not FDGJMW (his KS3, 2026-12-01); a check refuses it otherwise. Its last line, GAMES, is left out:
  at this size it was 3 pixels tall and could not be read on a TV (the owner's KS3, 2026-11-30), so INSTALL.NEX
  writes GAMES under the wordmark in the font, centred where the logo had it (LOGO_GAMES_X, _Y);

Every glyph is one colour on black, with no edge of a darker one: a TV scales the Next's picture, and anti-aliased or
one-pixel-thin text came out smeared on one (the owner's KS3, 2026-11-30). A heading is kept as two bits a pixel,
drawn as a ramp of four colours (black to lime, or to ivory), but uses only black and the colour; the logo is four
bits a pixel with colours of its own. Both are kept a column at a time, top to bottom, as Layer 2's 320x256 mode lays
out its memory. The palette is RGB333 with the Next's ninth bit, two bytes a colour.
--preview writes a PNG of each picture on black, at four times the size.
"""
import argparse, os, sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ASSETS = os.path.join(ROOT, 'assets', 'fogjaw')
OUT = os.path.join(ROOT, 'firmware', 'install_art.asm')

LIME, IVORY = (0xc5, 0xf9, 0x00), (0xff, 0xf9, 0xe6)
# the palette: (name, colour); the ramps are four colours each, black to their colour
COLOURS = [
    ('C_BLACK', (0, 0, 0)), ('C_LIME', LIME), ('C_IVORY', IVORY), ('C_DARK', (0x24, 0x24, 0x24)),
    ('C_RED', (0xff, 0x49, 0x24)), ('C_DIM', (0x6d, 0x92, 0x00)), ('C_PANEL', (0x12, 0x12, 0x12)),
]
RAMPS = [('R_LIME', LIME), ('R_IVORY', IVORY)]
RAMP_AT = 8
LOGO_AT = 32
TITLE_SIZE, JOB_SIZE = 46, 22
TRACK = 1                           # pixels more between a heading's letters
HEADINGS = [('img_title', '.nxc', TITLE_SIZE), ('img_install', 'INSTALL', JOB_SIZE), ('img_update', 'UPDATE', JOB_SIZE),
            ('img_remove', 'REMOVE', JOB_SIZE), ('img_quit', 'QUIT', JOB_SIZE), ('img_done', 'Done', JOB_SIZE),
            ('img_stopped', 'Stopped', JOB_SIZE)]
LOGO_W = 52


def rgb333(c):
    return tuple(min(7, (v * 7 + 127) // 255) for v in c)


def nine(c):
    """The two bytes NextREG $44 takes for a colour: RRRGGGBB, then the low blue bit."""
    r, g, b = rgb333(c)
    return (r << 5 | g << 2 | b >> 1, b & 1)


def ramp(c):
    return [tuple(round(v * k / 3) for v in c) for k in range(4)]


def font_bytes():
    f = ImageFont.truetype(os.path.join(ASSETS, 'press-start-2p.woff2'), 8)
    out = bytearray()
    for code in range(32, 127):
        im = Image.new('L', (8, 8), 0)
        ImageDraw.Draw(im).text((0, 0), chr(code), font=f, fill=255)
        px = im.load()
        for x in range(8):
            out.append(sum(1 << y for y in range(8) if px[x, y] > 127))
    return bytes(out)


def text_image(text, font, size, pad=1, track=TRACK):
    """An image of the text, black or white with nothing between, cropped to its ink with pad pixels round it: drawn a
    letter at a time, track pixels further apart than the font's own spacing and kerning."""
    f = ImageFont.truetype(font, size)
    big = Image.new('L', (int(f.getlength(text)) + track * len(text) + 4 * size, 3 * size), 0)
    draw, x = ImageDraw.Draw(big), float(size)
    for i, ch in enumerate(text):
        draw.text((x, size), ch, font=f, fill=255)
        x += f.getlength(text[i:i + 2]) - f.getlength(text[i + 1:i + 2]) + track if i + 1 < len(text) else 0
    l, t, r, b = big.getbbox()
    return big.crop((l - pad, t - pad, r + pad, b + pad)).point(lambda v: 255 if v >= 128 else 0)


def two_bit(im):
    """A grey image as two bits a pixel, a column at a time: (width, height, bytes)."""
    w, h = im.size
    px = im.load()
    out = bytearray()
    for x in range(w):
        col = [min(3, (px[x, y] * 3 + 127) // 255) for y in range(h)]
        col += [0] * (-h % 4)
        for i in range(0, len(col), 4):
            out.append(col[i] | col[i + 1] << 2 | col[i + 2] << 4 | col[i + 3] << 6)
    return w, h, bytes(out)


def ink_bands(im):
    """(first, last) of each run of rows of an RGB picture on black that have ink, top to bottom."""
    grey = im.convert('L').load()
    w, h = im.size
    inked = [any(grey[x, y] > 60 for x in range(w)) for y in range(h)]
    bands, y = [], 0
    while y < h:
        if inked[y]:
            first = y
            while y < h and inked[y]:
                y += 1
            bands.append((first, y - 1))
        y += 1
    return bands


LOGO_GAP, IDENT_W, IDENT_GAP = 1, 104, 2   # the header's logo, and the launcher's ident's: width and gaps between letters
WORD_HOLES = (0, 1, 0, 0, 1, 0)            # F O G J A W: the holes each letter must keep


def logo_index():
    """The logo on black as an index image (0 black, 1 lime, 2 ivory, each pixel the nearest), and its bands of rows:
    the mascot, FOGJAW, GAMES."""
    src = Image.open(os.path.join(ASSETS, 'fogjaw-logo.png')).convert('RGBA')
    ground = Image.new('RGBA', src.size, (0, 0, 0, 255))
    ground.alpha_composite(src)
    cols = [(0, 0, 0), LIME, IVORY]
    pal = Image.new('P', (1, 1))
    pal.putpalette([v for c in cols for v in c] + [0] * (768 - 3 * len(cols)))
    nearest = ground.convert('RGB').quantize(palette=pal, dither=Image.Dither.NONE)
    return Image.frombytes('L', nearest.size, nearest.tobytes()), ink_bands(ground.convert('RGB'))


def cover(index, box, w, h):
    """The part of the index image in box at w x h, as rows: each pixel the colour that covers most of its part."""
    part = index.crop(box)
    cov = [part.point(lambda v, i=i: 255 if v == i else 0).resize((w, h), Image.BOX).load() for i in range(3)]
    return [[max(range(3), key=lambda i: cov[i][x, y]) for x in range(w)] for y in range(h)]


def ink_runs(index, top, bottom, colour=2):
    """(first, last) of each run of columns that have the colour in rows top to bottom."""
    px = index.load()
    inked = [any(px[x, y] == colour for y in range(top, bottom + 1)) for x in range(index.size[0])]
    runs, x = [], 0
    while x < len(inked):
        if inked[x]:
            first = x
            while x < len(inked) and inked[x]:
                x += 1
            runs.append((first, x - 1))
        x += 1
    return runs


def shapes(mask):
    """The 8-connected shapes of a mask (rows of truth), each a set of (x, y)."""
    h, w = len(mask), len(mask[0]) if mask else 0
    seen, out = set(), []
    for y in range(h):
        for x in range(w):
            if mask[y][x] and (x, y) not in seen:
                todo, shape = [(x, y)], set()
                seen.add((x, y))
                while todo:
                    cx, cy = todo.pop()
                    shape.add((cx, cy))
                    for dx in (-1, 0, 1):
                        for dy in (-1, 0, 1):
                            nx, ny = cx + dx, cy + dy
                            if 0 <= nx < w and 0 <= ny < h and mask[ny][nx] and (nx, ny) not in seen:
                                seen.add((nx, ny))
                                todo.append((nx, ny))
                out.append(shape)
    return out


def holes(shape):
    """How many 4-connected regions of black a shape closes round."""
    xs, ys = [x for x, _ in shape], [y for _, y in shape]
    x0, y0, w, h = min(xs) - 1, min(ys) - 1, max(xs) - min(xs) + 3, max(ys) - min(ys) + 3
    seen, n = set(), 0
    for sy in range(h):
        for sx in range(w):
            if (sx + x0, sy + y0) in shape or (sx, sy) in seen:
                continue
            todo, edge = [(sx, sy)], False
            seen.add((sx, sy))
            while todo:
                cx, cy = todo.pop()
                edge |= cx in (0, w - 1) or cy in (0, h - 1)
                for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                    if 0 <= nx < w and 0 <= ny < h and (nx, ny) not in seen and (nx + x0, ny + y0) not in shape:
                        seen.add((nx, ny))
                        todo.append((nx, ny))
            n += not edge
    return n


def check_letters(mask, name, holes_wanted):
    """Refuses a word drawn as anything but its letters apart, left to right, each with the holes it should have."""
    found = sorted(shapes(mask), key=lambda s: min(x for x, _ in s))
    got = [holes(s) for s in found]
    if got != list(holes_wanted):
        raise SystemExit('%s: %d shapes with holes %s, not %d with %s: letters touch or a hole closed' %
                         (name, len(found), got, len(holes_wanted), list(holes_wanted)))


def logo_art(width, gap):
    """The logo above its GAMES line at width, one picture pixel a screen pixel, as rows of 0 black, 1 lime, 2 ivory:
    (rows, (top, height) of FOGJAW). The mascot is the whole picture's part reduced, each pixel the colour that
    covers most of it; FOGJAW is reduced a letter at a time and the letters put gap pixels apart, so that none
    touch, each with its holes kept (a closed one opened at its middle again)."""
    index, bands = logo_index()
    (_, m_end), (w_top, w_end), (g_top, _) = bands[-3], bands[-2], bands[-1]
    s = width / index.size[0]
    rows = cover(index, (0, 0, index.size[0], (m_end + w_top) // 2), width, round((m_end + w_top) // 2 * s))
    height = round((w_end + g_top) // 2 * s)
    rows += [[0] * width for _ in range(height - len(rows))]
    top, tall = round(w_top * s), round((w_end + 1 - w_top) * s)
    runs = ink_runs(index, w_top, w_end)
    left, right = round(runs[0][0] * s), round((runs[-1][1] + 1) * s)
    room = right - left - gap * (len(runs) - 1)
    wide = [b - a + 1 for a, b in runs]
    ws = [max(2, round(v * room / sum(wide))) for v in wide]
    while sum(ws) > room:
        ws[ws.index(max(ws))] -= 1
    while sum(ws) < room:
        ws[ws.index(min(ws))] += 1
    x = left
    for (a, b), w, want in zip(runs, ws, WORD_HOLES):
        letter = cover(index, (a, w_top, b + 1, w_end + 1), w, tall)
        mask = [[v == 2 for v in r] for r in letter]
        if want and holes({(cx, cy) for cy, r in enumerate(mask) for cx, v in enumerate(r) if v}) < want:
            src = index.crop((a, w_top, b + 1, w_end + 1)).load()
            for shape in shapes([[src[cx, cy] != 2 for cx in range(b + 1 - a)] for cy in range(w_end + 1 - w_top)]):
                xs, ys = [p[0] for p in shape], [p[1] for p in shape]
                if min(xs) > 0 and min(ys) > 0 and max(xs) < b - a and max(ys) < w_end - w_top:
                    letter[int(sum(ys) / len(ys) * tall / (w_end + 1 - w_top))][int(sum(xs) / len(xs) * w /
                                                                                   (b + 1 - a))] = 0
        for cy in range(tall):
            for cx in range(w):
                rows[top + cy][x + cx] = 2 if letter[cy][cx] == 2 else 0
        x += w + gap
    check_letters([[v == 2 for v in r] for r in rows[top:top + tall]], 'FOGJAW at %d wide' % width, WORD_HOLES)
    return rows, (top, tall)


def games_at(width):
    """Where GAMES goes under the logo at width, in the font: the left column of each letter, centred on the picture's
    own, and its top row, a row under the picture's (x list, y)."""
    index, bands = logo_index()
    (g_top, g_end), w_end = bands[-1], bands[-2][1]
    s = width / index.size[0]
    xs = [round((a + b + 1) / 2 * s) - 4 for a, b in ink_runs(index, g_top, g_end)]
    return xs, max(round(g_top * s), round((w_end + 1) * s) + 2)


def check_games(xs, y=0):
    """Refuses GAMES in the font at these columns unless its five letters are apart, the A's hole open."""
    font = font_bytes()
    w = max(xs) + 8
    mask = [[False] * w for _ in range(8)]
    for x, ch in zip(xs, 'GAMES'):
        for cx in range(8):
            col = font[(ord(ch) - 32) * 8 + cx]
            for cy in range(8):
                if col >> cy & 1:
                    mask[cy][x + cx] = True
    check_letters(mask, 'GAMES', (0, 1, 0, 0, 0))


def logo():
    """The logo above its GAMES line, LOGO_W wide, in its three colours (black, lime, ivory, then black to make 16):
    (width, height, palette, bytes, (x, y) for GAMES in the font). See logo_art. GAMES is the font's, a row under the
    wordmark, its 40 pixels centred where the logo's own were: at this size the picture's was 3 pixels tall and could
    not be read on a TV (the owner's KS3, 2026-11-30)."""
    rows, _ = logo_art(LOGO_W, LOGO_GAP)
    index, bands = logo_index()
    (g_top, g_end), w_end = bands[-1], bands[-2][1]
    runs = ink_runs(index, g_top, g_end)
    s = LOGO_W / index.size[0]
    games = (round((runs[0][0] + runs[-1][1]) / 2 * s) - 20, round(w_end * s) + 2)
    check_games([8 * i for i in range(5)])
    h = len(rows)
    out = bytearray()
    for x in range(LOGO_W):
        col = [rows[y][x] for y in range(h)] + [0] * (h % 2)
        for i in range(0, len(col), 2):
            out.append(col[i] | col[i + 1] << 4)
    return LOGO_W, h, [(0, 0, 0), LIME, IVORY] + [(0, 0, 0)] * 13, bytes(out), games


def logo_ident():
    """The launcher's ident: the logo IDENT_W wide (logo_art), packed as runs a column at a time, top to bottom: a
    byte a run, its colour (0 black, 1 lime, 2 ivory) in bits 6 and 7 and its length, 1 to 63, below; and GAMES in
    the font under it, spaced as the picture's: (width, height, bytes, GAMES's columns, its row)."""
    rows, _ = logo_art(IDENT_W, IDENT_GAP)
    xs, y = games_at(IDENT_W)
    check_games(xs)
    h = len(rows)
    out = bytearray()
    for x in range(IDENT_W):
        y0 = 0
        while y0 < h:
            c, n = rows[y0][x], 0
            while y0 < h and rows[y0][x] == c and n < 63:
                y0 += 1
                n += 1
            out.append(c << 6 | n)
    return IDENT_W, h, bytes(out), xs, y


def db(data, per=16):
    return '\n'.join('        db      ' + ','.join('$%02x' % b for b in data[i:i + per]) for i in range(0, len(data), per))


def make():
    lines = ['; Made by tools/install_art.py from assets/fogjaw/: do not edit. The font, the headings, the credits line',
             '; and the logo INSTALL.NEX draws, and its palette (see the script for the formats).', '']
    pal = [c for _, c in COLOURS]
    for i, (name, _) in enumerate(COLOURS):
        lines.append('%-15s equ %d' % (name, i))
    while len(pal) < RAMP_AT:
        pal.append((0, 0, 0))
    for i, (name, c) in enumerate(RAMPS):
        lines.append('%-15s equ %d' % (name, RAMP_AT + 4 * i))
        pal += ramp(c)
    while len(pal) < LOGO_AT:
        pal.append((0, 0, 0))
    lw, lh, lpal, ldata, games = logo()
    lines.append('%-15s equ %d' % ('R_LOGO', LOGO_AT))
    lines.append('%-15s equ %d' % ('LOGO_GAMES_X', games[0]))
    lines.append('%-15s equ %d' % ('LOGO_GAMES_Y', games[1]))
    pal += lpal
    lines.append('%-15s equ %d' % ('ART_COLOURS', len(pal)))
    lines += ['', 'art_palette:', db(b''.join(bytes(nine(c)) for c in pal)), '', 'art_font:', db(font_bytes(), 8)]
    images = {}
    for label, text, size in HEADINGS:
        images[label] = text_image(text, os.path.join(ASSETS, 'lilita-one.woff2'), size)
    for label, im in images.items():
        w, h, data = two_bit(im)
        lines += ['', '%s:  dw %d : db %d' % (label, w, h), db(data)]
    lines += ['', 'img_logo:  dw %d : db %d' % (lw, lh), db(ldata), '']
    return '\n'.join(lines) + '\n', images, (lw, lh, lpal, ldata, games)


def preview(path, images, logo_parts):
    lw, lh, lpal, ldata, _ = logo_parts
    rows = sum(im.size[1] + 4 for im in images.values()) + lh + 4
    sheet = Image.new('RGB', (max(max(im.size[0] for im in images.values()), lw) + 4, rows), (0, 0, 0))
    y = 2
    for label, im in images.items():
        col = Image.new('RGB', im.size, LIME)
        sheet.paste(col, (2, y), im.point(lambda v: min(3, (v * 3 + 127) // 255) * 85))
        y += im.size[1] + 4
    for x in range(lw):
        for yy in range(lh):
            b = ldata[x * ((lh + 1) // 2) + yy // 2]
            v = (b >> 4) if yy & 1 else (b & 15)
            sheet.putpixel((2 + x, y + yy), lpal[v])
    sheet.resize((sheet.size[0] * 4, sheet.size[1] * 4), Image.NEAREST).save(path)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--preview')
    a = ap.parse_args(argv)
    text, images, logo_parts = make()
    with open(OUT, 'w', newline='\n') as g:
        g.write(text)
    print('wrote %s' % OUT)
    if a.preview:
        preview(a.preview, images, logo_parts)
    return 0


if __name__ == '__main__':
    sys.exit(main())
