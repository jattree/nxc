"""Conformance cases for the read-only catalogue codecs."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from nxcr_preview import ay_packets, layout_hash, preview_image, spectrum_screen


class CataloguePreviews(unittest.TestCase):
    def test_spectrum_screen_uses_interleaved_scanlines_and_normal_flash(self):
        screen = bytearray(6912)
        screen[256] = 0x80
        screen[6144] = 0x80 | 0x40 | 4 << 3 | 2
        im = spectrum_screen(screen).convert("RGB")
        self.assertEqual(im.getpixel((0, 1)), (255, 0, 0))
        self.assertEqual(im.getpixel((1, 1)), (0, 255, 0))
        self.assertEqual(im.getpixel((0, 0)), (0, 255, 0))

    def test_packed_block_order_and_palette_indices(self):
        asset = {
            "codec": "nxc.indexed-blocks@1",
            "spans": [{"bank": 7, "offset": 1, "length": 2}],
            "params": {
                "width": 2,
                "height": 2,
                "packed_nibbles": True,
                "palettes": [],
                "runs": [{"w": 1, "h": 2, "rows": 1, "cols": 2}],
                "transparent": 3,
            },
        }
        im = preview_image(asset, {7: bytes.fromhex("00 23 45")}, None, None, None)
        self.assertEqual(im.tobytes(), bytes([2, 4, 3, 5]))
        self.assertEqual(im.info["transparency"], 3)

    def test_ay_packets_carry_volume_and_clear_envelope_write(self):
        rows = list(ay_packets(bytes([8, 11, 13, 4, 255, 255])))
        self.assertEqual([(r[8], r[13]) for r in rows], [(11, 4), (11, 255)])

    def test_absent_mask_bank_rejected(self):
        with self.assertRaises(ValueError):
            layout_hash({0: bytes(16384)}, [{"bank": 1, "offset": 0, "length": 1}])
