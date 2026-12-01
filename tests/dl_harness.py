"""DLTEST (firmware/dltest.asm: the update's network part, NET, run as a dot command with a small stand-in for the
launcher) on the Z80 harness of tests/nxc_harness.py, with the Wi-Fi chip and the UART by time (tests/fake_esp.py),
a frame interrupt in IM2 as the stand-in sets it, the raster line (NextREG $1E, $1F), and what NET asks of NextZXOS
beyond the launcher's harness: F_STAT, F_UNLINK, F_MKDIR, F_OPEN to write at the end of a file. Card writes take
time as on a Next (205K a second, as INSTALL.NEX measured, and a millisecond a call), more for those a test names,
so the UART fills while they happen."""
from __future__ import annotations

import os
import re
import subprocess
import tempfile
from pathlib import Path

import nxc_harness as nh
from fake_esp import MS

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "firmware" / "dltest.asm"
T_PER_BYTE = 137                       # a card write, T-states a byte (205K a second at 28 MHz)
T_LINE = nh.FRAME / 312


def assemble() -> tuple[bytes, dict[str, int]]:
    with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as d:
        out, sym = Path(d) / "DLTEST", Path(d) / "dltest.sym"
        subprocess.run(["sjasmplus", "--nologo", f"--raw={out}", f"--sym={sym}", str(SOURCE)], check=True,
                       capture_output=True, cwd=SOURCE.parent)
        symbols = {}
        for line in sym.read_text().splitlines():
            m = re.match(r"(\S+): EQU 0x([0-9A-Fa-f]+)", line)
            if m:
                symbols[m.group(1)] = int(m.group(2), 16) & 0xFFFF
        return out.read_bytes(), symbols


