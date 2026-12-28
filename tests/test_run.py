"""tests/run.py says a test failed whenever one did: what unittest's own runs give it, on this Python."""
from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run  # noqa: E402

PASS = "import unittest\nclass T(unittest.TestCase):\n    def test_a(self): pass\n"


class Verdict(unittest.TestCase):
    def of(self, source: str) -> tuple[bool, int, int]:
        with tempfile.TemporaryDirectory() as d:
            Path(d, "made_up.py").write_text(source)
            r = subprocess.run([sys.executable, "-m", "unittest", "made_up"], cwd=d, capture_output=True, text=True)
        return run.verdict(r.returncode, r.stdout + r.stderr)

    def test_a_pass_and_a_failure(self) -> None:
        self.assertEqual(self.of(PASS), (True, 1, 0))
        self.assertFalse(self.of(PASS.replace("pass", "self.fail()"))[0])

    def test_all_of_them_skipped_is_a_pass(self) -> None:
        for source in (PASS.replace("class", "@unittest.skip('no')\nclass"),
                       PASS.replace("pass", "self.skipTest('no')")):
            good, _, skipped = self.of(source)
            self.assertEqual((good, skipped), (True, 1))

    def test_what_prepares_them_failed(self) -> None:
        for name in ("setUpClass", "tearDownClass"):
            self.assertFalse(self.of(PASS + "    @classmethod\n    def %s(cls): raise OSError('no')\n" % name)[0], name)
        self.assertFalse(self.of("def setUpModule(): raise OSError('no')\n" + PASS)[0])

    def test_no_tests_or_none_that_can_be_read(self) -> None:
        for source in ("", "import nothing_of_this_name\n", "a syntax error"):
            self.assertFalse(self.of(source)[0], source)

    def test_cut_short(self) -> None:
        self.assertFalse(run.verdict(1, "")[0])
        self.assertFalse(run.verdict(0, "")[0])


class Choice(unittest.TestCase):
    def go(self, *args: str) -> int:
        return subprocess.run([sys.executable, str(HERE / "run.py"), *args], capture_output=True).returncode

    def test_nothing_chosen_is_not_a_pass(self) -> None:
        self.assertEqual(self.go("test_run.py"), 2)
        self.assertEqual(self.go("--shard", "2/1", "test_run"), 2)

    def test_a_file_that_cannot_be_listed_stops_every_shard(self) -> None:
        with self.assertRaises(run.Unlisted):
            run.tests_of("test_of_no_such_name")


if __name__ == "__main__":
    unittest.main()
