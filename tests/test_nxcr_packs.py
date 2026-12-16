"""Released patches with a .nxb, both ways, with the player's own originals (never in this repository).

    NXCR_KITS=folder[:folder...]       searched for released patches: a .nxc with its .nxcr (and .nxb) beside it
    NXCR_ORIGINALS=folder[:folder...]  searched for each recipe's original files, by size and SHA-256
    NXC_ZX0_DIR                        the ZX0 compressor, for the edits

For each recipe found with its originals: every asset (pending ones and .nxb entries too) exports and reads back to
what it holds; an import of the unchanged export rebuilds the .nxc, the .nxb and the recipe byte for byte; the release
check reports nothing pending. With the compressor, a real edit of each .nxb entry kind and of a text slot: the new
patch reopens, the edited asset exports as edited and nothing else changes."""
import hashlib
import io
import json
import os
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
        im.putpixel((100, 100), 1 if im.getpixel((100, 100)) != 1 else 2)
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


if __name__ == "__main__":
    unittest.main()
