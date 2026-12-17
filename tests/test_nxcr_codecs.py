"""The .nxb container (tools/nxb.py) and every recipe codec both ways (tools/nxcr_codecs.py).

The codec cases are the nexclash toolkit's own selfcheck (bleughb/nexclash, nexclash/recipe_codecs.py): the same
inputs from random.Random(1988), in its order. Each export is compared with what the toolkit's exporter writes for that
input (KNOWN: a digest of the decoded file, so the PNG encoder's own bytes do not matter), and read back unchanged it
must give exactly what it was exported from."""
import hashlib
import io
import os
import random
import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import nxb

try:
    from PIL import Image, PngImagePlugin
    import nxcr_codecs as codecs
except ImportError:
    codecs = None

ZX0 = os.environ.get("NXC_ZX0_DIR")
# The toolkit's exports of the selfcheck inputs (nexclash/recipe_codecs.py at 36c06988, and the two newer codecs at
# the commits test_the_newer_pack_codecs names): content digests.
KNOWN = {
    "nxc.layer2-320x256-zx0@1": "ccd791babd733ee0", "nxc.u16-table@1": "a6d097630688bf74",
    "nxc.layer2-256x128@1": "e51c76cea4576e30", "nxc.next-palette-8@1": "bda6275090ea361b",
    "nxc.layer2-256x160-zx0@1": "12304fc994b0dbe6", "nxc.byte-lines@1": "fedbcc8714299a20",
    "image-4bpp 32": "9f73f34359aa2a45", "image-4bpp 8": "4a111dbfbd657636",
    "nxc.keep-planes-4bpp@1": "d7baafbf1cbe27b6", "nxc.tilemap-8bit@1": "affeb61a364a9d5d",
    "nxc.next-palette-8bit@1": "bda6275090ea361b", "nxc.layer2-256x192-zx0@1": "14887e20dff6a481",
    "ny 0": "5731d4733aba0da0", "ny 16": "f2be5ad2af7070f2",
}


def selfcheck_palette(rnd):
    """The toolkit selfcheck's 256 Next colours, its first use of the random stream."""
    pal = bytearray()
    for i in range(256):
        pal += bytes((rnd.randrange(256), rnd.randrange(2) | (0x80 if i % 7 == 0 else 0)))
    return bytes(pal)


def content(data):
    """A file's content as a reader sees it: a PNG's mode, size, palette, transparency, text chunks and pixels."""
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        im = Image.open(io.BytesIO(data))
        im.load()
        meta = repr((im.mode, im.size, im.getpalette(), im.info.get("transparency"),
                     sorted(getattr(im, "text", {}).items())))
        return hashlib.sha256(meta.encode() + im.tobytes()).hexdigest()[:16]
    return hashlib.sha256(data).hexdigest()[:16]


def literal(data):
    """A ZX0 stream of one literal run, made without the compressor (as asset_editor.literal_stream)."""
    stream, state = bytearray(), {"left": 0, "at": 0}

    def bit(value):
        if state["left"] == 0:
            state["at"] = len(stream)
            stream.append(0)
            state["left"] = 8
        state["left"] -= 1
        stream[state["at"]] |= value << state["left"]

    for digit in bin(len(data))[3:]:
        bit(0)
        bit(int(digit))
    bit(1)
    stream.extend(data)
    bit(1)
    for _ in range(8):
        bit(0)
        bit(1)
    bit(1)
    return bytes(stream)


