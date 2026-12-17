"""Every recipe codec both ways: an asset's stored bytes as the file a contributor edits, and that file back.

A recipe (.nxcr) lists what a patch (.nxc) and its scenery pack (.nxb) add, each asset with a codec. Export turns what
the asset holds (its spans in the reconstructed view, or its pack entry) into a PNG, CSV or text file; read turns such a
file back into what the asset holds. Read back unchanged, every codec gives exactly what it exported from: a pack
entry keeps its own bytes (its compressed streams included) whenever the picture it decodes to is the same.

The codecs the nexclash toolkit writes keep its file layouts (bleughb/nexclash, nexclash/recipe_codecs.py and the
games' modules), so either side reads what the other exports. spec/NXCR-CATALOGUE-CODECS.md defines them.

    CODECS[codec_id]           .kind: "span", "pack", "trainers" or "screen"; .ext: the file's extension
    export(asset, src)         -> the file's bytes
    stored(asset, src)         -> what the asset holds now: bytes, or a trainer list
    read(asset, src, data, done={})
                               -> what the asset holds once the file's bytes are read back; done: what the assets it
                                  depends on hold after this import (their ids), for a picture read through its palette
"""
import csv
import io
import json
import struct
import tempfile
from pathlib import Path

import nxb
import nxc
from nxcr_preview import digest, preview_image, read_spans, slot_text
from PIL import Image, PngImagePlugin

PACK_ENTRY = "nxcr.pack-entry@1"
CAPABILITIES = {PACK_ENTRY}           # the asset requirements these tools meet
PALETTE_CHUNK = "nxc-next-palette"    # a PNG text chunk: the palette's own bytes in hex


# ---------------------------------------------------------------------------------------------------- the inputs

class Source:
    """What a recipe's assets are read from. banks: {view id: {bank: bytes}} (or a callable view -> banks); packs:
    {pack file name: its bytes}, checked against the recipe (pack_records); nex: a callable view -> the bare .nex, for a
    loading screen kept in the patch; first_file: the first original file; target: the matched target's id."""

    def __init__(self, doc, banks, patch=None, packs=None, nex=None, first_file=b"", target=None):
        self.doc, self._banks, self.patch = doc, banks, patch
        self.packs, self._nex, self.first_file, self.target = packs or {}, nex, first_file, target
        self.every = every(doc)

    def banks(self, view):
        return self._banks(view) if callable(self._banks) else self._banks[view]

    def nex(self, view):
        if self._nex is None:
            raise ValueError("This export needs the reconstructed .nex.")
        return self._nex(view)

    def span(self, view, span):
        return read_spans(self.banks(view), [span])

    def spans(self, asset):
        return read_spans(self.banks(asset["view"]), asset["spans"])

    def entry(self, asset):
        """The asset's pack entry, from the pack beside the patch: the pack, the entry's place and its CRC as the recipe
        records them."""
        p = asset["params"]
        name = p.get("pack")
        record = next((r for r in self.doc.get("packs") or () if r.get("file") == name), None)
        if record is None:
            raise ValueError(f"The recipe lists no pack called {name!r}.")
        data = self.packs.get(name)
        if data is None:
            raise ValueError(f"Put {name} beside the patch: this asset is one of its entries.")
        k = int(p["key"], 16)
        at = nxb.find(data, k)
        if at is None or (at[0], at[1], "%08X" % at[2]) != (p["offset"], p["length"], p["crc32"].upper()):
            raise ValueError(f"{name} differs from the pack the recipe describes at entry {p['key']}.")
        raw = nxb.entry(data, k)
        if raw is None:
            raise ValueError(f"Entry {p['key']} of {name} fails its CRC-32.")
        return raw


def every(doc):
    """All a recipe's assets: assets, then pending_assets (assets a writer kept apart until the tools read them)."""
    out = dict(doc.get("assets") or {})
    for key, item in (doc.get("pending_assets") or {}).items():
        if key in out:
            raise ValueError(f"Asset {key} is listed twice.")
        out[key] = item
    return out


def pack_records(doc, packs):
    """Check every pack the recipe lists that is present: the whole file's SHA-256 and size, its header against the
    record, and everything a tool checks (nxb.tool_check). -> {file name: reason} for the packs refused."""
    bad = {}
    for record in doc.get("packs") or ():
        data = packs.get(record["file"])
        if data is None:
            continue
        why = nxb.tool_check(data, nxb.NEXT, record.get("game_id"), record.get("fits"),
                             [record["codec"]] if record.get("codec") else None, record.get("sha256"))
        if not why and record.get("size") not in (None, len(data)):
            why = "size"
        if why:
            bad[record["file"]] = why
    return bad


# ---------------------------------------------------------------------------------------------------- helpers

def png(im, text=None):
    info = None
    if text:
        info = PngImagePlugin.PngInfo()
        for k, v in text.items():
            info.add_text(k, v)
    out = io.BytesIO()
    im.save(out, "PNG", pnginfo=info)
    return out.getvalue()


def open_png(data):
    try:
        im = Image.open(io.BytesIO(data), formats=["PNG"])
        im.load()
    except Exception as exc:
        raise ValueError("Use a PNG file.") from exc
    return im


def csv_rows(data):
    try:
        return list(csv.reader(io.StringIO(data.decode("utf-8-sig"), newline="")))
    except UnicodeDecodeError as exc:
        raise ValueError("Use a UTF-8 CSV file.") from exc


def csv_text(rows, terminator="\n"):
    out = io.StringIO(newline="")
    csv.writer(out, lineterminator=terminator).writerows(rows)
    return out.getvalue().encode("utf-8")


