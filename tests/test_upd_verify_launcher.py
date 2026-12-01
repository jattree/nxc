"""VER1 and VER2 as c:/dot/NXC holds them, built with a test key (tests/upd_build.py), run by CHECK (part 6) through
the launcher's own lib_call on tests/nxc_harness.py: `.nxc check` with the network part stood in as
tests/test_upd_check.py stands it in, and everything else, the verify's field arithmetic included (MUL D,E at 8
T-states), as built. A genuine announcement must give the reference's answer and card (tools/nxc_update_ref.py's
check()); one with a byte of its signed part changed, one with a digit of its signature changed, and one signed by
another key must each be not genuine, with the card as the reference leaves it. Needs sjasmplus and the z80 package.
"""
from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(HERE))
import nxc_harness as nh  # noqa: E402
import nxc_sign  # noqa: E402
import nxc_update_ref as ref  # noqa: E402
import test_upd_check as TC  # noqa: E402
import upd_build  # noqa: E402
from install_harness import Card  # noqa: E402

SEED = upd_build.TEST_SEED                          # the build's key: a test key, never the release key
PUB = nxc_sign.public_key(SEED)


def build() -> tuple[bytes, dict[str, int]]:
    """NXC with the test key, NET made a stand-in as test_upd_check has it; HASH, VER1, VER2 and CHECK as built."""
    binary, symbols = upd_build.build(SEED)
    b = bytearray(binary)
    net = bytearray(8192)
    for k in range(4):
        net[3 * k:3 * k + 3] = bytes((0xC3,)) + (0x7F00 + 3 * k).to_bytes(2, "little")
    net[-4:] = b"NXN2"
    b[TC.NET_AT:TC.NET_AT + 8192] = net
    return bytes(b), symbols


class Net(TC.Stand):
    """test_upd_check's stand-in for NET only: VER1 is the real one."""

    def install(self, launcher: nh.Launcher) -> None:
        for k, fn in enumerate((self.net_open, self.net_close, self.net_get_mem, self.net_fetch)):
            launcher.trap(0x7F00 + 3 * k, fn)
        launcher.mul_at(upd_build.muls(SEED))


@unittest.skipUnless(TC.HAVE, "needs sjasmplus and the z80 package")
class RealVerify(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.binary, cls.symbols = build()

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    card = TC.Check.card
    tree = TC.Check.tree

    def site(self, u1: bytes | None = None, seed: bytes = SEED) -> dict[str, bytes]:
        files = {"nxc/Alpha/Alpha.nxc": b"alpha 2", "nxc/Bravo/Bravo.nxc": b"bravo"}
        listing = TC.files_list(TC.NEW, files)
        site = {"/nxc/u1": nxc_sign.announce(seed, "20261204153000", TC.NEW, listing, 1),
                "/nxc/2026-12-04-abcd123/FILES.TXT": listing}
        if u1 is not None:
            site["/nxc/u1"] = u1
        return site

    def check(self, site: dict[str, bytes]) -> tuple[str, int, nh.Launcher]:
        """`.nxc check` on two cards: the reference's line, the Z80's result; the cards must end the same."""
        rec = TC.record(TC.OLD, {"nxc/Alpha/Alpha.nxc": b"alpha 1", "dot/NXC": b"launcher"})
        a, b = self.card("ref", rec), self.card("z80", rec)
        try:
            line = ref.check(ref.HostCard(str(a)), TC.FakeSite(dict(site)), PUB, manual=True)
        except ref.Failed as e:
            line = str(e)
        m = nh.Launcher(self.binary, self.symbols, Card(b), steps=[("wait", 50)] * 16 + [("key", "space")])
        Net(site, self.symbols).install(m)
        m.start("check")
        self.assertEqual(m.clean(), [])
        self.assertEqual(self.tree(b), self.tree(a))
        return line, m.var("upd_result", 1), m

    def test_the_build_holds_the_test_key(self):
        s = self.symbols
        at = TC.VER_AT + s["ver1.ed_key"] - 0x4000
        self.assertEqual(self.binary[at:at + 32 + 3072], nxc_sign.z80_key(PUB))
        self.assertEqual(len(upd_build.muls(SEED)), 35)
        self.assertTrue(all(s["ver1.fe_mul"] <= a < s["ver1.ed_code_end"] for a in upd_build.muls(SEED)))

    def test_genuine(self):
        line, got, m = self.check(self.site())
        self.assertEqual(line, "Update ready: 2 games, launcher. Press U")
        self.assertEqual(got, TC.E["READY"])
        self.assertGreater(m.mul_count, 1_000_000, "the verify's field ran on the Z80")

    def test_a_byte_of_the_signed_part_changed(self):
        u1 = bytearray(self.site()["/nxc/u1"])
        u1[100] ^= 0x01                                 # a digit of FILES.TXT's hash: still an announcement's form
        self.assertIsNotNone(nxc_sign.parse_announcement(bytes(u1)))
        line, got, m = self.check(self.site(bytes(u1)))
        self.assertEqual((line, got), ("The update is not genuine", TC.E["NOT_GENUINE"]))

    def test_a_digit_of_the_signature_changed(self):
        u1 = bytearray(self.site()["/nxc/u1"])
        u1[200] = ord("0") if u1[200] != ord("0") else ord("1")
        line, got, m = self.check(self.site(bytes(u1)))
        self.assertEqual((line, got), ("The update is not genuine", TC.E["NOT_GENUINE"]))

    def test_another_key(self):
        line, got, m = self.check(self.site(seed=bytes(32)))
        self.assertEqual((line, got), ("The update is not genuine", TC.E["NOT_GENUINE"]))
        self.assertGreater(m.mul_count, 1_000_000, "refused at the end of the whole verify")


if __name__ == "__main__":
    unittest.main()
