"""APPLY, part 9 of c:/dot/NXC (firmware/upd_apply.asm): the update's committed plan taken and c:/nxcupd cleared, on
the Z80 harness, against tools/nxc_update_ref.py: at the launcher's open as start() does it, and after U's commit as
apply() and the end of update() do it, the card byte for byte as the reference leaves it, every name as written; a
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
    loader and launcher, two clips. The older card is R0's as a release before 26.12.03 left it (the loader as
    c:/dot/NEXCLASH, browser.cfg and enMenus.cfg calling it), with a check made first, so STATE.TXT has a ready line."""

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
        seq = nh.FIRST_PART + cls.symbols["upd_u1"] + 18 - 0x8000     # the announcement's seq, as CHECK left it
        b[seq:seq + 14] = SEQ.encode()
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
        F.as_older(older)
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
        """The reference's card after U's apply: apply(), then STATE.TXT as update() ends."""
        out = self.fresh(card)
        host = ref.HostCard(str(out))
        ref.apply(host, say=F.quiet)
        state = ref.read_state(host)
        state.seen, state.ready = max(state.seen, SEQ), None
        ref.write_state(host, state)
        return out

    def launcher(self, root: Path, run: bool = False, own: bool = False) -> nh.Launcher:
        m = nh.Launcher(self.binary_run if run else self.binary, self.symbols, Card(root), steps=list(STEPS))
        if own:                                     # the command's own handle on c:/dot/NXC, as NextZXOS has it
            m.handles[nh.OWN_HANDLE][1] = Card(root).find("dot/NXC")
        return m

    def open_z80(self, root: Path, run: bool = False, own: bool = False) -> nh.Launcher:
        m = self.launcher(root, run, own).start("info")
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
                                 ["STATE.TXT", "U1.TXT"] if name == "older" else ["U1.TXT"])
                self.assertEqual((root / "DOT" / "NXC.OLD").read_bytes(), self.old_launcher)
                self.assertEqual((root / "DOT" / "NXC").read_bytes(), self.new_launcher)
                self.assertFalse((root / "nxc" / "Gamma (1986)(C)").exists())
                self.assertTrue((root / "nxc" / "Beta (1985)(B)" / "My own copy 1.z80").exists())
                self.assertFalse((root / "nxc" / "_cache").exists())
                self.assertLessEqual(self.depth(m), 160)

    def test_the_older_card_s_steps(self):
        """The loader under its new name, the old one deleted, browser.cfg and enMenus.cfg swapped (enMenus kept
        first), the clips: each step's kind."""
        plan = (self.old_card / "nxcupd" / "PLAN.TXT").read_bytes().decode().split("\r\n")
        kinds = {line[:1] for line in plan[1:-2]}
        self.assertEqual(kinds, {"S", "D", "C", "R"})
        self.assertIn("S MENU.STG NEXTZXOS/enMenus.cfg", plan)
        self.assertIn("D - DOT/NEXCLASH", plan)

    def test_u_applies_and_clears_ready_as_update_ends(self):
        for name, card in (("new", self.new_card), ("older", self.old_card)):
            with self.subTest(name):
                root = self.fresh(card)
                m = self.open_z80(root, run=True)
                self.assertEqual(self.result(m), E_OK)
                self.assertEqual(diff(tree(root), tree(self.applied(card))), [])
                state = (root / "nxcupd" / "STATE.TXT").read_bytes()
                self.assertIn(b"\r\nseen %s\r\n" % SEQ.encode(), state)
                self.assertTrue(state.endswith(b"\r\nready -\r\n"))
                self.assertLessEqual(self.depth(m), 160)

    def test_a_state_that_is_not_one_is_made_afresh_and_a_larger_seen_kept(self):
        for state, seen in ((b"NXC update state 1\r\nseen 2026\r\n", SEQ),
                            (b"NXC update state 1\r\nseen 29991231000000\r\nday 2026-12-02\r\nopens 007\r\n"
                             b"ready -\r\n", "29991231000000")):
            with self.subTest(state):
                card = self.fresh(self.new_card)
                (card / "nxcupd" / "STATE.TXT").write_bytes(state)
                root = self.fresh(card)
                self.open_z80(root, run=True)
                self.assertEqual(diff(tree(root), tree(self.applied(card))), [])
                self.assertIn(b"seen %s\r\n" % seen.encode(), (root / "nxcupd" / "STATE.TXT").read_bytes())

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
        card = self.fresh(self.new_card)
        stage = card / "nxcupd"
        (stage / "PLAN.TXT").rename(stage / "PLAN.NEW")
        (stage / "DONE.TXT").write_bytes(b"...")
        (card / "DOT" / "NXC.OLD").write_bytes(b"the launcher before")
        root = self.fresh(card)
        self.open_z80(root)
        self.assertEqual(diff(tree(root), tree(self.opened(card))), [])
        self.assertFalse((root / "DOT" / "NXC.OLD").exists())
        self.assertFalse((root / "nxcupd" / "DONE.TXT").exists())
        self.assertFalse((root / "nxcupd" / "PLAN.NEW").exists())
        self.assertTrue(any(p.suffix == ".OBJ" for p in (root / "nxcupd").iterdir()))      # kept: not committed

    # ---- the launcher's own file

    def test_the_launchers_own_file_is_renamed_under_it_and_deleted_at_the_next_open(self):
        root = self.fresh(self.new_card)
        m = self.open_z80(root, own=True)            # (no F_UNLINK of the open file: clean() would say so)
        self.assertEqual(m.handles[nh.OWN_HANDLE][1].name, "NXC.OLD")
        self.assertEqual((root / "DOT" / "NXC.OLD").read_bytes(), self.old_launcher)
        self.assertEqual((root / "DOT" / "NXC").read_bytes(), self.new_launcher)
        m = self.open_z80(root, own=True)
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
               "empty": b""}
        for name, data in bad.items():
            with self.subTest(name):
                card = self.fresh(self.new_card)
                (card / "nxcupd" / "PLAN.TXT").write_bytes(data)
                root = self.fresh(card)
                m = self.open_z80(root)
                self.assertEqual(self.result(m), E_PLAN)
                self.assertEqual(diff(tree(root), tree(card)), [])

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
        for byte, and outside c:/nxcupd as the update leaves it (c:/dot/NXC.OLD aside, the next open's). Returns the
        cuts made and the different cards they left."""
        total = [0]

        def count(launcher, function, name):
            total[0] += changes(launcher, function)
        m = self.launcher(self.fresh(card), run)
        m.fail = count
        m.start("info")
        done = tree(self.applied(card) if run else self.opened(card), skip="nxcupd")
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
            now = tree(root, skip="nxcupd")
            now.pop("DOT/NXC.OLD", None)
            self.assertEqual(diff(now, done), [], "cut %d" % k)
            shutil.rmtree(root)
            shutil.rmtree(twin)
        self.assertGreater(total[0], 50)
        return total[0], len(seen)


if __name__ == "__main__":
    unittest.main()
