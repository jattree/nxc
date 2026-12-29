#!/usr/bin/env python3
"""The owner's play queue: for each game with no video he has passed, OverSpec opens on our published patch in a
window; he switches on the options the terminal names, plays, and closes the window, and the next game opens. His play
is kept as an exact Next replay, and everything is made from it afterwards by OverSpec's headless player: the reel is
the last 5 seconds, ending half a second before the replay's end.

  show_queue.py                 play the queue from where it was left (Ctrl-C stops; run it again to carry on)
  show_queue.py --list          what is left, in order
  show_queue.py --cut           cut the reels and videos of what has been played into staging (also done after each game)

The held games come first, then the failed ones, then those never made. Game files are linked into the queue's own
folder (WORK/queue), never into the repository."""
import argparse
import glob
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault('NXC_ZX0_DIR', os.path.expanduser('~/Dev_Projects/ZXNext_Tools/ZX0/src'))
import show_batch as B  # noqa: E402
import nxc  # noqa: E402

TAIL, GAP = 125, 13         # the reel, in the player's pictures (25 a second): 5 seconds, ending half a second before
LEAST = TAIL + GAP          # the replay's end; a replay shorter than this is offered again


def say(*a, **k):
    print(*a, flush=True, **k)


def queue_of(a, games):
    """The games without a passed video, held first, then failed, then never made, each with why it is in the
    queue."""
    verdicts = B.verdicts(a)
    held = json.load(open(os.path.join(B.staging_dir(a), 'held.json'))).get('held', []) if os.path.isfile(
        os.path.join(B.staging_dir(a), 'held.json')) else []
    held = {h['patch'] for h in held}
    same = os.path.join(B.staging_dir(a), 'same-video.json')        # patches of one game that share its video
    same = json.load(open(same)).get('same', {}) if os.path.isfile(same) else {}
    out = []
    for g in sorted(games, key=lambda g: g['folder'].lower()):
        if g['name'] in same:
            continue                                # another patch of the same game: it uses that game's video
        v = verdicts.get(B.video_name(g)) or {}
        if v.get('verdict') == 'pass':
            continue
        here = os.path.join(a.videos, B.video_name(g))
        if os.path.isfile(here) and v.get('stamp') != B.stamp_of(here):
            continue                                # a new video waiting for his review
        if os.path.isfile(os.path.join(B.staging_dir(a), B.video_name(g))):
            continue                                # one staged for the page
        rank = 0 if g['folder'] in held else 1 if v.get('verdict') == 'fail' else 2
        out.append((rank, g))
    return [g for _, g in sorted(out, key=lambda t: (t[0], t[1]['folder'].lower()))]


LOOK_LINES = ('Enhanced colours', 'Painted scenery')    # menu lines that are switched on for the video


def option_names(g):
    """The patch's menu lines to switch on for the look the video needs, in its own words."""
    names = B.options_of(g['enhanced']) if B.need_of(g) == 'enhanced' else []
    names = ['Enhanced colours' if n.lower() == 'enhanced' else n for n in names]
    try:                                            # a look line the patch's menu has but no named colour set
        with open(B.patch_file(g), 'rb') as f:      # (Chase H.Q., Dynamite Dan II): found by its name
            lines = nxc.menu_lines(f.read())
        look = [l[1] for l in lines if l[0] != 1 and l[1] in LOOK_LINES]
        if 'Enhanced colours' in look and len(names) == 1 and names[0] not in LOOK_LINES:
            names = []                              # one colour set under the Enhanced colours line: say the line
        names += [n for n in look if n not in names]
    except Exception:                               # a patch the tools cannot read: the menu is shown anyway
        pass
    return names


def options_line(g):
    """What to switch on in the patch's menu, in its own words."""
    names = option_names(g)
    return ', '.join(names) if names else 'nothing (the clash fix is on already)'


def game_folder(a, g):
    """The queue's folder for a game: the patch, and its game files beside it under the names it asks for."""
    folder = os.path.join(a.work, 'queue', 'games', g['name'])
    os.makedirs(folder, exist_ok=True)
    patch = os.path.join(folder, g['patch'])
    shutil.copyfile(B.patch_file(g), patch)
    with open(patch, 'rb') as f:
        data = f.read()
    have = [g['game']] + list(g['also'])
    for t in nxc.targets(data):
        for (name, _, size), path in zip(t['files'], have):
            if path and os.path.getsize(path) == size:
                link = os.path.join(folder, name)
                if not os.path.lexists(link):
                    os.symlink(path, link)
        break
    return patch


def overspec_records(a):
    """Whether this OverSpec records a Next replay from the command line (--record-next-replay FILE)."""
    r = subprocess.run([a.overspec, '--help'], capture_output=True, text=True)
    return '--record-next-replay' in (r.stdout + r.stderr)


