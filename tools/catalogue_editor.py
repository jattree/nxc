"""Offline catalogue reader and indexed NZS backdrop editor."""

import hashlib
import struct
import zlib
from pathlib import Path

import nxc
from asset_editor import ProjectFiles
from PIL import Image
from wtss_recipe import check_span, guarded_mask, validate_recipe

TILES = "nxc.nzs.backdrop-tiles@1"
KINDS = {**nxc.KIND_NAMES_SET, nxc.KIND_TOGGLE_LOGIC: "toggle-logic"}
CATEGORIES = [
    "sprites",
    "masks",
    "animations",
    "tiles",
    "maps",
    "playfields",
    "palettes",
    "hud",
    "inventory",
    "title",
    "menus",
    "fonts",
    "text",
    "translations",
    "music",
    "sfx",
    "trainers",
    "options",
]


def options(view):
    args = {"toggles": []}
    for s in view["sets"]:
        if s["kind"] in ("toggle", "toggle-logic"):
            args["toggles"].append(s["name"])
        else:
            args[s["kind"]] = s["name"]
    return args


def match_files(doc, originals):
    paths = list(dict.fromkeys(Path(p).resolve() for p in originals))
    parts = [p.read_bytes() for p in paths]
    signatures = [(len(d), hashlib.sha256(d).hexdigest()) for d in parts]
    for tid, target in doc["targets"].items():
        expected = [(f["size"], f["sha256"]) for f in target["files"]]
        if sorted(expected) != sorted(signatures):
            continue
        remaining = list(range(len(paths)))
        order = []
        for sig in expected:
            i = next(i for i in remaining if signatures[i] == sig)
            remaining.remove(i)
            order.append(i)
        kinds = [nxc.kind_of_name("game." + f["kind"]) for f in target["files"]]
        payload = (
            parts[order[0]]
            if len(order) == 1
            else nxc.FileSet([parts[i] for i in order], kinds)
        )
        return tid, tuple(paths[i] for i in order), payload
    choices = [
        " + ".join(f["name"] for f in t["files"]) for t in doc["targets"].values()
    ]
    raise ValueError(
        "Select all the files from one matching original release:\n"
        + "\n".join(choices)
    )


