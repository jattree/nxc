import unittest

from nxcr_preview import slot_text


class TranslationPreview(unittest.TestCase):
    def test_game_alphabet_and_ends(self):
        alphabet = dict(first=0, glyphs="АБ ")
        self.assertEqual(slot_text("nxcr.text@1", dict(alphabet, pad=" "), bytes([0, 1, 2])), "АБ")
        self.assertEqual(slot_text("nxcr.text-slot@1", dict(alphabet, end="terminator", terminator=255),
                                   bytes([1, 255, 190])), "Б")
        self.assertEqual(slot_text("nxcr.text-slot@1", dict(alphabet, end="length-u8"), bytes([1, 0, 190])), "А")
        with self.assertRaises(ValueError):
            slot_text("nxcr.text-slot@1", dict(alphabet, end="length-u8"), bytes([5, 0]))
