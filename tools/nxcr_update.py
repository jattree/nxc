"""Bring the recipe beside a patch up to date after nxc.py add-dump, version, set, credit or help: the patch's checksum
and version, and each file it accepts that the recipe does not list yet.

    nxcr_update.py PATCHES ORIGINALS [ORIGINALS ...] [--dry-run]

PATCHES is a .nxc or a folder of them; ORIGINALS are game files, or folders searched for them by size and MD5, whatever
their names. A file joins every view it rebuilds to the guard, so all of that view's assets can be edited with it too. A
loading screen read from the original itself (first-original) is listed for the files that have it: in a view of its own
once a file joins that has it elsewhere, or has another. A file that is not among ORIGINALS is left out and named. The
recipe's assets, views and guards are otherwise as they were; a patch whose options, cheats or banks are not the ones the
recipe describes is refused, as that recipe needs its author."""
import argparse
import copy
import hashlib
import json
import os
import re
import sys
from pathlib import Path

import nxc
import nxcr_codecs as codecs
from nxcr_catalogue import bank_hash, binding
from nxcr_preview import layout_hash, options
from nxcr_project import load_recipe, schema_check

SCREEN = 6912


def md5s(target):
    """The MD5 of each of a target's files, from the patch."""
    fields = dict(line.partition(b"=")[::2] for line in target["text"].split(b"\n") if b"=" in line)
    keys = [b"md5"] + [b"md5_%d" % i for i in range(2, len(target["files"]) + 1)]
    return [fields.get(k, b"").decode("ascii") for k in keys]


def index_originals(paths, sizes):
    """{MD5: path} of the files at or under paths that have one of the sizes."""
    index = {}
    for root in map(Path, paths):
        if not root.exists():
            raise ValueError(f"Not there: {root}")
        for path in [root] if root.is_file() else sorted(p for p in root.rglob("*") if p.is_file()):
            if path.stat().st_size in sizes:
                index.setdefault(hashlib.md5(path.read_bytes()).hexdigest(), path)
    return index


def release_of(name, other):
    """"Investronica, 1984" from a file name such as "Fred (1984)(Investronica)(ES).tzx"; other if it does not say."""
    m = re.search(r"\((\d{4})[^()]*\)\(([^()]+)\)", name)
    return f"{m[2]}, {m[1]}" if m else other


def identity(files):
    return tuple((f["name"], f["kind"], f["size"]) for f in files)


def digest(data):
    return hashlib.sha256(data).hexdigest()


