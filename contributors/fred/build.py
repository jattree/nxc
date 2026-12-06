"""Rebuild the multilingual pairs from the Fred engine outputs and the two original tapes."""

import argparse
import shutil
import subprocess
import json
import struct
import sys
from collections import defaultdict
from copy import deepcopy
from hashlib import sha256
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import nxc
import nxcr_catalogue as catalogue
from screen import make_screen
from text_maps import add_text


def load(path):
    return nxc.nex_banks(path.read_bytes())


def original_span(address):
    return (5, 2, 0)[address // 16384 - 1], address % 16384


TAPE_HASHES = {
    "Spanish": "37613b12b06415135be654be774b10998d370002d723d7979ae23a90cea79ee2",
    "English": "665e0f6d33d5a52c14306770cb3f48efd9722bf93db1c39331efd80835014ce4",
}


def tape_code(path, language):
    tape = path.read_bytes()
    if sha256(tape).hexdigest() != TAPE_HASHES[language]:
        raise ValueError(f"Unexpected {language} tape: {path}")
    for offset, length in nxc.tape_blocks(tape, nxc.KIND_TAP):
        if length == 30768 and tape[offset] == 255:
            return tape[offset + 1 : offset + length - 1]
    raise ValueError(f"Missing Fred CODE block in {path}")


def variants(args):
    snap = args.start
    old = next(args.source.glob("*.nxc")).read_bytes()
    stock = next(
        p for p in args.source.glob("*.nex") if not p.stem.endswith("_sprites")
    )
    enhanced = next(args.source.glob("*_sprites.nex"))
    es = tape_code(args.spanish, "Spanish")
    en = tape_code(args.english, "English")
    if len(es) != len(en) or len(es) != 30766:
        raise ValueError("Unexpected Fred tape blocks")
    builds = {}
    for g, path in [("Clash fix", enhanced), ("Original graphics", stock)]:
        banks = load(path)
        builds[g, "Spanish"] = banks
        translated = {b: bytearray(v) for b, v in banks.items()}
        count = 0
        for i in range(0x5D39 - 0x4000, len(es)):
            if en[i] == es[i]:
                continue
            b, o = original_span(0x4000 + i)
            if translated[b][o] != es[i]:
                raise ValueError(f"Fred overlay conflicts at {0x4000 + i:04x}")
            translated[b][o] = en[i]
            count += 1
        if count != 694:
            raise ValueError(f"{count} changed Fred bytes")
        builds[g, "English"] = translated
    fields = {"file": args.english.name, "title": "Fred"}
    return (
        "Fred",
        args.spanish,
        old,
        builds,
        enhanced.read_bytes()[:512],
        {"start": str(snap), "more_dumps": [(str(args.english), fields)]},
    )


def write_nex(header, banks, path):
    h = bytearray(header)
    h[9] = len(banks)
    h[14:16] = struct.pack("<H", 0xFC00)
    for b in range(112):
        h[18 + b] = int(b in banks)
    path.write_bytes(h + b"".join(banks[b] for b in nxc.ORDER if b in banks))


def assemble(folder, name):
    source = Path(__file__).with_name(name + ".asm")
    subprocess.run(
        [
            "sjasmplus",
            "--nologo",
            "--inc=" + str(folder),
            "--raw=" + name + ".bin",
            str(source),
        ],
        cwd=folder,
        check=True,
    )
    return (folder / (name + ".bin")).read_bytes()


def prepare(args, folder, old, builds, header):
    graphics = ["Clash fix", "Original graphics"]
    languages = ["English", "Spanish"]
    base = builds["Clash fix", "English"]
    if (
        44 in base
        or 45 in base
        or header[139] != 10
        or header[14:16] != bytes.fromhex("00de")
    ):
        raise ValueError("Unexpected engine entry or occupied runtime banks")
    if [pokes for _, _, pokes in nxc.trainers(old)] != [[(5, 0x39C3, 0)]]:
        raise ValueError("Fred menu requires the verified infinite-energy trainer")
    font = (args.pause / "art/menu-font.bin").read_bytes()
    (folder / "art").mkdir(exist_ok=True)
    (folder / "art/menu-font.bin").write_bytes(font)
    runtime = (args.pause / "runtime.inc").read_text()
    flag = "controller_page equ $bef0"
    if runtime.count(flag) != 1:
        raise ValueError("Unknown pause runtime controller layout")
    (folder / "runtime.inc").write_text(
        runtime.replace(flag, "controller_page equ $7ef0")
    )
    (folder / "home.rle").write_bytes(
        make_screen(
            font,
            "FRED",
            [
                (7, "GAME PAUSED", 0o15),
                (13, "ENTER   RESUME", 0o17),
                (15, "2       OPTIONS", 0o17),
            ],
        )
    )
    (folder / "options.rle").write_bytes(
        make_screen(
            font,
            "OPTIONS",
            [
                (8, "3 INFINITE ENERGY", 0o17),
                (17, "1  BACK", 0o17),
                (19, "ENTER  RESUME", 0o17),
            ],
        )
    )
    shutil.copyfile(
        Path(nxc.ZX0_DIR).parent / "z80/dzx0_standard.asm", folder / "dzx0_standard.asm"
    )
    menu = assemble(folder, "menu")
    startup = assemble(folder, "startup")
    if len(menu) > 0x18F8 or len(startup) > 0x100:
        raise ValueError("Adapter overlaps its hook or selectors")
    ui = bytearray(16384)
    ui[: len(menu)] = menu
    ui[0x18F8:0x18FF] = bytes.fromhex("ed 91 53 0b c3 00 60")
    # The four independent Fred views share an empty startup correction list.
    blob = struct.pack("<4H", *([0x4008] * 4)) + nxc.zx0(bytes([255]))
    paths = {}
    for (g, l), banks in builds.items():
        output = {b: bytearray(banks.get(b, v)) for b, v in base.items()}
        if (
            output[5][0x38F8:0x38FC] != bytes.fromhex("3aab8ca7")
            or output[5][0x39C3] != 0x3D
        ):
            raise ValueError("Unexpected original pause or energy instruction")
        output[5][0x38F8:0x38FC] = bytes.fromhex("ed915358")
        bank = output[10]
        if any(bank[0x3C00 : 0x3C00 + len(startup)]) or any(bank[0x3D00:0x3D02]):
            raise ValueError("Startup intersects native data")
        bank[0x3C00 : 0x3C00 + len(startup)] = startup
        bank[0x3D00:0x3D02] = bytes((graphics.index(g), languages.index(l)))
        output[44] = ui
        output[45] = bytes(blob).ljust(16384, b"\0")
        p = folder / (g + "-" + l + ".nex")
        write_nex(header, output, p)
        paths[g, l] = p
    return paths, graphics, languages


def main():
    parser = argparse.ArgumentParser(__doc__)
    for arg in ("source", "start", "out", "work", "pause", "spanish", "english"):
        parser.add_argument("--" + arg, type=Path, required=True)
    a = parser.parse_args()
    folder = a.work.resolve() / "fred"
    folder.mkdir(parents=True, exist_ok=True)
    a.out.mkdir(parents=True, exist_ok=True)
    game, original, old, builds, header, extra = variants(a)
    paths, graphics, languages = prepare(a, folder, old, builds, header)
    info = {
        k: v.decode()
        for k in ("publisher", "patch_by", "colours_by", "text_by")
        if (v := nxc.inf1_value(old, k))
    }
    info.update(
        version="1.1",
        game_language_name="English",
        game_language="en",
        language_codes="Spanish=es",
        stock_graphics="Original graphics",
    )
    info["colours_label"] = "Stock graphics"
    info["text_by"] = "Indescomp and Quicksilva releases"
    trn = [v for t, v in nxc.blocks(old)[1] if t == b"TRN1"]
    patch, _ = nxc.make(
        str(original),
        str(paths["Clash fix", "English"]),
        {"file": original.name, "title": game},
        info,
        colours={g: str(paths[g, "English"]) for g in graphics[1:]},
        languages={l: str(paths["Clash fix", l]) for l in languages[1:]},
        trainer_blocks=trn,
        rom=dict(nxc.blocks(old)[1])[b"ROM1"][0],
        **extra,
    )
    for (g, l), path in paths.items():
        for inp in [original, a.english]:
            actual = nxc.apply(
                patch,
                game=inp.read_bytes(),
                colours=None if g == graphics[0] else g,
                language=None if l == "English" else l,
            )
            if actual != path.read_bytes():
                raise ValueError(f"Combination failed: {inp} {g} {l}")
    dest = a.out / (game + ".nxc")
    dest.write_bytes(patch)
    originals = [original, a.english]
    index = defaultdict(list)
    for p in originals:
        index[p.name.casefold(), p.stat().st_size].append(p)
    recipe = catalogue.create(dest, index)
    prior = json.loads(next(a.source.glob("*.nxcr")).read_bytes())
    recipe["recipe_id"] = prior["recipe_id"]
    recipe["revision"] = 3  # Published bilingual recipe revision
    recipe["assets"] = prior["assets"]
    recipe["features"].update(prior["features"])
    recipe["views"]["base"]["coverage"].update(prior["views"]["base"]["coverage"])
    recipe["targets"]["target-1"]["release"] = "Quicksilva, 1984"
    # Loading pictures differ in content AND tape offset. Keep each
    # release's own locator without inventing a new Workbench codec.
    second = deepcopy(recipe["views"]["base"])
    recipe["views"]["base"]["targets"] = ["target-0"]
    second["targets"] = ["target-1"]
    recipe["views"]["base-quicksilva"] = second
    for aid, asset in list(recipe["assets"].items()):
        copy = deepcopy(asset)
        copy["view"] = "base-quicksilva"
        if aid == "loading-screen":
            block = tape_code(a.english, "English")
            offset = a.english.read_bytes().index(block)
            copy["params"].update(
                offset=offset, sha256={"target-1": sha256(block[:6912]).hexdigest()}
            )
        recipe["assets"][aid + "-quicksilva"] = copy
    for feature in recipe["features"].values():
        if "base" in feature["views"]:
            feature["views"].append("base-quicksilva")
            if "assets" in feature:
                feature["assets"] += [x + "-quicksilva" for x in feature["assets"]]
    for feat in recipe["features"].values():
        if feat["label"] == "Original graphics":
            feat["description"] = (
                "Select Colour clash fix OFF, or choose Original graphics on the colour line of a legacy reader."
            )
    recipe["features"]["pause-menu"] = {
        "label": "In-game menu",
        "binding": "base",
        "views": list(recipe["views"]),
        "effect": "input",
        "description": "Press G and H together during play. Enter resumes. Options controls the game trainers.",
        "verification": "Open the menu in play, toggle each trainer, restore its original state and resume.",
    }
    raw_views = {}
    for vid, view in recipe["views"].items():
        names = {entry["kind"]: entry["name"] for entry in view["sets"]}
        raw_views[vid] = load(
            paths[names.get("colours", "Clash fix"), names.get("language", "English")]
        )
    add_text(recipe, raw_views)
    covered = {asset["kind"] for asset in recipe["assets"].values()}
    recipe["catalogue"]["unassessed_categories"] = [
        c for c in recipe["catalogue"]["unassessed_categories"] if c not in covered
    ]
    dest.with_suffix(".nxcr").write_text(json.dumps(recipe, indent=2) + "\n")
    print(dest, flush=True)


if __name__ == "__main__":
    main()
