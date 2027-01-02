"""Bring the recipe beside a patch up to date after nxc.py add-dump, version, set, credit or help: the patch's checksum,
its version and its notes, and each file it accepts that the recipe does not list yet.

    nxcr_update.py PATCHES ORIGINALS [ORIGINALS ...] [--was PATCHES] [--dry-run]

PATCHES is a .nxc or a folder of them; ORIGINALS are game files, or folders searched for them by size and MD5, whatever
their names. A file joins every view it rebuilds to the guard, so all of that view's assets can be edited with it too. A
loading screen read from the original itself (first-original) is listed for the files that have it: in a view of its own
once a file joins that has it elsewhere, or has another. A file that is not among ORIGINALS is left out and named. The
recipe's assets, views and guards are otherwise as they were. Every file the recipe lists already is checked against its
views if it is among ORIGINALS, and one must be; a patch whose options, cheats or banks are not the ones the recipe
describes is refused, as that recipe needs its author, unless --was gives the patch as it was (a .nxc, or a folder with
one of the same name) and what changed is its cheats, the menu in play that tools/play_menu.py adds, or rules between
options that were added: then a view the rules keep out goes, each other one is proved with the old patch and takes the
new one's banks, and nothing else in it may differ. It does not take the assets out: nxcr_check_release.py does, with
each file, and is the check to run after it."""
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
import play_menu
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
    return tuple((f.get("name"), f["kind"], f["size"]) for f in files)


def notes(block):
    """A patch's INF1 or PRF1 as a recipe keeps it: {field: its text}, in the patch's order."""
    out = {}
    for line in block.split(b"\n"):
        key, sep, value = line.partition(b"=")
        if sep:
            out.setdefault(key.decode("utf-8"), value.decode("utf-8"))  # (the first counts: spec/NXC-FORMAT.md)
    return out


def digest(data):
    return hashlib.sha256(data).hexdigest()


def beyond_menu(was, nex):
    """What of a build changed that is not the menu in play's (tools/play_menu.py): "Bank 5", "The header" or "The loading
    screen"; None if nothing is."""
    old, new = play_menu.places(was), play_menu.places(nex)
    own = {bank for bank, offset in old | new if offset is None}
    a, b = nxc.nex_banks(was), nxc.nex_banks(nex)
    for bank in sorted(set(a) | set(b)):
        x, y = a.get(bank, b""), b.get(bank, b"")
        if x == y or (bank, None) in new and (not any(x) or (bank, None) in old):
            continue
        if len(x) != len(y) or any(x[i] != y[i] and (bank, i) not in old | new for i in range(len(x))):
            return f"Bank {bank}"
    heads = [bytearray(n[:512]) for n in (was, nex)]
    for head in heads:                                  # (how many banks there are, and which: the menu's is one more)
        head[9] = 0
        for bank in own:
            head[18 + bank] = 0
    if heads[0] != heads[1]:
        return "The header"
    return "The loading screen" if nxc.nex_screen(was) != nxc.nex_screen(nex) else None


# What a recipe says of catalogue.nexclash_builds, whose hashes are those of the upstream builds: the menu is added after.
UPSTREAM = ("The bare NEX for the listed catalogue.nexclash_builds views matches the complete output in the corresponding "
            "NexClash build record.")
UPSTREAM_BUT_MENU = ("The bare NEX for the listed catalogue.nexclash_builds views, as it was before tools/play_menu.py added the "
                     "cheat menu in play, matches the complete output in the corresponding NexClash build record.")


def patch_as_it_was(path, patches, was):
    """The patch at path as it was: the file --was names, or the one at its place in the folder, or the only one of its
    name there; None without one."""
    if was is None or was.is_file():
        return was
    beside = was / (path.relative_to(patches) if patches.is_dir() else path.name)
    if beside.is_file():
        return beside
    found = [p for p in was.rglob("*.nxc") if p.name == path.name]
    if len(found) > 1:
        raise ValueError(f"{len(found)} patches of this name are in {was}.")
    return found[0] if found else None