class Update:
    def __init__(self, patch, recipe, index):
        self.patch, self.index = patch, index
        self.doc = load_recipe(recipe)
        self.targets = nxc.targets(patch)
        self.left_out, self.added, self.proved = [], [], False

    def same_options(self):
        """ValueError unless the patch's options and cheats are the ones the recipe's views were made with."""
        entries = nxc.sets(self.patch) + nxc.big_sets(self.patch)
        now = {"sets": [binding(e) for e in entries],
               "trainers": [{"number": i, "name": t[1]} for i, t in enumerate(nxc.trainers(self.patch), 1)],
               "option_rules": [nxc.rule_text(self.patch, r) for r in nxc.rules_of(self.patch) or []]}
        for key, value in now.items():
            if self.doc.get("catalogue", {}).get(key, value) != value:
                raise ValueError(f"The patch's {key.replace('_', ' ')} are not the recipe's: the recipe needs its author.")

    def files(self, target):
        """[(name, kind, bytes)] of a target, or None if one is not among the originals."""
        out = []
        for (name, kind, size), md5 in zip(target["files"], md5s(target)):
            path = self.index.get(md5)
            data = path.read_bytes() if path else b""
            if len(data) != size or hashlib.md5(data).hexdigest() != md5:
                return None
            out.append((name, kind, data))
        return out

    def rebuilder(self, files):
        """-> (the original machine's snapshot, view -> its .nex, view -> its banks) for a target's files."""
        game = files[0][2] if len(files) == 1 else nxc.FileSet([d for _, _, d in files], [k for _, k, _ in files])
        opened = nxc.check_key(self.patch, game)
        snap, kept = nxc.game_snapshot(opened, game), {}

        def nex(view):
            chosen = options(view)
            key = json.dumps(chosen, sort_keys=True)
            if key not in kept:
                built = nxc.apply(self.patch, game=game, **chosen)
                kept[key] = built, nxc.nex_banks(built)
            return kept[key][0]

        def banks(view):
            if view["base"] == "plain":
                return dict(snap.banks)
            nex(view)
            return kept[json.dumps(options(view), sort_keys=True)][1]
        return snap, nex, banks

    def fits(self, view, banks):
        return (not set(view.get("requires") or ()) - codecs.CAPABILITIES
                and layout_hash(banks(view), view["mask"]) == view["banks_sha256"])

    # ---- the loading screens read from the original

    def list_built_screens(self, tid, vid, nex):
        """The target in the loading screens of a view that are the build's own: the same for every file."""
        for aid, a in codecs.every(self.doc).items():
            p = a["params"]
            if a["view"] == vid and isinstance(p.get("sha256"), dict) and p.get("source") != "first-original":
                sha = digest(nxc.nex_screen(nex(self.doc["views"][vid])))
                if sha not in p["sha256"].values():
                    raise ValueError(f"{aid} is another picture in this build: the recipe needs its author.")
                p["sha256"][tid] = sha

    def screens(self, vid):
        return {aid: a for aid, a in codecs.every(self.doc).items()
                if a["view"] == vid and a["params"].get("source") == "first-original"}

    def only_screens(self, vid):
        held = [aid for aid, a in codecs.every(self.doc).items() if a["view"] == vid]
        return bool(held) and len(held) == len(self.screens(vid))

    def new_view(self, vid, like, targets):
        """A view of the same layout as another, for the targets given."""
        name, n = vid, 2
        while name in self.doc["views"]:
            name, n = f"{vid}-{n}", n + 1
        self.doc["views"][name] = {**copy.deepcopy(self.doc["views"][like]), "targets": targets}
        for feature in self.doc["features"].values():
            if like in feature.get("views", ()):
                feature["views"].append(name)
        return name

    def set_apart(self, aid):
        """A loading screen moved from the view it shares with other assets to one of its own, for the same files."""
        a = codecs.every(self.doc)[aid]
        if any(aid in (c.get("assets") or ()) for c in self.doc["checks"]):
            raise ValueError(f"A check in the recipe names {aid} in view {a['view']}: the recipe needs its author.")
        a["view"] = self.new_view(f"{a['view']}-{aid}", a["view"], list(a["params"]["sha256"]))

    def join_screen(self, tid, first, like, vids):
        """The target with the loading screen of this layout that its first file has, if it has one."""
        known = {}
        for vid in vids:
            for aid, a in self.screens(vid).items():
                known.update({sha: aid for sha in a["params"]["sha256"].values()})
                at = a["params"]["offset"]
                sha = digest(first[at:at + SCREEN])
                if sha in a["params"]["sha256"].values():
                    a["params"]["sha256"][tid] = sha
                    self.doc["views"][vid]["targets"].append(tid)
                    return
        if not known:
            return
        for at in range(len(first) - SCREEN + 1):
            sha = digest(first[at:at + SCREEN])
            if sha in known:
                a = copy.deepcopy(codecs.every(self.doc)[known[sha]])
                a["params"].update(offset=at, sha256={tid: sha})
                a["view"] = self.new_view(f"{like}-{known[sha]}-{tid}", like, [tid])
                self.doc["assets"][f"{known[sha]}-{tid}"] = a
                return

    # ---- a file more

    def join(self, tid, files, snap, nex, banks):
        """The target in one view of each layout it rebuilds."""
        views, layouts = self.doc["views"], {}
        for vid, view in views.items():
            key = json.dumps([view["base"], view["sets"], view["mask"], view["banks_sha256"], view.get("requires")])
            layouts.setdefault(key, []).append(vid)
        first, plain = files[0][2], None
        for vids in layouts.values():
            view = views[vids[0]]
            if view["base"] == "plain":
                plain = plain or vids[0]
            if not self.fits(view, banks):
                continue
            screens = [v for v in vids if self.only_screens(v)]
            others = [v for v in vids if v not in screens] or [screens.pop(0)]

            def has(vid):
                return all(digest(first[a["params"]["offset"]:][:SCREEN]) in a["params"]["sha256"].values()
                           for a in self.screens(vid).values())
            into = next((v for v in others if self.screens(v) and has(v)), others[0])
            if self.screens(into) and has(into):
                for a in self.screens(into).values():
                    a["params"]["sha256"][tid] = digest(first[a["params"]["offset"]:][:SCREEN])
            else:
                for aid in self.screens(into):
                    self.set_apart(aid)
                    screens.append(codecs.every(self.doc)[aid]["view"])
                self.join_screen(tid, first, into, screens + [v for v in others if v != into])
            self.list_built_screens(tid, into, nex)
            views[into]["targets"].append(tid)
        if plain and not any(v["base"] == "plain" and tid in v["targets"] for v in views.values()) \
                and not getattr(snap, "extra", ()):
            vid = self.new_view(f"plain-{tid}", plain, [tid])
            views[vid].update(mask=[], banks_sha256=bank_hash(snap.banks))
        if not any(tid in v["targets"] and v["base"] == "enhanced" for v in views.values()):
            raise ValueError(f"{files[0][0]} rebuilds none of the recipe's views: the recipe needs its author.")

    def run(self):
        """-> the recipe, brought up to date. self.added and self.left_out name the files."""
        doc = self.doc
        before = copy.deepcopy(doc)
        self.same_options()
        listed = {identity(t["files"]): tid for tid, t in doc["targets"].items()}
        accepted = {tuple((n, nxc.KIND_NAMES[k], s) for n, k, s in t["files"]) for t in self.targets}
        gone = [k for k in listed if k not in accepted]
        if gone:
            raise ValueError(f"The patch no longer accepts {gone[0][0][0]}: the recipe needs its author.")
        usual = next(iter(doc["targets"].values()))["release"]
        for target in self.targets:
            key = tuple((n, nxc.KIND_NAMES[k], s) for n, k, s in target["files"])
            files = self.files(target)
            if key in listed:
                if files and not self.proved:        # the views as the recipe has them, with the patch as it is now
                    _, _, banks = self.rebuilder(files)
                    for vid, view in doc["views"].items():
                        if listed[key] in view["targets"] and not set(view.get("requires") or ()) - codecs.CAPABILITIES \
                                and not self.fits(view, banks):
                            raise ValueError(f"The patch no longer rebuilds view {vid}: the recipe needs its author.")
                    self.proved = True
                continue
            if not files:
                self.left_out.append(" + ".join(n for n, _, _ in target["files"]))
                continue
            tid, n = f"target-{target['index']}", len(self.targets)
            while tid in doc["targets"]:
                tid, n = f"target-{n}", n + 1
            snap, nex, banks = self.rebuilder(files)
            doc["targets"][tid] = {
                "release": release_of(files[0][0], usual), "machine": "spectrum-128k" if snap.is128 else "spectrum-48k",
                "files": [{"name": n, "kind": nxc.KIND_NAMES[k], "size": len(d), "sha256": digest(d)} for n, k, d in files]}
            self.join(tid, files, snap, nex, banks)
            self.added.append(tid)
        if not self.proved and not self.added:
            raise ValueError("None of the files the patch accepts is among the originals, so nothing can be checked.")
        catalogue = doc.setdefault("catalogue", {})
        catalogue["patch_sha256"] = digest(self.patch)
        catalogue["patch_version"] = nxc.patch_version(self.patch)
        proof = dict(nxc.blocks(self.patch)[1]).get(b"PRF1")
        if proof and "patch_proof_sha256" in catalogue:
            catalogue["patch_proof_sha256"] = digest(proof)
        if doc != before:
            doc["revision"] += 1
        schema_check(doc)
        return doc


