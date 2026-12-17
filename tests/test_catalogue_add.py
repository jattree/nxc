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


class AddWithPack(unittest.TestCase):
    """add: a patch whose INF1 names a picture pack brings its .nxb (PATCH.nxb) along, and its manifest row gives the
    pack's MD5 in its fifth column; without the .nxb, or with one for another build, nothing is added. In a copy of the
    manifest and the catalogue, the recount left out."""

    def setUp(self):
        import hashlib
        import pack_fixtures as P
        self.P, self.md5 = P, lambda b: hashlib.md5(b).hexdigest()
        self.dir = tempfile.TemporaryDirectory()
        d = Path(self.dir.name)
        (d / "repo" / "patches").mkdir(parents=True)
        (d / "repo" / "docs").mkdir()
        shutil.copyfile(ca.MANIFEST, d / "repo" / "patches" / "manifest.tsv")
        shutil.copyfile(ca.CATALOGUE, d / "repo" / "docs" / "NXCR-CATALOGUE.md")
        self.saved = (ca.ROOT, ca.MANIFEST, ca.CATALOGUE, ca.recount)
        ca.ROOT, ca.MANIFEST, ca.CATALOGUE = d / "repo", d / "repo" / "patches" / "manifest.tsv", \
            d / "repo" / "docs" / "NXCR-CATALOGUE.md"
        ca.recount = lambda base=None: {}
        self.src = d / "src"
        self.src.mkdir()
        recipe = sorted((ROOT / "patches").glob("*/*.nxcr"))[0]
        shutil.copyfile(recipe, self.src / "Pack.nxcr")
        (self.src / "Pack.nxc").write_bytes(P.patch_with_pack())

    def tearDown(self):
        ca.ROOT, ca.MANIFEST, ca.CATALOGUE, ca.recount = self.saved
        self.dir.cleanup()

    def add(self):
        return ca.add(str(self.src / "Pack.nxc"), str(self.src / "Pack.nxcr"), "Pack Game (1986)(Z)", name="Pack Game")

    def test_the_pack_comes_with_its_patch(self):
        pack = self.P.pack_bytes()
        (self.src / "Pack.nxb").write_bytes(pack)
        self.add()
        folder = ca.ROOT / "patches" / "Pack Game (1986)(Z)"
        self.assertEqual(sorted(p.name for p in folder.iterdir()),
                         ["Pack Game.nfo", "Pack Game.nxb", "Pack Game.nxc", "Pack Game.nxcr"])
        self.assertEqual((folder / "Pack Game.nxb").read_bytes(), pack)
        row = ca.MANIFEST.read_text().splitlines()[-1].split("\t")
        self.assertEqual(row[0], "Pack Game (1986)(Z)/Pack Game.nxc")
        self.assertEqual(row[3:], [self.md5(self.P.patch_with_pack()), self.md5(pack)])
        self.assertIn(b"Pack Game.nxb", (folder / "Pack Game.nfo").read_bytes())

    def test_nothing_is_added_without_the_right_pack(self):
        before = ca.MANIFEST.read_bytes()
        for pack in (None, self.P.pack_bytes(fits="tape-game.scenery.9"), self.P.pack_bytes()[:-1]):
            with self.subTest(pack=None if pack is None else len(pack)):
                (self.src / "Pack.nxb").unlink(missing_ok=True)
                if pack is not None:
                    (self.src / "Pack.nxb").write_bytes(pack)
                with self.assertRaises(SystemExit):
                    self.add()
                self.assertFalse((ca.ROOT / "patches" / "Pack Game (1986)(Z)").exists())
                self.assertEqual(ca.MANIFEST.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
