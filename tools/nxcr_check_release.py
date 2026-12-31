"""Check a released NXC, its .nxb and its recipe with one matching original file set: every view rebuilds to its guard,
every asset (pending ones too) exports and reads back to what it holds, and an unchanged import rebuilds the .nxc,
the .nxb and the recipe byte for byte."""

import argparse
import csv
import io
from pathlib import Path

import nxc
import play_menu
from nxcr_preview import digest
from nxcr_project import RecipeProject
from PIL import Image


def check_file(aid, asset, data):
    """The exported file's own shape, whatever its codec."""
    kind = Path(asset["file"]).suffix
    if kind == ".png":
        with Image.open(io.BytesIO(data)) as image:
            image.verify()
    elif kind == ".txt":
        text = data.decode("utf-8")
        lines = 1 if asset["codec"].startswith("nxcr.text") else None
        if not text.endswith("\n") or "\r" in text or (lines and "\n" in text[:-1]):
            raise ValueError(f"{aid}: malformed text")
    elif kind == ".csv":
        rows = list(csv.reader(io.StringIO(data.decode("utf-8"), newline="")))
        if len(rows) < 2 or any(len(row) != len(rows[0]) for row in rows):
            raise ValueError(f"{aid}: malformed CSV")
    else:
        raise ValueError(f"{aid}: unsupported export format {kind}")


def check_release(path, originals):
    """-> {"views", "exports", "read_back", "pending", "packs", "unmasked", "other_releases", "old_version"}; ValueError on
    the first failure. "old_version": numbers the menu in play (G+H) shows that are not the patch's.
    Only the assets of the original's own release are checked: another release's assets are checked with its files."""
    project = RecipeProject(path, originals)
    doc = project.doc
    if not project.schema_checked:
        raise ValueError("Install jsonschema: the release check validates the recipe against its schema.")
    pending = project.pending()
    if pending:
        raise ValueError("Pending: no exporter here for " + ", ".join(
            f"{aid} ({project.assets[aid]['codec']})" for aid in pending))
    version = (nxc.inf1_value(project.patch, "version") or b"").decode("latin-1")
    old_version = set()
    for vid in project.views:
        nex = project.build(vid)[0]
        if nex and version:
            old_version |= play_menu.versions_in_play(project.patch, nex) - {version}
    files = {}
    for aid, asset in project.assets.items():
        view = doc["views"][asset["view"]]
        if view["coverage"].get(asset["kind"]) not in ("partial", "complete"):
            raise ValueError(f"{aid}: missing category coverage")
        if asset["codec"] == "nxc.next-pattern-bytes@1":
            raw = project.stored(aid)
            if digest(raw) != asset["params"]["sha256"] or len(raw) != 256 * len(asset["params"]["hardware_slots"]):
                raise ValueError(f"{aid}: captured hardware bytes differ")
        data = project.export(aid)
        check_file(aid, asset, data)
        if project.readable(aid):
            files[aid] = data
    changed = project.read(files)
    if changed:
        raise ValueError("Read back unchanged, these differ from what they hold: " + ", ".join(sorted(changed)))
    patch, packs, recipe = project.rebuild(changed)
    if patch != project.patch or packs != project.packs or recipe != project.recipe_data:
        raise ValueError("An unchanged import does not rebuild the release byte for byte.")
    return {"views": len(project.views), "exports": len(project.assets), "read_back": len(files),
            "pending": len(pending), "packs": len(packs), "unmasked": project.unmasked(),
            "other_releases": len(project.other_releases), "old_version": sorted(old_version)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("patch", type=Path)
    parser.add_argument("original", type=Path, nargs="+")
    args = parser.parse_args()
    try:
        r = check_release(args.patch, args.original)
    except ValueError as exc:
        parser.exit(1, f"{exc}\n")
    print(f"Verified {r['views']} target/view combinations and {r['exports']} exports.")
    print(f"Read back {r['read_back']} assets unchanged; rebuilt the .nxc, {r['packs']} .nxb and the recipe byte for "
          f"byte; {r['pending']} pending.")
    if r["old_version"]:
        print(f"Warning: the menu in play (G+H) shows version {', '.join(r['old_version'])}, not the patch's. Its text is part "
              "of the build: build the game with the new number, then make the patch.")
    if r["other_releases"]:
        print(f"Not checked: {r['other_releases']} assets of the recipe's other releases (check each with its own "
              "files).")
    for aid, views in sorted(r["unmasked"].items()):
        print(f"Warning: {aid} is editable but views {', '.join(views)} do not mask its bytes: an edit there is "
              "refused until the recipe masks them.")


if __name__ == "__main__":
    main()
