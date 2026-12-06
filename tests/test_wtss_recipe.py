"""WTSS recipe conformance. Set WTSS_ORIGINAL to run the private-game round trips."""
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / "contributors" / "wtss"
RECIPE = RELEASE / "WTSS.nxcr"
sys.path.insert(0, str(ROOT / "tools"))
try:
    from asset_editor import Project
    import wtss_recipe
except ImportError:
    Project = None


@unittest.skipUnless(Project, "WTSS editor dependencies are required")
class WTSSRecipe(unittest.TestCase):
    def test_recipe_and_coverage_without_original(self):
        recipe = wtss_recipe.load_json(RECIPE.read_bytes())
        schema = json.loads(wtss_recipe.SCHEMA.read_text())
        wtss_recipe.Draft202012Validator(schema).validate(recipe)
        self.assertEqual(recipe["engine"]["family"]["status"], "unknown")
        self.assertEqual(len(recipe["assets"]), 105)
        fields = set()
        for name, asset in recipe["assets"].items():
            decoded = wtss_recipe.native_asset(name, asset, recipe["assets"])
            if decoded["type"] == "field":
                fields.add(decoded["region"])
        self.assertEqual(fields, {*range(1, 12), 13})
        digest = hashlib.sha256((RELEASE / "WTSS.nxc").read_bytes()).hexdigest()
        self.assertTrue(all(c["patch_sha256"] == digest for c in recipe["checks"]))

    @unittest.skipUnless(os.environ.get("WTSS_ORIGINAL"), "set WTSS_ORIGINAL to the matching snapshot")
    def test_all_edits_noop_and_reopen(self):
        original = Path(os.environ["WTSS_ORIGINAL"])
        project = Project(original, RELEASE / "WTSS.nxc")
        self.assertFalse(project.unavailable)
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            exports = folder / "export"
            project.export_all(exports)
            edits = {}
            for name, item in project.assets.items():
                file = exports / item["view"] / item["group"] / item["file"]
                edits[name] = project.read_edit(name, file)
            self.assertEqual(project.rebuild(edits), project.patch)
            output = folder / "renamed.nxc"
            text = folder / "message.txt"
            text.write_text("READY. Y OR N\n")
            project.save({"confirm": project.read_edit("confirm", text)}, output)
            self.assertEqual(output.with_suffix(".nxcr").read_bytes(), RECIPE.read_bytes())
            reopened = Project(original, output)
            self.assertEqual(reopened.text(reopened.assets["confirm"]), "READY. Y OR N")
            self.assertEqual(reopened.rebuild({}), output.read_bytes())
            output.with_suffix(".nxcr").write_text('{"other":true}')
            before = output.read_bytes()
            with self.assertRaisesRegex(ValueError, "different contributor recipe"):
                project.save({}, output)
            self.assertEqual(before, output.read_bytes())


if __name__ == "__main__":
    unittest.main()
