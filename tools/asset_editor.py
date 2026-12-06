"""Offline contributor prototype. Run without arguments for the file-picker interface."""
import argparse
import hashlib
import os
from pathlib import Path
import struct
import sys
import tempfile
import zlib

import asset_formats as formats
from asset_formats import spans
import nxc
import wtss_scenery
import wtss_recipe

RECIPE = (Path(sys.executable).with_name("WTSS.nxcr") if getattr(sys, "frozen", False)
          else Path(__file__).resolve().parents[1] / "contributors" / "wtss" / "WTSS.nxcr")


def find_recipe(patch):
    companion = Path(patch).with_suffix(".nxcr")
    if companion.is_file():
        return companion
    if RECIPE.is_file():
        return RECIPE
    raise ValueError("Select the WTSS contributor recipe or put it beside the patch.")


BASE_BLOCKS = {b"OPT1", b"TGT1", b"INF1", b"PRF1", b"ROM1", b"OUT1", b"NEX1", b"SIT1", b"BNK1"}


def literal_stream(data):
    """A single literal run in ZX0 v2. Small edits need no external compressor."""
    stream = bytearray()
    remaining = 0
    index = 0

    def bit(value):
        nonlocal remaining, index
        if remaining == 0:
            index = len(stream)
            stream.append(0)
            remaining = 8
        remaining -= 1
        stream[index] |= value << remaining

    for digit in bin(len(data))[3:]:
        bit(0)
        bit(int(digit))
    bit(1)
    stream.extend(data)
    bit(1)  # new offset
    for _ in range(8):
        bit(0)
        bit(1)
    bit(1)  # end marker
    return bytes(stream)


def atomic_write(path, data):
    path = Path(path)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as output:
        temp = Path(output.name)
    try:
        temp.write_bytes(data)
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


class ProjectFiles:
    def check_destination(self, path):
        if Path(path).resolve() in (*self.original_paths, self.input_patch, self.recipe_path):
            raise ValueError("Choose a new output file to keep the original and input patch.")

    def export(self, name, path, data=None):
        self.check_destination(path)
        asset = self.assets[name]
        if asset["type"] == "text":
            atomic_write(path, (self.text(asset, data) + "\n").encode("utf-8"))
        elif asset["type"] in ("table", "dialogue", "map"):
            atomic_write(path, self.text(asset, data).encode("utf-8"))
        else:
            self.image(asset, data).save(path, "PNG")

    def export_all(self, folder, edits=None):
        folder = Path(folder)
        if folder.exists() and any(folder.iterdir()):
            raise ValueError("Choose an empty folder for the exported assets.")
        edits = edits or {}
        folder.mkdir(parents=True, exist_ok=True)
        for name, asset in self.assets.items():
            group = asset.get("group", "assets")
            target = (folder / asset["view"] if self.is_nxcr else folder) / group
            target.mkdir(parents=True, exist_ok=True)
            ext = {"map": "csv", "table": "csv", "text": "txt", "dialogue": "txt"}.get(asset["type"], "png")
            self.export(name, target / asset.get("file", name + "." + ext), edits.get(name))

    def save(self, edits, path):
        self.check_destination(path)
        result = self.rebuild(edits)
        path = Path(path)
        created_companion = None
        if self.is_nxcr:
            if path.suffix.lower() != ".nxc":
                raise ValueError("Save the contributor patch with an .nxc extension.")
            companion = path.with_suffix(".nxcr")
            # A saved derivative reopens independently from its original folder.
            try:
                stream = companion.open("xb")
            except FileExistsError:
                if companion.read_bytes() != self.recipe_data:
                    raise ValueError("The output already has a different contributor recipe.")
            else:
                created_companion = companion
                try:
                    with stream:
                        stream.write(self.recipe_data)
                except OSError:
                    companion.unlink(missing_ok=True)
                    raise
        try:
            atomic_write(path, result)
        except OSError:
            if created_companion and not path.exists():
                created_companion.unlink(missing_ok=True)
            raise



def Project(original, patch, recipe=None):
    recipe = Path(recipe or find_recipe(patch)).resolve()
    data = recipe.read_bytes()
    doc = wtss_recipe.load_json(data)
    if doc.get("format") == "NXCR" and doc.get("recipe_id") != "nxc.wtss.ocean":
        from catalogue_editor import CatalogueProject
        return CatalogueProject(original, patch, recipe, data, doc)
    paths = original if isinstance(original, (tuple, list)) else [original]
    if len(paths) != 1 or not paths[0]:
        raise ValueError("Select the original game snapshot for this recipe.")
    return WTSSProject(paths[0], patch, recipe)


