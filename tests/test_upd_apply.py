"""APPLY, part 9 of c:/dot/NXC (firmware/upd_apply.asm): the update's committed plan taken and c:/nxcupd cleared, on
the Z80 harness, against tools/nxc_update_ref.py: at the launcher's open as start() does it, and after U's commit as
apply() does it (CHECK writes STATE.TXT after), the card byte for byte as the reference leaves it, every name as written; a
power cut at every esxDOS call of APPLY's that changes the card, the launcher then opened again, and the card as the
reference's start() leaves the same cut card; the launcher's own file swapped while it runs from it; a plan that is
not one. The plans are the reference's own (make_plan and write_plan, against a site laid out by pages_site.py).
Needs sjasmplus and the `z80` package.
"""
from __future__ import annotations

import hashlib
import shutil
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import update_fixtures as F  # noqa: E402
import nxc_harness as nh  # noqa: E402
from test_nxc_launcher import read  # noqa: E402
from install_harness import Card  # noqa: E402

ref = F.ref
HAVE = shutil.which("sjasmplus") is not None and nh.z80 is not None
GAMES = ("Alpha (1984)(A)", "Beta (1985)(B)", "Gamma (1986)(C)", "Delta (1987)(D)")
SEQ = "20261202100000"
E_OK, E_CARD, E_PLAN = 0, 15, 23
STEPS = [("wait", 100), ("key", "q")]            # .nxc info: the open (APPLY first), the info page, a key
F_OPEN, F_CLOSE, F_WRITE, F_MKDIR, F_RMDIR, F_UNLINK, F_RENAME = 0x9A, 0x9B, 0x9E, 0xAA, 0xAB, 0xAD, 0xB0
MODE_CREATE = 0x0E
CANARY = 0xA5


def fake_patches(root: Path) -> Path:
    p = root / "patches"
    rows = []
    for folder in GAMES:
        data = folder.encode() + b" v1"
        (p / folder).mkdir(parents=True)
        (p / folder / (folder + ".nxc")).write_bytes(data)
        (p / folder / (folder + ".nfo")).write_bytes(b"nfo of " + data)
        rows.append("%s/%s.nxc\tT\tG.z80\t%s" % (folder, folder, hashlib.md5(data).hexdigest()))
    (p / "manifest.tsv").write_text("patch\ttitle\tgame file (target)\tpatch md5\n" + "\n".join(rows) + "\n")
    return p


class FolderSite:
    """A site folder as pages_site.py lays it out, read as the reference reads the site (whole answers)."""

    def __init__(self, root: Path) -> None:
        self.root = root

    def get(self, path, limit=1 << 20):
        return (self.root / path.lstrip("/")).read_bytes()

    def stream(self, path, sink, first=None, last=None, on_head=None):
        data = self.get(path)
        if on_head is not None:
            on_head(206 if first else 200, first or 0, len(data))
        sink(data[first or 0:])
        return 200, first or 0, len(data)


class Committed(Exception):
    pass


def tree(root: Path, skip: str | None = None) -> dict[str, bytes | None]:
    """Every file and folder under root by its path as written (case and all), each file's bytes."""
    out = {}
    for p in sorted(root.rglob("*")):
        rel = str(p.relative_to(root))
        if skip and rel.split("/")[0] == skip:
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


