"""Release catalogue checks using the public input snapshots."""
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

from test_nxcr import Draft202012Validator, ROOT, VECTORS, guarded_hash, nxc

if Draft202012Validator is not None:
    sys.path.insert(0, str(ROOT / "tools"))
    import nxcr_catalogue as catalogue
    from vectors import make_vectors


@unittest.skipIf(Draft202012Validator is None, "install jsonschema for the catalogue tests")
class CatalogueTest(unittest.TestCase):
    def test_original_identity_and_option_guards(self):
        patch_path = VECTORS / "vector.nxc"
        patch = patch_path.read_bytes()
        wanted = {f[0] for t in nxc.targets(patch) for f in t["files"]}
        with tempfile.TemporaryDirectory() as td:
            # A same-name, same-size file from a different release is tried first.
            wrong = Path(td)
            (wrong / "game_v3.z80").write_bytes(bytes((VECTORS / "game_v3.z80").stat().st_size))
            (wrong / "game.sna").write_bytes(make_vectors.sna(make_vectors.banks()))
            index = catalogue.index_originals([wrong, VECTORS], wanted)
            recipe = catalogue.create(patch_path, index)
        Draft202012Validator(json.loads((ROOT / "spec/NXCR-1.0.schema.json").read_bytes())).validate(recipe)
        self.assertEqual(len(recipe["targets"]), 3)
        self.assertEqual(len(recipe["views"]), 5)
        self.assertEqual(recipe["assets"], {})
        self.assertIn("sprites", recipe["catalogue"]["unassessed_categories"])
        self.assertEqual(recipe["catalogue"]["trainers"][0]["number"], 1)
        game = (VECTORS / "game_v3.z80").read_bytes()
        view = recipe["views"]["set-0-1"]
        banks = nxc.nex_banks(nxc.apply(patch, game=game, colours="Painted", language="Vector"))
        self.assertEqual(view["banks_sha256"], guarded_hash(banks, []))
        self.assertEqual(set(view["targets"]), set(recipe["targets"]))

    def test_refuse_incomplete_targets_and_preserve_existing_companion(self):
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            shutil.copy(VECTORS / "game_v1.z80", folder)
            index = catalogue.index_originals([folder], {"game_v1.z80", "game_v3.z80"})
            with self.assertRaisesRegex(ValueError, "Missing verified original"):
                catalogue.create(VECTORS / "vector.nxc", index)
            companion = folder / "vector.nxcr"
            companion.write_bytes(b"existing artist work")
            with self.assertRaises(FileExistsError):
                catalogue.write_new(companion, {})
            self.assertEqual(companion.read_bytes(), b"existing artist work")
