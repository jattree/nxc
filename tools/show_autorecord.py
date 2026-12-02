#!/usr/bin/env python3
"""A machine-played recording in one piece, for a game whose record has no recording long enough: the toolkit's
recorder finds the start keys and the inputs that respond, then holds them at random from the start snapshot on, with
no jumps between saved states (so a build played from the same start can follow it).

  show_autorecord.py TOOLKIT_DIR START.z80 OUT.rzx [FRAMES]"""
import sys

tk, start, out = sys.argv[1:4]
frames = int(sys.argv[4]) if len(sys.argv) > 4 else 3000
sys.path.insert(0, tk)
from nexclash import recorder                      # noqa: E402
from nexclash.rzx import write_rzx                 # noqa: E402

r = recorder.Recorder(start, 1, 'auto', lambda *a: None)
r.m.cov = r.cov
r.run(20, frozenset(), r.first)
r.auto_start()
r.run(50, frozenset(), r.first)
r.learn_inputs()
r.menus = []                                       # a map or pause screen is not play
atoms, prev = r.atoms or ['SPACE'], None
while len(r.first) < frames:
    held, n = r.action(atoms, prev)
    prev = held
    r.run(n, held, r.first)
write_rzx(out, [(r.first_z80, r.first)])
print(r.report)