class Pack(unittest.TestCase):
    ENTRIES = {1: b"ROOM ONE", 5: b"ROOM FIVE!", 0x10000: b"MENU"}

    def vector(self):
        return nxb.write("spectrum-next", "test-game-1985", "test-fit.1", "nxc.test-raw@1", self.ENTRIES)

    def test_the_format_vector(self):
        """nxc-common spec/vectors/nxb-1.0.json: both sides write these bytes."""
        data = self.vector()
        self.assertEqual(hashlib.sha256(data).hexdigest(),
                         "79816c5afb49fdf96b6002c139521e0f8383d0e953f5c3aed641eb4a731d0930")
        h = nxb.header(data)
        self.assertEqual((h["table_crc"], h["header_crc"], h["file_length"], h["revision"]), (0x6720B4D4, 0xAE9113FD, 582, 1))
        self.assertEqual(nxb.table(data), [(1, 560, 8, 0x2DB7B854), (5, 568, 10, 0x15747059), (0x10000, 578, 4, 0x4B90D727)])
        self.assertIsNone(nxb.tool_check(data, game_id="test-game-1985", fits="test-fit.1", codecs=["nxc.test-raw@1"],
                                         sha256=hashlib.sha256(data).hexdigest()))
        self.assertEqual([nxb.entry(data, k) for k in (1, 5, 0x10000, 2)], [b"ROOM ONE", b"ROOM FIVE!", b"MENU", None])
        self.assertEqual(nxb.alignment(data), 0)

    def test_what_a_tool_refuses(self):
        data = self.vector()
        damaged = bytearray(data)
        damaged[570] ^= 1
        self.assertIsNone(nxb.entry(bytes(damaged), 5))
        self.assertEqual(nxb.tool_check(bytes(damaged)), "entry 00000005 damaged")
        self.assertEqual(nxb.tool_check(data, game_id="other-game-1985"), "other game")
        self.assertEqual(nxb.tool_check(data, sha256="0" * 64), "not the pack recorded (SHA-256)")
        self.assertEqual(nxb.tool_check(data[:-1]), "wrong length")

    def test_rewrite_keeps_the_header_and_raises_the_revision(self):
        data = self.vector()
        self.assertEqual(nxb.rewrite(data, {5: b"ROOM FIVE!"}), data)
        new = nxb.rewrite(data, {5: b"ROOM 5, REPAINTED"})
        h = nxb.header(new)
        self.assertEqual((h["revision"], h["game_id"], h["fits"], h["codec"]),
                         (2, "test-game-1985", "test-fit.1", "nxc.test-raw@1"))
        self.assertIsNone(nxb.tool_check(new))
        self.assertEqual([nxb.entry(new, k) for k in (1, 5, 0x10000)], [b"ROOM ONE", b"ROOM 5, REPAINTED", b"MENU"])
        with self.assertRaises(ValueError):
            nxb.rewrite(data, {7: b"NEW"})
        aligned = nxb.write("spectrum-next", "test-game-1985", "test-fit.1", "nxc.test-raw@1", self.ENTRIES, align=512)
        again = nxb.rewrite(aligned, {1: b"ONE"})
        self.assertEqual((nxb.alignment(again), [at % 512 for _, at, _, _ in nxb.table(again)]), (512, [0, 0, 0]))


