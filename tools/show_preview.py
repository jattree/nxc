#!/usr/bin/env python3
"""Previews of the launcher's show pack, as the panel would show it: MP4 and GIF at 2x of each game's loading picture then
its reel looping, of each wipe style, and an MP4 of the whole launcher screen with the panel playing.

    show_preview.py OUT_DIR --work WORK [--show show/] [NAME...] [--background SCREEN.png]

The reels and the live wipe are decoded from the pack that make_release.py would build from show/ (show_pack.py's
reference decoder: what the player must show, frame for frame, each held its period). The other wipe styles come from
the same-instant frames tools/show_batch.py kept in WORK. The loading picture is drawn as the launcher draws it
(nxc_launcher.py picture). Needs Pillow, numpy and ffmpeg.
"""
import argparse, glob, json, os, subprocess, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import show_pack as S  # noqa: E402
import show_capture as C  # noqa: E402

PW, PH = S.PANEL_W, S.PANEL_H
LUT = np.array([S.rgb_of(i) for i in range(256)], dtype=np.uint8)
LABEL_H = 14                # the strip under a wipe for its two words
STYLES = {
    'sweep': 'Still sweep: the original holds, a divider sweeps across to NexClash, holds, and sweeps back.',
    'live': 'Live sweep: both versions play in step while the divider sweeps across and back.',
    'split': 'Sliding split: both versions play in step, NexClash left and the original right, the split sliding to and fro.',
}


def rgb(frame):
    return LUT[frame]


def ffmpeg(frames_rgb, path, fps=50, gif=False):
    """Write RGB frames (all one size) as an MP4 (H.264, lossless-looking) or a GIF (its own palette)."""
    h, w = frames_rgb[0].shape[:2]
    if gif:
        args = ['-vf', 'split[a][b];[a]palettegen=max_colors=64:stats_mode=full[p];[b][p]paletteuse=dither=none',
                '-loop', '0']
    else:
        args = ['-c:v', 'libx264', '-pix_fmt', 'yuv444p', '-crf', '10', '-preset', 'slow', '-movflags', '+faststart']
    p = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', '%dx%d' % (w, h),
                          '-r', str(fps), '-i', '-'] + args + [path], stdin=subprocess.PIPE)
    for f in frames_rgb:
        p.stdin.write(np.ascontiguousarray(f).tobytes())
    p.stdin.close()
    if p.wait():
        raise RuntimeError('ffmpeg failed on %s' % path)


def scale(img, n=2):
    return img.repeat(n, axis=0).repeat(n, axis=1)


def label_strip(left, right, width=PW):
    """A strip under the panel, outside the picture, with a word at each end in the launcher's own font (Press Start 2P,
    8x8, 1:1): lime on the left, ivory on the right."""
    import install_art
    font = install_art.font_bytes()
    out = np.zeros((LABEL_H, width), dtype=np.uint8)
    for text, x0, colour in ((left, 1, 0xBC), (right, width - 1 - 8 * len(right), 0xFF)):
        for i, ch in enumerate(text):
            cols = font[(ord(ch) - 32) * 8:(ord(ch) - 31) * 8]
            for cx, bits in enumerate(cols):
                for cy in range(8):
                    if bits >> cy & 1:
                        out[3 + cy, x0 + 8 * i + cx] = colour
    return rgb(out)


def ticks(frames, period):
    """Decoded frames -> 50 Hz frames, each held its period."""
    return [f for f in frames for _ in range(max(1, period))]


def panel(f, e):
    return np.frombuffer(S.panel(f.tobytes() if isinstance(f, np.ndarray) else f, e), dtype=np.uint8).reshape(PH, PW)


def sweep_still(orig, nex):
    """The wipe pair as the launcher plays it: the original 1.5 s, a sweep of 2 s, NexClash 2 s, back 2 s, 0.5 s."""
    out = []
    plan = [(75, 0, 0), (100, 0, PW), (100, PW, PW), (100, PW, 0), (25, 0, 0)]
    for n, x0, x1 in plan:
        for i in range(n):
            x = int(round(x0 + (x1 - x0) * i / n))
            f = orig.copy()
            f[:, :x] = nex[:, :x]
            out.append(C.divider(f, x) if 0 < x < PW else f)
    return out


def load_picture(work, name):
    path = os.path.join(work, name, 'loading.npy')
    return np.load(path) if os.path.isfile(path) else None


def dotted():
    """The launcher's panel before a picture: black with a dim dot every fourth pixel."""
    f = np.zeros((PH, PW), dtype=np.uint8)
    f[::4, ::4] = 0x24
    return f


