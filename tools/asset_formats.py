"""File codecs for mapped Spectrum artwork and fixed-size data rows."""
import csv
import io
from PIL import Image


def boxes(asset):
    """(bank offset, source width, height, sheet x, sheet y) in file order."""
    columns = asset["columns"]
    if asset["type"] == "frames":
        cw, ch = asset["cell"]
        for i, (offset, width, height) in enumerate(asset["frames"]):
            yield offset, width, height, i % columns * cw, i // columns * ch
    else:
        for i, offset in enumerate(asset["tiles"]):
            yield offset, 8, 8, i % columns * 8, i // columns * 8


def spans(asset):
    if asset["type"] in ("text", "map"):
        return [(asset["offset"], asset["length"])]
    if asset["type"] == "dialogue":
        return [tuple(p) for row in asset["messages"] for p in row["parts"] if isinstance(p, list)]
    if asset["type"] == "table":
        return [(offset, length) for _, offset, length in asset["rows"]]
    return [(offset, width // 8 * height) for offset, width, height, _, _ in boxes(asset)]


def picture(asset, data):
    entries = list(boxes(asset))
    cw, ch = asset.get("cell", (8, 8))
    columns = asset["columns"]
    image = Image.new("1", (min(len(entries), columns) * cw, (len(entries) + columns - 1) // columns * ch))
    start = 0
    for _, width, height, x, y in entries:
        length = width // 8 * height
        image.paste(Image.frombytes("1", (width, height), data[start:start + length]), (x, y))
        start += length
    return image


def read_picture(asset, path, size):
    with Image.open(path, formats=["PNG"]) as image:
        if image.size != size:
            raise ValueError(f"Use the exported dimensions of {size[0]} × {size[1]} pixels.")
        rgba = image.convert("RGBA")
        colours = rgba.getcolors(maxcolors=2)
        if colours is None or any(c not in ((0, 0, 0, 255), (255, 255, 255, 255)) for _, c in colours):
            raise ValueError("Use opaque black and white pixels.")
        mono = rgba.convert("1", dither=Image.Dither.NONE)
    raw = b"".join(mono.crop((x, y, x + w, y + h)).tobytes() for _, w, h, x, y in boxes(asset))
    if picture(asset, raw).tobytes() != mono.tobytes():
        raise ValueError("The edit paints outside a frame. Keep unused sheet space black.")
    return raw


def table_text(asset, data):
    out = io.StringIO(newline="")
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["row", *asset["headings"]])
    start = 0
    for label, _, size in asset["rows"]:
        writer.writerow([label, *data[start:start + size]])
        start += size
    return out.getvalue()


def read_table(asset, path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.reader(stream))
    if not rows or rows[0] != ["row", *asset["headings"]] or len(rows) != len(asset["rows"]) + 1:
        raise ValueError("Keep the exported CSV headings and row count.")
    out = bytearray()
    for cells, (label, _, size) in zip(rows[1:], asset["rows"]):
        if not cells or cells[0] != label or len(cells) != size + 1:
            raise ValueError(f"Keep row {label} and its {size} values.")
        values = [int(value) for value in cells[1:]]
        if any(v < 0 or v > 255 for v in values):
            raise ValueError(f"Row {label} needs decimal bytes from 0 to 255.")
        out.extend(values)
    return bytes(out)


def dialogue_text(asset, data):
    cursor = 0
    lines = []
    for entry in asset["messages"]:
        parts = []
        for part in entry["parts"]:
            if isinstance(part, str):
                parts.append(part)
            else:
                size = part[1]
                parts.append("".join(asset["alphabet"][i] for i in data[cursor:cursor + size]))
                cursor += size
        lines.append(entry["id"] + "\t" + "".join(parts))
    return "\n".join(lines) + "\n"


def read_dialogue(asset, path):
    import re
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    if len(lines) != len(asset["messages"]):
        raise ValueError("Keep one line per message.")
    data = bytearray()
    for line, entry in zip(lines, asset["messages"]):
        name, sep, text = line.partition("\t")
        if name != entry["id"] or not sep:
            raise ValueError(f'Keep the message ID and tab for {entry["id"]}.')
        pattern = "".join(re.escape(p) if isinstance(p, str) else "([^{}]*)" for p in entry["parts"])
        match = re.fullmatch(pattern, text)
        if not match:
            raise ValueError(f"Keep the original control markers in {name}.")
        for value, (_, size) in zip(match.groups(), (p for p in entry["parts"] if isinstance(p, list))):
            if len(value) > size or any(c not in asset["alphabet"] for c in value):
                raise ValueError(f"{name}: the text {value!r} must fit {size} stock-font characters.")
            data.extend(asset["alphabet"].index(c) for c in value.ljust(size))
    return bytes(data)


def map_cells(data):
    cells = bytearray()
    pos = 0
    while len(cells) < 2048:
        if pos >= len(data):
            raise ValueError("The map ends before the last row.")
        value = data[pos]
        pos += 1
        if value == 255:
            if pos + 2 > len(data):
                raise ValueError("The map ends inside a run.")
            count, value = data[pos:pos + 2]
            pos += 2
            cells.extend([value] * (count or 256))
        else:
            cells.append(value)
    return cells[:2048]


def map_csv(data):
    out = io.StringIO(newline="")
    writer = csv.writer(out, lineterminator="\n")
    cells = map_cells(data)
    writer.writerows(cells[i:i + 64] for i in range(0, 2048, 64))
    return out.getvalue()


def read_map(path, original, max_tile):
    from itertools import groupby
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.reader(stream))
    if len(rows) != 32 or any(len(row) != 64 for row in rows):
        raise ValueError("Use the exported 64-column, 32-row layout.")
    cells = bytes(int(v) for row in rows for v in row)
    if max(cells) > max_tile:
        raise ValueError(f"This region uses tile IDs from 0 through {max_tile}.")
    if cells == map_cells(original):
        return original
    out = bytearray()
    for value, run in groupby(cells):
        count = sum(1 for _ in run)
        while count:
            n = min(count, 256)
            if value == 255 or n >= 3:
                out.extend((255, n % 256, value))
            else:
                out.extend([value] * n)
            count -= n
    if len(out) > len(original):
        raise ValueError(f"The edited map needs {len(out)} packed bytes. Its slot holds {len(original)}.")
    return bytes(out) + original[len(out):]
