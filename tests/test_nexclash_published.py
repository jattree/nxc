"""Every published patch through the loader on the Next: the .NEXCLASH dot command on the Z80 harness, not tools/nxc.py.

With no game at all: the loader reads the whole patch before it looks for the game, so each patch must get as far as asking
for it. A patch of a level or a kind the loader does not take is refused before that.

With games: NXC_GAMES names a folder searched for .z80, .tap and .tzx files whatever their names, or a file of paths, one
a line. None is in this repository. For every patch with a game to hand:
  - each release it accepts makes the .nex tools/nxc.py makes; one with a byte changed is refused, or, where that is a part
    of a tape the patch does not use, makes the same .nex;
  - so do each option and each cheat alone, each toggle with each set, and everything at once;
  - with the clash fix off, each release alone and one with every trainer gives the file nxc.py --original gives, and a
    tape whose start needs banks beyond the machine's keeps them;
  - SPACE saves the .nex with its menu that nxc.py makes, with nothing chosen and with as much on as the menu allows; and
    that file, each line chosen in turn and then as much as it allows, starts the game in the state the .nex with those
    choices fixed starts it in.
About half an hour of one processor: tests/run.py -j 12 does it in about four minutes.
"""
from __future__ import annotations

import collections
import functools
import hashlib
import json
import os
import struct
import unittest
from pathlib import Path

import nex_harness as N
import test_nexclash_dot as T
from test_menu_nex import REGS

nxc, NEX = T.nxc, T.NEX
PATCHES = sorted((T.ROOT / "patches").glob("*/*.nxc"))
PACK_PATH = "C:/patch.nxb"                      # the harness's folder is the top of the card
# Tapes with banks beyond the machine's whose start holds the whole first part, so that with the clash fix off they are a
# .z80 without those banks (spec/NXC-FORMAT.md, "A bank above 7"). Another one here must be seen to play like that first.
START_IS_ENOUGH = (b"Inferno", b"The New Zealand Story", b"Rick Dangerous 2")


@functools.cache
def games_to_hand() -> dict[str, Path]:
    """{SHA-256: a file} for the files the recipes name, found through NXC_GAMES."""
    spec = os.environ.get("NXC_GAMES")
    if not spec:
        return {}
    wanted = collections.defaultdict(set)
    for path in PATCHES:
        for target in json.loads(path.with_suffix(".nxcr").read_bytes())["targets"].values():
            for f in target["files"]:
                wanted[f["size"]].add(f["sha256"])
    top = Path(spec)
    files = top.rglob("*") if top.is_dir() else (Path(line.strip()) for line in top.read_text().splitlines() if line.strip())
    out = {}
    for f in files:
        try:
            if f.suffix.lower() in (".z80", ".tap", ".tzx") and f.stat().st_size in wanted:
                digest = hashlib.sha256(f.read_bytes()).hexdigest()
                if digest in wanted[f.stat().st_size]:
                    out.setdefault(digest, f)
        except OSError:
            continue
    return out


def releases(path: Path):
    """[(the loader's files, the game as nxc.py takes it)] of each release a patch accepts that is to hand."""
    out = []
    for target in json.loads(path.with_suffix(".nxcr").read_bytes())["targets"].values():
        found = [games_to_hand().get(f["sha256"]) for f in target["files"]]
        if all(found):
            files = {f["name"]: p.read_bytes() for f, p in zip(target["files"], found)}
            out.append((files, nxc.game_arg(str(found[0]), [str(p) for p in found[1:]])))
    return out


def screen_lines(f: bytes):
    """The lines the loader shows for a patch. "Original graphics" of a patch with stock_graphics is what the main line
    off gives there; nxc.py keeps it among the colours, in the menu it saves too."""
    lines = nxc.menu_lines(f, nxc.NEXT_2MB)
    if nxc.stock_graphics(f):
        lines = [(k, n, key, p[:-1] if k == 2 and key == "colours" else p) for k, n, key, p in lines]
        lines = [line for line in lines if line[0] != 2 or line[3]]
    return lines


def choice(lines, on: dict[int, int]):
    """(the keys that set each line in on to its state, the same as arguments of nxc.apply)."""
    keys, kw = [], dict(chosen=[], toggles=[])
    for i, state in sorted(on.items()):
        kind, _, key, payload = lines[i]
        keys += [str((i + 1) % 10)] * (state if kind == 2 else 1)
        if kind == 0:
            kw["chosen"].append(int(key.split("_")[1]))
        elif kind == 2:
            kw["colours" if key == "colours" else "language"] = payload[state - 1]["name"].decode()
        else:
            kw["toggles"].append(payload["name"].decode())
    return keys, kw


