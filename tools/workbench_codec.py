"""Single-request offline codec worker for the three Workbench front ends."""
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

import nxc
import nxcr_preview
from catalogue_editor import CatalogueProject, options
from PIL import Image
from asset_editor import Project
from wtss_recipe import load_json, validate_recipe


CATALOGUE_PREVIEWS = {
    "nxc.spectrum-loading-screen@1", "nxc.trainers@1", "nxc.indexed-blocks@1",
    "nxc.next-pattern-bytes@1", "nxc.next-indexed-tiles@1", "nxc.next-patterns-4bpp@1",
    "nxc.green-beret.scenery@1", "nxc.cobra.scenery@1", "nxcr.mono@1",
    "nxc.next-palette@1", "nxc.ula-plus-palette@1", "nxc.ay-register-frames@1",
    "nxc.commando.ay-packets@1", "nxc.turrican-ii.ay-streams@1", "nxc.wizball.ay-phrases@1",
}


def catalogue_preview(project, asset):
    return (isinstance(project, CatalogueProject)
            and asset["view"] in project.views
            and not project.views[asset["view"]].get("requires")
            and not asset.get("requires")
            and (asset["codec"] in CATALOGUE_PREVIEWS or (asset["access"] == "preview"
                 and asset["codec"] in ("nxcr.text@1", "nxcr.text-slot@1"))))


def render_catalogue(project, asset, output):
    guard = project.recipe.get("catalogue", {}).get("patch_sha256")
    if guard and nxcr_preview.digest(project.patch) != guard:
        raise ValueError("This preview requires the patch identified by the recipe.")
    view = project.views[asset["view"]]
    banks = project.bank_views[asset["view"]]
    nex, original = None, b""
    if asset["codec"] == "nxc.spectrum-loading-screen@1":
        if asset["params"]["source"] == "nex-ula":
            nex = nxc.apply(project.patch, game=project.game, **options(view))
        else:
            original = project.original_paths[0].read_bytes()
    nxcr_preview.export(asset, banks, nex, original, project.target_id, output, project.patch)


def originals_in(folder, recipe):
    wanted = {f["size"] for target in recipe["targets"].values() for f in target["files"]}
    matches = {}
    for path in sorted(folder.rglob("*")):
        if path.is_file() and path.stat().st_size in wanted:
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            matches.setdefault(digest, str(path.resolve()))
    return [{"target": key, "originals": [matches[f["sha256"]] for f in target["files"]]}
            for key, target in recipe["targets"].items()
            if all(f["sha256"] in matches for f in target["files"])]


def thumbnail(project, asset, data=None):
    if asset["type"] in ("map", "dialogue", "table", "text"):
        return {"text": project.text(asset, data)}
    return image_thumbnail(project.image(asset, data))


