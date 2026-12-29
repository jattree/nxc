#!/usr/bin/env python3
"""The name and the notes of a release cut from main (.github/workflows/release.yml), from a built release folder:

    python3 tools/cut_release.py RELEASE_DIR --notes FILE [--site URL] [--repo OWNER/NAME] [--date YYYY-MM-DD]

Prints lines for a GitHub workflow's output. `new=yes`, `tag=` and `title=`: a release to make. `new=no`: the newest
one published has the same files already (a release's id is made from its files: make_release.release_id), so this
merge changed nothing a player gets; and `site=TAG` too if the site does not offer that one yet, its last layout having
been cut short. Refused if the newest one published is not in this commit's history: this commit is the older then.
GitHub's own list of releases is what counts, asked with gh; the site's answer may be ten minutes old.

The tag is vYYYY.MM.DD, and .2, .3 and on after a day's first. The notes list the games new and changed since the
newest release published, by patches/manifest.tsv, and whether the launcher or the loader changed."""
import argparse, datetime, json, os, re, subprocess, sys, urllib.error, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import make_release  # noqa: E402

SITE = 'http://updates.fogjaw.com'
MANIFEST = 'patches/manifest.tsv'
SIGNED = 'nxc-update.txt'       # a release's signed announcement, which names its id
TAG = re.compile(r'v(\d{4})\.(\d\d)\.(\d\d)(?:\.(\d+))?')
NAMES_MAX = 60                  # games named in a list of the notes: more are counted
WIFI_SINCE = '2026.12.29'       # the first release whose launcher can put a new one in its place (nxc_sign.NEEDS)


class Refused(Exception):
    pass


def git(*args, root=ROOT):
    r = subprocess.run(['git', '-C', root] + list(args), capture_output=True)
    if r.returncode:
        raise Refused('git %s: %s' % (' '.join(args), r.stderr.decode('utf-8', 'replace').strip()))
    return r.stdout


def gh(*args):
    """What the GitHub CLI prints. Refused if it fails: no answer is not "nothing published"."""
    r = subprocess.run(['gh'] + list(args), capture_output=True)
    if r.returncode:
        raise Refused('gh %s: %s' % (' '.join(args), r.stderr.decode('utf-8', 'replace').strip()))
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


def published(repo, ask=gh):
    """(tag, id as "DATE SHORT") of the newest release published (None: none; its id None: it was not signed)."""
    found = {r['tag_name']: [a['name'] for a in r['assets']]
             for r in json.loads(ask('api', 'repos/%s/releases?per_page=100' % repo))
             if order(r['tag_name']) and not r['draft'] and not r['prerelease']}
    if not found:
        return None
    tag = max(found, key=order)
    if SIGNED not in found[tag]:
        return tag, None
    text = ask('release', 'download', tag, '--repo', repo, '-p', SIGNED, '-O', '-')
    m = re.search(rb'^release (\d{4}-\d\d-\d\d [0-9a-f]{7})\r$', text, re.M)
    if not m:
        raise Refused('%s of %s names no release' % (SIGNED, tag))
    return tag, m.group(1).decode()


def site_release(url):
    """The id the site's nxc/latest gives, as "DATE SHORT" (None: no answer, or not one)."""
    try:
        with urllib.request.urlopen(url.rstrip('/') + '/nxc/latest', timeout=30) as r:
            m = re.match(rb'(\d{4}-\d\d-\d\d)-([0-9a-f]{7})\r\n', r.read(200))
    except (OSError, urllib.error.URLError):
        return None
    return '%s %s' % (m.group(1).decode(), m.group(2).decode()) if m else None


def games(manifest):
    """{patch's path: (title, md5s)} of a manifest.tsv's text: the patch's, and its picture pack's if it has one."""
    out = {}
    for line in manifest.splitlines()[1:]:
        cells = line.split('\t')
        if len(cells) >= 4:
            out[cells[0]] = (cells[1], ' '.join(cells[3:5]).strip())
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
    out += ['', '**To update:** copy the whole `nxc-install` folder to the top of the SD card, open `nxc-install/INSTALL.NEX` '
            'in the Browser and choose **2 UPDATE** (**1 INSTALL** the first time).',
            '', '**Or over Wi-Fi,** if the NXC on your card is a release of %s or later: open NXC Games and press U. '
            'An older one cannot replace itself, so it needs INSTALL.NEX this once.' % WIFI_SINCE,
            '', 'The package holds %d patches for %d games. Supply your own matching game files.'
            % (len(new), len({t for t, _ in new.values()})), '']
    return '\n'.join(out)


def cut(release, notes_file, site=SITE, day=None, repo='jattree/nxc', root=ROOT, ask=gh):
    """The lines for the workflow; the notes written if there is something new."""
    rid = make_release.read_list(os.path.join(release, make_release.LIST))[0][len('NXC release '):]
    last, last_id = published(repo, ask) or (None, None)
    if last_id and last_id.split()[1] == rid.split()[1]:
        return ['new=no'] + ['site=%s' % last] * (site_release(site) != last_id)
    if last and subprocess.run(['git', '-C', root, 'merge-base', '--is-ancestor', last, 'HEAD'],
                               capture_output=True).returncode:
        raise Refused('%s is published and is not in the history of this commit: release a newer one' % last)
    day = day or datetime.datetime.now(datetime.timezone.utc).date()
    tag = next_tag(git('tag', root=root).decode().split(), day)
    with open(os.path.join(root, MANIFEST), encoding='utf-8') as g:
        new = games(g.read())
    old, launcher, loader = {}, True, True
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
