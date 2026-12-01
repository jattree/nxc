#!/usr/bin/env python3
"""The launcher's clips for the whole catalogue, in one command: for every published patch with a recording, capture
(tools/show_capture.py), choose the stretch, encode into show/ (tools/show_pack.py) and pack; then a coverage table.

    show_batch.py [--work ~/nxc-show-work] [--jobs 6] [--only NAME_OR_FOLDER ...] [--force] [--retry-failed]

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
import argparse, concurrent.futures, glob, hashlib, json, os, re, shutil, sys, time, traceback, zlib
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
os.environ.setdefault('NXC_ZX0_DIR', os.path.expanduser('~/Dev_Projects/ZXNext_Tools/ZX0/src'))   # before nxc reads it
import make_release, nxc, show_pack as S  # noqa: E402

CAPTURE_VERSION = 2          # bump when the capture or the encoder changes what they make: every game is made again
TRIES = 3                    # recordings tried for a game, the best first
MIN_FRAMES = 400             # a recording shorter than this is not tried
SNAPSHOTS = ('.z80', '.sna')
REASONS = {                  # the coverage table's reasons, by the words of the capture's error
    'stays nearly in step': 'drift', 'never reaches its start': 'start not matched', 'too short': 'recording too short',
    'nxc.py': 'build failed', 'time limit': 'over the time limit', 'recording moves': 'nothing moves'}
SOURCES = {'enhanced': 'NexClash, Enhanced', 'default': 'NexClash', 'original': 'original game'}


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


def enhanced_args(patch):
    """The nxc.py options of a patch's Enhanced colours: a colour set, a set that needs 2 MB, or a toggle; [] for none."""
    for name in nxc.colour_sets(patch):
        if 'enhanced' in name.lower():
            return ['--colours', name]
    for b in nxc.big_sets(patch):
        name = b['name'].decode('ascii', 'replace')
        if 'enhanced' in name.lower():
            return ['--colours', name, '--ram', '2mb']
    for name, _ in nxc.toggles_of(patch):
        if 'enhanced' in name.lower():
            return ['--toggle', name]
    return []


def discover(reference, records, work):
    """Every published patch -> its game: folder, patch, the reference copy of its target, its recordings and build."""
    cache_path = os.path.join(work, 'batch', 'md5-cache.json')
    cache = {}
    if os.path.isfile(cache_path):
        with open(cache_path) as f:
            cache = {k: tuple(v) for k, v in json.load(f).items()}
    by_md5 = {}
    for here, _, names in os.walk(reference, followlinks=True):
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
    for folder, name in make_release.published(os.path.join(ROOT, 'patches')):
        with open(os.path.join(ROOT, 'patches', folder, name), 'rb') as f:
            patch = f.read()
        with open(os.path.join(ROOT, 'patches', folder, name[:-4] + '.nfo'), errors='replace') as f:
            md5s = re.findall(r'MD5\s+([0-9a-f]{32})', f.read())
        kinds = sorted({n.rsplit('.', 1)[-1].lower() for t in nxc.targets(patch) for n, _, _ in t['files']})
        target = next((by_md5[m] for m in md5s if m in by_md5 and by_md5[m].lower().endswith(SNAPSHOTS)), None)
        rzxs, others = [], []
        title = titles.get((folder, name), folder.split(' (')[0])
        for r in recs:
            exact = ((r.get('inputs') or {}).get('snapshot') or {}).get('md5') in md5s
            if exact or same_title(r.get('game') or (r.get('status') or {}).get('title') or '', title):
                for x in (r.get('inputs') or {}).get('recordings') or []:
                    p = os.path.join(reference, x['path'])
                    if p.lower().endswith('.rzx') and os.path.isfile(p) and p not in rzxs + others:
                        (rzxs if exact else others).append(p)
        pick = picks.get(folder, picks.get(slug(folder), {}))
        g = {'name': slug(folder), 'folder': folder, 'patch': name, 'title': title, 'kinds': kinds, 'game': target,
             'rzxs': rzxs, 'others': others, 'enhanced': pick.get('enhanced', enhanced_args(patch)),
             'pick': pick, 'patch_md5': hashlib.md5(patch).hexdigest()}
        if pick.get('rzx'):
            g['rzxs'] = [os.path.join(reference, pick['rzx'])]
        games.append(g)
    shared = {g['name'] for g in games if sum(h['name'] == g['name'] for h in games) > 1}
    for g in games:                             # a folder of two patches: a name for each
        if g['name'] in shared:
            g['name'] = '%s_%06x' % (g['name'][:48], zlib.crc32(g['patch'].encode('utf-8')) & 0xFFFFFF)
    return games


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
             'pick': g['pick'], 'game': g['game'] and (g['game'], os.path.getsize(g['game'])),
             'rzxs': [(p, os.path.getsize(p)) for p in g['rzxs'] + g['others']]}
    return hashlib.sha1(json.dumps(parts, sort_keys=True).encode()).hexdigest()


