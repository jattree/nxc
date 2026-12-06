"""Read the NXCR 1.x WTSS profile and resolve it into the native asset codecs."""
from graphlib import TopologicalSorter
import hashlib
import json
import re
from pathlib import Path
import sys

from jsonschema import Draft202012Validator
from asset_formats import spans

ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
SCHEMA = ROOT / "spec" / "NXCR-1.0.schema.json"
CODECS = {f"nxc.wtss.{name}@1": name for name in ("tiles1", "frames", "text", "dialogue", "table", "map", "field")}
CAPABILITIES = {"nxc.wtss.start-screen@1"}


def unique_members(pairs):
    obj = dict(pairs)
    if len(pairs) != len(obj):
        raise ValueError("Duplicate field in contributor recipe.")
    return obj


def load_json(data):
    def invalid(number):
        raise ValueError(f"Invalid JSON number: {number}")
    return json.loads(data.decode("utf-8"), object_pairs_hook=unique_members, parse_constant=invalid)


def check_span(bank, offset, length, banks):
    if bank not in banks or not 0 <= offset < offset + length <= len(banks[bank]):
        raise ValueError(f"Recipe span outside bank {bank}: {offset} + {length}")


def guarded_mask(view, banks):
    masks = {b: bytearray(len(data)) for b, data in banks.items()}
    for s in view["mask"]:
        bank, start, length = s["bank"], s["offset"], s["length"]
        check_span(bank, start, length, banks)
        masks[bank][start:start + length] = b"\x01" * length
    digest = hashlib.sha256()
    for number, bank in sorted(banks.items()):
        digest.update(bytes([number]))
        digest.update(bytes(0 if m else v for v, m in zip(bank, masks[number])))
    if digest.hexdigest() != view["banks_sha256"]:
        raise ValueError("This patch has a different bank layout from the contributor recipe.")
    return masks


def check_footprint(asset, masks):
    bank = asset["bank"]
    for start, size in spans(asset):
        check_span(bank, start, size, masks)
        if 0 in masks[bank][start:start + size]:
            raise ValueError("Asset points outside the editable layout mask.")


def native_asset(key, item, items):
    kind = CODECS.get(item["codec"])
    if kind is None:
        raise ValueError(f"Unsupported codec {item['codec']} for {key}.")
    p = item["params"]
    src = item["spans"]
    out = dict(type=kind, label=item["label"], group=item["kind"], view=item["view"],
               file=item["file"], access=item["access"])
    if kind == "field":
        # Read coordinates from the named packed-map asset, and paint the graphics in bank 4.
        map_id = p["map"]
        if src or map_id not in item.get("depends_on", []) or items[map_id]["codec"] != "nxc.wtss.map@1":
            raise ValueError("A playfield must depend on its packed region map.")
        loc, = items[map_id]["spans"]
        if p["region"] not in (*range(1, 12), 13):
            raise ValueError("Unsupported WTSS region.")
        return dict(out, bank=4, region=p["region"], map_bank=loc["bank"],
                    map_offset=loc["offset"], map_length=loc["length"])

    banks = {s["bank"] for s in src}
    if len(banks) != 1:
        raise ValueError("The WTSS codec requires spans in one bank.")
    out["bank"] = banks.pop()
    if kind == "tiles1":
        out.update(columns=p["columns"], tiles=[s["offset"] for s in src])
    elif kind == "frames":
        out.update(cell=p["cell"], columns=p["columns"],
                   frames=[[s["offset"], *size] for s, size in zip(src, p["sizes"], strict=True)])
        if any(w <= 0 or w % 8 or h <= 0 or w > out["cell"][0] or h > out["cell"][1]
               for _, w, h in out["frames"]):
            raise ValueError("A sprite frame does not fit its cell.")
    elif kind in ("text", "map"):
        s, = src
        out.update(offset=s["offset"], length=s["length"])
        if kind == "map":
            out["max_tile"] = p["max_tile"]
        else:
            out["alphabet"] = p["alphabet"]
            for opt in ("screen_offset", "leading_zero"):
                if opt in p:
                    out[opt] = p[opt]
    elif kind == "table":
        out.update(headings=p["headings"], rows=[[name, s["offset"], s["length"]]
                   for name, s in zip(p["rows"], src, strict=True)])
    elif kind == "dialogue":
        locations = iter(src)
        messages = []
        for msg in p["messages"]:
            parts = []
            for part in msg["parts"]:
                if isinstance(part, str):
                    parts.append(part)
                else:
                    loc = next(locations, None)
                    if loc is None or loc["length"] != part:
                        raise ValueError("Dialogue fragment length differs from its span.")
                    parts.append([loc["offset"], part])
            messages.append({"id": msg["id"], "parts": parts})
        out.update(alphabet=p["alphabet"], messages=messages)
    if kind in ("tiles1", "frames") and (type(out["columns"]) is not int or out["columns"] < 1):
        raise ValueError("Invalid sheet column count.")
    if spans(out) != [(s["offset"], s["length"]) for s in src]:
        raise ValueError("The recipe geometry differs from its declared spans.")
    return out


