#!/usr/bin/env python3
"""The launcher's clips for the whole catalogue, in one command: for every published patch with a recording, capture
(tools/show_capture.py), choose the stretch, encode into show/ (tools/show_pack.py) and pack; then a coverage table.

    show_batch.py [--work ~/Dev_Projects/nexclash/show-work] [--jobs 6] [--only NAME_OR_FOLDER ...] [--force] [--retry-failed]

Nothing is chosen by hand: the stretch, the crop and the wipe's moment are automatic, the build is the patch's Enhanced
colours where it has them, and a recording that does not stay in step is replaced by the game's next one.
tools/show_picks.json, keyed by the patch folder, may give a game another stretch, recording or build, or skip it.

Safe to rerun and to stop: each game's outcome is kept in WORK/batch/<name>.json with a key of its inputs (the patch,
the game file, the recordings, the build, its picks and CAPTURE_VERSION), and a game whose key has not changed is not
captured again. A game stopped part way has no outcome yet, so a rerun takes it up. Games that failed for a reason the
batch does not know are tried again with --retry-failed; --force captures every game again.

Writes show/<patch folder>/*.shw (the clips: rendered pixels only), show/COVERAGE.md (the table), and in WORK the frames
and builds, which never leave the build machine. Needs SkoolKit 10.1, Pillow, numpy, OverSpec and the reference files:

    uv run --with skoolkit==10.1 --with pillow --with numpy python3 tools/show_batch.py
"""
import argparse, concurrent.futures, filecmp, glob, hashlib, json, os, re, shutil, sys, time, traceback, zlib
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
os.environ.setdefault('NXC_ZX0_DIR', os.path.expanduser('~/Dev_Projects/ZXNext_Tools/ZX0/src'))   # before nxc reads it
import make_release, nxc, show_pack as S  # noqa: E402

CAPTURE_VERSION = 5          # bump when the capture or the encoder changes what they make: every game is made again
TRIES = 3                    # recordings tried for a game, the best first
MIN_FRAMES = 400             # a recording shorter than this is not tried
SNAPSHOTS = ('.z80', '.sna')
REASONS = {                  # the coverage table's reasons, by the words of the capture's error
    'stays nearly in step': 'drift', 'never reaches its start': 'start not matched', 'too short': 'recording too short',
    'nxc.py': 'build failed', 'time limit': 'over the time limit', 'recording moves': 'nothing moves'}
SOURCES = {'enhanced': 'NexClash, Enhanced', 'default': 'NexClash', 'original': 'original game'}
DRIFT = """
## Drift, and the wipes

- A reel no longer needs our build to stay in step with its recording: it starts from the recording's own state at the
  clip's first frame and is accepted when it is lively. Drift (random numbers taken from the Z80's R register or from
  timing, which the patch's hooks move) now only decides where a wipe comes free: a still wipe needs a frame where the
  build's memory matches the recording's, a live wipe 4 seconds of them.
- Port-read replay would make wipes free everywhere: feed our build the recording's own input values (each IN, in
  order) and the original's R at each LD A,R of the game's code, hook code excluded, instead of key states, as the
  toolkit's verifiers do. It needs a replay mode in OverSpec for Next programs.
"""


def say(*a):
    print(*a, flush=True)


def slug(folder):
    return re.sub(r'[^a-z0-9]+', '_', folder.lower()).strip('_')[:60]


def md5_file(path, cache):
    st = os.stat(path)
    hit = cache.get(path)
    if hit and hit[0] == st.st_size and hit[1] == st.st_mtime:
        return hit[2]
    with open(path, 'rb') as f:
        h = hashlib.md5(f.read()).hexdigest()
    cache[path] = (st.st_size, st.st_mtime, h)
    return h


# The options that change what a game looks like, switched on for its reel with its Enhanced colours: by name, as the
# patches' menus give them. Not cheats, speed, sound, keys or language, and not those that turn a look back to the
# original's ("Original colours", "Backdrop off").
VISUAL_SETS = ('enhanced', 'colour', 'backgrounds', 'painted')
VISUAL_TOGGLES = ('enhanced colours', 'painted scenery', 'backdrops', 'backdrop', 'jungle floor', 'smooth scrolling',
                  'smooth scroll', 'centred view', 'mcqueen player')     # Black outline stays off: the owner's look


def enhanced_args(patch):
    """The nxc.py options of a patch's whole enhanced look: its Enhanced colour set (one that needs 2 MB too), and every
    toggle that changes only what is shown; [] for none."""
    args, big = [], False
    names = list(nxc.colour_sets(patch))
    for name in names:
        if any(w in name.lower() for w in VISUAL_SETS) and 'one colour' not in name.lower():
            args = ['--colours', name]
            break
    if not args:
        for b in nxc.big_sets(patch):
            name = b['name'].decode('ascii', 'replace')
            if b.get('kind') == 1 and any(w in name.lower() for w in VISUAL_SETS):
                args, big = ['--colours', name], True
                break
    for name, _ in nxc.toggles_of(patch):
        if name.lower() in VISUAL_TOGGLES:
            args += ['--toggle', name]
    return args + (['--ram', '2mb'] if big else [])


def options_of(args):
    """The names of the options an argument list switches on."""
    return [args[i + 1] for i, x in enumerate(args) if x in ('--colours', '--toggle')]


PUBLISHED = None     # --published: a folder of patches as published (jattree/nxc main), for versions ours lack


def patch_list():
    """(folder, file, the patches folder it is in) of each patch: this branch's, but where --published holds another
    version of one (its INF1 version), or one this branch lacks, the published file."""
    mine = os.path.join(ROOT, 'patches')
    out = [(f, n, mine) for f, n in make_release.published(mine)]
    if not PUBLISHED:
        return out
    def version(d, f, n):
        with open(os.path.join(d, f, n), 'rb') as h:
            return nxc.text_fields(h.read(), b'INF1').get('version')
    have = {(f, n): i for i, (f, n, _) in enumerate(out)}
    for f, n in make_release.published(PUBLISHED):
        if (f, n) not in have:
            out.append((f, n, PUBLISHED))
        elif version(PUBLISHED, f, n) != version(mine, f, n):
            out[have[(f, n)]] = (f, n, PUBLISHED)
    return out


def patch_file(x):
    """The patch file of a game (or a capture's cfg)."""
    return os.path.join(x.get('patch_dir') or os.path.join(ROOT, 'patches'), x['folder'], x['patch'])