def why_not(g):
    """The reason a game is not even tried, or None: every game with a recording gets a clip, if only of the original."""
    if g['pick'].get('skip'):
        return 'skipped by hand: %s' % g['pick']['skip']
    if not g['rzxs'] and not g['others']:
        return 'no recording'
    return None


def order_recordings(g, paths, whole=False):
    """Recordings, those that start where the game's build does first, then the longest: [(path, frames, how)]. A build
    plays a recording's first part only; the original (whole) plays all its parts."""
    import numpy as np
    import skoolkit.rzxplay as rp
    from skoolkit.snapshot import Snapshot
    import show_capture as C
    target = C.target_state(g['game']) if g['game'] else None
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


def run(g, a):
    """One game, in a worker: capture with the best recording that stays in step, encode, record the outcome."""
    import show_capture as C
    state_path = os.path.join(a.work, 'batch', g['name'] + '.json')
    log_path = os.path.join(a.work, 'batch', g['name'] + '.log')
    out = {'name': g['name'], 'folder': g['folder'], 'patch': g['patch'], 'title': g['title'], 'key': g['key'],
           'enhanced': bool(g['enhanced']), 'tries': []}
    t0 = time.time()
    old = sys.stdout
    with open(log_path, 'w') as log:
        sys.stdout = log
        try:
            for path in glob.glob(os.path.join(a.work, 'sources', g['name'] + '.*')):
                shutil.rmtree(path)
            reason, result = None, None
            attempts = []
            exact = order_recordings(g, g['rzxs']) if g['game'] else []
            if exact:
                if g['enhanced']:
                    attempts.append(('enhanced', exact[0]))
                attempts.append(('default', exact[0]))
            whole = order_recordings(g, g['rzxs'], True) if g['game'] else []
            anyrec = whole + [r for r in order_recordings(g, g['others'], True) if r[0] not in [e[0] for e in whole]]
            attempts += [('original', r) for r in anyrec[:TRIES]]          # the next recording if one cannot be read
            if not anyrec:
                reason = 'no recording long enough'
            for source_try, (rzx, frames, how) in attempts:
                cfg = {'name': g['name'], 'folder': g['folder'], 'patch': g['patch'], 'game': g['game'], 'rzx': rzx,
                       'enhanced': g['enhanced'] if source_try == 'enhanced' else []}
                pick = dict(g['pick'])
                pick.pop('rzx', None)
                try:
                    result = C.run_game(cfg, pick, SimpleNamespace(work=a.work, reference='/', overspec=a.overspec,
                                                                   attempt_seconds=a.attempt_seconds),
                                        'original' if source_try == 'original' else 'patched')
                    out['tries'].append({'source': source_try, 'rzx': os.path.basename(rzx), 'ok': True})
                    out.update(rzx=os.path.basename(rzx), source=source_try)
                    break
                except KeyboardInterrupt:
                    raise
                except Exception as e:
                    msg = str(e) or type(e).__name__
                    r = reason_of(msg)
                    out['tries'].append({'source': source_try, 'rzx': os.path.basename(rzx), 'start': how,
                                         'error': msg[:200]})
                    if r is None:
                        traceback.print_exc()
                    reason = r or 'other: %s' % msg[:80]
            if result is None:
                out.update(status='skipped' if not reason.startswith('other') else 'failed', reason=reason)
                remove_clips(g['folder'], g['patch'])
            else:
                srcs = sorted(glob.glob(os.path.join(a.work, 'sources', g['name'] + '.*')))
                made = S.encode_sources(srcs, os.path.join(ROOT, 'show'), zx0=True, say=say)
                kinds = {S.TYPE_NAMES[e['type']]: len(e['data']) for _, e, _ in made}
                remove_clips(g['folder'], g['patch'], keep=kinds)
                out.update(status='done', clips=kinds, in_step=result.get('in_step'), nearly=result.get('nearly'),
                           patched_note=None if out['source'] != 'original' else
                           '; '.join('%s: %s' % (t['source'], t.get('error', '')[:60]) for t in out['tries'][:-1]))
                try:
                    out['mp4'] = make_mp4(g, out, a)
                except Exception as e:          # the video is a by-product: the game keeps its clips
                    out['mp4'] = 'failed: %s' % (str(e) or type(e).__name__)[:80]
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


