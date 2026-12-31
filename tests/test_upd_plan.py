"""PLAN and PLAN2, parts 7 and 8 of c:/dot/NXC (firmware/upd_plan.asm, upd_plan2.asm): the update's plan on the Z80
harness, as `.nxc update` makes it, against tools/nxc_update_ref.py's update() on a twin card. The chip (NET, part 2)
and the signature (VER1, part 4) are stood in for by Python (the harness's traps) against a site laid out by
pages_site.py; CHECK, HASH, PLAN, PLAN2 and APPLY run as they are. The whole card byte for byte after U; with APPLY
made to return at once, c:/nxcupd's PLAN.TXT, RECORD.STG and NEWS.STG against the reference's write_plan and the
games counted against plan.games; a power cut at every change U makes to the card, the launcher opened again (its
recovery) and U again, the card as the reference leaves it; the owner's card; clips in nxc/_games/SHOW/<letter>/, their
folders left empty removed as UPDATE removes them. Needs sjasmplus and the `z80` package.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import update_fixtures as F  # noqa: E402
import nxc_harness as nh  # noqa: E402
from install_harness import Card  # noqa: E402
import test_nxc_update_ref as R  # noqa: E402
from test_nxc_update_ref import GAMES, fake_patches  # noqa: E402

ref = F.ref
HAVE = shutil.which("sjasmplus") is not None and nh.z80 is not None
NET_AT, VER_AT = 40960, 40960 + 2 * 8192            # parts 2 and 4 in the file
APPLY_AT = 40960 + 7 * 8192                          # part 9
E_OK, E_STATUS, E_WRONG_COPY, E_NO_RAM, E_SAME_NAME, E_UPDATED = 0, 3, 11, 18, 24, 25
F_OPEN, F_CLOSE, F_WRITE, F_MKDIR, F_RMDIR, F_UNLINK, F_RENAME = 0x9A, 0x9B, 0x9E, 0xAA, 0xAB, 0xAD, 0xB0
F_OPENDIR, F_READ = 0xA3, 0x9D
MODE_CREATE = 0x0E
CANARY = 0xA5


def build(apply: bool = True) -> tuple[bytes, dict[str, int]]:
    """NXC as built, NET and VER1 stand-ins whose entries jump to places the test traps; the task's stack marked, to
    see how deep it goes. apply False: APPLY's apply_run returns E_OK at once."""
    binary, symbols = nh.assemble()
    b = bytearray(binary)
    net = bytearray(8192)
    for k in range(4):
        net[3 * k:3 * k + 3] = bytes((0xC3,)) + (0x7F00 + 3 * k).to_bytes(2, "little")
    net[-4:] = b"NXN2"
    b[NET_AT:NET_AT + 8192] = net
    for k in range(2):
        b[VER_AT + 3 * k:VER_AT + 3 * k + 3] = bytes((0xC3,)) + (0x5F00 + 3 * k).to_bytes(2, "little")
    if not apply:
        b[APPLY_AT + 3:APPLY_AT + 6] = bytes((0xAF, 0xC9, 0x00))            # xor a; ret
    at = nh.FIRST_PART + symbols["TASK_STACK"] - 0x8000
    b[at:at + 320] = bytes([CANARY]) * 320
    return bytes(b), symbols