class Update:
    def __init__(self, patch, recipe, index):
        self.patch, self.index = patch, index
        self.doc = load_recipe(recipe)
        self.targets = nxc.targets(patch)
        self.left_out, self.added, self.unchecked, self.proved = [], [], [], False

    def same_options(self):
        """ValueError unless the patch's options and cheats are the ones the recipe's views were made with."""
        entries = nxc.sets(self.patch) + nxc.big_sets(self.patch)
        now = {"sets": [binding(e) for e in entries],
               "trainers": [{"number": i, "name": t[1]} for i, t in enumerate(nxc.trainers(self.patch), 1)],
               "option_rules": [nxc.rule_text(self.patch, r) for r in nxc.rules_of(self.patch) or []]}
        for key, value in now.items():
            if self.doc.get("catalogue", {}).get(key, []) != value:
                raise ValueError(f"The patch's {key.replace('_', ' ')} are not the recipe's: the recipe needs its author.")

    def carry_over(self, was):
        """The recipe moved from the patch it was made with to this one: the cheats' list, and each view's banks where they
        are the menu's (tools/play_menu.py). ValueError if the recipe is not the old patch's, or if anything else changed."""
        old = Update(was, json.dumps(self.doc).encode(), self.index)
        old.same_options()
        if [(t["files"], md5s(t)) for t in old.targets] != [(t["files"], md5s(t)) for t in self.targets]:
            raise ValueError("The patch's files changed with its cheats: do one at a time.")
        self.take_rules(was)
        enhanced = {vid: view for vid, view in self.doc["views"].items() if view["base"] != "plain"}
        for vid, view in enhanced.items():
            if self.unknown(view):
                raise ValueError(f"View {vid} requires more than this tool has: the recipe needs its author.")
        cheats, kept = nxc.trainers(self.patch), nxc.trainers(was)
        same = cheats[:len(kept)] == kept
        if not same and any(v["coverage"].get("trainers") in ("partial", "complete") for v in self.doc["views"].values()):
            raise ValueError("A cheat the recipe describes is changed or gone: the recipe needs its author.")
        opened = [self.files(t) for t in self.targets]
        ids, done, menu = old.listed(opened), set(), set()
        for i, files in enumerate(opened):
            if not files or i not in ids:
                continue
            (_, old_nex, before), (_, nex, after) = old.rebuilder(files), self.rebuilder(files)
            for vid, view in enhanced.items():
                if ids[i] not in view["targets"]:
                    continue
                if not old.fits(old.doc["views"][vid], before):
                    raise ValueError(f"The patch as it was does not rebuild view {vid} from the originals given.")
                beyond = beyond_menu(old_nex(view), nex(view))
                if beyond:
                    raise ValueError(f"{beyond} of view {vid} changed beyond the menu in play: the recipe needs its author.")
                done.add(vid)
                menu |= {vid} if play_menu.places(nex(view)) else set()
                view["banks_sha256"] = layout_hash(after(view), view["mask"])
        left = [vid for vid in enhanced if vid not in done]
        if left:
            raise ValueError(f"None of the originals of view {left[0]} is given.")
        catalogue = self.doc.setdefault("catalogue", {})
        catalogue["trainers"] = [{"number": i, "name": t[1]} for i, t in enumerate(cheats, 1)]
        for view in self.doc["views"].values():
            known = view["coverage"].get("trainers")
            if known == "not-applicable" and cheats:
                view["coverage"]["trainers"] = "unmapped"
            elif known == "unmapped" and not cheats:
                view["coverage"]["trainers"] = "not-applicable"
            elif known == "complete" and len(cheats) > len(kept):
                view["coverage"]["trainers"] = "partial"
        if menu:
            self.doc.setdefault("features", {}).setdefault("menu-in-play", {
                "label": "Cheat menu in play (G+H)", "binding": "base", "effect": "other", "categories": ["menus"],
                "description": "G and H held together in play open the patch's cheats, each switched on or off there and then; "
                               "ENTER goes back with them, BREAK without. The code is firmware/nxcplay.asm, in a bank of its own.",
                "verification": "tools/play_menu.py rebuilds the patch from the one without the menu."})["views"] = sorted(menu)
        if menu & set(catalogue.get("nexclash_builds") or ()):
            for part in self.doc.get("engine", {}).get("components", {}).values():
                part.update({"evidence": UPSTREAM_BUT_MENU} if part.get("evidence") == UPSTREAM else {})

    def take_rules(self, was):
        """The recipe with the patch's rules between options, where rules were added to those it had: a view of options the
        new ones keep apart goes. ValueError if an old rule is gone, or if the recipe says more of such a view than its name."""
        text = lambda patch: [nxc.rule_text(patch, r) for r in nxc.rules_of(patch) or []]
        before, now = text(was), text(self.patch)
        if now == before:
            return
        if set(before) - set(now):
            raise ValueError("A rule between options is changed or gone: the recipe needs its author.")
        rules = nxc.rules_of(self.patch)
        key = {e["stream"]: (e["kind"], e["choice"]) for e in nxc.sets(self.patch) + nxc.big_sets(self.patch)}
        gone = {vid for vid, view in self.doc["views"].items()
                if view["sets"] and nxc.broken_rules(rules, {key[s["stream"]] for s in view["sets"]})}
        self.doc["views"] = {vid: view for vid, view in self.doc["views"].items() if vid not in gone}
        for feature in self.doc.get("features", {}).values():
            if "views" in feature:
                feature["views"] = [vid for vid in feature["views"] if vid not in gone]
        builds = self.doc.get("catalogue", {}).get("nexclash_builds") or {}
        for vid in gone & set(builds):
            del builds[vid]
        named = gone & set(re.findall(r'"([^"\\]+)"', json.dumps({k: v for k, v in self.doc.items() if k != "catalogue"})))
        if named:
            raise ValueError(f"The recipe describes view {sorted(named)[0]}, which the rules now keep out: it needs its author.")
        self.doc.setdefault("catalogue", {})["option_rules"] = now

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

    def unknown(self, view):
        """A view that the recipe tools cannot rebuild: one that requires more than they have, or the original with sets."""
        return bool(set(view.get("requires") or ()) - codecs.CAPABILITIES or view["base"] == "plain" and view["sets"])

    def fits(self, view, banks):
        if self.unknown(view):
            return False
        got = banks(view)                               # (a 48K file has not all the banks a 128K one's view may mask)
        return (all(s["offset"] + s["length"] <= len(got.get(s["bank"], b"")) for s in view["mask"])
                and layout_hash(got, view["mask"]) == view["banks_sha256"])

    def listed(self, opened):
        """{place among the patch's targets: the recipe's id} of the targets the recipe has: by what their files hold if
        they are among the originals (opened: each target's files), as two may share a name and a length; if they are
        not, by name, kind and length. ValueError if the recipe has one that the patch does not accept."""
        ids = {tid: tuple(f["sha256"] for f in t["files"]) for tid, t in self.doc["targets"].items()}
        found = {}
        for i, files in enumerate(opened):
            held = files and tuple(digest(d) for _, _, d in files)
            found.update({i: tid for tid, shas in ids.items() if shas == held})
        for i, target in enumerate(self.targets):
            if opened[i] is None:
                key = tuple((n, nxc.KIND_NAMES[k], s) for n, k, s in target["files"])
                same = [tid for tid, t in self.doc["targets"].items()
                        if identity(t["files"]) == key and tid not in found.values()]
                found.update({i: tid for tid in same[:1]})
        for tid, t in self.doc["targets"].items():
            if tid not in found.values():
                name = t["files"][0].get("name", tid)
                raise ValueError(f"The patch no longer accepts the recipe's {name}: the recipe needs its author.")
        return found

    def prove(self, tid, files):
        """ValueError unless the patch as it is now still gives a target the recipe lists every view it lists it for, with
        the build's own loading screens."""
        _, nex, banks = self.rebuilder(files)
        for vid, view in self.doc["views"].items():
            if tid not in view["targets"] or self.unknown(view):
                continue
            if not self.fits(view, banks):
                raise ValueError(f"The patch no longer rebuilds view {vid}: the recipe needs its author.")
            for aid, a in self.built_screens(vid).items():
                if a["params"]["sha256"].get(tid) != digest(nxc.nex_screen(nex(view))):
                    raise ValueError(f"{aid} is another picture in this build: the recipe needs its author.")
            self.proved |= view["base"] == "enhanced"

    # ---- the loading screens read from the original

    def built_screens(self, vid):
        return {aid: a for aid, a in codecs.every(self.doc).items() if a["view"] == vid
                and isinstance(a["params"].get("sha256"), dict) and a["params"].get("source") != "first-original"}

    def list_built_screens(self, tid, vid, nex):
        """The target in the loading screens of a view that are the build's own: the same for every file."""
        for aid, a in self.built_screens(vid).items():
            sha = digest(nxc.nex_screen(nex(self.doc["views"][vid])))
            if sha not in a["params"]["sha256"].values():
                raise ValueError(f"{aid} is another picture in this build: the recipe needs its author.")
            a["params"]["sha256"][tid] = sha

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
        for feature in self.doc.get("features", {}).values():
            if like in feature.get("views", ()):        # (active there too: the same options)
                feature["views"].append(name)
        return name

    def set_apart(self, aid):
        """A loading screen moved from the view it shares with other assets to one of its own, for the same files."""
        a = codecs.every(self.doc)[aid]
        if any(aid in c["assets"] if c.get("assets") else c.get("view") == a["view"] for c in self.doc.get("checks", ())):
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
                aid = known[sha]
                held = self.doc["assets"] if aid in self.doc["assets"] else self.doc["pending_assets"]
                a = copy.deepcopy(held[aid])
                a["params"].update(offset=at, sha256={tid: sha})
                covered = self.doc["views"][held[aid]["view"]]["coverage"]
                a["view"] = self.new_view(f"{like}-{aid}-{tid}", like, [tid])
                self.doc["views"][a["view"]]["coverage"].setdefault(a["kind"], covered.get(a["kind"], "partial"))
                name, n = f"{aid}-{tid}", 2
                while name in codecs.every(self.doc):
                    name, n = f"{aid}-{tid}-{n}", n + 1
                held[name] = a
                return

    # ---- a file more

    def join(self, tid, files, snap, nex, banks):
        """The target in one view of each layout it rebuilds."""
        views, layouts = self.doc["views"], {}
        for vid, view in views.items():
            key = json.dumps([view["base"], view["sets"], view["mask"], view["banks_sha256"], view.get("requires") or []],
                             sort_keys=True)
            layouts.setdefault(key, []).append(vid)
        first, plain = files[0][2], None
        for vids in layouts.values():
            view = views[vids[0]]
            if view["base"] == "plain" and not self.unknown(view):
                plain = plain or vids[0]
            if not self.fits(view, banks):
                continue
            screens = [v for v in vids if self.only_screens(v)]
            others = [v for v in vids if v not in screens] or [screens.pop(0)]

            def has(vid):
                return all(digest(first[a["params"]["offset"]:][:SCREEN]) in a["params"]["sha256"].values()
                           for a in self.screens(vid).values())
            into = next((v for v in others if self.screens(v) and has(v)), others[0])
            held = [(v, t) for v in vids for a in self.screens(v).values() for t in a["params"]["sha256"]]
            if any([t for _, t in held].count(t) > 1 and (v != into or not has(into)) for v, t in held):
                raise ValueError(f"The recipe has two of the original's loading screens for one file ({into}), and "
                                 f"{files[0][0]} does not join both: the recipe needs its author.")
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

    def run(self, before=None):
        """-> the recipe, brought up to date. self.added and self.left_out name the files."""
        doc = self.doc
        before = before or copy.deepcopy(doc)
        if set(doc.get("requires") or ()) - codecs.CAPABILITIES:
            raise ValueError("The recipe requires more than these tools have.")
        self.same_options()
        opened = [self.files(t) for t in self.targets]
        listed = self.listed(opened)
        for i, tid in listed.items():
            if opened[i]:
                self.prove(tid, opened[i])
                for f, (name, _, _) in zip(doc["targets"][tid]["files"], opened[i]):
                    f.update({"name": name} if "name" in f else {})
            else:
                self.unchecked.append(" + ".join(n for n, _, _ in self.targets[i]["files"]))
        if not self.proved:
            raise ValueError("None of the files the recipe lists is among the originals, so nothing can be checked.")
        usual = next(iter(doc["targets"].values()))["release"]
        for i, target in enumerate(self.targets):
            files = opened[i]
            if i in listed:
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
        catalogue = doc.setdefault("catalogue", {})
        catalogue["patch_sha256"] = digest(self.patch)
        catalogue["patch_version"] = nxc.patch_version(self.patch)
        blocks = dict(nxc.blocks(self.patch)[1])
        proof = blocks.get(b"PRF1")
        if not proof and {"patch_proof_sha256", "patch_proof"} & set(catalogue):
            raise ValueError("The patch has no proof any more, which the recipe has: the recipe needs its author.")
        proved_with = catalogue.get("patch_proof_sha256")
        if "patch_proof_sha256" in catalogue:
            catalogue["patch_proof_sha256"] = digest(proof)
        for key, tag in (("patch_info", b"INF1"), ("patch_proof", b"PRF1")):
            if key in catalogue:
                now, was = notes(blocks.get(tag, b"")), catalogue[key]
                same = digest(proof or b"") == proved_with  # (a line the author left out of an unchanged proof stays out)
                catalogue[key] = {k: v for k, v in now.items() if k in was} if tag == b"PRF1" and same else now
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


