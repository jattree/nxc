"""Opening contributor catalogues and editing option-owned NZS sheets."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
try:
    from asset_editor import Project
    from PIL import Image
except ImportError:
    Project = None


@unittest.skipUnless(Project, "install the asset editor dependencies")
class CatalogueEditor(unittest.TestCase):
    def test_browse_every_release_without_originals(self):
        for recipe in sorted((ROOT / "patches").rglob("*.nxcr")):
            with self.subTest(recipe=recipe):
                project = Project(None, recipe.with_suffix(".nxc"), recipe)
                self.assertIsNone(project.game)
                self.assertTrue(project.views)
                for key in project.views:
                    self.assertIn("Matching originals", project.overview(key))

    def test_incorrect_original_fails_without_modifying_inputs(self):
        recipe = next((ROOT / "patches").glob("Abu Simbel*/*.nxcr"))
        with self.assertRaisesRegex(ValueError, "matching original release"):
            Project(recipe, recipe.with_suffix(".nxc"))

    @unittest.skipUnless(os.environ.get("NZS_ORIGINALS") and os.environ.get("NXC_ZX0_DIR"),
                         "set NZS_ORIGINALS and NXC_ZX0_DIR for the released tile round trip")
    def test_nzs_save_as_with_two_originals(self):
        recipe = next((ROOT / "patches").glob("New Zealand*/*.nxcr"))
        folder = Path(os.environ["NZS_ORIGINALS"])
        description = Project(None, recipe.with_suffix(".nxc"))
        for target in description.recipe["targets"].values():
            original = [folder / f["name"] for f in reversed(target["files"])]
            project = Project(original, recipe.with_suffix(".nxc"))
            with tempfile.TemporaryDirectory() as tmp:
                sheet = Path(tmp) / "world.png"
                project.export("world-1", sheet)
                with Image.open(sheet) as im:
                    im.putpixel((0, 0), im.getpixel((0, 0)) ^ 1)
                    im.save(sheet)
                edit = project.read_edit("world-1", sheet)
                output = Path(tmp) / "painted.nxc"
                project.save({"world-1": edit}, output)
                reopened = Project(original, output)
                self.assertEqual(reopened.asset_bytes(reopened.assets["world-1"]), edit)
                self.assertEqual(reopened.rebuild({}), output.read_bytes())
                self.assertEqual(output.with_suffix(".nxcr").read_bytes(), recipe.read_bytes())
