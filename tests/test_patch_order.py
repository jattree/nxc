"""The writer's block order (spec, "File layout"; tools/nxc.py writer_order): every block but BNK1 first, then the BNK1
blocks, so that a loader's walk for one of its menu's blocks never steps over the banks. Every published patch is in that
order, and so is whatever a writer path makes, even from a file that is not."""
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "tools"))
sys.path.insert(0, str(HERE))
import nxc  # noqa: E402

PATCHES = HERE.parent / "patches"
V = HERE / "vectors"


def out_of_order(f):
    """The first block after a BNK1 that is not one, or None."""
    seen = False
    for tag, _ in nxc.blocks(f)[1]:
        if tag == b"BNK1":
            seen = True
        elif seen:
            return tag
    return None


class Published(unittest.TestCase):
    def test_every_published_patch(self) -> None:
        rels = [line.split("\t")[0] for line in (PATCHES / "manifest.tsv").read_text().split("\n")[1:] if line.strip()]
        self.assertGreater(len(rels), 100)
        for rel in rels:
            with self.subTest(rel=rel):
                self.assertIsNone(out_of_order((PATCHES / rel).read_bytes()), "a menu block behind a bank block")


class Names(unittest.TestCase):
    def test_a_patch_has_its_folders_name(self) -> None:
        """A folder's one patch, its .nfo, .nxcr and .nxb have the folder's name; the manifest lists what is there."""
        rels = {line.split("\t")[0] for line in (PATCHES / "manifest.tsv").read_text().split("\n")[1:] if line.strip()}
        there = {p.relative_to(PATCHES).as_posix() for p in PATCHES.glob("*/*.nxc")}
        self.assertEqual(rels, there)
        for folder in sorted({rel.split("/")[0] for rel in there}):
            files = [p for p in (PATCHES / folder).iterdir() if p.suffix in (".nxc", ".nfo", ".nxcr", ".nxb")]
            stems = {p.stem for p in files if p.suffix == ".nxc"}
            with self.subTest(folder=folder):
                self.assertEqual({p.stem for p in files} - stems, set(), "a file of no patch")
                if len(stems) == 1:
                    self.assertEqual(stems, {folder})


class Writers(unittest.TestCase):
    def setUp(self) -> None:
        self.patch = (V / "vector.nxc").read_bytes()                # an older writer's: blocks after the banks
        self.game = (V / "game_v3.z80").read_bytes()

    def test_the_rule_catches_it(self) -> None:
        self.assertIsNotNone(out_of_order(self.patch))

    def test_seal(self) -> None:
        st, bl = nxc.check_key(self.patch, self.game)[:2]
        bad = [x for x in bl if x[0] == b"BNK1"] + [x for x in bl if x[0] != b"BNK1"]
        f = nxc.seal(self.patch[:nxc.CHECK_AT], bad, st)
        self.assertIsNone(out_of_order(f))
        self.assertEqual(nxc.apply(f, game=self.game), nxc.apply(self.patch, game=self.game))

    def test_writer_paths(self) -> None:
        for name, f in (("pak", nxc.with_pak(self.patch, self.game)),
                        ("set_field", nxc.set_field(self.patch, self.game, "notes", "A note")),
                        ("game_language_name", nxc.set_field(self.patch, self.game, "game_language_name", "Spanish"))):
            with self.subTest(name=name):
                self.assertIsNone(out_of_order(f))
                self.assertEqual(nxc.apply(f, game=self.game), nxc.apply(self.patch, game=self.game))


if __name__ == "__main__":
    unittest.main()