def next_rgb(hi, lo=0):
    """Two Next palette bytes -> (r, g, b), each three-bit channel scaled with integer division."""
    c = hi << 1 | (lo & 1)
    return tuple(((c >> s) & 7) * 255 // 7 for s in (6, 3, 0))


def nine(rgb):
    """(r, g, b) at 8 bits -> the two Next palette bytes, each channel rounded to its three bits."""
    r, g, b = (round(v * 7 / 255) for v in rgb[:3])
    return r << 5 | g << 2 | b >> 1, b & 1


def palette_of(data):
    """512 Layer 2 palette bytes (the priority bit allowed) -> 768 PNG palette values."""
    return [v for i in range(len(data) // 2) for v in next_rgb(data[2 * i], data[2 * i + 1])]


def swatches(colours):
    """[(r, g, b)] -> an RGB PNG: 16 a row, 8 x 8 pixels each, unused cells black."""
    count = len(colours)
    im = Image.new("RGB", (16, (count + 15) // 16))
    for i, c in enumerate(colours):
        im.putpixel((i % 16, i // 16), tuple(c))
    return png(im.resize((im.width * 8, im.height * 8), Image.Resampling.NEAREST))


def swatch_colours(data, count):
    """The swatch grid's colours, each one colour over its 8 x 8 square."""
    im = open_png(data).convert("RGB")
    if im.size != (128, 8 * ((count + 15) // 16)):
        raise ValueError(f"Use the exported RGB PNG of {count} colours, 128 x {8 * ((count + 15) // 16)}.")
    out = []
    for i in range(count):
        x, y = 8 * (i % 16), 8 * (i // 16)
        c = im.getpixel((x, y))
        if any(im.getpixel((x + dx, y + dy)) != c for dx in range(8) for dy in range(8)):
            raise ValueError(f"Colour {i} is not one colour over its 8 x 8 square.")
        out.append(c)
    return out


def indexed(data, size, what="the exported indexed PNG"):
    im = open_png(data)
    if im.mode != "P" or im.size != size:
        raise ValueError(f"Use {what}: {size[0]} x {size[1]}, indexed colour.")
    return im


def zx0(data):
    """A ZX0 stream that unpacks to data, checked."""
    out = nxc.zx0(bytes(data))
    if nxc.unzx0(out, max(len(data), 1)) != bytes(data):
        raise ValueError("The ZX0 compressor did not give the data back.")
    return out


def window(at, n, what):
    """A stream a reader maps two 8K pages to read: it must end within the page after the one it starts in."""
    if n < 1 or at % 8192 + n > 16384:
        raise ValueError(f"{what}: a stream of {n} bytes at {at} runs past the reader's two-page window.")


class Codec:
    def __init__(self, ext, kind, export, read, stored=None):
        self.ext, self.kind, self._export, self._read = ext, kind, export, read
        self._stored = stored or (lambda a, src: src.entry(a) if kind == "pack" else src.spans(a))

    def export(self, a, src):
        return self._export(a, src, self._stored(a, src))

    def stored(self, a, src):
        return self._stored(a, src)

    @property
    def reads(self):
        return self._read is not None

    def read(self, a, src, data, done=None):
        return self._read(a, src, data, self._stored(a, src), done or {})


# ---------------------------------------------------------------------------------------------------- core formats

def preview_export(a, src, raw):
    """The file nxcr_preview has always written for a catalogue codec."""
    nex = None
    if a["codec"] == "nxc.spectrum-loading-screen@1" and a["params"]["source"] == "nex-ula":
        nex = src.nex(a["view"])
    return png(preview_image(a, src.banks(a["view"]), nex, src.first_file, src.target))


def preview_file(a, src, raw):
    """A catalogue codec only nxcr_preview writes (music as AY register frames, a whole scenery sheet)."""
    import nxcr_preview
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / ("export" + Path(a["file"]).suffix)
        nxcr_preview.export(a, src.banks(a["view"]), None, src.first_file, src.target, out, src.patch)
        return out.read_bytes()


def mono_read(a, src, data, raw, done):
    p = a["params"]
    im = open_png(data)
    if im.size != (p["width"], p["height"]):
        raise ValueError(f"Use the exported dimensions of {p['width']} x {p['height']} pixels.")
    rgba = im.convert("RGBA")
    colours = rgba.getcolors(maxcolors=2)
    if colours is None or any(c not in ((0, 0, 0, 255), (255, 255, 255, 255)) for _, c in colours):
        raise ValueError("Use opaque black and white pixels only.")
    return rgba.convert("1", dither=Image.Dither.NONE).tobytes()


def text_export(a, src, raw):
    return (slot_text(a["codec"], a["params"], raw) + "\n").encode("utf-8")


def text_read(a, src, data, raw, done):
    """spec/NXCR-FORMAT.md: UTF-8 with zero or one final LF or CRLF, through the glyph map; a slot's unused bytes after
    the new end kept."""
    p = a["params"]
    slot_text(a["codec"], p, raw)                           # the glyph map, and the record there now, must be valid
    glyphs, first = p["glyphs"], p["first"]
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("Use UTF-8 text.") from exc
    for end in ("\r\n", "\n"):
        if text.endswith(end):
            text = text[:-len(end)]
            break
    if "\n" in text or "\r" in text:
        raise ValueError("Keep the text on one line.")
    missing = "".join(sorted({ch for ch in text if ch not in glyphs}))
    if missing:
        raise ValueError(f"The game's font has no {missing!r}: use the characters {glyphs!r}.")
    body = bytes(first + glyphs.index(ch) for ch in text)
    if a["codec"] == "nxcr.text@1":
        if len(body) > len(raw):
            raise ValueError(f"The text is {len(body)} characters: its slot holds {len(raw)}.")
        return body + bytes((first + glyphs.index(p["pad"]),)) * (len(raw) - len(body))
    room = min(len(raw) - 1, 255) if p["end"] == "length-u8" else len(raw) - 1
    if len(body) > room:
        raise ValueError(f"The text needs {len(body)} bytes: its slot holds {room}.")
    new = body + bytes((p["terminator"],)) if p["end"] == "terminator" else bytes((len(body),)) + body
    return new + raw[len(new):]


# ---------------------------------------------------------------------------------------------------- catalogue codecs

def screen_stored(a, src):
    p = a["params"]
    if p["source"] == "nex-ula":
        nex = src.nex(a["view"])
        if nex[10] != 2:
            raise ValueError("Invalid loading picture locator")
        raw = nxc.nex_screen(nex)
    elif p["source"] == "first-original" and p["offset"] >= 0:
        raw = src.first_file[p["offset"]:p["offset"] + 6912]
    else:
        raise ValueError("Invalid loading picture locator")
    if src.target is not None and digest(raw) != p["sha256"][src.target]:
        raise ValueError("Loading screen differs from the verified release")
    return bytes(raw)


def screen_cell(scr, cx, cy):
    attr = scr[6144 + cy * 32 + cx]
    ink, paper, bright = attr & 7, (attr >> 3) & 7, (attr >> 3) & 8
    out = []
    for y in range(cy * 8, cy * 8 + 8):
        byte = scr[(y // 64) * 2048 + (y % 8) * 256 + (y % 64 // 8) * 32 + cx]
        out += [bright + (ink if byte & (128 >> b) else paper) for b in range(8)]
    return out


def screen_read(a, src, data, original, done):
    """A cell that shows what the screen shows now keeps its bytes; a changed one gets paper = its top left pixel's
    colour, ink = its other one (two colours a cell, one brightness)."""
    px = indexed(data, (256, 192)).tobytes()
    if max(px) > 15:
        raise ValueError("Use the 16 Spectrum colours, palette indices 0 to 15.")
    out = bytearray(original)
    for cy in range(24):
        for cx in range(32):
            cell = [px[(cy * 8 + y) * 256 + cx * 8 + x] for y in range(8) for x in range(8)]
            if cell == screen_cell(original, cx, cy):
                continue
            colours = sorted(set(cell), key=cell.index)
            paper = colours[0]
            ink = colours[1] if len(colours) > 1 else paper
            if len(colours) > 2 or (paper & 8) != (ink & 8) and paper & 7 and ink & 7:
                raise ValueError(f"Cell ({cx}, {cy}) has more than a Spectrum cell can show.")
            out[6144 + cy * 32 + cx] = ((paper | ink) & 8) << 3 | (paper & 7) << 3 | (ink & 7)
            for y in range(8):
                row = cy * 8 + y
                byte = 0
                for x in range(8):
                    if cell[y * 8 + x] == ink and ink != paper:
                        byte |= 128 >> x
                out[(row // 64) * 2048 + (row % 8) * 256 + (row % 64 // 8) * 32 + cx] = byte
    return bytes(out)


def trainers_stored(a, src):
    return [(name, [tuple(p) for p in pokes]) for _, name, pokes in nxc.trainers(src.patch)]


def trainers_read(a, src, data, current, done):
    rows = csv_rows(data)
    if not rows or rows[0] != ["trainer", "name", "poke", "bank", "offset", "value"]:
        raise ValueError("Keep the trainer table's heading: trainer, name, poke, bank, offset, value.")
    out = []
    for row in rows[1:]:
        if len(row) != 6:
            raise ValueError(f"Each row has six values: {row}")
        n, name, k, bank, offset, value = row
        n, k = int(n), int(k)
        if n == len(out) + 1 and k == 1:
            out.append((name, []))
        elif not out or n != len(out) or k != len(out[-1][1]) + 1 or name != out[-1][0]:
            raise ValueError(f"Rows out of order at trainer {n}, POKE {k}.")
        bank, offset, value = int(bank), int(offset), int(value)
        if not (0 <= bank < 112 and 0 <= offset < nxc.BANK and 0 <= value <= 255):
            raise ValueError(f"Trainer {n}, POKE {k}: a bank 0-111, an offset 0-16383 and a value 0-255.")
        out[-1][1].append((bank, offset, value))
    return out


def pattern_bytes_read(a, src, data, raw, done):
    im = open_png(data)
    if im.mode not in ("P", "L") or im.size != (16, len(raw) // 16) or len(raw) % 16:
        raise ValueError(f"Use the exported PNG, 16 x {len(raw) // 16}, a byte a pixel.")
    return im.tobytes()


def patterns_4bpp_read(a, src, data, raw, done):
    if len(raw) % 128:
        raise ValueError("4-bit patterns are 128 bytes each.")
    px = indexed(data, (16, len(raw) // 8)).tobytes()
    if max(px) > 15:
        raise ValueError("A 4-bit pattern uses palette indices 0 to 15.")
    return bytes(px[i] << 4 | px[i + 1] for i in range(0, len(px), 2))


def palette_read(a, src, data, raw, done):
    if len(raw) % 2:
        raise ValueError("Next colours are two bytes each.")
    return b"".join(bytes(nine(c)) for c in swatch_colours(data, len(raw) // 2))


def ula_plus(v):
    return ((v >> 2) & 7) * 255 // 7, (v >> 5) * 255 // 7, (v & 3) * 255 // 3


def ula_plus_read(a, src, data, raw, done):
    back = {ula_plus(v): v for v in range(256)}
    out = bytearray()
    for i, c in enumerate(swatch_colours(data, len(raw))):
        if c not in back:
            raise ValueError(f"Colour {i} is not one of the 256 ULA+ colours.")
        out.append(back[c])
    return bytes(out)


def blue3(v):
    """An 8-bit Next colour's ninth bit as the Next makes it: the OR of its two blue bits."""
    return (v | v >> 1) & 1


def palette8_export(a, src, data):
    return swatches([next_rgb(v, blue3(v)) for v in data])


def palette8_read(a, src, data, raw, done):
    """Each swatch rounded to the Next's nine bits, which an 8-bit write must give (its ninth bit the OR of the blue
    bits). nxc.next-palette-8@1 also takes the swatch its own definition gives (blue scaled from two bits)."""
    loose = {}
    if a["codec"] == "nxc.next-palette-8@1":
        loose = {((v >> 5) * 255 // 7, ((v >> 2) & 7) * 255 // 7, (v & 3) * 255 // 3): v for v in range(256)}
    out = bytearray()
    for i, c in enumerate(swatch_colours(data, len(raw))):
        hi, lo = nine(c)
        if lo != blue3(hi):
            if tuple(c) not in loose:
                raise ValueError(f"Colour {i} is not one an 8-bit palette write gives.")
            hi = loose[tuple(c)]
        out.append(hi)
    return bytes(out)


def block_layout(p, size):
    """[(source index, x, y, w, h)] of every block the runs place, as the export reads them, and the units they
    consume (tail included)."""
    out, offset = [], 0
    width, height = p["width"], p["height"]
    for run in p["runs"]:
        offset += run.get("skip", 0)
        w, h = run["w"], run["h"]
        for row in range(run["rows"]):
            for col in range(run["cols"]):
                x = run.get("x", 0) + col * run.get("dx", w)
                y = run.get("y", 0) + row * run.get("dy", h)
                if not (0 <= x <= width - w and 0 <= y <= height - h):
                    raise ValueError("Block would extend past the image")
                out.append((offset, x, y, w, h))
                offset += run.get("stride", w * h)
    if offset + p.get("tail", 0) != size:
        raise ValueError("Indexed block layout does not consume its spans")
    return out


def blocks_unpacked(p, data):
    """The asset's bytes as the indices the runs read: each zx0 page unpacked, packed nibbles expanded."""
    if "zx0_lengths" in p:
        pieces, at = [], 0
        for size in p["zx0_lengths"]:
            block = nxc.unzx0(data[at:at + size], limit=8192)
            if len(block) != 8192:
                raise ValueError("Expected one complete 8K display page")
            pieces.append(block)
            at += size
        if at != len(data):
            raise ValueError("Compressed page lengths disagree with the spans")
        data = b"".join(pieces)
    if p.get("packed_nibbles"):
        data = bytes(n for byte in data for n in (byte >> 4, byte & 15))
    return data


def indexed_blocks_read(a, src, data, raw, done):
    """The indices the runs show, written over what the asset holds now (the bytes a layout skips stay as they are).
    Pages packed with zx0 read back unchanged only: their packed lengths are fixed in the patch."""
    p = a["params"]
    current = blocks_unpacked(p, raw)
    px = indexed(data, (p["width"], p["height"])).tobytes()
    out = bytearray(current)
    owner = {}
    for at, x, y, w, h in block_layout(p, len(current)):
        for row in range(h):
            for col in range(w):
                place, value = at + row * w + col, px[(y + row) * p["width"] + x + col]
                if owner.get(place, value) != value:
                    raise ValueError("Two blocks that share their bytes are painted differently.")
                owner[place] = out[place] = value
    if bytes(out) == current:
        return raw
    if p.get("packed_nibbles"):
        if max(out, default=0) > 15:
            raise ValueError("This sheet uses palette indices 0 to 15.")
        out = bytes(out[i] << 4 | out[i + 1] for i in range(0, len(out), 2))
    if "zx0_lengths" in p:
        raise ValueError("This picture's pages are packed at fixed lengths in the patch: change it in its build.")
    return bytes(out)


def nzs_tiles_export(a, src, raw):
    """As the Workbench has always drawn the sheet (catalogue_editor): each colour's ninth bit its second byte's low bit."""
    p = a["params"]
    if not raw or len(raw) % 128:
        raise ValueError("Invalid NZS tile sheet")
    cols = src.span(a["view"], {"bank": p["palette_bank"], "offset": p["palette_offset"], "length": 32})
    im = Image.new("P", (16, len(raw) // 8))
    im.putpalette([v for i in range(16) for v in next_rgb(cols[2 * i], cols[2 * i + 1])])
    px = bytearray(16 * (len(raw) // 8))
    for i, value in enumerate(raw):
        tile, local = divmod(i, 128)
        x, pair = divmod(local, 8)
        y = tile * 16 + pair * 2
        px[y * 16 + x], px[(y + 1) * 16 + x] = value >> 4, value & 15
    im.frombytes(bytes(px))
    return png(im)


def nzs_tiles_read(a, src, data, raw, done):
    """16 x 16 tiles of 4-bit pixels stored by column, two rows a byte (catalogue_editor reads the same)."""
    if not raw or len(raw) % 128:
        raise ValueError("Invalid NZS tile sheet")
    px = indexed(data, (16, len(raw) // 8)).tobytes()
    if max(px) > 15:
        raise ValueError("Use the exported indexed PNG and palette indices 0 to 15.")
    return bytes(px[(top + y) * 16 + x] << 4 | px[(top + y + 1) * 16 + x]
                 for top in range(0, len(px) // 16, 16) for x in range(16) for y in range(0, 16, 2))


# ---------------------------------------------------------------------------------------------------- tables and sheets

def u16_export(a, src, data):
    if len(data) % 2:
        raise ValueError("A table of 16-bit values has an even length.")
    return csv_text([["index", "value"]] + [[i // 2, data[i] | data[i + 1] << 8] for i in range(0, len(data), 2)])


def u16_read(a, src, data, raw, done):
    rows = csv_rows(data)
    if not rows or rows[0] != ["index", "value"] or len(rows) - 1 != len(raw) // 2:
        raise ValueError(f"Keep the table of {len(raw) // 2} values with its heading: index, value.")
    out = bytearray()
    for n, row in enumerate(rows[1:]):
        if len(row) != 2 or int(row[0]) != n or not 0 <= int(row[1]) <= 0xFFFF:
            raise ValueError(f"Row {n + 1}: its index {n} and a value 0 to 65535.")
        out += int(row[1]).to_bytes(2, "little")
    return bytes(out)


def byte_lines_export(a, src, data):
    terminator = a["params"]["terminator"]
    lines, cur = [], []
    for b in data:
        cur.append("%02X" % b)
        if b == terminator:
            lines.append(" ".join(cur))
            cur = []
    if cur:
        raise ValueError("The last record has no terminator.")
    return ("\n".join(lines) + "\n").encode("utf-8")


def byte_lines_read(a, src, data, raw, done):
    p = a["params"]
    try:
        lines = [line.split() for line in data.decode("utf-8-sig").splitlines() if line.strip()]
    except UnicodeDecodeError as exc:
        raise ValueError("Use UTF-8 text.") from exc
    if len(lines) != p["lines"]:
        raise ValueError(f"Keep {p['lines']} lines, a record each: there are {len(lines)}.")
    out = bytearray()
    for n, line in enumerate(lines, 1):
        try:
            rec = bytes(int(x, 16) for x in line)
        except ValueError as exc:
            raise ValueError(f"Line {n}: bytes as two hex digits, apart.") from exc
        if not rec or rec[-1] != p["terminator"] or p["terminator"] in rec[:-1]:
            raise ValueError(f"Line {n} must end with its terminator {p['terminator']:02X}, once.")
        out += rec
    if len(out) != len(raw):
        raise ValueError(f"The lines are {len(out)} bytes: the span holds {len(raw)}.")
    return bytes(out)


PAD = 255                                  # a sheet's pixels outside its images


def sheet_palette(colours, keep=False):
    pal = [0] * 768
    for i in range(16):
        c = colours[i] if colours and i < len(colours) else None
        pal[3 * i:3 * i + 3] = [int(c[1:][k:k + 2], 16) for k in (0, 2, 4)] if c else [i * 17] * 3
    if keep:
        for i in range(16, 32):
            pal[3 * i:3 * i + 3] = [255, 0, 255]
    pal[3 * PAD:3 * PAD + 3] = [128, 128, 128]
    return pal


def sheet(cells, cw, ch, per_row, colours, keep=False):
    per_row = max(1, min(per_row, len(cells)))
    height = ch * ((len(cells) + per_row - 1) // per_row)
    px = bytearray([PAD]) * (cw * per_row * height)
    for n, rows in enumerate(cells):
        x0, y0 = cw * (n % per_row), ch * (n // per_row)
        for y, row in enumerate(rows):
            at = (y0 + y) * cw * per_row + x0
            px[at:at + len(row)] = bytes(row)
    im = Image.frombytes("P", (cw * per_row, height), bytes(px))
    im.putpalette(sheet_palette(colours, keep))
    return png(im)


def unsheet(data, sizes, cw, ch, per_row, top):
    per_row = max(1, min(per_row, len(sizes)))
    width, height = cw * per_row, ch * ((len(sizes) + per_row - 1) // per_row)
    px = bytearray(indexed(data, (width, height)).tobytes())
    cells = []
    for n, (w, h) in enumerate(sizes):
        x0, y0 = cw * (n % per_row), ch * (n // per_row)
        rows = []
        for y in range(h):
            at = (y0 + y) * width + x0
            row = bytes(px[at:at + w])
            if max(row) > top:
                raise ValueError(f"Image {n}, line {y}: a palette index above {top}.")
            rows.append(row)
            px[at:at + w] = bytes([PAD]) * w
        cells.append(rows)
    if any(v != PAD for v in px):
        raise ValueError(f"Keep the pixels outside the images at palette index {PAD}.")
    return cells


def image4_export(a, src, data):
    p = a["params"]
    width, height = p["width"], p["height"]
    size = width * height // 2
    if width % 2 or not data or len(data) % size:
        raise ValueError(f"4-bit images of {width} x {height} are {size} bytes each.")
    cells = [[bytes(v for b in data[n * size + y * width // 2:n * size + (y + 1) * width // 2] for v in (b >> 4, b & 15))
              for y in range(height)] for n in range(len(data) // size)]
    return sheet(cells, width, height, p.get("per_row", 16), p.get("colours"))


def image4_read(a, src, data, raw, done):
    p = a["params"]
    width, height = p["width"], p["height"]
    size = width * height // 2
    if width % 2 or not raw or len(raw) % size:
        raise ValueError(f"4-bit images of {width} x {height} are {size} bytes each.")
    cells = unsheet(data, [(width, height)] * (len(raw) // size), width, height, p.get("per_row", 16), 15)
    return bytes(row[x] << 4 | row[x + 1] for rows in cells for row in rows for x in range(0, width, 2))


def keep_planes_export(a, src, data):
    p = a["params"]
    width, rows = p["width"], p["rows"]
    if width % 2 or len(data) != width * sum(rows):
        raise ValueError(f"Keep planes of {sum(rows)} lines are {width * sum(rows)} bytes.")
    cells, at, half = [], 0, width // 2
    for n in rows:
        lines = []
        for _ in range(n):
            colour, mask = data[at:at + half], data[at + half:at + width]
            at += width
            line = []
            for x in range(width):
                c = colour[x // 2] >> 4 if not x & 1 else colour[x // 2] & 15
                m = mask[x // 2] >> 4 if not x & 1 else mask[x // 2] & 15
                if m not in (0, 15):
                    raise ValueError(f"A keep mask nibble is 0 or 15, not {m}.")
                line.append(c if m == 0 else 16 + c)
            lines.append(bytes(line))
        cells.append(lines)
    return sheet(cells, width, max(rows), p.get("per_row", 16), p.get("colours"), keep=True)


def keep_planes_read(a, src, data, raw, done):
    p = a["params"]
    width, rows = p["width"], p["rows"]
    if width % 2 or len(raw) != width * sum(rows):
        raise ValueError(f"Keep planes of {sum(rows)} lines are {width * sum(rows)} bytes.")
    out = bytearray()
    for lines in unsheet(data, [(width, n) for n in rows], width, max(rows), p.get("per_row", 16), 31):
        for line in lines:
            out += bytes((line[x] & 15) << 4 | line[x + 1] & 15 for x in range(0, width, 2))
            out += bytes((15 if line[x] & 16 else 0) << 4 | (15 if line[x + 1] & 16 else 0) for x in range(0, width, 2))
    return bytes(out)


def tilemap8_export(a, src, data):
    columns, rows = a["params"]["columns"], a["params"]["rows"]
    if len(data) != columns * rows:
        raise ValueError(f"A map of {columns} x {rows} is {columns * rows} bytes.")
    return csv_text([list(data[y * columns:(y + 1) * columns]) for y in range(rows)])


def tilemap8_read(a, src, data, raw, done):
    columns, rows = a["params"]["columns"], a["params"]["rows"]
    lines = csv_rows(data)
    if len(raw) != columns * rows or len(lines) != rows or any(len(r) != columns for r in lines):
        raise ValueError(f"Keep the map's {rows} rows of {columns} tile numbers.")
    try:
        out = bytes(int(v) for r in lines for v in r)
    except ValueError as exc:
        raise ValueError("A tile number is 0 to 255.") from exc
    return out


# ---------------------------------------------------------------------------------------------------- pack entries

def l2_320_decode(entry):
    """nxc.layer2-320x256-zx0@1 -> (81,920 pixels a column at a time, 512 palette bytes)."""
    if len(entry) < 532:
        raise ValueError("A 320 x 256 entry starts with its palette and ten lengths.")
    at, pixels = 532, bytearray()
    for n in struct.unpack_from("<10H", entry, 512):
        window(at, n, "A 320 x 256 entry")
        page = nxc.unzx0(bytes(entry[at:at + n]), 8192)
        if len(page) != 8192:
            raise ValueError("A stream of a 320 x 256 entry does not give 8K.")
        pixels += page
        at += n
    if at != len(entry):
        raise ValueError("The lengths of a 320 x 256 entry do not add up to it.")
    return bytes(pixels), bytes(entry[:512])


def l2_320_export(a, src, entry):
    pixels, palette = l2_320_decode(entry)
    im = Image.frombytes("P", (320, 256), bytes(pixels[x * 256 + y] for y in range(256) for x in range(320)))
    im.putpalette(palette_of(palette))
    return png(im, {PALETTE_CHUNK: palette.hex()})


def chunk_palette(im, size):
    """The PNG's palette bytes, as many as size: an index whose RGB is the chunk's keeps the chunk's two bytes (the
    priority bit too); a changed one gets its RGB at nine bits and the chunk's priority bit."""
    rgb = (im.getpalette() or []) + [0] * 768
    try:
        kept = bytes.fromhex(im.text.get(PALETTE_CHUNK, ""))
    except ValueError:
        kept = b""
    kept = kept if len(kept) == size else bytes(size)
    out = bytearray()
    for i in range(size // 2):
        colour = tuple(rgb[3 * i:3 * i + 3])
        hi, lo = kept[2 * i], kept[2 * i + 1]
        if next_rgb(hi, lo) != colour:
            hi, lo = nine(colour)[0], nine(colour)[1] | (kept[2 * i + 1] & 0x80)
        out += bytes((hi, lo))
    return bytes(out)


def l2_320_read(a, src, data, entry, done):
    im = indexed(data, (320, 256))
    rows = im.tobytes()
    palette = chunk_palette(im, 512)
    pixels = bytes(rows[y * 320 + x] for x in range(320) for y in range(256))
    if (pixels, palette) == l2_320_decode(entry):
        return entry
    streams = [zx0(pixels[i:i + 8192]) for i in range(0, len(pixels), 8192)]
    out = palette + struct.pack("<10H", *map(len, streams)) + b"".join(streams)
    l2_320_decode(out)
    return out


def l2_strips_decode(entry, fill, strips):
    """nxc.layer2-256x160-zx0@1 (five strips) and nxc.layer2-256x192-zx0@1 (six): a u16 length a strip, then the
    streams, each an 8K strip of 32 lines; a length of 0 is a strip of the palette number fill."""
    if len(entry) < 2 * strips:
        raise ValueError(f"A 256 x {32 * strips} entry starts with its {strips} strips' lengths.")
    out, at = bytearray(), 2 * strips
    for k in range(strips):
        n = entry[2 * k] | entry[2 * k + 1] << 8
        strip = nxc.unzx0(bytes(entry[at:at + n]), 8192) if n else bytes((fill,)) * 8192
        if len(strip) != 8192:
            raise ValueError(f"Strip {k} of a 256 x {32 * strips} entry does not give 8K.")
        out += strip
        at += n
    if at != len(entry):
        raise ValueError(f"The lengths of a 256 x {32 * strips} entry do not add up to it.")
    return bytes(out)


def l2_palette(a, src):
    palette = src.span(a["view"], a["params"]["palette"])
    if len(palette) != 512:
        raise ValueError("The picture's palette is 256 colours, 512 bytes.")
    return palette


L2_STRIPS = {"nxc.layer2-256x160-zx0@1": 5, "nxc.layer2-256x192-zx0@1": 6}


def l2_strips_export(a, src, entry):
    """An indexed PNG in the patch's palette; the 256 x 160 export also keeps the palette's bytes in its text chunk."""
    strips = L2_STRIPS[a["codec"]]
    palette = l2_palette(a, src)
    im = Image.frombytes("P", (256, 32 * strips), l2_strips_decode(entry, a["params"]["fill"], strips))
    im.putpalette(palette_of(palette))
    return png(im, {PALETTE_CHUNK: palette.hex()} if strips == 5 else None)


def l2_strips_read(a, src, data, entry, done):
    """Only the palette numbers are read: the colours are the patch's palette (its own asset)."""
    strips, fill = L2_STRIPS[a["codec"]], a["params"]["fill"]
    pixels = indexed(data, (256, 32 * strips)).tobytes()
    if pixels == l2_strips_decode(entry, fill, strips):
        return entry
    head, body = bytearray(), bytearray()
    for k in range(strips):
        strip = pixels[k * 8192:(k + 1) * 8192]
        if set(strip) == {fill}:
            head += bytes(2)
            continue
        z = zx0(strip)
        head += struct.pack("<H", len(z))
        body += z
    out = bytes(head + body)
    if len(out) > 65535:
        raise ValueError("The picture packs to more than a pack entry the game reads (64K).")
    return out


def l2_128_export(a, src, entry):
    if len(entry) != 256 * 128:
        raise ValueError("A 256 x 128 entry is 32,768 palette numbers.")
    im = Image.frombytes("P", (256, 128), entry)
    im.putpalette(palette_of(l2_palette(a, src)))
    return png(im)


def l2_128_read(a, src, data, entry, done):
    return indexed(data, (256, 128)).tobytes()


# Green Beret's stages: nxc.layer2-blocks8-zx0@1 (rows, columns, block pages, map pages, the streams' lengths, the
# streams); its palette entry: a count, then two bytes a colour, index 0 the transparent colour 0xE3.
GB_LEVELS = [v * 255 // 7 for v in range(8)]
GB_TRANSPARENT = 0xE3
GB_STORE = {0: (7, 3), 1: (2, 1)}         # the game's store for a picture of key kind 0 (a stage), 1 (its intro): pages
                                          # of blocks and of map (Green Beret's hooks, green_beret_painted.py)


def gb_snap(c):
    return tuple(GB_LEVELS[min(7, max(0, round(v * 7 / 255)))] for v in c[:3])


def gb_colours(entry):
    n = entry[0] or 256
    if len(entry) != 1 + 2 * n or entry[1:3] != bytes((GB_TRANSPARENT, 1)):
        raise ValueError("The palette entry's length or its transparent index 0 is wrong.")
    return [(GB_LEVELS[hi >> 5], GB_LEVELS[(hi >> 2) & 7], GB_LEVELS[(hi & 3) << 1 | lo & 1])
            for hi, lo in zip(entry[3::2], entry[4::2])]


def gb_palette_entry(colours):
    out = bytearray([(len(colours) + 1) & 255, GB_TRANSPARENT, 1])
    for c in colours:
        out += bytes(nine(c))
    return bytes(out)


def gb_decode(entry):
    """-> (rows, columns, [block pages], [map pages])."""
    if len(entry) < 5:
        raise ValueError("A stage entry is shorter than its head.")
    rows, cols, nblk, nmap = entry[0], int.from_bytes(entry[1:3], "little"), entry[3], entry[4]
    n = nblk + nmap
    at = 5 + 2 * n
    if not n or len(entry) < at:
        raise ValueError("A stage entry has no streams, or is shorter than its lengths.")
    out = []
    for i in range(n):
        k = int.from_bytes(entry[5 + 2 * i:7 + 2 * i], "little")
        if not 1 <= k <= 8192 or at + k > len(entry):
            raise ValueError(f"Stream {i} of a stage entry is {k} bytes.")
        page = nxc.unzx0(bytes(entry[at:at + k]), 8192)
        if not page:
            raise ValueError(f"Stream {i} of a stage entry is empty.")
        out.append(page)
        at += k
    if at != len(entry):
        raise ValueError("The lengths of a stage entry do not add up to it.")
    return rows, cols, out[:nblk], out[nblk:]


def gb_picture(entry, colours):
    rows, ncols, blks, maps = gb_decode(entry)
    blk, m = b"".join(blks), b"".join(maps)
    if len(m) != rows * ncols * 2:
        raise ValueError("A stage entry's map does not fit its size.")
    im = Image.new("RGB", (ncols * 8, rows * 8))
    px = im.load()
    for c in range(ncols):
        for r in range(rows):
            b = int.from_bytes(m[(c * rows + r) * 2:(c * rows + r) * 2 + 2], "little") * 64
            if b + 64 > len(blk):
                raise ValueError("A stage entry's map names a block it does not have.")
            for y in range(8):
                for x in range(8):
                    i = blk[b + y * 8 + x]
                    if not 1 <= i <= len(colours):
                        raise ValueError(f"A pixel of index {i}: the palette has 1 to {len(colours)}.")
                    px[c * 8 + x, r * 8 + y] = colours[i - 1]
    return im


def gb_blocks(pic, index, rows, cols):
    """A picture's colours -> (block bytes, by first use, column by column; map pages, a column never split)."""
    px = pic.load()
    seen, order, m = {}, [], []
    for c in range(cols):
        for r in range(rows):
            b = bytes(index[px[c * 8 + x, r * 8 + y]] for y in range(8) for x in range(8))
            if b not in seen:
                seen[b] = len(order)
                order.append(b)
            m.append(seen[b])
    cpp = 8192 // (rows * 2)
    pages = []
    for p0 in range(0, cols, cpp):
        pages.append(b"".join(m[c * rows + r].to_bytes(2, "little") for c in range(p0, min(cols, p0 + cpp))
                              for r in range(rows)))
    return b"".join(order), pages


def gb_is_palette(a):
    return "palette" not in a["params"]


def gb_export(a, src, entry):
    if gb_is_palette(a):
        colours = gb_colours(entry)
        im = Image.new("RGB", (8 * len(colours), 8))
        im.putdata([c for _ in range(8) for c in colours for _ in range(8)])
        return png(im)
    return png(gb_picture(entry, gb_colours(src.entry(src.every[a["params"]["palette"]]))))


def gb_palette_read(data):
    im = open_png(data).convert("RGB")
    w, h = im.size
    if h != 8 or w % 8 or not 8 <= w <= 255 * 8:
        raise ValueError(f"The palette is a strip of 8 x 8 swatches, 1 to 255 of them: this one is {w} x {h}.")
    px = im.load()
    out = []
    for i in range(w // 8):
        swatch = {px[i * 8 + x, y] for x in range(8) for y in range(8)}
        c = gb_snap(px[i * 8, 0])
        if len(swatch) != 1 or c != px[i * 8, 0][:3]:
            raise ValueError(f"Swatch {i + 1}: one colour of the Next's 512, over its 8 x 8 square.")
        if nine(c)[0] == GB_TRANSPARENT:
            raise ValueError(f"Swatch {i + 1} is the transparent colour 0xE3.")
        out.append(c)
    if len(set(out)) != len(out):
        raise ValueError("A colour is in two swatches.")
    return out


def gb_read(a, src, data, entry, done):
    """The palette strip gives each index its colour; a colour changed there changes it in every picture. A picture
    keeps its size and uses the palette's colours (or, where the strip changed one, the colour it had)."""
    if gb_is_palette(a):
        colours = gb_palette_read(data)
        return entry if colours == gb_colours(entry) else gb_palette_entry(colours)
    pal = src.every[a["params"]["palette"]]
    old = gb_colours(src.entry(pal))
    new = gb_colours(done[a["params"]["palette"]]) if a["params"]["palette"] in done else old
    index = {c: i + 1 for i, c in enumerate(new)}
    for i, c in enumerate(old[:len(new)]):
        if c != new[i] and c not in index:
            index[c] = i + 1
    rows, cols, blks, maps = gb_decode(entry)
    im = open_png(data).convert("RGB")
    if im.size != (cols * 8, rows * 8):
        raise ValueError(f"Keep the picture {cols * 8} x {rows * 8}.")
    pic = Image.new("RGB", im.size)
    pic.putdata([gb_snap(c) for c in im.getdata()])
    missing = sorted(set(pic.getdata()) - set(index))
    if missing:
        raise ValueError(f"The picture uses {len(missing)} colour(s) the palette does not have, such as {missing[:3]}. "
                         "Add them to the palette first.")
    blk, new_maps = gb_blocks(pic, index, rows, cols)
    if blk == b"".join(blks) and new_maps == maps:
        return entry
    pages = [blk[i:i + 8192] for i in range(0, len(blk), 8192)]
    most = GB_STORE.get(int(a["params"]["key"], 16) >> 16, (len(blks), len(maps)))
    if len(pages) > most[0] or len(new_maps) > most[1]:
        raise ValueError(f"The picture needs {len(pages)} pages of blocks and {len(new_maps)} of map: the game holds "
                         f"{most[0]} and {most[1]} for it. Use fewer different 8 x 8 blocks.")
    streams = [zx0(r) for r in pages + new_maps]
    out = (bytes([rows]) + cols.to_bytes(2, "little") + bytes([len(pages), len(new_maps)])
           + b"".join(len(s).to_bytes(2, "little") for s in streams) + b"".join(streams))
    if len(out) > 65535:
        raise ValueError("The picture packs to more than a pack entry the game reads (64K).")
    gb_decode(out)
    return out


# Cobra's stages: nxc.cobra-stage-zx0@1 (n pages, 0, six u16 lengths, a ZX0 stream a page): the tilemap, the ground
# page (its tiles, palettes and the stripe), then the tiles; the tilemap names a tile by (number, page) with the stage
# pages loaded from page 46.
COBRA_PAGE = 46
COBRA_STRIPE = bytes(240 + x for x in range(8) for y in range(8))


def cobra_pages(entry):
    n = entry[0] if entry else 0
    if not 2 <= n <= 6 or entry[1]:
        raise ValueError("Not a Cobra stage entry.")
    lengths = struct.unpack_from("<6H", entry, 2)
    if any(lengths[n:]) or not all(lengths[:n]) or 14 + sum(lengths) != len(entry):
        raise ValueError("A Cobra stage entry's lengths do not add up.")
    out, at = [], 14
    for size in lengths[:n]:
        page = nxc.unzx0(bytes(entry[at:at + size]), 8192)
        if len(page) != 8192:
            raise ValueError("A Cobra stage page does not unpack to 8K.")
        out.append(page)
        at += size
    return out


def cobra_rgb(two):
    c = two[0] << 1 | (two[1] & 1)
    return tuple(round(((c >> s) & 7) * 255 / 7) for s in (6, 3, 0))


def cobra_pal9(rgb):
    r, g, b = (round(v * 7 / 255) for v in rgb)
    return bytes([r << 5 | g << 2 | b >> 1, b & 1])


def cobra_export(a, src, entry):
    pages = cobra_pages(entry)
    tilemap, gpage, tiles = pages[0], pages[1], b"".join(pages[2:])
    n = gpage[0x1800]
    pal = [cobra_rgb(gpage[0x1801 + 2 * i:0x1803 + 2 * i]) for i in range(n)]
    pal += [(0, 0, 0)] * (240 - n) + [cobra_rgb(gpage[0x1A00 + 2 * i:0x1A02 + 2 * i]) for i in range(8)]
    im = Image.new("RGB", (2048, 144))
    px = im.load()
    for s in range(256):
        for t in range(16):
            tile, page = tilemap[2 * (s * 16 + t)], tilemap[2 * (s * 16 + t) + 1]
            at = ((page - COBRA_PAGE - 2) * 128 + tile) * 64
            for x in range(8):
                for y in range(8):
                    px[s * 8 + x, t * 8 + y] = pal[tiles[at + x * 8 + y]]
    gpal = [cobra_rgb(gpage[1536 + 2 * i:1538 + 2 * i]) for i in range(16)]
    for y0 in (0, 8):
        for c in range(6):
            at = (y0 // 8 * 6 + c) * 32
            for y in range(8):
                for x in range(0, 8, 2):
                    b = gpage[at + y * 4 + x // 2]
                    for k in range(c * 8 + x, 2048, 48):
                        px[k, 128 + y0 + y] = gpal[b >> 4]
                    for k in range(c * 8 + x + 1, 2048, 48):
                        px[k, 128 + y0 + y] = gpal[b & 15]
    return png(im)


def cobra_ribs(pages):
    """The cells the stage's stripe shows in (Factory's code-0 cells), as the entry has them."""
    tilemap, tiles = pages[0], b"".join(pages[2:])
    out = set()
    for s in range(256):
        for t in range(16):
            tile, page = tilemap[2 * (s * 16 + t)], tilemap[2 * (s * 16 + t) + 1]
            at = ((page - COBRA_PAGE - 2) * 128 + tile) * 64
            if tiles[at:at + 64] == COBRA_STRIPE:
                out.add((s * 8, t * 8))
    return out


def cobra_stage_pages(world, ribs):
    """A stage's 2048 x 144 picture -> its pages: the scenery's colours in RGB order (at most 239), its 8 x 8 tiles
    deduplicated, the stripe cells sharing one stripe, the 48 x 16 ground repeated below in at most 15 colours."""
    px = world.load()
    shown = {px[x, y] for x in range(2048) for y in range(128) if (x & ~7, y & ~7) not in ribs}
    colours = sorted(shown)
    if not 0 < len(colours) < 240:
        raise ValueError(f"The stage shows {len(colours)} colours: 1 to 239.")
    lookup = {c: i for i, c in enumerate(colours)}
    patterns, tilemap, stripe = {}, bytearray(), None
    for x0 in range(0, 2048, 8):
        for y0 in range(0, 128, 8):
            if (x0, y0) in ribs:
                row = [px[x0 + x, y0] for x in range(8)]
                if stripe is not None and row != stripe:
                    raise ValueError(f"The stripe cells must share one stripe (x {x0}, y {y0}).")
                stripe = row
                data = COBRA_STRIPE
            else:
                data = bytes(lookup[px[x0 + x, y0 + y]] for x in range(8) for y in range(8))
            idx = patterns.setdefault(data, len(patterns))
            tilemap.extend((idx % 128, COBRA_PAGE + 2 + idx // 128))
    ground = [[px[x, 128 + y] for x in range(48)] for y in range(16)]
    if any(px[x, 128 + y] != ground[y][x % 48] for x in range(2048) for y in range(16)):
        raise ValueError("Rows 128-143 must repeat the 48 x 16 ground.")
    ground_palette = sorted({c for row in ground for c in row})
    if len(ground_palette) > 15:
        raise ValueError(f"The ground has {len(ground_palette)} colours: at most 15.")
    gp = {c: i for i, c in enumerate(ground_palette)}
    ground_tiles = bytes(gp[ground[y0 + y][(x0 + x + shift) % 48]] * 16 + gp[ground[y0 + y][(x0 + x + shift + 1) % 48]]
                         for shift in (0, 2, 4, 6) for y0 in (0, 8) for x0 in range(0, 48, 8)
                         for y in range(8) for x in range(0, 8, 2))
    ground_maps = bytes(byte for phase in range(0, 48, 2) for row in (0, 1) for col in range(27)
                        for byte in (12 * ((phase % 8) // 2) + 6 * row + (phase // 8 + col) % 6, 0))
    gpage = bytearray(8192)
    body = ground_tiles + b"".join(map(cobra_pal9, ground_palette)).ljust(32, b"\0") + ground_maps
    gpage[:len(body)] = body
    pal = bytes([len(colours)]) + b"".join(map(cobra_pal9, colours))
    gpage[0x1800:0x1800 + len(pal)] = pal
    rib = b"".join(map(cobra_pal9, stripe or []))
    gpage[0x1A00:0x1A00 + 2 * len(rib)] = rib * 2
    patt = b"".join(patterns)
    pages = [bytes(tilemap), bytes(gpage)] + [patt[i:i + 8192].ljust(8192, b"\0") for i in range(0, len(patt), 8192)]
    if len(pages) > 6:
        raise ValueError(f"The stage's {len(patterns)} tiles need {len(pages)} pages: it has 6.")
    return pages


def cobra_read(a, src, data, entry, done):
    current = cobra_pages(entry)
    im = open_png(data).convert("RGB")
    if im.size != (2048, 144):
        raise ValueError("Keep the stage 2048 x 144.")
    pages = cobra_stage_pages(im, cobra_ribs(current))
    if pages == current:
        return entry
    streams = [zx0(p) for p in pages]
    at = 14
    for s in streams:
        window(at, len(s), "A Cobra stage")
        at += len(s)
    out = bytes([len(pages), 0]) + struct.pack("<6H", *([len(s) for s in streams] + [0] * (6 - len(streams))))
    out += b"".join(streams)
    if len(out) >= 65536:
        raise ValueError("The stage packs to more than a pack entry the game reads (64K).")
    return out


# Match Day's pitch: nxc.match-day-pitch-zx0@1 (n, n colours, 34 lengths, 34 streams of one 8K page each).
MD_STREAMS, MD_W, MD_H, MD_TILES = 34, 1024, 184, 12


def md_pages(entry):
    if not entry or not entry[0] or len(entry) < 1 + 2 * entry[0] + 2 * MD_STREAMS:
        raise ValueError("A Match Day pitch entry starts with its colours and its 34 lengths.")
    n = entry[0]
    lengths = struct.unpack_from("<%dH" % MD_STREAMS, entry, 1 + 2 * n)
    at, pages = 1 + 2 * n + 2 * MD_STREAMS, []
    for k in lengths:
        window(at, k, "A Match Day pitch entry")
        page = nxc.unzx0(bytes(entry[at:at + k]), 8192)
        if len(page) != 8192:
            raise ValueError("A stream of a Match Day pitch entry does not give 8K.")
        pages.append(page)
        at += k
    if at != len(entry):
        raise ValueError("The lengths of a Match Day pitch entry do not add up to it.")
    return bytes(entry[1:1 + 2 * n]), pages


def md_export(a, src, entry):
    palette, pages = md_pages(entry)
    pix = bytearray(MD_W * 208)
    for x in range(MD_W):
        col = pages[x // 32][(x % 32) * 256:(x % 32) * 256 + 256]
        if any(col[MD_H:]):
            raise ValueError("A pitch column holds bytes below row 183.")
        for y in range(MD_H):
            pix[y * MD_W + x] = col[y]
    for t in range(MD_TILES):
        tile = pages[32 + t // 8][(t % 8) * 768:(t % 8) * 768 + 768]
        for y in range(24):
            pix[(MD_H + y) * MD_W + 32 * t:(MD_H + y) * MD_W + 32 * t + 32] = tile[32 * y:32 * y + 32]
    if any(pages[32][8 * 768:]) or any(pages[33][4 * 768:]):
        raise ValueError("A crowd page holds bytes past its tiles.")
    n = len(palette) // 2
    if max(pix) >= n:
        raise ValueError("The picture uses a colour its palette does not have.")
    im = Image.frombytes("P", (MD_W, 208), bytes(pix))
    im.putpalette(palette_of(palette))
    return png(im, {PALETTE_CHUNK: palette.hex()})


def md_read(a, src, data, entry, done):
    im = indexed(data, (MD_W, 208))
    pix = im.tobytes()
    rgb = (im.getpalette() or []) + [0] * 768
    try:
        kept = bytes.fromhex(im.text.get(PALETTE_CHUNK, ""))
    except ValueError:
        kept = b""
    n = max(len(kept) // 2, max(pix) + 1)
    if n > 255:
        raise ValueError("The pitch has 255 colours at most.")
    palette = bytearray()
    for i in range(n):
        colour = tuple(rgb[3 * i:3 * i + 3])
        hi, lo = (kept[2 * i], kept[2 * i + 1]) if 2 * i + 1 < len(kept) else nine(colour)
        if next_rgb(hi, lo) != colour:
            hi, lo = nine(colour)
        palette += bytes((hi, lo))
    if any(any(pix[(MD_H + y) * MD_W + 32 * MD_TILES:(MD_H + y + 1) * MD_W]) for y in range(24)):
        raise ValueError("Rows 184-207 hold only the twelve crowd tiles (x 0-383); keep the rest index 0.")
    pages = [bytearray(8192) for _ in range(MD_STREAMS)]
    for x in range(MD_W):
        pages[x // 32][(x % 32) * 256:(x % 32) * 256 + MD_H] = bytes(pix[y * MD_W + x] for y in range(MD_H))
    for t in range(MD_TILES):
        o = (t % 8) * 768
        for y in range(24):
            pages[32 + t // 8][o + 32 * y:o + 32 * y + 32] = pix[(MD_H + y) * MD_W + 32 * t:(MD_H + y) * MD_W + 32 * t + 32]
    pages = [bytes(p) for p in pages]
    if (bytes(palette), pages) == md_pages(entry):
        return entry
    streams = [zx0(p) for p in pages]
    out = bytes((n,)) + bytes(palette) + struct.pack("<%dH" % MD_STREAMS, *map(len, streams)) + b"".join(streams)
    md_pages(out)
    if len(out) > 65535:
        raise ValueError("The pitch packs to more than a pack entry the game reads (64K).")
    return out


# Super Tank Simulator's scenery: nxc.super-tank-simulator-scenery-zx0@1 (n, the 1,936 bytes of its tables, n x
# (page, offset, length), the ZX0 streams; a page like another shares its stream).
STS_TABLES = 0x7990 - 0x7200
STS_PAGES = tuple(range(48, 60)) + tuple(range(64, 72))
STS_LAYOUT = "nxc-sts-layout"


def sts_decode(entry):
    n = entry[0] if entry else 0
    if len(entry) < 1 + STS_TABLES + 5 * n:
        raise ValueError("A Super Tank Simulator entry is shorter than its tables.")
    pages = {}
    for k in range(n):
        d = 1 + STS_TABLES + 5 * k
        pg, off, ln = entry[d], int.from_bytes(entry[d + 1:d + 3], "little"), int.from_bytes(entry[d + 3:d + 5], "little")
        out = nxc.unzx0(bytes(entry[off:off + ln]), 8192)
        if len(out) != 8192:
            raise ValueError(f"Page {pg}: {len(out)} bytes unpacked.")
        pages[pg] = bytes(out)
    return bytes(entry[1:1 + STS_TABLES]), pages


def sts_export(a, src, entry):
    area, pages = sts_decode(entry)
    if sorted(pages) != list(STS_PAGES) or any(pages[p] != pages[p + 6] for p in range(48, 54)):
        raise ValueError("The entry does not fill both Layer 2 buffers alike and pages 64-71.")
    px = bytearray(256 * 448)
    px[:256 * 192] = b"".join(pages[p] for p in range(48, 54))
    for k, pg in enumerate(range(64, 72)):
        bx, by = 128 * (k % 2), 192 + 64 * (k // 2)
        for slot in range(128):
            sx, sy = bx + 8 * (slot % 16), by + 8 * (slot // 16)
            for y in range(8):
                px[(sy + y) * 256 + sx:(sy + y) * 256 + sx + 8] = pages[pg][slot * 64 + y * 8:slot * 64 + y * 8 + 8]
    tidx, lvsec, pal = area[:1792], area[1792:1808], area[1808:]
    layout = {"sections": [{"levels": [lv for lv in range(16) if lvsec[lv] == s],
                            "tiles": {str(t): tidx[s * 256 + t] - 1 for t in range(256) if tidx[s * 256 + t]}}
                           for s in range(7)],
              "levels_without_section": [lv for lv in range(16) if lvsec[lv] == 255]}
    im = Image.frombytes("P", (256, 448), bytes(px))
    im.putpalette(palette_of(pal) + [0] * 576)
    return png(im, {PALETTE_CHUNK: bytes(pal).hex(), STS_LAYOUT: json.dumps(layout, sort_keys=True)})


def sts_read(a, src, data, entry, done):
    im = indexed(data, (256, 448))
    px = im.tobytes()
    rgb = (im.getpalette() or []) + [0] * 768
    try:
        kept = bytes.fromhex(im.text.get(PALETTE_CHUNK, ""))
        layout = json.loads(im.text.get(STS_LAYOUT, "{}"))
    except ValueError as exc:
        raise ValueError("The PNG's palette or layout chunk is damaged.") from exc
    if len(kept) != 128 or len(layout.get("sections", [])) != 7:
        raise ValueError("Keep the PNG's palette chunk (128 bytes) and layout chunk (7 sections).")
    if max(px) > 63:
        raise ValueError("The painting uses palette indices 0 to 63.")
    pal = bytearray()
    for i in range(64):
        hi, lo = kept[2 * i], kept[2 * i + 1]
        if i and next_rgb(hi, lo) != tuple(rgb[3 * i:3 * i + 3]):
            hi, lo = nine(rgb[3 * i:3 * i + 3])
        pal += bytes((hi, lo))
    tidx, lvsec = bytearray(7 * 256), bytearray(b"\xff" * 16)
    for s, sec in enumerate(layout["sections"]):
        for lv in sec["levels"]:
            lvsec[lv] = s
        for t, slot in sec["tiles"].items():
            if not 0 <= int(t) < 256 or not 0 <= slot < 128:
                raise ValueError(f"Section {s}: tile {t}, slot {slot}.")
            tidx[s * 256 + int(t)] = slot + 1
    pages = {}
    panel = px[:256 * 192]
    for i in range(6):
        pages[48 + i] = pages[54 + i] = bytes(panel[i * 8192:(i + 1) * 8192])
    for k, pg in enumerate(range(64, 72)):
        bx, by = 128 * (k % 2), 192 + 64 * (k // 2)
        page = bytearray(8192)
        for slot in range(128):
            sx, sy = bx + 8 * (slot % 16), by + 8 * (slot // 16)
            for y in range(8):
                page[slot * 64 + y * 8:slot * 64 + y * 8 + 8] = px[(sy + y) * 256 + sx:(sy + y) * 256 + sx + 8]
        pages[pg] = bytes(page)
    area = bytes(tidx) + bytes(lvsec) + bytes(pal)
    if (area, pages) == sts_decode(entry):
        return entry
    order = sorted(pages.items())
    at = 1 + STS_TABLES + 5 * len(order)
    place, body = {}, bytearray()
    for pg, raw in order:
        if raw not in place:
            z = zx0(raw)
            place[raw] = (at + len(body), len(z))
            body += z
    head = bytearray([len(order)]) + area
    for pg, raw in order:
        off, n = place[raw]
        window(off, n, f"Page {pg}")
        head += bytes([pg]) + off.to_bytes(2, "little") + n.to_bytes(2, "little")
    out = bytes(head) + bytes(body)
    if len(out) >= 65536:
        raise ValueError("The scenery packs to more than a pack entry the game reads (64K).")
    return out


# Nodes of Yesod's planes: nxc.nodes-of-yesod-backdrop-zx0@1 (16 colours, n = 6, n x (page, offset, length), the
# streams, each an 8K page of the 256 x 192 plane); a pixel is a palette number params.first to params.first + 15.
NY_PAGES = 6


def ny_decode(entry):
    if len(entry) < 33 + 5 * NY_PAGES or entry[32] != NY_PAGES:
        raise ValueError("A Nodes of Yesod plane entry starts with 16 colours and its 6 pages.")
    out, end = bytearray(), 33 + 5 * NY_PAGES
    for k in range(NY_PAGES):
        page_no, at, n = struct.unpack_from("<BHH", entry, 33 + 5 * k)
        if k and page_no != entry[33] + k or at != end or not n:
            raise ValueError("The pages of a Nodes of Yesod plane entry are not in order.")
        page = nxc.unzx0(bytes(entry[at:at + n]), 8192)
        if len(page) != 8192:
            raise ValueError("A stream of a Nodes of Yesod plane entry does not give 8K.")
        out += page
        end = at + n
    if end != len(entry):
        raise ValueError("The streams of a Nodes of Yesod plane entry do not add up to it.")
    return bytes(entry[:32]), bytes(out)


def ny_export(a, src, entry):
    palette, pixels = ny_decode(entry)
    first = a["params"]["first"]
    if any(not first <= v < first + 16 for v in pixels):
        raise ValueError(f"A Nodes of Yesod plane uses palette numbers {first} to {first + 15}.")
    im = Image.frombytes("P", (256, 192), pixels)
    rgb = [0] * (3 * (first + 16))
    for i in range(16):
        rgb[3 * (first + i):3 * (first + i) + 3] = next_rgb(palette[2 * i], palette[2 * i + 1])
    im.putpalette(rgb)
    return png(im, {PALETTE_CHUNK: palette.hex()})


def ny_read(a, src, data, entry, done):
    """The 16 colours at params.first on: a colour whose RGB is the text chunk's keeps the chunk's two bytes; a changed
    one gets its RGB at nine bits. The pages keep their numbers."""
    first = a["params"]["first"]
    im = indexed(data, (256, 192))
    pixels = im.tobytes()
    if any(not first <= v < first + 16 for v in pixels):
        raise ValueError(f"Use palette numbers {first} to {first + 15} only.")
    rgb = (im.getpalette() or []) + [0] * 768
    try:
        kept = bytes.fromhex(im.text.get(PALETTE_CHUNK, ""))
    except ValueError:
        kept = b""
    palette = bytearray()
    for i in range(16):
        colour = tuple(rgb[3 * (first + i):3 * (first + i) + 3])
        hi, lo = (kept[2 * i], kept[2 * i + 1]) if len(kept) == 32 else nine(colour)
        if next_rgb(hi, lo) != colour:
            hi, lo = nine(colour)
        palette += bytes((hi, lo))
    if (bytes(palette), pixels) == ny_decode(entry):
        return entry
    head, body, at = bytearray(palette) + bytes([NY_PAGES]), bytearray(), 33 + 5 * NY_PAGES
    for k in range(NY_PAGES):
        z = zx0(pixels[k * 8192:(k + 1) * 8192])
        window(at + len(body), len(z), f"Page {entry[33] + k}")
        head += struct.pack("<BHH", entry[33] + k, at + len(body), len(z))
        body += z
    out = bytes(head + body)
    if len(out) > 65535:
        raise ValueError("The plane packs to more than the game's reader holds (64K).")
    return out


# The New Zealand Story's backdrops: nxc.nzs-backdrop-zx0@1 (four stages of 16 colours, five levels of number, stage and
# floor, the tile set's length, the tile set as one stream). The tile set is the game's page from its address on: a 32-byte
# header, the unit map, the 16 x 16 tiles in order of first use, each by column, two rows a byte.
NZS_LAYOUT = "nxc-nzs-layout"
NZS_LEVELS, NZS_STREAM = 5, 150


def nzs_set(picture, layout):
    """Rows of 4-bit pixels, whole tiles, and their layout -> the tile set."""
    cx, cy, address = len(picture[0]) // 16, len(picture) // 16, layout["address"]
    sky, band, ground = layout["rows"]
    tiles, cells = {}, bytearray()
    for r in range(cy):
        for c in range(cx):
            tile = bytes(picture[16 * r + y][16 * c + x] << 4 | picture[16 * r + y + 1][16 * c + x]
                         for x in range(16) for y in range(0, 16, 2))
            cells.append(tiles.setdefault(tile, len(tiles)) & 255)
    if len(tiles) > 256 or not 0 < cx < 256 or not 0 < cy < 256 or (sky + band + ground != cy if sky else band or ground):
        raise ValueError("A backdrop is whole tiles, at most 256 different ones; its sky, band and ground rows add up.")
    head = bytes((1 if sky else 0, cx, cy, sky, band, ground, cx // 2, sky * 16 & 255))
    head += bytes(shift[k] for k in range(3) for shift in layout["shifts"])
    head += struct.pack("<4H", address + 32 + cx * cy, address + 32, band * 16, sky * 16) + bytes(4)
    return head + bytes(cells) + b"".join(tiles)


def nzs_picture(blob):
    """The tile set -> (rows of 4-bit pixels, their layout)."""
    if len(blob) < 32 + 1 + 128:
        raise ValueError("A New Zealand Story tile set is too short.")
    cx, cy = blob[1], blob[2]
    cells, tiles = blob[32:32 + cx * cy], blob[32 + cx * cy:]
    if not cx or not cy or len(cells) != cx * cy or len(tiles) % 128 or 128 * max(cells) >= len(tiles):
        raise ValueError("A New Zealand Story tile set whose map does not fit its tiles.")
    picture = [bytearray(16 * cx) for _ in range(16 * cy)]
    for k, n in enumerate(cells):
        top, left = k // cx * 16, k % cx * 16
        for i, b in enumerate(tiles[128 * n:128 * n + 128]):
            x, pair = divmod(i, 8)
            picture[top + 2 * pair][left + x], picture[top + 2 * pair + 1][left + x] = b >> 4, b & 15
    layout = {"address": (blob[22] | blob[23] << 8) - 32, "rows": list(blob[3:6]),
              "shifts": [[blob[8 + 4 * k + s] for k in range(3)] for s in range(4)]}
    if nzs_set(picture, layout) != blob:
        raise ValueError("A New Zealand Story tile set not in the order its picture gives.")
    return picture, layout


def nzs_decode(entry):
    """The entry -> (128 palette bytes, [[level, stage, floor]], the tile set)."""
    if len(entry) <= NZS_STREAM:
        raise ValueError("A New Zealand Story backdrop entry is too short.")
    levels = [list(struct.unpack_from("<BBH", entry, 128 + 4 * k)) for k in range(NZS_LEVELS)]
    levels = [q for q in levels if q[0] != 255]
    blob = bytes(nxc.unzx0(bytes(entry[NZS_STREAM:]), 8192))
    if len(blob) != entry[148] | entry[149] << 8 or any(q[0] > 20 or q[1] > 3 for q in levels):
        raise ValueError("A New Zealand Story backdrop entry whose levels or length are wrong.")
    return bytes(entry[:128]), levels, blob


def nzs_backdrop_export(a, src, entry):
    palettes, levels, blob = nzs_decode(entry)
    picture, layout = nzs_picture(blob)
    wide = max(64, len(picture[0]))
    rows = [bytes(line).ljust(wide, b"\0") for line in picture]
    rows += [bytes(16 * s + x // 4 for x in range(64)).ljust(wide, b"\0") for s in range(4) for _ in range(8)]
    im = Image.frombytes("P", (wide, len(rows)), b"".join(rows))
    im.putpalette(palette_of(palettes))
    layout.update(columns=len(picture[0]) // 16, levels=levels)
    return png(im, {PALETTE_CHUNK: palettes.hex(), NZS_LAYOUT: json.dumps(layout, sort_keys=True)})


def nzs_backdrop_read(a, src, data, entry, done):
    """The picture above its four rows of swatches; a colour whose RGB is the text chunk's keeps the chunk's two bytes."""
    im = open_png(data)
    if im.mode != "P":
        raise ValueError("Use the exported indexed PNG.")
    wide, high = im.size
    try:
        kept, layout = bytes.fromhex(im.text.get(PALETTE_CHUNK, "")), json.loads(im.text.get(NZS_LAYOUT, "{}"))
    except ValueError as exc:
        raise ValueError("The PNG's palette or layout chunk is damaged.") from exc
    if len(kept) != 128 or len(layout.get("shifts", [])) != 4 or not layout.get("levels"):
        raise ValueError("Keep the PNG's palette chunk (128 bytes) and layout chunk.")
    across = 16 * layout["columns"]
    if wide != max(64, across) or high <= 32 or high % 16:
        raise ValueError("Keep the picture's size.")
    px, rgb = im.tobytes(), (im.getpalette() or []) + [0] * 192
    picture = [px[wide * y:wide * y + across] for y in range(high - 32)]
    if max(max(line) for line in picture) > 15:
        raise ValueError("The picture uses palette numbers 0 to 15.")
    palettes = bytearray()
    for i in range(64):
        colour, two = tuple(rgb[3 * i:3 * i + 3]), kept[2 * i:2 * i + 2]
        palettes += two if next_rgb(*two) == colour else bytes(nine(colour))
    blob = nzs_set(picture, layout)
    room = a["params"]["room"]
    if len(blob) > room:
        over = 32 + (high - 32) // 16 * layout["columns"]
        raise ValueError(f"{(len(blob) - over) // 128} different tiles: the game has room for {(room - over) // 128}.")
    if (bytes(palettes), [list(q) for q in layout["levels"]], blob) == nzs_decode(entry):
        return entry
    if len(layout["levels"]) > NZS_LEVELS:
        raise ValueError("A world has at most five levels.")
    rows = b"".join(struct.pack("<BBH", *q) for q in layout["levels"])
    rows += bytes((255, 0, 0, 0)) * (NZS_LEVELS - len(layout["levels"]))
    return bytes(palettes) + rows + len(blob).to_bytes(2, "little") + zx0(blob)


# ---------------------------------------------------------------------------------------------------- the table

CODECS = {
    "nxcr.mono@1": Codec(".png", "span", preview_export, mono_read),
    "nxcr.text@1": Codec(".txt", "span", text_export, text_read),
    "nxcr.text-slot@1": Codec(".txt", "span", text_export, text_read),
    "nxc.spectrum-loading-screen@1": Codec(".png", "screen", preview_export, screen_read, screen_stored),
    "nxc.trainers@1": Codec(".csv", "trainers", preview_file, trainers_read, trainers_stored),
    "nxc.next-pattern-bytes@1": Codec(".png", "span", preview_export, pattern_bytes_read),
    "nxc.next-patterns-4bpp@1": Codec(".png", "span", preview_export, patterns_4bpp_read),
    "nxc.next-palette@1": Codec(".png", "span", preview_export, palette_read),
    "nxc.ula-plus-palette@1": Codec(".png", "span", preview_export, ula_plus_read),
    "nxc.indexed-blocks@1": Codec(".png", "span", preview_export, indexed_blocks_read),
    "nxc.nzs.backdrop-tiles@1": Codec(".png", "span", nzs_tiles_export, nzs_tiles_read),
    "nxc.next-palette-8bit@1": Codec(".png", "span", palette8_export, palette8_read),
    "nxc.next-palette-8@1": Codec(".png", "span", palette8_export, palette8_read),
    "nxc.u16-table@1": Codec(".csv", "span", u16_export, u16_read),
    "nxc.byte-lines@1": Codec(".txt", "span", byte_lines_export, byte_lines_read),
    "nxc.image-4bpp@1": Codec(".png", "span", image4_export, image4_read),
    "nxc.keep-planes-4bpp@1": Codec(".png", "span", keep_planes_export, keep_planes_read),
    "nxc.tilemap-8bit@1": Codec(".csv", "span", tilemap8_export, tilemap8_read),
    "nxc.layer2-320x256-zx0@1": Codec(".png", "pack", l2_320_export, l2_320_read),
    "nxc.layer2-256x160-zx0@1": Codec(".png", "pack", l2_strips_export, l2_strips_read),
    "nxc.layer2-256x192-zx0@1": Codec(".png", "pack", l2_strips_export, l2_strips_read),
    "nxc.layer2-256x128@1": Codec(".png", "pack", l2_128_export, l2_128_read),
    "nxc.layer2-blocks8-zx0@1": Codec(".png", "pack", gb_export, gb_read),
    "nxc.cobra-stage-zx0@1": Codec(".png", "pack", cobra_export, cobra_read),
    "nxc.match-day-pitch-zx0@1": Codec(".png", "pack", md_export, md_read),
    "nxc.super-tank-simulator-scenery-zx0@1": Codec(".png", "pack", sts_export, sts_read),
    "nxc.nodes-of-yesod-backdrop-zx0@1": Codec(".png", "pack", ny_export, ny_read),
    "nxc.nzs-backdrop-zx0@1": Codec(".png", "pack", nzs_backdrop_export, nzs_backdrop_read),
}
# Exported for a look, never read back: music shown as register frames, or a sheet whose editable form is another asset.
for _codec in ("nxc.ay-register-frames@1", "nxc.wizball.ay-phrases@1", "nxc.turrican-ii.ay-streams@1",
               "nxc.commando.ay-packets@1"):
    CODECS[_codec] = Codec(".csv", "span", preview_file, None, lambda a, src: b"")
for _codec in ("nxc.cobra.scenery@1", "nxc.green-beret.scenery@1", "nxc.next-indexed-tiles@1"):
    CODECS[_codec] = Codec(".png", "span", preview_file, None, lambda a, src: b"")


def supported(asset):
    """True when these tools export the asset: its codec is here and its requirements are met."""
    return asset["codec"] in CODECS and set(asset.get("requires") or ()) <= CAPABILITIES


def readable(asset):
    """True when these tools also read the asset's file back."""
    return supported(asset) and CODECS[asset["codec"]].reads


def order(items):
    """Asset ids in an order where each comes after the assets it depends on (depends_on)."""
    from graphlib import TopologicalSorter
    return list(TopologicalSorter({k: [d for d in a.get("depends_on", ()) if d in items]
                                   for k, a in items.items()}).static_order())


def export(asset, src):
    if not supported(asset):
        raise ValueError(f"No exporter for {asset['codec']}.")
    return CODECS[asset["codec"]].export(asset, src)


def stored(asset, src):
    return CODECS[asset["codec"]].stored(asset, src)


def read(asset, src, data, done=None):
    if not readable(asset):
        raise ValueError(f"No importer for {asset['codec']}.")
    return CODECS[asset["codec"]].read(asset, src, data, done)