def allowed(f: bytes, kw) -> bool:
    try:
        nxc.menu_presets(f, ram_top=nxc.NEXT_2MB, **kw)
    except nxc.Wrong:
        return False                            # more at once than the menu takes, or against the patch's rules
    return True


def most_on(f: bytes, lines) -> dict[int, int]:
    """As much on at once as the menu takes, from the top."""
    on = {}
    for i, line in enumerate(lines):
        if line[0] != 1 and allowed(f, choice(lines, {**on, i: 1})[1]):
            on[i] = 1
    return on


@T.needs_tools
class Case(T.Base):
    def loader(self, f: bytes, files: dict[str, bytes], keys, pack: bytes | None = None):
        """-> (failed, its message, the .nex it wrote or b"")."""
        card = {"patch.nxc": f, **files, **({"patch.nxb": pack} if pack else {})}
        m = self.machine(card, keys=tuple(keys), free_pages=200)
        failed, message = m.run('"patch.nxc"', limit_seconds=300)
        return failed, message, bytes(m.written.get(NEX, b""))


class EveryPatch(Case):
    def test_the_loader_reads_it_and_asks_for_the_game(self) -> None:
        self.assertTrue(PATCHES)
        for path in PATCHES:
            with self.subTest(patch=path.name):
                self.assertEqual(self.loader(path.read_bytes(), {}, ("enter",)), (True, "Game not beside the patch", b""))

    def test_a_patch_it_does_not_take(self) -> None:
        """The control: a patch whose OPT1 says one level more."""
        f = bytearray(PATCHES[0].read_bytes())
        at = nxc.HEADER
        while f[at:at + 4] != b"OPT1":
            at += 8 + struct.unpack_from("<I", f, at + 4)[0]
        f[at + 8] = nxc.DOT_LEVEL + 1
        failed, message, nex = self.loader(bytes(f), {}, ("enter",))
        self.assertTrue(failed)
        self.assertIn("Needs a .nxcload after", message)
        self.assertEqual(nex, b"")


