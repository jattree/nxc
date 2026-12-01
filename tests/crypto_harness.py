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


def listed(listing: str) -> tuple[list[int], list[int]]:
    """The addresses of every MUL D,E and every EI in an assembler listing."""
    muls, eis = [], []
    for line in listing.splitlines():
        m = re.match(r"\s*\d+\+*\s+([0-9A-F]{4}) ED 30\s.*\bmul\s+d\s*,\s*e", line, re.I)
        if m:
            muls.append(int(m.group(1), 16))
        m = re.match(r"\s*\d+\+*\s+([0-9A-F]{4}) FB\s.*\bei\b", line, re.I)
        if m:
            eis.append(int(m.group(1), 16))
    return muls, eis


def assemble(name: str, defines: dict[str, int] | None = None) -> tuple[bytes, dict[str, int], list[int], list[int]]:
    """The binary, its symbols and the address of every MUL D,E and every EI in it."""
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
        muls, eis = listed(lst.read_text())
        return out.read_bytes(), symbols, muls, eis


class Kernel:
    """One assembled file in a 64K machine; call() runs a routine to its RET and gives its T-states."""

    def __init__(self, name: str, origin: int = 0x8000, defines: dict[str, int] | None = None) -> None:
        binary, self.symbols, self.muls, eis = assemble(name, defines)
        self.size = len(binary)
        self.m = z80.Z80Machine()
        self.m.set_memory_block(origin, binary)
        for address in self.muls + eis:
            self.m.set_breakpoint(address)
        self.active_muls = set(self.muls)
        self.active_eis = set(eis)
        self.m.set_breakpoint(RETURN_AT)
        self.m.set_memory_block(ISR_AT, ISR)
        self.reads = 0
        self.interrupts = 0
        self.latency = 0                        # the longest an interrupt waited, in T-states: interrupts off
        self.traps: dict = {}                   # address: what to do there instead (a breakpoint each)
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
        held = None
        muls = self.active_muls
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
            muls = self.active_muls
            if m.pc in self.active_eis:         # EI here: an interrupt waiting is taken after the next instruction
                m.iff1 = m.iff2 = 1
                m.pc = (m.pc + 1) & 0xFFFF
                ticks += 4
                self.reads += 1
                m.ticks_to_stop = 1
                m.run()
                ticks += 1 - m.ticks_to_stop
                if held is not None and m.pc not in muls and m.pc != RETURN_AT:
                    due = ticks                 # taken now, before the instruction after that
                else:
                    continue
            if due is not None and ticks >= due and m.pc not in muls:
                if m.iff1 and not m.int_disabled:
                    m.iff1 = m.iff2 = 0
                    m.sp = (m.sp - 2) & 0xFFFF
                    m.set_memory_block(m.sp, m.pc.to_bytes(2, "little"))
                    m.pc = ISR_AT
                    self.latency = max(self.latency, ticks - (held or due))
                    held = None
                    due = ticks + every
                else:
                    held = held or due
                    due = ticks + 200           # held until they are on again, as the Next's IM2 mode holds it
                continue
            if m.pc in muls:
                m.de = m.d * m.e
                m.pc = m.pc + 2
                ticks += 8
                self.reads += 2
            elif m.pc in self.traps:
                ticks += self.traps[m.pc]()
            if ticks > limit:
                raise AssertionError(f"{label} did not return after {ticks} T-states, at {m.pc:#06x}")


LIB_CALL = 0xFFE8               # lib_call, as launch_upd.asm has it: A = a slot B part, HL = its entry
LIB_BACK = 0xFFEA               # where a part called through it returns to
LIB_CALL_T = 250                # what lib_call costs, about: two NextREG writes, the call and the return


def assemble_parts(files: list[str]) -> tuple[list[bytes], dict[str, int], list[int], list[int]]:
    """Slot B parts as nxc.asm makes them, one after another between disp $4000 and ent, with upd_defs.asm before
    them and lib_call at LIB_CALL: each part's 8K page, the symbols and every MUL D,E's and EI's address."""
    firmware = ROOT / "firmware"
    with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as directory:
        top = Path(directory) / "parts.asm"
        lines = ["        opt     --zxnext", f"lib_call equ {LIB_CALL}", f'        include "{firmware}/upd_defs.asm"',
                 "        org     $0000"]
        for name in files:
            lines += ["        disp    $4000", f'        include "{firmware / name}"', "        ent"]
        top.write_text("\n".join(lines) + "\n")
        out, sym, lst = (Path(directory) / n for n in ("out.bin", "out.sym", "out.lst"))
        r = subprocess.run(["sjasmplus", "--nologo", f"--raw={out}", f"--sym={sym}", f"--lst={lst}", str(top)],
                           capture_output=True, text=True)
        if r.returncode:
            raise AssertionError(f"{files} did not assemble:\n{r.stdout}{r.stderr}")
        symbols = {}
        for line in sym.read_text().splitlines():
            m = re.match(r"(\S+): EQU 0x([0-9A-Fa-f]+)", line)
            if m:
                symbols[m.group(1)] = int(m.group(2), 16) & 0xFFFF
        muls, eis = listed(lst.read_text())
        binary = out.read_bytes()
    if len(binary) != 8192 * len(files):
        raise AssertionError(f"{files}: {len(binary)} bytes, not 8K each")
    return [binary[at:at + 8192] for at in range(0, len(binary), 8192)], symbols, sorted(set(muls)), sorted(set(eis))


