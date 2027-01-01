"""tools/show_capture.py drift_windows: which stretch of play a launcher clip is cut from. Needs numpy; skipped without."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
try:
    import numpy as np
    import show_capture as C
except ImportError:                                 # the capture tools' own needs, which the package does not have
    np = None


def screen(t: int, kind: str = "play"):
    """A picture: a title is stripes that stand still, play is scenery with blocks that move."""
    p = np.full((192, 256), 0x25, np.uint8)
    if kind == "title":
        p[16:80, ::2] = 0xFF
        return p
    p[96:, ::3] = 0x1C
    for i in range(8):
        x, y = (t * (i + 1) + 31 * i) % 240, 8 + 20 * i
        p[y:y + 12, x:x + 12:2] = 0xE0 + i
    return p


@unittest.skipIf(np is None, "numpy is not installed")
class Windows(unittest.TestCase):
    LENGTH = 250

    def run_of(self, *parts):
        out, t = {}, 0
        for kind, frames in parts:
            for _ in range(frames // C.SAMPLE):
                t += C.SAMPLE
                out[t] = screen(t, kind)
        return out

    def windows(self, pics, **more):
        return C.drift_windows(pics, self.LENGTH, before_play=100, **more)

    def test_play_is_found_after_the_title(self):
        wins = self.windows(self.run_of(("title", 100), ("play", 600)))
        self.assertTrue(wins)
        self.assertTrue(all(w > 100 for w in wins))

    def test_no_stretch_has_a_title_in_it(self):
        pics = self.run_of(("title", 100), ("play", 200), ("title", 20), ("play", 200))
        self.assertEqual(self.windows(pics), [])    # either side of the title is shorter than a clip
        pics = self.run_of(("title", 100), ("play", 200), ("title", 20), ("play", 400))
        self.assertTrue(all(w > 320 for w in self.windows(pics)) and self.windows(pics))

    def test_ruled_out_frames_are_in_no_stretch(self):
        pics = self.run_of(("title", 100), ("play", 800))
        self.assertTrue(self.windows(pics))
        for w in self.windows(pics, avoid=[[500, 560]]):
            self.assertTrue(w + self.LENGTH - C.SAMPLE < 500 or w > 560, w)
        self.assertEqual(self.windows(pics, avoid=[[300, 320], [500, 560], [700, 720]]), [])

    def test_play_passed_by_eye_may_be_slow_but_not_frozen(self):
        pics = [screen(k // 20) for k in range(self.LENGTH)]
        self.assertFalse(C.lively(pics)[0])
        self.assertTrue(C.lively(pics, calm=True)[0])
        self.assertFalse(C.lively([pics[0]] * self.LENGTH, calm=True)[0])

    def test_a_joystick_walk_presses_no_letters(self):
        self.assertTrue(C.JOY_WALK)
        self.assertTrue(all(kind == "joy" for kind, _ in C.JOY_WALK))


if __name__ == "__main__":
    unittest.main()