def main(argv=None):
    ap = argparse.ArgumentParser(prog='show_preview.py', description=__doc__.split('\n\n')[0])
    ap.add_argument('out')
    ap.add_argument('names', nargs='*')
    ap.add_argument('--work', required=True)
    ap.add_argument('--show', default=os.path.join(ROOT, 'show'))
    ap.add_argument('--background', default=os.path.expanduser('~/Dev_Projects/nexclash/test/INSTALL.NEX/34-launcher-all.png'))
    ap.add_argument('--mockup', default='3d_stock_car_championship_1988_firebird_software',
                    help='the game the launcher screen shows (its name in WORK/batch)')
    a = ap.parse_args(argv)
    import make_release
    games_txt = make_release.games_index(os.path.join(ROOT, 'patches'), make_release.published(os.path.join(ROOT,
                                                                                                          'patches')))
    import tempfile, shutil
    tmp = tempfile.mkdtemp(prefix='show-preview-', dir=a.work)
    try:
        names = S.release_pack(games_txt, a.show, tmp, say=lambda *x: None)
        head, table, entries, files = S.read_pack(tmp, games_txt)
        sizes = {n: os.path.getsize(os.path.join(tmp, *n.split('/'))) for n in names}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    rows = S.catalogue(games_txt)
    games = []
    for path in sorted(glob.glob(os.path.join(a.work, 'batch', '*.json'))):       # the games show_batch.py made
        with open(path) as f:
            st = json.load(f)
        if st.get('status') == 'done' and (not a.names or st['name'] in a.names or st['folder'] in a.names):
            games.append({'name': st['name'], 'folder': st['folder'], 'patch': st['patch']})
    os.makedirs(a.out, exist_ok=True)
    report, mock = [], {}
    for g in games:
        row = rows.get((g['folder'], g['patch']))
        es = {S.TYPE_NAMES[e['type']]: e for e in (S.entries_for(table, entries, row) if row is not None else [])}
        if 'reel' not in es:
            print('%s: no reel in the pack' % g['name'])
            continue
        title = g['folder'].split(' (')[0]
        reel = S.decode_entry(files[S.card_path(es['reel'])], es['reel'])
        pic = load_picture(a.work, g['name'])
        still = pic if pic is not None else dotted()
        seq = [still] * 100 + ticks([panel(f, es['reel']) for f in reel], es['reel']['period']) * 2
        ffmpeg([scale(rgb(f)) for f in seq], os.path.join(a.out, '%s - reel.mp4' % title))
        ffmpeg([scale(rgb(f)) for f in seq[::2]], os.path.join(a.out, '%s - reel.gif' % title), fps=25, gif=True)
        mock[g['name']] = {'still': still, 'reel': ticks([panel(f, es['reel']) for f in reel], es['reel']['period'])}
        line = {'game': title, 'file': S.card_path(es['reel']), 'file_bytes': es['reel']['file_length'],
                'reel': es['reel']['length'], 'reel_fps': 50 / es['reel']['period'],
                'reel_frames': es['reel']['frames'], 'reel_kib_s': round(es['reel']['length'] / 1024 /
                                                                         (es['reel']['frames'] * es['reel']['period'] / 50), 1)}
        cap = os.path.join(a.work, g['name'], 'capture.npz')
        pick = os.path.join(a.work, g['name'], 'pick.json')
        wipes = {}
        if 'wipe' in es:
            o, n = S.decode_entry(files[S.card_path(es['wipe'])], es['wipe'])
            wipes['sweep'] = sweep_still(panel(o, es['wipe']), panel(n, es['wipe']))
            line['wipe'] = es['wipe']['length']
        if 'wipe_reel' in es:
            wipes['live'] = ticks([panel(f, es['wipe_reel']) for f in S.decode_entry(files[S.card_path(es['wipe_reel'])],
                                                                                      es['wipe_reel'])],
                                  es['wipe_reel']['period']) * 2
            line['wipe_reel'] = es['wipe_reel']['length']
        if os.path.isfile(cap) and os.path.isfile(pick):
            d = np.load(cap)
            with open(pick) as f:
                p = json.load(f)
            if p.get('wipe_reel'):
                fr = list(d['frames'])
                x, y = p['wipe_reel']['crop']
                span = [fr.index(k) for k in range(p['wipe_reel']['start'], p['wipe_reel']['start'] +
                                                   p['wipe_reel']['frames']) if k in fr]
                o = [d['original'][i][y:y + PH, x:x + PW] for i in span][::2]
                n = [d['nexclash'][i][y:y + PH, x:x + PW] for i in span][::2]
                wipes['split'] = ticks(C.live_wipe(o, n, 'split'), 2) * 2
        mock[g['name']]['wipes'] = wipes
        strip = label_strip('NEXCLASH', 'ORIGINAL')
        for style, seq in wipes.items():
            framed = [np.concatenate([rgb(f), strip]) for f in seq]
            ffmpeg([scale(f) for f in framed], os.path.join(a.out, '%s - wipe %s.mp4' % (title, style)))
            ffmpeg([scale(f) for f in framed[::2]], os.path.join(a.out, '%s - wipe %s.gif' % (title, style)), fps=25,
                   gif=True)
        report.append(line)
        print('%s: reel %d bytes, wipes %s' % (title, es['reel']['length'], ', '.join(wipes) or 'none'))
    if a.mockup in mock and os.path.isfile(a.background):
        from PIL import Image
        bg = np.asarray(Image.open(a.background).convert('RGB'))
        m = mock[a.mockup]
        seq = [m['still']] * 100 + m['reel'] * 2
        for style in ('sweep', 'live'):
            if style in m['wipes']:
                seq += m['wipes'][style]
        seq += m['reel']
        frames = []
        for f in seq:
            img = bg.copy()
            img[120:120 + 2 * PH, 316:316 + 2 * PW] = scale(rgb(f))
            frames.append(img)
        ffmpeg(frames, os.path.join(a.out, 'Launcher mock-up.mp4'))
    with open(os.path.join(a.out, 'sizes.json'), 'w') as f:
        json.dump({'entries': report, 'files': sizes, 'total': sum(sizes.values())}, f, indent=1)
    print('pack: %s, %d bytes in all' % (', '.join('%s %d' % kv for kv in sizes.items()), sum(sizes.values())))
    return 0


if __name__ == '__main__':
    sys.exit(main())