class WTSSProject(ProjectFiles):
    def __init__(self, original, patch, recipe=None):
        self.recipe_path = Path(recipe or find_recipe(patch)).resolve()
        self.recipe_data = self.recipe_path.read_bytes()
        self.recipe = wtss_recipe.load_json(self.recipe_data)
        self.game = Path(original).read_bytes()
        self.is_nxcr = self.recipe.get("format") == "NXCR"
        self.masks = None
        self.unavailable = set()
        if not self.is_nxcr:
            if self.recipe.get("version") not in (1, 2):
                raise ValueError("Unrecognised contributor recipe.")
            if hashlib.sha256(self.game).hexdigest() != self.recipe["original_sha256"]:
                raise ValueError("Select the matching Ocean 128K snapshot for this recipe.")
        self.patch = Path(patch).read_bytes()
        self.nex = nxc.apply(self.patch, game=self.game)
        self.state, self.blocks, _, _ = nxc.check_key(self.patch, self.game)
        tags = [tag for tag, _ in self.blocks]
        if set(tags) - BASE_BLOCKS or tags.count(b"TGT1") != 1 or dict(self.blocks)[b"PRF1"]:
            raise ValueError("This pilot edits single-target base patches. This patch has additional features.")
        self.fields = {}
        self.banks = nxc.nex_banks(self.nex)
        self.offsets = {}
        cursor = len(self.nex) - len(self.banks) * nxc.BANK
        for bank in self.banks:
            self.offsets[bank] = cursor
            cursor += nxc.BANK
        if self.is_nxcr:
            try:
                self.assets, self.masks, self.font_offset, self.unavailable = wtss_recipe.read_profile(
                    self.recipe, self.game, self.banks)
            except (KeyError, TypeError, IndexError) as exc:
                raise ValueError(f"Invalid WTSS contributor recipe: {exc}") from exc
            self.title = self.recipe["game"]["title"]
        else:
            self.assets = self.recipe["assets"]
            self.title = self.recipe["title"]
            self.font_offset = self.recipe.get("font_offset")
            self.check_legacy_layout()
        self.original = Path(original).resolve()
        self.original_paths = (self.original,)
        self.input_patch = Path(patch).resolve()

    def check_legacy_layout(self):
        # Refuse other builds of this game whose graphics engine or tile layout differs.
        blank = bytearray(self.nex)
        for asset in self.assets.values():
            if asset["type"] == "field":
                continue  # Aliases the source tiles already covered by the scenery sheets.
            for start, size in spans(asset):
                if not 0 <= start < start + size <= nxc.BANK:
                    raise ValueError("Invalid asset range.")
                lo = self.offsets[asset["bank"]] + start
                blank[lo:lo + size] = bytes(size)
        for offset in self.screen_cells():
            blank[offset] = 0
        if hashlib.sha256(blank).hexdigest() != self.recipe["layout_sha256"]:
            raise ValueError("This NXC uses a different build layout.")

    def resolved(self, asset):
        if asset["type"] == "field":
            zone = asset["region"]
            if zone not in self.fields:
                resolved = wtss_scenery.resolve(self.banks, asset)
                if self.masks is not None:
                    wtss_recipe.check_footprint(resolved, self.masks)
                self.fields[zone] = resolved
            return self.fields[zone]
        return asset

    def asset_bytes(self, asset):
        asset = self.resolved(asset)
        bank = self.banks[asset["bank"]]
        return b"".join(bank[start:start + size] for start, size in spans(asset))

    def screen_cells(self):
        for asset in self.assets.values():
            if "screen_offset" in asset:
                for col in range(asset["length"]):
                    for row in range(8):
                        yield self.offsets[5] + asset["screen_offset"] + col + 256 * row

    def image(self, asset, data=None):
        return formats.picture(self.resolved(asset), self.asset_bytes(asset) if data is None else data)

    def text(self, asset, data=None):
        values = self.asset_bytes(asset) if data is None else data
        if asset["type"] == "map":
            return formats.map_csv(values)
        if asset["type"] == "dialogue":
            return formats.dialogue_text(asset, values)
        if asset["type"] == "table":
            return formats.table_text(asset, values)
        text = "".join(asset["alphabet"][i] for i in values).rstrip(" ")
        if asset.get("leading_zero") and text.startswith("O"):
            return "0" + text[1:]
        return text

    def read_edit(self, name, path):
        asset = self.assets[name]
        if asset.get("access") == "preview":
            raise ValueError("This asset is available for preview only.")
        if asset["type"] == "text":
            text = Path(path).read_text(encoding="utf-8-sig").removesuffix("\n")
            if asset.get("leading_zero") and text.startswith("0"):
                text = "O" + text[1:]
            if len(text) > asset["length"] or any(c not in asset["alphabet"] for c in text):
                raise ValueError(f'Use up to {asset["length"]} characters from {asset["alphabet"]!r}.')
            return bytes(asset["alphabet"].index(c) for c in text.ljust(asset["length"]))
        if asset["type"] == "map":
            return formats.read_map(Path(path), self.asset_bytes(asset), asset["max_tile"])
        if asset["type"] == "dialogue":
            return formats.read_dialogue(asset, Path(path))
        if asset["type"] == "table":
            return formats.read_table(asset, Path(path))
        return formats.read_picture(self.resolved(asset), path, self.image(asset).size)

    def rebuild(self, edits):
        if edits and self.unavailable:
            raise ValueError("This editor cannot verify write independence for unsupported assets.")
        changed = bytearray(self.nex)
        writes = {}
        for name, data in edits.items():
            asset = self.resolved(self.assets[name])
            if asset.get("access") == "preview":
                raise ValueError("Preview-only asset.")
            cursor = 0
            for start, size in spans(asset):
                lo = self.offsets[asset["bank"]] + start
                for address, value in enumerate(data[cursor:cursor + size], lo):
                    if value == self.nex[address]:
                        continue
                    if address in writes and writes[address] != value:
                        raise ValueError("Two edited frames change the same shared source byte differently.")
                    writes[address] = value
                cursor += size
            if cursor != len(data):
                raise ValueError("Asset size changed.")
        for address, value in writes.items():
            changed[address] = value
        # A snapshot already displays the control menu when play starts. Refresh its
        # persisted pixels only when the corresponding source text or glyph changes.
        if self.font_offset is not None:
            font = self.offsets[2] + self.font_offset
            for asset in self.assets.values():
                if "screen_offset" not in asset:
                    continue
                for col in range(asset["length"]):
                    source = self.offsets[asset["bank"]] + asset["offset"] + col
                    glyph = font + 8 * changed[source]
                    old_glyph = font + 8 * self.nex[source]
                    for row in range(8):
                        if changed[glyph + row] != self.nex[old_glyph + row]:
                            address = self.offsets[5] + asset["screen_offset"] + col + row * 256
                            changed[address] = changed[glyph + row]
        if changed == self.nex:
            return self.patch
        original_banks = nxc.Z80Snapshot(self.game).banks
        sites = []
        for bank, contents in nxc.nex_banks(changed).items():
            if bank in original_banks:
                sites.extend(nxc.residual_sites(contents, original_banks[bank], bank))
        table = struct.pack("<H", len(sites)) + b"".join(
            struct.pack("<BHH", bank, offset, len(data)) + data for bank, offset, data in sites)
        if len(table) > nxc.SITE_TABLE_MAX:
            raise ValueError("These edits exceed the NXC site table limit.")
        replace = {
            b"SIT1": self.state.block(b"SIT1")(literal_stream(table)) if sites else b"",
            b"OUT1": self.state.block(b"OUT1")(struct.pack("<II", zlib.crc32(changed), len(changed))),
        }
        result = nxc.seal(self.patch[:nxc.CHECK_AT], [(t, replace.get(t, d)) for t, d in self.blocks], self.state)
        if nxc.apply(result, game=self.game) != changed:
            raise ValueError("The saved patch did not reproduce the edited game.")
        return result