class Parts(Kernel):
    """Slot B parts (spec/UPDATE-PARTS.md) on the harness: the first part's page at 0x4000, the others in their own
    pages, swapped in by lib_call as the launcher does it and kept between calls. parts: the part numbers, in the
    order of files."""

    def __init__(self, files: list[str], parts: list[int], fast: bool = False) -> None:
        pages, self.symbols, self.muls, self.eis = assemble_parts(files)
        self.pages = dict(zip(parts, (bytearray(p) for p in pages)))
        self.size = len(pages[0])
        self.m = z80.Z80Machine()
        self.active_muls: set[int] = set()
        self.active_eis: set[int] = set()
        self.mapped = parts[0]
        self.m.set_memory_block(0x4000, bytes(self.pages[self.mapped]))
        self.set_muls()
        for address in (RETURN_AT, LIB_CALL, LIB_BACK):
            self.m.set_breakpoint(address)
        self.m.set_memory_block(ISR_AT, ISR)
        self.reads = 0
        self.interrupts = 0
        self.latency = 0
        self.lib_calls = 0
        self.called: list[tuple[int, int]] = []
        self.shared_traps = {LIB_CALL: self.lib_call, LIB_BACK: self.lib_back}
        self.part_traps: dict[int, dict] = {}
        self.traps = dict(self.shared_traps)
        if fast:
            self.fast_field()

    def fast_field(self) -> None:
        """For correctness runs only: fe_mul and fe_sq (firmware/crypto/fe.asm, tested on their own against every edge
        value) done in Python, their result below p instead of below 2^256; much faster than a breakpoint for each
        MUL D,E. Their T-states are then what the kernel measured at most, not counted."""
        part = next(n for n, page in self.pages.items()                 # the part with the field in it
                    if any(page[a - 0x4000:a - 0x3FFE] == b"\xed\x30" for a in self.muls))
        m = self.m

        def field(square: bool):
            def run() -> int:
                a = int.from_bytes(bytes(m.memory[m.hl:m.hl + 32]), "little")
                b = a if square else int.from_bytes(bytes(m.memory[m.de:m.de + 32]), "little")
                m.set_memory_block(m.bc, (a * b % (2**255 - 19)).to_bytes(32, "little"))
                m.pc = m.memory[m.sp] | m.memory[(m.sp + 1) & 0xFFFF] << 8
                m.sp = (m.sp + 2) & 0xFFFF
                return 45_392 if square else 65_905
            return run
        self.part_traps[part] = {self.symbols["fe_mul"]: field(False), self.symbols["fe_sq"]: field(True)}
        self.muls = []
        self.set_muls()

    def set_muls(self) -> None:
        """A breakpoint at each listed MUL D,E that the mapped page holds (another part's code may be there), and at
        each of its traps."""
        for address in self.active_muls | self.active_eis | set(getattr(self, "traps", {})):
            self.m.clear_breakpoint(address)
        page = self.pages[self.mapped]
        self.active_muls = {a for a in self.muls if page[a - 0x4000:a - 0x3FFE] == b"\xed\x30"}
        self.active_eis = {a for a in self.eis if page[a - 0x4000] == 0xFB}
        if hasattr(self, "shared_traps"):
            self.traps = {**self.shared_traps, **self.part_traps.get(self.mapped, {})}
        for address in self.active_muls | self.active_eis | set(getattr(self, "traps", {})) | {RETURN_AT}:
            self.m.set_breakpoint(address)

    def map(self, part: int) -> None:
        self.pages[self.mapped][:] = self.m.memory[0x4000:0x6000]
        self.mapped = part
        self.m.set_memory_block(0x4000, bytes(self.pages[part]))
        self.set_muls()

    def lib_call(self) -> int:
        m = self.m
        back = m.memory[m.sp] | m.memory[(m.sp + 1) & 0xFFFF] << 8
        self.called.append((self.mapped, back))
        m.sp = (m.sp + 2) & 0xFFFF
        self.map(m.a)
        m.sp = (m.sp - 2) & 0xFFFF
        m.set_memory_block(m.sp, LIB_BACK.to_bytes(2, "little"))
        m.pc = m.hl
        self.lib_calls += 1
        return LIB_CALL_T // 2

    def lib_back(self) -> int:
        m = self.m
        part, back = self.called.pop()
        self.map(part)
        m.pc = back
        return LIB_CALL_T // 2

    def page(self, part: int) -> bytes:
        """A part's page as it is now."""
        if part == self.mapped:
            return bytes(self.m.memory[0x4000:0x6000])
        return bytes(self.pages[part])
