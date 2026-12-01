"""The crypto kernels in firmware/crypto on a Z80 emulator (the `z80` package), with their T-states counted.

The Next's MUL D,E (ED 30: DE = D * E, 8 T-states, flags unchanged) is not in that emulator, so every MUL in the
assembler's listing is a breakpoint, done here. The kernels use no other Z80N instruction.

At 28 MHz the Next adds a wait state to every opcode fetch and memory read (core 3.0.5, per the Next's wiki), so a
kernel can also be run counting its reads: its 28 MHz time is then (T-states + reads) / 28e6."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

try:
    import z80
except ImportError:
    z80 = None

ROOT = Path(__file__).resolve().parents[1]
CRYPTO = ROOT / "firmware" / "crypto"
RETURN_AT = 0xFFF0
STACK_AT = 0xFF00
MHZ = 28
HAVE_ALL = z80 is not None and shutil.which("sjasmplus") is not None
WHY_NOT = "needs sjasmplus and the z80 package"


def assemble(name: str) -> tuple[bytes, dict[str, int], list[int]]:
    """The binary, its symbols and the address of every MUL D,E in it."""
    with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as directory:
        out, sym, lst = (Path(directory) / n for n in ("out.bin", "out.sym", "out.lst"))
        subprocess.run(["sjasmplus", "--nologo", f"--raw={out}", f"--sym={sym}", f"--lst={lst}", str(CRYPTO / name)],
                       check=True, capture_output=True)
        symbols = {}
        for line in sym.read_text().splitlines():
            m = re.match(r"(\S+): EQU 0x([0-9A-Fa-f]+)", line)
            if m:
                symbols[m.group(1)] = int(m.group(2), 16) & 0xFFFF
        muls = []
        for line in lst.read_text().splitlines():
            m = re.match(r"\s*\d+\+?\s+([0-9A-F]{4}) ED 30\s.*\bmul\s+d\s*,\s*e", line, re.I)
            if m:
                muls.append(int(m.group(1), 16))
        return out.read_bytes(), symbols, muls


class Kernel:
    """One assembled file in a 64K machine; call() runs a routine to its RET and gives its T-states."""

    def __init__(self, name: str, origin: int = 0x8000) -> None:
        binary, self.symbols, self.muls = assemble(name)
        self.size = len(binary)
        self.m = z80.Z80Machine()
        self.m.set_memory_block(origin, binary)
        for address in self.muls:
            self.m.set_breakpoint(address)
        self.m.set_breakpoint(RETURN_AT)
        self.reads = 0
        self.counting = False

    def count_reads(self, on: bool) -> None:
        """Count every memory read, opcode fetches included (slow): for the 28 MHz wait states."""
        m = self.m
        self.counting = on
        if on:
            def read(address: int) -> int:
                self.reads += 1
                return m.memory[address]
            m.set_read_callback(read)
            m.mark_addrs(0, 0xFFFF, m.READ_MARK)
            m.mark_addr(0xFFFF, m.READ_MARK)
        else:
            m.unmark_addrs(0, 0xFFFF, m.READ_MARK)
            m.unmark_addr(0xFFFF, m.READ_MARK)

    def write(self, address: int, data: bytes) -> None:
        self.m.set_memory_block(address, data)

    def read(self, address: int, length: int) -> bytes:
        return bytes(self.m.memory[address:address + length])

    def call(self, label: str, hl: int = 0, de: int = 0, bc: int = 0, limit: int = 20_000_000) -> int:
        m = self.m
        m.hl, m.de, m.bc = hl, de, bc
        m.iff1 = m.iff2 = 0
        m.sp = STACK_AT - 2
        m.set_memory_block(m.sp, RETURN_AT.to_bytes(2, "little"))
        m.pc = self.symbols[label]
        self.reads = 0
        ticks = 0
        muls = set(self.muls)
        while True:
            m.ticks_to_stop = 1_000_000
            m.run()
            ticks += 1_000_000 - m.ticks_to_stop
            if m.pc == RETURN_AT:
                return ticks
            if m.pc in muls:
                m.de = m.d * m.e
                m.pc = m.pc + 2
                ticks += 8
                self.reads += 2
            if ticks > limit:
                raise AssertionError(f"{label} did not return after {ticks} T-states, at {m.pc:#06x}")
