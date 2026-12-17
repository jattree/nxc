"""A patch's whole meal both ways: every asset of a .nxc and its .nxb exported with the player's original, the files
read back, and a new patch, pack and recipe saved from them (spec/NXCR-FORMAT.md, "Read, import and save").

    project = RecipeProject(patch, originals)   the recipe beside the patch (or recipe=), the packs beside it, the
                                                original matched to a target; every view checked as it is first used
    project.export(aid) -> bytes                one asset's file
    project.export_all(folder)                  every asset, each at project.path_of(aid), and recipe.nxcr
    project.read(files) -> changed              {aid: file bytes} -> {aid: what it holds now} for the assets changed
    project.read_folder(folder) -> changed      the same for the files of an export folder
    project.rebuild(changed, stem) -> (patch, {pack file: bytes}, recipe bytes)
    project.save(changed, output)               writes output (.nxc) and its .nxcr, .nxb and .nfo beside it

Read back unchanged, everything is the same bytes as before: the patch, its pack and its recipe. A change is saved in
the asset's owner: a pack entry in a new .nxb (the art's revision raised), the base build or a set in the .nxc (every
set's CRC, OUT1, PAK1 and the check value worked out again), and the recipe with its new revision. The new patch is
then rebuilt for every view and compared with what the edit asks for, and every view's guard is checked.
"""
import hashlib
import json
import struct
import sys
import tempfile
import zlib
from pathlib import Path

import nxb
import nxc
import nxcr_codecs as codecs
from nxcr_preview import layout_hash, options

RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"{p}{i}" for p in ("COM", "LPT") for i in range(1, 10))}


def load_recipe(data):
    def invalid(number):
        raise ValueError(f"Invalid JSON number: {number}")

    def unique(pairs):
        out = {}
        for k, v in pairs:
            if k in out:
                raise ValueError(f"Duplicate JSON member {k!r}")
            out[k] = v
        return out

    doc = json.loads(data.decode("utf-8"), object_pairs_hook=unique, parse_constant=invalid)
    version = doc.get("format_version", "")
    if doc.get("format") != "NXCR" or not isinstance(version, str) or not version.startswith("1."):
        raise ValueError("Unsupported recipe format or major version.")
    return doc


def schema_check(doc):
    """The recipe against spec/NXCR-1.0.schema.json, its pending assets as assets, when jsonschema is installed."""
    try:
        from jsonschema import Draft202012Validator
    except ImportError:
        return False
    root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))     # the Workbench's frozen codec too
    schema = root / "spec" / "NXCR-1.0.schema.json"
    checked = dict(doc, format_version="1.0", assets=codecs.every(doc))
    error = next(Draft202012Validator(json.loads(schema.read_bytes())).iter_errors(checked), None)
    if error:
        raise ValueError(f"Invalid NXCR at {error.json_path}: {error.message}")
    return True


def recipe_text(doc):
    """A recipe as the toolkit writes one: two-space indents, ASCII, a final LF."""
    return (json.dumps(doc, indent=2, ensure_ascii=True) + "\n").encode("ascii")


def match_originals(doc, files):
    """(target id, the files in the target's order) for the original files given in any order."""
    signatures = [(len(d), hashlib.sha256(d).hexdigest()) for d in files]
    for tid, target in doc["targets"].items():
        expected = [(f["size"], f["sha256"]) for f in target["files"]]
        if sorted(expected) == sorted(signatures):
            left = list(range(len(files)))
            ordered = []
            for sig in expected:
                i = next(i for i in left if signatures[i] == sig)
                left.remove(i)
                ordered.append(files[i])
            return tid, ordered
    raise ValueError("Select all the files of one original release this recipe names:\n" + "\n".join(
        " + ".join(f["name"] for f in t["files"]) for t in doc["targets"].values()))


def bank_starts(nex):
    banks = nxc.nex_banks(nex)
    at = len(nex) - len(banks) * nxc.BANK
    return {b: at + i * nxc.BANK for i, b in enumerate(banks)}


