"""Interoperability checks for NXCR 1.0 against the public NXC synthetic vector."""
import copy
import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VECTORS = ROOT / "tests" / "vectors"
sys.path.insert(0, str(ROOT / "tools"))
import nxc  # noqa: E402

try:
    from jsonschema import Draft202012Validator
except ImportError:
    Draft202012Validator = None


def read_unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate JSON member")
    return result


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=read_unique)


def guarded_hash(banks, mask):
    copies = {n: bytearray(data) for n, data in banks.items()}
    for region in mask:
        start, size = region["offset"], region["length"]
        bank = copies[region["bank"]]
        if not (0 <= start < start + size <= len(bank)):
            raise ValueError("Span outside bank")
        bank[start:start + size] = bytes(size)
    digest = hashlib.sha256()
    for number in sorted(copies):
        digest.update(bytes([number]))
        digest.update(copies[number])
    return digest.hexdigest()


class ContributorRecipe(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.recipe = read_json(VECTORS / "vector.nxcr")
        cls.patch = (VECTORS / "vector.nxc").read_bytes()

    @unittest.skipIf(Draft202012Validator is None, "install jsonschema for the schema checks")
    def test_schema_and_extension_rules(self):
        schema = read_json(ROOT / "spec" / "NXCR-1.0.schema.json")
        Draft202012Validator.check_schema(schema)
        validator = Draft202012Validator(schema)
        validator.validate(self.recipe)
        for fields, bad in [
            (("engine", "family"), {"status": "verified", "id": "invented"}),
            (("assets", "figure", "params", "width"), 7),
            (("assets", "figure", "file"), "../outside.png"),
            (("assets", "figure", "access"), "preview"),  # still declares a write owner
            (("assets", "figure", "spans"), []),
            (("views", "base", "banks_sha256"), "wrong"),
        ]:
            with self.subTest(fields=fields):
                changed = copy.deepcopy(self.recipe)
                obj = changed
                for field in fields[:-1]:
                    obj = obj[field]
                obj[fields[-1]] = bad
                self.assertFalse(validator.is_valid(changed))
        richer = copy.deepcopy(self.recipe)
        richer["engine"]["components"]["music-driver"] = {
            "status": "suspected", "id": "example.ay", "name": "Example AY",
            "evidence": "Illustrative routine match."
        }
        richer["assets"]["figure"].update(codec="example.sprite@2", requires=["example.palette@1"])
        richer["catalogue_notes"] = {"source": "optional metadata"}
        validator.validate(richer)

    @unittest.skipIf(Draft202012Validator is None, "install jsonschema for the schema checks")
    def test_variable_text_recipe(self):
        validator = Draft202012Validator(read_json(ROOT / "spec" / "NXCR-1.0.schema.json"))
        recipe = copy.deepcopy(self.recipe)
        message = recipe["assets"]["message"]
        message.update(codec="nxcr.text-slot@1", text_box={"width_px": 64, "lines": 1, "align": "centre"})
        message["params"] = {"glyphs": " АБВ", "first": 0, "end": "length-u8"}
        validator.validate(recipe)
        message["params"]["end"] = "terminator"
        self.assertFalse(validator.is_valid(recipe))
        message["params"]["terminator"] = 255
        validator.validate(recipe)
        message["params"]["pad"] = " "
        self.assertFalse(validator.is_valid(recipe))
        del message["params"]["pad"]
        message["text_box"]["width_px"] = 0
        self.assertFalse(validator.is_valid(recipe))

    def test_variable_text_examples(self):
        glyphs = " АБВ"

        def decode(data, end):
            if end == "length-u8":
                length = data[0]
                if length >= len(data):
                    raise ValueError("Invalid stored byte count")
                body = data[1:length + 1]
            else:
                body = data[:data.index(255)]
            return "".join(glyphs[b] for b in body)

        def replace(data, end, text):
            decode(data, end)  # Validate the old logical record before writing.
            body = bytes(glyphs.index(c) for c in text)
            if len(body) + 1 > len(data) or (end == "length-u8" and len(body) > 255):
                raise ValueError("Translation exceeds the slot")
            record = bytes([len(body)]) + body if end == "length-u8" else body + bytes([255])
            return record + data[len(record):]

        for end, old, full, short in (
            ("terminator", "01ff7766", "010203ff", "02ff03ff"),
            ("length-u8", "01017766", "03010203", "01020203"),
        ):
            with self.subTest(end=end):
                original = bytes.fromhex(old)
                self.assertEqual(replace(original, end, decode(original, end)), original)
                grown = replace(original, end, "АБВ")
                self.assertEqual(grown.hex(), full)
                shrunk = replace(grown, end, "Б")
                self.assertEqual(shrunk.hex(), short)
                self.assertEqual(decode(shrunk, end), "Б")
                for text in ("", " А "):
                    self.assertEqual(decode(replace(shrunk, end, text), end), text)
                with self.assertRaises(ValueError):
                    replace(original, end, "АБВА")
                with self.assertRaises(ValueError):
                    replace(original, end, "X")
                with self.assertRaises(ValueError):
                    replace(bytes([5, 0, 0, 0]), end, "")

    def test_targets_views_and_exported_bytes(self):
        assets = self.recipe["assets"]
        for target, release in self.recipe["targets"].items():
            source, = release["files"]
            game = (VECTORS / source["name"]).read_bytes()
            self.assertEqual((len(game), hashlib.sha256(game).hexdigest()), (source["size"], source["sha256"]))
            for key, asset in assets.items():
                with self.subTest(target=target, asset=key):
                    view = self.recipe["views"][asset["view"]]
                    self.assertIn(target, view["targets"])
                    self.assertEqual(view["coverage"][asset["kind"]], "partial")
                    options = {}
                    for entry in view["sets"]:
                        self.assertEqual((entry["kind"], entry["stream"]), ("language", asset["owner"]))
                        self.assertTrue(any(e["stream"] == entry["stream"] and e["name"].decode() == entry["name"]
                                            and e["kind"] == nxc.KIND_LANGUAGE for e in nxc.sets(self.patch)))
                        options["language"] = entry["name"]
                    banks = nxc.nex_banks(nxc.apply(self.patch, game=game, **options))
                    self.assertEqual(guarded_hash(banks, view["mask"]), view["banks_sha256"])
                    span, = asset["spans"]
                    start = span["offset"]
                    data = banks[span["bank"]][start:start + span["length"]]
                    params = asset["params"]
                    if key == "figure":
                        self.assertEqual(params["width"] * params["height"], 8 * len(data))
                        self.assertEqual(data.hex(), "5879ce4eadb0ab87")
                    else:
                        text = "".join(params["glyphs"][b - params["first"]] for b in data)
                        self.assertEqual(text.rstrip(params["pad"]) + "\n", "Text\n")
        for check in self.recipe["checks"]:
            self.assertEqual(check["patch_sha256"], hashlib.sha256(self.patch).hexdigest())

    def test_guard_accepts_declared_edits_and_rejects_layout_drift(self):
        game = (VECTORS / "game_v3.z80").read_bytes()
        banks = nxc.nex_banks(nxc.apply(self.patch, game=game))
        view = self.recipe["views"]["base"]
        edited = bytearray(banks[5])
        edited[200] ^= 0x80
        banks[5] = edited
        self.assertEqual(guarded_hash(banks, view["mask"]), view["banks_sha256"])
        edited[199] ^= 0x80
        self.assertNotEqual(guarded_hash(banks, view["mask"]), view["banks_sha256"])
        with self.assertRaises(ValueError):
            guarded_hash(banks, [{"bank": 5, "offset": 16383, "length": 2}])

    @unittest.skipUnless(os.path.isfile(os.path.join(nxc.ZX0_DIR, "zx0")), "rebuilding needs ZX0")
    def test_language_edit_is_local_to_its_option(self):
        game = (VECTORS / "game_v3.z80").read_bytes()
        base = nxc.apply(self.patch, game=game)
        translation = nxc.apply(self.patch, game=game, language="Vector")
        painted = nxc.apply(self.patch, game=game, colours="Painted")
        asset = self.recipe["assets"]["message"]
        params = asset["params"]
        new_bytes = bytes(params["first"] + params["glyphs"].index(c) for c in "Next")
        span, = asset["spans"]
        banks = nxc.nex_banks(translation)
        bank_start = len(translation) - len(banks) * nxc.BANK + list(banks).index(span["bank"]) * nxc.BANK
        start = bank_start + span["offset"]
        self.assertEqual(translation[start:start + span["length"]], b"Text")
        edited = translation[:start] + new_bytes + translation[start + span["length"]:]
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            for name, data in (("base.nex", base), ("language.nex", edited), ("colour.nex", painted)):
                (folder / name).write_bytes(data)
            # Replace only the language block, using the reference writer and the fixture's known keys.
            opened = nxc.check_key(self.patch, game)
            donor, _ = nxc.make(str(VECTORS / "game_v3.z80"), str(folder / "base.nex"),
                                {"file": "game_v3.z80"}, {}, master=opened.master, nonce=self.patch[6:22],
                                colours={"Painted": str(folder / "colour.nex")},
                                languages={"Vector": str(folder / "language.nex")})
            owner = asset["owner"]
            replacements = {d[0]: d for tag, d in nxc.blocks(donor)[1] if tag == b"SET2"}
            updated = [(tag, replacements[owner] if tag == b"SET2" and d[0] == owner else d)
                       for tag, d in opened[1]]
            patch = nxc.seal(self.patch[:nxc.CHECK_AT], updated, opened[0])
        for release in self.recipe["targets"].values():
            original = (VECTORS / release["files"][0]["name"]).read_bytes()
            self.assertEqual(nxc.apply(patch, game=original, language="Vector"), edited)
            for options in ({}, {"colours": "Painted"}, {"chosen": ["Lives"]}):
                self.assertEqual(nxc.apply(patch, game=original, **options),
                                 nxc.apply(self.patch, game=original, **options))
            self.assertEqual(guarded_hash(nxc.nex_banks(edited), self.recipe["views"]["translated"]["mask"]),
                             self.recipe["views"]["translated"]["banks_sha256"])


if __name__ == "__main__":
    unittest.main()