def written(doc, before):
    """The recipe's text, in the form it had."""
    old = load_recipe(before)
    for ascii_only in (False, True):
        if json.dumps(old, indent=2, ensure_ascii=ascii_only).encode() == before.rstrip(b"\n"):
            return json.dumps(doc, indent=2, ensure_ascii=ascii_only).encode() + b"\n"
    raise ValueError("The recipe is not in the usual form (two spaces a level).")


def update(path, index):
    """-> (the recipe's new bytes, the ids added, the files left out) for the recipe beside a patch."""
    recipe = path.with_suffix(".nxcr").read_bytes()
    job = Update(path.read_bytes(), recipe, index)
    doc = job.run()
    return (recipe if doc == load_recipe(recipe) else written(doc, recipe)), job.added, job.left_out


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("patches", type=Path)
    parser.add_argument("originals", nargs="+", type=Path)
    parser.add_argument("--dry-run", action="store_true", help="work it out and say it, without writing")
    args = parser.parse_args()
    paths = sorted(args.patches.rglob("*.nxc")) if args.patches.is_dir() else [args.patches]
    paths = [p for p in paths if p.with_suffix(".nxcr").is_file()]
    if not paths:
        parser.error("No patch with a recipe beside it")
    errors = 0
    index = index_originals(args.originals, {s for p in paths for t in nxc.targets(p.read_bytes()) for _, _, s in t["files"]})
    for path in paths:
        recipe = path.with_suffix(".nxcr")
        try:
            data, added, left_out = update(path, index)
        except (OSError, ValueError, KeyError) as exc:
            print(f"{path.name}: {exc}", file=sys.stderr, flush=True)
            errors += 1
            continue
        if data != recipe.read_bytes():
            if not args.dry_run:
                temp = recipe.with_suffix(".nxcr.tmp")
                temp.write_bytes(data)
                os.replace(temp, recipe)
            print(f"{recipe.name}: {'would be ' if args.dry_run else ''}up to date, {len(added)} files more.", flush=True)
        for name in left_out:
            print(f"{recipe.name}: {name} is not among the originals: not listed.", flush=True)
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