def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["list", "export", "export-all", "import"], nargs="?")
    parser.add_argument("--original", type=Path, action="append", help="Repeat for multi-file games.")
    parser.add_argument("--patch", type=Path)
    parser.add_argument("--recipe", type=Path)
    parser.add_argument("--asset")
    parser.add_argument("--file", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.action is None:
        from asset_editor_ui import launch
        launch(args.recipe, args.original, args.patch)
        return
    if args.recipe and not args.patch:
        args.patch = args.recipe.with_suffix(".nxc")
    if not args.patch:
        parser.error("Select --original and --patch.")
    project = Project(args.original, args.patch, args.recipe)
    if args.action == "list":
        if hasattr(project, "overview"):
            for key in project.views:
                print(project.overview(key))
        for key, asset in project.assets.items():
            print(key, asset["label"])
        return
    if hasattr(project, "game") and project.game is None:
        parser.error("Attach the matching original game files to export or import.")
    if args.action == "export-all":
        if not args.out:
            parser.error("Select an empty --out directory.")
        project.export_all(args.out)
        return
    if args.asset not in project.assets or not args.file:
        parser.error("Select --asset and --file.")
    if args.action == "export":
        project.export(args.asset, args.file)
    elif args.out:
        project.save({args.asset: project.read_edit(args.asset, args.file)}, args.out)
    else:
        parser.error("Select --out for the edited patch.")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, nxc.Wrong) as exc:
        raise SystemExit(str(exc))