def coverage(games, states, pack_total):
    """show/COVERAGE.md: a line a patch, and the counts."""
    rows, reasons, sources = [], {}, {}
    for g in sorted(games, key=lambda g: g['folder'].lower()):
        st = states.get(g['name'], {})
        clips = st.get('clips', {})
        size = sum(clips.values())
        reason = st.get('reason') or g.get('not_tried') or ''
        if reason.startswith('other: '):
            reason = reason_of(reason) or reason
        if st.get('status') == 'done':
            sources[st['source']] = sources.get(st['source'], 0) + 1
            reason = ''
            if st['source'] == 'original':      # why the patched build was not used
                reason = '; '.join('%s: %s' % (t['source'], reason_of(t.get('error', '')) or 'other')
                                   for t in st['tries'] if not t.get('ok')) or 'no copy of the game to build from'
        elif reason:
            reasons[reason.split(':')[0]] = reasons.get(reason.split(':')[0], 0) + 1
        mp4 = st.get('mp4', '')
        rows.append('| %s | %s | %s | %s | %s | %s | %s | %s |' % (
            g['folder'].replace('|', '/'), SOURCES.get(st.get('source'), '') if clips else '',
            'yes' if 'reel' in clips else 'no', 'yes' if 'wipe' in clips else 'no',
            'yes' if 'wipe_reel' in clips else 'no', '%.0f KB' % (size / 1000) if size else '',
            'yes' if mp4 and not mp4.startswith('failed') else ('failed' if mp4 else ''), reason))
    done = [s for s in states.values() if s.get('status') == 'done']
    head = ['# The launcher\'s clips: coverage', '',
            'Made by `tools/show_batch.py` (spec/SHOW-FORMAT.md). A row a published patch: where its reel comes from (our '
            'patched build with its Enhanced colours, the patched build, or the original game as the recording plays '
            'it), whether it has a reel, a still wipe and a live wipe, the size of its clips, whether its video was made, '
            'and why it has no clip or why the reel is of the original.', '',
            '- Patches: %d. With a reel: %d (%s). With a still wipe: %d. With a live wipe: %d.' % (
                len(games), len(done), ', '.join('%s %d' % (SOURCES[k], v) for k, v in sorted(sources.items())),
                sum('wipe' in s.get('clips', {}) for s in done), sum('wipe_reel' in s.get('clips', {}) for s in done)),
            '- The pack in a release: %d bytes (SHOW.IDX and a file a game).' % pack_total,
            '- Without a clip, by reason: %s.' % (', '.join('%s %d' % kv for kv in sorted(reasons.items(),
                                                                                           key=lambda kv: -kv[1])) or 'none'),
            '', '| Patch | Reel from | Reel | Still wipe | Live wipe | Size | Video | Note |',
            '|---|---|---|---|---|---|---|---|']
    return '\n'.join(head + rows) + '\n', reasons, sources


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


