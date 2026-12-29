"""firmware/nxc.asm (c:/dot/NXC, the NXC Games launcher) on a Z80 emulator (the `z80` package), with what NextZXOS gives
a dot command faked, as tests/nexclash_harness.py and tests/install_harness.py fake it: the first 8K at 0x2000 and the
file left open for M_GETHANDLE; a host folder as the card (install_harness.Card: names without regard to case, 193
characters at most, F_CHDIR, long names from F_READDIR); IDE_BANK (total, alloc, reserve, free; pages from a 1MB
Next's top, 0 to 23 NextZXOS's), IDE_INTEGER_VAR; RST $10's printing; the MMU's eight slots of 8K pages, Layer 2's
first palette and clip window through NextREGs; the frame interrupt 50 times a second of 28 MHz in the Next's IM2
mode, which holds one that comes while interrupts are off until they are on again (zxnext.vhd's im2 peripheral: the
frame's is not a pulse in that mode); the keyboard and a Kempston joystick by time. An address given to esxDOS from the launcher (above 0x4000) must
be in HL and IX both, as it runs as part of a dot command (HL) but a program would give IX; M_P3DOS is never called
on a stack in the dot command's 8K, nor RST $10. BASIC's memory, paging, NextREGs, palette and clip are recorded at
the start and checked at the end (clean())."""
from __future__ import annotations

import os
import re
import subprocess
import tempfile
from pathlib import Path

try:
    import z80
except ImportError:
    z80 = None

from install_harness import Card
from nexclash_harness import short_names

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "firmware" / "nxc.asm"
LOAD_AT = 0x2000
FIRST_PART = 8192
ARGS_AT = 0x5D00
RETURN_AT = 0xFFF0
ENTRY_SP = 0xFF00
OWN_HANDLE = 200
FRAME = 560_000
NAME_MAX = 193
BASIC_MMU = [0xFF, 0xFF, 10, 11, 4, 5, 0, 1]
DIR_ATTR, FILE_ATTR = 0x10, 0x20
KEYS = {"caps": (0xFE, 0), "z": (0xFE, 1), "x": (0xFE, 2), "c": (0xFE, 3), "v": (0xFE, 4),
        "a": (0xFD, 0), "s": (0xFD, 1), "d": (0xFD, 2), "f": (0xFD, 3), "g": (0xFD, 4),
        "q": (0xFB, 0), "w": (0xFB, 1), "e": (0xFB, 2), "r": (0xFB, 3), "t": (0xFB, 4),
        "1": (0xF7, 0), "2": (0xF7, 1), "3": (0xF7, 2), "4": (0xF7, 3), "5": (0xF7, 4),
        "0": (0xEF, 0), "9": (0xEF, 1), "8": (0xEF, 2), "7": (0xEF, 3), "6": (0xEF, 4),
        "p": (0xDF, 0), "o": (0xDF, 1), "i": (0xDF, 2), "u": (0xDF, 3), "y": (0xDF, 4),
        "enter": (0xBF, 0), "l": (0xBF, 1), "k": (0xBF, 2), "j": (0xBF, 3), "h": (0xBF, 4),
        "space": (0x7F, 0), "sym": (0x7F, 1), "m": (0x7F, 2), "n": (0x7F, 3), "b": (0x7F, 4)}
# A Kempston joystick's bits: fire is B on a Mega Drive pad, then C, A and START above it
JOY = {"joy_right": 1, "joy_left": 2, "joy_down": 4, "joy_up": 8, "joy_fire": 0x10, "joy_c": 0x20, "joy_a": 0x40,
       "joy_start": 0x80}


def joystick1(nr05: int, value: int) -> int:
    """Port $1F as joystick 1's mode (NextREG $05: bits 7 and 6, and bit 3 above them) lets it through, as the
    Next's core does (zxnext.vhd's port_1f_hw_en): Kempston 1 (001) bits 0 to 5 only, Mega Drive 1 (101) all eight,
    any other mode none (a Sinclair or cursor mode gives keys, I/O mode its pins to another device); and with neither
    joystick in 001 or 101 (joystick 2's mode: bits 5 and 4, and bit 1) the port is not decoded and reads $FF."""
    mode = (nr05 >> 6) & 3 | (nr05 >> 1) & 4
    other = (nr05 >> 4) & 3 | (nr05 << 1) & 4
    if mode not in (1, 5) and other not in (1, 5):
        return 0xFF
    return value & 0x3F if mode == 1 else value if mode == 5 else 0


class Hung(AssertionError):
    pass


class PowerCut(Exception):
    """A test's power cut at an esxDOS call: the card keeps what was on it before that call."""