def image_thumbnail(image):
    image = image.convert("RGB")
    if image.width == 16 and image.height >= 128 and image.height % 16 == 0:
        count = image.height // 16
        sheet = Image.new("RGB", (128, ((count + 7) // 8) * 16))
        for i in range(count):
            sheet.paste(image.crop((0, i*16, 16, i*16+16)), ((i%8)*16, (i//8)*16))
        image = sheet
    image.thumbnail((640, 480), Image.Resampling.NEAREST)
    return {"width": image.width, "height": image.height, "rgb": image.tobytes().hex()}


def publish(project, edits, output):
    """Exclusive-create the pair. Roll back files this run created on failure."""
    if output.suffix.lower() != ".nxc":
        raise ValueError("Use .nxc for the output patch.")
    companion = output.with_suffix(".nxcr")
    for dest in (output, companion):
        project.check_destination(dest)
        if dest.exists():
            raise ValueError(f"Choose a new filename. {dest.name} already exists.")
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        staged = Path(tmp) / output.name
        project.save(edits, staged)
        installed = []
        try:
            for src, dst in [(staged.with_suffix(".nxcr"), companion), (staged, output)]:
                with dst.open("xb") as stream:
                    installed.append(dst)
                    stream.write(src.read_bytes())
        except BaseException:
            for dst in installed:
                dst.unlink(missing_ok=True)
            raise
    return {"patch": str(output), "recipe": str(companion)}


def editable_input(project, doc, key, path):
    item = doc["assets"].get(key)
    if item is None:
        raise ValueError(f"Unknown asset {key!r} in this recipe.")
    if catalogue_preview(project, item) or item["access"] == "preview":
        raise ValueError(f"Asset {key!r} ({item['codec']}) is preview-only in this Workbench. "
                         "You can export it, but this worker cannot import an edit.")
    if key not in project.assets:
        raise ValueError(f"Asset {key!r} has no supported edit mapping for this original.")
    return project.read_edit(key, path)


def run(args):
    recipe = Path(args["recipe"]).resolve()
    doc = load_json(recipe.read_bytes())
    op = args["op"]
    if op == "scan":
        validate_recipe(doc)
        folder = Path(args["folder"])
        if not folder.is_dir():
            raise ValueError("Select a directory containing original game files.")
        return {"matches": originals_in(folder, doc)}
    originals = args.get("originals", [])
    patch = Path(args.get("patch") or recipe.with_suffix(".nxc")).resolve()
    project = None
    if originals or doc["recipe_id"] != "nxc.wtss.ocean":
        project = Project(originals, patch, recipe)
    else:
        validate_recipe(doc)
        if not patch.is_file():
            raise ValueError("The matching NXC patch is missing.")
    if op == "inspect":
        items = [{"id": k, "label": a["label"], "kind": a["kind"], "view": a["view"],
                  "file": a["file"], "owner": a.get("owner"), "access": "preview" if catalogue_preview(project, a) else a["access"],
                  "supported": (k in project.assets or catalogue_preview(project, a)) if project else None}
                 for k, a in doc["assets"].items()]
        return {"title": doc["game"]["title"], "id": doc["recipe_id"], "assets": items,
                "views": {k: {"coverage": v.get("coverage", {}), "sets": v.get("sets", [])}
                          for k,v in doc["views"].items()},
                "targets": doc["targets"], "verified": bool(originals)}
    if not project or not originals:
        raise ValueError("Attach matching original media before reading or changing assets.")
    if op == "build":
        edits = {key: editable_input(project, doc, key, path) for key, path in args["edits"].items()}
        return publish(project, edits, Path(args["output"]).resolve())
    key = args["asset"]
    item = doc["assets"].get(key)
    if item and catalogue_preview(project, item) and op in ("thumbnail", "export"):
        if op == "export":
            path = Path(args["file"]).resolve()
            project.check_destination(path)
            with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
                staged = Path(tmp) / "preview"
                render_catalogue(project, item, staged)
                with path.open("xb") as out:
                    out.write(staged.read_bytes())
            return {"asset": key, "file": str(path)}
        with tempfile.TemporaryDirectory() as tmp:
            staged = Path(tmp) / "preview"
            render_catalogue(project, item, staged)
            if item["file"].endswith((".csv", ".txt")):
                with staged.open(encoding="utf-8") as stream:
                    return {"text": stream.read(4096)}
            with Image.open(staged) as im:
                return image_thumbnail(im)
    if op == "preview-import":
        edit = editable_input(project, doc, key, args["file"])
        asset = project.assets[key]
        raw = project.asset_bytes(asset)
        views = [k for k in project.views if project.for_view(asset, k)] if hasattr(project, "for_view") else [asset["view"]]
        return {"asset": key, "changed_bytes": sum(a != b for a,b in zip(raw,edit)),
                "storage_bytes": len(edit), "views": views, "preview": thumbnail(project, asset, edit)}
    if key not in project.assets:
        raise ValueError(f"Asset {key!r} has no supported mapping for this original.")
    asset = project.assets[key]
    if op == "thumbnail":
        return thumbnail(project, asset)
    if op == "export":
        path = Path(args["file"]).resolve()
        project.check_destination(path)
        with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
            staged = Path(tmp) / "export"
            project.export(key, staged)
            with path.open("xb") as out:
                out.write(staged.read_bytes())
        return {"asset": key, "file": str(path)}
    raise ValueError(f"Unknown command {op!r}.")


if __name__ == "__main__":
    try:
        result = {"ok": True, "result": run(json.load(sys.stdin))}
    except Exception as exc:
        result = {"ok": False, "error": str(exc) or type(exc).__name__}
    print(json.dumps(result, ensure_ascii=True))
