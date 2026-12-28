"""INSTALL.NEX's UPDATE and REMOVE, and its menu, on the Z80 harness (tests/install_harness.py), each checked against
tools/setup_card.py's --update and --remove on a copy of the same card: the two must leave the same files, byte for
byte, or both refuse and change nothing.

The story: release A is installed (INSTALL, the patches copied); the player adds game files of their own, beside the
patches and elsewhere in c:/nxc; release B, whose folder is then copied over A's, adds a game, changes one, drops one,
turns The Simpsons' level patches into one, and renames one patch's file. Cards set up before INSTALL.NEX kept a
record (by the first INSTALL.NEX, or by setup_card.py and the patches copied by hand) are brought up the same way,
their files told from the player's by KNOWN.TXT.
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(HERE))
import setup_card  # noqa: E402
import make_release  # noqa: E402
import install_harness as ih  # noqa: E402
from test_install_nex import CFG, NEX, REL, SDCARD, HAVE_ALL, make_card, write_lists, wrote, flat  # noqa: E402

OLD_LOADER = b"the loader an older release put on the card"

PATCHES_A = {
    "Simpsons (1991)(Ocean)/Level 1.nxc": b"simpsons level one",
    "Simpsons (1991)(Ocean)/Level 1.nfo": b"nfo level one",
    "Simpsons (1991)(Ocean)/Level 2.nxc": b"simpsons level two",
    "Old Game (1984)(X)/Old Game.nxc": b"a patch B drops",
    "Old Game (1984)(X)/Old Game.nfo": b"its nfo",
    "Same (1985)(Y)/Same.nxc": b"the same in both",
    "Same (1985)(Y)/Same.nfo": b"the same nfo",
    "Changed (1986)(Z)/Changed.nxc": b"version one",
    "Changed (1986)(Z)/Changed.nfo": b"nfo one",
    "Renamed (1987)(W)/Old Name.nxc": b"a patch whose file is renamed",
    "_games/GAMES.TXT": b"the launcher's index of release A",
}
PATCHES_B = {
    "Simpsons (1991)(Ocean)/The Simpsons.nxc": b"every level in one",
    "Simpsons (1991)(Ocean)/The Simpsons.nfo": b"one nfo",
    "Same (1985)(Y)/Same.nxc": b"the same in both",
    "Same (1985)(Y)/Same.nfo": b"the same nfo",
    "Changed (1986)(Z)/Changed.nxc": b"version two, longer",
    "Changed (1986)(Z)/Changed.nfo": b"nfo one",
    "Renamed (1987)(W)/New Name.nxc": b"a patch whose file is renamed",
    "New Game (1988)(V)/New Game.nxc": b"a new game",
    "New Game (1988)(V)/New Game.nfo": b"its nfo",
    "_games/GAMES.TXT": b"the launcher's index of release B, longer",
}
# what UPDATE from A to B marks for the launcher, in the release's order: the games' folders it made or changed
NEWS_B = (b"U Changed (1986)(Z)\r\nN New Game (1988)(V)\r\nU Renamed (1987)(W)\r\nU Simpsons (1991)(Ocean)\r\n")
# the player's own files, which no job may touch
MINE = {
    "nxc/Simpsons (1991)(Ocean)/simpsons.tap": b"the player's own tape",
    "nxc/Old Game (1984)(X)/OLD.Z80": b"the player's own snapshot",
    "nxc/Same (1985)(Y)/Same.nxc.bak": b"a copy the player made",
    "nxc/notes.txt": b"the player's notes",
    "nxc/My Games/mine.z80": b"a game of the player's",
}


# c:/nxcupd as an update over Wi-Fi leaves it (spec/UPDATE-PROTOCOL.md): what INSTALL and UPDATE keep (the check's
# state, with its copy kept while it is replaced, the last announcement, and the owner's own: a test build's SITE.TXT,
# the download test's report, a name whose extension only starts with OBJ), what they delete (DONE.TXT last), and the
# committed plan (deleted first)
STAGE_KEPT = {"STATE.TXT": b"NXC update state 1\r\nseen 20261204153000\r\n", "STATE.OLD": b"NXC update state 1\r\n",
              "U1.TXT": b"the last genuine announcement", "SITE.TXT": b"10.0.4.20 8080\r\n",
              "DLTEST.TXT": b"the download test's report", "notes.objects": b"not an .OBJ"}
STAGE_DROPPED = {"FILES.TXT": b"its list", "KNOWN.TXT": b"KNOWN.TXT", "1A2B3C4D.OBJ": b"a fetched file",
                 "0f1e2d3c.obj": b"another, in lower case", "5E6F7A8B.PRT": b"a file being fetched",
                 "RECORD.STG": b"NXC installed 2026-12-04 abcd123\r\n", "NEWS.STG": b"N Game\r\n",
                 "A.B.STG": b"a name with two dots", "PLAN.NEW": b"NXC plan 1 2026-12-04 abcd123\r\n",
                 "DONE.TXT": b"..."}
STAGE_PLAN = {"PLAN.TXT": b"NXC plan 1 2026-12-04 abcd123\r\nD - nxc/x\r\nend\r\n"}
# the temporary names of the update's swaps, beside the files it swaps in whole
TEMPS = {path: b"left by an update cut short: " + path.encode() for path in setup_card.temp_names()}


def put_stage(root: Path, plan: bool = True, temps: bool = True) -> None:
    """c:/nxcupd with a file of every kind (PLAN.TXT too if plan), and every temporary name of the swaps if temps."""
    stage = root / "nxcupd"
    stage.mkdir(exist_ok=True)
    for name, data in {**STAGE_KEPT, **STAGE_DROPPED, **(STAGE_PLAN if plan else {})}.items():
        (stage / name).write_bytes(data)
    for path, data in TEMPS.items() if temps else ():
        folder = ih.Card(root).find(path.rsplit("/", 1)[0])
        (folder / path.rsplit("/", 1)[1]).write_bytes(data)


def put_release(root: Path, patches: dict[str, bytes], known: bytes = b"") -> str:
    """The release folder on the card, holding these patches (any before it replaced). Returns its id."""
    rel = root / REL
    if rel.exists():
        shutil.rmtree(rel)
    (rel / "nxc").mkdir(parents=True)
    shutil.copyfile(NEX, rel / "INSTALL.NEX")
    for path, data in patches.items():
        (rel / "nxc" / path).parent.mkdir(parents=True, exist_ok=True)
        (rel / "nxc" / path).write_bytes(data)
    return write_lists(rel, known=known)


def known_lines(patches: dict[str, bytes]) -> bytes:
    """KNOWN.TXT's lines for the patches of an earlier release, and the nxc folder's README."""
    out = [make_release.list_line("nxc/" + p, d) for p, d in sorted(patches.items())]
    return b"".join(out)


def add_mine(root: Path) -> None:
    for path, data in MINE.items():
        host = root.joinpath(*path.split("/"))
        host.parent.mkdir(parents=True, exist_ok=True)
        host.write_bytes(data)


def card_tree(root: Path) -> dict:
    return ih.Card(root).tree(skip=REL)


@unittest.skipUnless(HAVE_ALL, "needs sjasmplus and the z80 package")
class Jobs(unittest.TestCase):
    nex = symbols = None

    @classmethod
    def setUpClass(cls):
        cls.nex, cls.symbols = ih.assemble()

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR"))
        self.base = Path(self.dir.name)

    def tearDown(self):
        self.dir.cleanup()

    def run_nex(self, root: Path, keys, attrs=None, quit=False, **kw) -> ih.InstallMachine:
        machine = ih.InstallMachine(self.nex, self.symbols, ih.Card(root, attrs), keys=list(keys), **kw).run()
        self.assertEqual(machine.clean(), [])
        if not quit:
            self.assertIn("Press any key or button to restart", " ".join(machine.text().split()))
        return machine

    def copy(self, root: Path, name: str) -> Path:
        other = self.base / name
        if other.exists():
            shutil.rmtree(other)
        shutil.copytree(root, other)
        return other

    def stock(self, name: str) -> Path:
        """A stock card (with c:/tmp, as NextZXOS v2.09's has) and release A's folder on it."""
        root = self.base / name
        make_card(root, CFG, release=False)
        (root / "TMP").mkdir()
        put_release(root, PATCHES_A)
        return root

    def installed_a(self, name: str) -> Path:
        """A stock card with release A installed by INSTALL.NEX, the patches copied, and the player's files added."""
        root = self.stock(name)
        self.run_nex(root, ["1", "y", "enter"])
        add_mine(root)
        return root

    def to_b(self, root: Path) -> str:
        return put_release(root, PATCHES_B, known=known_lines(PATCHES_A))

    def check_mine(self, root: Path) -> None:
        for path, data in MINE.items():
            self.assertEqual(root.joinpath(*path.split("/")).read_bytes(), data, path)

    def record(self, root: Path) -> bytes:
        return (root / "nxc" / "INSTALLED.TXT").read_bytes()

    def b_record(self, rid: str, root: Path) -> bytes:
        """The record UPDATE leaves: every file of release B, as RELEASE.TXT lists them."""
        lines = (root / REL / "RELEASE.TXT").read_bytes().split(b"\r\n", 1)[1]
        return b"NXC installed %s\r\n" % rid.encode() + lines

    # ---- UPDATE

    def update_both(self, root: Path) -> tuple[ih.InstallMachine, dict]:
        """UPDATE on the card, and setup_card.py --update on a copy of it from the same release folder: the same
        result."""
        other = self.copy(root, root.name + "-py")
        machine = self.run_nex(root, ["2", "enter"])
        summary = setup_card.update(str(other), str(root / REL), say=lambda s: None)
        self.assertEqual(card_tree(root), card_tree(other))
        return machine, summary

    def check_b(self, root: Path, rid: str, machine: ih.InstallMachine, summary: dict) -> None:
        nxc = root / "nxc"
        for path, data in PATCHES_B.items():
            self.assertEqual((nxc / path).read_bytes(), data, path)
        for gone in ("Simpsons (1991)(Ocean)/Level 1.nxc", "Simpsons (1991)(Ocean)/Level 1.nfo",
                     "Simpsons (1991)(Ocean)/Level 2.nxc", "Old Game (1984)(X)/Old Game.nxc",
                     "Old Game (1984)(X)/Old Game.nfo", "Renamed (1987)(W)/Old Name.nxc"):
            self.assertFalse((nxc / gone).exists(), gone)
        self.assertTrue((nxc / "Old Game (1984)(X)").is_dir())     # the player's snapshot is still in it
        self.check_mine(root)
        self.assertEqual(self.record(root), self.b_record(rid, root))
        self.assertEqual(summary, {"new": 1, "updated": 3, "removed": 1, "left alone": len(MINE)})   # (_games: none)
        self.assertEqual((nxc / "NEWS.TXT").read_bytes(), NEWS_B)
        text = flat(machine)
        for said in ("New games: 1", "Updated games: 3", "Removed games: 1", "Left alone, not nxc's: %d" % len(MINE)):
            self.assertIn(said, text)

    def test_update(self):
        root = self.installed_a("a")
        rid = self.to_b(root)
        machine, summary = self.update_both(root)
        self.check_b(root, rid, machine, summary)
        self.assertEqual(machine.result("Record"), "updated")

    def test_update_refuses_missing_or_short_release_file_before_changes(self):
        for fault in ("missing", "short", "same-length damage"):
            with self.subTest(fault=fault):
                root = self.installed_a(fault)
                self.to_b(root)
                path = "New Game (1988)(V)/New Game.nxc"
                source = root / REL / "nxc" / path
                if fault == "missing":
                    source.unlink()
                elif fault == "short":
                    source.write_bytes(b"x")
                else:
                    source.write_bytes(b"x" * source.stat().st_size)
                before = card_tree(root)
                machine = self.run_nex(root, ["2", "enter"])
                self.assertEqual(card_tree(root), before)
                self.assertIn("Checking release file", flat(machine))
                self.assertIn("New Game.nxc", flat(machine))
                with self.assertRaisesRegex(setup_card.Refused, "New Game.nxc"):
                    setup_card.update(str(root), source=str(root / REL), say=lambda s: None)
                self.assertEqual(card_tree(root), before)

    def test_same_length_local_edits_survive_update_and_remove(self):
        for keys in (["2", "enter"], ["3", "y", "y", "enter"]):
            with self.subTest(job=keys[0]):
                root = self.installed_a("local" + keys[0])
                self.to_b(root)
                for name in ("Renamed (1987)(W)/Old Name.nxc", "Changed (1986)(Z)/Changed.nxc"):
                    path = root / "nxc" / name
                    path.write_bytes(b"!" * path.stat().st_size)
                self.run_nex(root, keys)
                for name in ("Renamed (1987)(W)/Old Name.nxc", "Changed (1986)(Z)/Changed.nxc"):
                    data = (root / "nxc" / name).read_bytes()
                    self.assertTrue(data and set(data) == {33})
                    if keys[0] == "2":
                        self.assertNotIn(name.encode(), self.record(root))

    def test_stat_error_keeps_old_record_for_retry(self):
        root = self.installed_a("read-error")
        self.to_b(root)
        record = self.record(root)
        self.run_nex(root, ["2", "enter"],
                     fail=lambda f, name: 6 if f == 0xac and name == "Old Name.nxc" else None)
        self.assertEqual(self.record(root), record)
        self.assertTrue((root / "nxc/Renamed (1987)(W)/Old Name.nxc").exists())
        self.run_nex(root, ["2", "enter"])
        self.assertFalse((root / "nxc/Renamed (1987)(W)/Old Name.nxc").exists())

    def test_fresh_install_checks_payload_and_room_before_changes(self):
        for fault in ("bad patch", "clip too large"):
            with self.subTest(fault=fault):
                root = self.stock(fault)
                patch = next(iter(PATCHES_A))
                if fault == "bad patch":
                    path = root / REL / "nxc" / patch
                    path.write_bytes(b"x" * path.stat().st_size)
                    blocks = 100000
                else:
                    put_release(root, {**PATCHES_A, "_games/SHOW/A/10000000.PAK": bytes(196608)})
                    blocks = 300
                before = card_tree(root)
                m = self.run_nex(root, ["1", "y", "enter"], free_blocks=blocks)
                self.assertEqual(wrote(m), [])
                self.assertEqual(card_tree(root), before)

    def test_install_checks_both_cards_before_copying(self):
        for small in ("C", "E"):
            boot = self.stock("boot" + small)
            library = self.base / ("games" + small)
            library.mkdir()
            before = card_tree(boot), card_tree(library)
            blocks = {(ord(d) - ord("A")) * 8 + 1: (255 if d == small else 10000) for d in ("C", "E")}
            m = ih.InstallMachine(self.nex, self.symbols, ih.Card(boot, drives={"E": library}),
                                  keys=["5", "1", "y", "enter"], free_blocks=blocks).run()
            self.assertIn("nearly full", flat(m))
            self.assertEqual(wrote(m), [])
            self.assertEqual((card_tree(boot), card_tree(library)), before)

    def test_256_clips_install_and_repeat(self):
        root = self.stock("clip-count")
        clips = {"_games/SHOW/A/%08X.PAK" % i: bytes([i]) for i in range(256)}
        put_release(root, {**PATCHES_A, **clips})
        self.run_nex(root, ["1", "y", "enter"])
        self.assertEqual({p.relative_to(root / "nxc").as_posix(): p.read_bytes()
                          for p in (root / "nxc").rglob("*.PAK")}, clips)
        self.assertEqual(wrote(self.run_nex(root, ["2", "enter"])), [])

    MANY = 520

    def many(self, changed: int = 0) -> dict[str, bytes]:
        """More than INSTALL.NEX's tables held until 2026-12-28 (2,048 files, 512 folders): 520 games of four files."""
        return {"Game %04d (1986)(H)/Game %04d.%s" % (i, i, kind): b"%s %d%s" % (kind.encode(), i, b" new" * (i < changed))
                for i in range(self.MANY) for kind in ("nxc", "nfo", "nxcr", "nxb")}

    def many_card(self) -> Path:
        root = self.base / "many"
        make_card(root, CFG, release=False)
        put_release(root, self.many())
        return root

    def many_to_update(self) -> Path:
        """That release installed, and the next beside it: ten games changed, one gone, one new."""
        root = self.many_card()
        setup_card.setup(str(root), source=str(root / REL), say=lambda s: None, patches=True)
        b = {k: v for k, v in self.many(10).items() if not k.startswith("Game %04d" % (self.MANY - 1))}
        put_release(root, dict(b, **{"New (1988)(V)/New.nxc": b"new"}), known=known_lines(self.many()))
        return root

    def test_thousands_of_files_installed(self):
        root = self.many_card()
        other = self.copy(root, "many-py")
        self.run_nex(root, ["1", "y", "enter"])
        setup_card.setup(str(other), source=str(other / REL), say=lambda s: None, patches=True)
        self.assertEqual(card_tree(root), card_tree(other))

    def test_thousands_of_files_updated(self):
        machine, summary = self.update_both(self.many_to_update())
        self.assertEqual((summary["new"], summary["updated"], summary["removed"]), (1, 10, 1))
        self.assertIn("Updated games: 10", flat(machine))

    def test_too_little_memory_changes_nothing(self):
        """However far it gets before NextZXOS has no more pages, it says so, and the card is as it was."""
        root = self.many_to_update()
        before = card_tree(root)
        for pages in (24, 34, 44, 50):
            with self.subTest(pages=pages):
                machine = self.run_nex(root, ["2", "enter"], pages=pages)
                self.assertIn("not enough free memory", flat(machine))
                self.assertNotIn("Updated games", flat(machine))
                self.assertEqual(card_tree(root), before)

    def test_thousands_of_files_removed(self):
        """The card's files are listed twice, the first time to see that the memory does; the counts are the second's."""
        machine = self.remove_both(self.many_to_update(), True)
        self.assertIn("Room to list them", flat(machine))
        self.assertIn("Games removed: %d Left alone, not nxc's: 0" % self.MANY, flat(machine))

    def test_too_little_memory_removes_nothing(self):
        """REMOVE with the patches too: the card's files are listed before the first is deleted."""
        root = self.many_to_update()
        for name in ("_games/favs.txt", "_games/recent.txt", "_cache/1.nex"):
            (root / "nxc" / name).parent.mkdir(exist_ok=True)
            (root / "nxc" / name).write_bytes(b"the player's")
        before = card_tree(root)
        for pages in (50, 60, 64, 68):
            with self.subTest(pages=pages):
                machine = self.run_nex(root, ["3", "y", "y", "enter"], pages=pages)
                self.assertIn("not enough free memory", flat(machine))
                self.assertEqual(card_tree(root), before)

    def test_update_reports_path_if_an_installed_file_cannot_be_removed(self):
        root = self.installed_a("locked")
        self.to_b(root)
        machine = self.run_nex(root, ["2", "enter"], fail=lambda f, name:
                               24 if f == 0xAD and name == "Old Name.nxc" else None)
        output = "".join(flat(machine).lower().split())
        self.assertIn("removingc:/nxc/renamed(1987)(w)/oldname.nxc", output)

    def test_update_checks_changed_clips_before_removing_old_patches(self):
        root = self.installed_a("clip")
        clip = "_games/SHOW/A/12ABCD34.PAK"
        put_release(root, {**PATCHES_B, clip: b"new clip"}, known=known_lines(PATCHES_A))
        (root / REL / "nxc" / clip).unlink()
        before = card_tree(root)
        machine = self.run_nex(root, ["2", "enter"])
        self.assertIn("C:/NXC-IN~1/nxc/" + clip, "".join(flat(machine).split()))
        self.assertEqual(card_tree(root), before)
        with self.assertRaisesRegex(setup_card.Refused, "12ABCD34.PAK"):
            setup_card.update(str(root), source=str(root / REL), say=lambda s: None)
        self.assertEqual(card_tree(root), before)

    def test_secondary_library_install_update_remove(self):
        boot = self.stock("boot")
        library = self.base / "games"
        library.mkdir()
        def job(keys):
            card = ih.Card(boot, drives={"E": library})
            machine = ih.InstallMachine(self.nex, self.symbols, card, keys=keys).run()
            self.assertEqual(machine.clean(), [])
            return machine
        job(["5", "1", "y", "enter"])
        self.assertEqual((library / "nxc" / next(iter(PATCHES_A))).read_bytes(),
                         next(iter(PATCHES_A.values())))
        self.assertTrue(ih.Card(boot).find("C:/dot/NXCLOAD").is_file())
        self.assertEqual(list((boot / "nxc").iterdir()), [])
        self.assertFalse((library / "dot").exists())
        self.assertEqual(ih.Card(boot).find("c:/nextzxos/NXCLIB.DRV").read_bytes(),
                         b"E" + ih.Card(library).find("c:/NXCLIB.ID").read_bytes())
        wrong = self.base / "other-card"
        (wrong / "nxc").mkdir(parents=True)
        (wrong / "NXCLIB.ID").write_bytes(b"other-id")
        before = card_tree(boot), card_tree(wrong)
        for key in ("1", "2", "3"):
            card = ih.Card(boot, drives={"E": wrong})
            keys = [key, "y", "y", "enter"] if key == "3" else [key, "enter"]
            m = ih.InstallMachine(self.nex, self.symbols, card, keys=keys).run()
            self.assertEqual(wrote(m), [])
            self.assertEqual((card_tree(boot), card_tree(wrong)), before)
        # The fallback name covers a power cut between the preference file's renames.
        cfg = ih.Card(boot).find("c:/nextzxos/NXCLIB.DRV")
        cfg.rename(cfg.with_suffix(".OLD"))
        self.to_b(boot)
        job(["2", "enter"])
        for name, data in PATCHES_B.items():
            self.assertEqual((library / "nxc" / name).read_bytes(), data)
        stage = boot / "nxcupd"
        stage.mkdir(exist_ok=True)
        pending = stage / "PLAN.TXT"
        pending.write_bytes(b"staged")
        before = card_tree(boot), card_tree(library)
        job(["5", "1", "enter"])
        self.assertEqual((card_tree(boot), card_tree(library)), before)
        pending.unlink()
        personal = library / "nxc" / "personal.tap"
        personal.write_bytes(b"mine")
        job(["3", "y", "y", "enter"])
        self.assertIsNone(ih.Card(boot).find("c:/nextzxos/NXCLIB.DRV"))
        self.assertEqual(personal.read_bytes(), b"mine")
        self.assertFalse((library / "nxc" / next(iter(PATCHES_B))).exists())

    def test_one_letter_external_preference_needs_an_explicit_install(self):
        boot = self.stock("old-selector")
        library = self.base / "e"
        (library / "nxc").mkdir(parents=True)
        selector = ih.Card(boot).find("nextzxos") / "NXCLIB.DRV"
        selector.write_bytes(b"E")
        for key, keys in (("update", ["2", "enter"]), ("install", ["1", "y", "enter"])):
            card = ih.Card(boot, drives={"E": library})
            m = ih.InstallMachine(self.nex, self.symbols, card, keys=keys).run()
            self.assertEqual(m.clean(), [])
            if key == "update":
                self.assertEqual(wrote(m), [])
                self.assertIn("pair this library card", flat(m))
        self.assertEqual(selector.read_bytes(), b"E" + (library / "NXCLIB.ID").read_bytes())

    def test_release_folder_can_be_on_the_second_card(self):
        boot = self.stock("boot")
        library = self.base / "second"
        library.mkdir()
        (boot / REL).rename(library / REL)
        card = ih.Card(boot, drives={"D": library})
        machine = ih.InstallMachine(self.nex, self.symbols, card, cwd="D:/NXC-IN~1/",
                                    keys=["5", "1", "y", "enter"]).run()
        self.assertEqual(machine.clean(), [])
        self.assertEqual(card.find("c:/nextzxos/NXCLIB.DRV").read_bytes(), b"D" + (library / "NXCLIB.ID").read_bytes())
        for name, data in PATCHES_A.items():
            self.assertEqual((library / "nxc" / name).read_bytes(), data)

    def test_update_does_not_touch_boot_with_the_library_card_missing(self):
        boot = self.installed_a("boot")
        cfg = ih.Card(boot).find("c:/nextzxos")
        (cfg / "NXCLIB.DRV").write_bytes(b"E")
        self.to_b(boot)
        before = card_tree(boot)
        machine = self.run_nex(boot, ["2", "enter"])
        self.assertEqual(card_tree(boot), before)
        self.assertIn("Insert the NXC library card", flat(machine))

    def test_change_to_manifest_at_menu_invalidates_cached_list(self):
        root = self.installed_a("menu-change")
        self.to_b(root)
        checks = []
        def change_manifest(fn, name):
            if fn == 0xac and name == "RELEASE.TXT":
                checks.append(name)
                if len(checks) == 2:
                    (root / REL / name).write_bytes(b"damaged release")
        machine = self.run_nex(root, ["2", "enter"], fail=change_manifest)
        self.assertEqual(len(checks), 2)
        self.assertEqual(wrote(machine), [])
        self.assertIn("Stopped", flat(machine))

    def test_update_twice_is_the_same_as_once(self):
        root = self.installed_a("a")
        self.to_b(root)
        self.run_nex(root, ["2", "enter"])
        once = card_tree(root)
        machine = self.run_nex(root, ["2", "enter"])
        self.assertEqual(card_tree(root), once)
        self.assertEqual(wrote(machine), [])
        opened = [name.upper() for fn, name in machine.calls if fn == "0x9a"]
        for name in ("RELEASE.TXT", "INSTALLED.TXT", "BROWSER.CFG"):
            self.assertEqual(opened.count(name), 1, name)
        self.assertEqual(machine.calls.count(("0x89", "")), 1)
        self.assertIn("New games: 0", flat(machine))
        self.assertEqual(machine.result("Record"), "up to date")

    def test_update_a_card_the_first_install_nex_set_up(self):
        """No record: the patches INSTALL.NEX copied before records, told from the player's files by their CRCs."""
        root = self.installed_a("a")
        (root / "nxc" / "INSTALLED.TXT").unlink()
        rid = self.to_b(root)
        machine, summary = self.update_both(root)
        self.check_b(root, rid, machine, summary)
        self.assertEqual(machine.result("Record"), "made")

    def test_update_a_card_setup_card_set_up(self):
        """setup_card.py before records: the loader and the line; the patch folders copied by hand."""
        root = self.base / "a"
        make_card(root, CFG, release=False)
        (root / "TMP").mkdir()
        old = setup_card.SDCARD
        setup_card.setup(str(root), say=lambda s: None)
        self.assertEqual(old, setup_card.SDCARD)
        (root / "nxc" / "INSTALLED.TXT").unlink()
        for path, data in PATCHES_A.items():
            host = root / "nxc" / path
            host.parent.mkdir(parents=True, exist_ok=True)
            host.write_bytes(data)
        add_mine(root)
        rid = self.to_b(root)
        machine, summary = self.update_both(root)
        self.check_b(root, rid, machine, summary)

    def at_this_release_no_record(self, name: str) -> Path:
        """The owner's KS3 card: this release's patches put there before records, the player's files beside them, and
        KNOWN.TXT listing older versions of the same paths at other sizes, larger in their low byte than the card's
        (once read as a failure: "NextZXOS error" and a size byte, at the end of the scan)."""
        root = self.installed_a(name)
        (root / "nxc" / "INSTALLED.TXT").unlink()
        older = {"Same (1985)(Y)/Same.nxc": b"an older Same, longer than it is now",
                 "Changed (1986)(Z)/Changed.nxc": b"version zero, which was longer",
                 "Changed (1986)(Z)/Changed.nfo": b"an older nfo, longer than it is now"}
        put_release(root, PATCHES_A, known=known_lines(older))
        return root

    def test_update_a_card_at_this_release_with_no_record(self):
        root = self.at_this_release_no_record("a")
        rid = (root / REL / "RELEASE.TXT").read_bytes().split(b"\r\n")[0].split(b" ", 2)[2].decode()
        machine, summary = self.update_both(root)
        self.assertEqual(summary, {"new": 0, "updated": 0, "removed": 0, "left alone": len(MINE)})
        text = flat(machine)
        for said in ("New games: 0", "Updated games: 0", "Removed games: 0", "Left alone, not nxc's: %d" % len(MINE)):
            self.assertIn(said, text)
        self.assertEqual(self.record(root), self.b_record(rid, root))
        self.assertEqual(machine.result("Record"), "made")
        for path, data in PATCHES_A.items():
            self.assertEqual((root / "nxc" / path).read_bytes(), data)
        self.check_mine(root)
        once = card_tree(root)
        machine = self.run_nex(root, ["2", "enter"])
        self.assertEqual(card_tree(root), once)
        self.assertEqual(wrote(machine), [])

    def test_remove_a_card_at_this_release_with_no_record(self):
        for delete in (True, False):
            with self.subTest(delete=delete):
                root = self.at_this_release_no_record("r%d" % delete)
                machine = self.remove_both(root, delete)
                self.check_mine(root)
                if delete:
                    self.assertEqual(card_tree(root), self.stock_tree())
                    self.assertIn("Patch files deleted: 12", flat(machine))
                else:
                    for path, data in PATCHES_A.items():
                        self.assertEqual((root / "nxc" / path).read_bytes(), data)

    def loader_on(self, root: Path, data: bytes, recorded: bytes) -> None:
        """The card's c:/dot/NXCLOAD made data, and its record's line for it that of recorded."""
        ih.Card(root).find("dot/NXCLOAD").write_bytes(data)
        record = root / "nxc" / "INSTALLED.TXT"
        line = make_release.list_line("dot/NXCLOAD", recorded).rstrip(b"\r\n")
        record.write_bytes(b"\r\n".join(line if x.endswith(b" dot/NXCLOAD") else x
                                         for x in record.read_bytes().split(b"\r\n")))

    def check_loader_updated(self, root: Path, machine: ih.InstallMachine) -> None:
        """The release's loader on the card and in its record, and the done screen saying it was updated; UPDATE
        again then writes nothing and says it is up to date."""
        loader = (SDCARD / "dot" / "NEXCLASH").read_bytes()
        self.assertEqual(ih.Card(root).find("dot/NXCLOAD").read_bytes(), loader)
        self.assertIn(make_release.list_line("dot/NXCLOAD", loader), self.record(root))
        self.assertEqual(machine.result("dot/NXCLOAD"), "copied")
        self.assertIn("Loader: updated", flat(machine))
        again = self.run_nex(root, ["2", "enter"])
        self.assertEqual(wrote(again), [])
        self.assertIn("Loader: up to date", flat(again))

    def test_update_replaces_an_older_loader(self):
        """A card set up from a release with an older loader, its record saying so: UPDATE puts the release's loader
        on the card, records it, and says so."""
        root = self.installed_a("a")
        self.loader_on(root, OLD_LOADER, recorded=OLD_LOADER)
        machine, _ = self.update_both(root)
        self.check_loader_updated(root, machine)

    def test_update_brings_a_loader_copied_by_hand_to_the_release(self):
        """A loader copied onto the card by hand, so that it is not the one the record names: it is nxc's file all the
        same, and UPDATE brings it to the release's."""
        root = self.installed_a("a")
        self.loader_on(root, b"a newer loader, copied by hand", recorded=OLD_LOADER)
        machine, _ = self.update_both(root)
        self.check_loader_updated(root, machine)

    def test_update_says_the_loader_is_up_to_date(self):
        root = self.installed_a("a")
        machine = self.run_nex(root, ["2", "enter"])
        self.assertEqual(machine.result("dot/NXCLOAD"), "up to date")
        self.assertIn("Loader: up to date", flat(machine))

    def test_update_brings_the_launcher_to_the_release(self):
        """The launcher, c:/dot/NXC, as the loader: put on by INSTALL and recorded, an older one replaced by UPDATE,
        which says "Launcher: updated" and the next time "up to date"; a card without one gets it; REMOVE deletes it."""
        launcher = (SDCARD / "dot" / "NXC").read_bytes()
        root = self.installed_a("a")
        self.assertEqual(ih.Card(root).find("dot/NXC").read_bytes(), launcher)
        self.assertIn(make_release.list_line("dot/NXC", launcher), self.record(root))
        ih.Card(root).find("dot/NXC").write_bytes(b"an older launcher")
        machine, _ = self.update_both(root)
        self.assertEqual(machine.result("dot/NXC"), "copied")
        self.assertIn("Loader: up to date Launcher: updated", flat(machine))
        self.assertEqual(ih.Card(root).find("dot/NXC").read_bytes(), launcher)
        again = self.run_nex(root, ["2", "enter"])
        self.assertEqual(wrote(again), [])
        self.assertIn("Launcher: up to date", flat(again))
        ih.Card(root).find("dot/NXC").unlink()                  # (a card an earlier release set up)
        machine, _ = self.update_both(root)
        self.assertEqual(machine.result("dot/NXC"), "copied")
        machine = self.remove_both(root, False)
        self.assertEqual(machine.result("dot/NXC"), "deleted")
        self.assertIsNone(ih.Card(root).find("dot/NXC"))
        self.assertNotIn(b"dot/NXC", self.record(root))

    def test_the_launchers_cache_is_nxcs(self):
        """c:/nxc/LAUNCH.DAT, the launcher's: UPDATE leaves it, and counts it as no file of the player's; REMOVE with
        the patches deletes it, and then c:/nxc, as setup_card.py does."""
        root = self.installed_a("a")
        cache = root / "nxc" / "LAUNCH.DAT"
        cache.write_bytes(b"the launcher's cache")
        self.to_b(root)
        machine, summary = self.update_both(root)
        self.assertEqual(cache.read_bytes(), b"the launcher's cache")
        self.assertEqual(summary["left alone"], len(MINE))
        self.assertIn("Left alone, not nxc's: %d" % len(MINE), flat(machine))
        for name in MINE:                                       # (the player's files go elsewhere for the last part)
            root.joinpath(*name.split("/")).unlink()
        machine = self.remove_both(root, True)
        self.assertFalse(cache.exists())
        self.assertEqual(sorted(os.listdir(root / "nxc")), ["My Games", "Old Game (1984)(X)"])     # (emptied by hand)

    def old_names(self, root: Path) -> None:
        """The card as the releases before 26.12.03 left it: the loader as c:/dot/NEXCLASH, its record line so, and
        the NXC line and the main menu's item calling .nexclash."""
        card = ih.Card(root)
        loader = card.find("dot/NXCLOAD")
        loader.rename(loader.with_name("NEXCLASH"))
        record = root / "nxc" / "INSTALLED.TXT"
        record.write_bytes(record.read_bytes().replace(b" dot/NXCLOAD\r\n", b" dot/NEXCLASH\r\n"))
        for path, new, old in (("nextzxos/browser.cfg", b'.nxcload "|"', b'.nexclash "|"'),
                               ("nextzxos/enMenus.cfg", b".$ nxcload p$", b".$ nexclash p$")):
            f = card.find(path)
            data = f.read_bytes()
            self.assertIn(new, data)
            f.write_bytes(data.replace(new, old))

    def check_new_names(self, root: Path) -> None:
        card = ih.Card(root)
        self.assertIsNone(card.find("dot/NEXCLASH"))
        self.assertEqual(card.find("dot/NXCLOAD").read_bytes(), (SDCARD / "dot" / "NEXCLASH").read_bytes())
        self.assertEqual(card.find("nextzxos/browser.cfg").read_bytes(), setup_card.with_nxc_line(CFG))
        self.assertIn(setup_card.MENU_ITEM, card.find("nextzxos/enMenus.cfg").read_bytes())
        self.assertNotIn(b"nexclash p$", card.find("nextzxos/enMenus.cfg").read_bytes())
        self.assertNotIn(b" dot/NEXCLASH\r\n", self.record(root))
        self.assertIn(b" dot/NXCLOAD\r\n", self.record(root))

    def test_an_old_card_comes_out_right_after_one_update(self):
        """A card from before 26.12.03 (the loader as c:/dot/NEXCLASH, the NXC line and the menu item calling
        .nexclash): one UPDATE installs c:/dot/NXCLOAD and deletes c:/dot/NEXCLASH, puts in the new line and item,
        and records the new name only; the next UPDATE writes nothing. INSTALL over such a card, and REMOVE from one,
        each as setup_card.py does it."""
        root = self.installed_a("old")
        self.old_names(root)
        machine, _ = self.update_both(root)
        self.assertIn("Loader: updated", flat(machine))
        self.check_new_names(root)
        self.assertEqual(wrote(self.run_nex(root, ["2", "enter"])), [])
        root = self.installed_a("old-install")
        self.old_names(root)
        other = self.copy(root, root.name + "-py")
        self.run_nex(root, ["1", "y", "enter"])
        setup_card.setup(str(other), source=str(root / REL), patches=True, say=lambda s: None)
        self.assertEqual(card_tree(root), card_tree(other))
        self.check_new_names(root)
        for answer in (False, True):
            root = self.installed_a("old-remove-%s" % answer)
            self.old_names(root)
            self.remove_both(root, answer)
            self.assertIsNone(ih.Card(root).find("dot/NEXCLASH"))
            self.assertIsNone(ih.Card(root).find("dot/NXCLOAD"))
            if not answer:
                self.assertNotIn(b"NEXCLASH", self.record(root))

    def cache_on(self, root: Path) -> dict:
        """The loader's build cache, c:/nxc/_cache, as the loader leaves it: its index and a build's two files."""
        cache = root / "nxc" / "_cache"
        cache.mkdir()
        files = {"INDEX.DAT": b"the index", "1A2B3C4D.NEX": b"a build" * 100, "1A2B3C4D.KEY": b"its key"}
        for name, data in files.items():
            (cache / name).write_bytes(data)
        return files

    def test_the_loaders_build_cache(self):
        """c:/nxc/_cache is neither the record's nor the player's: the scans pass over it (never left alone, never a
        game); UPDATE leaves it when nothing changed and deletes it when the loader or a patch file changed; REMOVE
        deletes it with Y and with N. Each as setup_card.py does it."""
        root = self.installed_a("cache")
        files = self.cache_on(root)
        machine, summary = self.update_both(root)
        self.assertEqual(wrote(machine), [])
        self.assertEqual({p.name: p.read_bytes() for p in (root / "nxc" / "_cache").iterdir()}, files)
        self.assertIn("Left alone, not nxc's: %d" % summary["left alone"], flat(machine))
        self.assertEqual(summary["left alone"], len(MINE))                  # (the player's, not the cache's)
        self.loader_on(root, OLD_LOADER, recorded=OLD_LOADER)           # the loader changed: the cache goes
        machine, _ = self.update_both(root)
        self.assertIsNone(ih.Card(root).find("nxc/_cache"))
        self.assertEqual(machine.result("Build cache"), "deleted")
        self.cache_on(root)
        put_release(root, PATCHES_B, known=known_lines(PATCHES_A))     # patch files changed: the cache goes
        self.update_both(root)
        self.assertIsNone(ih.Card(root).find("nxc/_cache"))
        for answer in (False, True):
            root = self.installed_a("cache-remove-%s" % answer)
            self.cache_on(root)
            machine = self.remove_both(root, answer)
            self.assertIsNone(ih.Card(root).find("nxc/_cache"))
            self.assertEqual(machine.result("Build cache"), "deleted")

    def test_the_launchers_clips(self):
        """c:/nxc/_games/SHOW.IDX and SHOW/L/NAME.PAK, the launcher's gameplay clips (a file a game), are nxc's own as
        the loader is: INSTALL copies them with or without the patches, making their folders, and records them;
        UPDATE copies only the changed ones and deletes one the release no longer has and its folder, left empty,
        saying "Clips: updated" (and "up to date" the next time, writing nothing); REMOVE deletes them and their
        folders whether the patches go or not, but a folder holding a file of the player's. Each as setup_card.py."""
        clips_a = {"_games/SHOW.IDX": b"index a", "_games/SHOW/0/1234ABCD.PAK": b"game 3",
                   "_games/SHOW/A/0000000A.PAK": b"game a", "_games/SHOW/D/0000000D.PAK": b"game d"}
        clips_b = {"_games/SHOW.IDX": b"index b, longer", "_games/SHOW/0/1234ABCD.PAK": b"game 3",
                   "_games/SHOW/A/0000000A.PAK": b"game a, changed", "_games/SHOW/G/0000000G.PAK": b"game g"}
        for answer in ("y", "n"):
            with self.subTest(answer=answer):
                root = self.stock("i" + answer)
                put_release(root, {**PATCHES_A, **clips_a})
                other = self.copy(root, root.name + "-py")
                self.run_nex(root, ["1", answer, "enter"])
                setup_card.setup(str(other), source=str(root / REL), patches=answer == "y", say=lambda s: None)
                self.assertEqual(card_tree(root), card_tree(other))
                for path, data in clips_a.items():
                    self.assertEqual((ih.Card(root).find("nxc/" + path)).read_bytes(), data)
                    self.assertIn(make_release.list_line("nxc/" + path, data), self.record(root))
        root = self.base / "iy"
        put_release(root, {**PATCHES_B, **clips_b}, known=known_lines(PATCHES_A))
        machine, _ = self.update_both(root)
        self.assertIn("Clips: updated", flat(machine))
        self.assertIsNone(ih.Card(root).find("nxc/_games/SHOW/D"))
        self.assertEqual(ih.Card(root).find("nxc/_games/SHOW/G/0000000G.PAK").read_bytes(), b"game g")
        copied = [c for c in wrote(machine) if c[0] == "0x9a+w" and c[1].upper().endswith((".PAK", ".IDX"))]
        self.assertEqual(sorted(c[1].upper() for c in copied), ["0000000A.PAK", "0000000G.PAK", "SHOW.IDX"])
        again = self.run_nex(root, ["2", "enter"])
        self.assertEqual(wrote(again), [])
        self.assertIn("Clips: up to date", flat(again))
        self.assertIn("Left alone, not nxc's: 0", flat(again))
        self.assertEqual([c for c in again.calls if c[0] == "0x9a" and str(c[1]).upper().endswith(".PAK")], [])
        # (the record has them as the release does, at the card's sizes: not read, so the step takes no time)
        mine = ih.Card(root).find("nxc/_games/SHOW/A") / "MINE.TXT"
        mine.write_bytes(b"the player's")
        machine = self.remove_both(root, False)
        self.assertEqual(machine.result("Clips"), "deleted")
        self.assertEqual([p.name for p in ih.Card(root).find("nxc/_games/SHOW").iterdir()], ["A"])
        self.assertEqual([p.name for p in ih.Card(root).find("nxc/_games/SHOW/A").iterdir()], ["MINE.TXT"])
        self.assertNotIn(b"SHOW", self.record(root))
        root = self.base / "in"
        self.remove_both(root, True)
        self.assertIsNone(ih.Card(root).find("nxc/_games/SHOW.IDX"))
        self.assertIsNone(ih.Card(root).find("nxc/_games/SHOW"))

    def test_clip_folders_missing_on_the_card(self):
        """The Clips step makes a clip file's folders where they are not there, looking at them again only when a
        file's folder is not the one before's: with SHOW/W gone from the card before UPDATE, with the whole of SHOW
        gone, and on a stock card with no c:/nxc/_games at all (INSTALL without the patches), every clip file is
        copied and the card is setup_card.py's, file for file."""
        clips_a = {"_games/SHOW.IDX": b"index a", "_games/SHOW/0/1234ABCD.PAK": b"game 3",
                   "_games/SHOW/A/0000000A.PAK": b"game a", "_games/SHOW/A/0000001A.PAK": b"game a2",
                   "_games/SHOW/D/0000000D.PAK": b"game d", "_games/SHOW/W/0000000W.PAK": b"game w",
                   "_games/SHOW/W/0000001W.PAK": b"game w2", "_games/SHOW/Y/0000000Y.PAK": b"game y"}
        clips_b = dict(clips_a, **{"_games/SHOW.IDX": b"index b, longer", "_games/SHOW/A/0000000A.PAK": b"game a, b",
                                   "_games/SHOW/W/0000001W.PAK": b"game w2, b", "_games/SHOW/W/0000002W.PAK": b"w3",
                                   "_games/SHOW/Y/0000001Y.PAK": b"game y2"})
        root = self.stock("nogames")
        put_release(root, {**PATCHES_A, **clips_a})
        self.assertIsNone(ih.Card(root).find("nxc/_games"))
        other = self.copy(root, "nogames-py")
        self.run_nex(root, ["1", "n", "enter"])
        setup_card.setup(str(other), source=str(root / REL), patches=False, say=lambda s: None)
        self.assertEqual(card_tree(root), card_tree(other))
        for path, data in clips_a.items():
            self.assertEqual(ih.Card(root).find("nxc/" + path).read_bytes(), data, path)
        for gone in ("nxc/_games/SHOW/W", "nxc/_games/SHOW"):
            with self.subTest(gone=gone):
                root = self.stock("gone-" + gone.rsplit("/", 1)[1])
                put_release(root, {**PATCHES_A, **clips_a})
                self.run_nex(root, ["1", "y", "enter"])
                shutil.rmtree(ih.Card(root).find(gone))
                put_release(root, {**PATCHES_B, **clips_b}, known=known_lines(PATCHES_A))
                machine, _ = self.update_both(root)
                for path, data in clips_b.items():
                    self.assertEqual(ih.Card(root).find("nxc/" + path).read_bytes(), data, path)

    def test_a_file_of_the_players_where_a_new_patch_goes_is_left_alone(self):
        root = self.installed_a("a")
        rid = self.to_b(root)
        clash = root / "nxc" / "New Game (1988)(V)" / "New Game.nfo"
        clash.parent.mkdir()
        clash.write_bytes(b"the player's own file of that name")
        machine, summary = self.update_both(root)
        self.assertEqual(clash.read_bytes(), b"the player's own file of that name")
        self.assertNotIn(b"New Game.nfo", self.record(root))
        self.assertEqual(summary["left alone"], len(MINE) + 1)

    def test_a_changed_file_of_nxcs_that_the_player_edited_is_left_alone(self):
        """The record says what nxc put there and its size: a file of that name and another size is the player's."""
        root = self.installed_a("a")
        self.to_b(root)
        edited = root / "nxc" / "Changed (1986)(Z)" / "Changed.nxc"
        edited.write_bytes(b"the player edited this")
        self.update_both(root)
        self.assertEqual(edited.read_bytes(), b"the player edited this")

    def test_update_refusals_change_nothing(self):
        def no_list(root):
            (root / REL / "RELEASE.TXT").unlink()

        def not_installed(root):
            (root / "DOT" / "NXCLOAD").unlink()

        cases = [
            ("no RELEASE.TXT", no_list, {}, "RELEASE.TXT is missing"),
            ("nxc not on the card", not_installed, {}, "Choose INSTALL first"),
            ("the card is full", None, {"free_blocks": 100}, "nearly full"),
        ]
        for name, prepare, kw, message in cases:
            with self.subTest(name):
                root = self.installed_a(name.replace(" ", "_"))
                self.to_b(root)
                if prepare:
                    prepare(root)
                before = ih.Card(root).tree()
                machine = self.run_nex(root, ["2", "enter"], **kw)
                self.assertIn("Stopped. Nothing was changed.", machine.text())
                self.assertIn(message, flat(machine))
                self.assertEqual(ih.Card(root).tree(), before)
                self.assertEqual(wrote(machine), [])

    # ---- REMOVE

    def remove_both(self, root: Path, delete: bool) -> ih.InstallMachine:
        other = self.copy(root, root.name + "-py")
        machine = self.run_nex(root, ["3", "y", "y" if delete else "n", "enter"])
        setup_card.remove(str(other), str(root / REL), delete_patches=delete, say=lambda s: None)
        self.assertEqual(card_tree(root), card_tree(other))
        return machine

    def stock_tree(self) -> dict:
        root = self.stock("stock")
        add_mine(root)
        return card_tree(root)

    def test_remove_with_the_patches(self):
        root = self.installed_a("a")
        machine = self.remove_both(root, True)
        self.assertEqual(card_tree(root), self.stock_tree())       # a stock card, and the player's files
        self.check_mine(root)
        self.assertIn("Patch files deleted: 12", flat(machine))
        self.assertIn("Left alone, not nxc's: %d" % len(MINE), flat(machine))
        self.assertEqual(machine.result("NXC line"), "taken out")
        self.assertEqual(machine.result("dot/NXCLOAD"), "deleted")
        self.assertEqual(machine.result("browser.cfg backup"), "deleted")

    LISTS = {"nxc/_games/FAVS.TXT": b"NXC favourites 1\r\n", "nxc/_games/recent.txt": b"NXC recent 1\r\nview 2\r\n",
             "nxc/_games/FAVS.NEW": b"NXC favourites 1\r\n", "nxc/_games/RECENT.NEW": b""}

    def test_the_launchers_lists(self):
        """The launcher's favourites and recently played, with their .NEW (any case): UPDATE passes over them and
        leaves them as they are (not counted as the player's); REMOVE deletes them, the patches kept or not, as
        setup_card.py does."""
        root = self.installed_a("lists")
        add_mine(root)
        for path, data in self.LISTS.items():
            root.joinpath(*path.split("/")).write_bytes(data)
        self.to_b(root)
        machine, summary = self.update_both(root)
        for path, data in self.LISTS.items():
            self.assertEqual(root.joinpath(*path.split("/")).read_bytes(), data, path)
        self.assertEqual(summary["left alone"], len(MINE))
        self.assertIn("Left alone, not nxc's: %d" % len(MINE), flat(machine))
        for delete in (True, False):
            with self.subTest(delete=delete):
                card = self.copy(root, "lists%d" % delete)
                machine = self.remove_both(card, delete)
                for path in self.LISTS:
                    self.assertIsNone(ih.Card(card).find(path), path)
                if delete:
                    self.assertIn("Left alone, not nxc's: %d" % len(MINE), flat(machine))
                    self.assertTrue((card / "nxc" / "notes.txt").exists())
                    self.assertIsNone(ih.Card(card).find("nxc/_games"))

    def test_remove_keeping_the_patches(self):
        root = self.installed_a("a")
        self.remove_both(root, False)
        self.assertEqual(ih.Card(root).find("nextzxos/browser.cfg").read_bytes(), CFG)
        self.assertIsNone(ih.Card(root).find("dot/NXCLOAD"))
        self.assertIsNone(ih.Card(root).find("nextzxos/NXCHAND.BAS"))
        self.assertIsNone(ih.Card(root).find("nextzxos/browser.cfg.bak-pre-nxc"))
        for path, data in PATCHES_A.items():
            self.assertEqual((root / "nxc" / path).read_bytes(), data)
        self.check_mine(root)
        record = self.record(root)
        self.assertNotIn(b"NXCLOAD", record)
        self.assertNotIn(b"NXCHAND", record)
        self.assertIn(b"nxc/Same (1985)(Y)/Same.nxc", record)

    def test_remove_twice_is_the_same_as_once(self):
        for delete in (True, False):
            with self.subTest(delete=delete):
                root = self.installed_a("twice%d" % delete)
                self.run_nex(root, ["3", "y", "y" if delete else "n", "enter"])
                once = card_tree(root)
                machine = self.run_nex(root, ["3", "y", "y" if delete else "n", "enter"])
                self.assertEqual(card_tree(root), once)
                self.assertEqual(wrote(machine), [])

    def test_remove_a_card_with_no_record(self):
        root = self.installed_a("a")
        (root / "nxc" / "INSTALLED.TXT").unlink()
        self.remove_both(root, True)
        self.assertEqual(card_tree(root), self.stock_tree())

    def test_remove_keeps_a_backup_that_is_not_browser_cfg_now(self):
        root = self.installed_a("a")
        backup = ih.Card(root).find("nextzxos/browser.cfg.bak-pre-nxc")
        backup.write_bytes(b"an older browser.cfg")
        machine = self.remove_both(root, True)
        self.assertEqual(machine.result("browser.cfg backup"), "kept")
        self.assertEqual(backup.read_bytes(), b"an older browser.cfg")

    def test_remove_refuses_without_browser_cfg(self):
        root = self.installed_a("a")
        ih.Card(root).find("nextzxos/browser.cfg").unlink()
        before = ih.Card(root).tree()
        machine = self.run_nex(root, ["3", "y", "y", "enter"])
        self.assertIn("Stopped. Nothing was changed.", machine.text())
        self.assertEqual(ih.Card(root).tree(), before)
        self.assertEqual(wrote(machine), [])

    def test_remove_then_install_again(self):
        root = self.installed_a("a")
        self.run_nex(root, ["3", "y", "y", "enter"])
        self.run_nex(root, ["1", "y", "enter"])
        for path, data in PATCHES_A.items():
            self.assertEqual((root / "nxc" / path).read_bytes(), data)
        self.assertIn(setup_card.NXC_LINE, ih.Card(root).find("nextzxos/browser.cfg").read_bytes())

    def test_a_record_longer_than_a_page(self):
        """More files than the record's 8K page holds, and as many in the lists: INSTALL, UPDATE, REMOVE."""
        many = {"Game %03d (1985)(Some Publisher of Games)/Game %03d (1985)(Some Publisher of Games)%s" % (i, i, ext):
                b"patch %d" % i for i in range(90) for ext in (".nxc", ".nfo")}
        root = self.base / "a"
        make_card(root, CFG, release=False)
        (root / "TMP").mkdir()
        put_release(root, many)
        other = self.copy(root, "a-installed-py")
        self.run_nex(root, ["1", "y", "enter"])
        setup_card.setup(str(other), source=str(root / REL), patches=True, say=lambda s: None)
        self.assertGreater(len(self.record(root)), 2 * 8192)
        self.assertEqual(card_tree(root), card_tree(other))
        fewer = {k: v for k, v in many.items() if not k.startswith("Game 05")}
        put_release(root, fewer, known=known_lines(many))
        self.update_both(root)
        self.assertEqual(self.record(root), self.b_record(self.record(root).split(b" ", 2)[2].split(b"\r\n")[0].decode(),
                                                          root))
        self.remove_both(root, True)
        self.assertFalse((root / "nxc").exists())

    def test_a_patch_bigger_than_the_copy_pool(self):
        """A file is read 128K at a time before it is written: one of 300K, and one of exactly 128K."""
        rng = __import__("random").Random(1)
        big = {"Big (1990)(X)/Big.nxc": bytes(rng.randrange(256) for _ in range(300_000)),
               "Big (1990)(X)/Big.nfo": b"nfo", "Even (1991)(Y)/Even.nxc": bytes(rng.randrange(256) for _ in range(131072))}
        root = self.base / "a"
        make_card(root, CFG, release=False)
        put_release(root, big)
        other = self.copy(root, "a-installed-py")
        self.run_nex(root, ["1", "y", "enter"])
        setup_card.setup(str(other), source=str(root / REL), patches=True, say=lambda s: None)
        self.assertEqual(card_tree(root), card_tree(other))
        for path, data in big.items():
            self.assertEqual((root / "nxc" / path).read_bytes(), data)

    # ---- what an update over Wi-Fi left: c:/nxcupd and the temporary names

    def check_dropped(self, root: Path, machine: ih.InstallMachine, plan: bool) -> None:
        """c:/nxcupd as INSTALL and UPDATE leave it, every temporary name gone, and the order: PLAN.TXT deleted first,
        before anything else changes, and DONE.TXT last of c:/nxcupd's, before the temporary names."""
        self.assertEqual({p.name: p.read_bytes() for p in (root / "nxcupd").iterdir()}, STAGE_KEPT)
        for path in TEMPS:
            self.assertIsNone(ih.Card(root).find(path), path)
        self.assertEqual(machine.result("Wi-Fi update"), "deleted")
        dropped = len(STAGE_DROPPED) + plan
        first = wrote(machine)[:dropped + len(TEMPS)]
        self.assertEqual({c[0] for c in first}, {"0xad"})
        names = [c[1] for c in first]
        if plan:
            self.assertEqual(names[0], "PLAN.TXT")
        self.assertEqual(sorted(n.upper() for n in names[:dropped]),
                         sorted(n.upper() for n in {**STAGE_DROPPED, **(STAGE_PLAN if plan else {})}))
        self.assertEqual(names[dropped - 1], "DONE.TXT")
        self.assertEqual(names[dropped:], [p.rsplit("/", 1)[1] for p in TEMPS])

    def test_install_and_update_drop_an_update_over_wifi_not_finished(self):
        """An offline update supersedes one over Wi-Fi not finished: INSTALL (Y or N) and UPDATE, as their first change,
        delete its plan, then every .OBJ, .PRT and .STG, PLAN.NEW, FILES.TXT and KNOWN.TXT, and DONE.TXT last, keeping
        STATE.TXT, U1.TXT and the rest; and the swaps' temporary names. With PLAN.TXT (an update cut short after its
        commit) and without (one cut before it, or a clean-up cut short). Each as setup_card.py does it; run again,
        nothing is written."""
        for job, keys in (("install-y", ["1", "y", "enter"]), ("install-n", ["1", "n", "enter"]),
                          ("update", ["2", "enter"])):
            for plan in (True, False):
                with self.subTest(job=job, plan=plan):
                    root = self.installed_a("%s-%d" % (job, plan))
                    self.to_b(root)
                    put_stage(root, plan=plan)
                    other = self.copy(root, root.name + "-py")
                    machine = self.run_nex(root, keys)
                    if job == "update":
                        setup_card.update(str(other), str(root / REL), say=lambda s: None)
                    else:
                        setup_card.setup(str(other), source=str(root / REL), patches=job == "install-y",
                                         say=lambda s: None)
                    self.assertEqual(card_tree(root), card_tree(other))
                    self.check_dropped(root, machine, plan)
                    again = self.run_nex(root, keys)
                    self.assertEqual(wrote(again), [])
                    self.assertIsNone(again.result("Wi-Fi update"))

    def test_the_temporary_names_alone(self):
        """No c:/nxcupd, and each temporary name on its own: UPDATE deletes it, as setup_card.py does. The launcher's
        window (c:/dot/NXC renamed NXC.OLD, NXC.NEW not yet NXC): UPDATE puts the launcher back from the zip and
        deletes both."""
        base = self.installed_a("temps")
        for path, data in TEMPS.items():
            with self.subTest(path=path):
                root = self.copy(base, "temp-" + path.replace("/", "-"))
                folder = ih.Card(root).find(path.rsplit("/", 1)[0])
                (folder / path.rsplit("/", 1)[1]).write_bytes(data)
                machine, _ = self.update_both(root)
                self.assertIsNone(ih.Card(root).find(path))
                self.assertFalse((root / "nxcupd").exists())
                self.assertEqual(machine.result("Wi-Fi update"), "deleted")
                self.assertEqual(wrote(machine), [("0xad", path.rsplit("/", 1)[1])])
        root = self.copy(base, "window")
        launcher = ih.Card(root).find("dot/NXC")
        launcher.rename(launcher.with_name("NXC.OLD"))
        (launcher.parent / "NXC.NEW").write_bytes(b"the new launcher")
        machine, _ = self.update_both(root)
        self.assertEqual(ih.Card(root).find("dot/NXC").read_bytes(), (SDCARD / "dot" / "NXC").read_bytes())
        self.assertIsNone(ih.Card(root).find("dot/NXC.OLD"))
        self.assertIsNone(ih.Card(root).find("dot/NXC.NEW"))
        self.assertEqual(machine.result("dot/NXC"), "copied")

    def test_read_only_leftovers_are_deleted_too(self):
        root = self.installed_a("ro")
        self.to_b(root)
        put_stage(root)
        other = self.copy(root, "ro-py")
        attrs = {"nxcupd/PLAN.TXT": ih.RO | ih.ARCHIVE, "nxcupd/DONE.TXT": ih.RO | ih.HIDDEN | ih.SYSTEM,
                 "nxcupd/1A2B3C4D.OBJ": ih.RO, "dot/NXC.OLD": ih.RO | ih.ARCHIVE}
        self.run_nex(root, ["2", "enter"], attrs=attrs)
        setup_card.update(str(other), str(root / REL), say=lambda s: None)
        self.assertEqual(card_tree(root), card_tree(other))
        self.assertEqual({p.name for p in (root / "nxcupd").iterdir()}, set(STAGE_KEPT))

    def test_a_leftover_that_cannot_be_deleted_stops_the_job(self):
        """A file of c:/nxcupd that cannot be found again by its name, or deleted: the job stops there with the error,
        and never looks for it again and again."""
        for function, code in ((0xAC, 5), (0xAD, 8)):
            with self.subTest(function=hex(function)):
                root = self.installed_a("stuck-%x" % function)
                put_stage(root, plan=False, temps=False)
                machine = self.run_nex(root, ["2", "enter"], fail=lambda f, name, function=function, code=code:
                                       code if (f, name) == (function, "1A2B3C4D.OBJ") else None)
                self.assertEqual(machine.result("Wi-Fi update"), "FAILED")
                self.assertIn("That step failed", flat(machine))
                self.assertTrue((root / "nxcupd" / "1A2B3C4D.OBJ").exists())

    def test_remove_refuses_while_an_update_is_cut_short(self):
        """c:/nxcupd/PLAN.TXT: an update committed and not finished, which the launcher finishes the next time it opens.
        REMOVE says to open NXC Games once, and changes nothing, with Y or N; setup_card.py --remove refuses too."""
        for delete in (True, False):
            with self.subTest(delete=delete):
                root = self.installed_a("plan-%d" % delete)
                put_stage(root)
                before = ih.Card(root).tree()
                machine = self.run_nex(root, ["3", "y", "y" if delete else "n", "enter"])
                self.assertIn("Stopped. Nothing was changed.", machine.text())
                self.assertIn("An update over Wi-Fi was cut short. Open NXC Games once to finish it", flat(machine))
                self.assertEqual(machine.result("Wi-Fi update"), "cut short")
                self.assertEqual(ih.Card(root).tree(), before)
                self.assertEqual(wrote(machine), [])
                with self.assertRaisesRegex(setup_card.Refused, "cut short"):
                    setup_card.remove(str(root), str(root / REL), delete_patches=delete, say=lambda s: None)
                self.assertEqual(ih.Card(root).tree(), before)

    def test_remove_deletes_all_of_nxcupd(self):
        """Without PLAN.TXT, REMOVE deletes every file in c:/nxcupd, then the folder, and the temporary names, whether
        the patches go or not, as setup_card.py does; with them, the card is a stock one with the player's files. A
        folder in c:/nxcupd (none of the update's) keeps it, with what is in it."""
        for delete in (True, False):
            with self.subTest(delete=delete):
                root = self.installed_a("upd-%d" % delete)
                put_stage(root, plan=False)
                machine = self.remove_both(root, delete)
                self.assertIsNone(ih.Card(root).find("nxcupd"))
                for path in TEMPS:
                    self.assertIsNone(ih.Card(root).find(path), path)
                self.assertEqual(machine.result("Wi-Fi update"), "deleted")
                if delete:
                    self.assertEqual(card_tree(root), self.stock_tree())
        root = self.installed_a("upd-empty")
        (root / "nxcupd").mkdir()
        machine = self.remove_both(root, True)
        self.assertIsNone(ih.Card(root).find("nxcupd"))
        self.assertEqual(machine.result("Wi-Fi update"), "deleted")
        root = self.installed_a("upd-folder")
        put_stage(root, plan=False, temps=False)
        (root / "nxcupd" / "Mine").mkdir()
        (root / "nxcupd" / "Mine" / "a.txt").write_bytes(b"the player's")
        self.remove_both(root, True)
        self.assertEqual(sorted(p.name for p in (root / "nxcupd").rglob("*")), ["Mine", "a.txt"])

    # ---- INSTALL's record, and the menu

    # ---- picture packs: a .nxb beside its patch is a file of the release like the .nxc

    def packs(self):
        import pack_fixtures as P
        same1 = P.pack_bytes(game_id="same-1985", fits="same.rooms.1")
        same2 = P.pack_bytes(game_id="same-1985", fits="same.rooms.1", entries=((1, b"\x61" * 90),), revision=2)
        changed = P.pack_bytes(game_id="changed-1986", fits="changed.rooms.1")
        new = P.pack_bytes(game_id="new-game-1988", fits="new.rooms.1", entries=((1, b"\x62" * 70), (2, b"\x63")))
        a = {**PATCHES_A, "Same (1985)(Y)/Same.nxb": same1, "Changed (1986)(Z)/Changed.nxb": changed}
        b = {**PATCHES_B, "Same (1985)(Y)/Same.nxb": same2, "New Game (1988)(V)/New Game.nxb": new}
        return a, b

    def test_picture_packs_install_update_remove(self):
        """INSTALL copies each .nxb with its patch, byte for byte, and records it; UPDATE replaces a repainted one (its
        game updated, though its .nxc is the same), deletes one the release no longer has and copies a new game's; REMOVE
        deletes them with the patches. Each as setup_card.py does it, file for file."""
        a, b = self.packs()
        root = self.base / "packs"
        make_card(root, CFG, release=False)
        (root / "TMP").mkdir()
        put_release(root, a)
        other = self.copy(root, "packs-py")
        machine = self.run_nex(root, ["1", "y", "enter"])
        setup_card.setup(str(other), source=str(root / REL), patches=True, say=lambda s: None)
        self.assertEqual(card_tree(root), card_tree(other))
        for path in ("Same (1985)(Y)/Same.nxb", "Changed (1986)(Z)/Changed.nxb"):
            self.assertEqual((root / "nxc" / path).read_bytes(), a[path], path)
            self.assertIn(make_release.list_line("nxc/" + path, a[path]), self.record(root))
        self.assertIn("Patch folders: 6 copied, 0 updated, 0 up to date.", flat(machine))
        add_mine(root)
        rid = put_release(root, b, known=known_lines(a))
        machine, summary = self.update_both(root)
        nxc = root / "nxc"
        self.assertEqual((nxc / "Same (1985)(Y)/Same.nxb").read_bytes(), b["Same (1985)(Y)/Same.nxb"])
        self.assertEqual((nxc / "New Game (1988)(V)/New Game.nxb").read_bytes(), b["New Game (1988)(V)/New Game.nxb"])
        self.assertFalse((nxc / "Changed (1986)(Z)/Changed.nxb").exists())
        self.assertEqual(self.record(root), self.b_record(rid, root))
        self.assertEqual(summary, {"new": 1, "updated": 4, "removed": 1, "left alone": len(MINE)})
        text = flat(machine)
        for said in ("New games: 1", "Updated games: 4", "Removed games: 1"):
            self.assertIn(said, text)
        self.assertIn(b"U Same (1985)(Y)\r\n", (nxc / "NEWS.TXT").read_bytes())
        self.remove_both(root, delete=True)
        self.assertFalse([p for p in root.rglob("*.nxb") if REL not in p.parts])
        self.check_mine(root)

    def test_picture_pack_refusals_change_nothing(self):
        """A pack missing from the release folder, damaged (its length the same), or another game's in its place:
        INSTALL and UPDATE check it as they check the .nxc, against RELEASE.TXT, before any change, and stop with its
        name; setup_card.py refuses too."""
        a, b = self.packs()
        pack = "Same (1985)(Y)/Same.nxb"
        for fault in ("missing", "damaged", "another game's"):
            for job in ("install", "update"):
                with self.subTest(fault=fault, job=job):
                    name = "%s-%s" % (fault.replace(" ", "_").replace("'", ""), job)
                    if job == "install":
                        root = self.base / name
                        make_card(root, CFG, release=False)
                        (root / "TMP").mkdir()
                        put_release(root, a)
                    else:
                        root = self.installed_a(name)
                        put_release(root, b, known=known_lines(PATCHES_A))
                    source = root / REL / "nxc" / pack
                    if fault == "missing":
                        source.unlink()
                    elif fault == "damaged":
                        data = bytearray(source.read_bytes())
                        data[600] ^= 0xFF
                        source.write_bytes(bytes(data))
                    else:
                        source.write_bytes(b["New Game (1988)(V)/New Game.nxb"])
                    before = card_tree(root)
                    machine = self.run_nex(root, ["1", "y", "enter"] if job == "install" else ["2", "enter"])
                    self.assertEqual(card_tree(root), before)
                    self.assertEqual(wrote(machine), [])
                    self.assertIn("Checking release file", flat(machine))
                    self.assertIn("Same.nxb", flat(machine))
                    with self.assertRaisesRegex(setup_card.Refused, "Same.nxb"):
                        if job == "install":
                            setup_card.setup(str(root), source=str(root / REL), patches=True, say=lambda s: None)
                        else:
                            setup_card.update(str(root), source=str(root / REL), say=lambda s: None)
                    self.assertEqual(card_tree(root), before)

    def test_install_keeps_a_record_as_setup_card_does(self):
        root = self.stock("a")
        other = self.copy(root, "a-py")
        machine = self.run_nex(root, ["1", "y", "enter"])
        setup_card.setup(str(other), source=str(root / REL), patches=True, say=lambda s: None)
        self.assertEqual(card_tree(root), card_tree(other))
        lines = (root / REL / "RELEASE.TXT").read_bytes().split(b"\r\n", 1)
        self.assertEqual(self.record(root), lines[0].replace(b"release", b"installed") + b"\r\n" + lines[1])
        self.assertEqual(machine.result("Record"), "made")

    def test_install_keeps_the_records_lines_the_release_has_not(self):
        """INSTALL of release B over a card at A, with Y or N: the record keeps A's lines for the paths B has not, as
        setup_card.py keeps them, so that UPDATE later knows those files as nxc's."""
        for answer in ("y", "n"):
            with self.subTest(answer=answer):
                root = self.installed_a("keep-" + answer)
                self.to_b(root)
                other = self.copy(root, root.name + "-py")
                self.run_nex(root, ["1", answer, "enter"])
                setup_card.setup(str(other), source=str(root / REL), patches=answer == "y", say=lambda s: None)
                self.assertEqual(card_tree(root), card_tree(other))
                self.assertIn(make_release.list_line("nxc/Old Game (1984)(X)/Old Game.nxc",
                                                     PATCHES_A["Old Game (1984)(X)/Old Game.nxc"]), self.record(root))

    def test_install_twice_writes_nothing_and_reads_no_patch(self):
        root = self.stock("a")
        self.run_nex(root, ["1", "y", "enter"])
        once = card_tree(root)
        machine = self.run_nex(root, ["1", "y", "enter"])
        self.assertEqual(card_tree(root), once)
        self.assertEqual(wrote(machine), [])
        opened = [c for c in machine.calls if c[0] == "0x9a" and c[1].endswith((".nxc", ".nfo"))]
        self.assertEqual(opened, [])                # the record says they are there and the same
        self.assertIn("Patch folders: 0 copied, 0 updated, 6 up to date.", flat(machine))

    def test_the_menu_says_what_the_card_has(self):
        root = self.stock("a")
        machine = self.run_nex(root, ["4"], quit=True)
        lines = machine.lines()
        self.assertIn("nxc     not here", lines)
        self.assertIn("release none", lines)
        rid = put_release(root, PATCHES_A)
        self.run_nex(root, ["1", "y", "enter"])
        machine = self.run_nex(root, ["4"], quit=True)
        lines = machine.lines()
        date, short = rid.split()
        self.assertIn("nxc     installed", lines)
        self.assertEqual(lines.count("release " + date), 2)        # the card's and this folder's
        self.assertEqual(lines.count("        " + short), 2)
        self.assertIn("patches 6", lines)
        self.assertEqual(wrote(machine), [])
        b = self.to_b(root)
        machine = self.run_nex(root, ["4"], quit=True)
        self.assertIn("        " + b.split()[1], machine.lines())
        self.assertIn("patches 5", machine.lines())


if __name__ == "__main__":
    unittest.main()