def discover(reference, records, work, dumps=None, recordings=None):
    """Every published patch -> its game: folder, patch, the reference copy of its target, its recordings and build."""
    cache_path = os.path.join(work, 'batch', 'md5-cache.json')
    cache = {}
    if os.path.isfile(cache_path):
        with open(cache_path) as f:
            cache = {k: tuple(v) for k, v in json.load(f).items()}
    by_md5 = {}
    for here, _, names in [x for top in [reference] + ([dumps] if dumps and os.path.isdir(dumps) else [])
                           for x in os.walk(top, followlinks=True)]:
        for n in names:
            if n.lower().endswith(SNAPSHOTS + ('.tap', '.tzx')):
                p = os.path.join(here, n)
                try:
                    by_md5.setdefault(md5_file(p, cache), p)
                except OSError:
                    pass
    os.makedirs(os.path.dirname(cache_path), exist_ok=True)
    with open(cache_path, 'w') as f:
        json.dump(cache, f)
    recs = []
    for p in sorted(glob.glob(os.path.join(records, '*.json'))):
        with open(p) as f:
            recs.append(json.load(f))
    picks = load_picks()
    titles = {(r[1], r[2]): r[0] for r in (line.split('\t') for line in make_release.games_index(
        os.path.join(ROOT, 'patches'), make_release.published(os.path.join(ROOT, 'patches'))).decode().split('\r\n')[1:]
        if line)}
    games = []
    for folder, name, pdir in patch_list():
        with open(os.path.join(pdir, folder, name), 'rb') as f:
            patch = f.read()
        with open(os.path.join(pdir, folder, name[:-4] + '.nfo'), errors='replace') as f:
            md5s = re.findall(r'MD5\s+([0-9a-f]{32})', f.read())
        kinds = sorted({n.rsplit('.', 1)[-1].lower() for t in nxc.targets(patch) for n, _, _ in t['files']})
        target, also = None, []
        have = [by_md5[m] for m in md5s if m in by_md5]
        for t in nxc.targets(patch):                # the first target whose every file is among the reference files
            paths = [next((p for p in have if os.path.getsize(p) == size), None) for _, _, size in t['files']]
            if paths and all(paths):
                target, also = paths[0], paths[1:]
                break
        rzxs, others, named, toolkit, listed = [], [], 0, None, 0
        title = titles.get((folder, name), folder.split(' (')[0])
        for r in sorted(recs, key=lambda r: not any(isinstance(x, dict) and x.get('md5') in md5s for x in
                                                    record_dumps(r))):     # a record by its dumps first, then by title
            inputs = r.get('inputs') or {}
            exact = any(isinstance(x, dict) and x.get('md5') in md5s for x in record_dumps(r))
            if exact or same_title(r.get('game') or (r.get('status') or {}).get('title') or '', title):
                named += 1
                mine = []
                listed += sum(1 for x in inputs.get('recordings') or [] if x.get('name', '').lower().endswith('.rzx'))
                for x in inputs.get('recordings') or []:
                    p = os.path.join(reference, x['path'])          # (a path may lack the .rzx its name has)
                    if (p.lower().endswith('.rzx') or x.get('name', '').lower().endswith('.rzx')) and os.path.isfile(p):
                        mine.append(p)
                        if p not in rzxs + others:
                            (rzxs if exact else others).append(p)
                toolkit = toolkit or toolkit_recipe(r, reference, records, mine)
        pick = picks.get(folder, picks.get(slug(folder), {}))
        tape = not any(k in ('z80', 'sna') for k in kinds)
        g = {'name': slug(folder), 'folder': folder, 'patch': name, 'title': title, 'kinds': kinds, 'tape': tape,
             'game': target, 'also': also, 'tapes': [p for p in have if p.lower().endswith(('.tap', '.tzx'))],
             'records': named, 'listed': listed, 'rzxs': rzxs, 'others': others,
             'toolkit': toolkit,
             'enhanced': pick.get('enhanced', enhanced_args(patch)),
             'painted_default': any('one colour' in n.lower() for n in nxc.colour_sets(patch)),
             'pick': pick, 'patch_md5': hashlib.md5(patch).hexdigest(),
             'patch_dir': None if pdir == os.path.join(ROOT, 'patches') else pdir}
        if pick.get('rzx'):
            g['rzxs'] = [os.path.join(reference, pick['rzx'])]
        if not (g['rzxs'] or g['others']):
            g['others'] = [p for p in (recordings or {}).get(folder, []) if os.path.isfile(p)]
        games.append(g)
    shared = {g['name'] for g in games if sum(h['name'] == g['name'] for h in games) > 1}
    for g in games:                             # a folder of two patches: a name for each
        if g['name'] in shared:
            g['name'] = '%s_%06x' % (g['name'][:48], zlib.crc32(g['patch'].encode('utf-8')) & 0xFFFFFF)
    return games


def record_dumps(r):
    """A record's input files: its snapshot, recordings (and data files) and the files of its tape sets."""
    inputs = r.get('inputs') or {}
    tapes = [f for t in inputs.get('tapes') or [] if isinstance(t, dict) for f in t.get('files', [])]
    return [inputs.get('snapshot')] + list(inputs.get('recordings') or []) + tapes


def toolkit_recipe(r, reference, records, rzxs):
    """A record's rebuild recipe for the toolkit's own build from its start snapshot, or None: its snapshot and the
    recordings the recipe names must be among the reference files, and the record must name an Enhanced or a default
    build (not only the plain one)."""
    inputs, rb, outs = r.get('inputs') or {}, r.get('rebuild') or {}, r.get('outputs') or {}
    snap = inputs.get('snapshot') or {}
    files = {}
    for x in record_dumps(r):
        if isinstance(x, dict) and x.get('name') and x.get('path') and os.path.isfile(os.path.join(reference, x['path'])):
            files.setdefault(x['name'], os.path.abspath(os.path.join(reference, x['path'])))
    enhanced = (outs.get('enhanced') or outs.get('option_enhanced') or {}).get('file')
    default = (outs.get('sprites') or outs.get('default') or {}).get('file')
    if snap.get('name') not in files or rb.get('cmd') or not (enhanced or default) or any(
            n not in files for n in rb.get('rzx', [])):
        return None
    sets = (inputs.get('tapes') or [{}])[0].get('files', []) if inputs.get('tapes') else []
    if any(f.get('name') not in files for f in sets):
        return None                             # the record builds from its tapes, and one is not among the files
    return {'record': r['name'], 'dir': os.path.dirname(os.path.dirname(os.path.abspath(records))),
            'snapshot': files[snap['name']], 'snapshot_name': snap['name'], 'inputs': files,
            'args': list(rb.get('args', [])), 'rzx': list(rb.get('rzx', [])), 'decisions': rb.get('decisions'),
            'tapes': [f['name'] for f in sets], 'rom': next_rom(reference),
            'enhanced': enhanced, 'default': default, 'rzxs': rzxs}


def next_rom(reference):
    """NextZXOS's ROM for the toolkit's builds that model it ($NEXCLASH_NEXT_ROM, else one among the reference files)."""
    if os.environ.get('NEXCLASH_NEXT_ROM'):
        return os.environ['NEXCLASH_NEXT_ROM']
    for top in (reference, os.path.join(os.path.dirname(reference), 'specnext', 'reference')):
        hits = sorted(glob.glob(os.path.join(top, '*', 'enNextZX.rom')))
        if hits:
            return hits[0]
    return None


def same_title(a, b):
    """Two titles of one game: the same words, but for "the" and what is in brackets."""
    def words(t):
        return [w for w in re.findall(r'[a-z0-9]+', re.sub(r'\(.*?\)|\[.*?\]', '', t.lower())) if w != 'the']
    return bool(words(a)) and words(a) == words(b)


def load_picks():
    path = os.path.join(HERE, 'show_picks.json')
    if not os.path.isfile(path):
        return {}
    with open(path) as f:
        return json.load(f).get('games', {})


def key_of(g):
    """What a game's outcome depends on: if none of it changed, the batch does not capture it again."""
    parts = {'version': S.VERSION, 'capture': CAPTURE_VERSION, 'patch': g['patch_md5'], 'enhanced': g['enhanced'],
             'pick': g['pick'], 'game': g['game'] and (g['game'], os.path.getsize(g['game']), g['also']),
             'rzxs': [(p, os.path.getsize(p)) for p in g['rzxs'] + g['others']],
             'toolkit': g['toolkit'] and (g['tape'] or not g['game']) and [
                 g['toolkit']['record'], g['toolkit']['args'], g['toolkit']['decisions'],
                 os.path.getsize(g['toolkit']['snapshot']), g['toolkit']['tapes'], bool(g['toolkit']['rom'])]}
    return hashlib.sha1(json.dumps(parts, sort_keys=True).encode()).hexdigest()


def why_not(g):
    """The reason a game is not even tried, or None: every game with a recording gets a clip, if only of the original."""
    if g['pick'].get('skip'):
        return 'skipped by hand: %s' % g['pick']['skip']
    return None


def order_recordings(g, paths, whole=False, start=None):
    """Recordings, those that start where the game's build does first, then the longest: [(path, frames, how)]. A build
    plays a recording's first part only; the original (whole) plays all its parts."""
    import numpy as np
    import skoolkit.rzxplay as rp
    from skoolkit.snapshot import Snapshot
    import show_capture as C
    start = start or (g['game'] if g['game'] and not g['tape'] else None)
    target = C.target_state(start) if start else None
    out = []
    for p in paths:
        try:
            blocks = rp.parse_rzx(p)
            snaps = [i for i, b in enumerate(blocks) if isinstance(b.obj, Snapshot)]
            part = blocks[:snaps[1]] if len(snaps) > 1 and not whole else blocks
            frames = sum(len(b.obj.frames) for b in part if isinstance(b.obj, rp.InputRecording))
            snap = blocks[snaps[0]].obj
            pc, ram, _ = C.snapshot_state(snap)
            same = target and pc == target[0] and np.count_nonzero(
                np.frombuffer(target[1], dtype=np.uint8)[0x1B00:] != np.frombuffer(ram, dtype=np.uint8)[0x1B00:]) < 0x100
        except Exception:                       # one SkoolKit cannot read: only OverSpec may play it, for the original
            if whole:
                out.append((p, 0, 'unread'))
            continue
        if frames >= (300 if whole else MIN_FRAMES):
            out.append((p, frames, 'same start' if same else 'other start'))
    out.sort(key=lambda r: (r[2] == 'unread', r[2] != 'same start', -min(r[1], C.MAX_FRAMES)))
    return out


def reason_of(error):
    for words, reason in REASONS.items():
        if words in error:
            return reason
    return None


