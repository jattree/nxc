#!/usr/bin/env python3
"""The name and the notes of a release cut from main (.github/workflows/release.yml), from a built release folder:

    python3 tools/cut_release.py RELEASE_DIR --notes FILE [--site URL] [--date YYYY-MM-DD]

Prints lines for a GitHub workflow's output: `new=yes` or `new=no`, then `tag=` and `title=`. A release's id is made
from its files (make_release.release_id), so `new=no` is a merge that changed nothing a player gets: the site already
offers a release of the same files (nxc/latest). The tag is vYYYY.MM.DD, and .2, .3 and on after a day's first.

The notes list the games new and changed since the last release that main holds, by patches/manifest.tsv, and whether
the launcher or the loader changed."""
import argparse, datetime, os, re, subprocess, sys, urllib.error, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import make_release  # noqa: E402

SITE = 'http://updates.fogjaw.com'
MANIFEST = 'patches/manifest.tsv'
TAG = re.compile(r'v(\d{4})\.(\d\d)\.(\d\d)(?:\.(\d+))?')
NAMES_MAX = 60                  # games named in a list of the notes: more are counted


class Refused(Exception):
    pass


def git(*args, root=ROOT):
    r = subprocess.run(['git', '-C', root] + list(args), capture_output=True)
    if r.returncode:
        raise Refused('git %s: %s' % (' '.join(args), r.stderr.decode('utf-8', 'replace').strip()))
    return r.stdout


def order(tag):
    """A release tag's place among the others (None: not one)."""
    m = TAG.fullmatch(tag)
    return tuple(int(x or 1) for x in m.groups()) if m else None


def next_tag(tags, day):
    """The tag of a release cut on day (a date): the first of the day vYYYY.MM.DD, then .2, .3 and on."""
    base = 'v' + day.strftime('%Y.%m.%d')
    same = [order(t)[3] for t in tags if order(t) and order(t)[:3] == (day.year, day.month, day.day)]
    return '%s.%d' % (base, max(same) + 1) if same else base


def site_release(url):
    """The id the site's nxc/latest gives, as "DATE SHORT" (None: no answer, or not one)."""
    try:
        with urllib.request.urlopen(url.rstrip('/') + '/nxc/latest', timeout=30) as r:
            m = re.match(rb'(\d{4}-\d\d-\d\d)-([0-9a-f]{7})\r\n', r.read(200))
    except (OSError, urllib.error.URLError):
        return None
    return '%s %s' % (m.group(1).decode(), m.group(2).decode()) if m else None


def games(manifest):
    """{patch's path: (title, md5)} of a manifest.tsv's text."""
    out = {}
    for line in manifest.splitlines()[1:]:
        cells = line.split('\t')
        if len(cells) >= 4:
            out[cells[0]] = (cells[1], cells[3])
    return out


def changes(old, new):
    """(titles new, titles changed, titles gone) between two games(): a title is new if none of its patches was there."""
    had, has = {t for t, _ in old.values()}, {t for t, _ in new.values()}
    changed = {t for p, (t, m) in new.items() if t in had and old.get(p, (t, None))[1] != m}
    return sorted(has - had, key=str.lower), sorted(changed, key=str.lower), sorted(had - has, key=str.lower)


def listed(titles):
    more = len(titles) - NAMES_MAX
    return ', '.join(titles[:NAMES_MAX]) + (' and %d more' % more if more > 0 else '')


def notes(repo, tag, old, new, launcher, loader):
    """The release's notes (Markdown)."""
    fresh, changed, gone = changes(old, new)
    out = ['**[Download nxc-install.zip](https://github.com/%s/releases/download/%s/nxc-install.zip)**. This is the '
           'ready-to-use package for the Spectrum Next.' % (repo, tag), '']
    for head, titles in (('New', fresh), ('Changed', changed), ('Taken out', gone)):
        if titles:
            out.append('- **%s (%d):** %s.' % (head, len(titles), listed(titles)))
    parts = [name for name, yes in (('the launcher (NXC Games)', launcher), ('the loader', loader)) if yes]
    if parts:
        out.append('- **Also new:** %s.' % ' and '.join(parts))
    if not (fresh or changed or gone or parts):
        out.append('- The games are the same as before. Preview clips or help files changed.')
    out += ['', '**To update over Wi-Fi:** open NXC Games and press U. If it says the release needs INSTALL.NEX, update by SD card '
            'this once.',
            '', '**To update by SD card:** copy the whole `nxc-install` folder to the top of the card, open '
            '`nxc-install/INSTALL.NEX` in the Browser and choose **2 UPDATE** (**1 INSTALL** the first time).',
            '', 'The package holds %d patches for %d games. Supply your own matching game files.'
            % (len(new), len({t for t, _ in new.values()})), '']
    return '\n'.join(out)


def last_release(root=ROOT):
    """The newest release tag that HEAD holds (None: none)."""
    tags = [t for t in git('tag', '--merged', 'HEAD', root=root).decode().split() if order(t)]
    return max(tags, key=order) if tags else None


def cut(release, notes_file, site=SITE, day=None, repo='jattree/nxc', root=ROOT):
    """The lines for the workflow; the notes written if there is something new."""
    rid = make_release.read_list(os.path.join(release, make_release.LIST))[0][len('NXC release '):]
    live = site_release(site) if site else None
    if live and live.split()[1] == rid.split()[1]:
        return ['new=no']
    day = day or datetime.datetime.now(datetime.timezone.utc).date()
    tag = next_tag(git('tag', root=root).decode().split(), day)
    with open(os.path.join(root, MANIFEST), encoding='utf-8') as g:
        new = games(g.read())
    old, launcher, loader, last = {}, True, True, last_release(root)
    if last:
        old = games(git('show', '%s:%s' % (last, MANIFEST), root=root).decode('utf-8'))
        differ = git('diff', '--name-only', last, 'HEAD', '--', 'sdcard/dot', root=root).decode().split()
        launcher, loader = 'sdcard/dot/NXC' in differ, 'sdcard/dot/NEXCLASH' in differ
    with open(notes_file, 'w', encoding='utf-8') as g:
        g.write(notes(repo, tag, old, new, launcher, loader))
    fresh, changed, _ = changes(old, new)
    title = 'NXC %s' % tag[1:]
    if fresh or changed:
        title += ': ' + ', '.join(['%d new game%s' % (len(fresh), 's' * (len(fresh) != 1))] * bool(fresh)
                                  + ['%d changed' % len(changed)] * bool(changed))
    return ['new=yes', 'tag=%s' % tag, 'title=%s' % title]


def main(argv=None):
    ap = argparse.ArgumentParser(prog='cut_release.py', description='Name a release cut from main and write its notes.')
    ap.add_argument('release', metavar='RELEASE_DIR')
    ap.add_argument('--notes', required=True, metavar='FILE')
    ap.add_argument('--site', default=SITE, help='the updates site (default %(default)s)')
    ap.add_argument('--repo', default=os.environ.get('GITHUB_REPOSITORY', 'jattree/nxc'))
    ap.add_argument('--date', type=datetime.date.fromisoformat, help='the day in the tag (default: today, UTC)')
    a = ap.parse_args(argv)
    try:
        print('\n'.join(cut(a.release, a.notes, a.site, a.date, a.repo)))
    except (Refused, OSError) as e:
        print('Refused: %s' % e, file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