def update(path, index, was=None):
    """-> (the recipe's new bytes, the ids added, the files left out, those listed but not checked) for the recipe beside
    a patch."""
    recipe = path.with_suffix(".nxcr").read_bytes()
    job = Update(path.read_bytes(), recipe, index)
    if was and job.doc.get("catalogue", {}).get("patch_sha256") != digest(job.patch):  # (else it followed the patch before)
        job.carry_over(was)
    doc = job.run(load_recipe(recipe))
    return (recipe if doc == load_recipe(recipe) else written(doc, recipe)), job.added, job.left_out, job.unchecked


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("patches", type=Path)
    parser.add_argument("originals", nargs="+", type=Path)
    parser.add_argument("--was", type=Path, help="the patch, or the folder of them, as it was before its cheats or menu changed")
    parser.add_argument("--dry-run", action="store_true", help="work it out and say it, without writing")
    args = parser.parse_args()
    paths = sorted(args.patches.rglob("*.nxc")) if args.patches.is_dir() else [args.patches]
    paths = [p for p in paths if p.with_suffix(".nxcr").is_file()]
    if not paths:
        parser.error("No patch with a recipe beside it")
    if args.was and not args.was.exists():
        parser.error(f"There is no {args.was}")
    if args.was and args.was.is_file() and len(paths) > 1:
        parser.error("--was names one patch, and there are several: name a folder")
    errors = 0
    index = index_originals(args.originals, {s for p in paths for t in nxc.targets(p.read_bytes()) for _, _, s in t["files"]})
    for path in paths:
        recipe = path.with_suffix(".nxcr")
        try:
            was = patch_as_it_was(path, args.patches, args.was)
            data, added, left_out, unchecked = update(path, index, was.read_bytes() if was else None)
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
        for name in unchecked:
            print(f"{recipe.name}: {name} is not among the originals: listed as it was, not checked.", flush=True)
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