def remove_clips(folder, patch, keep=()):
    """A game's clip files in show/ but those named in keep."""
    top = os.path.join(ROOT, 'show', folder)
    for kind in S.TYPES:
        path = os.path.join(top, S.clip_name(patch, kind))
        if kind not in keep and os.path.isfile(path):
            os.remove(path)
    if os.path.isdir(top) and not os.listdir(top):
        os.rmdir(top)


def need_of(g):
    """What the rule wants the reel to show: our build with Enhanced colours where the patch has them (an Enhanced
    option, or Enhanced on by default with a one-colour set as the choice, as Bubble Bobble), else our build."""
    return 'enhanced' if g['enhanced'] or g.get('painted_default') else 'default'


def auto_recording(g, a, start):
    """A recording made by the toolkit's recorder (machine play, `nexclash.py record`) from a start snapshot, for a game
    whose record has none or only too short ones: kept in WORK and made once."""
    path = os.path.join(a.work, g['name'], 'machine-played.rzx')
    if os.path.isfile(path):
        return path
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tk_dir = os.path.dirname(os.path.dirname(os.path.abspath(a.records)))
    import subprocess
    env = dict(os.environ)
    if (g['toolkit'] or {}).get('rom'):
        env['NEXCLASH_NEXT_ROM'] = g['toolkit']['rom']
    r = subprocess.run([sys.executable, os.path.join(HERE, 'show_autorecord.py'), tk_dir, start, path + '.part.rzx',
                        '3000'], capture_output=True, text=True, cwd=tk_dir, timeout=900, env=env)
    if r.returncode or not os.path.isfile(path + '.part.rzx'):
        raise RuntimeError('the toolkit recorder failed: %s' % (r.stderr or r.stdout)[-160:])
    os.replace(path + '.part.rzx', path)
    return path


def run(g, a):
    """One game, in a worker: a lively reel of our build (Enhanced where the patch has it) by the first route that gives
    one; the original game is never the reel. Encode, record the outcome."""
    import show_capture as C
    state_path = os.path.join(a.work, 'batch', g['name'] + '.json')
    log_path = os.path.join(a.work, 'batch', g['name'] + '.log')
    need = need_of(g)
    out = {'name': g['name'], 'folder': g['folder'], 'patch': g['patch'], 'title': g['title'], 'key': g['key'],
           'enhanced': bool(g['enhanced']), 'need': need, 'tries': [], 'after_review': g.get('review'),
           'options_on': options_of(g['enhanced']) if need == 'enhanced' else []}
    t0 = time.time()
    if passed(g, a) and not g.get('remade_because'):     # passed while this run was waiting to start it: kept
        with open(state_path) as f:
            return dict(json.load(f), review='pass')
    out['remade_because'] = g.get('remade_because')
    old = sys.stdout
    with open(log_path, 'w') as log:
        sys.stdout = log
        try:
            for path in glob.glob(os.path.join(a.work, 'sources', g['name'] + '.*')):
                shutil.rmtree(path)
            recs = order_recordings(g, g['rzxs'] or g['others'], True)
            usable = [r for r in recs if r[1] >= 400 or r[2] == 'unread']
            if not usable:                          # none, or too short: the toolkit's recorder plays from a start
                start = (g['game'] if g['game'] and not g['tape'] else None) or (g['toolkit'] or {}).get('snapshot')
                if start:
                    try:
                        usable = [(auto_recording(g, a, start), 3000, 'machine-played')]
                        out['recorded'] = True
                    except Exception as e:
                        out['tries'].append({'route': 'record a recording', 'error': str(e)[:200]})
            routes = []
            own = bool(g['toolkit'])                # the toolkit's build is ours only where it is the published one
            if own and g['game']:
                import tempfile
                scratch = tempfile.mkdtemp(prefix='same-', dir=a.work)
                try:
                    same = {'name': g['name'], 'folder': g['folder'], 'patch': g['patch'],
                            'patch_dir': g.get('patch_dir'), 'game': g['game'],
                            'also': g['also'], 'enhanced': g['enhanced'], 'toolkit': g['toolkit']}
                    own = C.same_build(same, SimpleNamespace(reference='/'), scratch)
                    if own and need == 'enhanced' and g['toolkit'].get('enhanced') and g['enhanced'] and \
                            not C.same_build(same, SimpleNamespace(reference='/'), scratch, True):
                        # its Enhanced build is not the published Enhanced set (Super Tank Simulator): the
                        # published set's bytes are laid on its default build instead
                        g = dict(g, toolkit=dict(g['toolkit'], enhanced=None))
                        out['toolkit_enhanced_differs'] = True
                except Exception as e:
                    own = False
                    out['tries'].append({'route': 'same build', 'error': str(e)[:200]})
                finally:
                    shutil.rmtree(scratch, ignore_errors=True)
                if not own:
                    out['toolkit_differs'] = True
            graft = need == 'enhanced' and g['game'] and not g['tape'] and (g['toolkit'] or {}).get('default')
            # the published build from its own start first; the build from the recording's state at a scene change last
            if g['game'] and usable:                # the published patch on its game file, a tape's too
                same = order_recordings(g, [r[0] for r in usable])
                routes.append(('patch', (same or usable)[0]))
                routes += [('synced', r) for r in (same or usable)[:TRIES] if r[2] != 'unread']
            if own and g['toolkit'].get(need) and usable:
                same = order_recordings(g, [r[0] for r in usable], start=g['toolkit']['snapshot'])
                routes.append(('record', (same or usable)[0]))
            for r in usable[:TRIES]:
                if own and (g['toolkit'].get(need) or graft):
                    routes.append(('snapshot', r))
            if g['pick'].get('keys') and g['game']:     # start keys found by the finder: our build and a walk
                routes.insert(0, ('script', (None, 0, 'start keys')))
            elif (g['pick'].get('reel') or {}).get('seen_as_play'):     # a stretch of this run passed by eye: no other
                routes = [r for r in routes if r[0] == 'synced'][:1]
            routes.sort(key=lambda r: r[0] in g.get('failed_before', ()))    # what failed last time comes last
            result = None
            for route, (rzx, frames, how) in routes:
                cfg = {'name': g['name'], 'folder': g['folder'], 'patch': g['patch'], 'patch_dir': g.get('patch_dir'),
                       'game': g['game'], 'rzx': rzx,
                       'also': g['also'], 'tape': g['tape'], 'need': need, 'enhanced': g['enhanced'] if need == 'enhanced' else [],
                       'toolkit': g['toolkit']}
                pick = dict(g['pick'])
                pick.pop('rzx', None)
                try:
                    result = C.run_reel(cfg, pick, SimpleNamespace(work=a.work, reference='/', overspec=a.overspec,
                                                                   attempt_seconds=a.attempt_seconds), route)
                    out['tries'].append({'route': route, 'rzx': os.path.basename(rzx or 'none'), 'ok': True})
                    out.update(rzx=os.path.basename(rzx) if rzx else 'start keys and a walk', source=need, route=route,
                               start=result['start'],
                               fixed_check=result.get('fixed_check'))
                    break
                except KeyboardInterrupt:
                    raise
                except Exception as e:
                    msg = str(e) or type(e).__name__
                    out['tries'].append({'route': route, 'rzx': os.path.basename(rzx or 'none'), 'start': how,
                                         'error': msg[:300]})
                    if not isinstance(e, RuntimeError):
                        traceback.print_exc()
            start = (g['game'] if g['game'] and not g['tape'] else None) or (g['toolkit'] or {}).get('snapshot')
            if result is None and start and not out.get('recorded'):
                try:                                # none of its recordings gave a reel: a machine-played one
                    rzx = auto_recording(g, a, start)
                    out['recorded'] = True
                    for route in list(dict.fromkeys(r for r, _ in routes)) or ['patch']:
                        cfg = {'name': g['name'], 'folder': g['folder'], 'patch': g['patch'], 'patch_dir': g.get('patch_dir'),
                       'game': g['game'],
                               'rzx': rzx, 'also': g['also'], 'tape': g['tape'], 'need': need, 'toolkit': g['toolkit'],
                               'enhanced': g['enhanced'] if need == 'enhanced' else []}
                        try:
                            result = C.run_reel(cfg, {}, SimpleNamespace(work=a.work, reference='/', overspec=a.overspec,
                                                                        attempt_seconds=a.attempt_seconds), route)
                            out['tries'].append({'route': route, 'rzx': 'machine-played', 'ok': True})
                            out.update(rzx='machine-played', source=need, route=route, start=result['start'],
                                       fixed_check=result.get('fixed_check'))
                            break
                        except RuntimeError as e:
                            out['tries'].append({'route': route, 'rzx': 'machine-played', 'error': str(e)[:300]})
                except Exception as e:
                    out['tries'].append({'route': 'record a recording', 'error': str(e)[:200]})
            if result is None:
                out.update(status='failed', reason=failure_reason(g, usable, routes, out['tries']))
                remove_clips(g['folder'], g['patch'])
            else:
                srcs = sorted(glob.glob(os.path.join(a.work, 'sources', g['name'] + '.*')))
                made = S.encode_sources(srcs, os.path.join(ROOT, 'show'), zx0=True, say=say)
                kinds = {S.TYPE_NAMES[e['type']]: len(e['data']) for _, e, _ in made}
                remove_clips(g['folder'], g['patch'], keep=kinds)
                out.update(status='done', clips=kinds)
                try:
                    out['mp4'] = make_mp4(g, out, a)
                    out['loading'] = out['opens_with'] == 'loading screen'
                except Exception as e:
                    out['mp4'] = 'failed: %s' % (str(e) or type(e).__name__)[:80]
                if not out.get('opens_with'):   # a reel whose video cannot open on its loading or title picture fails
                    out.update(status='failed', reason='no video with its loading screen (%s)' % out['mp4'][8:],
                               clips={})
                    remove_clips(g['folder'], g['patch'])
        except Exception as e:
            traceback.print_exc()
            out.update(status='failed', reason='other: %s' % (str(e) or type(e).__name__)[:120])
        finally:
            sys.stdout = old
    out['seconds'] = round(time.time() - t0)
    with open(state_path + '.part', 'w') as f:
        json.dump(out, f, indent=1)
    os.replace(state_path + '.part', state_path)
    return out


