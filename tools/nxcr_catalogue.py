"""Create discovery-stage NXCR companions from a patch collection and local original games."""
import argparse
from collections import defaultdict
import hashlib
import itertools
import json
import os
from pathlib import Path
import re
import sys
import tempfile

import nxc
from jsonschema import Draft202012Validator, ValidationError

ROOT = Path(__file__).resolve().parents[1]
CATEGORIES = "sprites masks animations tiles maps playfields palettes hud inventory title menus fonts text translations music sfx trainers options".split()
KINDS = {**nxc.KIND_NAMES_SET, nxc.KIND_TOGGLE_LOGIC: "toggle-logic"}


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def bank_hash(banks):
    digest = hashlib.sha256()
    for number, contents in sorted(banks.items()):
        digest.update(bytes([number]))
        digest.update(contents)
    return digest.hexdigest()


def index_originals(roots, wanted):
    index = defaultdict(list)
    for root in roots:
        if not root.is_dir():
            raise ValueError(f"Originals directory does not exist: {root}")
        for folder, dirs, names in os.walk(root):
            dirs[:] = sorted(d for d in dirs if d not in {".git", ".venv", "node_modules", "__pycache__"})
            for name in sorted(names):
                if name.casefold() in wanted:
                    path = Path(folder) / name
                    if path.is_file():
                        index[name.casefold(), path.stat().st_size].append(path)
    return index


def match_original(patch, target, index):
    choices = []
    for name, kind, size in target["files"]:
        copies = []
        hashes = set()
        for path in index[name.casefold(), size]:
            data = path.read_bytes()
            digest = hashlib.sha256(data).hexdigest()
            if digest not in hashes:
                copies.append((data, {"name": name, "kind": nxc.KIND_NAMES[kind], "size": size, "sha256": digest}))
                hashes.add(digest)
        choices.append(copies)
    for combination in itertools.product(*choices):
        parts, descriptions = zip(*combination)
        game = parts[0] if len(parts) == 1 else nxc.FileSet(parts, [k for _, k, _ in target["files"]])
        try:
            opened = nxc.check_key(patch, game)
        except nxc.Wrong:
            continue
        if opened.target["index"] == target["index"]:
            return game, list(descriptions), nxc.game_snapshot(opened, game)
    raise ValueError("Missing verified original for " + " + ".join(f[0] for f in target["files"]))


def binding(entry):
    return {"stream": entry["stream"], "kind": KINDS[entry["kind"]], "name": entry["name"].decode("ascii")}


def combinations(entries, rules):
    for count in range(len(entries) + 1):
        for selected in itertools.combinations(entries, count):
            kinds = [e["kind"] for e in selected]
            if kinds.count(nxc.KIND_COLOURS) > 1 or kinds.count(nxc.KIND_LANGUAGE) > 1:
                continue
            if not nxc.broken_rules(rules, {(e["kind"], e["choice"]) for e in selected}):
                yield selected


def reconstructed_banks(patch, game, selected):
    args = {"toggles": []}
    for e in selected:
        name = e["name"].decode("ascii")
        if e["kind"] in nxc.TOGGLE_KINDS:
            args["toggles"].append(name)
        else:
            args[KINDS[e["kind"]]] = name
    info = {}
    data = nxc.apply(patch, game=game, info=info, **args)
    if sorted(e["stream"] for e in info["sets"]) != sorted(e["stream"] for e in selected):
        raise ValueError("Reconstructed selection differs from the requested streams")
    return nxc.nex_banks(data)


