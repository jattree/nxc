#!/usr/bin/env python3
"""Add a released pair to the catalogue, or recount the catalogue's totals after a merge.

    catalogue_add.py add PATCH.nxc RECIPE.nxcr "Release (year)(publisher)" [--name NAME]
        copies the pair to patches/RELEASE/NAME.nxc and .nxcr (NAME: the patch's INF1 title), and PATCH.nxb, its
        picture pack, as NAME.nxb if its INF1 names one (checked as tools/make_release.py checks it), writes its .nfo
        (make_nfo), appends its patches/manifest.tsv row (with the pack's MD5 in its fifth column), puts its row in
        docs/NXCR-CATALOGUE.md's table, then recounts.
    catalogue_add.py recount
        README.md's "There are N patches so far, for M games" from the manifest, and docs/NXCR-CATALOGUE.md's opening
        totals from its own table, the target and view combinations from the recipes. Run it after merging main into a
        catalogue branch: the two branches' new rows then add up instead of conflicting.
    catalogue_add.py row RECIPE.nxcr "Release ..."    print the table row a recipe gives (no file changed)

A row: Targets, Views and Assets counted in the recipe; Editable = assets with access "editable"; Gameplay and audio =
the asset kinds but loading pictures and trainer tables ("—" when none); Loading picture = a loading-screen codec asset;
Trainer table = an nxc.trainers@1 asset ("Yes", else "—", as the table has always marked them).
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import nxc  # noqa: E402
import make_nfo  # noqa: E402
import make_release  # noqa: E402

MANIFEST = ROOT / 'patches' / 'manifest.tsv'
CATALOGUE = ROOT / 'docs' / 'NXCR-CATALOGUE.md'
README = ROOT / 'README.md'
LOADING = {'nxc.spectrum-loading-screen@1'}
TRAINERS = {'nxc.trainers@1'}
INTRO = re.compile(r'This pass checked ([\d,]+) released patches against ([\d,]+) supported original file sets\. It '
                   r'reconstructed ([\d,]+) target and view combinations\. The ([\d,]+) asset entries include ([\d,]+) '
                   r'with verified edit footprints\. The other ([\d,]+) can be exported')
GAMEPLAY = re.compile(r'([\d,]+) games have mapped gameplay art, a title, a menu, a palette or audio\. The other ([\d,]+) '
                      r'currently expose')
COUNT = re.compile(r'There are ([\d,]+) patches so far, for ([\d,]+) games\.')


def n(x):
    return '{:,}'.format(x)


def row(recipe, release):
    """The NXCR-CATALOGUE.md table row for a recipe."""
    d = json.loads(Path(recipe).read_bytes())
    a = d['assets'].values()
    kinds = sorted({x.get('kind') for x in a if x.get('codec') not in LOADING | TRAINERS and x.get('kind')})
    return '| %s | %d | %d | %d | %d | %s | %s | %s |' % (
        release, len(d['targets']), len(d['views']), len(d['assets']), sum(1 for x in a if x.get('access') == 'editable'),
        ', '.join(kinds) or '—', 'Yes' if any(x.get('codec') in LOADING for x in a) else '—',
        'Yes' if any(x.get('codec') in TRAINERS for x in a) else '—')


def table(text):
    """(rows as cell lists, index of the separator line, index after the last row) of the catalogue's table."""
    lines = text.split('\n')
    start = next(i for i, l in enumerate(lines) if l.startswith('| --- '))
    end = start + 1
    while end < len(lines) and lines[end].startswith('| '):
        end += 1
    return [[c.strip() for c in l.strip().strip('|').split('|')] for l in lines[start + 1:end]], start, end