class WithGames(Case):
    """Each check runs in PARTS tests, a share of the patches each, so that tests/run.py spreads them."""
    PARTS = 8

    def share(self, check, part: int) -> None:
        """check(the patch, its pack or None, apply's argument for the pack, its releases to hand) for each patch of a
        share, every one tried whatever the others do."""
        self.assertTrue(games_to_hand(), "NXC_GAMES holds no game of a published patch")
        for path in PATCHES[part::self.PARTS]:
            have = releases(path)
            if have:
                f = path.read_bytes()
                pack = path.with_suffix(".nxb").read_bytes() if nxc.pack_of(f) is not None else None
                with self.subTest(patch=path.name):
                    check(self, f, pack, dict(pack_path=PACK_PATH) if pack else {}, have)

    def each_release(self, f, pack, path, have) -> None:
        for files, game in have:
            failed, message, nex = self.loader(f, files, ("enter",), pack)
            self.assertFalse(failed, (list(files), message))
            self.assertTrue(nex == nxc.apply_enter(f, game), list(files))
            name = next(iter(files))
            damaged = bytearray(files[name])
            damaged[len(damaged) // 2] ^= 0x55
            failed, _, got = self.loader(f, {**files, name: bytes(damaged)}, ("enter",), pack)
            same = got == nex and nxc.kind_of_name(name) in nxc.TAPE_KINDS
            self.assertTrue(got == b"" if failed else same, f"{name}, damaged, was taken")

    def each_line(self, f, pack, path, have) -> None:
        files, game = have[0]
        lines = screen_lines(f)
        states = {i: (len(p) if k == 2 else 1) for i, (k, _, _, p) in enumerate(lines) if k != 1}
        sets = [(i, s) for i, n in states.items() if lines[i][0] == 2 for s in range(1, n + 1)]
        tries = [{i: s} for i, n in states.items() for s in range(1, n + 1)]
        tries += [{i: 1, j: s} for i in states if lines[i][0] == 3 for j, s in sets] + [states]
        for on in tries:
            keys, kw = choice(lines, on)
            if allowed(f, kw):
                failed, message, nex = self.loader(f, files, keys + ["enter"], pack)
                self.assertFalse(failed, (keys, message))
                self.assertTrue(nex == nxc.apply_enter(f, game, **kw, **path), (keys, kw))

    def the_clash_fix_off(self, f, pack, path, have) -> None:
        lines = screen_lines(f)
        off = [str((i + 1) % 10) for i, line in enumerate(lines) if line[0] == 1]
        if not off:                                             # a language patch without the line
            return
        trainers = {i: 1 for i, line in enumerate(lines) if line[0] == 0}
        keys, kw = choice(lines, trainers)
        for files, game, more, chosen in [(*h, [], []) for h in have] + ([(*have[0], keys, kw["chosen"])] if trainers else []):
            m = self.machine({"patch.nxc": f, **files, **({"patch.nxb": pack} if pack else {})},
                             keys=(*off, *more, "enter"), free_pages=200)
            failed, message = m.run('"patch.nxc"', limit_seconds=300)
            try:
                want = nxc.original_with_pokes(f, game, chosen)
            except nxc.Wrong as why:                            # a cheat in a bank only the clash fix has
                self.assertEqual((chosen != [], str(why)), (True, nxc.FIX_ONLY))
                self.assertEqual((failed, message, m.written), (True, "Patch damaged: get it again", {}))
                continue
            self.assertFalse(failed, (list(files), message))
            self.assertEqual([bytes(v) == want for v in m.written.values()], [True], (list(files), sorted(m.written)))
            opened = nxc.check_key(f, game)
            if nxc.is_tape(opened.target) and max(nxc.game_snapshot(opened, game).banks) > 7:
                enough = nxc.targets(f)[0]["title"] in START_IS_ENOUGH
                self.assertEqual(sorted(m.written), [T.Z80 if enough else NEX], list(files))

    def the_menu_it_saves(self, f, pack, path, have) -> None:
        files, game = have[0]
        if nxc.big_offered(f) or nxc.stock_graphics(f):         # no menu saved; one line fewer (screen_lines)
            return
        lines = screen_lines(f)
        for on in ({}, most_on(f, lines)):
            keys, kw = choice(lines, on)
            failed, message, nex = self.loader(f, files, keys + ["space"], pack)
            try:
                want = nxc.apply_menu(f, game, ram_top=nxc.NEXT_2MB, **kw, **path)
            except nxc.Wrong:
                self.assertIn("No menu .nex", message)
                self.assertEqual(nex, b"")
                continue
            self.assertFalse(failed, (keys, message))
            self.assertTrue(nex == want, keys)

    def the_saved_menu_starts_the_same_game(self, f, pack, path, have) -> None:
        files, game = have[0]
        try:
            menus = [(nxc.apply_menu(f, game, ram_top=nxc.NEXT_2MB), nxc.menu_lines(f, nxc.NEXT_2MB))]
        except nxc.Wrong:                                       # the_menu_it_saves checks that the loader says so too
            return
        if nxc.stock_graphics(f):
            menus.append((self.loader(f, files, ("space",))[2], screen_lines(f)))
        for menu, lines in menus:
            for on in [{}] + [{i: s} for i, (k, _, _, p) in enumerate(lines) if k != 1
                              for s in range(1, (len(p) if k == 2 else 1) + 1)] + [most_on(f, lines)]:
                keys, kw = choice(lines, on)
                if not allowed(f, kw):
                    continue
                bare = nxc.apply(f, game=game, ram_top=nxc.NEXT_2MB, **kw)
                a, _ = N.start_state(bare, REGS)
                b, _ = N.start_state(menu, REGS, keys=tuple(keys) + ("enter",), bare_header=bare[:512])
                sp, entry = struct.unpack_from("<H", bare, 12)[0], bare[139]
                for state in (a, b):                    # .nexload leaves the start address below the stack, and the two differ
                    for at in (((sp - n) & 0xFFFF) - 0xC000 for n in (1, 2)):
                        if at >= 0 and entry in state["banks"]:
                            state["banks"][entry] = state["banks"][entry][:at] + b"\0" + state["banks"][entry][at + 1:]
                self.assertTrue(a == b, (keys, kw))


for _check in (WithGames.each_release, WithGames.each_line, WithGames.the_clash_fix_off, WithGames.the_menu_it_saves,
               WithGames.the_saved_menu_starts_the_same_game):
    for _part in range(WithGames.PARTS):
        setattr(WithGames, f"test_{_check.__name__}_{_part + 1}_of_{WithGames.PARTS}",
                unittest.skipUnless(os.environ.get("NXC_GAMES"), "no games to hand: set NXC_GAMES")(
                    functools.partialmethod(WithGames.share, _check, _part)))


if __name__ == "__main__":
    unittest.main()
