"""The crypto kernels in firmware/crypto on a Z80 emulator (the `z80` package), with their T-states counted.

The Next's MUL D,E (ED 30: DE = D * E, 8 T-states, flags unchanged) is not in that emulator, so every MUL in the
assembler's listing is a breakpoint, done here. The kernels use no other Z80N instruction.

At 28 MHz the Next adds a wait state to every opcode fetch and memory read (core 3.0.5, per the Next's wiki), so a
kernel can also be run counting its reads: its 28 MHz time is then (T-states + reads) / 28e6.

A call can be made with interrupts on and a frame interrupt every so many T-states, as the launcher has them (IM2,
its frame counter): the handler at ISR_AT pushes six words, so code that borrows SP with interrupts on is caught by
its wrong answer, and the call must give interrupts back on."""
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
ISR_AT = 0xFFC0                 # the interrupt handler: counts at ISR_COUNT, pushes and pops six words
ISR_COUNT = 0xFFE0
ISR = bytes([0xF5, 0xC5, 0xD5, 0xE5, 0xDD, 0xE5, 0xFD, 0xE5,          # push af, bc, de, hl, ix, iy
             0x2A, ISR_COUNT & 0xFF, ISR_COUNT >> 8, 0x23, 0x22, ISR_COUNT & 0xFF, ISR_COUNT >> 8,   # count
             0xFD, 0xE1, 0xDD, 0xE1, 0xE1, 0xD1, 0xC1, 0xF1, 0xFB, 0xED, 0x4D])    # pop them, ei, reti
FRAME = 560_000                 # T-states a frame at 28 MHz, 50 Hz
MHZ = 28
HAVE_ALL = z80 is not None and shutil.which("sjasmplus") is not None
WHY_NOT = "needs sjasmplus and the z80 package"


def assemble(name: str, defines: dict[str, int] | None = None) -> tuple[bytes, dict[str, int], list[int]]:
    """The binary, its symbols and the address of every MUL D,E in it."""
    with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as directory:
        out, sym, lst = (Path(directory) / n for n in ("out.bin", "out.sym", "out.lst"))
        flags = [f"-D{k}={v}" for k, v in (defines or {}).items()]
        r = subprocess.run(["sjasmplus", "--nologo", *flags, f"--raw={out}", f"--sym={sym}", f"--lst={lst}",
                            str(CRYPTO / name)], capture_output=True, text=True)
        if r.returncode:
            raise AssertionError(f"{name} did not assemble:\n{r.stdout}{r.stderr}")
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

    def __init__(self, name: str, origin: int = 0x8000, defines: dict[str, int] | None = None) -> None:
        binary, self.symbols, self.muls = assemble(name, defines)
        self.size = len(binary)
        self.m = z80.Z80Machine()
        self.m.set_memory_block(origin, binary)
        for address in self.muls:
            self.m.set_breakpoint(address)
        self.m.set_breakpoint(RETURN_AT)
        self.m.set_memory_block(ISR_AT, ISR)
        self.reads = 0
        self.interrupts = 0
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

    def call(self, label: str, hl: int = 0, de: int = 0, bc: int = 0, a: int = 0, limit: int = 20_000_000,
             every: int = 0) -> int:
        """Runs label to its RET; its T-states. every: interrupts on, and one each so many T-states (0: off)."""
        m = self.m
        m.hl, m.de, m.bc, m.a = hl, de, bc, a
        m.iff1 = m.iff2 = 1 if every else 0
        m.sp = STACK_AT - 2
        m.set_memory_block(m.sp, RETURN_AT.to_bytes(2, "little"))
        m.set_memory_block(ISR_COUNT, bytes(2))
        m.pc = self.symbols[label]
        self.reads = 0
        ticks = 0
        due = every or None
        muls = set(self.muls)
        while True:
            run_for = 1_000_000 if due is None else max(1, min(1_000_000, due - ticks))
            m.ticks_to_stop = run_for
            m.run()
            ticks += run_for - m.ticks_to_stop
            if m.pc == RETURN_AT:
                self.interrupts = m.memory[ISR_COUNT] | m.memory[ISR_COUNT + 1] << 8
                if every and not m.iff1:
                    raise AssertionError(f"{label} returned with interrupts off")
                return ticks
            if due is not None and ticks >= due and m.pc not in muls:
                if m.iff1 and not m.int_disabled:
                    m.iff1 = m.iff2 = 0
                    m.sp = (m.sp - 2) & 0xFFFF
                    m.set_memory_block(m.sp, m.pc.to_bytes(2, "little"))
                    m.pc = ISR_AT
                    due += every
                else:
                    due = ticks + 500           # held until they are on again, as the Next's IM2 mode holds it
                continue
            if m.pc in muls:
                m.de = m.d * m.e
                m.pc = m.pc + 2
                ticks += 8
                self.reads += 2
            if ticks > limit:
                raise AssertionError(f"{label} did not return after {ticks} T-states, at {m.pc:#06x}")