class DotRun(nh.Launcher):
    """One run of DLTEST. esp: a fake_esp.SiteESP. write_ms: each card write's time beyond its bytes; slow_writes:
    {the write's number (from 0): its extra ms}. pokes: {symbol: 16-bit value} set in the stand-in's page as NET
    starts (slow_yield, a slow launcher)."""

    def __init__(self, binary, symbols, card, esp, steps=(), write_ms=1.0, slow_writes=None, pokes=None,
                 **kw) -> None:
        super().__init__(binary, symbols, card, steps=steps, esp=None, **kw)
        self.sesp = esp
        self.write_ms = write_ms
        self.slow_writes = dict(slow_writes or {})
        self.n_writes = 0
        self.write_times: list[int] = []
        self.word_pokes = dict(pokes or {})
        self.in_run = False
        self.run_for = 0
        self.allocated: list[int] = []                   # DLTEST's pages: NET's, HASH's, the stand-in's

    def p3dos(self) -> bool:
        reason = self.m.alt_l
        ok = super().p3dos()
        if ok and reason == 1 and self.m.de == 0x01BD:
            self.allocated.append(self.m.e)
        return ok

    def now(self) -> int:
        return self.ticks + (self.run_for - self.m.ticks_to_stop if self.in_run else 0)

    # ---- ports

    def input(self, port: int) -> int:
        if port == 0x133B:
            return self.sesp.status(self.now())
        if port == 0x143B:
            return self.sesp.read(self.now())
        if port == 0x253B and self.selected in (0x1E, 0x1F):
            line = int(self.now() // T_LINE) % 312
            return line >> 8 if self.selected == 0x1E else line & 255
        return super().input(port)

    def output(self, port: int, value: int) -> None:
        if port == 0x133B:
            self.sesp.write(self.now(), value)
            return
        super().output(port, value)

    def interrupt(self) -> None:
        """IM2 as DLTEST sets it (no hardware IM2 mode): the vector at I x 256 + 0xFF."""
        m = self.m
        if not m.iff1 or m._Z80State__int_mode.tolist()[0] != 2:
            return
        table = m.i << 8 | 0xFF
        if m.halted:
            m.halted = False
            m.pc = (m.pc + 1) & 0xFFFF
        m.iff1 = m.iff2 = 0
        m.sp = (m.sp - 2) & 0xFFFF
        m.memory[m.sp] = m.pc & 0xFF
        m.memory[(m.sp + 1) & 0xFFFF] = m.pc >> 8
        m.pc = m.memory[table] | m.memory[(table + 1) & 0xFFFF] << 8

    # ---- NextZXOS

    def name_at(self, what: str) -> str:
        at = self.address(what)
        self.buffer(at, 1, what)
        if self.m.a != ord("*"):
            self.problems.append(f"{what} on drive {self.m.a:#x}")
        return self.string(at)

    def esxdos(self, function: int):
        m, card = self.m, self.card
        if function == 0xAC:                                 # F_STAT
            name = self.name_at("F_STAT")
            self.calls.append(("0xac", name))
            path = card.find(name)
            if path is None or path.is_dir():
                return 5
            m.set_memory_block(m.de, b"*\x81" + bytes((nh.FILE_ATTR,)) + bytes(4) + path.stat().st_size.to_bytes(4, "little"))
            return None
        if function == 0xAD:                                 # F_UNLINK
            name = self.name_at("F_UNLINK")
            self.calls.append(("0xad", name))
            path = card.find(name)
            if path is None or path.is_dir():
                return 5
            if any(e[1] == path for e in self.handles.values()):
                self.problems.append(f"{name} deleted while open")
            path.unlink()
            return None
        if function == 0xAA:                                 # F_MKDIR
            name = self.name_at("F_MKDIR")
            self.calls.append(("0xaa", name))
            if card.find(name) is not None:
                return 18
            folder, leaf = card.parent_and_name(name)
            if folder is None:
                return 5
            (folder / leaf).mkdir()
            return None
        if function == 0x9A and m.b == 0x0A:                 # F_OPEN to write, the file kept, from its start
            name = self.name_at("a name")
            self.calls.append(("0x9a", name))
            path = card.find(name)
            if path is None:
                folder, leaf = card.parent_and_name(name)
                if folder is None:
                    return 5
                path = folder / leaf
                path.write_bytes(b"")
            handle = next(h for h in range(1, 256) if h not in self.handles)
            self.handles[handle] = ["file", path, bytearray(path.read_bytes()), 0, 0x0A]
            m.a = handle
            self.ticks += 2 * MS
            return None
        if function == 0x9E:                                 # F_WRITE: its time
            n = m.bc
            extra = self.slow_writes.get(self.n_writes, 0)
            t = int(self.write_ms * MS + n * T_PER_BYTE + extra * MS)
            self.write_times.append(t)
            self.n_writes += 1
            self.ticks += t
        if function == 0x9D:
            self.ticks += m.bc * T_PER_BYTE // 2 + MS // 2
        return super().esxdos(function)

    # ---- running

    def run(self, argument: str | None = None, limit_seconds: float = 600.0) -> "DotRun":
        m = self.m
        if argument is None:
            m.hl = 0
        else:
            m.set_memory_block(nh.ARGS_AT, argument.encode("latin-1") + b"\r")
            m.hl = nh.ARGS_AT
            self.basic[10] = bytes(m.memory[0x4000:0x6000])
        m.pc = nh.RETURN_AT + 1
        m.sp = nh.ENTRY_SP - 2
        m.set_memory_block(m.sp, nh.RETURN_AT.to_bytes(2, "little"))
        m.iff1 = m.iff2 = 1
        m.i = 0x3F
        limit = int(limit_seconds * 28_000_000)
        frames_at = self.symbols["frames"]
        poked = False
        while True:
            if self.ticks > limit:
                raise nh.Hung(f"no return after {self.ticks} T-states, at {m.pc:#06x}")
            if not poked and self.word_pokes and self.mmu[4] in self.taken and m.i == 0x80:
                for name, value in self.word_pokes.items():     # (once the stand-in's page is set up)
                    a = self.symbols[name]
                    m.memory[a] = value & 255
                    m.memory[a + 1] = value >> 8
                poked = True
            self.run_for = max(1, min(nh.FRAME, self.next_frame - self.ticks))
            m.ticks_to_stop = self.run_for
            self.in_run = True
            m.run()
            self.in_run = False
            self.ticks += self.run_for - m.ticks_to_stop
            self.step_due()
            if self.ticks >= self.next_frame and m.pc not in (0x0008, 0x0010, nh.RETURN_AT):
                while self.ticks >= self.next_frame + nh.FRAME:     # frames that passed in a NextZXOS call
                    self.next_frame += nh.FRAME
                    if m.iff1 and m.i == 0x80:
                        v = (m.memory[frames_at] | m.memory[frames_at + 1] << 8) + 1
                        m.memory[frames_at] = v & 255
                        m.memory[frames_at + 1] = (v >> 8) & 255
                if not m.int_disabled:
                    self.next_frame += nh.FRAME
                    self.interrupt()
                    continue
                self.next_frame = self.ticks + 1
            if m.pc == nh.RETURN_AT:
                break
            if m.pc == 0x0008:
                back = m.memory[m.sp] | m.memory[m.sp + 1] << 8
                m.sp += 2
                code = self.esxdos(m.memory[back])
                if code is None:
                    m.f &= ~1
                elif code == "p3ok":
                    m.f |= 1
                elif code == "p3fail":
                    m.f &= ~1
                else:
                    m.a = code
                    m.f |= 1
                m.pc = back + 1
                continue
            if m.pc == 0x0010:
                if 0x2000 <= m.sp < 0x4000:
                    self.problems.append("RST $10 on a stack in the 8K")
                self.printed += "\n" if m.a == 13 else chr(m.a)
                m.pc = m.memory[m.sp] | m.memory[m.sp + 1] << 8
                m.sp += 2
                continue
            slot = m.pc >> 13
            ours = slot in (2, 3) and self.mmu[slot] in self.taken
            if m.halted or not (0x2000 <= m.pc < 0x4000 or 0x8000 <= m.pc or ours):
                raise nh.Hung(f"stopped at {m.pc:#06x}")
        self.error = None
        return self

    def var(self, name: str, size: int = 2) -> int:
        """A variable of NET's (0x6000) or the stand-in's (0x8000), from its page after the run."""
        a = self.symbols[name]
        page, base = (self.allocated[0], 0x6000) if a < 0x8000 else (self.allocated[2], 0x8000)
        data = self.page(page)
        return int.from_bytes(data[a - base:a - base + size], "little")


def site_file(n: int, seed: int = 1) -> bytes:
    """tools/dltest_serve.py's test file, its first n bytes: xorshift32 from 1, each value's low byte."""
    x, out = seed, bytearray(n)
    for i in range(n):
        x ^= (x << 13) & 0xFFFFFFFF
        x ^= x >> 17
        x ^= (x << 5) & 0xFFFFFFFF
        out[i] = x & 255
    return bytes(out)
