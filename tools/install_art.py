#!/usr/bin/env python3
"""Makes firmware/install_art.asm, the pictures and the font INSTALL.NEX draws on Layer 2, from assets/fogjaw/:

    python3 tools/install_art.py [--preview PNG]

Needs Pillow. The output is kept in the repository, so that building INSTALL.NEX needs only sjasmplus.

- the font: Press Start 2P (the pixel font of fogjawgames.com), characters 32 to 126, 8 by 8, a byte for each
  column, bit 0 the top row; all the small text, the credits too, is drawn in it, one solid colour a line;
- the headings, drawn in Lilita One (the site's label font): ".nxc" and the jobs' names, a pixel more between
  letters than the font has, so that none touch;
- the Fogjaw logo, small, from fogjaw-logo.png, in its own three colours: each pixel the one that covers most of
  that pixel's part of the picture, so that the wordmark has no edge of a shade between. Its last line, GAMES, is
  left out: at this size it was 3 pixels tall and could not be read on a TV (the owner's KS3, 2026-11-30), so
  INSTALL.NEX writes GAMES under the wordmark in the font, centred where the logo had it (LOGO_GAMES_X, _Y);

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


def logo():
    """The logo above its GAMES line, LOGO_W wide, in its three colours (black, lime, ivory, then black to make 16):
    (width, height, palette, bytes, (x, y) for GAMES in the font). Each pixel takes the colour that covers most of
    its part of the full-size picture. GAMES goes a row below the wordmark, its 40 pixels centred where the logo's
    own were."""
    src = Image.open(os.path.join(ASSETS, 'fogjaw-logo.png')).convert('RGBA')
    ground = Image.new('RGBA', src.size, (0, 0, 0, 255))
    ground.alpha_composite(src)
    *_, (_, word_end), (games_top, games_end) = ink_bands(ground.convert('RGB'))    # the mascot, FOGJAW, GAMES
    grey = ground.convert('L').load()
    inked = [x for x in range(src.size[0]) if any(grey[x, y] > 60 for y in range(games_top, games_end + 1))]
    scale = LOGO_W / src.size[0]
    games = (round((inked[0] + inked[-1]) / 2 * scale) - 20, round(word_end * scale) + 2)
    ground = ground.crop((0, 0, src.size[0], (word_end + games_top) // 2))
    cols = [(0, 0, 0), LIME, IVORY]
    pal = Image.new('P', (1, 1))
    pal.putpalette([v for c in cols for v in c] + [0] * (768 - 3 * len(cols)))
    nearest = ground.convert('RGB').quantize(palette=pal, dither=Image.Dither.NONE)
    index = Image.frombytes('L', nearest.size, nearest.tobytes())
    h = round(ground.size[1] * LOGO_W / ground.size[0])
    cover = [index.point(lambda v, i=i: 255 if v == i else 0).resize((LOGO_W, h), Image.BOX).load()
             for i in range(len(cols))]
    out = bytearray()
    for x in range(LOGO_W):
        col = [max(range(len(cols)), key=lambda i: cover[i][x, y]) for y in range(h)] + [0] * (h % 2)
        for i in range(0, len(col), 2):
            out.append(col[i] | col[i + 1] << 4)
    return LOGO_W, h, cols + [(0, 0, 0)] * (16 - len(cols)), bytes(out), games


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