class FolderSite:
    """A site folder as pages_site.py lays it out, read as the reference reads the site (whole answers)."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.got: list[str] = []

    def get(self, path, limit=1 << 20):
        self.got.append(path)
        return (self.root / path.lstrip("/")).read_bytes()

    def stream(self, path, sink, first=None, last=None, on_head=None):
        data = self.get(path)
        if on_head is not None:
            on_head(206 if first else 200, first or 0, len(data))
        sink(data[first or 0:])
        return 200, first or 0, len(data)


class Stand:
    """NET and VER1 for the Z80, from the same site folder: net_fetch writes the file the site holds, whole."""

    def __init__(self, site: Path, symbols: dict[str, int]) -> None:
        self.site = site
        self.s = symbols
        self.fetched: list[str] = []

    def install(self, launcher: nh.Launcher) -> None:
        for k, fn in enumerate((self.net_open, self.net_close, self.net_get_mem, self.net_fetch)):
            launcher.trap(0x7F00 + 3 * k, fn)
        launcher.trap(0x5F00, self.v_start)
        launcher.trap(0x5F03, self.v_step)
        launcher.trap(self.s["wait_release"], self.key_at_end)

    def key_at_end(self, l):
        """In place of wait_release: a key pressed in a moment (U's page waits for one at its end)."""
        l.steps = [("key", "space")]
        l.next_step_at = l.ticks + nh.FRAME

    def data(self, l, name):
        path = l.string(self.s[name])
        host = self.site / path.lstrip("/")
        return path, (host.read_bytes() if host.is_file() else None)

    def net_open(self, l):
        l.m.a = 0

    def net_close(self, l):
        pass

    def net_get_mem(self, l):
        m = l.m
        path, data = self.data(l, "upd_url")
        if data is None:
            m.a = E_STATUS
            m.set_memory_block(self.s["upd_status"], (404).to_bytes(2, "little"))
            return
        m.set_memory_block(m.de, data[:m.bc])
        m.bc = min(len(data), m.bc)
        m.a = 0

    def net_fetch(self, l):
        m = l.m
        path, data = self.data(l, "upd_url")
        into = l.string(self.s["upd_file"])
        size = int.from_bytes(bytes(m.memory[self.s["upd_size"]:self.s["upd_size"] + 4]), "little")
        want = bytes(m.memory[self.s["upd_hash"]:self.s["upd_hash"] + 32])
        self.fetched.append(path)
        if data is None:
            m.a = E_STATUS
            return
        if len(data) != size or hashlib.blake2s(data).digest() != want:
            m.a = E_WRONG_COPY
            return
        folder, leaf = l.card.parent_and_name(into)
        (folder / leaf).write_bytes(data)
        m.a = 0

    def v_start(self, l):
        self.u1 = bytes(l.m.memory[l.m.de:l.m.de + 289])
        l.m.a = 0

    def v_step(self, l):
        f = F.nxc_sign.parse_announcement(self.u1)
        l.m.a = 1 if f and F.nxc_sign.verify(F.TEST_PUB, f["body"], f["sig"]) else 2


def tree(root: Path, skip=()) -> dict[str, bytes | None]:
    """Every file and folder under root by its path as written (case and all), each file's bytes."""
    out = {}
    for p in sorted(root.rglob("*")):
        rel = str(p.relative_to(root)).replace(os.sep, "/")
        if rel in skip:
            continue
        out[rel] = p.read_bytes() if p.is_file() else None
    return out


def diff(a: dict, b: dict) -> list[str]:
    return sorted(k for k in set(a) | set(b) if a.get(k, 0) != b.get(k, 0))


def changes(launcher: nh.Launcher, function: int) -> bool:
    """Does this esxDOS call change the card: F_OPEN to write, F_WRITE and F_CLOSE of a file open to write, F_UNLINK,
    F_RENAME, F_MKDIR, F_RMDIR."""
    m = launcher.m
    if function in (F_UNLINK, F_RENAME, F_MKDIR, F_RMDIR):
        return True
    if function == F_OPEN:
        return m.b == MODE_CREATE
    if function in (F_WRITE, F_CLOSE):
        e = launcher.handles.get(m.a)
        return e is not None and e[0] == "file" and e[4] == MODE_CREATE
    return False


class Committed(Exception):
    pass


class Twins:
    """U on the Z80 and the reference's update() on twin cards."""

    def fresh(self, card: Path) -> Path:
        type(self).n += 1
        out = self.tmp.path / ("run%d" % type(self).n)
        shutil.copytree(card, out)
        return out

    # ---- the two clients

    def ref_update(self, card: Path, site: Path) -> tuple[Path, str]:
        out = self.fresh(card)
        line = ref.update(ref.HostCard(str(out)), FolderSite(site), F.TEST_PUB, say=F.quiet)
        return out, line

    def ref_plan(self, card: Path, site: Path):
        """The reference's card at its commit (PLAN.TXT, RECORD.STG, NEWS.STG written), and its plan."""
        out = self.fresh(card)
        plans = []
        orig_write, orig_apply = ref.write_plan, ref.apply

        def keep(c, plan):
            plans.append(plan)
            return orig_write(c, plan)

        def stop(c, say=print):
            raise Committed()
        ref.write_plan, ref.apply = keep, stop
        try:
            ref.update(ref.HostCard(str(out)), FolderSite(site), F.TEST_PUB, say=F.quiet)
        except Committed:
            pass
        finally:
            ref.write_plan, ref.apply = orig_write, orig_apply
        return out, plans[0]

    def launcher(self, root: Path, site: Path, binary: bytes | None = None, drives=None) -> tuple[nh.Launcher, Stand]:
        m = nh.Launcher(binary or self.binary, self.symbols, Card(root, drives=drives), steps=[])
        stand = Stand(site, self.symbols)
        stand.install(m)
        return m, stand

    def z80_update(self, card: Path, site: Path, binary: bytes | None = None, copy: bool = True):
        root = self.fresh(card) if copy else card
        m, stand = self.launcher(root, site, binary)
        m.start("update", limit_seconds=600)
        self.assertEqual(m.clean(), [])
        return root, m, stand

    def depth(self, m: nh.Launcher) -> int:
        low, top = self.symbols["TASK_STACK"], self.symbols["TASK_STACK_TOP"]
        mem = m.mems[-1]
        return top - next(a for a in range(low, top) if mem[a] != CANARY)

    def result(self, m: nh.Launcher) -> int:
        return m.var("upd_result", 1)

    def same_update(self, card: Path, site: Path, line_has: str | None = None):
        """U on the Z80 and the reference's update() on twin cards: the same card after, byte for byte. Then the plan
        alone (APPLY made to return): the same plan, record and news, and the games counted."""
        want, line = self.ref_update(card, site)
        got, m, stand = self.z80_update(card, site)
        if line_has:
            self.assertIn(line_has, line)
        self.assertEqual(self.result(m), E_UPDATED if line.startswith("Updated") else self.result(m))
        self.assertEqual(diff(tree(got), tree(want)), [])
        self.assertLessEqual(self.depth(m), 160)
        staged, plan = self.ref_plan(card, site)
        got2, m2, _ = self.z80_update(card, site, self.binary_noapply)
        for name in ("PLAN.TXT", "RECORD.STG", "NEWS.STG"):
            a, b = staged / "nxcupd" / name, got2 / "nxcupd" / name
            self.assertEqual(b.read_bytes() if b.exists() else None, a.read_bytes() if a.exists() else None, name)
        counts = [m2.var("upd_counts", 6) >> (16 * i) & 0xFFFF for i in range(3)]
        self.assertEqual(counts, [plan.games[k] for k in ("new", "updated", "removed")])
        written = m2.var("upd_written", 4)
        self.assertEqual(written, plan.written)
        objs = (got2 / "nxcupd" / "OBJS.STG").read_bytes().decode().split("\r\n")[:-1]
        order = sorted(plan.objects, key=lambda k: [s[1] for s in plan.steps].index(k + ".OBJ"))
        self.assertEqual(objs, ["%s %d %s" % (plan.objects[k][0].hex(), plan.objects[k][1], plan.objects[k][2])
                                for k in order])
        return want, got, plan, m


@unittest.skipUnless(HAVE, "needs sjasmplus and the z80 package")
class Plan(Twins, unittest.TestCase):
    """tests/test_nxc_update_ref.py's small card: five games, R0 on the card, the player's games beside Alpha's and
    Beta's patches. R1: Alpha changed, Beta and Gamma gone (Beta's folder keeps the player's game, Gamma's is left
    empty), Epsilon new, a new loader and launcher, three clip files. R2 (from R1): Delta changed, a clip changed, one
    gone, one new."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = F.TempDir()
        w = cls.tmp.path
        cls.binary, cls.symbols = build()
        cls.binary_noapply, _ = build(apply=False)
        patches = fake_patches(w / "p0", {g: g.encode() + b" v1" for g in GAMES})
        cls.r0 = Path(F.make_release.build(str(w / "r0"), patches=str(patches), make_zip=False, say=F.quiet,
                                           date="2026-12-01", with_history=False))
        cls.r1 = w / "r1" / "nxc-install"
        shutil.copytree(cls.r0, cls.r1)
        loader, launcher = F.carried(cls.r0, "dot/NXCLOAD"), F.carried(cls.r0, "dot/NXC")
        cls.r1_id = F.remake(cls.r1, "2026-12-02", loader=loader[:-6] + b"26.12.9", launcher=launcher + bytes(8192),
                             clips={"SHOW.IDX": b"NXSH idx 1", "SHOW01.PAK": F.clip_bytes(1, 1, 3000),
                                    "SHOW05.PAK": F.clip_bytes(5, 1, 2000)},
                             patches={"Alpha (1984)(A)/Alpha (1984)(A).nxc": b"Alpha v2, longer",
                                      "Epsilon (1990)(F)/Epsilon (1990)(F).nxc": b"Epsilon v1",
                                      "Epsilon (1990)(F)/Epsilon (1990)(F).nfo": b"nfo of Epsilon"},
                             drop=["Beta (1985)(B)", "Gamma (1986)(C)"])
        cls.r2 = w / "r2" / "nxc-install"
        shutil.copytree(cls.r1, cls.r2)
        cls.r2_id = F.remake(cls.r2, "2026-12-03", clips={"SHOW.IDX": b"NXSH idx 2",
                                                          "SHOW01.PAK": F.clip_bytes(1, 2, 3100),
                                                          "SHOW07.PAK": F.clip_bytes(7, 1, 1500)},
                             drop_clips=["SHOW05.PAK"], patches={"Delta (1987)(D)/Delta (1987)(D).nxc": b"Delta v2"})
        cls.card0 = F.fake_card(w / "card0")
        F.install(cls.card0, cls.r0)
        F.add_games(cls.card0, ["Alpha (1984)(A)", "Beta (1985)(B)"])
        cls.site1 = F.site_for(cls.r1, w / "site1", "20261202100000")
        cls.site2 = F.site_for(cls.r2, w / "site2", "20261203100000")
        cls.n = 0

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()


    # ---- the cards

    def test_the_small_card(self):
        """New, updated and removed games, the player's game left in Beta's folder, Gamma's folder removed once
        empty, the loader and hand-off swapped, the launcher last, the clips."""
        want, got, plan, m = self.same_update(self.card0, self.site1, "1 new, 1 updated, 2 removed")
        kinds = {s[0] for s in plan.steps}
        self.assertEqual(kinds, {"S", "D", "C", "R"})
        self.assertTrue((got / "nxc" / "Beta (1985)(B)" / "My own copy 1.z80").exists())
        self.assertFalse((got / "nxc" / "Gamma (1986)(C)").exists())
        self.assertTrue((got / "DOT" / "NXC.OLD").exists())

    def from_the_list(self, fail=None) -> tuple[Path, nh.Launcher]:
        """U pressed in the list with SHOW.IDX open, as it is once a clip has played. The card's games are stand-ins with
        no picture, so it is opened here, as the launcher first reads GAMES.TXT."""
        root = self.fresh(self.card0)
        (root / "nxc" / "_games" / "SHOW.IDX").write_bytes(b"NXSH idx 0")
        m, _ = self.launcher(root, self.site1)
        at = []

        def hook(_, fn, name):
            if not at and fn == F_OPEN and name.upper().endswith("GAMES.TXT"):
                at.append(m.free_handle())
                m.handles[at[0]] = ["file", m.card.find("c:/nxc/_games/SHOW.IDX"), bytearray(b"NXSH idx 0"), 0, 1]
                m.m.memory[self.symbols["show_fh"]], m.m.memory[self.symbols["show_ok"]] = at[0], 1
            return fail(fn) if fail else None
        m.fail = hook
        m.steps = [("wait", 100), ("key", "u"), ("wait", 20), ("key", "space"), ("wait", 60), ("key", "space")]
        m.start("", limit_seconds=600)
        self.assertEqual(m.clean(), [])
        self.assertEqual((m.var("show_ok", 1, at=1), m.var("show_fh", 1, at=1)), (1, at[0]))     # as U is pressed
        return root, m

    def test_the_clips_index_open_in_the_list_is_closed_for_the_update(self):
        """NextZXOS writes over no open file: with it open the update stopped at SHOW.IDX (seen in OverSpec)."""
        root, m = self.from_the_list()
        self.assertEqual((self.result(m), m.var("upd_num")), (E_UPDATED, 0))
        self.assertEqual((root / "nxc" / "_games" / "SHOW.IDX").read_bytes(), b"NXSH idx 1")
        self.assertFalse((root / "nxcupd" / "PLAN.TXT").exists())

    def test_the_clips_go_on_after_an_update_that_changed_nothing(self):
        root, m = self.from_the_list(lambda fn: 6 if fn == 0xb1 else None)
        self.assertEqual(self.result(m), 15)
        self.assertEqual((m.var("show_ok", 1), m.var("upd_updated", 1)), (1, 0))
        self.assertGreater(m.var("show_fh", 1), 0)

    def test_two_card_update_matches_reference(self):
        boot = self.fresh(self.card0)
        library = boot.with_name(boot.name + "-library")
        library.mkdir()
        (boot / "nxc").rename(library / "nxc")
        cache = library / "nxc" / "_cache"
        if cache.exists():
            (boot / "nxc").mkdir()
            cache.rename(boot / "nxc" / "_cache")
        selector = Card(boot).find("nextzxos") / "NXCLIB.DRV"
        selector.write_bytes(b"E12345678")
        (library / "NXCLIB.ID").write_bytes(b"12345678")
        machine, _ = self.launcher(boot, self.site1, drives={"E": library})
        machine.start("update", limit_seconds=600)
        self.assertEqual(machine.clean(), [])
        self.assertEqual(self.result(machine), E_UPDATED)
        want, _ = self.ref_update(self.card0, self.site1)
        self.assertEqual(tree(library / "nxc"), tree(want / "nxc"))
        self.assertEqual((boot / "DOT/NXC").read_bytes(), (want / "DOT/NXC").read_bytes())
        self.assertEqual(tree(boot / "nxcupd"), tree(want / "nxcupd"))

    def test_card_changed_during_download_aborts_before_commit(self):
        boot = self.fresh(self.card0)
        library = boot.with_name(boot.name + "-e")
        library.mkdir()
        (boot / "nxc").rename(library / "nxc")
        marker = library / "NXCLIB.ID"
        marker.write_bytes(b"first-ID")
        (Card(boot).find("nextzxos") / "NXCLIB.DRV").write_bytes(b"Efirst-ID")
        before = tree(library / "nxc")
        reads = []
        def swap(_, fn, name):
            if fn == F_OPEN and name.upper().endswith("NXCLIB.ID"):
                reads.append(name)
                if len(reads) == 2:
                    marker.write_bytes(b"other-ID")
        m, _ = self.launcher(boot, self.site1, drives={"E": library})
        m.fail = swap
        m.start("update", limit_seconds=600)
        self.assertEqual(len(reads), 2)
        self.assertEqual(self.result(m), 15)
        self.assertEqual(m.clean(), [])
        self.assertEqual(tree(library / "nxc"), before)
        self.assertFalse((boot / "nxcupd/PLAN.TXT").exists())

    def test_menu_stops_before_commit_if_free_space_cannot_be_read(self):
        root = self.fresh(self.card0)
        before = tree(root / "nxc")
        m, _ = self.launcher(root, self.site1)
        m.fail = lambda _, fn, name: 6 if fn == 0xb1 else None
        m.start("update", limit_seconds=600)
        self.assertEqual(self.result(m), 15)
        self.assertEqual(m.clean(), [])
        self.assertEqual(tree(root / "nxc"), before)
        self.assertFalse((root / "nxcupd/PLAN.TXT").exists())

    def stops_at(self, fail):
        """U with the card failing at one call: the card's error, no plan committed, c:/nxc as it was."""
        root = self.fresh(self.card0)
        before = tree(root / "nxc")
        m, _ = self.launcher(root, self.site1)
        m.fail = fail
        m.start("update", limit_seconds=600)
        self.assertEqual(self.result(m), 15)
        self.assertEqual(tree(root / "nxc"), before)
        self.assertFalse((root / "nxcupd/PLAN.TXT").exists())

    def test_a_list_that_cannot_be_read_to_its_end(self):
        """A read of OBJS.STG that fails is not the end of the file: objects would be missing from what is committed."""
        state = {"open": False, "failed": 0}

        def fail(_, fn, name):
            if fn == F_OPEN:
                state["open"] = name.upper().endswith("OBJS.STG")
            elif fn == F_READ and state["open"] and not state["failed"]:
                state["failed"] = 1
                return 6
        self.stops_at(fail)
        self.assertEqual(state["failed"], 1)

    def test_a_game_folder_that_cannot_be_opened(self):
        """A folder c:/nxc lists, with files of ours, that does not open: not taken for an empty one."""
        seen = []

        def fail(_, fn, name):
            if fn == F_OPENDIR and "alpha (1984)" in name.lower():
                seen.append(name)
                return 6
        self.stops_at(fail)
        self.assertTrue(seen)

    def test_menu_update_preserves_a_same_length_local_edit(self):
        card = self.fresh(self.card0)
        path = Path("nxc/Gamma (1986)(C)/Gamma (1986)(C).nxc")
        data = b"!" * (card / path).stat().st_size
        (card / path).write_bytes(data)
        _, updated, _, _ = self.same_update(card, self.site1)
        self.assertEqual((updated / path).read_bytes(), data)
        self.assertNotIn(path.as_posix().encode(), (updated / "nxc/INSTALLED.TXT").read_bytes())

    def test_menu_update_rechecks_a_cached_object_before_commit(self):
        staged, plan = self.ref_plan(self.card0, self.site1)
        name = next(name for name, (_, size, _) in plan.objects.items() if size)
        root = self.fresh(self.card0)
        stage = root / "nxcupd"
        stage.mkdir(exist_ok=True)
        obj = stage / (name + ".OBJ")
        original = (staged / "nxcupd" / obj.name).read_bytes()
        obj.write_bytes(bytes([original[0] ^ 1]) + original[1:])
        before = tree(root / "nxc")
        m, _ = self.launcher(root, self.site1)
        m.start("update", limit_seconds=600)
        self.assertEqual(self.result(m), E_WRONG_COPY)
        self.assertEqual(m.clean(), [])
        self.assertEqual(tree(root / "nxc"), before)
        self.assertFalse((stage / "PLAN.TXT").exists())
        self.assertFalse(obj.exists())
        got, m, _ = self.z80_update(root, self.site1, copy=False)
        self.assertEqual(self.result(m), E_UPDATED)
        self.assertEqual(tree(got / "nxc"), tree(self.ref_update(self.card0, self.site1)[0] / "nxc"))

    def test_clips_gone_and_changed(self):
        """On from R1 to R2: a clip changed, one gone, one new, a patch changed."""
        r1, _ = self.ref_update(self.card0, self.site1)
        ref.start(ref.HostCard(str(r1)), say=F.quiet)
        want, got, plan, m = self.same_update(r1, self.site2)
        self.assertIn(("D", "-", "nxc/_games/SHOW05.PAK"), plan.steps)

    def test_news_the_same_is_not_written(self):
        """A card whose NEWS.TXT is already the news the update has: no NEWS.STG, no step for it."""
        _, plan = self.ref_plan(self.card0, self.site1)
        self.assertIsNotNone(plan.news)
        card = self.fresh(self.card0)
        (card / "nxc" / "NEWS.TXT").write_bytes(plan.news)
        want, got, plan2, m = self.same_update(card, self.site1)
        self.assertIsNone(plan2.news)

    def test_a_card_that_needs_known_txt(self):
        """Delta's patch not in the record and not the list's: KNOWN.TXT says it is nxc's, fetched for it."""
        card = self.fresh(self.card0)
        rec = card / "nxc" / "INSTALLED.TXT"
        rec.write_bytes(b"".join(l for l in rec.read_bytes().splitlines(keepends=True)
                                 if b"Delta (1987)(D).nxc" not in l))
        (card / "nxc" / "Delta (1987)(D)" / "Delta (1987)(D).nxc").write_bytes(b"Delta v0")
        r = self.tmp.path / "rk" / "nxc-install"
        shutil.copytree(self.r1, r)
        F.remake(r, "2026-12-05", patches={"Delta (1987)(D)/Delta (1987)(D).nxc": b"Delta v2"})
        known = (r / "KNOWN.TXT").read_bytes()
        (r / "KNOWN.TXT").write_bytes(known + b"%08x %d nxc/Delta (1987)(D)/Delta (1987)(D).nxc\r\n" % (
            F.make_release.zlib.crc32(b"Delta v0"), len(b"Delta v0")))
        site = F.site_for(r, self.tmp.path / "sk", "20261205100000")
        want, got, plan, m = self.same_update(card, site)
        self.assertEqual((got / "nxc" / "Delta (1987)(D)" / "Delta (1987)(D).nxc").read_bytes(), b"Delta v2")
        rows = ref.parse_files(F.make_release.files_list(str(r)), plan.release)
        known = ref.object_path(next(h for h, _, _, k, p in rows if p == "KNOWN.TXT"))
        _, m, stand = self.z80_update(card, site)
        self.assertIn(known, stand.fetched)

    def test_picture_packs(self):
        """A .nxb beside its patch, fetched and written with it: Alpha's new (its patch the same), Epsilon's with its
        patch. Then a card with Delta's .nxb put there by hand, not in the record: KNOWN.TXT knows it (a .nxb is of
        the kinds it lists), so it is fetched and the pack replaced, as UPDATE and the reference do."""
        import pack_fixtures as P
        r = self.tmp.path / "rp" / "nxc-install"
        shutil.copytree(self.r1, r)
        F.remake(r, "2026-12-06", patches={"Alpha (1984)(A)/Alpha (1984)(A).nxb": P.pack_bytes(),
                                           "Epsilon (1990)(F)/Epsilon (1990)(F).nxb": P.pack_bytes(fits="e.rooms.1")})
        site = F.site_for(r, self.tmp.path / "sp", "20261206100000")
        want, got, plan, m = self.same_update(self.card0, site, "1 new, 1 updated, 2 removed")
        self.assertEqual((got / "nxc" / "Alpha (1984)(A)" / "Alpha (1984)(A).nxb").read_bytes(), P.pack_bytes())
        self.assertIn(b" nxc/Epsilon (1990)(F)/Epsilon (1990)(F).nxb\r\n", (got / "nxc" / "INSTALLED.TXT").read_bytes())
        card = self.fresh(self.card0)
        old, new = P.pack_bytes(revision=1), P.pack_bytes(entries=((1, b"\x5a" * 50),), revision=2)
        (card / "nxc" / "Delta (1987)(D)" / "Delta (1987)(D).nxb").write_bytes(old)       # by hand: no record line
        r2 = self.tmp.path / "rp2" / "nxc-install"
        shutil.copytree(self.r1, r2)
        F.remake(r2, "2026-12-07", patches={"Delta (1987)(D)/Delta (1987)(D).nxb": new})
        known = (r2 / "KNOWN.TXT").read_bytes()
        (r2 / "KNOWN.TXT").write_bytes(known + b"%08x %d nxc/Delta (1987)(D)/Delta (1987)(D).nxb\r\n" % (
            F.make_release.zlib.crc32(old), len(old)))
        site2 = F.site_for(r2, self.tmp.path / "sp2", "20261207100000")
        want, got, plan, m = self.same_update(card, site2)
        self.assertEqual((got / "nxc" / "Delta (1987)(D)" / "Delta (1987)(D).nxb").read_bytes(), new)
        rows = ref.parse_files(F.make_release.files_list(str(r2)), plan.release)
        known_obj = ref.object_path(next(h for h, _, _, k, p in rows if p == "KNOWN.TXT"))
        _, m, stand = self.z80_update(card, site2)
        self.assertIn(known_obj, stand.fetched)

    def test_known_txt_only_when_needed(self):
        got, m, stand = self.z80_update(self.card0, self.site1)
        self.assertFalse(any("KNOWN" in p for p in stand.fetched))
        rows = ref.parse_files(F.make_release.files_list(str(self.r1)), self.r1_id)
        known = ref.object_path(next(h for h, _, _, k, p in rows if p == "KNOWN.TXT"))
        self.assertNotIn(known, stand.fetched)

    def test_the_loaders_build_cache(self):
        card = self.fresh(self.card0)
        cache = card / "nxc" / "_cache"
        cache.mkdir()
        (cache / "A1B2C3D4.BIN").write_bytes(b"a build" * 100)
        (cache / "INDEX.DAT").write_bytes(b"an index")
        want, got, plan, m = self.same_update(card, self.site1)
        self.assertFalse((got / "nxc" / "_cache").exists())

    def test_a_loader_left_under_its_old_name(self):
        card = self.fresh(self.card0)
        F.with_old_loader(card)
        want, got, plan, m = self.same_update(card, self.site1)
        self.assertEqual(plan.steps[1], ("D", "-", "DOT/NEXCLASH"))
        self.assertFalse((got / "DOT" / "NEXCLASH").exists())

    def test_a_players_file_where_a_patch_goes(self):
        card = self.fresh(self.card0)
        mine = card / "nxc" / "Epsilon (1990)(F)"
        mine.mkdir()
        (mine / "Epsilon (1990)(F).nxc").write_bytes(b"the player's own")
        want, got, plan, m = self.same_update(card, self.site1)
        self.assertEqual((got / "nxc" / "Epsilon (1990)(F)" / "Epsilon (1990)(F).nxc").read_bytes(),
                         b"the player's own")

    def test_a_folder_of_another_case(self):
        """A new game's folder there already, spelt otherwise: the plan writes into the card's own."""
        card = self.fresh(self.card0)
        (card / "nxc" / "EPSILON (1990)(F)").mkdir()
        want, got, plan, m = self.same_update(card, self.site1)
        self.assertTrue(any(s[2].startswith("nxc/EPSILON (1990)(F)/") for s in plan.steps))

    def test_a_folder_nothing_has_changed_in(self):
        """The list and the record say the same of Delta: its folder is not opened, and what a player has done there
        stays; once a release changes it, it is put right."""
        card = self.fresh(self.card0)
        gone = "nxc/Delta (1987)(D)/Delta (1987)(D).nxc"
        (card / gone).unlink()
        want, got, plan, m = self.same_update(card, self.site1, "1 new, 1 updated, 2 removed")
        self.assertFalse((got / gone).exists())
        self.assertIn(gone.encode(), (got / "nxc" / "INSTALLED.TXT").read_bytes())
        want, got, plan, m = self.same_update(got, self.site2)
        self.assertEqual((got / gone).read_bytes(), b"Delta v2")
        opened = []
        root = self.fresh(self.card0)
        m, _ = self.launcher(root, self.site1)
        m.fail = lambda _, fn, name: opened.append(name.lower()) if fn == F_OPENDIR else None
        m.start("update", limit_seconds=600)
        self.assertEqual(self.result(m), E_UPDATED)
        self.assertTrue(any("alpha (1984)" in n for n in opened), opened)
        self.assertFalse(any("delta (1987)" in n for n in opened), opened)

    def test_two_files_of_one_name_in_c_nxcupd(self):
        """A list (signed) with two files whose hashes start with the same 8 hex digits: E_SAME_NAME, as the
        reference fails, and nothing outside c:/nxcupd changed."""
        site = self.tmp.path / "same-name"
        shutil.copytree(self.site1, site)
        listing = F.make_release.files_list(str(self.r1))
        lines = listing.split(b"\r\n")
        at = next(i for i, l in enumerate(lines) if l.endswith(b"Epsilon (1990)(F).nfo"))
        h = lines[at][:64]
        other = h[:63] + (b"0" if h[63:] != b"0" else b"1")
        lines.insert(at + 1, other + lines[at][64:-len(b"Epsilon (1990)(F).nfo")] + b"Extra.nxc")
        listing = b"\r\n".join(lines)
        (site / "nxc" / self.r1_id.replace(" ", "-") / "FILES.TXT").write_bytes(listing)
        (site / "nxc" / "u1").write_bytes(F.nxc_sign.announce(F.TEST_SEED, "20261202100000", self.r1_id, listing))
        want = self.fresh(self.card0)
        with self.assertRaisesRegex(ref.Failed, "one name in c:/nxcupd"):
            ref.update(ref.HostCard(str(want)), FolderSite(site), F.TEST_PUB, say=F.quiet)
        got, m, _ = self.z80_update(self.card0, site)
        self.assertEqual(self.result(m), E_SAME_NAME)
        skip = tuple(k for k in tree(got) if k.startswith("nxcupd"))
        self.assertEqual(diff(tree(got, skip), tree(self.card0)), [])

    # ---- power cuts

    def test_a_power_cut_at_every_change_of_u(self):
        """A cut at each esxDOS call of U that changes the card, the launcher opened again (its recovery) and U again:
        the card as the reference's update() leaves it (c:/dot/NXC.OLD aside: the next open's)."""
        want, _ = self.ref_update(self.card0, self.site1)
        done = tree(want, skip=("DOT/NXC.OLD",))
        total = [0]

        def count(launcher, function, name):
            total[0] += changes(launcher, function)
        m, _ = self.launcher(self.fresh(self.card0), self.site1)
        m.fail = count
        m.start("update", limit_seconds=600)
        seen = set()
        for k in range(total[0]):
            root = self.fresh(self.card0)
            m, _ = self.launcher(root, self.site1)
            n = [0]

            def cut(launcher, function, name, k=k):
                if changes(launcher, function):
                    n[0] += 1
                    if n[0] > k:
                        return "cut"
                return None
            m.fail = cut
            with self.assertRaises(nh.PowerCut):
                m.start("update", limit_seconds=600)
            host = ref.HostCard(str(root))
            if not host.exists("dot/NXC"):
                self.assertTrue(ref.rescue_launcher(host), k)
            key = hashlib.sha256(repr(sorted(tree(root).items())).encode()).digest()
            if key in seen:
                shutil.rmtree(root)
                continue
            seen.add(key)
            self.z80_update(root, self.site1, copy=False)
            self.assertEqual(diff(tree(root, skip=("DOT/NXC.OLD",)), done), [], "cut %d" % k)
            shutil.rmtree(root)
        print("\nU on the small card: %d cuts, %d cards" % (total[0], len(seen)), file=sys.stderr)


@unittest.skipUnless(HAVE, "needs sjasmplus and the z80 package")
class Large(Twins, unittest.TestCase):
    """More than the first client's tables held (1,024 files and folders, 448 of the files to fetch): 460 games on the
    card, 450 of them changed, one gone, one new, and the player's own files."""

    GAMES, CHANGED = 460, 450

    @classmethod
    def setUpClass(cls):
        cls.tmp = F.TempDir()
        w = cls.tmp.path
        cls.binary, cls.symbols = build()
        cls.binary_noapply, _ = build(apply=False)
        names = ["Game %04d (1986)(Some Software House)" % i for i in range(cls.GAMES)]
        patches = fake_patches(w / "p0", {g: g.encode() + b" v1" for g in names})
        r0 = Path(F.make_release.build(str(w / "r0"), patches=str(patches), make_zip=False, say=F.quiet,
                                       date="2026-12-01", with_history=False))
        cls.card0 = F.fake_card(w / "card0")
        F.install(cls.card0, r0)
        F.add_games(cls.card0, names[::3])
        F.remake(r0, "2026-12-02", drop=[names[-1]], patches=dict(
            {"%s/%s.nxc" % (g, g): g.encode() + b" v2" for g in names[:cls.CHANGED]}, **{"New/New.nxc": b"new"}))
        cls.site1 = F.site_for(r0, w / "site1", "20261202100000", needs=2)
        cls.n = 0

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_as_the_reference(self):
        want, line = self.ref_update(self.card0, self.site1)
        self.assertIn("1 new, %d updated, 1 removed" % self.CHANGED, line)
        got, m, stand = self.z80_update(self.card0, self.site1)
        self.assertEqual(self.result(m), E_UPDATED)
        self.assertEqual(diff(tree(got), tree(want)), [])

    def with_pages(self, pages, result):
        before = tree(self.card0)
        root = self.fresh(self.card0)
        m, _ = self.launcher(root, self.site1, self.binary_noapply)
        del m.free_pages[pages:]
        m.start("update", limit_seconds=600)
        self.assertEqual(m.clean(), [])
        self.assertEqual(self.result(m), result)
        self.assertLess(m.var("upd_win", 1), 8)
        return [p for p in diff(tree(root), before)]

    def test_with_no_page_left_the_window_gives_some(self):
        """Too few free pages for the table as it grows: it takes them from NET's window, which goes on with what is
        left (APPLY is stubbed: what is fetched is in c:/nxcupd, and nothing else on the card has changed)."""
        changed = self.with_pages(33, E_UPDATED)
        self.assertIn("nxcupd", changed)
        self.assertEqual([p for p in changed if p.split("/")[0] != "nxcupd"], [])

    def test_with_too_few_pages_nothing_is_changed(self):
        """With fewer still, "Not enough free RAM", and nothing on the card changed."""
        self.assertEqual(self.with_pages(26, E_NO_RAM), [])


@unittest.skipUnless(HAVE, "needs sjasmplus and the z80 package")
class Owners(Twins, unittest.TestCase):
    """tests/test_nxc_update_ref.py's owner's card (its fixture): release 2026-11-30 573c08e brought to this
    repository's release by INSTALL.NEX's UPDATE, then U to R1 (a new loader and launcher, a game new, two gone, 27
    clip chunks), then on to R2 (two chunks changed, one gone)."""

    @classmethod
    def setUpClass(cls):
        R.OwnersCard.setUpClass.__func__(cls)
        cls.binary, cls.symbols = build()
        cls.binary_noapply, _ = build(apply=False)
        cls.site2 = F.site_for(cls.r2, cls.tmp.path / "site2", "20261206120000")
        cls.n = 0

    @classmethod
    def tearDownClass(cls):
        R.OwnersCard.tearDownClass.__func__(cls)

    def test_the_owners_card_and_on(self):
        s = self.summary1
        want, got, plan, m = self.same_update(self.card0, self.site1, "%(new)d new, %(updated)d updated, "
                                                                     "%(removed)d removed" % s)
        print("\nthe owner's card: %d files in c:/nxc, %d steps, %d objects"
              % (sum(1 for p in self.card0.joinpath("nxc").rglob("*") if p.is_file()), len(plan.steps),
                 len(plan.objects)), file=sys.stderr)
        ref.start(ref.HostCard(str(want)), say=F.quiet)
        self.same_update(want, self.site2)


@unittest.skipUnless(HAVE, "needs sjasmplus and the z80 package")
class ClipFolders(Twins, unittest.TestCase):
    """tests/test_nxc_update_ref.py's ClipFolders card: clips where releases put them, nxc/_games/SHOW/<letter>/
    NAME.PAK. To R1 (a letter folder emptied, one kept by a clip still wanted, one by a player's file, one emptied and
    written again), then to R2 (every clip gone but SHOW.IDX); and from a card with nothing of the player's in SHOW
    straight to R2, SHOW itself removed."""

    @classmethod
    def setUpClass(cls):
        R.ClipFolders.setUpClass.__func__(cls)
        cls.site1, cls.site2, cls.site3 = (cls.tmp.path / s for s in ("site1", "site2", "site3"))
        cls.binary, cls.symbols = build()
        cls.binary_noapply, _ = build(apply=False)
        cls.n = 0

    @classmethod
    def tearDownClass(cls):
        R.ClipFolders.tearDownClass.__func__(cls)

    def test_the_letter_folders_left_empty(self):
        show = "nxc/_games/SHOW"
        want, got, plan, m = self.same_update(self.card0, self.site1)
        self.assertEqual([s for s in plan.steps if s[0] == "R"], [("R", "-", show + "/A"), ("R", "-", show + "/E")])
        self.assertTrue((got / "nxc" / "_games" / "SHOW" / "E" / "EEEE0006.PAK").exists())
        ref.start(ref.HostCard(str(want)), say=F.quiet)
        want2, got2, plan2, m2 = self.same_update(want, self.site2)
        self.assertEqual([s for s in plan2.steps if s[0] == "R"],
                         [("R", "-", show + "/B"), ("R", "-", show + "/E"), ("R", "-", show + "/F")])

    def test_show_itself_goes_once_nothing_is_left_in_it(self):
        card = self.fresh(self.card0)
        (card / "nxc" / "_games" / "SHOW" / "D" / "my notes.txt").unlink()
        want, got, plan, m = self.same_update(card, self.site2)
        self.assertIn(("R", "-", "nxc/_games/SHOW"), plan.steps)
        self.assertFalse((got / "nxc" / "_games" / "SHOW").exists())

    def test_an_empty_folder_of_a_letter_goes_only_when_a_clip_does(self):
        card = self.fresh(self.card0)
        (card / "nxc" / "_games" / "SHOW" / "Q").mkdir()
        for site, there in ((self.site3, True), (self.site1, False)):
            want, got, plan, m = self.same_update(card, site)
            self.assertEqual((got / "nxc" / "_games" / "SHOW" / "Q").exists(), there)


if __name__ == "__main__":
    unittest.main()