def overspec_presets(a):
    """Whether the queue starts each game with its look already on: this OverSpec has --patch-options, the way
    was tested here (the marker file), and the owner did not ask for the menu."""
    if a.menu or not os.path.isfile(os.path.join(a.work, 'queue', 'presets-ok')):
        return False
    r = subprocess.run([a.overspec, '--help'], capture_output=True, text=True)
    return '--patch-options' in (r.stdout + r.stderr)


def capture(a, g, cap, n_left):
    """His play of one game as an exact Next replay: the one function to change when the way of recording changes.
    OverSpec opens the patch in a window with --record-next-replay; when he closes it, it writes the replay, plays
    it back to verify it, and exits 0, or 1 with the reason on stderr. With --patch-options the patch is built
    with the look the video needs and no menu is shown; if OverSpec refuses the names, the menu is shown instead.
    -> (the replay or None, why not, the options OverSpec says it built with or None)."""
    patch = game_folder(a, g)
    replay = os.path.join(cap, 'replay.next-reel')
    names = option_names(g)
    for preset in ([True, False] if a.presets else [False]):
        cmd = [a.overspec, '--record-next-replay', replay]
        if preset:
            cmd += ['--patch-options', ','.join(names)]
            say('[%d left] %s | starts with: %s | play, then close the window'
                % (n_left, g['title'], ', '.join(names) if names else 'the clash fix'))
        else:
            say('[%d left] %s | switch on: %s | play, then close the window' % (n_left, g['title'], options_line(g)))
        # his own OverSpec settings (keys, joystick, window); the flag leaves his resume points alone
        # --quit-with-game: leaving the game for OverSpec's library ends the take as closing the window does
        p = subprocess.Popen(cmd + [patch, '--quit-with-game'], stderr=subprocess.PIPE, text=True)
        last = said = ''
        built = refused = None
        for line in p.stderr:                   # after the window closes OverSpec checks the replay: say so
            line = line.strip()
            if line:
                last = line
            if line.startswith('OverSpec:'):
                said = line[len('OverSpec:'):].strip()
                if said.startswith('patch options:'):
                    built = said[len('patch options:'):].strip()
                elif said.startswith('--patch-options:'):
                    refused = said[len('--patch-options:'):].strip()
                elif 'checking the Next replay' in line:
                    say('  checking the recording, a moment...')
        p.wait()
        if preset and p.returncode == 1 and refused:
            say('  the look could not be set for you (%s): here is the menu' % refused)
            continue
        if p.returncode == 0 and os.path.isfile(replay):
            return replay, None, built
        return None, said or last or 'OverSpec ended with %d' % p.returncode, built
    return None, 'OverSpec did not start the game', None


def play(a, g, n_left):
    """One game: he plays it, and the replay is kept with the capture (and in the replays folder beside the
    videos, the source of everything made from it). -> (capture folder, replay or None)."""
    stamp = time.strftime('%Y%m%d-%H%M%S')
    cap = os.path.join(a.work, 'queue', 'captures', '%s-%s' % (g['name'], stamp))
    os.makedirs(cap, exist_ok=True)
    replay, why, built = capture(a, g, cap, n_left)
    if replay:                                  # the source of everything made from his play: kept for good
        keep = os.path.join(os.path.dirname(a.videos), 'replays', '%s-%s' % (B.video_name(g)[:-4], stamp))
        shutil.copytree(cap, keep, dirs_exist_ok=True)
        replay = os.path.join(keep, os.path.basename(replay))
    with open(os.path.join(cap, 'capture.json'), 'w') as f:
        json.dump({'game': g['name'], 'folder': g['folder'], 'patch': g['patch'], 'title': g['title'],
                   'options': options_line(g), 'built_with': built, 'replay': replay, 'why_not': why,
                   'closed': time.time()}, f, indent=1)
    return cap, replay, why


def played_frames(replay):
    """Pictures (25 a second) the replay holds, from the headless player."""
    import show_played
    return show_played.picture_count(replay) if replay else 0


def redo_path(a):
    return os.path.join(a.work, 'queue', 'redo.json')


def state_path(a):
    return os.path.join(a.work, 'queue', 'state.json')


def load_state(a):
    try:
        with open(state_path(a)) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {'played': {}}


def save_state(a, st):
    os.makedirs(os.path.dirname(state_path(a)), exist_ok=True)
    with open(state_path(a) + '.part', 'w') as f:
        json.dump(st, f, indent=1)
    os.replace(state_path(a) + '.part', state_path(a))