class FakeESP:
    """The Next's Wi-Fi chip (AT firmware, one connection) as `.nxc check` uses it, on the UART: AT, ATE0/ATE1,
    AT+CIPMUX=0, AT+CIPSTART, AT+CIPSEND and the request, the answer as +IPD,N: pieces then CLOSED, AT+CIPCLOSE.
    files: {path: body} served 200 with a Content-Length; any other path a 404 page; answers: {path: raw bytes} sent
    as they are. connect False: CIPSTART fails. Bytes are there to read at once."""

    def __init__(self, files=None, answers=None, echo=True, connect=True) -> None:
        self.files = dict(files or {})
        self.answers = dict(answers or {})
        self.echo = echo
        self.echo_at_start = echo
        self.connect = connect
        self.rx = bytearray()
        self.line = bytearray()
        self.send_left = 0
        self.request = bytearray()
        self.requests: list[bytes] = []
        self.commands: list[bytes] = []
        self.connected = False

    def write(self, b: int) -> None:
        if self.send_left:
            self.request.append(b)
            self.send_left -= 1
            if not self.send_left:
                self.sent()
            return
        if self.echo:
            self.rx.append(b)
        self.line.append(b)
        if self.line.endswith(b"\r\n"):
            self.command(bytes(self.line[:-2]))
            self.line.clear()

    def command(self, c: bytes) -> None:
        self.commands.append(c)
        ok, error = b"\r\nOK\r\n", b"\r\nERROR\r\n"
        if c in (b"AT", b"AT+CIPMUX=0"):
            self.rx += ok
        elif c == b"ATE0":
            self.echo = False
            self.rx += ok
        elif c == b"ATE1":
            self.echo = True
            self.rx += ok
        elif c.startswith(b"AT+CIPSTART="):
            if self.connect:
                self.connected = True
                self.rx += b"CONNECT\r\n" + ok
            else:
                self.rx += b"DNS Fail\r\n" + error
        elif c.startswith(b"AT+CIPSEND="):
            if self.connected:
                self.send_left = int(c[11:])
                self.request.clear()
                self.rx += ok + b"> "
            else:
                self.rx += b"link is not valid" + error
        elif c == b"AT+CIPCLOSE":
            self.rx += (b"CLOSED" + ok) if self.connected else error
            self.connected = False
        else:
            self.rx += error

    def sent(self) -> None:
        import nxc_check
        self.requests.append(bytes(self.request))
        self.rx += b"\r\nRecv %d bytes\r\n\r\nSEND OK\r\n" % len(self.request)
        path = self.request.split(b" ")[1].decode() if self.request.count(b" ") > 1 else ""
        if path in self.answers:
            raw = self.answers[path]
        elif path in self.files:
            body = self.files[path]
            raw = b"HTTP/1.1 200 OK\r\nConnection: close\r\nContent-Length: %d\r\nServer: GitHub.com\r\n\r\n" % len(body) + body
        else:
            page = b"<!DOCTYPE html>\n<html><head><title>Page not found</title></head></html>\n"
            raw = b"HTTP/1.1 404 Not Found\r\nContent-Length: %d\r\n\r\n" % len(page) + page
        if raw is not None:
            self.rx += nxc_check.esp_frames(raw)
            self.connected = False


def assemble() -> tuple[bytes, dict[str, int]]:
    """NXC and its symbols, as the one sjasmplus command builds it."""
    with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as d:
        out, sym = Path(d) / "NXC", Path(d) / "nxc.sym"
        subprocess.run(["sjasmplus", "--nologo", f"--raw={out}", f"--sym={sym}", str(SOURCE)], check=True,
                       capture_output=True, cwd=SOURCE.parent)
        symbols = {}
        for line in sym.read_text().splitlines():
            m = re.match(r"(\S+): EQU 0x([0-9A-Fa-f]+)", line)
            if m:
                symbols[m.group(1)] = int(m.group(2), 16) & 0xFFFF
        return out.read_bytes(), symbols


def default_palette() -> list[tuple[int, int]]:
    """Layer 2's first palette as a Next starts: each index its RGB332, the ninth bit the OR of blue's two."""
    return [(i, 1 if i & 3 else 0) for i in range(256)]