@unittest.skipUnless(HAVE, "needs sjasmplus and the z80 package")
class Apply(unittest.TestCase):
    """R0 on the card, with a player's games beside Alpha's and Beta's patches and the loader's build cache; R1:
    Alpha changed, Beta and Gamma gone (Gamma's folder then empty, Beta's not), Epsilon new (a new folder), a new
    loader and launcher, two clips. The older card is the same with the loader's old name, c:/dot/NEXCLASH, left
    behind (deleted by the update), and a check made first, so STATE.TXT has a ready line."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = F.TempDir()
        w = cls.tmp.path
        binary, cls.symbols = nh.assemble()
        b = bytearray(binary)                       # the task's stack marked, to see how deep it goes
        at = nh.FIRST_PART + cls.symbols["TASK_STACK"] - 0x8000
        b[at:at + 320] = bytes([CANARY]) * 320
        cls.binary = bytes(b)
        go = nh.FIRST_PART + cls.symbols["task_main.go"] + 1 - 0x8000
        assert b[go:go + 2] == bytes((0x00, 0x60))
        b[go] = 0x03                                # UJ_RECOVER runs APPLY's second entry: U's apply
        cls.binary_run = bytes(b)
        r0 = Path(F.make_release.build(str(w / "r0"), patches=str(fake_patches(w / "p0")), make_zip=False,
                                       say=F.quiet, date="2026-12-01", with_history=False))
        r1 = w / "r1" / "nxc-install"
        shutil.copytree(r0, r1)
        cls.old_launcher = F.carried(r0, "dot/NXC")
        cls.new_launcher = cls.old_launcher + bytes(4096)
        F.remake(r1, "2026-12-02", loader=F.carried(r0, "dot/NXCLOAD")[:-6] + b"26.12.9", launcher=cls.new_launcher,
                 clips={"SHOW.IDX": b"NXSH idx 1", "SHOW01.PAK": F.clip_bytes(1, 1, 5000)},
                 patches={"Alpha (1984)(A)/Alpha (1984)(A).nxc": b"Alpha v2, longer",
                          "Epsilon (1990)(F)/Epsilon (1990)(F).nxc": b"Epsilon v1",
                          "Epsilon (1990)(F)/Epsilon (1990)(F).nfo": b"nfo of Epsilon"},
                 drop=["Beta (1985)(B)", "Gamma (1986)(C)"])
        cls.site = FolderSite(F.site_for(r1, w / "site1", SEQ))
        card0 = F.fake_card(w / "card0")
        F.install(card0, r0)
        F.add_games(card0, ["Alpha (1984)(A)", "Beta (1985)(B)"])
        cache = card0 / "nxc" / "_cache"
        cache.mkdir()
        (cache / "A1B2C3D4.BIN").write_bytes(b"a build" * 100)
        (cache / "INDEX.DAT").write_bytes(b"an index")
        older = w / "older0"
        shutil.copytree(card0, older)
        (older / "DOT" / "NEXCLASH").write_bytes(F.carried(r0, "dot/NXCLOAD"))
        cls.new_card = cls.commit(card0, w / "new", check=False)
        cls.old_card = cls.commit(older, w / "old", check=True)
        cls.n = 0

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    @classmethod
    def commit(cls, card: Path, out: Path, check: bool) -> Path:
        """The card as U leaves it at its commit: PLAN.TXT written, nothing outside c:/nxcupd changed yet."""
        shutil.copytree(card, out)
        host = ref.HostCard(str(out))
        if check:
            ref.check(host, cls.site, F.TEST_PUB, manual=True)

        def stop(card, say=print):
            raise Committed()
        orig, ref.apply = ref.apply, stop
        try:
            ref.update(host, cls.site, F.TEST_PUB, say=F.quiet)
        except Committed:
            pass
        finally:
            ref.apply = orig
        assert (out / "nxcupd" / "PLAN.TXT").exists()
        return out

    def fresh(self, card: Path) -> Path:
        Apply.n += 1
        out = self.tmp.path / ("run%d" % Apply.n)
        shutil.copytree(card, out)
        return out

    def opened(self, card: Path) -> Path:
        """The reference's card after the launcher's open: start()."""
        out = self.fresh(card)
        ref.start(ref.HostCard(str(out)), say=F.quiet)
        return out

    def applied(self, card: Path) -> Path:
        """The reference's card after U's apply: apply()."""
        out = self.fresh(card)
        ref.apply(ref.HostCard(str(out)), say=F.quiet)
        return out

    def launcher(self, root: Path, run: bool = False) -> nh.Launcher:
        m = nh.Launcher(self.binary_run if run else self.binary, self.symbols, Card(root), steps=list(STEPS))
        return m

    def open_z80(self, root: Path, run: bool = False) -> nh.Launcher:
        m = self.launcher(root, run).start("info")
        self.assertEqual(m.clean(), [])
        self.assertIsNone(m.error)
        return m

    def result(self, m: nh.Launcher) -> int:
        return m.var("upd_result", 1)

    def depth(self, m: nh.Launcher) -> int:
        """How much of the task's stack was used (the most, as the marks left untouched show)."""
        low, top = self.symbols["TASK_STACK"], self.symbols["TASK_STACK_TOP"]
        mem = m.mems[-1]
        return top - next(a for a in range(low, top) if mem[a] != CANARY)

    # ---- the card as the reference leaves it

    def test_the_open_finishes_the_plan_as_start_does(self):
        for name, card in (("new", self.new_card), ("older", self.old_card)):
            with self.subTest(name):
                root = self.fresh(card)
                m = self.open_z80(root)
                self.assertEqual(self.result(m), E_OK)
                self.assertEqual(diff(tree(root), tree(self.opened(card))), [])
                self.assertEqual(sorted(p.name for p in (root / "nxcupd").iterdir()),
                                 ["STATE.TXT", "U1.TXT"])
                self.assertEqual((root / "DOT" / "NXC.OLD").read_bytes(), self.old_launcher)
                self.assertEqual((root / "DOT" / "NXC").read_bytes(), self.new_launcher)
                self.assertFalse((root / "nxc" / "Gamma (1986)(C)").exists())
                self.assertTrue((root / "nxc" / "Beta (1985)(B)" / "My own copy 1.z80").exists())
                self.assertFalse((root / "nxc" / "_cache").exists())
                self.assertLessEqual(self.depth(m), 160)

    def test_recovery_stops_on_a_stat_error_and_retries_the_step(self):
        root = self.fresh(self.new_card)
        plan = root / "nxcupd/PLAN.TXT"
        victim = next(line.split(" ", 2)[2] for line in plan.read_text().splitlines()
                      if line.startswith("D - nxc/") and (root / line.split(" ", 2)[2]).is_file())
        m = self.launcher(root)
        m.steps += STEPS                                # (a key for the message, one for the page)
        m.fail = lambda _, fn, name: 6 if fn == 0xac and name == Path(victim).name else None
        m.start("info")
        self.assertIsNone(m.error)                      # (said, and on with what was asked for)
        self.assertEqual((self.result(m), m.var("upd_num")), (E_CARD, 6))
        self.assertEqual(m.clean(), [])
        self.assertTrue(plan.exists())
        self.assertTrue((root / victim).exists())
        self.assertEqual(self.result(self.open_z80(root)), E_OK)
        self.assertFalse((root / victim).exists())

    def failing(self, function, name, error, job, steps):
        """The launcher opened on a card that refuses one call for one name each time."""
        root = self.fresh(self.new_card)
        m = nh.Launcher(self.binary, self.symbols, Card(root), steps=steps)
        m.fail = lambda _, fn, n: error if fn == function and n.lower() == name.lower() else None
        m.start(job)
        self.assertEqual(m.clean(), [])
        return root, m

    def test_a_launcher_that_cannot_be_renamed_opens_all_the_same(self):
        """The step that fails at each open is said, with the way out, and the list comes: until 2026-12-28 the
        launcher did not open again (issue 82). U and the check behind the list stay away from the plan."""
        steps = [("wait", 60), ("key", "space"), ("wait", 150), ("key", "u"), ("wait", 20), ("key", "space")]
        root, m = self.failing(0xb0, "NXC", 6, "", steps)
        self.assertIsNone(m.error)
        lines = [read(m.shots[1], 8, 80 + 12 * k, 39).strip() for k in range(3)]
        self.assertEqual(lines, ["The update could not be finished", "Card error 6: NXC",
                                 "INSTALL.NEX, 2 UPDATE, puts it right"])
        self.assertGreater(m.var("game_count"), 0)
        self.assertEqual((m.var("upd_updated", 1), m.var("upd_bg_done", 1)), (1, 1))
        self.assertEqual(m.var("upd_pages", 16) >> 8 * self.symbols["P_CHECK"] & 0xFF, 0)    # CHECK was never read in
        self.assertTrue((root / "nxcupd" / "PLAN.TXT").exists())
        self.assertEqual((root / "DOT" / "NXC").read_bytes(), self.old_launcher)
        self.assertEqual(self.result(self.open_z80(root)), E_OK)                    # the card well again: finished
        self.assertEqual((root / "DOT" / "NXC").read_bytes(), self.new_launcher)

    def said(self, m: nh.Launcher) -> list[str]:
        return [read(m.shots[1], 8, 80 + 12 * k, 39).strip() for k in range(3)]

    def test_a_swap_that_cannot_be_ended_is_undone(self):
        """PATH renamed PATH.OLD, then PATH.NEW refused as PATH: PATH.OLD is PATH again, so the launcher opens the next
        time and a game still has its loader. The launcher's own file is closed for that too, and read on after it."""
        for path, renamed in (("DOT/NXC", "NXC.NEW"), ("DOT/NXCLOAD", "NXCLOAD.NEW")):
            with self.subTest(path):
                before = (self.new_card / path).read_bytes()
                steps = [("wait", 60), ("key", "space"), ("wait", 100), ("key", "q")]
                root, m = self.failing(0xb0, renamed, 6, "info", steps)
                self.assertIsNone(m.error)
                self.assertEqual(self.said(m)[:2], ["The update could not be finished",
                                                    "Card error 6: " + path.split("/")[1]])
                self.assertEqual((root / path).read_bytes(), before)
                self.assertFalse((root / (path + ".OLD")).exists())
                self.assertEqual(self.result(self.open_z80(root)), E_OK)
                self.assertEqual((root / "DOT" / "NXC").read_bytes(), self.new_launcher)

    def test_an_error_after_a_step_does_not_name_its_file(self):
        root, m = self.failing(0x9a, "DONE.TXT", 6, "info", [("wait", 60), ("key", "space"), ("wait", 100), ("key", "q")])
        self.assertEqual(self.said(m)[1], "Card error 6")

    def test_a_plan_that_is_not_one_is_said_and_no_update_begun(self):
        card = self.fresh(self.new_card)
        (card / "nxcupd" / "PLAN.TXT").write_bytes(b"not a plan")
        root = self.fresh(card)
        steps = [("wait", 60), ("key", "space"), ("wait", 150), ("key", "u"), ("wait", 20), ("key", "space")]
        m = nh.Launcher(self.binary, self.symbols, Card(root), steps=steps)
        m.start("")
        self.assertEqual(m.clean(), [])
        self.assertEqual(self.said(m), ["The update could not be finished", "The plan is not one",
                                        "INSTALL.NEX, 2 UPDATE, puts it right"])
        self.assertEqual((self.result(m), m.var("upd_updated", 1)), (E_PLAN, 1))
        self.assertEqual((root / "nxcupd" / "PLAN.TXT").read_bytes(), b"not a plan")

    def test_no_update_over_a_plan_that_cannot_be_finished(self):
        for job in ("check", "update"):
            with self.subTest(job):
                root, m = self.failing(0xb0, "NXC", 6, job, [("wait", 60), ("key", "space")])
                self.assertEqual(m.error, "Update card error")
                self.assertTrue((root / "nxcupd" / "PLAN.TXT").exists())

    def test_the_plans_have_every_kind_of_step(self):
        for card in (self.new_card, self.old_card):
            plan = (card / "nxcupd" / "PLAN.TXT").read_bytes().decode().split("\r\n")
            self.assertEqual({line[:1] for line in plan[1:-2]}, {"S", "D", "C", "R"})
            self.assertEqual(plan[-3], "S %s.OBJ DOT/NXC" % plan[-3][2:10])
        self.assertIn("D - DOT/NEXCLASH", (self.old_card / "nxcupd" / "PLAN.TXT").read_bytes().decode().split("\r\n"))

    def test_u_s_apply_is_apply_s(self):
        for name, card in (("new", self.new_card), ("older", self.old_card)):
            with self.subTest(name):
                root = self.fresh(card)
                m = self.open_z80(root, run=True)
                self.assertEqual(self.result(m), E_OK)
                self.assertEqual(diff(tree(root), tree(self.applied(card))), [])
                state = card / "nxcupd" / "STATE.TXT"           # (CHECK's to write)
                if state.exists():
                    self.assertEqual((root / "nxcupd" / "STATE.TXT").read_bytes(), state.read_bytes())
                self.assertLessEqual(self.depth(m), 160)

    def test_steps_counted_done_are_not_taken_again(self):
        """DONE.TXT says how many steps are done: those are not taken again (a file they would write is left)."""
        card = self.fresh(self.new_card)
        plan = (card / "nxcupd" / "PLAN.TXT").read_bytes().split(b"\r\n")
        self.assertEqual(plan[1][:2] + plan[2], b"S D - nxc/Beta (1985)(B)/Beta (1985)(B).nfo")
        (card / "nxcupd" / "DONE.TXT").write_bytes(b"..")      # the loader's swap and the first delete
        (card / "nxc" / "Beta (1985)(B)" / "Beta (1985)(B).nfo").unlink()
        root = self.fresh(card)
        self.open_z80(root)
        self.assertEqual(diff(tree(root), tree(self.opened(card))), [])
        self.assertNotEqual((root / "DOT" / "NXCLOAD").read_bytes(), (self.opened(self.new_card) / "DOT" /
                                                                       "NXCLOAD").read_bytes())

    def test_an_uncommitted_plan_and_an_old_launcher_are_cleared(self):
        """PLAN.NEW alone: a plan never committed, deleted, what was fetched kept for U to go on with."""
        card = self.fresh(self.new_card)
        stage = card / "nxcupd"
        (stage / "PLAN.TXT").rename(stage / "PLAN.NEW")
        (card / "DOT" / "NXC.OLD").write_bytes(b"the launcher before")
        root = self.fresh(card)
        self.open_z80(root)
        self.assertEqual(diff(tree(root), tree(self.opened(card))), [])
        self.assertFalse((root / "DOT" / "NXC.OLD").exists())
        self.assertFalse((root / "nxcupd" / "PLAN.NEW").exists())
        self.assertTrue(any(p.suffix == ".OBJ" for p in (root / "nxcupd").iterdir()))

    def test_a_clean_up_cut_short_is_done_again(self):
        """DONE.TXT with no PLAN.TXT: the plan was taken and the clean-up cut short; it is made again, DONE.TXT last."""
        card = self.fresh(self.opened(self.new_card))
        stage = card / "nxcupd"
        for name in ("0A1B2C3D.OBJ", "NEWS.STG", "FILES.TXT", "PLAN.NEW", "DONE.TXT"):
            (stage / name).write_bytes(b"left")
        root = self.fresh(card)
        m = self.launcher(root)
        deleted = []
        m.fail = lambda launcher, function, name: deleted.append(name) if function == F_UNLINK else None
        m.start("info")
        self.assertEqual(m.clean(), [])
        self.assertEqual(diff(tree(root), tree(self.opened(card))), [])
        self.assertEqual(sorted(p.name for p in (root / "nxcupd").iterdir()), ["STATE.TXT", "U1.TXT"])
        self.assertEqual(deleted[-1], "DONE.TXT")
        self.assertEqual(sorted(deleted), sorted(["NXC.OLD", "0A1B2C3D.OBJ", "NEWS.STG", "FILES.TXT", "PLAN.NEW",
                                                  "DONE.TXT"]))

    # ---- the launcher's own file

    def test_the_launchers_own_file_is_renamed_under_it_and_deleted_at_the_next_open(self):
        root = self.fresh(self.new_card)
        m = self.open_z80(root)            # (no F_UNLINK of the open file: clean() would say so)
        self.assertEqual(m.handles[nh.OWN_HANDLE][1].name, "NXC.OLD")
        self.assertEqual((root / "DOT" / "NXC.OLD").read_bytes(), self.old_launcher)
        self.assertEqual((root / "DOT" / "NXC").read_bytes(), self.new_launcher)
        m = self.open_z80(root)
        self.assertEqual(self.result(m), E_OK)
        self.assertFalse((root / "DOT" / "NXC.OLD").exists())
        twice = self.opened(self.opened(self.new_card))
        self.assertEqual(diff(tree(root), tree(twice)), [])

    # ---- a plan that is not one

    def test_a_plan_that_is_not_one_changes_nothing(self):
        plan = (self.new_card / "nxcupd" / "PLAN.TXT").read_bytes()
        lines = plan.split(b"\r\n")
        bad = {"no end": b"\r\n".join(lines[:-2]) + b"\r\n",
               "a bad letter": b"\r\n".join(lines[:4] + [b"X - nxc/x"] + lines[4:]),
               "a bad first line": b"\r\n".join([b"NXC plan 2 2026-12-02 abcdef0"] + lines[1:]),
               "end not last": plan + b"S A.OBJ dot/NXC\r\nend\r\n",
               "an empty line": b"\r\n".join(lines[:3] + [b""] + lines[3:]),
               "no source": b"\r\n".join(lines[:3] + [b"D  nxc/x"] + lines[3:]),
               "a line too long": b"\r\n".join(lines[:3] + [b"D - nxc/" + b"x" * 300] + lines[3:]),
               "a path of 241": b"\r\n".join(lines[:3] + [b"D - nxc/" + b"x" * 237] + lines[3:]),
               "a D with a source": b"\r\n".join(lines[:3] + [b"D 0A1B2C3D.OBJ nxc/x"] + lines[3:]),
               "a C from -": b"\r\n".join(lines[:3] + [b"C - nxc/x"] + lines[3:]),
               "a C from a file not staged": b"\r\n".join(lines[:3] + [b"C INSTALL.NEX nxc/x"] + lines[3:]),
               "an .OBJ in lower case": b"\r\n".join(lines[:3] + [b"C 0a1b2c3d.OBJ nxc/x"] + lines[3:]),
               "an .STG of nine": b"\r\n".join(lines[:3] + [b"S ABCDEFGHI.STG nxc/x"] + lines[3:]),
               "a 0 in a path": b"\r\n".join(lines[:3] + [b"D - nxc/\0x"] + lines[3:]),
               "empty": b""}
        for name, data in bad.items():
            with self.subTest(name):
                card = self.fresh(self.new_card)
                (card / "nxcupd" / "PLAN.TXT").write_bytes(data)
                self.assertIsNone(ref.read_plan(ref.HostCard(str(card))))       # the reference's word too
                root = self.fresh(card)
                m = self.launcher(root)
                m.steps += STEPS                        # (a key for the message, one for the page)
                m.start("info")
                self.assertEqual(m.clean(), [])
                self.assertEqual(self.said(m)[1], "The plan is not one")
                self.assertEqual(self.result(m), E_PLAN)
                self.assertEqual(diff(tree(root), tree(card)), [])

    def test_the_longest_lines_are_a_plans(self):
        """A path of 240 and a staged name of eight letters are a plan's (STEP_RE): taken as the reference takes
        them."""
        card = self.fresh(self.new_card)
        stage = card / "nxcupd"
        lines = (stage / "PLAN.TXT").read_bytes().split(b"\r\n")
        (stage / "ABCDEFGH.STG").write_bytes(b"a staged file")
        long = "nxc/%s/%s" % ("F" * 117, "y" * 118)                 # (each name within NextZXOS's 193)
        (stage / "PLAN.TXT").write_bytes(b"\r\n".join(lines[:3] + [b"D - nxc/" + b"F" * 117 + b"/" + b"x" * 118,
                                                                     b"C ABCDEFGH.STG " + long.encode()] + lines[3:]))
        self.assertIsNotNone(ref.read_plan(ref.HostCard(str(card))))
        root = self.fresh(card)
        self.assertEqual(self.result(self.open_z80(root)), E_OK)
        self.assertEqual(diff(tree(root), tree(self.opened(card))), [])
        self.assertEqual((root / long).read_bytes(), b"a staged file")

    # ---- power cuts

    def test_a_power_cut_at_every_change_of_the_open(self):
        print("\nAPPLY at the open, new card: %d cuts, %d cards" % self.cut_everywhere(self.new_card, False),
              file=sys.stderr)
        print("APPLY at the open, older card: %d cuts, %d cards" % self.cut_everywhere(self.old_card, False),
              file=sys.stderr)

    def test_a_power_cut_at_every_change_of_us_apply(self):
        print("\nAPPLY after U's commit, older card: %d cuts, %d cards" % self.cut_everywhere(self.old_card, True),
              file=sys.stderr)

    def cut_everywhere(self, card: Path, run: bool) -> tuple[int, int]:
        """A cut at each esxDOS call of the apply that changes the card (a file being written loses what it had not
        closed), then the launcher opened again: the card as the reference's start() leaves the same cut card, byte
        for byte, and as the update leaves it, c:/nxcupd too (c:/dot/NXC.OLD aside, the next open's). Returns the
        cuts made and the different cards they left."""
        total = [0]

        def count(launcher, function, name):
            total[0] += changes(launcher, function)
        m = self.launcher(self.fresh(card), run)
        m.fail = count
        m.start("info")
        done = tree(self.applied(card) if run else self.opened(card))
        done.pop("DOT/NXC.OLD")
        seen = set()
        for k in range(total[0]):
            root = self.fresh(card)
            m = self.launcher(root, run)
            n = [0]

            def cut(launcher, function, name, k=k):
                if changes(launcher, function):
                    n[0] += 1
                    if n[0] > k:
                        return "cut"
                return None
            m.fail = cut
            with self.assertRaises(nh.PowerCut):
                m.start("info")
            host = ref.HostCard(str(root))
            if not host.exists("dot/NXC"):                  # the launcher's window: .nxcload renames NXC.NEW
                self.assertTrue(ref.rescue_launcher(host), k)
            key = hashlib.sha256(repr(sorted(tree(root).items())).encode()).digest()
            if key in seen:                                 # (a card already opened again: the same again)
                shutil.rmtree(root)
                continue
            seen.add(key)
            twin = self.opened(root)
            self.assertEqual(self.result(self.open_z80(root)), E_OK, "cut %d" % k)
            self.assertEqual(diff(tree(root), tree(twin)), [], "cut %d" % k)
            now = tree(root)
            now.pop("DOT/NXC.OLD", None)
            self.assertEqual(diff(now, done), [], "cut %d" % k)
            shutil.rmtree(root)
            shutil.rmtree(twin)
        self.assertGreater(total[0], 50)
        return total[0], len(seen)


if __name__ == "__main__":
    unittest.main()
