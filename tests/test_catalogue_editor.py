"""Opening contributor catalogues, and a released patch's sheets through the Workbench's codec."""
import json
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
    from PIL.PngImagePlugin import PngInfo
    import workbench_codec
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
                         "set NZS_ORIGINALS and NXC_ZX0_DIR for a released patch through the Workbench's codec")
    def test_nzs_in_the_workbench_with_each_original(self):
        """Inspect, export, preview, build and reopen, as the Workbench asks for them: a sheet the patch holds and one in
        its picture pack."""
        recipe = next((ROOT / "patches").glob("New Zealand*/*.nxcr"))
        folder = Path(os.environ["NZS_ORIGINALS"])
        targets = json.loads(recipe.read_bytes())["targets"]
        for target in targets.values():
            originals = [str(folder / f["name"]) for f in reversed(target["files"])]
            with self.subTest(originals=originals), tempfile.TemporaryDirectory() as tmp:
                tmp = Path(tmp)

                def ask(op, where=recipe, **more):
                    return workbench_codec.run(dict(op=op, recipe=str(where), originals=originals, **more))
                listed = {a["id"]: a for a in ask("inspect")["assets"]}
                edits = {}
                for asset in ("figures", "world-1"):
                    self.assertEqual((listed[asset]["access"], listed[asset]["supported"]), ("editable", True))
                    edits[asset] = str(tmp / (asset + ".png"))
                    ask("export", asset=asset, file=edits[asset])
                    self.assertEqual(ask("preview-import", asset=asset, file=edits[asset])["changed_bytes"], 0)
                    with Image.open(edits[asset]) as im:
                        im.load()
                    im.putpixel((0, 0), im.getpixel((0, 0)) ^ 1)
                    keep = PngInfo()                            # as a paint program must: palette and layout
                    for key, text in im.text.items():
                        keep.add_text(key, text)
                    im.save(edits[asset], pnginfo=keep)
                    self.assertGreater(ask("preview-import", asset=asset, file=edits[asset])["changed_bytes"], 0)
                made = ask("build", edits=edits, output=str(tmp / "painted.nxc"))
                self.assertEqual(set(made), {"patch", "recipe", "pack"})
                for asset, painted in edits.items():
                    again = tmp / (asset + "-again.png")
                    ask("export", Path(made["recipe"]), asset=asset, file=str(again))
                    with Image.open(painted) as a, Image.open(again) as b:
                        self.assertEqual((a.size, a.tobytes()), (b.size, b.tobytes()))
