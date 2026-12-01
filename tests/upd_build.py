"""c:/dot/NXC built with a test key in place of the release key, for tests of the update on the harnesses: a copy of
firmware/ in a temporary folder, its upd_key.asm made again for the test key (tools/nxc_sign.py next-key), and
nxc.asm assembled there as tests/nxc_harness.py assembles it. Only a test key's public half is built in; the release
key's private half is never read.

    binary, symbols = upd_build.build(seed)        seed: a test key's 32-byte private seed
    upd_build.muls(seed)                           the address of every MUL D,E in it (VER1's field), for a harness
                                                   that does them itself: the z80 package has no MUL D,E
    data = upd_build.announcement(seed, ...)       an announcement that key signs (nxc_sign.announce)

Builds are kept for the run, one per key."""
from __future__ import annotations

import functools
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import nxc_sign  # noqa: E402

TEST_SEED = bytes(range(32, 64))                    # a key for tests only


def build(seed: bytes = TEST_SEED) -> tuple[bytes, dict[str, int]]:
    """NXC and its symbols, its update key the public half of seed."""
    return _build(nxc_sign.public_key(seed))[:2]


def muls(seed: bytes = TEST_SEED) -> list[int]:
    """The address of every MUL D,E in that build (all of them in slot B, in VER1)."""
    return _build(nxc_sign.public_key(seed))[2]


@functools.lru_cache(maxsize=None)
def _build(pub: bytes) -> tuple[bytes, dict[str, int], list[int]]:
    with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as d:
        firmware = Path(d) / "firmware"
        shutil.copytree(ROOT / "firmware", firmware, ignore=shutil.ignore_patterns("*.NEX"))
        (firmware / "upd_key.asm").write_text(nxc_sign.z80_key_source(pub))
        out, sym, lst = Path(d) / "NXC", Path(d) / "nxc.sym", Path(d) / "nxc.lst"
        r = subprocess.run(["sjasmplus", "--nologo", f"--raw={out}", f"--sym={sym}", f"--lst={lst}", "nxc.asm"],
                           capture_output=True, text=True, cwd=firmware)
        if r.returncode:
            raise AssertionError(f"NXC did not assemble with the test key:\n{r.stdout}{r.stderr}")
        symbols = {}
        for line in sym.read_text().splitlines():
            m = re.match(r"(\S+): EQU 0x([0-9A-Fa-f]+)", line)
            if m:
                symbols[m.group(1)] = int(m.group(2), 16) & 0xFFFF
        found = [int(m.group(1), 16) for m in re.finditer(r"(?m)^\s*\d+\+*\s*([0-9A-F]{4}) ED 30\s.*\bmul\s+d\s*,\s*e",
                                                           lst.read_text(errors="replace"), re.I)]
        return out.read_bytes(), symbols, sorted(set(found))


def announcement(seed: bytes = TEST_SEED, seq: str = "20261201093000", release: str = "2026-12-01 0123abc",
                 files: bytes = b"NXC files 1 2026-12-01 0123abc\r\n", needs: int = nxc_sign.NEEDS) -> bytes:
    """The 289 bytes of an announcement signed by seed's key."""
    return nxc_sign.announce(seed, seq, release, files, needs)
