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
from fake_esp import MS, WAITS

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "firmware" / "dltest.asm"
FRAME = int(nh.FRAME / WAITS)          # 20 ms in the emulator's T-states (no waits), as fake_esp counts time
T_PER_BYTE = int(137 / WAITS)          # a card write, a byte (205K a second, as INSTALL.NEX measured)
T_LINE = FRAME / 312
STACK_TOP = 0xA000                     # DLTEST's stack, in the stand-in's page


def assemble(*defines: str) -> tuple[bytes, dict[str, int]]:
    """DLTEST and its symbols; defines: sjasmplus's -D, such as UPD_TEST."""
    with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as d:
        out, sym = Path(d) / "DLTEST", Path(d) / "dltest.sym"
        subprocess.run(["sjasmplus", "--nologo", *(f"-D{x}" for x in defines), f"--raw={out}", f"--sym={sym}",
                        str(SOURCE)], check=True,
                       capture_output=True, cwd=SOURCE.parent)
        symbols = {}
        for line in sym.read_text().splitlines():
            m = re.match(r"(\S+): EQU 0x([0-9A-Fa-f]+)", line)
            if m:
                symbols[m.group(1)] = int(m.group(2), 16) & 0xFFFF
        return out.read_bytes(), symbols


class DotRun(nh.Launcher):
    """One run of DLTEST. esp: a fake_esp.SiteESP (its waits set the CPU's speed against the wire and the clock).
    The card as the owner's KS3 showed it (2026-12-01: 906 writes of 2K, the longest 28.6 ms; then 1,209 of 1K, the
    longest 62.8 ms, an F_SYNC 33 ms): a write takes 1 ms and 205K a second, every 16th 8 ms more, about one in 13
    55 ms more and one in 97 80 ms more; an F_SYNC 10 ms, every 4th 23 ms more.
    write_ms: each write's time beyond its bytes; slow_writes: {the write's number (from 0): its extra ms}, or a
    function of the number; pokes: {symbol: 16-bit value} set in the stand-in's page as NET starts (slow_yield, a
    slow launcher; cancel_after)."""

    def __init__(self, binary, symbols, card, esp, steps=(), write_ms=1.0, slow_writes=None, pokes=None,
                 card_spikes=True, **kw) -> None:
        super().__init__(binary, symbols, card, steps=steps, esp=None, **kw)
        self.sesp = esp
        self.frame = int(nh.FRAME / esp.waits)
        self.ms = esp.ms
        self.t_per_byte = int(137 / esp.waits)
        self.t_line = self.frame / 312
        self.card_spikes = card_spikes
        self.write_ms = write_ms
        self.slow_writes = slow_writes if callable(slow_writes) else dict(slow_writes or {}).get
        self.n_writes = 0
        self.write_times: list[int] = []
        self.word_pokes = dict(pokes or {})
        self.in_run = False
        self.run_for = 0
        self.last_look = 0
        self.longest_look = (0, 0, 0)                    # the longest between two looks at the UART: T, PC, when
        self.pending = False
        self.syncs = 0
        self.stack_low = STACK_TOP                       # the lowest byte of the stand-in's stack written
        self.m.mark_addrs(STACK_TOP - 0x200, 0x200, self.m.WRITE_MARK)
        self.break_at: int | None = None                 # T-states: BREAK pressed then, held 10 frames
        self.allocated: list[int] = []                   # DLTEST's pages: NET's, HASH's, the stand-in's

    def on_write(self, addr: int, value: int) -> None:
        if STACK_TOP - 0x200 <= addr < STACK_TOP and 0x8000 <= self.m.sp <= STACK_TOP and len(self.allocated) > 2 \
                and self.mmu[4] == self.allocated[2]:
            self.stack_low = min(self.stack_low, addr)
        super().on_write(addr, value)

    def p3dos(self) -> bool:
        reason, bank = self.m.alt_l, self.m.de == 0x01BD
        ok = super().p3dos()
        if ok and reason == 1 and bank:
            self.allocated.append(self.m.e)
        return ok

    def now(self) -> int:
        return self.ticks + (self.run_for - self.m.ticks_to_stop if self.in_run else 0)

    # ---- ports

    def input(self, port: int) -> int:
        if port == 0x133B:
            now = self.now()
            gap = now - self.last_look
            self.last_look = now
            a = self.symbols["upd_rx"]                 # (while an answer comes)
            if gap > self.longest_look[0] and self.mmu[4] in self.taken and self.m.memory[a]:
                self.longest_look = (gap, self.m.pc, now)
            return self.sesp.status(now)
        if port == 0x143B:
            return self.sesp.read(self.now())
        if port == 0x253B and self.selected in (0x1E, 0x1F):
            line = int(self.now() // self.t_line) % 312
            return line >> 8 if self.selected == 0x1E else line & 255
        return super().input(port)

    def output(self, port: int, value: int) -> None:
        if port == 0x133B:
            self.sesp.write(self.now(), value)
            return
        super().output(port, value)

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
            self.ticks += 2 * self.ms
            return None
        if function == 0x9C:                                 # F_SYNC: the file as written so far, on the card
            entry = self.handles.get(m.a)
            if entry is None or entry[0] != "file":
                self.problems.append(f"F_SYNC on handle {m.a}")
                return 13
            entry[1].write_bytes(bytes(entry[2]))
            self.syncs += 1
            self.ticks += int((10 + (23 if self.card_spikes and self.syncs % 4 == 0 else 0)) * self.ms)
            return None
        if function == 0x9E:                                 # F_WRITE: its time
            n, k = m.bc, self.n_writes
            extra = self.slow_writes(k, 0) or 0
            if self.card_spikes:
                extra += (8 if k % 16 == 15 else 0) + (55 if k * 7919 % 13 == 6 else 0) + (80 if k % 97 == 50 else 0)
            t = int(self.write_ms * self.ms + n * self.t_per_byte + extra * self.ms)
            self.write_times.append(t)
            self.n_writes += 1
            self.ticks += t
        if function == 0x9D:
            self.ticks += m.bc * self.t_per_byte // 2 + self.ms // 2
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
            if self.break_at is not None and self.ticks >= self.break_at:
                self.key_now, self.key_from, self.key_until = ("key", "caps+space"), self.ticks, self.ticks + 10 * nh.FRAME
                self.break_at = None
            self.run_for = max(1, min(self.frame, self.next_frame - self.ticks, 100 if self.pending else self.frame))
            m.ticks_to_stop = self.run_for
            self.in_run = True
            m.run()
            self.in_run = False
            self.ticks += self.run_for - m.ticks_to_stop
            if m.pc in self.muls:
                self.do_mul()
                continue
            self.step_due()
            if self.ticks >= self.next_frame:              # the frame interrupt, held by the Next's IM2 mode
                while self.ticks >= self.next_frame + self.frame:   # (frames in a NextZXOS call: counted there)
                    self.next_frame += self.frame
                    if m.i == 0x80 and self.nextregs.get(0xC0, 0) & 1:
                        v = (m.memory[frames_at] | m.memory[frames_at + 1] << 8) + 1
                        m.memory[frames_at] = v & 255
                        m.memory[frames_at + 1] = (v >> 8) & 255
                self.next_frame += self.frame
                self.pending = True
            if self.pending and m.iff1 and not m.int_disabled and m.pc not in (0x0008, 0x0010, nh.RETURN_AT):
                self.pending = False
                self.interrupt()
                continue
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
            if m.pc in self.traps:
                self.do_trap()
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


def with_file(binary: bytes, symbols: dict[str, int], data: bytes) -> bytes:
    """DLTEST made to expect this file for a URL given (its size and BLAKE2s-256 in place of the 1 MB test file's)."""
    import hashlib
    b = bytearray(binary)
    at = symbols["lan_want"] - 0x2000
    b[at:at + 4] = len(data).to_bytes(4, "little")
    b[at + 4:at + 36] = hashlib.blake2s(data).digest()
    return bytes(b)


def site_file(n: int, seed: int = 1) -> bytes:
    """tools/dltest_serve.py's test file, its first n bytes: xorshift32 from 1, each value's low byte."""
    x, out = seed, bytearray(n)
    for i in range(n):
        x ^= (x << 13) & 0xFFFFFFFF
        x ^= x >> 17
        x ^= (x << 5) & 0xFFFFFFFF
        out[i] = x & 255
    return bytes(out)