class CatalogueProject(ProjectFiles):
    is_nxcr = True

    def __init__(self, original, patch, recipe, data, doc):
        validate_recipe(doc)
        self.recipe, self.recipe_data, self.recipe_path = doc, data, recipe
        self.input_patch = Path(patch).resolve()
        self.patch = self.input_patch.read_bytes()
        self.title = doc["game"]["title"]
        entries = nxc.sets(self.patch) + nxc.big_sets(self.patch)
        streams = {
            s["stream"]: (KINDS.get(s["kind"]), s["name"].decode()) for s in entries
        }
        catalogue = doc.get("catalogue", {})
        if (
            not doc["assets"]
            and catalogue.get("patch_sha256")
            and hashlib.sha256(self.patch).hexdigest() != catalogue["patch_sha256"]
        ):
            raise ValueError(
                "This patch differs from the release identified by the catalogue."
            )
        if doc.get("requires"):
            raise ValueError("This recipe needs unsupported editor capabilities.")
        self.target_id, self.original_paths, self.game = None, (), None
        if original:
            originals = original if isinstance(original, (tuple, list)) else [original]
            self.target_id, self.original_paths, self.game = match_files(doc, originals)
            self.opened = nxc.check_key(self.patch, self.game)
        self.original = self.original_paths
        self.views = {}
        self.bank_views = {}
        for key, view in doc["views"].items():
            if not set(view["targets"]) <= doc["targets"].keys():
                raise ValueError(f"Unknown original target in view {key}")
            if self.target_id and self.target_id not in view["targets"]:
                continue
            if any(
                streams.get(s["stream"]) != (s["kind"], s["name"]) for s in view["sets"]
            ):
                raise ValueError(f"Patch options differ from the recipe in view {key}")
            self.views[key] = view
            if self.game is None or view.get("requires"):
                continue
            if view["base"] == "plain":
                if view["sets"]:
                    raise ValueError("Plain-game option sets require a newer editor.")
                banks = nxc.game_snapshot(self.opened, self.game).banks
            else:
                banks = nxc.nex_banks(
                    nxc.apply(self.patch, game=self.game, **options(view))
                )
            guarded_mask(view, banks)
            if doc["assets"]:
                self.bank_views[key] = banks
        if not self.views:
            raise ValueError("No recipe view covers this original.")
        self.assets, self.unavailable = {}, set()
        destinations = set()
        for key, item in doc["assets"].items():
            if item["view"] not in doc["views"]:
                raise ValueError(f"Unknown asset view for {key}")
            destination = (item["view"], item["kind"], item["file"])
            if destination in destinations or item["file"].split(".")[0].upper() in {
                "CON",
                "PRN",
                "AUX",
                "NUL",
                *(f"{p}{i}" for p in ("COM", "LPT") for i in range(1, 10)),
            }:
                raise ValueError(f"Invalid or duplicate export filename for {key}")
            destinations.add(destination)
            if item["view"] not in self.views:
                continue
            if not self.supports(item):
                self.unavailable.add(key)
                continue
            if self.game is not None:
                self.check_tile(item)
            self.assets[key] = dict(item, group=item["kind"], type="tiles")
        self.trainers = [name for _, name, _ in nxc.trainers(self.patch)]
        self.rules = [
            nxc.rule_text(self.patch, rule) for rule in nxc.rules_of(self.patch) or ()
        ]

    def supports(self, item):
        return (
            item["codec"] == TILES
            and item["kind"] == "playfields"
            and not item.get("requires")
            and not item.get("depends_on")
            and not any(v.get("requires") for v in self.views.values())
            and len(item["spans"]) == 1
            and item.get("access") == "editable"
            and isinstance(item.get("owner"), int)
            and [s["stream"] for s in self.views[item["view"]]["sets"]]
            == [item["owner"]]
        )

    def check_tile(self, item):
        (span,) = item["spans"]
        b, at, size = span["bank"], span["offset"], span["length"]
        if (
            size % 128
            or not {"palette_bank", "palette_offset"} <= item["params"].keys()
        ):
            raise ValueError("Invalid backdrop tile or palette layout.")
        params = item["params"]
        if not all(type(params[k]) is int for k in ("palette_bank", "palette_offset")):
            raise ValueError("Invalid tile palette address.")
        for vid, view in self.views.items():
            if item["owner"] not in {s["stream"] for s in view["sets"]}:
                continue
            banks = self.bank_views[vid]
            check_span(b, at, size, banks)
            if not any(
                s["bank"] == b
                and s["offset"] <= at
                and at + size <= s["offset"] + s["length"]
                for s in view["mask"]
            ):
                raise ValueError(
                    "Tile sheet lies outside an affected view's editable region."
                )
            p = item["params"]
            check_span(p["palette_bank"], p["palette_offset"], 32, banks)

    def for_view(self, item, vid):
        return item["view"] == vid or any(
            item["owner"] == s["stream"] for s in self.views[vid]["sets"]
        )

    def overview(self, vid):
        view = self.views[vid]
        names = [s["name"] for s in view["sets"]]
        lines = [
            ("Enhanced build" if view["base"] == "enhanced" else "Original game")
            + (" · " + " + ".join(names) if names else "")
        ]
        coverage = {}
        for cat in CATEGORIES:
            status = view["coverage"].get(cat, "unchecked")
            coverage.setdefault(status, []).append(cat)
        coverage_labels = {
            "unmapped": "Awaiting mapping",
            "unchecked": "Unchecked",
            "complete": "Mapped",
            "partial": "Partly mapped",
            "not-applicable": "Absent",
        }
        for status, cats in coverage.items():
            lines.append(coverage_labels[status] + " · " + ", ".join(cats))
        available = [a for a in self.assets.values() if self.for_view(a, vid)]
        if available:
            lines.append(f"Editable assets · {len(available)}")
        if self.trainers:
            lines.append("Trainers · " + ", ".join(self.trainers))
        if self.rules:
            lines.append("Option rules · " + ", ".join(self.rules))
        if self.unavailable:
            lines.append("Unsupported assets · " + ", ".join(sorted(self.unavailable)))
        if self.game is None:
            named = [
                " + ".join(f["name"] for f in self.recipe["targets"][k]["files"])
                for k in view["targets"]
            ]
            lines.append("Matching originals · " + " or ".join(named))
        elif view.get("requires"):
            lines.append("This view needs an unsupported editor capability.")
        else:
            lines.append("Original and layout verified.")
        return "\n".join(lines)

    def asset_bytes(self, asset):
        (s,) = asset["spans"]
        return self.bank_views[asset["view"]][s["bank"]][
            s["offset"] : s["offset"] + s["length"]
        ]

    def image(self, asset, data=None):
        raw = self.asset_bytes(asset) if data is None else data
        p = asset["params"]
        palette = self.bank_views[asset["view"]][p["palette_bank"]]
        cols = palette[p["palette_offset"] : p["palette_offset"] + 32]
        rgb = []
        for first, second in zip(cols[::2], cols[1::2]):
            colour = (first << 1) | (second & 1)
            rgb.extend(((colour >> shift) & 7) * 255 // 7 for shift in (6, 3, 0))
        im = Image.new("P", (16, len(raw) // 8))
        im.putpalette(rgb)
        for i, value in enumerate(raw):
            tile, local = divmod(i, 128)
            x, pair = divmod(local, 8)
            y = tile * 16 + pair * 2
            im.putpixel((x, y), value >> 4)
            im.putpixel((x, y + 1), value & 15)
        return im

    def read_edit(self, key, path):
        with Image.open(path) as im:
            length = self.assets[key]["spans"][0]["length"]
            if (
                im.format != "PNG"
                or im.mode != "P"
                or im.size != (16, length // 8)
                or im.getextrema()[1] > 15
            ):
                raise ValueError(
                    "Use the exported indexed PNG dimensions and palette indices 0–15."
                )
            return bytes(
                im.getpixel((x, top + y)) << 4 | im.getpixel((x, top + y + 1))
                for top in range(0, im.height, 16)
                for x in range(16)
                for y in range(0, 16, 2)
            )

    def rebuild(self, edits):
        if not self.game:
            raise ValueError("Attach the matching original files before saving.")
        edits = {
            k: v for k, v in edits.items() if self.asset_bytes(self.assets[k]) != v
        }
        if not edits:
            return self.patch
        if self.unavailable or any(v.get("requires") for v in self.views.values()):
            raise ValueError(
                "Cannot verify edits alongside unsupported assets or views."
            )
        owners = {self.assets[k]["owner"] for k in edits}
        if len(owners) != 1:
            raise ValueError("Saving edits to multiple option owners is unsupported.")
        owner = owners.pop()
        name = next(
            (
                s["name"].decode()
                for s in nxc.sets(self.patch)
                if s["stream"] == owner and s["kind"] == nxc.KIND_TOGGLE
            ),
            None,
        )
        if not name:
            raise ValueError("The tiles require a SET2 toggle owner.")
        base = nxc.nex_banks(nxc.apply(self.patch, game=self.game))
        owned = nxc.apply(self.patch, game=self.game, toggles=[name])
        writes = {}
        for k, raw in edits.items():
            (s,) = self.assets[k]["spans"]
            if len(raw) != s["length"]:
                raise ValueError("Tile sheet size changed.")
            for i, (old, new) in enumerate(zip(self.asset_bytes(self.assets[k]), raw)):
                if old != new:
                    loc = s["bank"], s["offset"] + i
                    if loc in writes and writes[loc] != new:
                        raise ValueError("Edits conflict on a shared tile.")
                    writes[loc] = new

        def edited_build(build):
            banks = nxc.nex_banks(build)
            pos = len(build) - len(banks) * nxc.BANK
            starts = {b: pos + i * nxc.BANK for i, b in enumerate(banks)}
            output = bytearray(build)
            for (b, offset), value in writes.items():
                output[starts[b] + offset] = value
            return bytes(output)

        updated = edited_build(owned)
        new_banks = nxc.nex_banks(updated)
        state, blocks = self.opened[:2]
        output = []
        for tag, data in blocks:
            if tag == nxc.SET_TAG and data[0] == owner:
                end = 5 + data[4]
                header = data[:end] + nxc.set_use(state, owner, nxc.SET_CRC_INDEX)(
                    struct.pack("<I", zlib.crc32(updated))
                )
                pos = end + 4
                records = {}
                while pos < len(data):
                    bank, size = struct.unpack_from("<BH", data, pos)
                    records[bank] = data[pos : pos + 3 + size]
                    pos += 3 + size
                for bank in sorted({b for b, offset in writes}):
                    chunk = nxc.make_chunk(base[bank], new_banks[bank])
                    if chunk:
                        stream = nxc.set_use(state, owner, bank)(nxc.zx0(chunk))
                        records[bank] = struct.pack("<BH", bank, len(stream)) + stream
                    else:
                        records.pop(bank, None)
                data = header + b"".join(records.values())
            output.append((tag, data))
        result = nxc.with_pak(
            nxc.seal(self.patch[: nxc.CHECK_AT], output, state), self.game
        )
        for view in self.views.values():
            if view["base"] == "plain":
                continue
            args = options(view)
            expected = nxc.apply(self.patch, game=self.game, **args)
            if owner in {s["stream"] for s in view["sets"]}:
                expected = edited_build(expected)
            if nxc.apply(result, game=self.game, **args) != expected:
                raise ValueError("The edited patch failed option verification.")
        return result