def main_args(ap, argv=None):
    """The queue's options on a parser, parsed."""
    ap.add_argument('--work', default=os.path.expanduser('~/Dev_Projects/nexclash/show-work'))
    ap.add_argument('--videos', default=os.path.expanduser('~/Dev_Projects/nexclash/test/Launcher clips preview/all'))
    ap.add_argument('--reference', default=os.path.expanduser('~/Dev_Projects/nexclash/reference-local'))
    ap.add_argument('--records', default=os.path.expanduser('~/Dev_Projects/nexclash/nexclash/docs/records'))
    ap.add_argument('--dumps', default=os.path.expanduser('~/Dev_Projects/nexclash/show-work/dumps'))
    ap.add_argument('--published', default=os.path.expanduser('~/Dev_Projects/nexclash/show-work/main-patches/patches'))
    ap.add_argument('--overspec', default=os.path.expanduser('~/Dev_Projects/overspec/desktop/overspec'))
    a = ap.parse_args(argv)
    a.work = os.path.abspath(a.work)
    B.PUBLISHED = a.published if os.path.isdir(a.published) else None
    return a


def games_of(a):
    """Every published patch, with its video's name."""
    games = B.discover(a.reference, a.records, a.work, a.dumps)
    seen = {}
    for g in sorted(games, key=lambda g: g['folder'].lower()):
        seen[g['title']] = seen.get(g['title'], 0) + 1
        g['video_title'] = g['title'] if seen[g['title']] == 1 else '%s (%d)' % (g['title'], seen[g['title']])
        g['key'] = B.key_of(g)
    return games


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--only', nargs='*', help='these games only (name or patch folder)')
    ap.add_argument('--list', action='store_true', help='what is left, in order')
    ap.add_argument('--cut', action='store_true', help='cut what has been played into staging, and stop')
    ap.add_argument('--menu', action='store_true', help='show each patch menu (to switch on cheats, say) instead of\n'
                    'starting the game with its look already on')
    a = main_args(ap, argv)
    games = games_of(a)
    st = load_state(a)
    redo = redo_path(a)                             # takes he wants again: {"redo": {name: why}}
    again = {}
    if os.path.isfile(redo):
        with open(redo) as f:
            again = json.load(f).get('redo', {})
    for n in again:
        st['played'].pop(n, None)
    todo = [g for g in queue_of(a, games) if g['name'] not in st['played'] and g['game'] and
            (not a.only or g['name'] in a.only or g['folder'] in a.only)]
    here = {g['name'] for g in todo}                # a take he wants again is offered whatever its video's state
    todo = [g for g in games if g['name'] in again and g['name'] not in here and g['game'] and
            (not a.only or g['name'] in a.only or g['folder'] in a.only)] + todo
    if a.list:
        for i, g in enumerate(todo):
            say('%3d. %s | switch on: %s' % (i + 1, g['title'], options_line(g)))
        return 0
    if a.cut:
        import show_played
        return show_played.cut_all(a, games, st)
    if not overspec_records(a):
        say('This OverSpec cannot record a Next replay from the command line yet (--record-next-replay): the queue '
            'waits for it.')
        return 2
    a.presets = overspec_presets(a)
    for i, g in enumerate(todo):
        while True:
            cap, replay, why = play(a, g, len(todo) - i)
            n = played_frames(replay)
            if replay and n >= LEAST:
                break
            say('  %s. Play it again? [Y/n] ' % (why or 'only %.1f seconds were recorded, at least %.1f are needed'
                                                 % (n / 25, LEAST / 25)), end='')
            if not sys.stdin.isatty():                # started for him, with no terminal to answer in
                say('(offered again the next time the queue runs)')
                break
            if input().strip().lower() not in ('', 'y', 'yes'):
                break
        if not replay or n < LEAST:
            continue                                # not kept: offered again the next time the queue runs
        st['played'][g['name']] = {'capture': cap, 'replay': replay, 'pictures': n,
                                   'when': time.strftime('%Y-%m-%d %H:%M')}
        save_state(a, st)
        if again.pop(g['name'], None) is not None:
            with open(redo + '.part', 'w') as f:
                json.dump({'redo': again}, f, indent=1)
            os.replace(redo + '.part', redo)
        CUTS.append(subprocess.Popen([sys.executable, os.path.join(HERE, 'show_played.py'), g['name']],
                                     stdout=open(os.path.join(cap, 'cut.log'), 'w'), stderr=subprocess.STDOUT))
    finish_cuts()
    say('the queue is done')
    return 0


CUTS = []                                           # the videos being made in the background


def finish_cuts():
    """Waits for the videos still being made: they run in this program's environment, which goes when it ends."""
    running = [c for c in CUTS if c.poll() is None]
    if running:
        say('finishing the last %d video%s, a moment...' % (len(running), '' if len(running) == 1 else 's'))
        for c in running:
            c.wait()


if __name__ == '__main__':
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        say('\nstopped: run it again to carry on from here')
        finish_cuts()
        sys.exit(1)
