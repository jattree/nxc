"""Check all views and exported assets for one released NXC and one matching original file set."""

import argparse
import csv
import json
import tempfile
from pathlib import Path

import nxc
from jsonschema import Draft202012Validator
from nxcr_preview import digest, export, layout_hash, options, read_spans
from PIL import Image


def check_release(path, doc, files):
    patch = path.read_bytes()
    fingerprint = doc.get("catalogue", {}).get("patch_sha256")
    if fingerprint and digest(patch) != fingerprint:
        raise ValueError("Patch SHA-256 differs from the recipe")
    ids = [(len(raw), digest(raw)) for raw in files]
    targets = [
        t
        for t, desc in doc["targets"].items()
        if [(f["size"], f["sha256"]) for f in desc["files"]] == ids
    ]
    if not targets:
        raise ValueError("No recipe target matches the input files in that order")
    declarations = doc["targets"][targets[0]]["files"]
    game = (
        files[0]
        if len(files) == 1
        else nxc.FileSet(
            files, [nxc.kind_of_name("game." + f["kind"]) for f in declarations]
        )
    )
    opened = nxc.check_key(patch, game)
    validations = exports = 0
    with tempfile.TemporaryDirectory() as folder:
        for vid, view in doc["views"].items():
            tids = set(targets).intersection(view["targets"])
            if not tids:
                continue
            if view["base"] == "plain":
                if view["sets"]:
                    raise ValueError(
                        "Plain-game option reconstruction is unsupported by this checker"
                    )
                nex = None
                banks = nxc.game_snapshot(opened, game).banks
            else:
                nex = nxc.apply(patch, game=game, **options(view))
                banks = nxc.nex_banks(nex)
            if layout_hash(banks, view["mask"]) != view["banks_sha256"]:
                raise ValueError(f"{vid}: bank layout differs")
            validations += len(tids)
            for aid, asset in doc["assets"].items():
                if asset["view"] != vid:
                    continue
                if view["coverage"].get(asset["kind"]) not in ("partial", "complete"):
                    raise ValueError(f"{aid}: missing category coverage")
                kind = Path(asset["file"]).suffix
                dest = Path(folder) / ("output" + kind)
                for tid in tids:
                    if asset["codec"] == "nxc.next-pattern-bytes@1":
                        raw = read_spans(banks, asset["spans"])
                        if digest(raw) != asset["params"]["sha256"] or len(
                            raw
                        ) != 256 * len(asset["params"]["hardware_slots"]):
                            raise ValueError(f"{aid}: captured hardware bytes differ")
                    export(asset, banks, nex, files[0], tid, dest, patch)
                    if kind == ".png":
                        with Image.open(dest) as image:
                            image.verify()
                    elif kind == ".txt":
                        text = dest.read_bytes().decode("utf-8")
                        if not text.endswith("\n") or "\n" in text[:-1] or "\r" in text:
                            raise ValueError(f"{aid}: malformed single-line text")
                    elif kind == ".csv":
                        with dest.open(encoding="utf-8", newline="") as f:
                            reader = csv.reader(f)
                            width = len(next(reader))
                            first = next(reader)
                            if len(first) != width or any(
                                len(row) != width for row in reader
                            ):
                                raise ValueError(f"{aid}: malformed CSV")
                    else:
                        raise ValueError(f"{aid}: unsupported export format {kind}")
                    exports += 1
    return validations, exports


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("patch", type=Path)
    parser.add_argument("original", type=Path, nargs="+")
    args = parser.parse_args()
    doc = json.loads(args.patch.with_suffix(".nxcr").read_bytes())
    schema = Path(__file__).resolve().parents[1] / "spec/NXCR-1.0.schema.json"
    Draft202012Validator(json.loads(schema.read_bytes())).validate(doc)
    views, assets = check_release(
        args.patch, doc, [p.read_bytes() for p in args.original]
    )
    print(f"Verified {views} target/view combinations and {assets} exports.")


if __name__ == "__main__":
    main()
