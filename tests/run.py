#!/usr/bin/env python3
"""Every test in tests/, many at once, each file in a process of its own and the long files a test at a time:

    python3 tests/run.py [-j N] [--shard K/N] [--need-tools] [NAME ...]

NAME: only the files whose name holds it. --shard 2/6: the second sixth of the work, for six machines side by side.
--need-tools: fail at once if sjasmplus, the z80 package or the zx0 compressor (NXC_ZX0_DIR) is missing, instead of
letting the tests that need them skip. NXC_SLOW=1 in the environment runs the tests that take minutes too. Exit 1 if a
test fails, or did not run to its end, or if a file cannot be read or has no tests; 2 if nothing was chosen."""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
# files that take more than about half a minute whole: a test at a time
LONG = ("test_install_nex", "test_launcher_touches", "test_make_release", "test_net_fetch", "test_nexclash_dot",
        "test_nexclash_pack", "test_nexclash_published", "test_nxc_launcher", "test_nxc_update_ref", "test_pages_site",
        "test_sdcard", "test_upd_apply", "test_upd_check", "test_upd_check_net", "test_upd_plan", "test_upd_verify_launcher")
LIMIT = 1200                                            # seconds a file or a test may take


def environment() -> dict[str, str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([str(ROOT / "tools"), str(HERE)] + [p for p in (env.get("PYTHONPATH"),) if p])
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


class Unlisted(Exception):
    pass


def tests_of(name: str) -> list[str]:
    """The ids of a file's tests. Unlisted if they cannot be had: every shard must have the same list to share it out,
    so none may go on without."""
    code = ("import unittest\n"
            "def ids(s):\n"
            "    for t in s:\n"
            "        yield from ids(t) if isinstance(t, unittest.TestSuite) else (t.id(),)\n"
            "print('\\n'.join(ids(unittest.defaultTestLoader.loadTestsFromName(%r))))" % name)
    r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=environment(), capture_output=True, text=True)
    found = [l for l in r.stdout.splitlines() if l.startswith(name + ".")]
    if r.returncode or not found:
        raise Unlisted("%s: its tests cannot be listed\n%s" % (name, (r.stdout + r.stderr)[-3000:]))
    return found


def run_one(what: str) -> tuple[str, bool, float, int, int, str]:
    t0 = time.time()
    try:
        r = subprocess.run([sys.executable, "-m", "unittest", what], cwd=ROOT, env=environment(), capture_output=True,
                           text=True, timeout=LIMIT)
        code, out = r.returncode, r.stdout + r.stderr
    except subprocess.TimeoutExpired as e:
        code, out = 1, "%s\ndid not end in %d s" % ((e.stdout or b"").decode(errors="replace"), LIMIT)
    good, ran, skipped = verdict(code, out)
    return what, good, time.time() - t0, ran, skipped, out


def verdict(code: int, out: str) -> tuple[bool, int, int]:
    """(it passed, tests run, tests skipped) of a unittest run. From Python 3.12 on it exits with 5 if no test ran:
    with every one skipped that is a pass, but with none there, or when what prepares them failed, it is not."""
    ran = re.search(r"^Ran (\d+) test", out, re.M)
    last = (re.findall(r"^(OK|FAILED|NO TESTS RAN)\b(.*)$", out, re.M) or [("", "")])[-1]
    skipped = re.search(r"skipped=(\d+)", last[1])
    n, s = int(ran.group(1)) if ran else 0, int(skipped.group(1)) if skipped else 0
    return bool(ran) and n + s > 0 and (code == 0 or (code == 5 and last[0] != "FAILED")), n, s


def missing_tools() -> list[str]:
    out = []
    if not shutil.which("sjasmplus"):
        out.append("sjasmplus")
    if importlib.util.find_spec("z80") is None:
        out.append("the z80 package (pip install z80)")
    if importlib.util.find_spec("PIL") is None:
        out.append("Pillow (pip install pillow)")
    zx0 = Path(os.environ.get("NXC_ZX0_DIR", "")) / "zx0"
    if not os.environ.get("NXC_ZX0_DIR") or not zx0.exists():
        out.append("the zx0 compressor (NXC_ZX0_DIR, the folder it is in)")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(prog="run.py", description="Run the tests, many at once.")
    ap.add_argument("names", nargs="*", metavar="NAME")
    ap.add_argument("-j", type=int, default=max(1, min(14, (os.cpu_count() or 2))), metavar="N", help="at once")
    ap.add_argument("--shard", default="1/1", metavar="K/N")
    ap.add_argument("--need-tools", action="store_true")
    a = ap.parse_args()
    lack = missing_tools()
    if lack:
        print("missing, so the tests that need it skip: " + "; ".join(lack))
        if a.need_tools:
            return 1
    k, n = (int(x) for x in a.shard.split("/"))
    if not 1 <= k <= n:
        ap.error("--shard K/N: K is 1 to N")
    files = sorted(p.stem for p in HERE.glob("test_*.py"))
    files = [f for f in files if not a.names or any(w in f for w in a.names)]
    for w in a.names:
        if not any(w in f for f in files):
            ap.error("no file of tests has %r in its name" % w)
    with cf.ThreadPoolExecutor(a.j) as pool:
        try:
            units = [u for got in pool.map(lambda f: tests_of(f) if f in LONG else [f], files) for u in got]
        except Unlisted as e:
            print(e)
            return 1
        units = sorted(units, key=lambda u: "." not in u)[k - 1::n]         # the long files' tests first
        failed, ran, skipped = [], 0, 0
        for f in cf.as_completed([pool.submit(run_one, u) for u in units]):
            what, good, took, did, skip, out = f.result()
            ran, skipped = ran + did, skipped + skip
            print("%s %6.1fs  %s" % ("ok  " if good else "FAIL", took, what), flush=True)
            if not good:
                failed.append(what)
                print("\n".join("      " + l for l in out.splitlines()[-60:]), flush=True)
    print("\n%d tests ran, %d skipped, %d of %d parts failed" % (ran, skipped, len(failed), len(units)))
    for what in sorted(failed):
        print("  " + what)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
