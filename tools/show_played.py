#!/usr/bin/env python3
"""A reel from the owner's own play: the exact Next replay the play queue kept (tools/show_queue.py) is rendered by
OverSpec's headless player (overspec-next-preview: 320x240 pictures, 25 a second of the machine's time, with its
sound), and the reel is its last 5 seconds, ending half a second before the replay's end. No play proof: he was
playing. The cheap checks stay (the picture changes, it is not black), the loading screen goes in front, and the video
waits in staging for the review page, marked "played by the owner".

  show_played.py NAME ...       cut the games named (the batch's name or the patch folder) from their latest replay"""
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault('NXC_ZX0_DIR', os.path.expanduser('~/Dev_Projects/ZXNext_Tools/ZX0/src'))
import numpy as np  # noqa: E402
import show_batch as B  # noqa: E402
import show_capture as C  # noqa: E402
import show_pack as S  # noqa: E402

PLAYER = os.path.expanduser('~/Dev_Projects/overspec/desktop/overspec-next-preview')
W, H, SAMPLES = 320, 240, 1764       # a picture, and the mono samples after it (40 ms at 44.1 kHz)
TAIL, GAP = 125, 13                  # 5 seconds, ending half a second before the end


def reel_file(replay):
    """The replay's data: OverSpec's descriptor (a small JSON naming its file beside it) or the data itself."""
    try:
        with open(replay) as f:
            body = json.load(f)
        return os.path.join(os.path.dirname(replay), body['file'])
    except (ValueError, UnicodeDecodeError, KeyError):
        return replay


def frame_count(replay):
    """The replay's Next frames, verified by the player (picture, sound and state), or 0."""
    r = subprocess.run([PLAYER, reel_file(replay), '--verify'], capture_output=True, text=True, timeout=1800)
    m = __import__('re').search(r'PASS: (\d+) Next replay frames', r.stdout)
    return int(m.group(1)) if r.returncode == 0 and m else 0


def picture_count(replay):
    """How many pictures (25 a second) the replay holds."""
    return frame_count(replay) // 2