class Launcher:
    """One run of the dot command. steps: what the player does, in order, each ("key", name or "caps+6"...,
    frames held) or ("wait", frames); before each a picture of Layer 2 is kept in `shots`."""

    def __init__(self, binary: bytes, symbols: dict[str, int], card: Card, steps=(), cwd: str = "/",
                 pages: int = 72, total: int | None = 96, reserved=(), gap: int = 30, esp: FakeESP | None = None,
                 read_only=(), opts: int = 0, pokes=None, pad: int = 0, nr05: int = 0x81) -> None:
        if "opts" in symbols:                           # the ident and the counts on start: off unless a test asks;
            binary = bytearray(binary)                  # pokes: other variables of the launcher's, set as it starts
            for name, value in dict(pokes or {}, opts=opts).items():
                binary[FIRST_PART + symbols[name] - 0x8000] = value
            binary = bytes(binary)
        self.binary = binary
        self.symbols = symbols
        self.card = card
        card.start_in(cwd)
        self.steps = list(steps)
        self.gap = gap
        self.pad = pad                                  # joystick bits down all along (a stuck button; 0xFF: no joystick)
        self.nr05 = nr05                                # NextREG $05 as the card's configuration set it: joystick 1's mode
                                                        # (0x81: cursor and the scandoubler, as the owner's cards have it)
        self.total = total
        top = (total or 96) - 1
        self.free_pages = [p for p in range(top, 23, -1) if p not in reserved][:pages]
        self.taken: list[int] = []
        self.esp = esp
        self.read_only = {n.lower() for n in read_only}     # names the card will not let be written (a full card)
        self.fail = None                                 # fail(launcher, function, name): an error code, "cut", or None
        self.traps: dict = {}                            # address: fn(launcher), run there in place of the code, then RET
        self.muls: set[int] = set()                      # where a MUL D,E may be (mul_at): done here
        self.mul_count = 0
        self.date = None                                 # M_GETDATE's (year, month, day); None: no clock
        self.free_blocks = 1 << 22                       # F_GETFREE: 2GB free
        self.uart_prescaler: list[int] = []
        self.bank_calls: list[tuple[int, int]] = []
        self.peak = 0
        self.problems: list[str] = []
        self.own_path = card.find("c:/dot/NXC")         # the command's own file, open as NextZXOS has it; its bytes
        self.own_data = bytearray(binary)               # are the launcher under test's, whatever the card's file holds
        self.handles: dict[int, list] = {OWN_HANDLE: ["file", self.own_path, self.own_data, FIRST_PART, 1]}
        self.calls: list[tuple[str, str]] = []
        self.integer_vars: dict[int, int] = {}
        self.printed = ""
        self.shots: list[list[bytes]] = []
        self.regs_at: list[tuple[dict, list]] = []
        self.mems: list[bytes] = []
        self.pages_at: list[dict[int, bytes]] = []
        self.ticks = 0
        self.next_frame = FRAME
        self.held = False                                # a frame's interrupt waiting for interrupts to be on
        self.key_now: tuple | None = None
        self.key_until = 0
        self.next_step_at = None                         # from the launcher's first look at the keys
        self.first_look = None
        self.selected = 0
        self.nextregs = {0x07: 0, 0x12: 9, 0x13: 12, 0x14: 0xE3, 0x15: 0x01, 0x16: 0, 0x17: 0, 0x40: 0, 0x43: 0,
                         0x4A: 0, 0x68: 0, 0x69: 0, 0x6B: 0, 0x70: 0, 0x71: 0, 0xC0: 0, 0xC4: 1, 0xC5: 0, 0xC6: 0}
        self.palette = default_palette()
        self.palette[5] = (0x12, 1)                     # a BASIC program's own colour, to be put back
        self.pal_second = False
        self.clip = [0, 255, 0, 191]
        self.clip_at = 0
        self.mmu = list(BASIC_MMU)
        self.aliased: set[int] = set()
        self.store: dict[int, bytearray] = {}
        self.layer2_seen = False
        m = z80.Z80Machine()
        self.m = m
        for page in (10, 11, 4, 5, 0, 1):
            self.store[page] = bytearray(((i * 7 + page * 13) ^ (i >> 8)) & 255 for i in range(8192))
        m.set_memory_block(0, bytes((0xC7,)) * 0x2000)      # DivMMC's ROM: nothing runs here
        m.set_memory_block(LOAD_AT, binary[:FIRST_PART])
        for slot in range(2, 8):
            m.set_memory_block(slot * 0x2000, bytes(self.store[self.mmu[slot]]))
        m.set_memory_block(RETURN_AT, bytes((0x76, 0xED, 0x56, 0xC3)) + LOAD_AT.to_bytes(2, "little"))   # HALT; IM 1, JP
        self.basic = {page: bytes(m.memory[slot * 0x2000:(slot + 1) * 0x2000]) for slot, page in enumerate(self.mmu) if slot >= 2}
        self.nextregs[0x05] = self.nr05
        self.basic_regs = dict(self.nextregs)
        self.basic_palette = list(self.palette)
        self.basic_clip = list(self.clip)
        m.set_output_callback(self.output)
        m.set_input_callback(self.input)
        m.set_write_callback(self.on_write)
        m.set_breakpoint(0x0008)
        m.set_breakpoint(0x0010)
        m.set_breakpoint(RETURN_AT)

    # ---- memory and ports

    def page_in(self, slot: int, page: int) -> None:
        m = self.m
        old = self.mmu[slot]
        if old == page:
            return
        if old != 0xFF:
            self.store[old] = bytearray(m.memory[slot * 0x2000:(slot + 1) * 0x2000])
            for other, there in enumerate(self.mmu):         # the same page in another slot: written through this one
                if there == old and other != slot:
                    m.set_memory_block(other * 0x2000, bytes(self.store[old]))
        if page in self.mmu:
            other = self.mmu.index(page)                # two slots on one page: keep them the same
            self.store[page] = bytearray(m.memory[other * 0x2000:(other + 1) * 0x2000])
        m.set_memory_block(slot * 0x2000, bytes(self.store.setdefault(page, bytearray(0x2000))))
        self.mmu[slot] = page
        if slot == 2 and self.muls:
            self.arm_muls()
        for s in range(2, 8):                                # slots showing one page: a write to one is a write to all
            shared = self.mmu.count(self.mmu[s]) > 1
            if shared != (s in self.aliased):
                (m.mark_addrs if shared else m.unmark_addrs)(s * 0x2000, 0x2000, m.WRITE_MARK)
                (self.aliased.add if shared else self.aliased.discard)(s)

    def on_write(self, addr: int, value: int) -> None:
        m = self.m
        m.memory[addr] = value
        slot = addr >> 13
        for other in self.aliased:
            if other != slot and self.mmu[other] == self.mmu[slot]:
                m.memory[other * 0x2000 | addr & 0x1FFF] = value

    def page(self, page: int) -> bytes:
        if page in self.mmu:
            slot = self.mmu.index(page)
            return bytes(self.m.memory[slot * 0x2000:(slot + 1) * 0x2000])
        return bytes(self.store.get(page, bytes(0x2000)))

    def output(self, port: int, value: int) -> None:
        if port == 0x243B:
            self.selected = value
            return
        if port == 0x133B:                               # the UART: a byte to the Wi-Fi chip
            if self.esp is not None:
                self.esp.write(value)
            return
        if port in (0x143B, 0x153B):                     # its prescaler, its control
            self.uart_prescaler.append(value) if port == 0x143B else None
            return
        if port != 0x253B:
            if port & 0xFF not in (0xFE,):
                self.problems.append(f"port {port:#06x} written")
            return
        r = self.selected
        if 0x50 <= r <= 0x57:
            slot = r - 0x50
            if slot < 2:
                self.problems.append(f"MMU{slot} written")
                return
            if value not in self.taken and value not in (10, 11, 4, 5, 0, 1):
                self.problems.append(f"page {value} mapped, not taken")
            self.page_in(slot, value)
            return
        if r == 0x40:
            self.nextregs[r] = value
            self.pal_second = False
        elif r == 0x41:
            self.pal_write(value, 1 if value & 3 else 0)
        elif r == 0x44:
            if not self.pal_second:
                self.pal_first, self.pal_second = value, True
            else:
                self.pal_write(self.pal_first, value)
                self.pal_second = False
        elif r == 0x18:
            self.clip[self.clip_at] = value
            self.clip_at = (self.clip_at + 1) & 3
        elif r == 0x1C:
            if value & 1:
                self.clip_at = 0
        else:
            self.nextregs[r] = value
            if r == 0x69 and value & 0x80:
                self.layer2_seen = True

    def pal_write(self, high: int, low: int) -> None:
        if self.nextregs.get(0x43, 0) & 0x70 != 0x10:
            self.problems.append("a palette other than Layer 2's first written")
        index = self.nextregs[0x40]
        self.palette[index] = (high, low & 0x81)
        if not self.nextregs.get(0x43, 0) & 0x80:
            self.nextregs[0x40] = (index + 1) & 255

    def input(self, port: int) -> int:
        if port == 0x253B:
            r = self.selected
            if 0x50 <= r <= 0x57:
                return self.mmu[r - 0x50]
            if r == 0x41:
                return self.palette[self.nextregs[0x40]][0]
            if r == 0x44:
                return self.palette[self.nextregs[0x40]][1]
            if r == 0x18:
                return self.clip[self.clip_at]
            if r == 0x1C:
                return self.clip_at
            return self.nextregs.get(r, 0)
        if port & 0xFF == 0xFE:
            if self.next_step_at is None:
                self.next_step_at = self.ticks + self.gap * FRAME
                self.first_look = len(self.calls)        # the calls made before the list was there to see
            value = 0x1F
            if self.key_now and self.key_now[0] in ("key", "hold"):
                names = self.key_now[1].split("+")
                if len(names) > 1 and self.ticks < self.key_from + FRAME // 2:
                    names = names[:-1]                   # a shift is held first, as a person does
                for name in names:
                    if name in KEYS:
                        row, bit = KEYS[name]
                        if not (port >> 8) & (row ^ 0xFF):
                            value &= ~(1 << bit)
            return value | 0xE0
        if port == 0x133B:                               # the UART's status: bit 0 a byte waits
            return 1 if self.esp is not None and self.esp.rx else 0
        if port == 0x143B:
            if self.esp is None or not self.esp.rx:
                return 0
            return self.esp.rx.pop(0)
        if port & 0xFF == 0x1F:
            value = self.pad
            if self.key_now and self.key_now[0] in ("key", "hold"):
                for name in self.key_now[1].split("+"):
                    value |= JOY.get(name, 0)
            return joystick1(self.nextregs.get(0x05, 0), value)
        return 0xFF

    def interrupt(self) -> bool:
        """The frame's interrupt. False while it waits: in the Next's IM2 mode, with interrupts off; True once taken, or
        gone (off at NextREG $C4; outside IM2, BASIC's IM 1, which has no handler here and is not modelled)."""
        m = self.m
        if not self.nextregs.get(0xC4, 0) & 1:
            return True
        if m._Z80State__int_mode.tolist()[0] != 2 or not self.nextregs.get(0xC0, 0) & 1:
            return True
        if not m.iff1:
            return False
        table = m.i << 8 | (self.nextregs[0xC0] & 0xE0) | 11 << 1
        if m.halted:
            m.halted = False
            m.pc = (m.pc + 1) & 0xFFFF
        m.iff1 = m.iff2 = 0
        m.sp = (m.sp - 2) & 0xFFFF
        m.memory[m.sp] = m.pc & 0xFF
        m.memory[(m.sp + 1) & 0xFFFF] = m.pc >> 8
        m.pc = m.memory[table] | m.memory[table + 1] << 8
        return True

    # ---- what it does

    def layer2(self) -> list[bytes]:
        """Layer 2 now, 320x256, as 256 rows of palette indices: ten pages from NextREG $12's bank, 32 columns a page."""
        first = self.nextregs.get(0x12, 9) * 2
        pages = [self.page(first + i) for i in range(10)]
        return [bytes(pages[x >> 5][(x & 31) << 8 | y] for x in range(320)) for y in range(256)]

    def snap(self) -> None:
        """Layer 2 as it is shown now, into shots; memory and the launcher's pages with it, into mems and pages_at;
        the NextREGs and Layer 2's palette, into regs_at."""
        self.shots.append(self.layer2())
        self.mems.append(bytes(self.m.memory))
        self.pages_at.append({p: self.page(p) for p in self.taken})
        self.regs_at.append((dict(self.nextregs), list(self.palette)))

    def var(self, name: str, size: int = 2, at: int = -1) -> int:
        """A variable of the launcher's, as it was at shot `at`."""
        a = self.symbols[name]
        return int.from_bytes(self.mems[at][a:a + size], "little")

    def entry(self, i: int, at: int | None = None) -> bytes:
        """The launcher's table (nxc.asm, GT_ENTRY), its i'th: the line's page and offset (3 bytes), the flags, NEEDS (2),
        and VIEW's i'th game (2). As it was at shot `at`, or as it is now."""
        mem = self.m.memory if at is None else self.mems[at]
        page = mem[self.symbols["gt_pages"] + i // 1024]
        data = self.page(page) if at is None else self.pages_at[at].get(page, bytes(0x2000))
        return bytes(data[i % 1024 * 8:i % 1024 * 8 + 8])

    def string(self, address: int) -> str:
        out = bytearray()
        while self.m.memory[address]:
            out.append(self.m.memory[address])
            address += 1
            if len(out) > 1000:
                raise AssertionError("a name with no end")
        return out.decode("latin-1")

    def address(self, what: str) -> int:
        """The address a call gives: HL, as from a dot command; from the launcher IX must be the same."""
        m = self.m
        back = m.memory[m.sp] | m.memory[m.sp + 1] << 8
        if back >= 0x4000 and m.ix != m.hl:
            self.problems.append(f"{what}: HL {m.hl:#06x} and IX {m.ix:#06x} differ")
        return m.hl

    def buffer(self, at: int, size: int, what: str) -> None:
        m = self.m
        back = m.memory[m.sp] | m.memory[m.sp + 1] << 8
        if back < 0x4000 and 0x2000 <= at and at + size <= 0x4000:
            return                                       # the stub's, in its own 8K, as .NEXCLASH has them
        if not (0x4000 <= at and at + size <= 0xC000):
            self.problems.append(f"{what} at {at:#06x}, {size} bytes: NextZXOS is only given 0x4000-0xBFFF")

    def p3dos(self) -> bool:
        m = self.m
        if 0x2000 <= m.sp < 0x4000:
            self.problems.append("M_P3DOS on a stack in the dot command's 8K")
        if self.mmu[6:] != [0, 1]:
            self.problems.append(f"M_P3DOS with MMU6/7 {self.mmu[6:]}")
        if m.c != 7:
            self.problems.append("M_P3DOS without RAM 7")
        if m.de == 0x01C9:                               # IDE_INTEGER_VAR
            if m.alt_h != 1 or m.alt_b != 0:
                self.problems.append("IDE_INTEGER_VAR other than a set of a variable")
            self.integer_vars[m.alt_c] = m.alt_de
            return True
        if m.de != 0x01BD:
            self.problems.append(f"M_P3DOS {m.de:#06x}")
            return False
        reason, page = m.alt_l, m.alt_e
        self.bank_calls.append((reason, page))
        if m.alt_h:
            self.problems.append("IDE_BANK for DivMMC memory")
        if reason == 0:
            if self.total is None:
                return False
            m.e = self.total
            return True
        if reason == 1:
            if not self.free_pages:
                m.a = 7
                return False
            m.e = self.free_pages.pop(0)
            self.taken.append(m.e)
        elif reason == 2:
            if page not in self.free_pages:
                m.a = 7
                return False
            self.free_pages.remove(page)
            self.taken.append(page)
        elif reason == 3:
            if page not in self.taken:
                self.problems.append(f"page {page} given back, not taken")
                return False
            if page in self.mmu:
                self.problems.append(f"page {page} given back while mapped")
            self.taken.remove(page)
            self.free_pages = sorted(self.free_pages + [page], reverse=True)
            return True
        else:
            self.problems.append(f"IDE_BANK reason {reason}")
            return False
        self.peak = max(self.peak, len(self.taken))
        return True

    def esxdos(self, function: int) -> int | str | None:
        """One call: None for success, "p3ok" for +3DOS success (carry set), or the error."""
        m = self.m
        card = self.card
        name = None
        if function in (0x9A, 0xA3, 0xA9, 0xAA, 0xAB, 0xAC, 0xAD, 0xB0):
            at = self.address("a name")
            self.buffer(at, 1, "a name")
            name = self.string(at)
            if m.a != ord("*"):
                self.problems.append(f"call {function:#x} on drive {m.a:#x}")
            if len(name) > NAME_MAX or function == 0xB0 and len(self.string(m.de)) > NAME_MAX:
                return 7
        self.calls.append((f"{function:#x}", name or ""))
        if self.fail:                                    # a test's failure or power cut at this call
            code = self.fail(self, function, name)
            if code == "cut":
                raise PowerCut(function, name)
            if code:
                return code
        first = self.nextregs.get(0x12, 9) * 2                  # NextZXOS may use a little of what is at 0x6000 for
        if self.nextregs.get(0x69, 0) & 0x80 and first <= self.mmu[3] < first + 10:
            self.problems.append(f"call {function:#x} with Layer 2's page {self.mmu[3]} shown at 0x6000")  # a while
        if function == 0x94:
            return "p3ok" if self.p3dos() else "p3fail"     # +3DOS: carry for success
        if function == 0x88:
            m.bc, m.de, m.a = ord("N") << 8 | ord("X"), 0x0209, 0
            return None
        if function == 0x89:                             # M_GETSETDRV
            if m.a == 0:
                m.a = (ord(card.drive) - ord("A")) << 3 | 1
                return None
            drive = chr(ord("A") + (m.a >> 3))
            if drive not in card.drives:
                return 5
            card.directories[card.drive] = card.cur
            card.drive, card.cur = drive, card.directories[drive]
            return None
        if function == 0x8D:
            m.a = OWN_HANDLE
            return None
        if function == 0xA8:
            at = self.address("F_GETCWD")
            text = card.cwd_text()
            m.set_memory_block(at, text.encode() + b"\0")
            return None
        if function == 0xA9:
            path = card.find(name)
            if path is None or not path.is_dir():
                return 5
            card.cur = path
            return None
        if function == 0x8E:                             # M_GETDATE: the RTC, if the test gives one
            if self.date is None:
                return 1
            y, mo, d = self.date
            m.bc = (y - 1980) << 9 | mo << 5 | d
            m.de = 12 << 11
            return None
        if function == 0xB1:                             # F_GETFREE: 512-byte blocks free
            m.bc, m.de = self.free_blocks >> 16, self.free_blocks & 0xFFFF
            return None
        if function == 0xAC:                             # F_STAT, as install_harness has it
            path = card.find(name)
            if path is None:
                return 5
            if path.is_dir():
                return 7
            at = m.de
            self.buffer(at, 11, "F_STAT's buffer")
            m.set_memory_block(at, b"*\x81" + bytes((FILE_ATTR,)) + bytes(4) + path.stat().st_size.to_bytes(4, "little"))
            return None
        if function == 0xAA:                             # F_MKDIR: refused if the name is there
            if card.find(name) is not None:
                return 18
            folder, leaf = card.parent_and_name(name)
            if folder is None:
                return 5
            (folder / leaf).mkdir()
            return None
        if function == 0xAB:                             # F_RMDIR: only an empty folder
            path = card.find(name)
            if path is None:
                return 5
            if not path.is_dir():
                return 7
            if any(path.iterdir()):
                return 9
            if card.cur == path or path in card.cur.parents:
                return 8
            path.rmdir()
            return None
        if function == 0xAD:                             # F_UNLINK
            path = card.find(name)
            if path is None:
                return 5
            if path.is_dir():
                return 7
            if any(e[0] == "file" and e[1] == path for e in self.handles.values()):
                self.problems.append(f"F_UNLINK of {name}, which is open")
            path.unlink()
            return None
        if function == 0xB0:                             # F_RENAME: refused if the new name is there
            to = self.string(m.de)
            self.calls[-1] = (self.calls[-1][0], name + " -> " + to)
            path = card.find(name)
            if path is None:
                return 5
            if any(e[0] == "file" and e[1] == path for e in self.handles.values()):
                return 8                                 # an open file: "Access denied" (NextZXOS 2.09, 2.10, 2.10a)
            if card.find(to) is not None:
                return 18
            folder, leaf = card.parent_and_name(to)
            if folder is None:
                return 5
            path.rename(folder / leaf)
            if path == self.own_path:
                self.own_path = folder / leaf
            return None
        if function == 0x9A:
            mode = m.b
            path = card.find(name)
            if mode == 0x01:
                if path is None:
                    return 5
                if path.is_dir():
                    return 7
                data = bytearray(path.read_bytes())
                if path == self.own_path and OWN_HANDLE not in self.handles:
                    data = self.own_data                 # (closed to be renamed, and opened again)
            elif mode == 0x0E:
                if name.rsplit("/", 1)[-1].lower() in self.read_only:
                    return 24
                if path is None:
                    folder, leaf = card.parent_and_name(name)
                    if folder is None:
                        return 5
                    path = folder / leaf
                if any(e[0] == "file" and e[1] == path for e in self.handles.values()):
                    return 8                             # no open file is written over (NextZXOS 2.10a)
                path.write_bytes(b"")
                data = bytearray()
            else:
                self.problems.append(f"F_OPEN mode {mode:#x}")
                return 10
            handle = self.free_handle()
            self.handles[handle] = ["file", path, data, 0, mode]
            m.a = handle
            return None
        if function == 0xA3:
            path = card.find(name)
            if path is None or not path.is_dir():
                return 5
            if m.b not in (0, 0x10):
                self.problems.append(f"F_OPENDIR mode {m.b:#x}")
            entries = sorted(os.listdir(path))
            shorts = short_names(entries)                    # B 0: 8.3 names, in the same order
            listed = [] if path in card.drives.values() else [(DIR_ATTR, ".", 0), (DIR_ATTR, "..", 0)]
            for e in entries:
                size = 0 if (path / e).is_dir() else (path / e).stat().st_size
                listed.append((DIR_ATTR if (path / e).is_dir() else FILE_ATTR, e if m.b & 0x10 else shorts[e], size))
            handle = self.free_handle()
            self.handles[handle] = ["dir", path, listed, 0, m.b]
            m.a = handle
            return None
        entry = self.handles.get(m.a)
        if entry is None:
            self.problems.append(f"call {function:#x} on handle {m.a}, not open")
            return 13
        if function == 0x9B:
            if entry[0] == "file" and entry[4] != 0x01:
                entry[1].write_bytes(bytes(entry[2]))
            del self.handles[m.a]
            return None
        if function == 0xA4:
            at = self.address("F_READDIR")
            if entry[3] >= len(entry[2]):
                m.a = 0
                return None
            attr, leaf, size = entry[2][entry[3]]
            entry[3] += 1
            data = bytes((attr,)) + leaf.encode("latin-1") + b"\0" + b"\x21\x5d\x7d\xa5" + size.to_bytes(4, "little")
            self.buffer(at, len(data), "F_READDIR's buffer")
            m.set_memory_block(at, data)
            m.a = 1
            return None
        if function == 0xA1:
            at = self.address("F_FSTAT")
            self.buffer(at, 11, "F_FSTAT's buffer")
            m.set_memory_block(at, b"*\x81" + bytes((FILE_ATTR,)) + bytes(4) + len(entry[2]).to_bytes(4, "little"))
            return None
        if function == 0x9F:
            back = m.memory[m.sp] | m.memory[m.sp + 1] << 8
            mode = m.l if back < 0x4000 else m.ix & 0xFF
            if mode != 0 or (back >= 0x4000 and m.l != 0):
                self.problems.append("a seek not from the start")
            entry[3] = min(m.bc << 16 | m.de, len(entry[2]))
            return None
        if function == 0x9D:
            at = self.address("F_READ")
            self.buffer(at, m.bc, "F_READ's buffer")
            data = bytes(entry[2][entry[3]:entry[3] + m.bc])
            m.set_memory_block(at, data)
            entry[3] += len(data)
            m.bc = len(data)
            slot = at >> 13                                  # a page shown in two slots: both see it
            for other, page in enumerate(self.mmu):
                if page == self.mmu[slot] and other != slot and page != 0xFF:
                    m.set_memory_block(other * 0x2000, bytes(m.memory[slot * 0x2000:(slot + 1) * 0x2000]))
            return None
        if function == 0x9E:
            at = self.address("F_WRITE")
            self.buffer(at, m.bc, "F_WRITE's buffer")
            data = bytes(m.memory[at:at + m.bc])
            entry[2][entry[3]:entry[3] + len(data)] = data
            entry[3] += len(data)
            return None
        raise AssertionError(f"esxDOS call {function:#x}")

    # ---- running

    def step_due(self) -> None:
        """The player's next step, when the last is done and the gap after it is over."""
        if self.key_now is not None:
            if self.ticks >= self.key_until:
                self.key_now = None
                self.next_step_at = self.ticks + self.gap * FRAME
            return
        if self.steps and self.steps[0][0] == "hold" and self.next_step_at is None:
            self.next_step_at = 0                        # a key already down when the command starts
        if self.next_step_at is None or self.ticks < self.next_step_at or not self.steps:
            return
        step = self.steps.pop(0)
        self.snap()
        frames = step[2] if step[0] in ("key", "hold") and len(step) > 2 else (step[1] if step[0] == "wait" else 3)
        self.key_now = step
        self.key_from = self.ticks
        self.key_until = self.ticks + frames * FRAME

    def run(self, argument: str | None = None, limit_seconds: float = 120.0) -> "Launcher":
        m = self.m
        if argument is None:
            m.hl = 0
        else:
            m.set_memory_block(ARGS_AT, argument.encode("latin-1") + b"\r")
            m.hl = ARGS_AT
            self.basic[10] = bytes(m.memory[0x4000:0x6000])      # (BASIC's line, which holds them)
        m.pc = RETURN_AT + 1                             # IM 1, as BASIC has it, then the command
        m.sp = ENTRY_SP - 2
        m.set_memory_block(m.sp, RETURN_AT.to_bytes(2, "little"))
        m.iff1 = m.iff2 = 1
        m.i = 0x3F
        limit = int(limit_seconds * 28_000_000)
        while True:
            if self.ticks > limit:
                raise Hung(f"no return after {self.ticks} T-states, at {m.pc:#06x}; steps left {self.steps}")
            run_for = 1 if self.held else max(1, min(FRAME, self.next_frame - self.ticks))
            m.ticks_to_stop = run_for
            m.run()
            self.ticks += run_for - m.ticks_to_stop
            if m.pc in self.muls:
                self.do_mul()
                continue
            self.step_due()
            if self.ticks >= self.next_frame and m.pc not in (0x0008, 0x0010, RETURN_AT):
                if not m.int_disabled:
                    self.next_frame += FRAME
                    self.held = not self.interrupt()     # (one more while one waits is the same one)
                    continue
                self.next_frame = self.ticks + 1
            elif self.held and m.pc not in (0x0008, 0x0010, RETURN_AT) and not m.int_disabled:
                self.held = not self.interrupt()         # taken once interrupts are on, after the instruction that
                continue                                 # turned them on
            if m.pc == RETURN_AT:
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
            if m.pc in self.traps:                       # a test's stand-in for a routine: it, then RET
                self.do_trap()
                continue
            part = (0x6000 <= m.pc < 0x8000 and self.mmu[3] in self.taken or      # a part, in its page
                    0x4000 <= m.pc < 0x6000 and self.mmu[2] in self.taken)
            if m.halted or not (0x2000 <= m.pc < 0x4000 or 0x8000 <= m.pc or part):
                raise Hung(f"stopped at {m.pc:#06x}")
        self.error = None
        if m.f & 1:
            text, at = "", m.hl
            for _ in range(80):
                b = m.memory[at]
                text += chr(b & 0x7F)
                at += 1
                if b & 0x80:
                    break
            self.error = text
        return self

    def mul_at(self, addresses) -> None:
        """MUL D,E done at each address while the page there holds one (the z80 package has none): VER1's field
        (tests/upd_build.py's muls())."""
        self.muls = set(addresses)
        self.arm_muls()

    def do_mul(self) -> None:
        """At an address of mul_at's: the MUL D,E done, or the code of another page there run."""
        m = self.m
        if m.memory[m.pc] == 0xED and m.memory[m.pc + 1] == 0x30:
            m.de = m.d * m.e                             # MUL D,E (Z80N): 8 T-states, the flags kept
            m.pc += 2
            self.ticks += 8
            self.mul_count += 1
        else:                                            # (run() stays put)
            m.ticks_to_stop = 100
            m.step_over_breakpoint()
            self.ticks += 100 - m.ticks_to_stop

    def arm_muls(self) -> None:
        """A breakpoint at each MUL D,E address that holds one now (slot B's page changes)."""
        m = self.m
        for address in self.muls:
            if m.memory[address] == 0xED and m.memory[address + 1] == 0x30:
                m.set_breakpoint(address)
            else:
                m.clear_breakpoint(address)

    def trap(self, address: int, fn) -> None:
        """fn(launcher) runs in place of the code at address, which then returns (RET)."""
        self.traps[address] = fn
        self.m.set_breakpoint(address)

    def do_trap(self) -> None:
        """At a trap's address: its stand-in, then RET."""
        m = self.m
        self.traps[m.pc](self)
        m.pc = m.memory[m.sp] | m.memory[m.sp + 1] << 8
        m.sp += 2

    def free_handle(self) -> int:
        """The number NextZXOS gives a file opened now: the lowest free, so the command's own again once it is closed."""
        return OWN_HANDLE if OWN_HANDLE not in self.handles else next(h for h in range(1, 256) if h not in self.handles)

    def handoff(self) -> bytes | None:
        path = self.card.find("/tmp/nxcgame.bas")
        return path.read_bytes() if path is not None else None

    def clean(self) -> list[str]:
        """What a finished run must leave as it found it."""
        m = self.m
        out = list(self.problems)
        if OWN_HANDLE not in self.handles:
            out.append("the command's own file closed: NextZXOS does that")
        left = [str(e[1]) for h, e in self.handles.items() if h != OWN_HANDLE]
        if left:
            out.append(f"left open: {left}")
        if self.taken:
            out.append(f"pages not given back: {self.taken}")
        if self.mmu != BASIC_MMU:
            out.append(f"paging not as it was: {self.mmu}")
        for page, data in self.basic.items():
            now = bytearray(self.page(page))
            if page == 1:                                   # the caller's stack: below it may change
                lo = (ENTRY_SP - 0x200) & 0x1FFF
                now[lo:0x1F00] = data[lo:0x1F00]
            if bytes(now) != data:
                diff = next(i for i in range(8192) if now[i] != data[i])
                out.append(f"BASIC's page {page} changed, first at {diff:#06x}")
        for r, v in self.basic_regs.items():
            if self.nextregs.get(r, 0) != v:
                out.append(f"NextREG {r:#04x} is {self.nextregs.get(r, 0):#04x}, not {v:#04x}")
        if self.palette != self.basic_palette:
            out.append("Layer 2's palette not put back")
        if self.clip != self.basic_clip or self.clip_at != 0:
            out.append(f"Layer 2's clip window not put back: {self.clip}, at {self.clip_at}")
        if m._Z80State__int_mode.tolist()[0] != 1:
            out.append("not IM 1")
        if m.i != 0x3F:
            out.append(f"I is {m.i:#04x}")
        if not m.iff1:
            out.append("interrupts left off")
        if m.sp != ENTRY_SP:
            out.append(f"the stack is at {m.sp:#06x}")
        if self.card.cwd_text() != self.cwd_start:
            out.append(f"the folder is {self.card.cwd_text()}, not {self.cwd_start}")
        return out

    def start(self, argument: str | None = None, limit_seconds: float = 120.0) -> "Launcher":
        self.cwd_start = self.card.cwd_text()
        return self.run(argument, limit_seconds)