def make_mp4(g, st, a):
    """WORK's frames of the game's reel stretch, full screen, after its loading screen, 3x, 50 fps: the edit's video."""
    import numpy as np
    work = os.path.join(a.work, g['name'])
    d = np.load(os.path.join(work, 'capture.npz'))
    play = d['nexclash'] if st['source'] != 'original' else d['original']
    lut = np.array([S.rgb_of(i) for i in range(256)], dtype=np.uint8)
    frames = []
    scr = os.path.join(work, 'loading.scr')
    if not os.path.isfile(scr):                                 # the original's: a loading screen beside its recording
        rec = next((p for p in g['rzxs'] + g['others'] if os.path.basename(p) == st.get('rzx')), None)
        near = sorted(glob.glob(os.path.join(os.path.dirname(rec), '*.scr'))) if rec else []
        near = [p for p in near if os.path.getsize(p) == 6912]
        scr = next((p for p in near if 'load' in os.path.basename(p).lower()), near[0] if near else None)
    if scr:
        with open(scr, 'rb') as f:
            frames += loading_frames(f.read())
    for f in play:
        full = np.zeros((240, 320, 3), dtype=np.uint8)
        full[24:216, 32:288] = lut[f]
        frames.append(full)
    os.makedirs(a.videos, exist_ok=True)
    name = re.sub(r'[\\/:*?"<>|]', '-', g['video_title']) + '.mp4'
    path = os.path.join(a.videos, name)
    import subprocess
    p = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', '960x720', '-r',
                          '50', '-i', '-', '-c:v', 'libx264', '-pix_fmt', 'yuv444p', '-crf', '14', '-preset', 'fast',
                          '-movflags', '+faststart', path + '.part.mp4'], stdin=subprocess.PIPE)
    for f in frames:
        p.stdin.write(np.ascontiguousarray(f.repeat(3, axis=0).repeat(3, axis=1)).tobytes())
    p.stdin.close()
    if p.wait():
        raise RuntimeError('ffmpeg failed')
    os.replace(path + '.part.mp4', path)
    return name + ('' if scr else ' (no loading screen found)')


def main(argv=None):
    ap = argparse.ArgumentParser(prog='show_batch.py', description=__doc__.split('\n\n')[0])
    ap.add_argument('--work', default=os.path.expanduser('~/nxc-show-work'))
    ap.add_argument('--jobs', type=int, default=6)
    ap.add_argument('--only', nargs='*', help='these games (their name or patch folder) only')
    ap.add_argument('--force', action='store_true', help='capture again even where nothing changed')
    ap.add_argument('--retry-failed', action='store_true', help='try again the games that failed for another reason')
    ap.add_argument('--redo', nargs='*', default=[], metavar='REASON',
                    help='capture again the games skipped for these reasons (such as "recording too short")')
    ap.add_argument('--hours', type=float, default=6, help='start no game after this many hours (default 6)')
    ap.add_argument('--attempt-seconds', type=int, default=240, help='give up an attempt after this long (default 240)')
    ap.add_argument('--videos', default=os.path.expanduser('~/nxc-test/Launcher clips preview/all'),
                    help='where the video a game goes')
    ap.add_argument('--reference', default=os.environ.get('NXC_REFERENCE', os.path.expanduser(
        '~/Dev_Projects/nexclash-upstream/reference-local')))
    ap.add_argument('--records', default=os.environ.get('NXC_RECORDS', os.path.expanduser(
        '~/Dev_Projects/nexclash-upstream/nexclash/docs/records')))
    ap.add_argument('--overspec', default=os.environ.get('OVERSPEC', os.path.expanduser(
        '~/Dev_Projects/overspec/desktop/overspec')))
    a = ap.parse_args(argv)
    a.work = os.path.abspath(a.work)
    os.makedirs(os.path.join(a.work, 'batch'), exist_ok=True)
    games = discover(a.reference, a.records, a.work)
    seen = {}
    for g in sorted(games, key=lambda g: g['folder'].lower()):
        seen[g['title']] = seen.get(g['title'], 0) + 1
        g['video_title'] = g['title'] if seen[g['title']] == 1 else '%s (%d)' % (g['title'], seen[g['title']])
    states, todo = {}, []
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
        if st and (fresh and not a.force or not wanted):
            states[g['name']] = st
        elif wanted:
            todo.append(g)
    say('%d patches: %d without a recording, %d up to date, %d to capture' % (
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
    table, reasons, sources = coverage(games, states, total)
    with open(os.path.join(ROOT, 'show', 'COVERAGE.md'), 'w') as f:
        f.write(table)
    done = [s for s in states.values() if s.get('status') == 'done']
    say('reels %d (%s), still wipes %d, live wipes %d; the pack %d bytes; without clips: %s' % (
        sum('reel' in s['clips'] for s in done), ', '.join('%s %d' % kv for kv in sorted(sources.items())),
        sum('wipe' in s['clips'] for s in done), sum('wipe_reel' in s['clips'] for s in done), total,
        ', '.join('%s %d' % kv for kv in sorted(reasons.items(), key=lambda kv: -kv[1]))))
    return 0


if __name__ == '__main__':
    sys.exit(main())
