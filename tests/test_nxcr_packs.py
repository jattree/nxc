"""Released patches with a .nxb, both ways, with the player's own originals (never in this repository).

    NXCR_KITS=folder[:folder...]       searched for released patches: a .nxc with its .nxcr (and .nxb) beside it
    NXCR_ORIGINALS=folder[:folder...]  searched for each recipe's original files, by size and SHA-256
    NXC_ZX0_DIR                        the ZX0 compressor, for the edits

For each recipe found with its originals: every asset (pending ones and .nxb entries too) exports and reads back to
what it holds; an import of the unchanged export rebuilds the .nxc, the .nxb and the recipe byte for byte; the release
check reports nothing pending. With the compressor, a real edit of each .nxb entry kind and of a text slot: the new
patch reopens, the edited asset exports as edited and nothing else changes; and an edit of each base asset: INF1's
nex_md5 is the new default build's and every set's own assets are as they were.

BaseEdit needs only the compressor: a made-up game, patch and recipe."""
import hashlib
import io
import json
import os
import random
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

try:
    from PIL import Image
    import nxcr_project
    import nxcr_codecs as codecs
    import nxb
    import nxc
    from nxcr_preview import layout_hash
except ImportError:
    nxcr_project = None

KITS = [Path(p) for p in os.environ.get("NXCR_KITS", "").split(os.pathsep) if p]
ORIGINALS = [Path(p) for p in os.environ.get("NXCR_ORIGINALS", "").split(os.pathsep) if p]
ZX0 = os.environ.get("NXC_ZX0_DIR")


def releases():
    """[(patch, [original files])] for every recipe under KITS whose originals are under ORIGINALS."""
    recipes = [r for k in KITS for r in sorted(k.rglob("*.nxcr")) if r.with_suffix(".nxc").is_file()]
    wanted, seen = {}, set()
    for r in recipes:
        doc = json.loads(r.read_bytes())
        same = hashlib.sha256(r.with_suffix(".nxc").read_bytes() + r.read_bytes()).hexdigest()
        if not doc.get("packs") and not doc.get("pending_assets") or same in seen:
            continue                                        # a copy of a release already found is checked once
        seen.add(same)
        wanted[r] = doc["targets"]
    sizes = {f["size"] for targets in wanted.values() for t in targets.values() for f in t["files"]}
    found = {}
    for folder in ORIGINALS:
        for path in sorted(folder.rglob("*")):
            if path.is_file() and path.stat().st_size in sizes:
                found.setdefault(hashlib.sha256(path.read_bytes()).hexdigest(), path)
    out = []
    for r, targets in wanted.items():
        for t in targets.values():
            if all(f["sha256"] in found for f in t["files"]):
                out.append((r.with_suffix(".nxc"), [found[f["sha256"]] for f in t["files"]]))
                break
    return out


def edited_png(data):
    """The picture with a change a painter might make: one pixel of an indexed picture moved to the next colour, or the
    top left 8 x 8 block of a full colour one filled with another colour the picture already uses."""
    im = Image.open(io.BytesIO(data))
    im.load()
    text = dict(getattr(im, "text", {}))
    if im.mode == "P":
        im = im.copy()
        at = min(100, im.width - 1), min(100, im.height - 1)
        im.putpixel(at, 1 if im.getpixel(at) != 1 else 2)
    else:
        im = im.convert("RGB")
        first = im.getpixel((0, 0))
        other = next(c for c in sorted({im.getpixel((x, y)) for x in range(64) for y in range(64)}) if c != first)
        for x in range(8):
            for y in range(8):
                im.putpixel((x, y), other)
    info = codecs.PngImagePlugin.PngInfo()
    for k, v in text.items():
        info.add_text(k, v)
    out = io.BytesIO()
    im.save(out, "PNG", pnginfo=info)
    return out.getvalue()


def edited_text(data, glyphs):
    """The text with its first character changed to another the game's font has."""
    text = data.decode("utf-8").rstrip("\r\n")
    other = next(g for g in glyphs if g.isalnum() and g != text[:1])
    return (other + text[1:] + "\n").encode("utf-8")