@unittest.skipUnless(codecs, "the codecs need Pillow")
class Codecs(unittest.TestCase):
    def source(self, data, extra=b"", packs=None, doc=None):
        """A recipe source whose view "v" holds data at bank 0 offset 0 and extra (a palette) at bank 1."""
        return codecs.Source(doc or {}, {"v": {0: bytes(data).ljust(16384, b"\0"), 1: bytes(extra).ljust(16384, b"\0")}},
                             packs=packs)

    def span_asset(self, codec, data, params, file=".png"):
        return {"codec": codec, "view": "v", "params": params, "file": "x" + file,
                "spans": [{"bank": 0, "offset": 0, "length": len(data)}]}

    def both_ways(self, key, asset, src, raw=None):
        out = codecs.export(asset, src)
        if key in KNOWN:
            self.assertEqual(content(out), KNOWN[key], f"{key}: not the file the toolkit writes")
        self.assertEqual(codecs.read(asset, src, out), codecs.stored(asset, src) if raw is None else raw, key)
        return out

    def pack_source(self, codec, entry, params, palette=b""):
        data = nxb.write("spectrum-next", "test-game-1985", "test-fit.1", codec, {1: entry})
        at = nxb.find(data, 1)
        params = dict(params, pack="t.nxb", key="0x00000001", offset=at[0], length=at[1], crc32="%08X" % at[2])
        doc = {"packs": [{"file": "t.nxb", "sha256": hashlib.sha256(data).hexdigest(), "size": len(data)}]}
        asset = {"codec": codec, "view": "v", "params": params, "file": "x.png", "spans": [],
                 "requires": [codecs.PACK_ENTRY]}
        return asset, self.source(b"", palette, {"t.nxb": data}, doc)

    def test_the_toolkit_selfcheck(self):
        rnd = random.Random(1988)
        pal = selfcheck_palette(rnd)
        pix = bytes(rnd.randrange(256) for _ in range(320 * 256))
        entry = pal + struct.pack("<10H", *[len(literal(pix[i:i + 8192])) for i in range(0, len(pix), 8192)])
        entry += b"".join(literal(pix[i:i + 8192]) for i in range(0, len(pix), 8192))
        self.both_ways("nxc.layer2-320x256-zx0@1", *self.pack_source("nxc.layer2-320x256-zx0@1", entry, {}))
        tab = bytes(rnd.randrange(256) for _ in range(128))
        self.both_ways("nxc.u16-table@1", self.span_asset("nxc.u16-table@1", tab, {}, ".csv"), self.source(tab))
        pix = bytes(rnd.randrange(256) for _ in range(256 * 128))
        span = {"bank": 1, "offset": 0, "length": 512}
        self.both_ways("nxc.layer2-256x128@1", *self.pack_source("nxc.layer2-256x128@1", pix, {"palette": span}, pal))
        for hi in range(256):
            for lo in (0, 1):
                self.assertEqual(codecs.nine(codecs.next_rgb(hi, lo)), (hi, lo))
        eight = bytes(range(256))
        self.both_ways("nxc.next-palette-8@1", self.span_asset("nxc.next-palette-8@1", eight, {}), self.source(eight))
        scr = bytes(rnd.randrange(256) for _ in range(6912))
        from nxcr_preview import spectrum_screen
        screen = {"codec": "nxc.spectrum-loading-screen@1", "view": "v", "file": "s.png", "spans": [],
                  "params": {"source": "first-original", "offset": 0, "sha256": {"t": hashlib.sha256(scr).hexdigest()}}}
        src = codecs.Source({}, {"v": {}}, first_file=scr, target="t")
        self.assertEqual(codecs.export(screen, src), codecs.png(spectrum_screen(scr)))
        self.assertEqual(codecs.read(screen, src, codecs.export(screen, src)), scr)
        pix = bytes(rnd.randrange(256) for _ in range(256 * 160))
        strips = [literal(pix[i:i + 8192]) for i in range(0, len(pix), 8192)]
        entry = struct.pack("<5H", *map(len, strips)) + b"".join(strips)
        self.both_ways("nxc.layer2-256x160-zx0@1",
                       *self.pack_source("nxc.layer2-256x160-zx0@1", entry, {"palette": span, "fill": 0}, pal))
        mono = bytes(rnd.randrange(256) for _ in range(4 * 40))
        self.both_ways("nxcr.mono@1", self.span_asset("nxcr.mono@1", mono, {"width": 32, "height": 40}),
                       self.source(mono))
        glyphs = "".join(chr(c) for c in range(0x20, 0x5B))
        for codec, data, params in (
                ("nxcr.text@1", b"HELLO WORLD" + b" " * 5, dict(glyphs=glyphs, first=0x20, pad=" ")),
                ("nxcr.text-slot@1", b"AT THE END\xff", dict(glyphs=glyphs, first=0x20, end="terminator", terminator=255))):
            out = self.both_ways(codec, self.span_asset(codec, data, params, ".txt"), self.source(data))
            self.assertEqual(out, data.rstrip(b" \xff") + b"\n")
        raw = bytes(rnd.randrange(256) for _ in range(512))
        lines = bytes(b for _ in range(6) for b in [rnd.randrange(255) for _ in range(rnd.randrange(1, 9))] + [0xFF])
        self.both_ways("nxc.byte-lines@1", self.span_asset("nxc.byte-lines@1", lines, {"terminator": 255, "lines": 6},
                                                           ".txt"), self.source(lines))
        self.both_ways("nxc.next-pattern-bytes@1", self.span_asset("nxc.next-pattern-bytes@1", raw, {}), self.source(raw))
        runs = [dict(w=4, h=2, rows=2, cols=3, x=0, y=0), dict(w=8, h=3, rows=1, cols=1, x=0, y=4)]
        blocks = bytes(rnd.randrange(256) for _ in range(6 * 8 + 24))
        params = dict(width=12, height=7, runs=runs, palettes=[])
        self.both_ways("nxc.indexed-blocks@1", self.span_asset("nxc.indexed-blocks@1", blocks, params),
                       self.source(blocks))
        for key, codec, n, params in (
                ("image-4bpp 32", "nxc.image-4bpp@1", 512 * 21, dict(width=32, height=32)),
                ("image-4bpp 8", "nxc.image-4bpp@1", 32 * 11, dict(width=8, height=8)),
                ("nxc.keep-planes-4bpp@1", "nxc.keep-planes-4bpp@1", None, dict(width=32, rows=[3, 24, 2], per_row=2)),
                ("nxc.tilemap-8bit@1", "nxc.tilemap-8bit@1", 40 * 32, dict(columns=40, rows=32)),
                ("nxc.next-palette-8bit@1", "nxc.next-palette-8bit@1", None, {})):
            if codec == "nxc.keep-planes-4bpp@1":
                data = bytes(rnd.randrange(16) * 17 * (k % 32 < 16) + (k % 32 >= 16) * rnd.choice((0, 15, 240, 255))
                             for k in range(32 * 29))
            elif codec == "nxc.next-palette-8bit@1":
                data = bytes(range(256))
            else:
                data = bytes(rnd.randrange(256) for _ in range(n))
            ext = ".csv" if codec == "nxc.tilemap-8bit@1" else ".png"
            self.both_ways(key, self.span_asset(codec, data, params, ext), self.source(data))

    def test_the_newer_pack_codecs(self):
        """nxc.layer2-256x192-zx0@1 (the toolkit at 5eb212b4) and nxc.nodes-of-yesod-backdrop-zx0@1 (at a4c5982d), on
        the selfcheck's palette and then their own cases."""
        rnd = random.Random(1988)
        pal = selfcheck_palette(rnd)
        pix = bytes(rnd.randrange(256) for _ in range(256 * 192))
        span = {"palette": {"bank": 1, "offset": 0, "length": 512}}
        strips = [literal(pix[k * 8192:(k + 1) * 8192]) for k in range(4)] + [b"", b""]
        entry = b"".join(len(z).to_bytes(2, "little") for z in strips) + b"".join(strips)
        asset, src = self.pack_source("nxc.layer2-256x192-zx0@1", entry, dict(span, fill=7), pal)
        self.assertEqual(Image.open(io.BytesIO(codecs.export(asset, src))).tobytes(),
                         pix[:4 * 8192] + bytes((7,)) * 16384)
        self.assertEqual(codecs.read(asset, src, codecs.export(asset, src)), entry)
        strips = [literal(pix[k * 8192:(k + 1) * 8192]) for k in range(6)]
        entry = b"".join(len(z).to_bytes(2, "little") for z in strips) + b"".join(strips)
        self.both_ways("nxc.layer2-256x192-zx0@1",
                       *self.pack_source("nxc.layer2-256x192-zx0@1", entry, dict(span, fill=0), pal))
        rnd = random.Random(1988)
        selfcheck_palette(rnd)
        for first in (0, 16):
            ny_pal = bytes(rnd.randrange(256) if k % 2 == 0 else rnd.randrange(2) for k in range(32))
            ny_pix = bytes(first + rnd.randrange(16) for _ in range(256 * 192))
            pages = [literal(ny_pix[k * 8192:(k + 1) * 8192]) for k in range(6)]
            head, at = bytearray(ny_pal) + bytes([6]), 63
            for k, z in enumerate(pages):
                head += struct.pack("<BHH", 40 + k, at, len(z))
                at += len(z)
            asset, src = self.pack_source("nxc.nodes-of-yesod-backdrop-zx0@1", bytes(head) + b"".join(pages),
                                          {"first": first})
            self.both_ways(f"ny {first}", asset, src)
            bad = Image.open(io.BytesIO(codecs.export(asset, src)))
            bad.putpalette(bad.getpalette() + [0] * (768 - len(bad.getpalette())))     # an 8-bit PNG, to hold it
            bad.putpixel((0, 0), first + 16)
            out = io.BytesIO()
            bad.save(out, "PNG")
            with self.assertRaisesRegex(ValueError, "palette numbers"):
                codecs.read(asset, src, out.getvalue())

    def test_new_zealand_story_backdrops(self):
        """nxc.nzs-backdrop-zx0@1: a repeating picture (texture and horizon), an edit, and what it refuses."""
        rnd = random.Random(1989)
        for address, rows, cx, cy in ((0x6000, [0, 0, 0], 4, 8), (0x7040, [8, 8, 1], 8, 17)):
            cells = [bytes(rnd.randrange(16) for _ in range(256)) for _ in range(20)]
            unit = [[rnd.choice(cells) for _ in range(cx)] for _ in range(cy)]
            picture = [b"".join(t[16 * y:16 * y + 16] for t in line) for line in unit for y in range(16)]
            layout = dict(address=address, rows=rows, shifts=[[k, k % 2, k & 1] for k in range(4)])
            blob = codecs.nzs_set(picture, layout)
            pal = bytes(rnd.randrange(256) if k % 2 == 0 else rnd.randrange(2) for k in range(128))
            levels = struct.pack("<BBH", 12, 0, 256) + struct.pack("<BBH", 16, 3, 752) + bytes((255, 0, 0, 0)) * 3
            entry = pal + levels + struct.pack("<H", len(blob)) + literal(blob)
            asset, src = self.pack_source("nxc.nzs-backdrop-zx0@1", entry, {"room": len(blob)})
            out = self.both_ways("nzs", asset, src)
            im = Image.open(io.BytesIO(out))
            self.assertEqual(im.size, (16 * cx, 16 * cy + 32))
            self.assertEqual(bytes(im.crop((0, 0, 16 * cx, 16 * cy)).tobytes()), b"".join(picture))
            with self.assertRaisesRegex(ValueError, "room for"):
                codecs.read(dict(asset, params=dict(asset["params"], room=len(blob) - 1)), src, out)
            text = im.text
            for spot, colour, why in (((0, 0), 16, "0 to 15"), (None, None, "chunk")):
                bad, info = im.copy(), PngImagePlugin.PngInfo()
                if spot:
                    bad.putpixel(spot, colour)
                    for k, v in text.items():
                        info.add_text(k, v)
                hold = io.BytesIO()
                bad.save(hold, "PNG", pnginfo=info)
                with self.assertRaisesRegex(ValueError, why):
                    codecs.read(asset, src, hold.getvalue())

    def test_text_slot_keeps_the_bytes_after_its_end(self):
        """spec/NXCR-FORMAT.md, the portable example."""
        for end, start, steps in (("terminator", "01ff7766", (("АБВ", "010203ff"), ("Б", "02ff03ff"))),
                                  ("length-u8", "01007766", (("АБВ", "03010203"), ("Б", "01020203")))):
            params = dict(first=0, glyphs=" АБВ", end=end, terminator=255)
            data = bytes.fromhex(start)
            for text, want in steps:
                asset = self.span_asset("nxcr.text-slot@1", data, params, ".txt")
                data = codecs.read(asset, self.source(data), (text + "\r\n").encode())
                self.assertEqual(data.hex(), want)
            with self.assertRaisesRegex(ValueError, "holds 3"):
                codecs.read(asset, self.source(data), "АБВА\n".encode())

    def test_text_refuses_what_the_game_cannot_show(self):
        params = dict(first=0x20, glyphs="".join(chr(c) for c in range(0x20, 0x5B)), pad=" ")
        data = b"HELLO   "
        asset = self.span_asset("nxcr.text@1", data, params, ".txt")
        for text, why in ((b"hello\n", "font has no"), (b"TOO LONG TEXT\n", "holds 8"), (b"TWO\nLINES\n", "one line"),
                          (b"\xff\n", "UTF-8")):
            with self.assertRaisesRegex(ValueError, why):
                codecs.read(asset, self.source(data), text)
        self.assertEqual(codecs.read(asset, self.source(data), b"HI"), b"HI      ")

    def test_eight_bit_palettes_take_either_swatch(self):
        """nxc.next-palette-8@1 exports as the toolkit runs it (blue's ninth bit the OR of its two bits) and reads
        that or its documented swatch (blue scaled from two bits)."""
        data = bytes(range(256))
        asset = self.span_asset("nxc.next-palette-8@1", data, {})
        documented = codecs.swatches([((v >> 5) * 255 // 7, ((v >> 2) & 7) * 255 // 7, (v & 3) * 255 // 3) for v in data])
        self.assertEqual(codecs.read(asset, self.source(data), documented), data)
        with self.assertRaises(ValueError):
            codecs.read(dict(asset, codec="nxc.next-palette-8bit@1"), self.source(data), documented)

    def test_a_pack_entry_must_be_the_one_the_recipe_records(self):
        asset, src = self.pack_source("nxc.layer2-256x128@1", bytes(256 * 128), {"palette": {"bank": 1, "offset": 0,
                                                                                            "length": 512}})
        self.assertEqual(len(codecs.stored(asset, src)), 256 * 128)
        moved = dict(asset, params=dict(asset["params"], crc32="00000000"))
        with self.assertRaisesRegex(ValueError, "differs from the pack"):
            codecs.stored(moved, src)
        with self.assertRaisesRegex(ValueError, "beside the patch"):
            codecs.stored(asset, codecs.Source(src.doc, {"v": {}}, packs={}))
        bad = codecs.pack_records(src.doc, {"t.nxb": src.packs["t.nxb"] + b"\0"})
        self.assertEqual(bad, {"t.nxb": "wrong length"})

    def blocks8(self):
        """A pack with a palette (key kind 2) and a 24 x 16 picture of two 8 x 8 blocks, as Green Beret keeps them."""
        colours = [(255, 0, 0), (0, 255, 0), (0, 0, 255)]
        blk = bytes([1] * 64 + [2] * 64)
        cells = b"".join(n.to_bytes(2, "little") for n in (0, 1, 1, 0, 0, 0))        # column by column
        streams = [literal(blk), literal(cells)]
        picture = bytes([2]) + (3).to_bytes(2, "little") + bytes([1, 1]) + struct.pack("<2H", *map(len, streams))
        picture += b"".join(streams)
        data = nxb.write("spectrum-next", "test-game-1985", "test-fit.1", "nxc.layer2-blocks8-zx0@1",
                         {1: picture, 0x20000: codecs.gb_palette_entry(colours)})
        doc = {"packs": [{"file": "t.nxb"}], "assets": {}}
        for aid, key, params in (("pal", 0x20000, {}), ("stage", 1, {"palette": "pal", "width": 24, "height": 16})):
            at = nxb.find(data, key)
            doc["assets"][aid] = {"codec": "nxc.layer2-blocks8-zx0@1", "view": "v", "file": aid + ".png", "spans": [],
                                  "params": dict(params, pack="t.nxb", key="0x%08X" % key, offset=at[0],
                                                 length=at[1], crc32="%08X" % at[2])}
        return doc, codecs.Source(doc, {"v": {}}, packs={"t.nxb": data}), colours

    def test_blocks8_both_ways(self):
        doc, src, colours = self.blocks8()
        pal, stage = doc["assets"]["pal"], doc["assets"]["stage"]
        strip = codecs.export(pal, src)
        self.assertEqual(codecs.read(pal, src, strip), codecs.stored(pal, src))
        im = Image.open(io.BytesIO(codecs.export(stage, src)))
        self.assertEqual((im.size, im.getpixel((0, 0)), im.getpixel((0, 8)), im.getpixel((8, 0))),
                         ((24, 16), colours[0], colours[1], colours[1]))
        self.assertEqual(codecs.read(stage, src, codecs.export(stage, src)), codecs.stored(stage, src))
        im = im.convert("RGB")
        im.putpixel((20, 3), (0, 0, 255))
        out = io.BytesIO()
        im.save(out, "PNG")
        if ZX0:
            rows, cols, blks, maps = codecs.gb_decode(codecs.read(stage, src, out.getvalue()))
            self.assertEqual((rows, cols, len(b"".join(blks)) // 64), (2, 3, 3))
        im.putpixel((21, 3), (1, 2, 3))
        out = io.BytesIO()
        im.save(out, "PNG")
        with self.assertRaisesRegex(ValueError, "palette does not have"):
            codecs.read(stage, src, out.getvalue())
        recoloured = Image.open(io.BytesIO(strip)).convert("RGB")
        recoloured.paste((255, 255, 0), (0, 0, 8, 8))
        out = io.BytesIO()
        recoloured.save(out, "PNG")
        new = codecs.read(pal, src, out.getvalue())
        self.assertEqual(codecs.gb_colours(new), [(255, 255, 0)] + colours[1:])

    @unittest.skipUnless(ZX0, "set NXC_ZX0_DIR to repack an edited picture")
    def test_an_edited_picture_repacks(self):
        pal = bytes(512)
        pix = bytes(320 * 256)
        streams = [literal(pix[i:i + 8192]) for i in range(0, len(pix), 8192)]
        entry = pal + struct.pack("<10H", *map(len, streams)) + b"".join(streams)
        asset, src = self.pack_source("nxc.layer2-320x256-zx0@1", entry, {})
        im = Image.open(io.BytesIO(codecs.export(asset, src)))
        im.putpixel((5, 7), 3)
        out = io.BytesIO()
        im.save(out, "PNG", pnginfo=codecs.PngImagePlugin.PngInfo())
        new = codecs.read(asset, src, out.getvalue())
        pixels, palette = codecs.l2_320_decode(new)
        self.assertEqual((pixels[5 * 256 + 7], sum(pixels), palette), (3, 3, pal))
        self.assertLess(len(new), len(entry))


if __name__ == "__main__":
    unittest.main()