def create(path, index):
    patch = path.read_bytes()
    entries = nxc.sets(patch) + nxc.big_sets(patch)
    rules = nxc.rules_of(patch) or []
    trainers = [{"number": i, "name": name} for i, (_, name, _) in enumerate(nxc.trainers(patch), 1)]
    _, blocks = nxc.blocks(patch)
    sources = nxc.targets(patch)
    title = (sources[0]["title"] or b"").decode("ascii") or path.stem
    release = (nxc.inf1_value(patch, "publisher") or b"").decode() or path.stem
    game_id = slug(title)
    if not game_id[:1].isalpha():
        game_id = "game-" + game_id
    known = {"options": "unmapped", "trainers": "unmapped" if trainers else "not-applicable"}
    if any(e["kind"] == nxc.KIND_LANGUAGE for e in entries):
        known["translations"] = "unmapped"
    targets, views = {}, {}
    by_layout = {}

    def record(key, base, sets, banks, target):
        guard = bank_hash(banks)
        if (key, guard) not in by_layout:
            view_id = key if key not in views else f"{key}-{target}"
            by_layout[key, guard] = view_id
            views[view_id] = {"base": base, "sets": [binding(e) for e in sets], "targets": [],
                              "mask": [], "banks_sha256": guard, "coverage": dict(known)}
        views[by_layout[key, guard]]["targets"].append(target)

    for source in sources:
        game, files, snap = match_original(patch, source, index)
        target = f"target-{source['index']}"
        targets[target] = {"release": release, "machine": "spectrum-128k" if snap.is128 else "spectrum-48k", "files": files}
        # Multiload plain launches can add a Next startup stub or omit extra banks.
        # Only claim plain layouts directly represented by the original machine's RAM.
        if not getattr(snap, "extra", ()) and not nxc.stock_graphics(patch):
            record("plain", "plain", (), snap.banks, target)
        for selected in combinations(entries, rules):
            key = "-".join(["set", *(str(e["stream"]) for e in selected)]) if selected else "base"
            record(key, "enhanced", selected, reconstructed_banks(patch, game, selected), target)
    credits = []
    for field, role in (("patch_by", "Patch"), ("colours_by", "Colours"), ("text_by", "Translation")):
        author = nxc.inf1_value(patch, field)
        if author:
            credits.append({"who": author.decode(), "role": role})
    features = {}
    for e in entries:
        b = binding(e)
        active = [k for k, v in views.items() if b in v["sets"]]
        if active:
            features[f"stream-{e['stream']}"] = {
                "label": b["name"], "binding": b, "views": active,
                "effect": {"colours": "display", "language": "language"}.get(b["kind"], "other"),
                "description": f"Select {b['name']} in the NXC menu.",
                "verification": "Reconstruct each listed view from a matched original and compare its bank hash."}
    proof = dict(blocks).get(b"PRF1", b"")
    catalogue = {"patch_sha256": hashlib.sha256(patch).hexdigest(), "patch_version": nxc.patch_version(patch),
                 "sets": [binding(e) for e in entries], "trainers": trainers,
                 "option_rules": [nxc.rule_text(patch, r) for r in rules],
                 "unassessed_categories": [c for c in CATEGORIES if c not in known]}
    if proof:
        catalogue["patch_proof_sha256"] = hashlib.sha256(proof).hexdigest()
    return {"format": "NXCR", "format_version": "1.0", "recipe_id": "nxc." + slug(path.stem),
            "revision": 1, "game": {"id": game_id, "title": title},
            "engine": {"family": {"status": "unknown"}, "components": {}},
            "targets": targets, "views": views, "assets": {}, "features": features,
            "credits": credits, "checks": [], "catalogue": catalogue}


def write_new(path, data):
    # Publish only a complete file. link() never replaces a concurrently created recipe.
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        temp = Path(tmp.name)
    try:
        temp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        temp.chmod(0o644)
        os.link(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("patches", type=Path)
    parser.add_argument("originals", nargs="+", type=Path)
    parser.add_argument("--dry-run", action="store_true", help="reconstruct and validate without writing companions")
    args = parser.parse_args()
    files = sorted(args.patches.rglob("*.nxc"))
    if not files:
        parser.error("No NXC files found")
    validator = Draft202012Validator(json.loads((ROOT / "spec/NXCR-1.0.schema.json").read_bytes()))
    wanted = set()
    failed_scan = set()
    for path in files:
        if path.with_suffix(".nxcr").exists():
            continue
        try:
            wanted.update(name.casefold() for t in nxc.targets(path.read_bytes()) for name, _, _ in t["files"])
        except (OSError, ValueError) as exc:
            print(f"{path}: {exc}", file=sys.stderr)
            failed_scan.add(path)
    index = index_originals(args.originals, wanted) if wanted else {}
    made = kept = 0
    errors = len(failed_scan)
    for path in files:
        if path in failed_scan:
            continue
        companion = path.with_suffix(".nxcr")
        try:
            if companion.exists():
                validator.validate(json.loads(companion.read_bytes()))
                kept += 1
                continue
            recipe = create(path, index)
            validator.validate(recipe)
            if not args.dry_run:
                write_new(companion, recipe)
            made += 1
        except (OSError, ValueError, KeyError, ValidationError) as exc:
            print(f"{path}: {exc}", file=sys.stderr, flush=True)
            errors += 1
    print(f"{'Would create' if args.dry_run else 'Created'} {made}, preserved {kept}, failed {errors}.")
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
