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


LIVES = "NInfinite lives\r\nZ 8 33000 201 0\r\nY\r\n"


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
        data, added, left_out, _ = update.update(path, self.index(path))
        self.assertEqual((data, added, left_out), (path.with_suffix(".nxcr").read_bytes(), [], []))

    def test_files_with_the_picture_elsewhere_and_without_it(self):
        path = self.pair()
        before = json.loads(path.with_suffix(".nxcr").read_bytes())
        self.accept(path, "Made up (1986)(Somebody).z80", self.v1)
        self.accept(path, "packed.z80", self.packed)
        with self.assertRaisesRegex(ValueError, "The patch differs from the one the recipe describes"):
            nxcr_check_release.check_release(path, [self.games / "game.sna"])
        data, added, left_out, _ = update.update(path, self.index(path))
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
        self.assertEqual(update.update(path, self.index(path)), (data, [], [], []))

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
        data, added, left_out, _ = update.update(path, self.index(path, "packed.z80"))
        self.assertEqual((added, left_out), ([], ["packed.z80"]))
        self.assertEqual(json.loads(data)["catalogue"]["patch_sha256"], sha(path.read_bytes()))
        with self.assertRaisesRegex(ValueError, "None of the files"):
            update.update(path, {})
        with self.assertRaisesRegex(ValueError, "None of the files"):       # nor with the new one alone
            update.update(path, self.index(path, "game.sna"))

    def test_the_patchs_notes(self):
        """A recipe that has a copy of the patch's notes gets the ones of the patch as it is now; one without gets none."""
        path = self.pair()
        recipe = json.loads(path.with_suffix(".nxcr").read_bytes())
        self.assertNotIn("patch_info", json.loads(update.update(path, self.index(path))[0])["catalogue"])
        recipe["catalogue"]["patch_info"] = {"title": "An older title", "gone": "x"}
        self.write(path, recipe)
        now = json.loads(update.update(path, self.index(path))[0])
        self.assertEqual(now["catalogue"]["patch_info"], update.notes(dict(nxc.blocks(path.read_bytes())[1])[b"INF1"]))
        self.assertEqual((now["catalogue"]["patch_info"]["title"], now["revision"]), ("Made up", 2))
        self.assertEqual(list(now["catalogue"]), list(recipe["catalogue"]))
        self.assertEqual(update.notes(b"publisher=First\nno sign\nurl=a=b\npublisher=Second\n"), {"publisher": "First", "url": "a=b"})
        recipe["catalogue"]["patch_proof"] = {"pace": "ORIGINAL"}
        self.write(path, recipe)
        with self.assertRaisesRegex(ValueError, "no proof any more"):
            update.update(path, self.index(path))

    def test_a_file_replaced_by_another_of_its_name_and_length(self):
        path = self.pair()
        (self.games / "game.sna").write_bytes(bytes(27) + self.sna[27:])
        path.write_bytes(self.make(self.nex))
        with self.assertRaisesRegex(ValueError, "no longer accepts the recipe's game.sna"):
            update.update(path, self.index(path))

    def test_every_file_the_recipe_lists_is_checked(self):
        """Not only the first: a view of the second's alone that the patch does not give."""
        path = self.pair()
        self.accept(path, "packed.z80", self.packed)
        recipe = json.loads(update.update(path, self.index(path))[0])
        recipe["views"]["second"] = {**recipe["views"]["base"], "targets": ["target-1"], "banks_sha256": "0" * 64}
        self.write(path, recipe)
        with self.assertRaisesRegex(ValueError, "no longer rebuilds view second"):
            update.update(path, self.index(path))
        self.assertEqual(update.update(path, self.index(path, "packed.z80"))[1:], ([], [], ["packed.z80"]))   # (it is not there)

    def test_a_file_the_patch_names_anew(self):
        path = self.pair()
        (self.games / "Made up (1986)(Somebody).sna").write_bytes(self.sna)
        path.write_bytes(self.make(self.nex, "Made up (1986)(Somebody).sna"))
        targets = json.loads(update.update(path, self.index(path))[0])["targets"]
        self.assertEqual([[f["name"] for f in t["files"]] for t in targets.values()], [["Made up (1986)(Somebody).sna"]])

    def test_what_the_tools_cannot_rebuild_proves_nothing(self):
        """A view that requires more than they have, the original with sets, or the original alone; and a recipe that
        requires more is not touched."""
        path = self.pair()
        recipe = json.loads(path.with_suffix(".nxcr").read_bytes())
        recipe["views"]["with-sets"] = {**recipe["views"]["plain"], "banks_sha256": "0" * 64,
                                        "sets": [{"stream": 0, "kind": "language", "name": "English"}]}
        self.write(path, recipe)
        self.assertEqual(update.update(path, self.index(path))[1:], ([], [], []))
        recipe["views"]["base"]["requires"] = ["nxcr.future@1"]
        self.write(path, recipe)
        with self.assertRaisesRegex(ValueError, "None of the files"):
            update.update(path, self.index(path))
        recipe["requires"] = ["nxcr.future@1"]
        self.write(path, recipe)
        with self.assertRaisesRegex(ValueError, "requires more"):
            update.Update(path.read_bytes(), path.with_suffix(".nxcr").read_bytes(), self.index(path)).run()

    def test_another_loading_screen_of_the_builds_is_refused(self):
        """The same memory, another picture while patching: with no file more, too."""
        path = self.pair()
        nex = bytearray(self.nex)
        nex[512 + 100] ^= 1
        path.write_bytes(self.make(bytes(nex)))
        with self.assertRaisesRegex(ValueError, "built is another picture"):
            update.update(path, self.index(path))

    def test_a_view_that_masks_a_bank_the_file_has_not(self):
        """A 128K view's guard and a 48K file: not that view's, and no reason to refuse the file."""
        path = self.pair()
        self.accept(path, "packed.z80", self.packed)
        recipe = json.loads(path.with_suffix(".nxcr").read_bytes())
        plain = {**recipe["views"]["plain"], "mask": [{"bank": 7, "offset": 0, "length": 8}]}
        recipe["views"]["plain-128"] = {**plain, "targets": [], "requires": []}
        job = update.Update(path.read_bytes(), json.dumps(recipe).encode(), self.index(path))
        _, _, banks = job.rebuilder(job.files(job.targets[1]))
        self.assertFalse(job.fits(recipe["views"]["plain-128"], banks))
        self.assertTrue(job.fits(recipe["views"]["base"], banks))

    def test_a_check_of_the_view_or_of_the_screen_holds_it_there(self):
        """A loading screen is not taken from a view that a check in the recipe names, with it or with no asset."""
        for assets in (["loading-screen"], None, ["figure"]):
            with self.subTest(assets):
                path = self.pair()
                recipe = json.loads(path.with_suffix(".nxcr").read_bytes())
                recipe["checks"] = [{"view": "base", "target": "target-0", "kind": "export", "result": "pass",
                                     **({"assets": assets} if assets else {})}]
                self.write(path, recipe)
                self.accept(path, "plain.z80", self.v1)
                job = update.Update(path.read_bytes(), path.with_suffix(".nxcr").read_bytes(), self.index(path))
                if assets == ["figure"]:
                    job.set_apart("loading-screen")
                    self.assertEqual(job.doc["assets"]["loading-screen"]["view"], "base-loading-screen")
                else:
                    with self.assertRaisesRegex(ValueError, "A check in the recipe names loading-screen"):
                        job.run()

    def test_two_screens_of_the_originals_in_a_view(self):
        """A file that has them both where they are joins; one that has not is the author's to place."""
        path = self.pair()
        recipe = json.loads(path.with_suffix(".nxcr").read_bytes())
        first = recipe["assets"]["loading-screen"]
        recipe["assets"]["other-screen"] = {**first, "label": "Another", "file": "other.png", "params": {
            **first["params"], "offset": 9000, "sha256": {"target-0": sha(self.sna[9000:9000 + 6912])}}}
        self.write(path, recipe)
        self.accept(path, "other.sna", bytes(27) + self.sna[27:])
        both = json.loads(update.update(path, self.index(path))[0])
        self.assertEqual([set(both["assets"][a]["params"]["sha256"]) for a in ("loading-screen", "other-screen")],
                         [{"target-0", "target-1"}] * 2)
        self.accept(path, "packed.z80", self.packed)
        with self.assertRaisesRegex(ValueError, "has two of the original's loading screens"):
            update.update(path, self.index(path))
        # And in views of their own, for a file that has them both.
        path = self.pair()
        recipe["views"]["base-other"] = {**recipe["views"]["base"], "targets": ["target-0"]}
        recipe["assets"]["other-screen"]["view"] = "base-other"
        self.write(path, recipe)
        self.accept(path, "other.sna", bytes(27) + self.sna[27:])
        with self.assertRaisesRegex(ValueError, "has two of the original's loading screens"):
            update.update(path, self.index(path))

    def test_views_of_one_layout_written_differently(self):
        """The same guard with its members in another order, and no requires or an empty one: one layout, so one screen
        for a file; and a view for a screen covers its kind though the view it is made from does not."""
        path = self.pair()
        recipe = json.loads(path.with_suffix(".nxcr").read_bytes())
        base = recipe["views"]["base"]
        base.pop("requires", None)
        apart = {**json.loads(json.dumps(base)), "requires": [],
                 "mask": [dict(reversed(s.items())) for s in base["mask"]]}
        del base["coverage"]["loading-screens"]
        recipe["views"]["apart"] = apart
        recipe["assets"]["loading-screen"]["view"] = "apart"
        self.write(path, recipe)
        self.accept(path, "plain.z80", self.v1)
        now = json.loads(update.update(path, self.index(path))[0])
        held = [a for a in now["assets"].values() if "target-1" in a["params"].get("sha256", {}) and a["kind"] == "loading-screens"]
        self.assertEqual([a["params"]["offset"] for a in held], [30])
        self.assertEqual(now["views"][held[0]["view"]]["coverage"]["loading-screens"], "partial")
        self.assertEqual([v for v, x in now["views"].items() if "target-1" in x["targets"] and x["base"] == "enhanced"],
                         ["base", held[0]["view"]])

    def test_a_screen_that_is_pending_and_a_name_that_is_taken(self):
        """The screen for a file that has it elsewhere stays pending as the first is, under a name no other has."""
        path = self.pair()
        recipe = json.loads(path.with_suffix(".nxcr").read_bytes())
        recipe["pending_assets"] = {"loading-screen": recipe["assets"].pop("loading-screen")}
        recipe["assets"]["loading-screen-target-1"] = {**recipe["assets"]["figure"], "file": "taken.png"}
        del recipe["features"]                                  # (they are optional)
        self.write(path, recipe)
        self.accept(path, "plain.z80", self.v1)
        job = update.Update(path.read_bytes(), path.with_suffix(".nxcr").read_bytes(), self.index(path))
        with contextlib.suppress(ValueError):                   # (pending_assets need more than this to pass the schema)
            job.run()
        self.assertEqual(set(job.doc["assets"]), {"figure", "built", "loading-screen-target-1"})
        self.assertEqual(set(job.doc["pending_assets"]), {"loading-screen", "loading-screen-target-1-2"})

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
        # A recipe that says nothing of them, and a patch that has some.
        del recipe["catalogue"]["trainers"]
        job = update.Update(path.read_bytes(), json.dumps(recipe).encode(), {})
        job.same_options()
        self.addCleanup(setattr, nxc, "trainers", nxc.trainers)
        nxc.trainers = lambda patch: [(0, "Infinite lives")]
        with self.assertRaisesRegex(ValueError, "trainers are not the recipe's"):
            job.same_options()

    def test_new_cheats_with_the_patch_as_it_was(self):
        path = self.pair()
        was, before = path.read_bytes(), json.loads(path.with_suffix(".nxcr").read_bytes())
        path.write_bytes(nxc.import_pok(was, str(self.games / "game.sna"), "NInfinite lives\r\nZ 8 33000 201 0\r\nY\r\n"))
        with self.assertRaisesRegex(ValueError, "needs its author"):
            update.update(path, self.index(path))
        data = update.update(path, self.index(path), was)[0]
        recipe = json.loads(data)
        self.assertEqual(recipe["catalogue"]["trainers"], [{"number": 1, "name": "Infinite lives"}])
        self.assertEqual({v["coverage"]["trainers"] for v in recipe["views"].values()}, {"unmapped"})
        self.assertEqual([v["banks_sha256"] for v in recipe["views"].values()], [v["banks_sha256"] for v in before["views"].values()])
        self.assertEqual((recipe["revision"], recipe["features"], recipe["assets"]), (before["revision"] + 1, before["features"], before["assets"]))
        path.with_suffix(".nxcr").write_bytes(data)
        self.assertEqual(update.update(path, self.index(path))[0], data)
        nxcr_check_release.check_release(path, [self.games / "game.sna"])

    def test_another_build_is_refused_with_the_patch_as_it_was_too(self):
        path = self.pair()
        was = path.read_bytes()
        path.write_bytes(self.make(self.nex[:-9] + b"\1" + self.nex[-8:]))
        with self.assertRaisesRegex(ValueError, "changed beyond the menu in play"):
            update.update(path, self.index(path), was)
        with self.assertRaisesRegex(ValueError, "does not rebuild view"):
            update.update(path, self.index(path), path.read_bytes())

    def test_what_else_a_build_with_the_menu_must_not_change(self):
        path = self.pair()
        was = path.read_bytes()
        for at, what in ((12, "The header"), (0x0E, "The header"), (512 + 100, "The loading screen")):
            nex = bytearray(self.nex)
            nex[at] ^= 1
            path.write_bytes(self.make(bytes(nex)))
            with self.assertRaisesRegex(ValueError, what + " of view base changed"):
                update.update(path, self.index(path), was)
        self.assertIsNone(update.beyond_menu(self.nex, self.nex))

    def test_every_original_is_checked_with_the_patch_as_it_was(self):
        """The second file of a view gets a byte of its own, in a bank the view does not mask."""
        path = self.pair()
        self.accept(path, "packed.z80", self.packed)
        path.with_suffix(".nxcr").write_bytes(update.update(path, self.index(path))[0])
        recipe = json.loads(path.with_suffix(".nxcr").read_bytes())
        self.assertEqual(recipe["views"]["base"]["targets"], ["target-0", "target-1"])
        was, seen, beyond = path.read_bytes(), [], update.beyond_menu
        path.write_bytes(nxc.import_pok(was, str(self.games / "game.sna"), "NInfinite lives\r\nZ 8 33000 201 0\r\nY\r\n"))
        self.addCleanup(setattr, update, "beyond_menu", beyond)
        update.beyond_menu = lambda a, b: seen.append(1) or beyond(a, b)
        update.update(path, self.index(path), was)
        views = [v for v in recipe["views"].values() if v["base"] != "plain"]
        self.assertGreater(len(views), 0)
        self.assertEqual(len(seen), sum(len(v["targets"]) for v in views))
        # The last one of them is another build.
        last = len(seen)
        seen.clear()
        update.beyond_menu = lambda a, b: seen.append(1) or ("Bank 5" if len(seen) == last else None)
        with self.assertRaisesRegex(ValueError, "Bank 5 of view"):
            update.update(path, self.index(path), was)

    def test_a_view_the_tool_cannot_rebuild_is_not_carried_over(self):
        path = self.pair()
        recipe = json.loads(path.with_suffix(".nxcr").read_bytes())
        recipe["views"]["other"] = {**recipe["views"]["base"], "requires": ["something-new"]}
        with self.assertRaisesRegex(ValueError, "View other requires more"):
            update.Update(path.read_bytes(), json.dumps(recipe).encode(), self.index(path)).carry_over(path.read_bytes())

    def test_a_file_replaced_with_the_cheats(self):
        path = self.pair()
        was = path.read_bytes()
        other = self.sna[:-1] + bytes((self.sna[-1] ^ 1,))
        (self.games / "game.sna").write_bytes(other)
        path.write_bytes(self.make(self.nex))
        with self.assertRaisesRegex(ValueError, "files changed with its cheats"):
            update.update(path, self.index(path), was)

    def test_the_coverage_of_the_cheats(self):
        path = self.pair()
        lives, more = "NInfinite lives\r\nZ 8 33000 201 0\r\n", "NInfinite time\r\nZ 8 33010 201 0\r\n"
        none, game = path.read_bytes(), str(self.games / "game.sna")
        one, two, other = (nxc.import_pok(none, game, text + "Y\r\n") for text in (lives, lives + more, more))
        for was, now, before, after in ((none, one, "not-applicable", "unmapped"), (one, none, "unmapped", "not-applicable"),
                                        (one, two, "complete", "partial"), (one, two, "unmapped", "unmapped"),
                                        (one, one, "complete", "complete"), (one, other, "unmapped", "unmapped"),
                                        (one, other, "complete", None), (two, one, "partial", None)):
            recipe = json.loads(path.with_suffix(".nxcr").read_bytes())
            recipe["catalogue"]["trainers"] = [{"number": i, "name": t[1]} for i, t in enumerate(nxc.trainers(was), 1)]
            recipe["views"]["base"]["coverage"]["trainers"] = before
            job = update.Update(now, json.dumps(recipe).encode(), self.index(path))
            with self.subTest(before=before, after=after):
                if after is None:
                    with self.assertRaisesRegex(ValueError, "describes is changed or gone"):
                        job.carry_over(was)
                else:
                    job.carry_over(was)
                    self.assertEqual(job.doc["views"]["base"]["coverage"]["trainers"], after)

    def test_the_same_command_again(self):
        """A folder's second run, after one of its patches was refused: those done are up to date."""
        path = self.pair()
        was = path.read_bytes()
        path.write_bytes(nxc.import_pok(was, str(self.games / "game.sna"), LIVES))
        data = update.update(path, self.index(path), was)[0]
        path.with_suffix(".nxcr").write_bytes(data)
        self.assertEqual(update.update(path, self.index(path), was)[0], data)

    def test_the_patch_as_it_was_has_to_be_the_recipes(self):
        path = self.pair()
        was, game = path.read_bytes(), str(self.games / "game.sna")
        one = nxc.import_pok(was, game, LIVES)
        path.write_bytes(nxc.import_pok(was, game, LIVES[:-3] + "NInfinite time\r\nZ 8 33010 201 0\r\nY\r\n"))
        with self.assertRaisesRegex(ValueError, "trainers are not the recipe's"):
            update.update(path, self.index(path), one)

    def test_a_view_none_of_whose_originals_is_given(self):
        path = self.pair()
        self.accept(path, "packed.z80", self.packed)
        recipe = json.loads(update.update(path, self.index(path))[0])
        recipe["views"]["base"]["targets"] = ["target-0"]
        recipe["views"]["other"] = {**recipe["views"]["base"], "targets": ["target-1"]}
        self.write(path, recipe)
        was = path.read_bytes()
        path.write_bytes(nxc.import_pok(was, str(self.games / "game.sna"), LIVES))
        with self.assertRaisesRegex(ValueError, "None of the originals of view other is given"):
            update.update(path, self.index(path, "packed.z80"), was)

    def test_a_recipe_without_a_catalogue(self):
        path = self.pair()
        recipe = json.loads(path.with_suffix(".nxcr").read_bytes())
        del recipe["catalogue"]
        self.write(path, recipe)
        was = path.read_bytes()
        path.write_bytes(nxc.import_pok(was, str(self.games / "game.sna"), LIVES))
        data = json.loads(update.update(path, self.index(path), was)[0])
        self.assertEqual(data["catalogue"]["trainers"], [{"number": 1, "name": "Infinite lives"}])

    def test_a_line_of_the_proof_that_the_recipe_leaves_out(self):
        path = self.pair()
        recipe = json.loads(path.with_suffix(".nxcr").read_bytes())
        patch = path.read_bytes()
        for key, value in (("emulator", "a run of its own"), ("coverage", "one level")):
            patch = nxc.set_field(patch, self.sna, key, value)
        path.write_bytes(patch)
        proof = dict(nxc.blocks(patch)[1])[b"PRF1"]
        every, kept = update.notes(proof), {"coverage": "one level"}
        self.assertEqual(every, {"emulator": "a run of its own", **kept})
        recipe["catalogue"].update(patch_proof=kept, patch_proof_sha256=sha(proof))
        self.write(path, recipe)
        self.assertEqual(json.loads(update.update(path, self.index(path))[0])["catalogue"]["patch_proof"], kept)
        recipe["catalogue"]["patch_proof_sha256"] = "0" * 64  # (another proof is taken whole)
        self.write(path, recipe)
        self.assertEqual(json.loads(update.update(path, self.index(path))[0])["catalogue"]["patch_proof"], every)

    def test_which_patch_was_it(self):
        old, new = self.dir / "old", self.dir / "new"
        for name in ("a/Game [a].nxc", "b/Game [a].nxc", "c/One.nxc"):
            (old / name).parent.mkdir(parents=True)
            (old / name).write_bytes(b"")
        (new / "a").mkdir(parents=True)
        self.assertEqual(update.patch_as_it_was(new / "a/Game [a].nxc", new, old), old / "a/Game [a].nxc")
        self.assertEqual(update.patch_as_it_was(new / "One.nxc", new, old), old / "c/One.nxc")
        self.assertIsNone(update.patch_as_it_was(new / "Two.nxc", new, old))
        self.assertIsNone(update.patch_as_it_was(new / "One.nxc", new, None))
        self.assertEqual(update.patch_as_it_was(new / "One.nxc", new, old / "b/Game [a].nxc"), old / "b/Game [a].nxc")
        with self.assertRaisesRegex(ValueError, "2 patches of this name"):
            update.patch_as_it_was(new / "Game [a].nxc", new, old)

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

    def test_the_command_with_the_patch_as_it_was(self):
        """--was from the command line; without it the new cheats are refused, the exit code says so and nothing is written."""
        path = self.pair()
        was, before = path.read_bytes(), path.with_suffix(".nxcr").read_bytes()
        old = self.dir / "old"
        old.mkdir()
        (old / path.name).write_bytes(was)
        path.write_bytes(nxc.import_pok(was, str(self.games / "game.sna"), LIVES))
        self.addCleanup(setattr, sys, "argv", sys.argv)
        for extra, code in (([], 1), (["--was", str(old)], 0)):
            sys.argv = ["nxcr_update.py", str(path), str(self.games), *extra]
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as said:
                self.assertEqual(update.main(), code)
            self.assertEqual("needs its author" in said.getvalue(), bool(code))
            self.assertEqual(path.with_suffix(".nxcr").read_bytes() == before, bool(code))