@unittest.skipUnless(nxcr_project and KITS and ORIGINALS, "set NXCR_KITS and NXCR_ORIGINALS (and install Pillow)")
class Releases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.found = releases()

    def test_every_asset_both_ways(self):
        self.assertTrue(self.found, "no released recipe with a pack found with its originals")
        for patch, originals in self.found:
            with self.subTest(patch.stem):
                project = nxcr_project.RecipeProject(patch, originals)
                self.assertEqual(project.pending(), [])
                with tempfile.TemporaryDirectory() as tmp:
                    folder = Path(tmp) / "export"
                    done = project.export_all(folder)
                    self.assertEqual(len(done), len(project.assets))
                    self.assertEqual(project.read_folder(folder), {})
                    written = project.save({}, Path(tmp) / patch.name)
                    self.assertEqual(Path(written["nxc"]).read_bytes(), project.patch)
                    self.assertEqual(Path(written["nxcr"]).read_bytes(), project.recipe_data)
                    if project.packs:
                        self.assertEqual(Path(written["nxb"]).read_bytes(), next(iter(project.packs.values())))
                if project.schema_checked:
                    from nxcr_check_release import check_release
                    self.assertEqual(check_release(patch, originals)["pending"], 0)

    @unittest.skipUnless(ZX0, "set NXC_ZX0_DIR for the edits")
    def test_an_edit_of_each_kind(self):
        """Each kind of .nxb picture, and a text slot: the edit saves, reopens as edited, and nothing else changes."""
        for patch, originals in self.found:
            project = nxcr_project.RecipeProject(patch, originals)
            unmasked = project.unmasked()
            kinds = {}
            for aid, a in project.assets.items():
                if a.get("access") != "editable" or aid in unmasked:
                    continue
                picture = codecs.CODECS.get(a["codec"]) and codecs.CODECS[a["codec"]].kind == "pack" \
                    and int(a["params"]["key"], 16) >> 16 != 2 and "palette" not in aid
                if picture or a["codec"] == "nxcr.text-slot@1":
                    kinds.setdefault(a["codec"], aid)
            for codec, aid in kinds.items():
                with self.subTest(patch.stem + " " + aid):
                    a = project.assets[aid]
                    old = project.export(aid)
                    text = codec == "nxcr.text-slot@1"
                    new = edited_text(old, a["params"]["glyphs"]) if text else edited_png(old)
                    changed = project.read({aid: new})
                    self.assertEqual(list(changed), [aid])
                    with tempfile.TemporaryDirectory() as tmp:
                        written = project.save(changed, Path(tmp) / patch.name)
                        again = nxcr_project.RecipeProject(written["nxc"], originals)
                        self.assertEqual(again.stored(aid), changed[aid])
                        if text:
                            self.assertEqual(again.export(aid), new)
                        self.assertEqual(again.doc["revision"], project.doc["revision"] + 1)
                        for data in again.packs.values():
                            self.assertIsNone(nxb.tool_check(data))
                        if not text:
                            self.assertEqual(again.patch, project.patch)
                        places = set(nxcr_project.positions(a["spans"]))
                        others = [k for k, b in project.assets.items() if k != aid and project.readable(k)
                                  and not places & set(nxcr_project.positions(b["spans"]))
                                  and project.stored(k) != again.stored(k)]
                        self.assertEqual(others, [])

    @unittest.skipUnless(ZX0, "set NXC_ZX0_DIR for the edits")
    def test_a_base_edit_of_each_asset(self):
        """Every byte of each editable base asset changed: INF1's nex_md5 is the new default build's, and every set's
        own assets are as they were (a set keeps its byte where it holds one of its own assets)."""
        for patch, originals in self.found:
            project = nxcr_project.RecipeProject(patch, originals)
            unmasked = project.unmasked()
            for aid, a in project.assets.items():
                if a.get("owner") != "base" or a.get("access") != "editable" or aid in unmasked or not a["spans"] \
                        or codecs.CODECS[a["codec"]].kind != "span":
                    continue
                with self.subTest(patch.stem + " " + aid):
                    new = bytes(x ^ 0xFF for x in project.stored(aid))
                    with tempfile.TemporaryDirectory() as tmp:
                        written = project.save({aid: new}, Path(tmp) / patch.name)
                        again = nxcr_project.RecipeProject(written["nxc"], originals)
                        self.assertEqual(again.stored(aid), new)
                        self.assertEqual(nxc.text_fields(again.patch, b"INF1")["nex_md5"],
                                         hashlib.md5(nxc.apply(again.patch, game=again.game)).hexdigest())
                        changed = [k for k, b in project.assets.items() if isinstance(b.get("owner"), int)
                                   and b["spans"] and project.readable(k) and project.stored(k) != again.stored(k)]
                        self.assertEqual(changed, [])


