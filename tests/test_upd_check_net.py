"""CHECK with the real NET (part 2) over the Wi-Fi chip by time (tests/fake_esp.py's SiteESP: 115200 into a 512-byte
receive buffer, pieces, gaps), the real HASH and CHECK, against tools/nxc_update_ref.py's check(), card for card.
Only VER1 is stood in (a trap that verifies with the test's own key), as the launcher holds the release key. Needs
sjasmplus and the `z80` package.
"""
from __future__ import annotations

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


def build_ver_only() -> tuple[bytes, dict[str, int]]:
    binary, symbols = nh.assemble()
    b = bytearray(binary)
    for k in range(2):
        b[T.VER_AT + 3 * k:T.VER_AT + 3 * k + 3] = bytes((0xC3,)) + (0x5F00 + 3 * k).to_bytes(2, "little")
    return bytes(b), symbols


@unittest.skipUnless(T.HAVE, "needs sjasmplus and the z80 package")
class CheckOverTheChip(T.Check):
    @classmethod
    def setUpClass(cls) -> None:
        cls.binary, cls.symbols = build_ver_only()

    def both(self, rec, site, extra=None, job="check", date=None, stand_kw=None, esp_kw=None):
        a, b = self.card("ref", rec, extra), self.card("z80", rec, extra)
        today = "%04d-%02d-%02d" % date if date else None
        try:
            line = ref.check(ref.HostCard(str(a)), T.FakeSite(dict(site)), T.PUB, today=today, manual=(job == "check"))
        except ref.Failed as e:
            line = str(e)
        stand = T.Stand(site, self.symbols, **(stand_kw or {}))
        esp = FE.SiteESP(dict(site), **(esp_kw or {}))
        m = D.DotRun(self.binary, self.symbols, Card(b), esp, steps=[("wait", 50)] * 30 + [("key", "space")])
        m.date = date
        m.trap(0x5F00, stand.v_start)
        m.trap(0x5F03, stand.v_step)
        m.start("check")
        self.assertEqual(m.clean(), [])
        got = m.var("upd_result", 1)
        self.assertEqual(self.tree(b), self.tree(a))
        self.assertEqual(esp.lost, 0)
        self.esp = esp
        return line, got, stand, m

    def bg(self, *a, **kw):
        self.skipTest("behind the list: tests/test_upd_check.py")

    def test_behind_the_list(self):
        self.skipTest("tests/test_upd_check.py")

    def test_behind_the_list_says_nothing_on_failure(self):
        self.skipTest("tests/test_upd_check.py")

    def test_a_big_list(self) -> None:
        """A list of 300 files (today's release's size), in random pieces: fetched whole, nothing lost."""
        files = {"nxc/Game %03d/Game %03d.nxc" % (i, i): b"game %d" % i for i in range(300)}
        line, got, stand, m = self.both(T.record(T.OLD, {}), self.site(files=files),
                                        esp_kw={"pieces": ((200, 1460),)})
        self.assertEqual((line, got), ("Update ready: 300 games. Press U", T.E["READY"]))


if __name__ == "__main__":
    unittest.main()