def failure_reason(g, usable, routes, tries):
    """Why a game has no reel of our build, in a few words."""
    if not usable:
        return 'no recording, and none could be made'
    if not routes:
        if g['tape'] and not g['toolkit']:
            return 'a tape patch whose record has no build to start from'
        return 'no build to make: no dump to apply the patch to and no record to build from'
    last = '; '.join('%s: %s' % (t['route'], t.get('error', '')[:150]) for t in tries if not t.get('ok'))
    return 'no lively reel (%s)' % last
def load_exceptions():
    """The patches allowed, for now, to fall short of the rule, each with its reason (tools/show_exceptions.json)."""
    path = os.path.join(HERE, 'show_exceptions.json')
    if not os.path.isfile(path):
        return {}
    with open(path) as f:
        return json.load(f).get('patches', {})


SHOULD = {'enhanced': 'Enhanced', 'default': 'our build'}


def coverage(games, states, pack_total):
    """show/COVERAGE.md: a line a patch (what the rule wants its reel to show, what it shows, its clips, why not), the
    counts, and the patches that fall short. -> (text, the patches that fall short and are not excepted)."""
    exceptions = load_exceptions()
    rows, short, met = [], [], {'enhanced': 0, 'default': 0}
    for g in sorted(games, key=lambda g: g['folder'].lower()):
        st = states.get(g['name'], {})
        clips = st.get('clips', {})
        need = need_of(g)
        shows = SHOULD.get(st.get('source'), '') if st.get('status') == 'done' and clips.get('reel') and \
            not st.get('held') else ''
        ok = shows == SHOULD[need]
        note = ''
        if ok:
            met[need] += 1
            note = ROUTE_NAMES.get(st.get('route'), st.get('route') or '')
            if st.get('review') == 'pass':
                note = (note + '; ' if note else '') + 'passed by the owner'
            if st.get('opens_with') == 'title picture':
                note = (note + '; ' if note else '') + 'opens on its title picture (the patch has no loading picture)'
            if st.get('recorded'):
                note = (note + '; ' if note else '') + 'machine-played recording'
            if st.get('toolkit_differs'):
                note = (note + '; ' if note else '') + "the record's own build is not the published one"
        else:
            key = g['folder'] if g['folder'] in exceptions else g['patch'] if g['patch'] in exceptions else None
            note = st.get('reason') or g.get('not_tried') or 'not captured yet'
            if st.get('held'):
                note = 'held: its video failed the owner\'s review twice; it needs a key script or another recording'
            if key:
                note = 'EXCEPTION: %s (%s)' % (exceptions[key], note)
            short.append((g['folder'], note, bool(key)))
        size = sum(clips.values())
        mp4 = st.get('mp4', '')
        rows.append('| %s | %s | %s | %s | %s | %s | %s | %s | %s |' % (
            g['folder'].replace('|', '/'), SHOULD[need], shows or 'none', 'yes' if 'reel' in clips else 'no',
            'yes' if 'wipe' in clips else 'no', 'yes' if 'wipe_reel' in clips else 'no',
            '%.0f KB' % (size / 1000) if size else '', 'yes' if mp4 and not mp4.startswith('failed') else
            ('failed' if mp4 else ''), note.replace('|', '/')[:300]))
    failing = [x for x in short if not x[2]]
    head = ['# The launcher\'s clips: coverage', '',
            'Made by `tools/show_batch.py` (spec/SHOW-FORMAT.md). The rule: a patch with an Enhanced colours option '
            'has a reel of our build with Enhanced on; any other patch, a reel of our build; the original game is '
            'never the reel. A row a published patch: what the rule wants ("Should show"), what its reel shows, its '
            'clips and their size, whether its video was made, and a note: the route its reel came by (drift: our build '
            'played from its own start on the recording\'s keys; snapshot: built from the recording\'s state at a scene '
            'change), or why the patch falls short.', '',
            '- **Meets the rule: %d of %d** (Enhanced shown %d, our build shown %d). Named exceptions: %d. Failing: %d.'
            % (sum(met.values()), len(games), met['enhanced'], met['default'], sum(1 for x in short if x[2]),
               len(failing)),
            '- Still wipes: %d. Live wipes: %d.' % (sum('wipe' in st.get('clips', {}) for st in states.values()),
                                                   sum('wipe_reel' in st.get('clips', {}) for st in states.values())),
            '- The pack in a release: %d bytes (SHOW.IDX and a file a game).' % pack_total, '',
            '| Patch | Should show | Shows | Reel | Still wipe | Live wipe | Size | Video | Note |',
            '|---|---|---|---|---|---|---|---|---|']
    lessons = os.path.join(HERE, 'show_reviews.md')
    if os.path.isfile(lessons):
        with open(lessons) as f:
            at = next(i for i, l in enumerate(head) if l.startswith('| Patch |'))
            head[at:at] = f.read().rstrip('\n').split('\n') + ['', '## The patches', '']
    return '\n'.join(head + rows) + '\n' + DRIFT, failing, met


# ---- a video a game, for editing: the loading screen loading with its bars, then the 5 seconds of play

ULA = [(0, 0, 0), (0, 0, 1), (1, 0, 0), (1, 0, 1), (0, 1, 0), (0, 1, 1), (1, 1, 0), (1, 1, 1)]


def ula_rgb(colour, bright):
    level = 255 if bright else 182
    return S.rgb_of(S.index_of(tuple(level * c for c in ULA[colour])))


def screen_rgb(bits, attrs):
    """A screen's bitmap (192x256 bits) and attributes (24x32) -> 192x256 RGB, as the Next shows the ULA."""
    import numpy as np
    pal = np.array([ula_rgb(c, b) for b in (0, 1) for c in range(8)], dtype=np.uint8)
    a = np.repeat(np.repeat(attrs, 8, axis=0), 8, axis=1)
    bright = (a >> 6) & 1
    ink, paper = pal[bright * 8 + (a & 7)], pal[bright * 8 + ((a >> 3) & 7)]
    return np.where(bits[..., None].astype(bool), ink, paper)


