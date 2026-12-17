"""Single-request offline codec worker for the three Workbench front ends."""
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile

import nxcr_codecs
from PIL import Image
from asset_editor import Project
from nxcr_project import RecipeProject
from wtss_recipe import load_json, validate_recipe

WTSS = "nxc.wtss.ocean"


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


def file_thumbnail(name, data):
    """An asset's file as the Workbench shows it: a picture's pixels, or the start of its text."""
    if Path(name).suffix.lower() == ".png":
        with Image.open(io.BytesIO(data)) as im:
            return image_thumbnail(im)
    return {"text": data.decode("utf-8", "replace")[:4096]}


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


def write_new(project, path, data):
    path = Path(path).resolve()
    project.check_destination(path)
    with path.open("xb") as out:
        out.write(data)
    return str(path)


def recipe_run(args, recipe, doc, op):
    """An NXCR recipe: every asset (pending ones and .nxb entries too) through nxcr_project."""
    originals = args.get("originals", [])
    patch = Path(args.get("patch") or recipe.with_suffix(".nxc")).resolve()
    every = nxcr_codecs.every(doc)
    project = RecipeProject(patch, originals, recipe) if originals else None
    if op == "inspect":
        if project is None:
            validate_recipe(doc)
            if not patch.is_file():
                raise ValueError("The matching NXC patch is missing.")
        items = [{"id": k, "label": a["label"], "kind": a["kind"], "view": a["view"], "file": a["file"],
                  "owner": a.get("owner"),
                  "access": a["access"] if project is None or project.readable(k) else "preview",
                  "supported": project.exportable(k) if project else None}
                 for k, a in every.items()]
        return {"title": doc["game"]["title"], "id": doc["recipe_id"], "assets": items,
                "views": {k: {"coverage": v.get("coverage", {}), "sets": v.get("sets", [])}
                          for k, v in doc["views"].items()},
                "targets": doc["targets"], "verified": bool(originals)}
    if project is None:
        raise ValueError("Attach matching original media before reading or changing assets.")
    if op == "build":
        files = {key: Path(path).read_bytes() for key, path in args["edits"].items()}
        output = Path(args["output"]).resolve()
        written = project.save(project.read(files), output)
        return {"patch": written["nxc"], "recipe": written["nxcr"], **({"pack": written["nxb"]} if "nxb" in written else {})}
    key = args["asset"]
    asset = every.get(key)
    if asset is None:
        raise ValueError(f"Unknown asset {key!r} in this recipe.")
    if not project.exportable(key):
        raise ValueError(f"Asset {key!r} ({asset['codec']}) has no exporter here for this original.")
    if op == "thumbnail":
        return file_thumbnail(asset["file"], project.export(key))
    if op == "export":
        return {"asset": key, "file": write_new(project, args["file"], project.export(key))}
    if op == "preview-import":
        data = Path(args["file"]).read_bytes()
        if not project.readable(key) or asset["access"] != "editable":
            raise ValueError(f"Asset {key!r} ({asset['codec']}) is preview-only: you can export it, not import an edit.")
        new = project.read({key: data}).get(key)
        old = project.stored(key)
        new = old if new is None else new
        if isinstance(old, (bytes, bytearray)):
            changed = sum(a != b for a, b in zip(old, new)) + abs(len(old) - len(new))
            size = len(new)
        else:
            changed, size = int(old != new), len(new)
        owner = asset.get("owner")
        views = [v for v, view in project.views.items()
                 if v == asset["view"] or owner == "base" or owner in {s["stream"] for s in view["sets"]}]
        return {"asset": key, "changed_bytes": changed, "storage_bytes": size, "views": views,
                "preview": file_thumbnail(asset["file"], data)}
    raise ValueError(f"Unknown command {op!r}.")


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
    if doc.get("format") == "NXCR" and doc.get("recipe_id") != WTSS:
        return recipe_run(args, recipe, doc, op)
    originals = args.get("originals", [])
    patch = Path(args.get("patch") or recipe.with_suffix(".nxc")).resolve()
    project = None
    if originals:
        project = Project(originals, patch, recipe)
    else:
        validate_recipe(doc)
        if not patch.is_file():
            raise ValueError("The matching NXC patch is missing.")
    if op == "inspect":
        items = [{"id": k, "label": a["label"], "kind": a["kind"], "view": a["view"],
                  "file": a["file"], "owner": a.get("owner"), "access": a["access"],
                  "supported": (k in project.assets) if project else None}
                 for k, a in doc["assets"].items()]
        return {"title": doc["game"]["title"], "id": doc["recipe_id"], "assets": items,
                "views": {k: {"coverage": v.get("coverage", {}), "sets": v.get("sets", [])}
                          for k,v in doc["views"].items()},
                "targets": doc["targets"], "verified": bool(originals)}
    if not project:
        raise ValueError("Attach matching original media before reading or changing assets.")
    if op == "build":
        edits = {key: editable_input(project, doc, key, path) for key, path in args["edits"].items()}
        return publish(project, edits, Path(args["output"]).resolve())
    key = args["asset"]
    if op == "preview-import":
        edit = editable_input(project, doc, key, args["file"])
        asset = project.assets[key]
        raw = project.asset_bytes(asset)
        return {"asset": key, "changed_bytes": sum(a != b for a,b in zip(raw,edit)),
                "storage_bytes": len(edit), "views": [asset["view"]], "preview": thumbnail(project, asset, edit)}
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


def editable_input(project, doc, key, path):
    item = doc["assets"].get(key)
    if item is None:
        raise ValueError(f"Unknown asset {key!r} in this recipe.")
    if item["access"] == "preview":
        raise ValueError(f"Asset {key!r} ({item['codec']}) is preview-only in this Workbench. "
                         "You can export it, but this worker cannot import an edit.")
    if key not in project.assets:
        raise ValueError(f"Asset {key!r} has no supported edit mapping for this original.")
    return project.read_edit(key, path)


if __name__ == "__main__":
    try:
        result = {"ok": True, "result": run(json.load(sys.stdin))}
    except Exception as exc:
        result = {"ok": False, "error": str(exc) or type(exc).__name__}
    print(json.dumps(result, ensure_ascii=True))
