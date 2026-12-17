"""The published New Zealand Story 1.7: its recipe against its patch and its picture pack, and with the player's own tapes
(NZS_ORIGINALS) the release check. 1.6 and before held the backdrops
in the patch itself; since 1.7 they are in the .nxb beside it."""
import hashlib
import os
from pathlib import Path
import unittest

from test_nxcr import Draft202012Validator, ROOT, nxc, read_json

PATCH = next((ROOT / "patches").glob("New Zealand*/*.nxc"))
RECIPE = PATCH.with_suffix(".nxcr")
PACK = PATCH.with_suffix(".nxb")
WORLDS = 5


def backdrops(recipe):
    """The assets whose bytes are an entry of the pack: {id: asset}."""
    return {k: a for group in ("assets", "pending_assets") for k, a in recipe.get(group, {}).items()
            if a["codec"] == "nxc.nzs-backdrop-zx0@1"}


class ReleasedBackdrops(unittest.TestCase):
    def setUp(self):
        self.recipe = read_json(RECIPE)
        self.patch = PATCH.read_bytes()

    def test_catalogue_matches_released_patch(self):
        r = self.recipe
        if Draft202012Validator is not None:
            Draft202012Validator(read_json(ROOT / "spec" / "NXCR-1.0.schema.json")).validate(r)
        sets = {s["stream"]: s for s in nxc.sets(self.patch)}
        for feat in r["features"].values():
            for key in feat["views"]:
                if feat["binding"] != "base":
                    self.assertIn(feat["binding"], r["views"][key]["sets"])
                    real = sets[feat["binding"]["stream"]]
                    self.assertEqual((real["kind"], real["name"].decode()), (3, feat["binding"]["name"]))
        self.assertEqual([s["name"] for s in sets.values()], [b"Smooth scrolling", b"Painted scenery"])
        self.assertEqual(len(r["views"]), 4)
        self.assertEqual(len(r["targets"]), len(nxc.targets(self.patch)))
        self.assertEqual(r["catalogue"]["patch_sha256"], hashlib.sha256(self.patch).hexdigest())
        self.assertEqual(r["catalogue"]["patch_version"], nxc.patch_version(self.patch))

    def test_the_pack_is_the_one_the_recipe_and_the_patch_name(self):
        pack = PACK.read_bytes()
        (record,) = self.recipe["packs"]
        self.assertEqual((record["size"], record["sha256"]), (len(pack), hashlib.sha256(pack).hexdigest()))
        line = nxc.pack_of(self.patch)
        self.assertEqual(line["name"], "Painted scenery")
        self.assertIsNone(nxc.nxb_check(pack, line))
        self.assertEqual(len(backdrops(self.recipe)), WORLDS)

    @unittest.skipUnless(os.environ.get("NZS_ORIGINALS"), "set NZS_ORIGINALS to the folder of the original tapes")
    def test_local_tapes_release_check(self):
        """Every asset out and back, the patch, the pack and the recipe rebuilt, with each release's tapes. Real edits of
        a pack's entries are tests/test_nxcr_packs.py's."""
        from nxcr_check_release import check_release

        folder = Path(os.environ["NZS_ORIGINALS"])
        for target in self.recipe["targets"].values():
            with self.subTest(files=[f["name"] for f in target["files"]]):
                self.assertFalse(check_release(PATCH, [folder / f["name"] for f in target["files"]])["pending"])


if __name__ == "__main__":
    unittest.main()
