"""Exercise NXCR feature bindings against the published New Zealand Story v1.6 patch."""
from io import BytesIO
import hashlib
import os
from pathlib import Path
import struct
import unittest
import zlib

from test_nxcr import Draft202012Validator, ROOT, guarded_hash, nxc, read_json

PATCH = next((ROOT / "patches").glob("New Zealand*/*.nxc"))
RECIPE = PATCH.with_suffix(".nxcr")


def tile_png(asset, banks):
    from PIL import Image

    span, = asset["spans"]
    at, size = span["offset"], span["length"]
    tiles = banks[span["bank"]][at:at + size]
    image = Image.new("P", (16, size // 8))
    rgb = []
    params = asset["params"]
    palette = banks[params["palette_bank"]]
    for i in range(16):
        start = params["palette_offset"] + 2 * i
        col = palette[start] << 1 | (palette[start + 1] & 1)
        rgb.extend(v * 255 // 7 for v in (col >> 6, col >> 3 & 7, col & 7))
    image.putpalette(rgb)
    for n, value in enumerate(tiles):
        tile, local = divmod(n, 128)
        x, y = divmod(local, 8)
        image.putpixel((x, tile * 16 + 2 * y), value >> 4)
        image.putpixel((x, tile * 16 + 2 * y + 1), value & 15)
    data = BytesIO()
    image.save(data, format="PNG")
    return Image.open(BytesIO(data.getvalue()))


def encode_tiles(image):
    if image.mode != "P" or image.width != 16 or image.height % 16 or image.getextrema()[1] > 15:
        raise ValueError("Expected a vertical strip of 16-colour indexed tiles")
    return bytes((image.getpixel((x, top + y)) << 4) | image.getpixel((x, top + y + 1))
                 for top in range(0, image.height, 16) for x in range(16) for y in range(0, 16, 2))


def edit_backdrop(patch, game, asset, raw):
    """Test writer for the single SET2 owner in the published fixture."""
    span, = asset["spans"]
    owner = asset["owner"]
    st, blocks = nxc.check_key(patch, game)[:2]
    base = nxc.nex_banks(nxc.apply(patch, game=game))
    backdrop = bytearray(nxc.apply(patch, game=game, toggles=["Backdrops"]))
    banks = nxc.nex_banks(backdrop)
    offset = len(backdrop) - nxc.BANK * (len(banks) - list(banks).index(span["bank"])) + span["offset"]
    if len(raw) != span["length"]:
        raise ValueError("Unexpected tile sheet size")
    if backdrop[offset:offset + len(raw)] == raw:
        return patch
    backdrop[offset:offset + len(raw)] = raw
    banks = nxc.nex_banks(backdrop)
    output = []
    for tag, data in blocks:
        if tag == nxc.SET_TAG and data[0] == owner:
            header = data[:5 + data[4]]
            crc = struct.pack("<I", zlib.crc32(backdrop))
            record = bytearray(header + nxc.set_use(st, owner, nxc.SET_CRC_INDEX)(crc))
            # Retain the original streams for every untouched bank.
            pos = len(header) + 4
            while pos < len(data):
                bank, length = struct.unpack_from("<BH", data, pos)
                end = pos + 3 + length
                if bank == span["bank"]:
                    chunk = nxc.make_chunk(base[bank], banks[bank])
                    stream = nxc.set_use(st, owner, bank)(nxc.zx0(chunk))
                    record.extend(struct.pack("<BH", bank, len(stream)) + stream)
                else:
                    record.extend(data[pos:end])
                pos = end
            data = bytes(record)
        output.append((tag, data))
    return nxc.with_pak(nxc.seal(patch[:nxc.CHECK_AT], output, st), game)


class ReleasedBackdrop(unittest.TestCase):
    def setUp(self):
        self.recipe = read_json(RECIPE)
        self.patch = PATCH.read_bytes()

    def test_catalogue_matches_released_patch(self):
        r = self.recipe
        if Draft202012Validator is not None:
            Draft202012Validator(read_json(ROOT / "spec" / "NXCR-1.0.schema.json")).validate(r)
        sets = {s["stream"]: s for s in nxc.sets(self.patch)}
        for feat in r["features"].values():
            for key in feat["views"]:
                view = r["views"][key]
                if feat["binding"] != "base":
                    binding = feat["binding"]
                    self.assertIn(binding, view["sets"])
                    real = sets[binding["stream"]]
                    self.assertEqual((real["kind"], real["name"].decode()), (3, binding["name"]))
            for key in feat.get("assets", []):
                asset = r["assets"][key]
                self.assertEqual(asset["kind"], "playfields")
                self.assertIn(asset["view"], feat["views"])
                self.assertEqual(asset["owner"], feat["binding"]["stream"])
        self.assertEqual(len(r["assets"]), 5)
        self.assertEqual(len(r["views"]), 4)
        self.assertEqual(len(r["targets"]), len(nxc.targets(self.patch)))
        self.assertTrue(all(c["patch_sha256"] == hashlib.sha256(self.patch).hexdigest() for c in r["checks"]))

    @unittest.skipUnless(os.environ.get("NZS_ORIGINALS"), "set NZS_ORIGINALS to the three original tapes")
    def test_local_tapes_png_roundtrip_and_real_edit(self):
        folder = Path(os.environ["NZS_ORIGINALS"])
        for target in self.recipe["targets"].values():
            original_files = target["files"]
            parts = [(folder / f["name"]).read_bytes() for f in original_files]
            for data, source in zip(parts, original_files):
                self.assertEqual((len(data), hashlib.sha256(data).hexdigest()), (source["size"], source["sha256"]))
            game = nxc.FileSet(parts, [nxc.kind_of_name(f["name"]) for f in original_files])
            backdrop = nxc.nex_banks(nxc.apply(self.patch, game=game, toggles=["Backdrops"]))
            for asset in self.recipe["assets"].values():
                image = tile_png(asset, backdrop)
                self.assertEqual(edit_backdrop(self.patch, game, asset, encode_tiles(image)), self.patch)
            asset = self.recipe["assets"]["world-1"]
            image = tile_png(asset, backdrop)
            image.putpixel((0, 0), image.getpixel((0, 0)) ^ 1)
            edited = edit_backdrop(self.patch, game, asset, encode_tiles(image))
            self.assertNotEqual(edited, self.patch)
            for key, view in self.recipe["views"].items():
                selected = [s["name"] for s in view["sets"]]
                before = nxc.apply(self.patch, game=game, toggles=selected)
                after = nxc.apply(edited, game=game, toggles=selected)
                self.assertEqual(guarded_hash(nxc.nex_banks(before), view["mask"]), view["banks_sha256"])
                self.assertEqual(guarded_hash(nxc.nex_banks(after), view["mask"]), view["banks_sha256"])
                with self.subTest(view=key, tape=original_files[0]["kind"]):
                    if "Backdrops" not in selected:
                        self.assertEqual(before, after)
                    else:
                        self.assertEqual(sum(a != b for a, b in zip(before, after, strict=True)), 1)
                        self.assertEqual(tile_png(asset, nxc.nex_banks(after)).tobytes(), image.tobytes())
            self.assertEqual(nxc.with_pak(edited, game), edited)
