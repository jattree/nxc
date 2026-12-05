"""Resolve a WTSS region's painted tile references from the player's own RAM banks."""
from asset_formats import map_cells


def word(data, offset):
    return int.from_bytes(data[offset:offset + 2], "little")


def dictionary(bank, zone):
    at = 0x28A3 + zone * 4
    lo = word(bank, at) - 0xC000
    return bank[lo], lo + 1, word(bank, at + 2) - 0xC000


def lookup_table(bank, zone):
    split, offset, _ = dictionary(bank, zone)
    lookup = bytearray()
    while bank[offset + 1] != 255:
        start, count = bank[offset:offset + 2]
        lookup.extend((start + step) % 256 for step in range(count or 256))
        offset += 2
    lookup[0] = 4
    return split, lookup


def stamp_tiles(banks, zone, cells, lookup, cut):
    layout, objects = banks[0], banks[6]
    pos = word(objects, 0x76A + 2 * zone) - 0xC000
    count = objects[pos]
    pos += 1
    for _ in range(count):
        left, top, key = objects[pos:pos + 3]
        pos += 3
        if key >= 128:
            key = objects[pos]
            pos += 1
        at = word(objects, 0x1482 + 2 * key) - 0xC000
        at += 1 + objects[at]
        at += 1 + objects[at]
        source, width, height = objects[at:at + 3]
        left = left if left < 128 else left - 256
        top = top if top < 128 else top - 256
        for dy in range(height):
            for dx in range(width):
                x, y = left + dx, top + dy
                tile = objects[at + 3 + dy * width + dx]
                if not tile or not (0 <= x < 64 and 0 <= y < 32):
                    continue
                if source != zone:
                    other_cut, low, high = dictionary(layout, source)
                    upper = tile > other_cut
                    offset = high if upper else low
                    index = tile - other_cut - 1 if upper else tile
                    while layout[offset + 1] != 255 and index >= layout[offset + 1]:
                        index -= layout[offset + 1]
                        offset += 2
                    wanted = (layout[offset] + index) % 256
                    # The Z80 search wraps its 8-bit index to zero on a miss.
                    tile = max(0, lookup.find(bytes([wanted]), cut if upper else 0))
                cells[y * 64 + x] = tile


def resolve(banks, asset):
    zone = asset["region"]
    data = banks[asset["map_bank"]]
    start = asset["map_offset"]
    cells = map_cells(data[start:start + asset["map_length"]])
    cut, lookup = lookup_table(banks[0], zone)
    stamp_tiles(banks, zone, cells, lookup, cut)
    blocks = {}
    for tile in set(cells):
        if tile >= len(lookup):
            raise ValueError(f"Region {zone} has no terrain tile {tile}.")
        k = lookup[tile]
        high = tile > cut
        offset = 0x2864 if high else 0x2840
        while min(k, 254) >= banks[0][offset]:
            offset += 3
        base = word(banks[0], offset + 1)
        start = 0x8F0 + (int(high) * 256 + k) * 16
        blocks[tile] = [0xD40 + (base + value) * 8 for value in banks[0][start:start + 16]]
    tiles = [blocks[cells[(y // 4) * 64 + x // 4]][(y % 4) * 4 + x % 4]
             for y in range(128) for x in range(256)]
    return dict(asset, type="tiles1", columns=256, tiles=tiles)
