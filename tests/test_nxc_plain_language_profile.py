"""Check the reserved plain-language profile against a released base-1 translation."""
import hashlib
import os
from pathlib import Path
import unittest

from test_nxcr import ROOT, nxc


def changes(before, after):
    """Return changed locations and both byte values for every bank in the output."""
    if before.keys() != after.keys():
        raise ValueError("Bank sets differ")
    return {(bank, i): (old, new)
            for bank in before
            for i, (old, new) in enumerate(zip(before[bank], after[bank], strict=True))
            if old != new}


class ReleasedTranslation(unittest.TestCase):
    @unittest.skipUnless(os.environ.get("ABU_ORIGINAL"), "set ABU_ORIGINAL to the accepted Spanish snapshot")
    def test_english_with_each_colour_choice_and_plain_memory(self):
        game = Path(os.environ["ABU_ORIGINAL"]).read_bytes()
        self.assertEqual(hashlib.sha256(game).hexdigest(),
                         "465a33ca98585691577169c2e85c2aa0b1dc14799999423111632c19ac234c2f")
        patch = next((ROOT / "patches").glob("Abu Simbel*/*.nxc")).read_bytes()
        translated = {}
        for colours in (None, "Enhanced"):
            spanish = nxc.nex_banks(nxc.apply(patch, game=game, colours=colours))
            english = nxc.nex_banks(nxc.apply(patch, game=game, colours=colours, language="English"))
            translated[colours] = changes(spanish, english)
        delta = translated[None]
        self.assertEqual(translated["Enhanced"], delta)
        self.assertEqual(len(delta), 465)
        self.assertEqual({bank for bank, offset in delta}, {0, 2, 5})

        original = nxc.Z80Snapshot(game)
        header = nxc.start_header(game)
        pokes = []
        for (bank, offset), (old, new) in delta.items():
            self.assertEqual(original.banks[bank][offset], old)
            pokes.append((bank, offset, new))
        plain = nxc.start_snapshot(header, original.banks, pokes)
        self.assertEqual(plain[:len(header)], header)
        self.assertEqual(changes(original.banks, nxc.Z80Snapshot(plain).banks), delta)