class PublishedRecipes(unittest.TestCase):
    def test_every_recipe_is_its_patchs(self):
        """After add-dump, version, set, credit or help: python tools/nxcr_update.py PATCH ORIGINALS"""
        wrong = []
        for path in sorted((ROOT / "patches").glob("*/*.nxc")):
            patch, recipe = path.read_bytes(), json.loads(path.with_suffix(".nxcr").read_bytes())
            known = recipe["catalogue"]
            if (known["patch_sha256"], known["patch_version"]) != (sha(patch), nxc.patch_version(patch)):
                wrong.append(f"{path.name}: its recipe is for another version of the patch")
            blocks = dict(nxc.blocks(patch)[1])
            for key, tag in (("patch_info", b"INF1"), ("patch_proof", b"PRF1")):    # (some leave a field out)
                there = update.notes(blocks.get(tag, b""))
                if any(there.get(k) != v for k, v in known.get(key, {}).items()):
                    wrong.append(f"{path.name}: its recipe's {key} is another version's")
            listed = {tuple((f["name"], f["size"]) for f in t["files"]) for t in recipe["targets"].values()}
            accepted = {tuple((n, s) for n, _, s in t["files"]) for t in nxc.targets(patch)}
            wrong += [f"{path.name}: its recipe names {t[0][0]}, which it does not accept" for t in listed - accepted]
            wrong += [f"{path.name}: its recipe does not list {t[0][0]}" for t in accepted - listed
                      if t[0][0] not in NOT_LISTED]
            names = [t["files"][0][0] for t in nxc.targets(patch)]
            if len(names) != len(recipe["targets"]) + len(NOT_LISTED.intersection(names)):
                wrong.append(f"{path.name}: it accepts {len(names)} files or sets, its recipe lists {len(recipe['targets'])}")
        self.assertEqual(wrong, [])


if __name__ == "__main__":
    unittest.main()
