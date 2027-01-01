"""The launcher's clips keep the rule (spec/SHOW-FORMAT.md, tools/show_batch.py): a patch with an Enhanced colours
option has a reel of our build with Enhanced on, any other patch a reel of our build, and the original game is never the
reel. A patch that falls short must be named, with its reason, in tools/show_exceptions.json."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "tools"))
import make_release  # noqa: E402
import nxc  # noqa: E402
import show_batch  # noqa: E402
import show_pack as S  # noqa: E402


def wants_enhanced(patch: bytes) -> bool:
    return bool(show_batch.enhanced_args(patch)) or any("one colour" in n.lower() for n in nxc.colour_sets(patch))


class Rule(unittest.TestCase):
    def test_every_published_patch_keeps_the_rule_or_is_named(self):
        exceptions = json.loads((ROOT / "tools" / "show_exceptions.json").read_text())["patches"]
        published = make_release.published(str(ROOT / "patches"))
        names = {f for f, _ in published} | {n for _, n in published}
        self.assertFalse(set(exceptions) - names, "exceptions name patches that are not published")
        for reason in exceptions.values():
            self.assertTrue(reason.strip(), "an exception needs its reason")
        short = []
        for folder, name in published:
            patch = (ROOT / "patches" / folder / name).read_bytes()
            want = S.BUILDS["enhanced"] if wants_enhanced(patch) else S.BUILDS["default"]
            clip = ROOT / "show" / folder / S.clip_name(name, "reel")
            build = S.read_clip(str(clip))["build"] if clip.is_file() else None
            self.assertNotEqual(build, S.BUILDS["original"], "%s: the original game is never the reel" % folder)
            if build != want and folder not in exceptions and name not in exceptions:
                short.append("%s: %s" % (folder, "no reel" if build is None else "a reel of build %d" % build))
        self.assertEqual(short, [], "patches short of the rule and not named in tools/show_exceptions.json")


class VideoNames(unittest.TestCase):
    def test_a_game_keeps_its_videos_name(self):
        """Another edition of a game, sorted before it, must not take its video's name and the verdict with it."""
        games = [{"name": "paradise_48k", "folder": "Paradise (1985)(48K)", "title": "Paradise"},
                 {"name": "paradise_128k", "folder": "Paradise (1986)(128K)", "title": "Paradise"},
                 {"name": "other", "folder": "Other (1984)", "title": "Other"}]
        with tempfile.TemporaryDirectory() as work:
            os.mkdir(os.path.join(work, "batch"))
            show_batch.name_videos(games, work)
            self.assertEqual([g["video_title"] for g in games], ["Paradise", "Paradise (2)", "Other"])
            with open(os.path.join(work, "batch", "paradise_128k.json"), "w") as f:
                json.dump({"mp4": "Paradise.mp4"}, f)
            show_batch.name_videos(games, work)
            self.assertEqual([g["video_title"] for g in games], ["Paradise (2)", "Paradise", "Other"])


if __name__ == "__main__":
    unittest.main()
