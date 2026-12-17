"""Export a recipe's assets from the player's matched original, the released patch and its .nxb, and import them back.

    nxcr_preview.py PATCH ASSET ORIGINAL... --output FILE      one asset
    nxcr_preview.py export PATCH ORIGINAL... --to FOLDER       every asset, and the recipe as recipe.nxcr
    nxcr_preview.py import PATCH ORIGINAL... --from FOLDER --output NEW.nxc
                                                              the folder read back: NEW.nxc, .nxcr, .nxb and .nfo
"""

import argparse
import csv
import hashlib
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import nxc
from PIL import Image


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read_spans(banks, spans):
    pieces = []
    for span in spans:
        bank, offset, size = (span[key] for key in ("bank", "offset", "length"))
        if bank not in banks or not 0 <= offset < offset + size <= len(banks[bank]):
            raise ValueError("Span outside the reconstructed bank")
        pieces.append(banks[bank][offset : offset + size])
    return b"".join(pieces)


def layout_hash(banks, mask):
    h = hashlib.sha256()
    for span in mask:
        read_spans(banks, [span])
    for bank, image in sorted(banks.items()):
        raw = bytearray(image)
        for s in mask:
            if s["bank"] == bank:
                raw[s["offset"] : s["offset"] + s["length"]] = bytes(s["length"])
        h.update(bytes([bank]) + raw)
    return h.hexdigest()