def recount():
    """Rewrite README.md's count and the catalogue's opening totals. -> the numbers written."""
    rows = [l for l in MANIFEST.read_text(encoding='utf-8').splitlines()[1:] if l.strip()]
    games = len({r.split('\t')[0].split('/')[0] for r in rows})
    text = README.read_text(encoding='utf-8')
    if not COUNT.search(text):
        raise SystemExit('README.md: no "There are N patches so far, for M games." line')
    README.write_text(COUNT.sub('There are %d patches so far, for %d games.' % (len(rows), games), text), encoding='utf-8',
                      newline='')
    text = CATALOGUE.read_text(encoding='utf-8')
    cells, _, _ = table(text)
    recipes = [json.loads(p.read_bytes()) for p in MANIFEST.parent.glob('*/*.nxcr')]
    combos = sum(len(v['targets']) for d in recipes for v in d['views'].values())
    files = sum(int(c[1]) for c in cells)
    assets = sum(int(c[3]) for c in cells)
    editable = sum(int(c[4]) for c in cells)
    gameplay = sum(1 for c in cells if c[5] != '—')
    text = INTRO.sub('This pass checked %s released patches against %s supported original file sets. It reconstructed %s '
                     'target and view combinations. The %s asset entries include %s with verified edit footprints. The '
                     'other %s can be exported' % (n(len(cells)), n(files), n(combos), n(assets), n(editable),
                                                   n(assets - editable)), text)
    text = GAMEPLAY.sub('%d games have mapped gameplay art, a title, a menu, a palette or audio. The other %d currently '
                        'expose' % (gameplay, len(cells) - gameplay), text)
    CATALOGUE.write_text(text, encoding='utf-8', newline='')
    return dict(patches=len(rows), games=games, rows=len(cells), files=files, combos=combos, assets=assets,
                editable=editable, gameplay=gameplay)


def add(patch, recipe, release, name=None):
    data = Path(patch).read_bytes()
    name = name or nxc.text_fields(data, b'INF1').get('title')
    if not name:
        raise SystemExit('%s: no INF1 title; give --name' % patch)
    folder = ROOT / 'patches' / release
    dst = folder / (name + '.nxc')
    if dst.exists():                            # a folder may hold patches for several releases of its game, each under its own name
        raise SystemExit('%s exists already' % dst.relative_to(ROOT))
    pack = Path(patch).with_suffix(make_release.PACK_TYPE)
    pack_md5 = hashlib.md5(pack.read_bytes()).hexdigest() if pack.is_file() else ''
    try:
        if not make_release.check_pack(str(patch), pack_md5):      # its .nxb, if its INF1 names one
            pack_md5 = ''
    except make_release.Refused as e:
        raise SystemExit(str(e)) from None
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(patch, dst)
    shutil.copyfile(recipe, folder / (name + '.nxcr'))
    if pack_md5:
        shutil.copyfile(pack, folder / (name + make_release.PACK_TYPE))
    (folder / (name + '.nfo')).write_bytes(make_nfo.nfo(data, dst.stem).encode('ascii'))
    doc = json.loads(Path(recipe).read_bytes())
    first = next(iter(doc['targets'].values()))['files'][0]['name'] if isinstance(doc['targets'], dict) else ''
    text = MANIFEST.read_text(encoding='utf-8')
    nl = '\r\n' if '\r\n' in text else '\n'
    if not text.endswith(nl):
        text += nl
    text += '%s/%s\t%s\t%s\t%s%s%s' % (release, dst.name, name, first, hashlib.md5(data).hexdigest(),
                                      '\t' + pack_md5 if pack_md5 else '', nl)
    MANIFEST.write_text(text, encoding='utf-8', newline='')
    text = CATALOGUE.read_text(encoding='utf-8')
    cells, start, end = table(text)
    lines = text.split('\n')
    body = lines[start + 1:end] + [row(recipe, release)]
    body.sort(key=lambda l: l.strip().strip('|').split('|')[0].strip().casefold())
    lines[start + 1:end] = body
    CATALOGUE.write_text('\n'.join(lines), encoding='utf-8', newline='')
    return recount()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('add')
    p.add_argument('patch'); p.add_argument('recipe'); p.add_argument('release'); p.add_argument('--name')
    p = sub.add_parser('recount')
    p = sub.add_parser('row')
    p.add_argument('recipe'); p.add_argument('release')
    a = ap.parse_args(argv)
    if a.cmd == 'row':
        print(row(a.recipe, a.release))
    elif a.cmd == 'recount':
        print(json.dumps(recount()))
    else:
        print(json.dumps(add(a.patch, a.recipe, a.release, a.name)))


if __name__ == '__main__':
    main()
