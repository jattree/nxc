"""tools/nxcr_update.py: a recipe brought up to date after its patch accepts more files; and every published recipe is
its patch's, so that a patch changed without its recipe is seen here (the recipe tools refuse such a pair)."""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

from test_nxcr import Draft202012Validator, ROOT, VECTORS, nxc

if Draft202012Validator is not None:
    sys.path.insert(0, str(ROOT / "tools"))
    import nxcr_catalogue as catalogue
    import nxcr_check_release
    import nxcr_update as update
    from vectors import make_vectors

# Accepted by the patch, but not in its recipe, as nobody has given their SHA-256 yet.
NOT_LISTED = {
    "Renegade III - Re-Imagined (2015)(Rafal Miazga) (Renegade3_mod128).tap",
    "Renegade III - Re-Imagined (2015)(Rafal Miazga) (Renegade3_mod48).tap",
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


@unittest.skipIf(Draft202012Validator is None, "install jsonschema for the recipe tests")
class UpdateTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        self.games = self.dir / "games"
        self.games.mkdir()
        banks = make_vectors.banks()
        banks[5] = make_vectors.noise(b"the picture", 6612) + bytes(300) + banks[5][6912:]
        # The same memory as a .sna and as a plain .z80, with the picture at 27 and at 30, and as a packed .z80, whose
        # own bytes do not have it.
        self.sna = make_vectors.sna(banks)
        self.v1 = bytes(make_vectors.header(0x8000, 0)) + banks[5] + banks[2] + banks[0]
        self.packed = make_vectors.z80_v1(banks)
        out = {**banks, 10: make_vectors.noise(b"start-up", 400).ljust(16384, b"\0")}
        head = bytearray(512)
        head[0:8], head[9], head[10], head[14:16] = b"NextV1.2", len(out), 2, (0xC000).to_bytes(2, "little")
        for bank in out:
            head[18 + bank] = 1
        order = [b for b in (5, 2, 0, 1, 3, 4, 6, 7, *range(8, 112)) if b in out]
        self.nex = bytes(head) + make_vectors.noise(b"shown while patching", 6912) + b"".join(out[b] for b in order)

    def make(self, nex, name="game.sna"):
        (self.dir / "game.nex").write_bytes(nex)
        patch = nxc.make(str(self.games / name), str(self.dir / "game.nex"), dict(file=name, title="Made up"),
                         dict(title="Made up"))[0]
        (self.dir / "game.nex").unlink()
        return patch

    def pair(self):
        """The patch for the .sna, with its recipe: a figure and two loading pictures, the original's and the build's, all
        in the view "base"."""
        first = "game.sna"
        (self.games / first).write_bytes(self.sna)
        path = self.dir / "Made up.nxc"
        path.write_bytes(self.make(self.nex))
        recipe = catalogue.create(path, catalogue.index_originals([self.games], {first}))
        figure = {"label": "Figure", "kind": "sprites", "view": "base", "access": "preview", "file": "figure.png",
                  "codec": "nxcr.mono@1", "params": {"width": 8, "height": 8},
                  "spans": [{"bank": 5, "offset": 200, "length": 8}]}
        picture = {"label": "Loading screen", "kind": "loading-screens", "view": "base", "access": "preview",
                   "file": "loading-screen.png", "codec": "nxc.spectrum-loading-screen@1", "spans": [],
                   "params": {"source": "first-original", "offset": 27,
                              "sha256": {"target-0": sha(self.sna[27:27 + 6912])}}}
        built = {**picture, "label": "The build's picture", "kind": "title", "file": "built.png",
                 "params": {"source": "nex-ula", "sha256": {"target-0": sha(self.nex[512:512 + 6912])}}}
        recipe["assets"] = {"figure": figure, "loading-screen": picture, "built": built}
        recipe["views"]["base"]["coverage"].update({"sprites": "partial", "loading-screens": "partial",
                                                    "title": "partial"})
        self.write(path, recipe)
        return path

    def write(self, path, recipe):
        path.with_suffix(".nxcr").write_text(json.dumps(recipe, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    def accept(self, path, name, data):
        (self.games / name).write_bytes(data)
        path.write_bytes(nxc.add_target(path.read_bytes(), self.sna, data, nxc.kind_of_name(name), dict(file=name)))

    def index(self, path, *left_out):
        sizes = {s for t in nxc.targets(path.read_bytes()) for _, _, s in t["files"]}
        return {m: p for m, p in update.index_originals([self.games], sizes).items() if p.name not in left_out}

    def test_nothing_new_changes_nothing(self):
        path = self.pair()
        data, added, left_out = update.update(path, self.index(path))
        self.assertEqual((data, added, left_out), (path.with_suffix(".nxcr").read_bytes(), [], []))

    def test_files_with_the_picture_elsewhere_and_without_it(self):
        path = self.pair()
        before = json.loads(path.with_suffix(".nxcr").read_bytes())
        self.accept(path, "Made up (1986)(Somebody).z80", self.v1)
        self.accept(path, "packed.z80", self.packed)
        with self.assertRaisesRegex(ValueError, "The patch differs from the one the recipe describes"):
            nxcr_check_release.check_release(path, [self.games / "game.sna"])
        data, added, left_out = update.update(path, self.index(path))
        path.with_suffix(".nxcr").write_bytes(data)
        recipe = json.loads(data)
        self.assertEqual((added, left_out, recipe["revision"]), (["target-1", "target-2"], [], 2))
        self.assertEqual(recipe["targets"]["target-1"]["release"], "Somebody, 1986")
        self.assertEqual(recipe["targets"]["target-2"]["release"], before["targets"]["target-0"]["release"])
        self.assertEqual(recipe["catalogue"]["patch_sha256"], sha(path.read_bytes()))
        self.assertEqual(recipe["views"]["base"]["targets"], ["target-0", "target-1", "target-2"])
        self.assertEqual(recipe["assets"]["figure"], before["assets"]["figure"])
        self.assertEqual(set(recipe["assets"]["built"]["params"]["sha256"]), {"target-0", "target-1", "target-2"})
        # Every file with the figure and the build's picture; the original's for the two that have it, each where it is.
        shown = {}
        for name, assets in (("game.sna", 3), ("Made up (1986)(Somebody).z80", 3), ("packed.z80", 2)):
            result = nxcr_check_release.check_release(path, [self.games / name])
            self.assertEqual((result["exports"], result["pending"]), (assets, 0), name)
            for aid, a in recipe["assets"].items():
                if a["kind"] == "loading-screens":
                    for tid in recipe["views"][a["view"]]["targets"]:
                        shown.setdefault(tid, []).append(a["params"]["offset"])
        self.assertEqual({k: set(v) for k, v in shown.items()}, {"target-0": {27}, "target-1": {30}})
        # And again: nothing more to do.
        self.assertEqual(update.update(path, self.index(path)), (data, [], []))

    def test_a_file_with_the_picture_at_the_same_place(self):
        path = self.pair()
        other = bytes(27) + self.sna[27:]                       # other registers, the same memory
        self.accept(path, "other.sna", other)
        recipe = json.loads(update.update(path, self.index(path))[0])
        self.assertEqual(set(recipe["assets"]), {"figure", "loading-screen", "built"})
        self.assertEqual(recipe["assets"]["loading-screen"]["view"], "base")
        self.assertEqual(set(recipe["assets"]["loading-screen"]["params"]["sha256"]), {"target-0", "target-1"})

    def test_a_file_that_is_not_there_is_named_and_left_out(self):
        path = self.pair()
        self.accept(path, "packed.z80", self.packed)
        data, added, left_out = update.update(path, self.index(path, "packed.z80"))
        self.assertEqual((added, left_out), ([], ["packed.z80"]))
        self.assertEqual(json.loads(data)["catalogue"]["patch_sha256"], sha(path.read_bytes()))
        with self.assertRaisesRegex(ValueError, "None of the files"):
            update.update(path, {})

    def test_another_build_is_refused(self):
        path = self.pair()
        nex = bytearray(self.nex)
        nex[512 + 6912 + 9000] ^= 1
        path.write_bytes(self.make(bytes(nex)))
        with self.assertRaisesRegex(ValueError, "no longer rebuilds view base"):
            update.update(path, self.index(path))

    def test_other_options_are_refused(self):
        path = self.pair()
        recipe = json.loads(path.with_suffix(".nxcr").read_bytes())
        recipe["catalogue"]["trainers"] = [{"number": 1, "name": "Infinite lives"}]
        self.write(path, recipe)
        with self.assertRaisesRegex(ValueError, "trainers are not the recipe's"):
            update.update(path, self.index(path))

    def test_the_command_writes_the_recipe(self):
        path = self.pair()
        self.accept(path, "packed.z80", self.packed)
        before = path.with_suffix(".nxcr").read_bytes()
        argv = sys.argv
        self.addCleanup(setattr, sys, "argv", argv)
        for extra, changed in ((["--dry-run"], False), ([], True)):
            sys.argv = ["nxcr_update.py", str(self.dir), str(self.games), *extra]
            with contextlib.redirect_stdout(io.StringIO()) as said:
                self.assertEqual(update.main(), 0)
            self.assertIn("up to date, 1 files more", said.getvalue())
            self.assertEqual(path.with_suffix(".nxcr").read_bytes() != before, changed)
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), ["Made up.nxc", "Made up.nxcr", "games"])


class PublishedRecipes(unittest.TestCase):
    def test_every_recipe_is_its_patchs(self):
        """After add-dump, version, set, credit or help: python tools/nxcr_update.py PATCH ORIGINALS"""
        wrong = []
        for path in sorted((ROOT / "patches").glob("*/*.nxc")):
            patch, recipe = path.read_bytes(), json.loads(path.with_suffix(".nxcr").read_bytes())
            known = recipe["catalogue"]
            if (known["patch_sha256"], known["patch_version"]) != (sha(patch), nxc.patch_version(patch)):
                wrong.append(f"{path.name}: its recipe is for another version of the patch")
            listed = {tuple((f["name"], f["size"]) for f in t["files"]) for t in recipe["targets"].values()}
            accepted = {tuple((n, s) for n, _, s in t["files"]) for t in nxc.targets(patch)}
            wrong += [f"{path.name}: its recipe names {t[0][0]}, which it does not accept" for t in listed - accepted]
            wrong += [f"{path.name}: its recipe does not list {t[0][0]}" for t in accepted - listed
                      if t[0][0] not in NOT_LISTED]
        self.assertEqual(wrong, [])


if __name__ == "__main__":
    unittest.main()
