"""tools/catalogue_add.py: every released recipe gives its catalogue row, and a recount of the committed catalogue
changes nothing (README.md's count and docs/NXCR-CATALOGUE.md's opening totals agree with the manifest and the table)."""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import catalogue_add as ca  # noqa: E402


class CatalogueAdd(unittest.TestCase):
    def test_every_recipe_gives_its_row(self):
        rows = {"|".join(c) for c in ca.table((ROOT / "docs" / "NXCR-CATALOGUE.md").read_text(encoding="utf-8"))[0]}
        for recipe in sorted((ROOT / "patches").glob("*/*.nxcr")):
            with self.subTest(recipe=recipe.parent.name):
                got = "|".join(c.strip() for c in ca.row(recipe, recipe.parent.name).strip().strip("|").split("|"))
                self.assertIn(got, rows)

    def test_recount_of_the_committed_catalogue_changes_nothing(self):
        if subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True).returncode:
            self.skipTest("not a git checkout")
        with tempfile.TemporaryDirectory() as d:
            saved = {p: Path(d) / p.name for p in (ca.README, ca.CATALOGUE)}
            for p, q in saved.items():
                shutil.copyfile(p, q)
            try:
                ca.recount("HEAD")
                for p, q in saved.items():
                    self.assertEqual(p.read_bytes(), q.read_bytes(), p.name)
            finally:
                for p, q in saved.items():
                    shutil.copyfile(q, p)


if __name__ == "__main__":
    unittest.main()