def loading_frames(scr):
    """A tape loading the screen: the pilot's red and cyan bars, then the bitmap a byte at a time in the Spectrum's
    order with yellow and blue bars, then the attributes; about 4 seconds at 50 frames a second, 320x240 with border."""
    import numpy as np
    data = np.frombuffer(scr[:6912], dtype=np.uint8)
    addr = np.arange(6144)
    ys = ((addr & 0x1800) >> 5) | ((addr & 0x700) >> 8) | ((addr & 0xE0) >> 2)
    xs = (addr & 0x1F) * 8
    bits = np.zeros((192, 256), dtype=np.uint8)
    attrs = np.full((24, 32), 0x38, dtype=np.uint8)
    red, cyan = ula_rgb(2, 0), ula_rgb(5, 0)
    yellow, blue = ula_rgb(6, 0), ula_rgb(1, 0)
    out, line = [], np.arange(240)

    def frame(border):
        f = np.empty((240, 320, 3), dtype=np.uint8)
        f[:] = np.array(border, dtype=np.uint8)[:, None, :]
        f[24:216, 32:288] = screen_rgb(bits, attrs)
        out.append(f)
    for t in range(60):                                         # the pilot
        frame([red if ((l + 7 * t) // 9) % 2 else cyan for l in line])
    loaded = 0
    steps = list(range(0, 6144, 52)) + [6144] + list(range(6144, 6912, 40)) + [6912]
    for t, end in enumerate(steps):
        for i in range(loaded, min(end, 6144)):
            bits[ys[i], xs[i]:xs[i] + 8] = np.unpackbits(data[i:i + 1])
        if end > 6144:
            attrs.reshape(-1)[max(loaded, 6144) - 6144:end - 6144] = data[max(loaded, 6144):end]
        frame([yellow if (int(data[(loaded + l // 3) % 6912]) >> (l % 8)) & 1 else blue for l in line])
        loaded = end
    for _ in range(25):                                         # held, the bars gone
        frame([(0, 0, 0)] * 240)
    return out


def no_opening(g, a):
    """Whether the owner wants this game's video to start straight on play, with no picture in front
    (staging/no-opening.json: {"no_opening": [batch name or patch folder]})."""
    path = os.path.join(staging_dir(a), 'no-opening.json')
    if not os.path.isfile(path):
        return False
    with open(path) as f:
        names = json.load(f).get('no_opening', [])
    return g['name'] in names or g['folder'] in names


def blank(screen):
    """A screen with next to nothing drawn on it: under 3% of its bitmap bytes set and one attribute everywhere. Either
    alone is no sign: Quazatron's briefing is a text page in one attribute, Manic Miner's MANIC is drawn in paper
    colours over an empty bitmap."""
    return sum(1 for b in screen[:6144] if b) < 0.03 * 6144 and len(set(screen[6144:6912])) < 2


def tape_screens(path):
    """The blocks of a tape the patch accepts that are as long as a screen (6,912 bytes; 6,914 with the flag and the
    checksum a tape's block has), in the order of the tape: its loading screen is the first that is not blank."""
    with open(path, 'rb') as f:
        tape = f.read()
    try:
        blocks = nxc.tape_blocks(tape, nxc.kind_of_name(path))
    except Exception:                           # a tape the tool cannot read has no picture for us
        return []
    out = []
    for b in blocks:
        start, n = b[0], b[1]
        if n in (6912, 6914):
            out.append(tape[start:start + n][1 if n == 6914 else 0:][:6912])
    return out


def loading_screen(g, st, a):
    """The game's loading screen, 6,912 bytes, or None: the one the capture kept, else the patch's own (the ULA screen
    its build holds, which nxc.py shows while patching, or 6,912 bytes at build_screen in the game file), else a
    loading screen beside its recording. Kept in WORK as loading.scr."""
    import tempfile
    import show_capture as C
    work = os.path.join(a.work, g['name'])
    keep = os.path.join(work, 'loading.scr')
    if os.path.isfile(keep) and os.path.getsize(keep) == 6912:
        with open(keep, 'rb') as f:
            return f.read()
    found = []
    if g['game']:
        scratch = tempfile.mkdtemp(prefix='scr-', dir=a.work)
        try:
            cfg = {'name': g['name'], 'folder': g['folder'], 'patch': g['patch'], 'patch_dir': g.get('patch_dir'),
                       'game': g['game'],
                   'also': g['also'], 'toolkit': None}
            with open(C.build(cfg, '/', scratch, False), 'rb') as f:
                d = f.read()
            if d[10] & 2:
                found.append(nxc.nex_screen(d))
        except Exception:
            pass
        finally:
            shutil.rmtree(scratch, ignore_errors=True)
        with open(patch_file(g), 'rb') as f:        # build_screen: the offset of a 6912-byte screen in the game
            off = nxc.text_fields(f.read(), b'INF1').get('build_screen', '')    # file, a tape as well as a snapshot
        if off.isdigit():
            with open(g['game'], 'rb') as f:
                found.append(f.read()[int(off):int(off) + 6912])
    found += [x for p in g.get('tapes', []) for x in tape_screens(p)]
    for rec in g['rzxs'] + g['others'] + [r for r in ((g['toolkit'] or {}).get('inputs') or {}).values()]:
        near = sorted(glob.glob(os.path.join(os.path.dirname(rec), '*.scr')))
        near = [p for p in near if os.path.isfile(p) and os.path.getsize(p) == 6912]
        for p in sorted(near, key=lambda p: 'load' not in os.path.basename(p).lower()):
            with open(p, 'rb') as f:
                found.append(f.read())
    screen = next((x[:6912] for x in found if x and len(x) >= 6912 and not blank(x)), None)
    if screen:
        os.makedirs(work, exist_ok=True)
        with open(keep, 'wb') as f:
            f.write(screen)
    return screen


def title_picture(g, a):
    """For a patch with no loading picture: the first settled picture of the game's title or menu, from our build
    (the published patch on its game file) left to run with no keys: one that is not blank and stays nearly the same
    (all but 3% of it, or its drawing in other colours) for 30 frames, or five seconds if it is only a few words. 192x256 indices, or None. Kept in WORK as title.npy."""
    import numpy as np
    import tempfile
    import show_capture as C
    keep = os.path.join(a.work, g['name'], 'title.npy')
    if os.path.isfile(keep):
        return np.load(keep)
    if not g['game']:
        return None
    scratch = tempfile.mkdtemp(prefix='title-', dir=a.work)
    try:
        cfg = {'name': g['name'], 'folder': g['folder'], 'patch': g['patch'], 'patch_dir': g.get('patch_dir'),
                       'game': g['game'], 'also': g['also'],
               'toolkit': None, 'enhanced': g['enhanced'] if need_of(g) == 'enhanced' else []}
        nex = C.build(cfg, '/', scratch, need_of(g) == 'enhanced')
        o = C.OverSpec(a.overspec, scratch)
        try:
            o.text('load', path=nex, stopped=1)
            o.text('pause')
            o.text('detach')
            last, same = None, 0
            for k in range(1, 6001):
                o.step(None, None)
                if k % 10:
                    continue
                pic = C.next_screen(o.picture(True))
                lo, hi = C.cell_sigs(pic)
                cells = (lo != hi).sum()
                still = last is not None and ((pic != last).mean() < 0.03 or C.same_drawing(C.edges(pic), C.edges(last)))
                same = same + 1 if still and cells >= 8 else 0      # a banner may scroll, a name change its colours
                last = pic
                if same >= (3 if cells >= 40 and (pic == 0).mean() < 0.97 else 25):     # a few words: the game waits there
                    os.makedirs(os.path.dirname(keep), exist_ok=True)
                    np.save(keep, pic)
                    return pic
        finally:
            o.close()
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    return None


def master_has_sound(path):
    """Whether a master holds a sound track."""
    import subprocess
    r = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'a', '-show_entries', 'stream=codec_name', '-of',
                        'csv=p=0', path], capture_output=True, text=True)
    return bool(r.stdout.strip())


def make_mp4(g, st, a):
    """WORK's frames of the game's reel stretch, full screen, after its loading screen, 3x, 50 fps: the edit's video."""
    import numpy as np
    work = os.path.join(a.work, g['name'])
    d = np.load(os.path.join(work, 'capture.npz'))
    play = d['nexclash']
    lut = np.array([S.rgb_of(i) for i in range(256)], dtype=np.uint8)
    screen = None if no_opening(g, a) else loading_screen(g, st, a)
    if no_opening(g, a):                        # the owner's word: straight on play (staging/no-opening.json)
        frames = []
        st['opens_with'] = 'nothing'
    elif screen:                                # every video opens on the game's loading screen
        frames = loading_frames(screen)
        st['opens_with'] = 'loading screen'
    else:                                       # or, for a patch with none, the game's own title picture
        title = title_picture(g, a)
        if title is None:
            raise RuntimeError('no loading screen and no title picture found')
        full = np.zeros((240, 320, 3), dtype=np.uint8)
        full[24:216, 32:288] = lut[title]
        frames = [full] * len(loading_frames(bytes(6912)))
        st['opens_with'] = 'title picture'
    for f in play:
        full = np.zeros((240, 320, 3), dtype=np.uint8)
        full[24:216, 32:288] = lut[f]
        frames.append(full)
    name = video_name(g)
    staging = staging_dir(a)                    # new videos wait here; --deliver moves them into the review folder
    os.makedirs(staging, exist_ok=True)
    path = os.path.join(staging, name)
    reviewed = os.path.join(a.videos, name)
    import subprocess
    p = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', '960x720', '-r',
                          '50', '-i', '-', '-c:v', 'libx264', '-pix_fmt', 'yuv444p', '-crf', '14', '-preset', 'fast',
                          '-movflags', '+faststart', path + '.part.mp4'], stdin=subprocess.PIPE)
    for f in frames:
        p.stdin.write(np.ascontiguousarray(f.repeat(3, axis=0).repeat(3, axis=1)).tobytes())
    p.stdin.close()
    if p.wait():
        raise RuntimeError('ffmpeg failed')
    if os.path.isfile(reviewed) and filecmp.cmp(reviewed, path + '.part.mp4', shallow=False):
        os.remove(path + '.part.mp4')           # the same video as the one under review: nothing to stage
        st['staged'] = False
        path = reviewed
    else:
        if passed(g, a) and not g.get('remade_because'):
            os.remove(path + '.part.mp4')
            raise RuntimeError('passed by the owner while it was being made: kept as he saw it')
        os.replace(path + '.part.mp4', path)
        st['staged'] = True
    master = os.path.join(work, 'master.mkv')
    if os.path.isfile(master):                  # the stretch at full quality, named after the video
        folder = os.path.join(os.path.dirname(a.videos), 'masters')
        os.makedirs(folder, exist_ok=True)
        keep = os.path.join(folder, name[:-4] + '.mkv')
        shutil.copyfile(master, keep)
        info = {}
        if os.path.isfile(master[:-4] + '.json'):
            with open(master[:-4] + '.json') as f:
                info = json.load(f)
        with open(path, 'rb') as f:
            st['master'] = {'file': os.path.relpath(keep, os.path.dirname(a.videos)),
                            'fps': info.get('fps', '875000/17727'), 'frames': info.get('frames'), 'size': '640x512',
                            'sound': master_has_sound(keep) and 'FLAC, %d Hz, from OverSpec\'s sound export'
                            % info.get('sample_rate', 44100) or 'still to come',
                            'mp4_sha256': hashlib.sha256(f.read()).hexdigest()}
    return name


def check_inputs(a, games):
    """Stops the run when the records are behind their remote: a stale checkout would read as games with no recording.
    Lists the published patches no record names, which is how a stale checkout shows itself too."""
    import subprocess
    git = ['git', '-C', a.records]
    top = subprocess.run(git + ['rev-parse', '--show-toplevel'], capture_output=True, text=True)
    if top.returncode:
        say('WARNING: %s is not in a Git checkout: cannot tell whether its records are current' % a.records)
    else:
        fetched = subprocess.run(git + ['fetch', '-q'], capture_output=True, text=True, timeout=120)
        if fetched.returncode:
            say('WARNING: could not fetch the records\' remote (%s): they may be behind' % fetched.stderr.strip()[:120])
        behind = subprocess.run(git + ['rev-list', '--count', 'HEAD..@{u}'], capture_output=True, text=True)
        if behind.returncode:
            say('WARNING: the records checkout %s has no upstream branch: cannot tell whether it is current' % (
                top.stdout.strip()))
        elif int(behind.stdout.strip() or 0):
            say('STALE: the records checkout %s is %s commits behind its remote. Pull it first (git -C %s pull '
                '--ff-only), or give --allow-stale.' % (top.stdout.strip(), behind.stdout.strip(), top.stdout.strip()))
            if not a.allow_stale:
                sys.exit(2)
    none = [g['folder'] for g in games if not g['records']]
    if none:
        say('WARNING: %d published patches have no record in %s (if one should, the records may be stale): %s' % (
            len(none), a.records, '; '.join(none)))
    lost = [g['folder'] for g in games if g['records'] and not g['rzxs'] and not g['others']]
    if lost:
        say('WARNING: %d patches have a record whose recordings are not among the reference files %s: %s' % (
            len(lost), a.reference, '; '.join(lost)))


ROUTE_NAMES = {'snapshot': 'snapshot', 'patch': 'drift, published patch', 'record': 'drift, toolkit build',
               'synced': 'led by the recording\'s pictures, published patch',
               'script': 'start keys and a walk, published patch', 'played': 'played by the owner'}
ROUTES = {'script': "our build (the published patch) from its own start, the start keys the finder found, then a "
                    "scripted walk (no recording)",
          'snapshot': "our build, built from the recording's own state at the clip's first frame",
          'synced': "our build (the published patch on its game file) from its start, led into play by the recording's "
                    "pictures, then its keys",
          'patch': "our build (the published patch on its game file) played from its start, left to drift",
          'record': "our build (the toolkit's, from the record's start snapshot) played from its start, left to drift"}


def staging_dir(a):
    """Where new videos wait, beside the review folder, until they are delivered together."""
    return os.path.join(os.path.dirname(a.videos), 'staging')


def failures(a):
    """The owner's fail verdicts so far, by video file, one a version of it (its stamp): [(when, reasons, note)]
    (review/history.jsonl)."""
    out = {}
    path = os.path.join(os.path.dirname(a.videos), 'review', 'history.jsonl')
    if os.path.isfile(path):
        with open(path) as f:
            for line in f:
                try:
                    v = json.loads(line)
                except ValueError:
                    continue
                if v.get('verdict') == 'fail':
                    out.setdefault(v.get('file'), {})[v.get('stamp')] = (v.get('when'), v.get('reasons', []),
                                                                         v.get('note', ''))
    return {f: list(versions.values()) for f, versions in out.items()}   # a fail a version of the video


def find_one(job):
    """The start-key finder on one game, in a worker: (script, proof, tried)."""
    import tempfile
    import show_capture as C
    g, a = job
    if not g['game']:
        return None, None, [{'why': 'no game file to apply the patch to'}]
    need = need_of(g)
    cfg = {'name': g['name'], 'folder': g['folder'], 'patch': g['patch'], 'patch_dir': g.get('patch_dir'),
                       'game': g['game'], 'also': g['also'],
           'enhanced': g['enhanced'] if need == 'enhanced' else [], 'toolkit': None}
    scratch = tempfile.mkdtemp(prefix='start-', dir=a.work)
    try:
        nex = C.build(cfg, '/', scratch, need == 'enhanced')
        return C.find_start(a.overspec, nex, scratch)
    except Exception as e:
        return None, None, [{'error': str(e)[:200]}]
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def find_starts(a):
    """--find-start: for each game named (default: the held ones and those with no recording), the start-key finder
    on our build (the published patch, its whole enhanced look): keys that lead to proven play go into
    tools/show_picks.json; the rest are reported in staging/start-finder.json with what was tried."""
    import tempfile
    import show_capture as C
    a.work = os.path.abspath(a.work)
    games = discover(a.reference, a.records, a.work, a.dumps)
    fails = failures(a)
    held = {f for f, v in fails.items() if len(v) >= 2 and (verdicts(a).get(f) or {}).get('verdict') != 'pass'}
    name_videos(games, a.work)
    if a.find_start:
        todo = [g for g in games if g['name'] in a.find_start or g['folder'] in a.find_start]
    else:
        todo = [g for g in games if video_name(g) in held or not (g['rzxs'] or g['others'])]
    picks_path = os.path.join(HERE, 'show_picks.json')
    with open(picks_path) as f:
        picks = json.load(f)
    report = []
    with concurrent.futures.ProcessPoolExecutor(max_workers=max(1, a.jobs)) as pool:
        found = list(pool.map(find_one, [(g, a) for g in todo]))
    for g, (script, ev, tried) in zip(todo, found):
        say('%s: %s' % (g['folder'], 'start keys %s' % (script,) if script else 'nothing found (%d tried)' % len(tried)))
        if script:
            picks['games'].setdefault(g['folder'], {}).update(keys=[list(x) for x in script], keys_proof=ev)
        report.append({'patch': g['folder'], 'found': [list(x) for x in script] if script else None, 'proof': ev,
                       'tried': [{'keys': [x[1] for x in t.get('script', []) if x[0] != 'wait'],
                                  'why': (t.get('proof') or {}).get('why') or t.get('error') or t.get('why')}
                                 for t in tried] if not script else len(tried)})
    with open(picks_path, 'w') as f:
        json.dump(picks, f, indent=1)
        f.write('\n')
    os.makedirs(staging_dir(a), exist_ok=True)
    with open(os.path.join(staging_dir(a), 'start-finder.json'), 'w') as f:
        json.dump({'made': time.strftime('%Y-%m-%d %H:%M'), 'games': report}, f, indent=1)
    say('start keys found for %d of %d' % (sum(1 for r in report if r['found']), len(report)))
    return 0


def deliver(a, only=()):
    """Moves the staged videos (all, or the files named) into the review folder at once, with their entries in
    videos.json; what is not moved stays staged."""
    staging = staging_dir(a)
    listed = os.path.join(staging, 'videos.json')
    if not os.path.isfile(listed):
        say('nothing staged')
        return 0
    with open(listed) as f:
        staged = json.load(f)['videos']
    rows = [r for r in staged if not only or r['file'] in only]
    if only and len(rows) != len(set(only)):
        say('not staged: %s' % ', '.join(sorted(set(only) - {r['file'] for r in rows})))
        return 1
    current = os.path.join(a.videos, 'videos.json')
    old = []
    if os.path.isfile(current):
        with open(current) as f:
            old = json.load(f).get('videos', [])
    moved = {r['file'] for r in rows}
    for r in rows:
        os.replace(os.path.join(staging, r['file']), os.path.join(a.videos, r['file']))
    merged = [r for r in old if r['file'] not in moved] + rows
    with open(current + '.part', 'w') as f:
        json.dump({'made': time.strftime('%Y-%m-%d %H:%M'), 'videos': sorted(merged, key=lambda r: r['title'].lower())},
                  f, indent=1)
    os.replace(current + '.part', current)
    left = [r for r in staged if r['file'] not in moved]
    with open(listed + '.part', 'w') as f:
        json.dump({'made': time.strftime('%Y-%m-%d %H:%M'), 'videos': left}, f, indent=1)
    os.replace(listed + '.part', listed)
    say('delivered %d videos to %s' % (len(rows), a.videos))
    return 0


def verdicts(a):
    """The owner's verdicts on the videos, by file name (the review page's results.json), or {}."""
    path = os.path.join(os.path.dirname(a.videos), 'review', 'results.json')
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def passed(g, a):
    """Whether the owner has passed the game's video as it is now."""
    v = verdicts(a).get(video_name(g)) or {}
    return v.get('verdict') == 'pass' and v.get('stamp') == stamp_of(os.path.join(a.videos, video_name(g)))


def name_videos(games, work):
    """Give every game its video's title: its own, or "Title (2)" and so on where several patches share one. A game keeps
    the name its state file gives its video, so an edition added later never takes the name, and the owner's verdict,
    of one already made."""
    games, taken = sorted(games, key=lambda g: g['folder'].lower()), set()
    for g in games:
        g.pop('video_title', None)
        try:
            with open(os.path.join(work, 'batch', g['name'] + '.json')) as f:
                had = str(json.load(f).get('mp4') or '')
        except (OSError, ValueError):
            continue
        n = re.fullmatch(re.escape(re.sub(r'[\\/:*?"<>|]', '-', g['title'])) + r'(?: \((\d+)\))?\.mp4', had)
        title = n and (g['title'] if not n.group(1) else '%s (%s)' % (g['title'], n.group(1)))
        if title and title not in taken:
            taken.add(title)
            g['video_title'] = title
    for g in games:
        k = 1
        while 'video_title' not in g:
            title = g['title'] if k == 1 else '%s (%d)' % (g['title'], k)
            if title not in taken:
                taken.add(title)
                g['video_title'] = title
            k += 1


def video_name(g):
    """The file name of a game's video in the videos folder."""
    return re.sub(r'[\\/:*?"<>|]', '-', g['video_title']) + '.mp4'


def stamp_of(path):
    """A video's version as the review page stamps it: size-mtime."""
    return '%d-%d' % (os.path.getsize(path), int(os.path.getmtime(path))) if os.path.isfile(path) else None


VARIANT = re.compile(r'[-_]add[-_][A-Za-z0-9_]+')


def plain_name(name):
    """A file or record name for a listing, without its variant suffix ("-add-..."), which names how the variant
    was made rather than what it is."""
    return VARIANT.sub('', name) if name else name


def video_row(g, st):
    """A video's line in videos.json."""
    return {'file': st.get('mp4'), 'title': g['title'], 'patch': g['folder'], 'patch_file': g['patch'],
            'should_show': SHOULD[need_of(g)], 'shows': SHOULD.get(st.get('source'), ''),
            'route': ROUTE_NAMES.get(st.get('route'), st.get('route') or ''), 'how': ROUTES.get(st.get('route'), ''),
            'recording': plain_name(st.get('rzx')), 'machine_played': bool(st.get('recorded')),
            'start_frame': st.get('start'),
            'has_loading_screen': bool(st.get('loading')), 'opens_with': st.get('opens_with') or '',
            'fixed_check': st.get('fixed_check'), 'redone_after_review': st.get('after_review'),
            'options_on': st.get('options_on', []),
            'remade_because': st.get('remade_because'), 'master': st.get('master'),
            'reel': 'show/%s/%s' % (g['folder'], S.clip_name(g['patch'], 'reel')),
            'still_wipe': 'wipe' in st.get('clips', {}), 'live_wipe': 'wipe_reel' in st.get('clips', {})}


def videos_list(games, states, a, held):
    """staging/videos.json: the videos this run made that wait for delivery, and staging/held.json: the games held
    back (failed twice by the owner, no new way to try them). The review folder is never touched here: nothing in it
    is removed or replaced until --deliver."""
    staging = staging_dir(a)
    rows = []
    for g in sorted(games, key=lambda g: g['folder'].lower()):
        st = states.get(g['name'], {})
        if st.get('status') == 'done' and st.get('staged') and os.path.isfile(os.path.join(staging, st.get('mp4', ''))):
            rows.append(video_row(g, st))
    os.makedirs(staging, exist_ok=True)
    for name, data in (('videos.json', {'made': time.strftime('%Y-%m-%d %H:%M'), 'videos': rows}),
                       ('held.json', {'made': time.strftime('%Y-%m-%d %H:%M'), 'held': held})):
        with open(os.path.join(staging, name + '.part'), 'w') as f:
            json.dump(data, f, indent=1)
        os.replace(os.path.join(staging, name + '.part'), os.path.join(staging, name))
    return len(rows)


def contact_sheet(games, states, path):
    """One frame from the middle of every reel, as the launcher shows it, labelled with the game and what it shows
    ("Enhanced" or "our build"), 2x: for the owner to look over."""
    from PIL import Image
    import install_art
    font = install_art.font_bytes()
    cells = []
    for g in sorted(games, key=lambda g: g['folder'].lower()):
        st = states.get(g['name'], {})
        clip = os.path.join(ROOT, 'show', g['folder'], S.clip_name(g['patch'], 'reel'))
        if st.get('status') != 'done' or not os.path.isfile(clip):
            continue
        e = S.read_clip(clip)
        frames = S.play(e['data'], e['width'], e['height'], e['frames'], True)[0]
        cells.append((g['title'], SHOULD.get(st.get('source'), '?'), frames[len(frames) // 2], e['width'], e['height']))
    cols, cw, ch = 8, 160 + 12, 120 + 24              # a gap between the cells, two label lines under each
    sheet = bytearray(cols * cw * ((len(cells) + cols - 1) // cols) * ch)
    width = cols * cw
    def text(t, x0, y0, colour):
        t = t if len(t) <= 20 else t[:19] + '.'
        for i, c in enumerate(t):
            code = ord(c) if 32 <= ord(c) < 127 else 63
            for cx, bits in enumerate(font[(code - 32) * 8:(code - 31) * 8]):
                for cy in range(8):
                    if bits >> cy & 1:
                        sheet[(y0 + cy) * width + x0 + 8 * i + cx] = colour
    for n, (title, shows, frame, w, h) in enumerate(cells):
        x0, y0 = (n % cols) * cw, (n // cols) * ch
        for y in range(h):
            sheet[(y0 + y) * width + x0:(y0 + y) * width + x0 + w] = frame[y * w:(y + 1) * w]
        text(title, x0, y0 + 121, 0xFF)
        text(shows, x0, y0 + 131, 0xBC if shows == 'Enhanced' else 0x1F)
    rows = len(sheet) // width
    rgb = bytes(v for i in sheet for v in S.rgb_of(i))
    Image.frombytes('RGB', (width, rows), rgb).resize((width * 2, rows * 2), Image.NEAREST).save(path)
    return len(cells)


def main(argv=None):
    ap = argparse.ArgumentParser(prog='show_batch.py', description=__doc__.split('\n\n')[0])
    ap.add_argument('--work', default=os.path.expanduser('~/Dev_Projects/nexclash/show-work'))
    ap.add_argument('--jobs', type=int, default=6)
    ap.add_argument('--only', nargs='*', help='these games (their name or patch folder) only')
    ap.add_argument('--published', metavar='DIR',
                    help='a patches folder as published (jattree/nxc main): a patch there in another version, or one '
                         'this branch lacks, is taken from it')
    ap.add_argument('--find-start', nargs='*', metavar='NAME',
                    help='find start keys by trying (the held games and those with no recording, or these): what '
                         'works goes into show_picks.json as the game\'s keys, what does not is reported')
    ap.add_argument('--deliver', nargs='*', metavar='FILE',
                    help='move the staged videos (all, or these files) into the review folder together, and stop')
    ap.add_argument('--force', action='store_true', help='capture again even where nothing changed')
    ap.add_argument('--retry-failed', action='store_true', help='try again the games that failed for another reason')
    ap.add_argument('--redo', nargs='*', default=[], metavar='REASON',
                    help='capture again the games skipped for these reasons (such as "recording too short")')
    ap.add_argument('--hours', type=float, default=6, help='start no game after this many hours (default 6)')
    ap.add_argument('--allow-stale', action='store_true', help='run even when the records are behind their remote')
    ap.add_argument('--dumps', default=os.path.expanduser('~/Dev_Projects/nexclash/show-work/dumps'),
                    help='more game files (the patches\' dumps) to build from, read only; never in a repository')
    ap.add_argument('--recordings', metavar='FILE',
                    help='a JSON file, {patch folder: [recordings]}, of RZX files outside the reference files, for the '
                         'games whose record names none that is there; the file stays on this machine')
    ap.add_argument('--attempt-seconds', type=int, default=240, help='give up an attempt after this long (default 240)')
    ap.add_argument('--videos', default=os.path.expanduser('~/Dev_Projects/nexclash/test/Launcher clips preview/all'),
                    help='where the video a game goes')
    ap.add_argument('--reference', default=os.environ.get('NXC_REFERENCE', os.path.expanduser(
        '~/Dev_Projects/nexclash/reference-local')))
    ap.add_argument('--records', default=os.environ.get('NXC_RECORDS', os.path.expanduser(
        '~/Dev_Projects/nexclash/nexclash/docs/records')))
    ap.add_argument('--overspec', default=os.environ.get('OVERSPEC', os.path.expanduser(
        '~/Dev_Projects/overspec/desktop/overspec')))
    a = ap.parse_args(argv)
    global PUBLISHED
    PUBLISHED = os.path.abspath(a.published) if a.published else None
    if a.deliver is not None:
        return deliver(a, a.deliver)
    if a.find_start is not None:
        return find_starts(a)
    a.work = os.path.abspath(a.work)
    os.makedirs(os.path.join(a.work, 'batch'), exist_ok=True)
    recordings = {}
    if a.recordings:
        with open(a.recordings) as f:
            recordings = json.load(f)
    games = discover(a.reference, a.records, a.work, a.dumps, recordings)
    check_inputs(a, games)
    name_videos(games, a.work)
    states, todo = {}, []
    held, fails = [], failures(a)
    review = {}
    results = os.path.join(os.path.dirname(a.videos), 'review', 'results.json')
    if os.path.isfile(results):                 # the owner's verdicts on the videos (the review page)
        with open(results) as f:
            review = json.load(f)
    for g in games:
        g['key'] = key_of(g)
        path = os.path.join(a.work, 'batch', g['name'] + '.json')
        st = None
        if os.path.isfile(path):
            with open(path) as f:
                st = json.load(f)
        g['not_tried'] = why_not(g)
        if g['not_tried']:
            remove_clips(g['folder'], g['patch'])
            continue
        wanted = not a.only or g['name'] in a.only or g['folder'] in a.only
        fresh = st and st.get('key') == g['key'] and ((st['status'] == 'skipped' and st.get('reason') not in a.redo) or (
            st['status'] == 'done' and all(os.path.isfile(os.path.join(ROOT, 'show', g['folder'], S.clip_name(
                g['patch'], k))) for k in st.get('clips', {}))) or (st['status'] == 'failed' and not a.retry_failed))
        verdict = review.get(video_name(g)) or {}
        if st and st.get('status') == 'done' and verdict.get('verdict') == 'pass' and verdict.get('stamp') == stamp_of(
                os.path.join(a.videos, video_name(g))):
            states[g['name']] = dict(st, review='pass')     # passed by the owner: final, never made again
            continue
        if st and st.get('route') == 'played' and st.get('status') == 'done':
            states[g['name']] = st                          # the owner's own play: the batch never remakes it
            continue
        failed = fails.get(video_name(g), [])
        if len(failed) >= 2 and not (g['pick'].get('keys') or g['pick'].get('rzx') or g['pick'].get('remake')):
            held.append({'file': video_name(g), 'patch': g['folder'], 'title': g['title'],     # no third guess
                         'failed': [{'when': w, 'reasons': r, 'note': n} for w, r, n in failed],
                         'tried': [{k: t.get(k) for k in ('route', 'rzx', 'error') if t.get(k)}
                                   for t in (st or {}).get('tries', [])][-6:],
                         'last_route': (st or {}).get('route'), 'last_start': (st or {}).get('start')})
            if st:
                states[g['name']] = dict(st, held=True)
            continue
        if verdict.get('verdict') == 'fail' and verdict.get('stamp') == stamp_of(os.path.join(a.videos, video_name(g))):
            g['review'] = {'reasons': verdict.get('reasons', []), 'note': verdict.get('note', '')}
            fresh = False                                   # failed by the owner: made again
        if g['pick'].get('remake'):
            g['remade_because'] = g['pick']['remake']
        if st and st.get('status') == 'failed':
            g['failed_before'] = sorted({t['route'] for t in st.get('tries', []) if not t.get('ok')})
        if st and (fresh and not a.force or not wanted):
            states[g['name']] = st
        elif wanted:
            todo.append(g)
    say('%d patches: %d without a recording to use, %d up to date, %d to capture' % (
        len(games), sum(1 for g in games if g['not_tried']), len(states), len(todo)))
    stop_at = time.time() + a.hours * 3600
    with concurrent.futures.ProcessPoolExecutor(max_workers=max(1, a.jobs)) as pool:
        futures = {pool.submit(run, g, a): g for g in todo}
        for n, fut in enumerate(concurrent.futures.as_completed(futures), 1):
            g = futures[fut]
            if time.time() > stop_at:                   # the run's time is up: games not started wait for the next run
                for f in futures:
                    f.cancel()
            if fut.cancelled():
                continue
            try:
                st = fut.result()
            except Exception as e:              # a worker that died: the game is tried again next time
                say('[%d/%d] %s: the worker failed: %s' % (n, len(todo), g['folder'], e))
                continue
            states[g['name']] = st
            say('[%d/%d] %s: %s %s (%d s)' % (n, len(todo), g['folder'], st['status'],
                                               ', '.join(st.get('clips', {})) or st.get('reason', ''), st['seconds']))
    games_txt = make_release.games_index(os.path.join(ROOT, 'patches'), make_release.published(os.path.join(ROOT,
                                                                                                          'patches')))
    check = os.path.join(a.work, 'batch', 'pack')
    shutil.rmtree(check, ignore_errors=True)
    names = S.release_pack(games_txt, os.path.join(ROOT, 'show'), check, say=say)
    total = sum(os.path.getsize(os.path.join(check, *n.split('/'))) for n in names)
    table, failing, met = coverage(games, states, total)
    n = videos_list(games, states, a, held)
    say('staged: %d new videos in %s; held: %d games' % (n, staging_dir(a), len(held)))
    try:
        n = contact_sheet(games, states, os.path.join(os.path.dirname(a.videos), 'Reels contact sheet.png'))
        say('contact sheet: %d reels' % n)
    except Exception as e:                      # the sheet is for looking at; the run stands without it
        say('contact sheet failed: %s' % e)
    with open(os.path.join(ROOT, 'show', 'COVERAGE.md'), 'w') as f:
        f.write(table)
    say('meets the rule: %d of %d (Enhanced %d, our build %d); the pack %d bytes' % (
        sum(met.values()), len(games), met['enhanced'], met['default'], total))
    for folder, why, _ in failing:
        say('FALLS SHORT: %s: %s' % (folder, why))
    return 1 if failing else 0


if __name__ == '__main__':
    sys.exit(main())