def overlay(nex, chunks):
    """The .nex with each bank's chunk applied."""
    out, starts = bytearray(nex), bank_starts(nex)
    for b, chunk in chunks.items():
        for place, o in enumerate(nxc.chunk_offsets(chunk), nxc.BITMAP):
            out[starts[b] + o] = chunk[place]
    return bytes(out)


def covered(chunks):
    """{(bank, offset)} a set's chunks write."""
    return {(b, o) for b, chunk in chunks.items() for o in nxc.chunk_offsets(chunk)}


def positions(spans):
    return [(s["bank"], s["offset"] + i) for s in spans for i in range(s["length"])]


class RecipeProject:
    def __init__(self, patch, originals, recipe=None, packs=None):
        self.input_patch = Path(patch).resolve()
        self.recipe_path = Path(recipe or self.input_patch.with_suffix(".nxcr")).resolve()
        if not self.recipe_path.is_file():
            raise ValueError(f"Put the recipe {self.recipe_path.name} beside the patch.")
        self.recipe_data = self.recipe_path.read_bytes()
        self.doc = doc = load_recipe(self.recipe_data)
        self.schema_checked = schema_check(doc)
        if set(doc.get("requires") or ()) - codecs.CAPABILITIES:
            raise ValueError("This recipe needs capabilities these tools do not have.")
        self.patch = self.input_patch.read_bytes()
        guard = doc.get("catalogue", {}).get("patch_sha256")
        if guard and hashlib.sha256(self.patch).hexdigest() != guard:
            raise ValueError("The patch differs from the one the recipe describes (catalogue.patch_sha256).")
        self.pack_paths = {}
        self.packs = dict(packs or {})
        records = doc.get("packs") or []
        for record in records:
            if record["file"] in self.packs:
                continue
            # A pack is named with its patch's stem (spec/NXB-FORMAT.md); the recipe's name is the fallback.
            for path in ([self.input_patch.with_suffix(".nxb")] if len(records) == 1 else []) + [
                    self.input_patch.parent / record["file"]]:
                if path.is_file():
                    self.packs[record["file"]] = path.read_bytes()
                    self.pack_paths[record["file"]] = path.resolve()
                    break
        bad = codecs.pack_records(doc, self.packs)
        if bad:
            raise ValueError("; ".join(f"{name}: {why}" for name, why in sorted(bad.items())))
        self.original_paths = tuple(Path(p).resolve() for p in dict.fromkeys(originals))
        files = [p.read_bytes() for p in self.original_paths]
        self.target, ordered = match_originals(doc, files)
        kinds = [f["kind"] for f in doc["targets"][self.target]["files"]]
        self.game = ordered[0] if len(ordered) == 1 else nxc.FileSet(
            ordered, [nxc.kind_of_name("game." + k) for k in kinds])
        self.opened = nxc.check_key(self.patch, self.game)
        self.views = {vid: v for vid, v in doc["views"].items()
                      if self.target in v["targets"] and not set(v.get("requires") or ()) - codecs.CAPABILITIES}
        every = codecs.every(doc)
        for aid, a in every.items():
            if a["view"] not in doc["views"]:
                raise ValueError(f"Asset {aid} names an unknown view.")
        # This original's assets: those of a view that names its target, even one these tools cannot build (pending).
        # Another release's assets are not exported, read or checked here; a save keeps their recipe entries as they are.
        self.assets = {aid: a for aid, a in every.items() if self.target in doc["views"][a["view"]]["targets"]}
        self.other_releases = sorted(set(every) - set(self.assets))
        self._nex, self._banks = {}, {}
        self.src = codecs.Source(doc, self.banks, self.patch, self.packs, self.nex, ordered[0], self.target)
        self.paths = self.export_paths()

    # ------------------------------------------------------------------------------------------ the views

    def build(self, vid):
        if vid not in self._banks:
            if vid not in self.views:
                raise ValueError(f"View {vid} is not available for this original.")
            view = self.views[vid]
            if view["base"] == "plain":
                if view["sets"]:
                    raise ValueError(f"View {vid}: option sets over the plain game need a newer reader.")
                nex, banks = None, dict(nxc.game_snapshot(self.opened, self.game).banks)
            else:
                nex = nxc.apply(self.patch, game=self.game, **options(view))
                banks = nxc.nex_banks(nex)
            if layout_hash(banks, view["mask"]) != view["banks_sha256"]:
                raise ValueError(f"View {vid}: the rebuilt banks differ from the recipe's guard.")
            self._nex[vid], self._banks[vid] = nex, banks
        return self._nex[vid], self._banks[vid]

    def banks(self, vid):
        return self.build(vid)[1]

    def nex(self, vid):
        nex = self.build(vid)[0]
        if nex is None:
            raise ValueError(f"View {vid} is the plain game: it has no .nex.")
        return nex

    # ------------------------------------------------------------------------------------------ export

    def exportable(self, aid):
        a = self.assets.get(aid)                      # None: another release's asset
        return a is not None and a["view"] in self.views and codecs.supported(a)

    def readable(self, aid):
        return self.exportable(aid) and codecs.readable(self.assets[aid])

    def pending(self):
        """The assets these tools cannot export for this original: an unknown codec or requirement, or a view blocked."""
        return sorted(aid for aid in self.assets if not self.exportable(aid))

    def export_paths(self):
        """Each asset's place in an export folder: its file name, or view/kind/file when two assets share a name."""
        names = [a["file"] for a in self.assets.values()]
        flat = len(set(n.lower() for n in names)) == len(names)
        out = {}
        for aid, a in self.assets.items():
            name = Path(a["file"])
            if name.name != a["file"] or name.stem.split(".")[0].upper() in RESERVED or a["file"] in ("", ".", ".."):
                raise ValueError(f"Asset {aid} has an invalid file name {a['file']!r}.")
            out[aid] = Path(a["file"]) if flat else Path(a["view"]) / a["kind"] / a["file"]
        return out

    def path_of(self, aid):
        return self.paths[aid]

    def export(self, aid):
        return codecs.export(self.assets[aid], self.src)

    def export_all(self, folder, recipe_copy=True):
        """Every asset these tools export into an empty folder, and the recipe as recipe.nxcr -> [ids exported]."""
        folder = Path(folder)
        if folder.exists() and any(folder.iterdir()):
            raise ValueError("Choose an empty folder for the exported assets.")
        done = []
        for aid in self.assets:
            if not self.exportable(aid):
                continue
            path = folder / self.paths[aid]
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(self.export(aid))
            done.append(aid)
        if recipe_copy:
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "recipe.nxcr").write_bytes(self.recipe_data)
        return done

    # ------------------------------------------------------------------------------------------ import

    def stored(self, aid):
        return codecs.stored(self.assets[aid], self.src)

    def read(self, files):
        """{aid: file bytes} -> {aid: what it holds now} for the assets whose file changes them, read in dependency
        order. A preview whose file changes it, or a file for an asset with no reader, is refused."""
        other = set(files) & set(self.other_releases)
        if other:
            raise ValueError("These assets are another release's: open the patch with that release's files to change "
                             "them: " + ", ".join(sorted(other)))
        unknown = set(files) - set(self.assets)
        if unknown:
            raise ValueError("Unknown assets: " + ", ".join(sorted(unknown)))
        done, changed = {}, {}
        for aid in codecs.order(self.assets):
            if aid not in files:
                continue
            a = self.assets[aid]
            if not self.readable(aid):
                raise ValueError(f"{a['file']}: no reader for {a['codec']} here, so it cannot be imported.")
            try:
                new = codecs.read(a, self.src, files[aid], done)
            except (ValueError, nxc.Wrong) as exc:
                raise ValueError(f"{a['file']}: {exc}") from exc
            done[aid] = new
            if new != self.stored(aid):
                if a.get("access") != "editable" or "owner" not in a:
                    raise ValueError(f"{a['file']} is a preview: the recipe gives it no owner to change.")
                changed[aid] = new
        return changed

    def read_folder(self, folder):
        """The files of an export folder that have a reader -> what read gives. A missing file is left as it is."""
        folder = Path(folder)
        files = {aid: (folder / self.paths[aid]).read_bytes() for aid in self.assets
                 if self.readable(aid) and (folder / self.paths[aid]).is_file()}
        return self.read(files)

    def owned(self):
        """{stream: {(bank, offset)}}: the bytes each set's own assets hold, in the views that select the set."""
        if not hasattr(self, "_owned"):
            self._owned = {}
            for a in self.assets.values():
                if isinstance(a.get("owner"), int) and a.get("spans"):
                    self._owned.setdefault(a["owner"], set()).update(positions(a["spans"]))
        return self._owned

    def pinned(self, stream, chunks, base_writes):
        """The bytes a base edit changes that the set's own assets hold where the set left the base's byte (its chunks
        do not write it). Shared spans are aliases: the edit is the base asset's, so the set keeps its byte there and
        its asset is unchanged (spec/NXCR-FORMAT.md, "Read, import and save")."""
        return (set(base_writes) & self.owned().get(stream, set())) - covered(chunks)

    def unmasked(self):
        """{aid: [views]}: an editable asset's bytes a view shows but does not mask, so its guard fails after an edit
        there (spec/NXCR-FORMAT.md: every editable footprint is masked in each view it is visible in). A base asset is
        not shown where a set of the view changes the byte or holds it in an asset of its own."""
        st, bl = self.opened[:2]
        chunks = {e["stream"]: covered(dict(nxc.read_set(st, e)[1]))
                  for e in (nxc.parse_set(d) for t, d in bl if t == nxc.SET_TAG)}
        masks = {vid: {(m["bank"], m["offset"] + i) for m in v["mask"] for i in range(m["length"])}
                 for vid, v in self.views.items()}
        out = {}
        for aid, a in self.assets.items():
            owner = a.get("owner")
            if a.get("access") != "editable" or not a["spans"] or (owner != "base" and not isinstance(owner, int)):
                continue
            places = set(positions(a["spans"]))
            for vid, view in self.views.items():
                if view["base"] == "plain":
                    continue
                streams = [x["stream"] for x in view["sets"]]
                if owner == "base":                   # neither a set's changes nor its own assets (kept: pinned)
                    shown = places - set().union(*(chunks.get(x, set()) | self.owned().get(x, set()) for x in streams))
                else:
                    shown = places if owner in streams else set()
                if shown - masks[vid]:
                    out.setdefault(aid, []).append(vid)
        return out

    # ------------------------------------------------------------------------------------------ save

    def rebuild(self, changed, stem=None):
        """(patch, {pack file name: bytes}, recipe bytes) with the changes saved in their owners. Nothing changed: the
        input's own bytes. stem: the output's stem, which the recipe then names its pack by."""
        packs = dict(self.packs)
        if not changed:
            return self.patch, packs, self.recipe_data
        writes, entries, screen, trainers, owners = {}, {}, None, None, {}
        for aid, new in changed.items():
            a = self.assets[aid]
            kind = codecs.CODECS[a["codec"]].kind
            if kind == "pack":
                entries.setdefault(a["params"]["pack"], {})[int(a["params"]["key"], 16)] = new
                continue
            owner = a.get("owner")
            if owner != "base" and not isinstance(owner, int):
                raise ValueError(f"{a['file']}: its owner {owner!r} needs a newer writer.")
            if kind == "trainers":
                trainers = new
            elif kind == "screen":
                if a["params"]["source"] != "nex-ula" or owner != "base":
                    raise ValueError(f"{a['file']}: a loading screen is saved in the patch's own screen only.")
                screen = new
            else:
                self.span_writes(aid, a, new, writes, owners)
        patch = self.patch
        if writes or screen is not None or trainers is not None:
            patch = self.rebuild_patch(writes, screen, trainers, owners)
        for name, new in entries.items():
            packs[name] = nxb.rewrite(self.packs[name], new)
        return patch, packs, self.new_recipe(patch, packs, stem, {k: v for k, v in changed.items()
                                                                  if codecs.CODECS[self.assets[k]["codec"]].kind == "screen"})

    def span_writes(self, aid, a, new, writes, owners):
        view = self.views.get(a["view"])
        if view is None or view["base"] == "plain":
            raise ValueError(f"{a['file']}: the original game is never written.")
        owner = a["owner"]
        if owner != "base" and owner not in {s["stream"] for s in view["sets"]}:
            raise ValueError(f"{a['file']}: its view does not have its owner, set {owner}.")
        old = self.stored(aid)
        places = positions(a["spans"])
        if len(new) != len(old) or len(old) != len(places):
            raise ValueError(f"{a['file']}: the asset's size changed.")
        mine = writes.setdefault(owner, {})
        for place, x, y in zip(places, old, new):
            if x == y:
                continue
            if place in mine and mine[place] != y:
                raise ValueError(f"{a['file']} and {self.assets[owners[place]]['file']} change bank {place[0]} "
                                 f"offset {place[1]} differently.")
            mine[place], owners[place] = y, aid

    def rebuild_patch(self, writes, screen, trainers, owners):
        st, bl = self.opened[:2]
        game = self.game
        if any(t == nxc.BIG_TAG for t, _ in bl):
            raise ValueError("This patch has an option with banks of its own (SET3): this writer does not change it.")
        old_base = nxc.apply(self.patch, game=game)
        base_writes = writes.get("base", {})
        new_base = bytearray(old_base)
        starts = bank_starts(old_base)
        for (b, o), v in base_writes.items():
            new_base[starts[b] + o] = v
        size = nxc.screen_size(old_base[10])
        if screen is not None:
            if len(screen) != size:
                raise ValueError("The loading screen's size differs from the patch's.")
            new_base[512:512 + size] = screen
        new_base = bytes(new_base)
        base_changed = new_base != old_base
        sets = [nxc.parse_set(d) for t, d in bl if t == nxc.SET_TAG]
        old_chunks, new_chunks, crcs = {}, {}, {}
        for e in sets:
            crc, chunks = nxc.read_set(st, e)
            chunks = dict(chunks)
            if zlib.crc32(overlay(old_base, chunks)) != crc:
                raise ValueError(f"Set {e['name'].decode()}: its CRC is not that of its own build; it is not changed.")
            old_chunks[e["stream"]] = chunks
            mine = writes.get(e["stream"], {})
            if not base_changed and not mine:
                continue
            alone = bytearray(overlay(new_base, chunks))
            for b, o in self.pinned(e["stream"], chunks, base_writes):
                alone[starts[b] + o] = old_base[starts[b] + o]     # the set's own asset keeps its byte
            for (b, o), v in mine.items():
                alone[starts[b] + o] = v
            alone = bytes(alone)
            banks = nxc.nex_banks(alone)
            base_banks = nxc.nex_banks(new_base)
            touched = {b for b, _ in mine} | {b for b, _ in base_writes}
            made = {b: c for b, c in chunks.items() if b not in touched}
            for b in touched:
                chunk = nxc.make_chunk(base_banks[b], banks[b])
                if chunk is not None:
                    nxc.check_chunk(chunk)
                    made[b] = chunk
            new_chunks[e["stream"]], crcs[e["stream"]] = made, zlib.crc32(alone)
        self.check_overlaps(sets, old_chunks, new_chunks, owners)
        out = []
        for tag, d in bl:
            if tag == nxc.SET_TAG and d[0] in new_chunks:
                d = self.set_block(st, d, old_chunks[d[0]], new_chunks[d[0]], crcs[d[0]])
            elif tag == b"OUT1" and base_changed:
                d = st.block(b"OUT1")(struct.pack("<II", zlib.crc32(new_base), len(new_base)))
            elif tag == b"INF1" and base_changed:
                d = self.with_nex_md5(d, new_base)
            elif tag == b"SCR1" and screen is not None:
                k = struct.unpack_from("<BH", d)[0]
                part = new_base[512 + k * nxc.SCREEN_CHUNK:512 + min(size, (k + 1) * nxc.SCREEN_CHUNK)]
                if part != old_base[512 + k * nxc.SCREEN_CHUNK:512 + min(size, (k + 1) * nxc.SCREEN_CHUNK)]:
                    plain = part.rstrip(b"\0")
                    d = struct.pack("<BH", k, len(plain)) + (st.block(b"SCR1", k)(nxc.zx0(plain)) if plain else b"")
            elif tag == b"BNK1":
                b = d[0]
                if any(bb == b for bb, _ in base_writes):
                    data = new_base[starts[b]:starts[b] + nxc.BANK].rstrip(b"\0")
                    d = struct.pack("<BH", b, len(data)) + (st.block(b"BNK1", b)(nxc.zx0(data)) if data else b"")
            out.append([tag, d])
        whole = {d[0] for t, d in bl if t == b"BNK1"}
        sites = {(b, o): v for (b, o), v in base_writes.items() if b not in whole}
        if sites:
            out = [[t, self.site_table(st, d, sites) if t == b"SIT1" else d] for t, d in out]
        if trainers is not None:
            at = next((i for i, (t, _) in enumerate(out) if t == b"TRN1"), None)
            if at is None:
                at = next(i for i, (t, _) in enumerate(out) if t == b"OUT1")
            rest = [x for x in out if x[0] != b"TRN1"]
            at = sum(1 for x in out[:at] if x[0] != b"TRN1")
            out = rest[:at] + [[b"TRN1", nxc.trn1(name, pokes)] for name, pokes in trainers] + rest[at:]
        result = nxc.seal(self.patch[:nxc.CHECK_AT], out, st)
        if any(t in (nxc.PAK_TAG, nxc.PKS_TAG) for t, _ in bl):
            result = nxc.with_pak(result, game)
        self.verify(result, writes, screen, old_chunks, trainers is not None)
        return result

    @staticmethod
    def with_nex_md5(d, nex):
        """INF1 with its nex_md5 that of the new default build, as nxc.py make writes it (the MD5 of the .nex it is
        given, which the patch with every option off rebuilds); the line where it was, and none if it had none."""
        return b"\n".join(b"nex_md5=" + hashlib.md5(nex).hexdigest().encode() if line.startswith(b"nex_md5=") else line
                          for line in d.split(b"\n"))

    @staticmethod
    def set_block(st, d, old, new, crc):
        """A SET2 block with new chunks and CRC: its head as it was, a chunk kept as it was stored where it is the same."""
        e = nxc.parse_set(d)
        streams = {}
        nxc.read_set(st, e, streams)
        head = d[:len(d) - len(e["data"])]
        body = head + nxc.set_use(st, e["stream"], nxc.SET_CRC_INDEX)(struct.pack("<I", crc))
        for b in sorted(new, key=nxc.ORDER.index):
            if old.get(b) == new[b]:
                stream = nxc.set_use(st, e["stream"], b)(streams[b])
            else:
                stream = nxc.set_use(st, e["stream"], b)(nxc.zx0(new[b]))
            body += struct.pack("<BH", b, len(stream)) + stream
        return body

    @staticmethod
    def site_table(st, d, sites):
        """SIT1 with the base build's new bytes in the snapshot's banks: every site kept (another accepted dump needs
        them too), a byte inside one changed there, and a new site for each run of bytes outside them."""
        table = nxc.unzx0(st.block(b"SIT1")(d), nxc.SITE_TABLE_MAX) if d else struct.pack("<H", 0)
        count, i, runs = struct.unpack_from("<H", table)[0], 2, []
        for _ in range(count):
            b, o, n = struct.unpack_from("<BHH", table, i)
            runs.append([b, o, bytearray(table[i + 5:i + 5 + n])])
            i += 5 + n
        left = dict(sites)
        for b, o, data in runs:
            for k in range(len(data)):
                if (b, o + k) in left:
                    data[k] = left.pop((b, o + k))
        for (b, o) in sorted(left, key=lambda p: (nxc.ORDER.index(p[0]), p[1])):
            if runs and runs[-1][0] == b and runs[-1][1] + len(runs[-1][2]) == o and (b, o) in left:
                runs[-1][2].append(left[(b, o)])
            else:
                runs.append([b, o, bytearray((left[(b, o)],))])
        table = struct.pack("<H", len(runs)) + b"".join(struct.pack("<BHH", b, o, len(x)) + bytes(x) for b, o, x in runs)
        if len(table) > nxc.SITE_TABLE_MAX:
            raise ValueError("The base build's changes make the site table too big for a loader.")
        return st.block(b"SIT1")(nxc.zx0(table))

    def check_overlaps(self, sets, old, new, owners):
        """Two sets a player can choose together may not change the same bytes; a trainer may not change a toggle's."""
        for i, e in enumerate(sets):
            for f in sets[i + 1:]:
                if e["stream"] not in new and f["stream"] not in new:
                    continue
                if covered(old[e["stream"]]) & covered(old[f["stream"]]):
                    continue                          # already sharing bytes: alternatives never chosen together
                both = covered(new.get(e["stream"], old[e["stream"]])) & covered(new.get(f["stream"], old[f["stream"]]))
                if both:
                    who = {self.assets[owners[p]]["file"] for p in both if p in owners}
                    raise ValueError(f"The edit ({', '.join(sorted(who)) or 'the base build'}) makes the options "
                                     f"{e['name'].decode()} and {f['name'].decode()} change the same bytes.")

    def expected(self, vid, writes, screen, old_chunks):
        """What a view must build after the edit: base changes where no set of the view changes the byte or holds it in
        an asset of its own, its sets' changes, the new screen."""
        view = self.views[vid]
        out = bytearray(self.nex(vid))
        starts = bank_starts(out)
        chosen = [s["stream"] for s in view["sets"]]
        base = writes.get("base", {})
        hidden = set().union(*(covered(old_chunks[s]) | self.pinned(s, old_chunks[s], base) for s in chosen))
        for (b, o), v in writes.get("base", {}).items():
            if (b, o) not in hidden:
                out[starts[b] + o] = v
        for s in chosen:
            for (b, o), v in writes.get(s, {}).items():
                out[starts[b] + o] = v
        if screen is not None:
            out[512:512 + len(screen)] = screen
        return bytes(out)

    def verify(self, result, writes, screen, old_chunks, trainers):
        """The new patch against every view: it opens, builds what the edit asks for and keeps the view's guard; INF1's
        nex_md5, where the edit changed it, is the new default build's."""
        nxc.check_key(result, self.game)
        md5 = nxc.text_fields(result, b"INF1").get("nex_md5")
        if md5 != nxc.text_fields(self.patch, b"INF1").get("nex_md5") \
                and md5 != hashlib.md5(nxc.apply(result, game=self.game)).hexdigest():
            raise ValueError("The new patch's INF1 nex_md5 is not that of its default build.")
        unguarded = []
        for vid, view in self.views.items():
            if view["base"] == "plain":
                continue
            want = self.expected(vid, writes, screen, old_chunks)
            got = nxc.apply(result, game=self.game, **options(view))
            if got != want:
                raise ValueError(f"View {vid}: the new patch does not build what the edit asks for.")
            if layout_hash(nxc.nex_banks(got), view["mask"]) != view["banks_sha256"]:
                unguarded.append(vid)
            if trainers and nxc.trainers(result):
                nxc.apply(result, game=self.game, chosen=list(range(1, len(nxc.trainers(result)) + 1)), **options(view))
        if unguarded:
            raise ValueError("The recipe does not mask the bytes this edit changes in view(s) " + ", ".join(unguarded)
                             + ": their guard would fail. The recipe's masks need those spans first.")

    def new_recipe(self, patch, packs, stem=None, screens=None):
        """The recipe after an edit, changed only where it records what changed: the patch's fingerprint, a new loading
        screen's, each pack's record and entries where they now lie, and (with stem) the pack named for the new patch.
        A changed recipe gets the next revision; otherwise it is the same bytes."""
        doc = json.loads(self.recipe_data)
        before = json.loads(self.recipe_data)
        if doc.get("catalogue", {}).get("patch_sha256"):
            doc["catalogue"]["patch_sha256"] = hashlib.sha256(patch).hexdigest()
        records = doc.get("packs") or []
        names = {r["file"]: (f"{stem}.nxb" if stem and len(records) == 1 else r["file"]) for r in records}
        for record in records:
            data = packs.get(record["file"])
            if data is None:
                continue
            record.update(file=names[record["file"]], size=len(data), sha256=hashlib.sha256(data).hexdigest())
            for e in record.get("entries", []):
                at = nxb.find(data, int(e["key"], 16))
                e.update(offset=at[0], length=at[1], crc32="%08X" % at[2])
        for group in ("assets", "pending_assets"):
            for aid, a in (doc.get(group) or {}).items():
                p = a["params"]
                if aid in (screens or {}):
                    p["sha256"] = {k: hashlib.sha256(screens[aid]).hexdigest() for k in p["sha256"]}
                if codecs.PACK_ENTRY in (a.get("requires") or ()) and p.get("pack") in packs:
                    at = nxb.find(packs[p["pack"]], int(p["key"], 16))
                    p.update(pack=names[p["pack"]], offset=at[0], length=at[1], crc32="%08X" % at[2])
        if doc == before:
            return self.recipe_data
        doc["revision"] = doc["revision"] + 1
        return recipe_text(doc)

    def check_destination(self, path):
        inputs = {*self.original_paths, self.input_patch, self.recipe_path, *self.pack_paths.values()}
        if Path(path).resolve() in inputs:
            raise ValueError("Choose a new output: the inputs are never overwritten.")

    def outputs(self, changed, output):
        """{path: bytes} of everything a save writes beside output: the patch, its recipe, its pack, its .nfo."""
        output = Path(output)
        if output.suffix.lower() != ".nxc":
            raise ValueError("Save the patch with an .nxc extension.")
        if not output.parent.is_dir():
            raise ValueError(f"The folder {output.parent} does not exist.")
        patch, packs, recipe = self.rebuild(changed, output.stem)
        files = {output: patch, output.with_suffix(".nxcr"): recipe}
        if len(packs) == 1:
            files[output.with_suffix(".nxb")] = next(iter(packs.values()))
        else:
            for name, data in packs.items():
                files[output.parent / name] = data
        nfo = self.input_patch.with_suffix(".nfo")
        if patch == self.patch and nfo.is_file():
            files[output.with_suffix(".nfo")] = nfo.read_bytes()
        else:
            import make_nfo
            files[output.with_suffix(".nfo")] = make_nfo.nfo(patch, output.stem).encode("ascii")
        return files

    def save(self, changed, output):
        """Write the new patch and its companions, each a new file: none is overwritten; on failure none is left."""
        files = self.outputs(changed, output)
        for path in files:
            self.check_destination(path)
            if path.exists():
                raise ValueError(f"Choose a new name: {path.name} already exists.")
        written = []
        try:
            with tempfile.TemporaryDirectory(dir=Path(output).parent) as tmp:
                for n, (path, data) in enumerate(files.items()):
                    staged = Path(tmp) / str(n)
                    staged.write_bytes(data)
                for n, (path, data) in enumerate(files.items()):
                    with path.open("xb") as stream:
                        written.append(path)
                        stream.write((Path(tmp) / str(n)).read_bytes())
        except BaseException:
            for path in written:
                path.unlink(missing_ok=True)
            raise
        return {k.suffix.lstrip("."): str(k) for k in files}