def made_up(tmp, other=False):
    """(game path, patch path, painted stream) for a made-up 48K game, its patch with one colour set, Painted, and a
    recipe beside it. The patch adds bank 10: its first 64 bytes are the base asset "pattern"; Painted changes bytes 0
    to 15 of them and leaves the rest as the base has them, and its own asset "colours" is bytes 0 to 31.
    other: a re-release too, other.z80 (16 bytes differ, which the patch changes in both: it builds the same .nex from
    either, as a patch with several releases must), with a base view of its own and its own asset there, "pattern-u",
    over the same bytes; Painted's view names both releases."""
    rng = random.Random(1987)
    ram = bytes(rng.randrange(256) for _ in range(49152))
    head = bytearray(30)
    head[6:8] = (0x8000).to_bytes(2, "little")
    game = tmp / "game.z80"
    game.write_bytes(bytes(head) + ram)
    again = tmp / "other.z80"
    again.write_bytes(bytes(head) + ram[:20000] + bytes(x ^ 0x5A for x in ram[20000:20016]) + ram[20016:])
    bank2 = bytearray(ram[16384:32768])
    bank2[3616:3632] = bytes(x ^ 0xA5 for x in bank2[3616:3632])     # RAM 20000 to 20015: sites, in either release
    banks = {5: ram[:16384], 2: bytes(bank2), 0: ram[32768:],
             10: bytes(rng.randrange(256) for _ in range(900)).ljust(16384, b"\0")}
    nex_head = bytearray(512)
    nex_head[0:8], nex_head[9] = b"NextV1.2", len(banks)
    for b in banks:
        nex_head[18 + b] = 1
    nex = bytes(nex_head) + b"".join(banks[b] for b in nxc.ORDER if b in banks)
    painted = bytearray(nex)
    at = len(nex) - nxc.BANK                          # bank 10 is the last
    for i in range(16):
        painted[at + i] ^= 0x55
    (tmp / "o.nex").write_bytes(nex)
    (tmp / "p.nex").write_bytes(bytes(painted))
    data, _ = nxc.make(str(game), str(tmp / "o.nex"), dict(title="Made Up", file="game.z80"),  # INF1 as nxc.py make's
                       dict(build="t", publisher="T, 2026", nex_md5=hashlib.md5(nex).hexdigest()),
                       colours={"Painted": str(tmp / "p.nex")},
                       more_dumps=[(str(again), dict(file="other.z80"))] if other else ())
    patch = tmp / "made.nxc"
    patch.write_bytes(data)
    st, bl = nxc.check_key(data, game.read_bytes())[:2]
    stream = next(nxc.parse_set(d)["stream"] for t, d in bl if t == nxc.SET_TAG)
    mask = [{"bank": 10, "offset": 0, "length": 64}]

    def view(sets, targets=("t",), **options):
        built = nxc.nex_banks(nxc.apply(data, game=game.read_bytes(), **options))
        return {"targets": list(targets), "base": "enhanced", "sets": sets, "mask": mask,
                "banks_sha256": layout_hash(built, mask), "coverage": {"sprites": "partial"}}

    def release(name, path):
        return {"release": name, "machine": "spectrum-48k", "files": [
            {"name": path.name, "kind": "z80", "size": path.stat().st_size,
             "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}]}

    def asset(name, where, owner, length):
        return {"label": name, "kind": "sprites", "view": where, "access": "editable", "owner": owner,
                "file": name + ".png", "codec": "nxcr.mono@1", "params": {"width": length, "height": 8},
                "spans": [{"bank": 10, "offset": 0, "length": length}]}

    vector = json.loads((Path(__file__).resolve().parent / "vectors" / "vector.nxcr").read_bytes())
    doc = {k: vector[k] for k in ("format", "format_version", "recipe_id", "revision", "game", "engine", "credits")}
    both = ("t", "u") if other else ("t",)
    doc.update(checks=[], targets={"t": release("Made up", game)},
               views={"base": view([]), "painted": view([{"stream": stream, "kind": "colours", "name": "Painted"}],
                                                        both, colours="Painted")},
               assets={"pattern": asset("pattern", "base", "base", 64),
                       "colours": asset("colours", "painted", stream, 32)})
    if other:
        doc["targets"]["u"] = release("Made up again", again)
        doc["views"]["base-u"] = view([], ("u",))
        doc["assets"]["pattern-u"] = asset("pattern-u", "base-u", "base", 64)
    patch.with_suffix(".nxcr").write_bytes(nxcr_project.recipe_text(doc))
    return game, patch, stream


@unittest.skipUnless(nxcr_project and ZX0, "set NXC_ZX0_DIR (and install Pillow)")
class BaseEdit(unittest.TestCase):
    """An edit of a base asset on the made-up patch: every byte of "pattern" changed."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        tmp = Path(self.tmp.name)
        self.game, patch, self.stream = made_up(tmp)
        self.project = nxcr_project.RecipeProject(patch, [self.game])
        self.new = bytes(x ^ 0xFF for x in self.project.stored("pattern"))
        self.out = self.project.save({"pattern": self.new}, tmp / "edited.nxc")
        self.again = nxcr_project.RecipeProject(self.out["nxc"], [self.game])

    def tearDown(self):
        self.tmp.cleanup()

    def test_inf1_nex_md5_is_the_new_default_build(self):
        game = self.game.read_bytes()
        old = nxc.text_fields(self.project.patch, b"INF1")["nex_md5"]
        new = nxc.text_fields(self.again.patch, b"INF1")["nex_md5"]
        self.assertEqual(old, hashlib.md5(nxc.apply(self.project.patch, game=game)).hexdigest())
        self.assertEqual(new, hashlib.md5(nxc.apply(self.again.patch, game=game)).hexdigest())
        self.assertNotEqual(new, old)
        self.assertEqual(self.again.stored("pattern"), self.new)

    def test_a_set_keeps_its_own_bytes(self):
        """Painted: bytes 0 to 15 its own change, 16 to 31 (its asset, the base's byte) as they were, 32 to 63 (masked
        there, the base's byte) the edit."""
        old, new = self.project.stored("pattern"), self.new
        before = self.project.banks("painted")[10][:64]
        after = self.again.banks("painted")[10][:64]
        self.assertNotEqual(before[:16], old[:16])
        self.assertEqual(before[16:], old[16:])
        self.assertEqual(after, before[:32] + new[32:])
        self.assertEqual(self.again.stored("colours"), self.project.stored("colours"))
        self.assertEqual(self.again.banks("base")[10][:64], new)


@unittest.skipUnless(nxcr_project and ZX0, "set NXC_ZX0_DIR (and install Pillow)")
class TwoReleases(unittest.TestCase):
    """A recipe for two releases of the made-up game, each with an asset of its own (pattern, pattern-u)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.game, self.patch, _ = made_up(self.dir, other=True)
        self.other = self.dir / "other.z80"

    def tearDown(self):
        self.tmp.cleanup()

    def test_each_release_has_its_own_assets(self):
        """With either original: its release's assets only, none pending, all read back, rebuilt byte for byte; the
        other release's asset is not this original's to change."""
        for n, (original, mine, theirs) in enumerate(((self.game, {"pattern", "colours"}, ["pattern-u"]),
                                                      (self.other, {"pattern-u", "colours"}, ["pattern"]))):
            with self.subTest(original.name):
                project = nxcr_project.RecipeProject(self.patch, [original])
                self.assertEqual((set(project.assets), project.other_releases, project.pending()), (mine, theirs, []))
                self.assertFalse(project.exportable(theirs[0]))
                folder = self.dir / f"export{n}"
                self.assertEqual(set(project.export_all(folder)), mine)
                self.assertEqual(project.read_folder(folder), {})
                written = project.save({}, self.dir / f"same{n}.nxc")
                self.assertEqual(Path(written["nxc"]).read_bytes(), project.patch)
                self.assertEqual(Path(written["nxcr"]).read_bytes(), project.recipe_data)
                with self.assertRaisesRegex(ValueError, "another release's"):
                    project.read({theirs[0]: b""})

    def test_an_edit_keeps_the_other_release(self):
        """An edit through one release: the recipe is the same bytes (its entries for the other release too), and the
        other release opens the new patch, its guard holding; one build serves both, so its asset shows the edit."""
        project = nxcr_project.RecipeProject(self.patch, [self.game])
        new = bytes(x ^ 0xFF for x in project.stored("pattern"))
        written = project.save({"pattern": new}, self.dir / "edited.nxc")
        self.assertEqual(Path(written["nxcr"]).read_bytes(), project.recipe_data)
        other = nxcr_project.RecipeProject(written["nxc"], [self.other])
        self.assertEqual(other.stored("pattern-u"), new)
        self.assertEqual(other.stored("colours"), project.stored("colours"))


if __name__ == "__main__":
    unittest.main()
