#!/usr/bin/env python3
"""Makes firmware/launcher_art.asm, all the art the NXC Games launcher (firmware/nxc.asm) carries: its own, and what
it draws of INSTALL.NEX's (firmware/install_art.asm), copied from there as it is, so that it carries none of the rest:

    python3 tools/launcher_art.py [--preview PNG]

Needs Pillow. The output is kept in the repository, so that building the launcher needs only sjasmplus.

- the big digits of the count of ready games, in Lilita One at the size of INSTALL.NEX's job names, each one bit a pixel
  (kept as two, as install_art.py's headings are: 0 or 3), all cut to the same rows so that they line up;
- the 8x8 icons: NEW and UPDATED marks for the list, the badges (a palette for colour sets or toggles, a picture frame
  for a set that needs more memory, a note for a language set, a star for trainers), and an ellipsis for a title cut
  short. Each is a byte a column, bit 0 the top row, as install_art.py's font is.

- copied from install_art.asm: the font, the .nxc title and the logo (with where GAMES goes under it);
- the ident's logo, twice as wide as the header's and drawn at that size, one picture pixel a screen pixel, its
  FOGJAW's letters two pixels apart (install_art.py's logo_ident, checked there), packed as runs of a colour a
  column at a time; and where GAMES's five letters go under it, in the font, each under the picture's own.

Every pixel is one colour or black: no anti-aliased edge (see install_art.py).
"""
import argparse, os, sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import install_art as ia  # noqa: E402

OUT = os.path.join(ia.ROOT, 'firmware', 'launcher_art.asm')
INSTALL_ART = os.path.join(ia.ROOT, 'firmware', 'install_art.asm')
COPIED = ('LOGO_GAMES_X', 'LOGO_GAMES_Y', 'art_font', 'img_title', 'img_logo')
DIGIT_SIZE = ia.JOB_SIZE

# 8 x 8, a row a string, '#' set
ICONS = {
    'icon_new': ['########', '#......#', '#.#..#.#', '#.##.#.#', '#.#.##.#', '#.#..#.#', '#......#', '########'],
    'icon_upd': ['########', '#......#', '#.#..#.#', '#.#..#.#', '#.#..#.#', '#..##..#', '#......#', '########'],
    'icon_palette': ['..####..', '.#....#.', '#.#..#.#', '#......#', '#.##...#', '#.##..#.', '.#...#..', '..###...'],
    'icon_frame': ['########', '#......#', '#.#....#', '#.##...#', '#.###.##', '#.######', '#......#', '########'],
    'icon_note': ['....##..', '....#.#.', '....#..#', '....#...', '..###...', '.####...', '.###....', '........'],
    'icon_star': ['...#....', '...#....', '..###...', '#######.', '.#####..', '..###...', '.##.##..', '.#...#..'],
    'icon_ellipsis': ['........', '........', '........', '........', '........', '##.##.##', '##.##.##', '........'],
}


def icon_bytes(rows):
    return bytes(sum(1 << y for y in range(8) if rows[y][x] == '#') for x in range(8))


def digits():
    """Each digit as (width, height, two-bit bytes), on the same rows: drawn at one place, cut to its own columns
    and to the rows all of them use, a pixel round."""
    f = ImageFont.truetype(os.path.join(ia.ASSETS, 'lilita-one.woff2'), DIGIT_SIZE)
    ims = []
    for d in '0123456789':
        im = Image.new('L', (3 * DIGIT_SIZE, 3 * DIGIT_SIZE), 0)
        ImageDraw.Draw(im).text((DIGIT_SIZE, DIGIT_SIZE), d, font=f, fill=255)
        ims.append(im.point(lambda v: 255 if v >= 128 else 0))
    top = min(im.getbbox()[1] for im in ims) - 1
    bottom = max(im.getbbox()[3] for im in ims) + 1
    out = []
    for im in ims:
        left, _, right, _ = im.getbbox()
        out.append(ia.two_bit(im.crop((left - 1, top, right + 1, bottom))))
    return out


def copied():
    """install_art.asm's lines for COPIED: an equ, or a label and its lines to the next blank one."""
    lines = open(INSTALL_ART).read().split('\n')
    out = []
    for name in COPIED:
        at = next(i for i, l in enumerate(lines) if l.startswith(name + ' ') or l.startswith(name + ':'))
        end = at + 1
        if lines[at].startswith(name + ':'):
            while end < len(lines) and lines[end].strip():
                end += 1
        out += lines[at:end] + ([''] if end > at + 1 else [])
    return out


def make():
    lines = ['; Made by tools/launcher_art.py: do not edit. All the launcher\'s art: the big digits of the count and',
             '; the 8x8 icons (see the script for the formats), then install_art.asm\'s font, title and logo, copied.', '']
    ds = digits()
    lines.append('%-15s equ %d' % ('DIGIT_H', ds[0][1]))
    lines += ['', 'img_digits:', '        dw      ' + ','.join('img_d%d' % d for d in range(10))]
    for d, (w, h, data) in enumerate(ds):
        lines += ['', 'img_d%d:  dw %d : db %d' % (d, w, h), ia.db(data)]
    for name, rows in ICONS.items():
        lines += ['', '%s:' % name, ia.db(icon_bytes(rows), 8)]
    w, h, runs, xs, y = ia.logo_ident()
    lines += ['', '%-15s equ %d' % ('IDENT_LOGO_W', w), '%-15s equ %d' % ('IDENT_LOGO_H', h),
              '%-15s equ %d' % ('IDENT_GAMES_Y', y), '', 'ident_games_x:', ia.db(bytes(xs)),
              '', 'img_logo_ident:', ia.db(runs)]
    lines += ['', '; copied from install_art.asm'] + copied()
    return '\n'.join(lines).rstrip('\n') + '\n', ds


def preview(path, ds):
    w = sum(d[0] + 2 for d in ds) + 8 * 10 * len(ICONS)
    sheet = Image.new('RGB', (w + 4, max(d[1] for d in ds) + 20), (0, 0, 0))
    x = 2
    for dw, dh, data in ds:
        per = (dh + 3) // 4
        for cx in range(dw):
            for y in range(dh):
                if data[cx * per + y // 4] >> (2 * (y % 4)) & 3:
                    sheet.putpixel((x + cx, 2 + y), ia.LIME)
        x += dw + 2
    for rows in ICONS.values():
        for y, row in enumerate(rows):
            for cx, c in enumerate(row):
                if c == '#':
                    sheet.putpixel((x + cx, 2 + y), ia.IVORY)
        x += 10
    sheet.resize((sheet.size[0] * 4, sheet.size[1] * 4), Image.NEAREST).save(path)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--preview')
    a = ap.parse_args(argv)
    text, ds = make()
    with open(OUT, 'w', newline='\n') as g:
        g.write(text)
    print('wrote %s' % OUT)
    if a.preview:
        preview(a.preview, ds)
    return 0


if __name__ == '__main__':
    sys.exit(main())
