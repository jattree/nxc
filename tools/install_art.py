#!/usr/bin/env python3
"""Makes firmware/install_art.asm, the pictures and the font INSTALL.NEX draws on Layer 2, from assets/fogjaw/:

    python3 tools/install_art.py [--preview PNG]

Needs Pillow. The output is kept in the repository, so that building INSTALL.NEX needs only sjasmplus.

- the font: Press Start 2P (the pixel font of fogjawgames.com), characters 32 to 126, 8 by 8, a byte for each
  column, bit 0 the top row;
- the headings, drawn in Lilita One (the site's label font): ".nxc" and the four jobs' names;
- the credits line, in Rubik;
- the Fogjaw logo, small, from fogjaw-logo.png.

A heading or the credits is two bits a pixel, its four levels drawn as four colours of a ramp (black to lime, or to
ivory); the logo is four bits a pixel with colours of its own. Both are kept a column at a time, top to bottom, as
Layer 2's 320x256 mode lays out its memory. The palette is RGB333 with the Next's ninth bit, two bytes a colour.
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
    ('C_BLACK', (0, 0, 0)), ('C_LIME', LIME), ('C_IVORY', IVORY), ('C_GREY', (0x92, 0x92, 0x80)),
    ('C_DARK', (0x24, 0x24, 0x24)), ('C_RED', (0xff, 0x49, 0x24)), ('C_DIM', (0x6d, 0x92, 0x00)),
    ('C_PANEL', (0x12, 0x12, 0x12)),
]
RAMPS = [('R_LIME', LIME), ('R_IVORY', IVORY), ('R_GREY', (0xb6, 0xb6, 0xa0))]
RAMP_AT = 8
LOGO_AT = 32
TITLE_SIZE, JOB_SIZE, CREDIT_SIZE = 46, 22, 11
HEADINGS = [('img_title', '.nxc', TITLE_SIZE), ('img_install', 'INSTALL', JOB_SIZE), ('img_update', 'UPDATE', JOB_SIZE),
            ('img_remove', 'REMOVE', JOB_SIZE), ('img_quit', 'QUIT', JOB_SIZE), ('img_done', 'Done', JOB_SIZE),
            ('img_stopped', 'Stopped', JOB_SIZE)]
CREDITS = 'Built with NexClash by Dean Woodyatt (Bleugh.biz)'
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


def text_image(text, font, size, pad=1):
    """A grey image of the text, cropped to its ink, with pad pixels round it."""
    f = ImageFont.truetype(font, size)
    l, t, r, b = f.getbbox(text)
    im = Image.new('L', (r - l + 2 * pad, b - t + 2 * pad), 0)
    ImageDraw.Draw(im).text((pad - l, pad - t), text, font=f, fill=255)
    return im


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


def logo():
    """The logo, LOGO_W wide, as up to 16 colours of its own: (width, height, palette, bytes)."""
    im = Image.open(os.path.join(ASSETS, 'fogjaw-logo.png')).convert('RGB')
    h = round(im.size[1] * LOGO_W / im.size[0])
    im = im.resize((LOGO_W, h), Image.LANCZOS)
    q = im.quantize(colors=16, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    pal = q.getpalette()[:48]
    # black first, so that the logo's ground is index 0 of its colours
    cols = [tuple(pal[i:i + 3]) for i in range(0, 48, 3)]
    order = sorted(range(16), key=lambda i: sum(cols[i]))
    remap = {old: new for new, old in enumerate(order)}
    px = q.load()
    out = bytearray()
    for x in range(LOGO_W):
        col = [remap[px[x, y]] for y in range(h)] + [0] * (h % 2)
        for i in range(0, len(col), 2):
            out.append(col[i] | col[i + 1] << 4)
    return LOGO_W, h, [cols[i] for i in order], bytes(out)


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
    lw, lh, lpal, ldata = logo()
    lines.append('%-15s equ %d' % ('R_LOGO', LOGO_AT))
    pal += lpal
    lines.append('%-15s equ %d' % ('ART_COLOURS', len(pal)))
    lines += ['', 'art_palette:', db(b''.join(bytes(nine(c)) for c in pal)), '', 'art_font:', db(font_bytes(), 8)]
    images = {}
    for label, text, size in HEADINGS:
        images[label] = text_image(text, os.path.join(ASSETS, 'lilita-one.woff2'), size)
    images['img_credits'] = text_image(CREDITS, os.path.join(ASSETS, 'rubik.woff2'), CREDIT_SIZE)
    for label, im in images.items():
        w, h, data = two_bit(im)
        lines += ['', '%s:  dw %d : db %d' % (label, w, h), db(data)]
    lines += ['', 'img_logo:  dw %d : db %d' % (lw, lh), db(ldata), '']
    return '\n'.join(lines) + '\n', images, (lw, lh, lpal, ldata)


def preview(path, images, logo_parts):
    lw, lh, lpal, ldata = logo_parts
    rows = sum(im.size[1] + 4 for im in images.values()) + lh + 4
    sheet = Image.new('RGB', (max(max(im.size[0] for im in images.values()), lw) + 4, rows), (0, 0, 0))
    y = 2
    for label, im in images.items():
        c = IVORY if label in ('img_credits',) else LIME
        col = Image.new('RGB', im.size, c)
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
