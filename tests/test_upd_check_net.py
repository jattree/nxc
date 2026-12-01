"""CHECK with the real NET (part 2) over the Wi-Fi chip by time (tests/fake_esp.py's SiteESP: 115200 into a 512-byte
receive buffer, pieces, gaps), the real HASH and CHECK, against tools/nxc_update_ref.py's check(), card for card.
Only VER1 is stood in (a trap that verifies with the test's own key), as the launcher holds the release key. Needs
sjasmplus and the `z80` package.
"""
from __future__ import annotations

import os
import shutil
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "tools"))
sys.path.insert(0, str(HERE))
import dl_harness as D  # noqa: E402
import fake_esp as FE  # noqa: E402
import nxc_harness as nh  # noqa: E402
import nxc_update_ref as ref  # noqa: E402
import test_upd_check as T  # noqa: E402
from install_harness import Card  # noqa: E402


def done_presses_space(m) -> None:
    """The run ends as soon as the check's line is up: wait_release (called once the line is drawn) stood in for by
    SPACE pressed, so the harness does not run the key wait (slow with the chip by time)."""
    def press(l):
        if not hasattr(l, "result"):
            l.result = l.m.memory[l.symbols["upd_result"]]          # (bank 0, as the launcher has it then)
            l.result_frame = l.ticks // nh.FRAME
        l.key_now = ("key", "space")
        l.key_until = l.ticks + 3 * nh.FRAME
    m.trap(m.symbols["wait_release"], press)


def build_ver_only() -> tuple[bytes, dict[str, int]]:
    binary, symbols = nh.assemble()
    b = bytearray(binary)
    for k in range(2):
        b[T.VER_AT + 3 * k:T.VER_AT + 3 * k + 3] = bytes((0xC3,)) + (0x5F00 + 3 * k).to_bytes(2, "little")
    return bytes(b), symbols


SLOW = os.environ.get("NXC_SLOW") == "1"        # minutes each: the chip by time calls Python at every look at the UART


@unittest.skipUnless(T.HAVE and SLOW, "slow: NXC_SLOW=1 runs it (needs sjasmplus and the z80 package)")
class CheckOverTheChip(unittest.TestCase):
    """The real NET by time; VER1 stood in. Few cases: each run is slow on the harness (every look at the UART is a
    call into Python). tests/test_upd_check.py has every case with NET stood in."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.binary, cls.symbols = build_ver_only()

    def setUp(self) -> None:
        self.c = T.Check("test_no_record")
        self.c.setUp()
        self.addCleanup(self.c.doCleanups)

    def run_both(self, rec, site, frames, esp_kw=None):
        c = self.c
        a, b = c.card("ref", rec), c.card("z80", rec)
        try:
            line = ref.check(ref.HostCard(str(a)), T.FakeSite(dict(site)), T.PUB, manual=True)
        except ref.Failed as e:
            line = str(e)
        stand = T.Stand(site, self.symbols)
        esp = FE.SiteESP(dict(site), **(esp_kw or {}))
        m = D.DotRun(self.binary, self.symbols, Card(b), esp)
        done_presses_space(m)
        m.trap(0x5F00, stand.v_start)
        m.trap(0x5F03, stand.v_step)
        m.start("check")
        self.assertEqual(m.clean(), [])
        self.assertEqual(c.tree(b), c.tree(a))
        self.assertEqual(esp.lost, 0)
        return line, m.result

    def test_an_update_ready(self) -> None:
        old = {"nxc/Alpha/Alpha.nxc": b"alpha 1", "nxc/Gone/Gone.nxc": b"gone", "dot/NXC": b"launcher"}
        line, got = self.run_both(T.record(T.OLD, old), self.c.site(), 150)
        self.assertEqual((line, got), ("Update ready: 3 games, launcher. Press U", T.E["READY"]))

    def test_a_big_list(self) -> None:
        """A list of 300 files (today's release's size), in random pieces: fetched whole, nothing lost."""
        files = {"nxc/Game %03d/Game %03d.nxc" % (i, i): b"game %d" % i for i in range(300)}
        line, got = self.run_both(T.record(T.OLD, {}), self.c.site(files=files), 400, {"pieces": ((200, 1460),)})
        self.assertEqual((line, got), ("Update ready: 300 games. Press U", T.E["READY"]))


@unittest.skipUnless(T.HAVE and SLOW, "slow: NXC_SLOW=1 runs it (needs sjasmplus and the z80 package)")
class CheckAllReal(unittest.TestCase):
    """Nothing stood in: NXC built with the test's key (tests/upd_build.py), its real VER1 and VER2
    checking the announcement, NET over the chip by time, HASH and CHECK. The slice the owner's KS3 runs."""

    @classmethod
    def setUpClass(cls) -> None:
        import upd_build
        cls.binary, cls.symbols = upd_build.build(T.SEED)
        cls.muls = upd_build.muls(T.SEED)

    def setUp(self) -> None:
        self.c = T.Check("test_no_record")
        self.c.setUp()
        self.addCleanup(self.c.doCleanups)

    def run_both(self, site):
        c = self.c
        rec = T.record(T.OLD, {"nxc/Alpha/Alpha.nxc": b"alpha 1"})
        a, b = c.card("ref", rec), c.card("z80", rec)
        try:
            line = ref.check(ref.HostCard(str(a)), T.FakeSite(dict(site)), T.PUB, manual=True)
        except ref.Failed as e:
            line = str(e)
        esp = FE.SiteESP(dict(site))
        m = D.DotRun(self.binary, self.symbols, Card(b), esp)
        done_presses_space(m)
        m.mul_at(self.muls)
        m.start("check")
        self.assertEqual(m.clean(), [])
        self.assertEqual(c.tree(b), c.tree(a))
        return line, m.result

    def test_genuine(self) -> None:
        line, got = self.run_both(self.c.site())
        self.assertEqual((line, got), ("Update ready: 2 games. Press U", T.E["READY"]))

    def test_a_signed_byte_changed(self) -> None:
        site = self.c.site()
        u1 = bytearray(site["/nxc/u1"])
        u1[25] = ord("0") + (u1[25] - ord("0") + 1) % 10      # a digit of the seq: of the form, not what was signed
        site["/nxc/u1"] = bytes(u1)
        line, got = self.run_both(site)
        self.assertEqual((line, got), ("The update is not genuine", T.E["NOT_GENUINE"]))