def spectrum_screen(data):
    if len(data) != 6912:
        raise ValueError("A Spectrum SCREEN$ needs 6912 bytes")
    pixels = bytearray()
    for y in range(192):
        bitmap = (y // 64) * 2048 + (y % 8) * 256 + (y % 64 // 8) * 32
        for x in range(32):
            attr = data[6144 + y // 8 * 32 + x]
            ink, paper = attr & 7, (attr >> 3) & 7
            bright = (attr >> 3) & 8
            pixels.extend(
                bright + (ink if data[bitmap + x] & (128 >> bit) else paper)
                for bit in range(8)
            )
    image = Image.frombytes("P", (256, 192), bytes(pixels))
    image.putpalette(
        [
            intensity if index & bit else 0
            for intensity in (205, 255)
            for index in range(8)
            for bit in (2, 4, 1)
        ]
    )
    return image


def next_palette(data):
    if len(data) % 2 or any(b > 1 for b in data[1::2]):
        raise ValueError("Invalid Next RGB333 palette")
    colors = [(hi << 1) | lo for hi, lo in zip(data[::2], data[1::2])]
    return [
        ((color >> shift) & 7) * 255 // 7 for color in colors for shift in (6, 3, 0)
    ]


def tiles_image(tiles, ids, columns, rows, size):
    if len(ids) != columns * rows or len(tiles) % (size * size):
        raise ValueError("Invalid tile or map length")
    pixels = bytearray(columns * rows * size * size)
    for pos, tile in enumerate(ids):
        if tile >= len(tiles) // (size * size):
            raise ValueError("Tile index outside sheet")
        ty, tx = divmod(pos, columns)
        for y in range(size):
            dst = ((ty * size + y) * columns + tx) * size
            src = (tile * size + y) * size
            pixels[dst : dst + size] = tiles[src : src + size]
    return Image.frombytes("P", (columns * size, rows * size), bytes(pixels))


def preview_image(asset, banks, nex, first_file, target):
    codec, p = asset["codec"], asset["params"]
    if codec == "nxc.spectrum-loading-screen@1":
        if p["source"] == "nex-ula" and nex is not None and nex[10] == 2:
            raw = nxc.nex_screen(nex)
        elif p["source"] == "first-original" and p["offset"] >= 0:
            raw = first_file[p["offset"] : p["offset"] + 6912]
        else:
            raise ValueError("Invalid loading picture locator")
        if digest(raw) != p["sha256"][target]:
            raise ValueError("Loading screen differs from the verified release")
        return spectrum_screen(raw)
    data = read_spans(banks, asset["spans"])
    if codec == "nxc.cobra.scenery@1":
        mapping, tiles = data[:8192], data[8192:]
        ids = [
            mapping[i] + 128 * (mapping[i + 1] - p["first_tile_page"])
            for i in range(0, 8192, 2)
        ]
        if min(ids) < 0:
            raise ValueError("Invalid Cobra tile page")
        # Both the map and each 8 x 8 tile are stored by column.
        tiles = b"".join(
            bytes(tiles[i + x * 8 + y] for y in range(8) for x in range(8))
            for i in range(0, len(tiles), 64)
        )
        image = tiles_image(
            tiles, [ids[x * 16 + y] for y in range(16) for x in range(256)], 256, 16, 8
        )
        palette = next_palette(read_spans(banks, [p["palette"]]))
        if "stripe_palette" in p:
            palette.extend([0] * (720 - len(palette)))
            palette.extend(next_palette(read_spans(banks, [p["stripe_palette"]])))
        image.putpalette(palette)
        return image
    if codec == "nxc.next-pattern-bytes@1":
        image = Image.frombytes("P", (16, len(data) // 16), data)
        image.putpalette([value for value in range(256) for _ in range(3)])
        return image
    if codec == "nxc.indexed-blocks@1":
        if "zx0_lengths" in p:
            pieces = []
            at = 0
            for size in p["zx0_lengths"]:
                block = nxc.unzx0(data[at : at + size], limit=8192)
                if len(block) != 8192:
                    raise ValueError("Expected one complete 8K display page")
                pieces.append(block)
                at += size
            if at != len(data):
                raise ValueError("Compressed page lengths disagree with the spans")
            data = b"".join(pieces)
        # Each run stores fixed-size rectangles, tightly packed by scanline.
        if p.get("packed_nibbles"):
            data = bytes(n for byte in data for n in (byte >> 4, byte & 15))
        width, height = p["width"], p["height"]
        if min(width, height) < 1 or width * height > Image.MAX_IMAGE_PIXELS:
            raise ValueError("Invalid indexed image dimensions")
        image = Image.new("P", (width, height))
        offset = 0
        for run in p["runs"]:
            offset += run.get("skip", 0)
            w, h = run["w"], run["h"]
            for row in range(run["rows"]):
                for col in range(run["cols"]):
                    block = Image.frombytes("L", (w, h), data[offset : offset + w * h])
                    offset += run.get("stride", w * h)
                    x = run.get("x", 0) + col * run.get("dx", w)
                    y = run.get("y", 0) + row * run.get("dy", h)
                    if not (0 <= x <= image.width - w and 0 <= y <= image.height - h):
                        raise ValueError("Block would extend past the image")
                    # Preserve palette indices without Pillow remapping greys.
                    image.paste(
                        Image.frombytes("P", block.size, block.tobytes()), (x, y)
                    )
        if offset + p.get("tail", 0) != len(data):
            raise ValueError("Indexed block layout does not consume its spans")
        palette = [0] * 768
        for entry in p["palettes"]:
            rgb = read_spans(banks, [entry["span"]])
            if entry.get("encoding") == "nextreg-44":
                if len(rgb) % 4 or any(
                    rgb[i : i + 3] != bytes.fromhex("ed9144")
                    for i in range(0, len(rgb), 4)
                ):
                    raise ValueError("Expected NEXTREG palette writes")
                rgb = rgb[3::4]
            colors = next_palette(rgb)
            at = entry["first"] * 3
            if at < 0 or at + len(colors) > 768:
                raise ValueError("Palette range outside 256 colours")
            palette[at : at + len(colors)] = colors
        if p.get("ink_markers"):
            palette[254 * 3 :] = [0, 0, 0, 255, 255, 255]
        image.putpalette(palette)
        if "transparent" in p:
            image.info["transparency"] = p["transparent"]
        return image
    if codec == "nxc.nzs.backdrop-tiles@1":
        if not data or len(data) % 128:
            raise ValueError("Invalid NZS tile sheet")
        pixels = bytearray()
        for base in range(0, len(data), 128):
            for y in range(16):
                for x in range(16):
                    byte = data[base + 8 * x + y // 2]
                    pixels.append(byte & 15 if y % 2 else byte >> 4)
        image = Image.frombytes("P", (16, len(pixels) // 16), bytes(pixels))
        span = {"bank": p["palette_bank"], "offset": p["palette_offset"], "length": 32}
        image.putpalette(next_palette(read_spans(banks, [span])))
        return image
    if codec == "nxcr.mono@1":
        return Image.frombytes("1", (p["width"], p["height"]), data)
    if codec == "nxc.next-patterns-4bpp@1":
        indices = bytes(nibble for byte in data for nibble in (byte >> 4, byte & 15))
        count = len(indices) // 256
        image = tiles_image(indices, range(count), 1, count, 16)
        image.putpalette([shade * 17 for shade in range(16) for _ in range(3)])
        return image
    if codec in ("nxc.next-palette@1", "nxc.ula-plus-palette@1"):
        if codec == "nxc.ula-plus-palette@1":
            palette = [
                c
                for v in data
                for c in (
                    ((v >> 2) & 7) * 255 // 7,
                    (v >> 5) * 255 // 7,
                    (v & 3) * 255 // 3,
                )
            ]
        else:
            palette = next_palette(data)
        count = len(palette) // 3
        image = Image.frombytes(
            "RGB",
            (16, (count + 15) // 16),
            bytes(palette).ljust(((count + 15) // 16) * 48, b"\0"),
        )
        return image.resize(
            (image.width * 8, image.height * 8), Image.Resampling.NEAREST
        )
    if codec == "nxc.green-beret.scenery@1":
        chunks = []
        offset = 0
        for n, expected in zip(p["packed_lengths"], p["decoded_lengths"], strict=True):
            block = nxc.unzx0(data[offset : offset + n])
            if len(block) != expected:
                raise ValueError("Unexpected decoded chunk size")
            chunks.append(block)
            offset += n
        if offset != len(data):
            raise ValueError("Unexpected packed length")
        tiles = b"".join(chunks[: p["tile_chunks"]])
        mapping = b"".join(chunks[p["tile_chunks"] :])
        if len(mapping) != 2 * p["rows"] * p["columns"]:
            raise ValueError("Unexpected map length")
        ids = [
            int.from_bytes(mapping[i : i + 2], "little")
            for i in range(0, len(mapping), 2)
        ]
        order = [
            ids[x * p["rows"] + y]
            for y in range(p["rows"])
            for x in range(p["columns"])
        ]
        image = tiles_image(tiles, order, p["columns"], p["rows"], 8)
        image.putpalette(next_palette(read_spans(banks, [p["palette"]])))
        return image
    if codec == "nxc.next-indexed-tiles@1":
        count = p["columns"] * p["rows"]
        if len(data) != count * p["tile_size"] ** 2:
            raise ValueError("Unexpected tile data length")
        image = tiles_image(data, range(count), p["columns"], p["rows"], p["tile_size"])
        image.putpalette(next_palette(read_spans(banks, [p["palette"]])))
        return image
    raise ValueError(f"Unsupported image codec {codec}")


def ay_phrases(data, base):
    def word(pos):
        if pos < 0 or pos + 2 > len(data):
            raise ValueError("AY pointer beyond song")
        return int.from_bytes(data[pos : pos + 2], "little")

    count, sequence = word(0), word(2) - base
    dictionaries = [word(4 + 2 * r) - base for r in range(14)]
    for tick in range(count):
        pointers = [word(sequence + (tick // 16) * 6 + 2 * i) - base for i in range(3)]
        indices = []
        for pointer, width in zip(pointers, (4, 2, 8)):
            if not 0 <= pointer <= len(data) - width:
                raise ValueError("Invalid AY phrase group")
            indices.extend(data[pointer : pointer + width])
        positions = [dictionaries[r] + 16 * indices[r] + tick % 16 for r in range(14)]
        if any(pos < 0 or pos >= len(data) for pos in positions):
            raise ValueError("Invalid AY phrase pointer")
        yield [data[pos] for pos in positions]


def turrican_stream(packed, count):
    ring = bytearray(2048)
    data = bytearray()
    cursor = 0
    while len(data) < count:
        token = packed[cursor]
        cursor += 1
        if token < 128:
            length = token + 1
            literal = packed[cursor : cursor + length]
            if len(literal) != length:
                raise ValueError("Truncated literal")
            cursor += length
            for value in literal:
                ring[len(data) % 2048] = value
                data.append(value)
        else:
            if cursor + 2 > len(packed):
                raise ValueError("Truncated match")
            distance = int.from_bytes(packed[cursor : cursor + 2], "little")
            cursor += 2
            for _ in range((token & 127) + 3):
                value = ring[(len(data) - distance) % 2048]
                ring[len(data) % 2048] = value
                data.append(value)
    if len(data) != count:
        raise ValueError("Stream crossed its frame boundary")
    return data, cursor


def turrican_frames(asset, banks):
    spans = iter(asset["spans"])
    for frames in asset["params"]["segments"]:
        streams = []
        for width in (2, 2, 2, 1, 1, 1, 4, 1):
            packed = read_spans(banks, [next(spans)])
            data, used = turrican_stream(packed, frames * width)
            if used != len(packed):
                raise ValueError("Trailing bytes in compressed stream")
            streams.append(data)
        periods = [0, 0, 0]
        for tick in range(frames):
            regs = [0] * 14
            for chan in range(3):
                delta = streams[chan][2 * tick : 2 * tick + 2]
                periods[chan] = (
                    periods[chan] + int.from_bytes(delta, "little")
                ) & 65535
                regs[2 * chan : 2 * chan + 2] = periods[chan].to_bytes(2, "little")
                volume = streams[3 + chan][tick]
                regs[8 + chan] = volume & 31
                regs[7] |= ((volume >> 5) & 1) << chan | ((volume >> 6) & 1) << (
                    chan + 3
                )
            regs[6], regs[11], regs[12], regs[13] = streams[6][4 * tick : 4 * tick + 4]
            yield regs + [streams[7][tick]]
    if next(spans, None) is not None:
        raise ValueError("Unused song spans")


def ay_packets(data):
    regs = bytearray(14)
    pos = 0
    while pos < len(data):
        regs[13] = 255
        while data[pos] != 255:
            register = data[pos]
            if register >= 14:
                raise ValueError("Invalid AY register")
            regs[register] = data[pos + 1]
            pos += 2
        pos += 1
        yield bytes(regs)


def slot_text(codec, params, data):
    glyphs, first = params["glyphs"], params["first"]
    if (not glyphs or first < 0 or first + len(glyphs) > 256
            or len(set(glyphs)) != len(glyphs) or any(ch in glyphs for ch in "\r\n")):
        raise ValueError("Invalid one-byte glyph map")
    if codec == "nxcr.text-slot@1":
        if params["end"] == "terminator":
            end = params["terminator"]
            if first <= end < first + len(glyphs) or end not in data:
                raise ValueError("Invalid or missing text terminator")
            data = data[:data.index(end)]
        elif params["end"] == "length-u8" and data and data[0] <= len(data) - 1:
            data = data[1:1 + data[0]]
        else:
            raise ValueError("Invalid text length or end convention")
    if any(byte < first or byte >= first + len(glyphs) for byte in data):
        raise ValueError("Text contains an unmapped glyph")
    result = "".join(glyphs[byte - first] for byte in data)
    if codec == "nxcr.text@1":
        pad = params["pad"]
        if len(pad) != 1 or pad not in glyphs:
            raise ValueError("Invalid text padding glyph")
        result = result.rstrip(pad)
    return result


def export(asset, banks, nex, first_file, target, output, patch=None):
    if asset["codec"] in ("nxcr.text@1", "nxcr.text-slot@1"):
        text = slot_text(asset["codec"], asset["params"], read_spans(banks, asset["spans"]))
        output.write_bytes((text + "\n").encode("utf-8"))
        return
    if asset["codec"] == "nxc.trainers@1":
        if patch is None:
            raise ValueError("The trainer table requires its released patch")
        with output.open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["trainer", "name", "poke", "bank", "offset", "value"])
            for i, (_, name, pokes) in enumerate(nxc.trainers(patch), 1):
                for j, (bank, offset, value) in enumerate(pokes, 1):
                    writer.writerow([i, name, j, bank, offset, value])
        return
    if asset["codec"] in (
        "nxc.ay-register-frames@1",
        "nxc.wizball.ay-phrases@1",
        "nxc.turrican-ii.ay-streams@1",
        "nxc.commando.ay-packets@1",
    ):
        data = read_spans(banks, asset["spans"])
        drums = asset["codec"] == "nxc.turrican-ii.ay-streams@1"
        if asset["codec"] == "nxc.commando.ay-packets@1":
            frames = ay_packets(data)
        elif drums:
            frames = turrican_frames(asset, banks)
        elif asset["codec"] == "nxc.wizball.ay-phrases@1":
            frames = ay_phrases(data, asset["params"]["address"])
        else:
            if len(data) % 16:
                raise ValueError("AY frame boundary mismatch")
            frames = (data[i : i + 14] for i in range(0, len(data), 16))
        with output.open("w", newline="", encoding="ascii") as f:
            w = csv.writer(f)
            w.writerow(
                ["frame"]
                + [f"R{i}" for i in range(14)]
                + (["drum_event"] if drums else [])
            )
            for i, frame in enumerate(frames):
                w.writerow([i] + list(frame))
    else:
        preview_image(asset, banks, nex, first_file, target).save(output, format="PNG")


def options(view):
    result = {"toggles": []}
    for s in view["sets"]:
        if s["kind"].startswith("toggle"):
            result["toggles"].append(s["name"])
        else:
            result[s["kind"]] = s["name"]
    return result


def whole(argv):
    """export: every asset of the patch and its .nxb into a folder; import: that folder read back into a new patch."""
    from nxcr_project import RecipeProject

    ap = argparse.ArgumentParser(prog="nxcr_preview.py " + argv[0], description=whole.__doc__)
    ap.add_argument("patch", type=Path)
    ap.add_argument("original", type=Path, nargs="+")
    if argv[0] == "export":
        ap.add_argument("--to", required=True, type=Path, help="an empty folder")
    else:
        ap.add_argument("--from", dest="folder", required=True, type=Path, help="an export folder")
        ap.add_argument("--output", required=True, type=Path, help="the new patch (.nxc); its .nxcr, .nxb, .nfo beside")
    args = ap.parse_args(argv[1:])
    try:
        project = RecipeProject(args.patch, args.original)
        if argv[0] == "export":
            done = project.export_all(args.to)
            print(f"Exported {len(done)} assets of {len(project.assets)} to {args.to}.")
            for aid in project.pending():
                print(f"Not exported: {aid} ({project.assets[aid]['codec']}): no exporter here.")
            return
        changed = project.read_folder(args.folder)
        written = project.save(changed, args.output)
    except (ValueError, OSError, nxc.Wrong) as exc:
        ap.error(str(exc))
    print(("Changed: " + ", ".join(sorted(changed)) if changed else "Nothing changed: the same bytes.")
          + " Wrote " + ", ".join(written.values()) + ".")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] in ("export", "import"):
        return whole(argv)
    from nxcr_project import RecipeProject

    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("patch", type=Path)
    ap.add_argument("asset")
    ap.add_argument("original", type=Path, nargs="+")
    ap.add_argument("--output", required=True, type=Path)
    args = ap.parse_args(argv)
    try:
        project = RecipeProject(args.patch, args.original)
    except (ValueError, OSError, nxc.Wrong) as exc:
        ap.error(str(exc))
    asset = project.assets.get(args.asset)
    if asset is None:
        ap.error(f"The recipe has no asset {args.asset}")
    if not project.exportable(args.asset):
        ap.error(f"No exporter here for {args.asset} ({asset['codec']}) with this original")
    if args.output.suffix.lower() != Path(asset["file"]).suffix:
        ap.error("Output extension must match the recipe filename")
    if args.output.resolve() in {
        p.resolve()
        for p in [args.patch, args.patch.with_suffix(".nxcr"), *args.original, *project.pack_paths.values()]
    }:
        ap.error("Choose an output distinct from the inputs")
    try:
        data = project.export(args.asset)
    except (ValueError, nxc.Wrong) as exc:
        ap.error(str(exc))
    with TemporaryDirectory(dir=args.output.parent) as tmp:
        staged = Path(tmp) / "preview"
        staged.write_bytes(data)
        staged.replace(args.output)


if __name__ == "__main__":
    main()