def validate_recipe(doc):
    version = doc.get("format_version", "")
    if not isinstance(version, str) or not version.startswith("1.") or not version[2:].isdecimal():
        raise ValueError("Unsupported NXCR major version.")
    # Apply the known structural rules to newer compatible 1.x documents too.
    validator = Draft202012Validator(json.loads(SCHEMA.read_text(encoding="utf-8")))
    error = next(validator.iter_errors(dict(doc, format_version="1.0")), None)
    if error:
        raise ValueError(f"Invalid NXCR at {error.json_path}: {error.message}")


def read_profile(doc, original, banks):
    validate_recipe(doc)
    if doc["recipe_id"] != "nxc.wtss.ocean" or set(doc["views"]) != {"base"}:
        raise ValueError("This editor supports the WTSS base contributor recipe.")
    view = doc["views"]["base"]
    if view["base"] != "enhanced" or view["sets"]:
        raise ValueError("Unsupported WTSS option selection.")
    if set(doc.get("requires", []) + view.get("requires", [])) - CAPABILITIES:
        raise ValueError("This recipe needs editor capabilities unavailable in this build.")
    digest = hashlib.sha256(original).hexdigest()
    originals = [doc["targets"][t]["files"] for t in view["targets"]]
    if not any(len(files) == 1 and files[0]["kind"] == "z80" and files[0]["size"] == len(original)
               and files[0]["sha256"] == digest for files in originals):
        raise ValueError("Select the matching Ocean 128K original snapshot.")
    masks = guarded_mask(view, banks)
    items = doc["assets"]
    deps = {k: a.get("depends_on", []) for k, a in items.items()}
    if any(ref not in items for refs in deps.values() for ref in refs):
        raise ValueError("Unknown asset dependency.")
    order = tuple(TopologicalSorter(deps).static_order())
    unavailable = set()
    for key in order:
        a = items[key]
        if (a["codec"] not in CODECS or set(a.get("requires", [])) - CAPABILITIES
                or a.get("owner", "base") != "base" or unavailable.intersection(deps[key])):
            unavailable.add(key)
    assets = {}
    paths = set()
    reserved = {"CON", "PRN", "AUX", "NUL"} | {f"{s}{i}" for s in ("COM", "LPT") for i in range(1, 10)}
    for key, a in items.items():
        if a["view"] != "base" or view["coverage"].get(a["kind"]) not in ("partial", "complete"):
            raise ValueError(f"Missing view or coverage for {key}.")
        path = (a["kind"], a["file"])
        if path in paths or a["file"].split(".")[0].upper() in reserved or not re.fullmatch(r"[a-z0-9_.-]+", a["file"]):
            raise ValueError(f"Invalid or duplicate export destination for {key}.")
        paths.add(path)
        if key in unavailable:
            continue
        try:
            asset = native_asset(key, a, items)
            if asset["type"] != "field":
                check_footprint(asset, masks)
        except (KeyError, TypeError, IndexError, ValueError) as exc:
            raise ValueError(f"Invalid {key} recipe: {exc}") from exc
        assets[key] = asset
    # The snapshot contains pixels drawn before entry. This capability keeps that copy in step.
    font = assets.get("font")
    if not font or font["type"] != "tiles1" or font["bank"] != 2 or not assets:
        raise ValueError("Missing WTSS font for the startup-screen capability.")
    glyph = font["tiles"][0]
    if font["tiles"] != list(range(glyph, glyph + 8 * len(font["tiles"]), 8)):
        raise ValueError("The startup font must contain contiguous 8-byte glyphs.")
    for asset in assets.values():
        if "screen_offset" in asset:
            for row in range(8):
                offset = asset["screen_offset"] + row * 256
                check_span(5, offset, asset["length"], masks)
                if 0 in masks[5][offset:offset + asset["length"]]:
                    raise ValueError("Startup menu copy is outside the edit mask.")
    return assets, masks, glyph, unavailable