def pictures(replay):
    """The replay's pictures and sound, one turn of it (the player loops): (list of 240x320x3 arrays, int16
    samples, 1764 a picture)."""
    n = picture_count(replay)
    if not n:
        raise RuntimeError('the replay does not verify')
    step = W * H * 4 + SAMPLES * 2
    p = subprocess.Popen([PLAYER, reel_file(replay), '--sound'], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    pics, sound = [], []
    try:
        for _ in range(n):
            chunk = p.stdout.read(step)
            if len(chunk) < step:
                break
            pics.append(np.frombuffer(chunk[:W * H * 4], dtype=np.uint8).reshape(H, W, 4)[..., :3].copy())
            sound.append(np.frombuffer(chunk[W * H * 4:], dtype='<i2'))
    finally:
        p.kill()
        p.wait()
    return pics, (np.concatenate(sound) if sound else np.zeros(0, dtype='<i2'))


def still_tail(pics, least=0.01):
    """Where his play ends before a still stretch at the end of the take (a pause before he closed): the first of the
    frames, counted from the end, that each change less than 1% of the picture from the one before."""
    end = len(pics)
    while end > TAIL + GAP + 1 and (pics[end - 1] != pics[end - 2]).any(axis=-1).mean() < least:
        end -= 1
    return end


def cut(a, g, st_queue):
    """One game's reel, video and staging entry from its latest replay. -> a line for the log."""
    replay = st_queue['replay']
    pics, sound = pictures(replay)
    if len(pics) < TAIL + GAP:
        raise RuntimeError('only %d pictures' % len(pics))
    # The last five seconds before he stopped; if they hold still or go black (a pause, a death, a docking),
    # the latest five seconds of his play that do show play, a second at a time, never into the first third.
    end, first_why = still_tail(pics) - GAP, None
    while True:
        stretch = pics[end - TAIL:end]
        spec = [C.to_index(p[24:216, 32:288]) for p in stretch]   # the Spectrum's 256x192, the launcher's indices
        ok, why = C.lively([s for s in spec for _ in (0, 1)])       # the cheap checks, on 50 a second
        if ok:
            break
        first_why = first_why or why
        end -= 25
        if end - TAIL < len(pics) // 3:                             # nowhere passes (a dark or slow-drawing game):
            end = len(pics) - GAP                                   # his last five seconds, as he asked, flagged
            stretch = pics[end - TAIL:end]
            spec = [C.to_index(p[24:216, 32:288]) for p in stretch]
            break
    back = (len(pics) - GAP - end) // 25                          # seconds before the usual place
    name = g['name']
    src = os.path.join(a.work, 'sources')
    for kind in ('reel', 'wipe', 'wipe_reel'):
        C.shutil.rmtree(os.path.join(src, name + '.' + kind), ignore_errors=True)
    frames = list(range(end - TAIL, end))
    crops = C.track_crop(dict(zip(frames, spec)), frames)
    C.write_source(os.path.join(src, name + '.reel'),
                   {'folder': g['folder'], 'patch': g['patch'], 'fps': 25, 'type': 'reel', 'build': B.need_of(g),
                    'origin': 'played by the owner: %s, pictures %d-%d of %d' % (os.path.basename(os.path.dirname(replay)),
                                                                              frames[0], frames[-1], len(pics))},
                   [spec[i][y:y + C.PH, x:x + C.PW] for i, (x, y) in enumerate(crops)])
    work = os.path.join(a.work, name)
    os.makedirs(work, exist_ok=True)
    np.savez_compressed(os.path.join(work, 'capture.npz'), frames=np.repeat(np.array(frames), 2),
                        nexclash=np.stack([s for s in spec for _ in (0, 1)]), reel_crops=np.array(crops))
    made = S.encode_sources([os.path.join(src, name + '.reel')], os.path.join(B.ROOT, 'show'), zx0=True,
                            say=lambda *x: None)
    kinds = {S.TYPE_NAMES[e['type']]: len(e['data']) for _, e, _ in made}
    B.remove_clips(g['folder'], g['patch'], keep=kinds)
    st = {'name': name, 'folder': g['folder'], 'patch': g['patch'], 'title': g['title'], 'key': g['key'],
          'enhanced': bool(g['enhanced']), 'need': B.need_of(g), 'status': 'done', 'clips': kinds,
          'source': B.need_of(g), 'route': 'played', 'start': frames[0], 'rzx': None,
          'replay': replay, 'played_when': st_queue.get('when'),
          'options_on': B.options_of(g['enhanced']) if B.need_of(g) == 'enhanced' else [],
          'fixed_check': {'check': 'played by the owner', 'pictures': len(pics), 'stretch': [frames[0], frames[-1]],
                          'seconds_back': back, 'last_five_refused': first_why},
          'tries': [{'route': 'played', 'ok': True}]}
    # the video: the loading screen (or title picture), then the stretch, each picture twice (50 a second)
    # a passed video is final, unless the owner asked for a new one because the game itself changed
    # (staging/refresh.json: {"refresh": {name: why}}), e.g. a patch that has gained Enhanced colours
    refresh = os.path.join(B.staging_dir(a), 'refresh.json')
    why_new = None
    if os.path.isfile(refresh):
        with open(refresh) as f:
            why_new = json.load(f).get('refresh', {}).get(g['name'])
    st['mp4'] = B.make_mp4(dict(g, remade_because=why_new) if why_new else dict(g), st, a)
    st['loading'] = st.get('opens_with') == 'loading screen'
    with open(os.path.join(a.work, 'batch', name + '.json'), 'w') as f:
        json.dump(st, f, indent=1)
    staged = os.path.join(B.staging_dir(a), 'videos.json')
    rows = []
    if os.path.isfile(staged):
        with open(staged) as f:
            rows = json.load(f).get('videos', [])
    row = B.video_row(g, st)
    row.update(route='played by the owner',
               how='the owner played our build; the last 5 seconds before he stopped' if not back else
               'the owner played our build; 5 seconds from %d s before he stopped (after that %s)' % (back, first_why),
               check_note=first_why if first_why and not back else None,
               replay=os.path.relpath(os.path.dirname(replay), os.path.dirname(a.videos)) if replay else None)
    rows = [r for r in rows if r['file'] != row['file']] + [row]
    with open(staged + '.part', 'w') as f:
        json.dump({'made': time.strftime('%Y-%m-%d %H:%M'), 'videos': rows}, f, indent=1)
    os.replace(staged + '.part', staged)
    return '%s: staged %s' % (g['title'], st['mp4'])


def main(argv=None):
    import argparse
    import show_queue as Q
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('names', nargs='+')
    a = Q.main_args(ap, argv)
    games = Q.games_of(a)
    st = Q.load_state(a)
    for g in games:
        if g['name'] in a.names or g['folder'] in a.names:
            try:
                print(cut(a, g, st['played'][g['name']]), flush=True)
            except Exception as e:                  # offered again the next time the queue runs
                print('%s: not kept: %s' % (g['title'], e), flush=True)
                redo, again = Q.redo_path(a), {}
                if os.path.isfile(redo):
                    with open(redo) as f:
                        again = json.load(f).get('redo', {})
                again[g['name']] = 'the take could not be used: %s' % e
                with open(redo + '.part', 'w') as f:
                    json.dump({'redo': again}, f, indent=1)
                os.replace(redo + '.part', redo)
    return 0


def cut_all(a, games, st):
    for g in games:
        if g['name'] in st['played'] and st['played'][g['name']].get('replay'):
            try:
                print(cut(a, g, st['played'][g['name']]), flush=True)
            except Exception as e:
                print('%s: %s' % (g['title'], e), flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
