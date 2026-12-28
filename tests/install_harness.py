"""firmware/install.asm (INSTALL.NEX) on a Z80 emulator (the `z80` package), with a host folder as the card and the
esxDOS calls a .nex makes (RST $08, names and buffers in IX) answered as NextZXOS v2.09 was seen to answer them in
JNext, 2026-11-29: names matched without regard to case, F_STAT refusing a folder (error 7), a read-only file refused
for writing and deleting (24) but renamed, a create over a file dropping its attributes, F_RENAME and F_MKDIR refusing
a name that is there (18), F_RMDIR refusing a folder that is not empty (9), any name over 193 characters refused (7)
while a name relative to the folder F_CHDIR made current may lead to a longer path, F_READDIR giving a file's size
after its name and date, and F_CHMOD: one bit to a call (several at once are not applied as asked, and are a problem
here), A_WRITE set meaning writable, and hidden and system one attribute (setting or clearing either does both). A
file written to is given the archive bit, as FAT does (assumed: not measured). IDE_BANK through M_P3DOS gives 8K
pages from the top of a 1MB Next's (95 down; 0 to 23 are NextZXOS's, as seen in JNext 2026-11-29), and the MMU
pages them, eight slots of the 64K (M_P3DOS, like NextZXOS's +3DOS, leaves bank 0 at 0xC000, so it must be called
with that there). The ULA's frame interrupt comes 50 times a second of 28 MHz, in the Next's own
IM2 mode. The keyboard and NextREGs through their ports (a soft reset ends the run) complete it. What is printed is
taken from the calls to putc and newline, a window's start (win_at) beginning a line, and cls a screen. As NEXLOAD
does, the .nex's banks are loaded and the file is left open, its handle written where the header's bytes 140 and 141
say, at the end of the banks: what INSTALL.NEX carries after them is read through it, and it must never be closed."""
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

from nex_harness import GLYPHS, ROM
from nexclash_harness import short_names

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "firmware" / "install.asm"
FILE_ATTR = 0x20                # the archive bit, as a new file has
NAME_MAX = 193                  # the longest name NextZXOS v2.09 takes, as measured in JNext
DIR_ATTR = 0x10
RO, HIDDEN, SYSTEM, ARCHIVE = 0x01, 0x02, 0x04, 0x20


class Reset(Exception):
    pass


class Hung(AssertionError):
    pass


def assemble(replace: list[tuple[str, str]] | None = None) -> tuple[bytes, dict[str, int]]:
    """INSTALL.NEX and its symbols; replace: (old, new) text changes, in install.asm or a file it includes, for a
    deliberately broken one."""
    files = {p.name: p.read_text() for p in SOURCE.parent.glob("inst*.asm")}
    for old, new in replace or []:
        hit = next((n for n in sorted(files) if old in files[n]), None)
        if hit is None:
            raise AssertionError(f"not in the source: {old!r}")
        files[hit] = files[hit].replace(old, new, 1)
    with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as directory:
        for name, text in files.items():
            (Path(directory) / name).write_text(text)
        subprocess.run(["sjasmplus", "--nologo", "--inc=" + str(SOURCE.parent), "--sym=install.sym", "install.asm"],
                       cwd=directory, check=True, capture_output=True)
        symbols = {}
        for line in (Path(directory) / "install.sym").read_text().splitlines():
            m = re.match(r"(\S+): EQU 0x([0-9A-Fa-f]+)", line)
            if m:
                symbols[m.group(1)] = int(m.group(2), 16) & 0xFFFF
        return (Path(directory) / "INSTALL.NEX").read_bytes(), symbols


class Card:
    """Host folders as mounted drives, with FAT attributes kept alongside them."""

    def __init__(self, root: Path, attrs: dict[str, int] | None = None, drives=None) -> None:
        self.root = root
        self.drives = {"C": root, **(drives or {})}
        self.drive = "C"
        self.directories = dict(self.drives)
        self.cur = root                  # the current folder, for a name without a drive or a leading /
        self.attrs: dict[Path, int] = {}
        for name, value in (attrs or {}).items():
            path = self.find(name)
            assert path is not None, name
            self.attrs[path] = value

    def start_in(self, cwd: str) -> None:
        if cwd[1:2] == ":":
            self.drive = cwd[0].upper()
        self.cur = self.find(cwd) or self.drives[self.drive]

    def parts(self, spec: str) -> list[str]:
        """The names from the card's top folder to what spec names."""
        spec = spec.replace("\\", "/")
        if len(spec) > 1 and spec[1] == ":":
            spec = spec[2:]
            if not spec.startswith("/"):
                raise AssertionError(f"a drive-relative name: {spec!r}")
        start = [] if spec.startswith("/") else list(self.cur.relative_to(self.drives[self.drive]).parts)
        out = start
        for p in spec.split("/"):
            if p in ("", "."):
                continue
            if p == "..":
                out = out[:-1]
            else:
                out.append(p)
        return out

    def child(self, folder: Path, name: str) -> Path | None:
        """The entry of folder that name names, by its long name or its 8.3 one, without regard to case."""
        if not folder.is_dir():
            return None
        entries = sorted(os.listdir(folder))
        for e in entries:
            if e.lower() == name.lower():
                return folder / e
        shorts = short_names(entries)
        for e in entries:
            if shorts[e] == name.upper():
                return folder / e
        return None

    def find(self, spec: str) -> Path | None:
        path = self.drives.get(spec[0].upper() if spec[1:2] == ":" else self.drive)
        if path is None:
            return None
        for part in self.parts(spec):
            path = self.child(path, part)
            if path is None:
                return None
        return path

    def parent_and_name(self, spec: str) -> tuple[Path | None, str]:
        parts = self.parts(spec)
        drive = spec[:2] if spec[1:2] == ":" else ""
        folder = self.find(drive + "/" + "/".join(parts[:-1]))
        return (folder if folder is not None and folder.is_dir() else None), parts[-1]

    def cwd_text(self) -> str:
        """The current folder as F_GETCWD gives it: from C:/, in 8.3 names in capitals, with a final /."""
        out, path = self.drive + ":/", self.drives[self.drive]
        for part in self.cur.relative_to(path).parts:
            out += short_names(sorted(os.listdir(path)))[part] + "/"
            path = path / part
        return out

    def attr(self, path: Path) -> int:
        return self.attrs.get(path, DIR_ATTR if path.is_dir() else FILE_ATTR)

    def tree(self, skip: str | None = None) -> dict[str, bytes | None]:
        """Every file and folder, by its path in lower case (FAT's view), each file's bytes."""
        out = {}
        for p in sorted(self.root.rglob("*")):
            rel = str(p.relative_to(self.root)).lower()
            if skip and (rel == skip.lower() or rel.startswith(skip.lower() + "/")):
                continue
            out[rel] = p.read_bytes() if p.is_file() else None
        return out


class InstallMachine:
    KEYS = {"enter": (0xBF, 0), "space": (0x7F, 0), "y": (0xDF, 4), "n": (0x7F, 3),
            "1": (0xF7, 0), "2": (0xF7, 1), "3": (0xF7, 2), "4": (0xF7, 3), "5": (0xF7, 4), "i": (0xDF, 2)}
    # a Kempston joystick's bits (port $1F): FIRE is B on a Mega Drive pad, then C, A and START above it
    JOY = {"joy_right": 1, "joy_left": 2, "joy_down": 4, "joy_up": 8, "joy_fire": 0x10, "joy_c": 0x20, "joy_a": 0x40,
           "joy_start": 0x80}
    FRAME = 560_000                     # T-states a frame at 28 MHz, 50 Hz
    PAGES_TOP = 95                      # a 1MB Next's last page

    def __init__(self, nex: bytes, symbols: dict[str, int], card: Card, cwd: str = "C:/NXC-IN~1/", keys=("enter",),
                 free_blocks: int = 1_000_000, fail=None, os_ok: bool = True, pages: int | None = None,
                 ident: bool = False, pad: int = 0xFF, ident_pad: bool = False, pictures: bool = False,
                 nr05: int = 0x81, card_cost=None, watch_progress: bool = False) -> None:
        """ident: let the ident play to its end; otherwise a key skips it after its first frame (ident_pad: the
        pad's FIRE, at its second and third look). keys: "joy_..." a pad's button, the port reading pad with it down;
        pad: the joystick port at rest ($FF: none there, as a port with nothing behind it may read). pictures: Layer 2
        kept as each key comes, and at the end (in pictures). card_cost: (function, BC) -> the seconds a card call
        takes, the machine's time moved on by that much after it (frame interrupts lost meanwhile, as in a long
        esxDOS call). watch_progress: what the progress says, in progress_lines: (T-state, what, text) for each time
        line drawn, and ("start", what) and ("end", what) as each progress begins and ends."""
        self.symbols = symbols
        self.card = card
        self.cwd = cwd
        self.keys = list(keys)
        self.free_blocks = free_blocks
        self.fail = fail                       # (function, name) -> an error code to fail the call, or "lost"
        self.os_ok = os_ok
        card.start_in(cwd)
        self.handles: dict[int, list] = {}
        self.next_handle = 1
        self.calls: list[tuple[str, str]] = []
        self.problems: list[str] = []
        self.bad_writes: list[tuple[int, int]] = []
        self.bad_reads = 0
        self.ctc_tc = [False] * 4
        self.ctc_start = 0
        self.printed: list[tuple[str, int]] = [("", 0)]   # each line: its text and the attribute of its last cell
        self.screen_at = 0                     # where the screen now shown starts in printed
        self.screens: list[str] = []
        self.key_state, self.key_count, self.key_now = "gap", 0, None
        self.nextregs: dict[int, int] = {0x05: nr05}           # joystick 1's mode as the card set it (nxc_harness)
        self.selected = 0
        self.ticks = 0
        self.next_frame = self.FRAME
        self.free_pages = list(range(self.PAGES_TOP, 23, -1)) if pages is None else list(range(23 + pages, 23, -1))
        self.reserved: set[int] = set()
        self.freed: list[int] = []
        self.ident = ident
        self.ident_pad = ident_pad
        self.keep_pictures = pictures
        self.pictures: list[list[bytes]] = []
        self.pad = pad
        self.ident_reads = 0
        self.ctc_sound = False                  # CTC 0 set as the ident's sample clock, its time constant to come
        self.ctc_period = 0                     # its interrupt's period in T-states, while it runs
        self.next_ctc = 0
        self.samples: list[int] = []            # what its interrupt sent to the DAC
        self.card_cost = card_cost
        self.watch_progress = watch_progress
        self.progress_lines: list[tuple] = []
        header = nex[:512]
        assert header[:4] == b"Next", "not a .nex"
        m = z80.Z80Machine()
        self.m = m
        self.page_store: dict[int, bytearray] = {}
        self.mmu = [0xFF, 0xFF, 10, 11, 4, 5, 0, 1]
        noise = bytes(((i * 7) ^ (i >> 8)) & 255 for i in range(0x2000))
        for page in (10, 11, 4, 5, 0, 1):
            self.page_store[page] = bytearray(noise)
        at = 512
        order = [5, 2, 0, 1, 3, 4, 6, 7] + list(range(8, 112))
        self.banks = []
        for bank in order:
            if header[18 + bank]:
                self.banks.append(bank)
                data = nex[at:at + 16384]
                self.page_store[bank * 2] = bytearray(data[:8192])
                self.page_store[bank * 2 + 1] = bytearray(data[8192:])
                at += 16384
        assert at <= len(nex), "the .nex is shorter than its header says"
        self.nex_handle = None
        where = int.from_bytes(header[140:142], "little")
        if where >= 0x4000:                     # NEXLOAD leaves the file open, at the end of the banks
            self.nex_handle = self.new_handle()
            self.handles[self.nex_handle] = ["file", Path("INSTALL.NEX"), bytearray(nex), at, 0x01]
            slot = where >> 13
            self.page_store[self.mmu[slot]][where & 0x1FFF] = self.nex_handle
        m.set_memory_block(0, bytes(ROM))
        for slot in range(2, 8):
            m.set_memory_block(slot * 0x2000, bytes(self.page_store[self.mmu[slot]]))
        self.sysvars = bytes(m.memory[0x5B00:0x6000])
        self.basic = bytes(self.page_store[11])
        self.bank0 = bytes(self.page_store[0]) + bytes(self.page_store[1])
        m.sp = int.from_bytes(header[12:14], "little")
        m.pc = int.from_bytes(header[14:16], "little")
        m.set_output_callback(self.output)
        m.set_input_callback(self.input)
        m.set_write_callback(self.on_write)
        m.set_read_callback(self.on_read)
        m.mark_addrs(0x0000, 0x4000, m.WRITE_MARK | m.READ_MARK)     # the ROM: nothing of its is there
        for name in ("putc", "newline", "win_at", "cls"):
            m.set_breakpoint(symbols[name])
        m.set_breakpoint(0x0008)
        self.watched = {}
        if watch_progress:
            self.watched = {symbols["draw_text_at"]: "text", symbols["progress_start"]: "start",
                            symbols["progress_end"]: "end"}
            for at in self.watched:
                m.set_breakpoint(at)

    # ---- memory, ports

    def on_write(self, addr: int, value: int) -> None:
        self.bad_writes.append((self.m.pc, addr))
        self.m.memory[addr] = value

    def on_read(self, addr: int) -> int:
        if not self.bad_reads:
            self.problems.append(f"a read of the ROM at {addr:#06x}, from {self.m.pc:#06x}: its data is in its banks")
        self.bad_reads += 1
        return self.m.memory[addr]

    def page_in(self, slot: int, page: int) -> None:
        """MMU slot to page, the slot's old page kept."""
        m = self.m
        old = self.mmu[slot]
        if old != 0xFF:
            self.page_store[old] = bytearray(m.memory[slot * 0x2000:(slot + 1) * 0x2000])
        if page == 0xFF:
            m.set_memory_block(slot * 0x2000, bytes(ROM[slot * 0x2000:(slot + 1) * 0x2000]))
        else:
            m.set_memory_block(slot * 0x2000, bytes(self.page_store.setdefault(page, bytearray(0x2000))))
        self.mmu[slot] = page

    def page(self, page: int) -> bytes:
        """A page's bytes as they are now."""
        if page in self.mmu:
            slot = self.mmu.index(page)
            return bytes(self.m.memory[slot * 0x2000:(slot + 1) * 0x2000])
        return bytes(self.page_store.get(page, bytes(0x2000)))

    def output(self, port: int, value: int) -> None:
        if port == 0x243B:
            self.selected = value
        elif port == 0x253B:
            if self.selected == 0x02 and value & 1:
                raise Reset()
            if 0x50 <= self.selected <= 0x57:
                slot = self.selected - 0x50
                if slot not in (3, 7):              # (7: the ident's window on Layer 2, put back after it)
                    self.problems.append(f"MMU{slot} was set to page {value}")
                self.page_in(slot, value)
            self.nextregs[self.selected] = value
        elif port in (0x183B, 0x193B, 0x1A3B):
            self.ctc_write(port >> 8 & 3, value)
        elif port & 0xFF == 0xDF and self.ctc_period:
            self.samples.append(value)
        elif port & 0xFF not in (0xFE, 0xDF, 0xB3):
            self.problems.append(f"port {port:#06x} written")

    def ctc_write(self, channel: int, value: int) -> None:
        """CTC 0 to 2 as INSTALL.NEX's clock: 0 a timer of 65,536 cycles, 1 and 2 each counting 256 of the one
        before. Only that setting is modelled; its start is when channel 0's time constant comes."""
        if self.ctc_tc[channel]:
            self.ctc_tc[channel] = False
            if channel == 0:
                self.ctc_start = self.ticks
                if self.ctc_sound:              # the ident's sample clock: 16 x the constant, at 28 MHz
                    self.ctc_period = 16 * (value or 256)
                    self.next_ctc = self.ticks + self.ctc_period
            return
        if channel == 0:
            self.ctc_sound, self.ctc_period = value == 0x87, 0
        if value & 1 and value & 4:
            self.ctc_tc[channel] = True
            want = {0: 0x27, 1: 0x57, 2: 0x57}[channel]
            sound = channel == 0 and value == 0x87      # the ident's sound: its interrupt, a timer, prescaler 16
            if value & 0xFE != want & 0xFE and channel != 0 or channel == 0 and value & 0xE0 != 0x20 and not sound:
                self.problems.append(f"CTC {channel} set to {value:#04x}, not as the clock")

    def input(self, port: int) -> int:
        if port & 0xFF == 0xFE:
            return self.keyboard(port >> 8)
        if port == 0x253B:
            return self.nextregs.get(self.selected, 0)
        if port == 0x1A3B:                           # CTC 2's down-count
            counted = (self.ticks - self.ctc_start) // 65536 // 256
            return -counted & 0xFF
        if port & 0xFF == 0x1F:
            value = self.pad
            if self.ident_pad and 2 <= self.ident_reads < 4:
                value |= 0x10
            if self.key_now in self.JOY:
                value |= self.JOY[self.key_now]
            from nxc_harness import joystick1                  # (port $1F as joystick 1's mode lets it through)
            return joystick1(self.nextregs[0x05], value)
        return 0xFF

    def keyboard(self, row_mask: int) -> int:
        at = self.symbols.get("in_key")
        if at is not None and at <= self.m.pc < at + 16:     # the ident's: none, then any key, unless it is to play
            self.ident_reads += 1
            return 0xFF if self.ident or self.ident_pad or self.ident_reads == 1 else 0xFE
        self.key_count += 1
        if self.key_state == "gap" and self.key_count > 6000:
            if self.keys:
                self.screens.append(self.screen_text())
                if self.keep_pictures:
                    self.pictures.append(self.layer2())
                self.key_now = self.keys.pop(0)
                self.key_state, self.key_count = "down", 0
            elif self.key_count > 200000:
                self.screens.append(self.screen_text())
                raise Hung("still waiting for a key after the last one")
        elif self.key_state == "down" and self.key_count > 200:
            self.key_now, self.key_state, self.key_count = None, "gap", 0
        value = 0x1F
        if self.key_now and self.key_now not in self.JOY:
            row, bit = self.KEYS[self.key_now]
            if not row_mask & (row ^ 0xFF):
                value &= ~(1 << bit)
        return value | 0xE0

    def ctc_on(self) -> bool:
        """CTC 0's interrupt is on, as the ident's sample clock."""
        return bool(self.ctc_period) and self.nextregs.get(0xC5, 0) & 1 == 1

    def interrupt(self, vector: int = 11) -> None:
        """An interrupt in the Next's IM2 mode, from NextREG $C0's base: vector 11 the ULA's frame (NextREG $C4 bit 0
        enables it), 3 CTC 0's ($C5 bit 0)."""
        m = self.m
        enable = self.nextregs.get(0xC4, 1) if vector == 11 else self.nextregs.get(0xC5, 0)
        if not m.iff1 or enable & 1 == 0:
            return
        if m._Z80State__int_mode.tolist()[0] != 2 or not self.nextregs.get(0xC0, 0) & 1:
            self.problems.append("an interrupt with no IM2 vectors")
            return
        table = m.i << 8 | (self.nextregs[0xC0] & 0xE0) | vector << 1
        if m.halted:                            # taken in a HALT: it returns after it
            m.halted = False
            m.pc = (m.pc + 1) & 0xFFFF if m.memory[m.pc] == 0x76 else m.pc
        m.iff1 = m.iff2 = 0
        m.sp = (m.sp - 2) & 0xFFFF
        m.memory[m.sp] = m.pc & 0xFF
        m.memory[(m.sp + 1) & 0xFFFF] = m.pc >> 8
        m.pc = m.memory[table] | m.memory[table + 1] << 8

    # ---- what it says

    def text(self) -> str:
        return "\n".join(line for line, _ in self.printed)

    def lines(self) -> list[str]:
        return [line for line, _ in self.printed]

    def result(self, label: str) -> str | None:
        """The result printed on a step's line that starts with label."""
        for line, _ in self.printed:
            if line.startswith(label + " ") and line[21:22] == " ":
                return line[22:].strip()
        return None

    def screen_text(self) -> str:
        """What the screen shown now has said: the lines printed since it was cleared."""
        return "\n".join(line for line, _ in self.printed[self.screen_at:])

    # ---- RST $08

    def text_at(self, address: int) -> str:
        """A text as draw_text_at takes it: from the text page if it is one of its (txt), else from memory."""
        at = self.symbols["TXT_AT"]
        if not at <= address < at + 0x2000:
            return self.string(address)
        page = self.page(self.m.memory[self.symbols["txt_page"]])
        end = page.index(0, address - at)
        return bytes(page[address - at:end]).decode("latin-1")

    def string(self, address: int) -> str:
        out = bytearray()
        while self.m.memory[address]:
            out.append(self.m.memory[address])
            address += 1
            if len(out) > 1000:
                raise AssertionError("a name with no end")
        return out.decode("latin-1")

    def buffer(self, address: int, size: int, what: str) -> None:
        if not (0x4000 <= address and address + size <= 0xC000):
            self.problems.append(f"{what} at {address:#06x}, {size} bytes: NextZXOS is only given 0x4000-0xBFFF")
        elif address < 0x6000 and address + size > 0x5B00:
            self.problems.append(f"{what} at {address:#06x}, {size} bytes: over NextZXOS's system variables")

    def new_handle(self) -> int:
        """The lowest handle not open, as esxDOS gives them again once closed."""
        return next(h for h in range(1, 256) if h not in self.handles)

    def p3dos(self) -> str | int:
        """M_P3DOS: only IDE_BANK, with its reason in HL' and a page in E'. "p3ok" for success (carry set)."""
        m = self.m
        if self.mmu[6:] != [0, 1]:
            self.problems.append(f"M_P3DOS with MMU6/7 {self.mmu[6:]}: it puts bank 0 back there (pages 0, 1)")
        if m.de != 0x01BD or m.c != 7:
            self.problems.append(f"M_P3DOS {m.de:#06x} in bank {m.c}")
            return 1
        reason, page = m.alt_hl & 0xFF, m.alt_de & 0xFF
        if m.alt_hl >> 8:
            self.problems.append(f"IDE_BANK for memory type {m.alt_hl >> 8}")
        if reason == 1:
            if not self.free_pages:
                return 1
            m.e = self.free_pages.pop(0)
            return "p3ok"
        if reason == 2:
            if page in self.free_pages:
                self.free_pages.remove(page)
                self.reserved.add(page)
                return "p3ok"
            return 1
        if reason == 3:                         # given back: NextZXOS gives the highest free page first
            if page in self.free_pages or page < 24 or page in self.reserved:
                self.problems.append(f"page {page} given back, which was not given")
                return 1
            self.free_pages = sorted(self.free_pages + [page], reverse=True)
            self.freed.append(page)
            return "p3ok"
        self.problems.append(f"IDE_BANK reason {reason}")
        return 1

    def esxdos(self, function: int) -> int | str | None:
        """Answer one call: None for success, or the error code."""
        m = self.m
        card = self.card
        name = None
        if function in (0x9A, 0xA3, 0xA9, 0xAA, 0xAB, 0xAC, 0xAD, 0xAF, 0xB0):
            self.buffer(m.ix, 1, "a name")
            name = self.string(m.ix)
            if m.a != ord("*"):
                self.problems.append(f"call {function:#x} on drive {m.a:#x}")
        self.calls.append((f"{function:#x}", name or ""))
        if name is not None and (len(name) > NAME_MAX or function == 0xB0 and len(self.string(m.de)) > NAME_MAX):
            return 7
        if self.fail:
            code = self.fail(function, name)
            if code == "lost" and function == 0x9E:
                return None                          # reported as written, and never reaches the card
            if code:
                return code
        if function == 0x94:  # M_P3DOS
            return self.p3dos()
        if function == 0x88:  # M_DOSVERSION
            if not self.os_ok:
                return 14
            m.bc = ord("N") << 8 | ord("X")
            m.de = 0x0209
            m.a = 0
            return None
        if function == 0xA8:  # F_GETCWD: the current folder, which F_CHDIR changes
            if m.a != ord("*"):
                self.problems.append(f"F_GETCWD on drive {m.a:#x}")
            text = card.cwd_text()
            self.buffer(m.ix, len(text) + 1, "F_GETCWD's buffer")
            m.set_memory_block(m.ix, text.encode() + b"\0")
            return None
        if function == 0x8E:  # M_GETDATE, fixed DOS date/time in the test machine
            m.bc, m.de = 0x5D86, 0x6789
            return None
        if function == 0x89:  # M_GETSETDRV
            drive = chr(ord("A") + (m.a >> 3))
            if drive not in card.drives:
                return 11
            card.directories[card.drive] = card.cur
            card.drive = drive
            card.cur = card.directories[drive]
            return None
        if function == 0xA9:  # F_CHDIR
            path = card.find(name)
            if path is None or not path.is_dir():
                return 5
            card.cur = path
            return None
        if function == 0xB1:  # F_GETFREE
            blocks = self.free_blocks[m.a] if isinstance(self.free_blocks, dict) else self.free_blocks
            m.bc, m.de = blocks >> 16, blocks & 0xFFFF
            return None
        if function == 0xAC:  # F_STAT
            path = card.find(name)
            if path is None:
                return 5
            if path.is_dir():
                return 7
            self.buffer(m.de, 11, "F_STAT's buffer")
            m.set_memory_block(m.de, b"*\x81" + bytes((card.attr(path),)) + bytes(4)
                               + path.stat().st_size.to_bytes(4, "little"))
            return None
        if function == 0x9A:  # F_OPEN
            mode = m.b
            path = card.find(name)
            if mode == 0x01:
                if path is None:
                    return 5
                if path.is_dir():
                    return 7
                data = bytearray(path.read_bytes())
            elif mode in (0x0E, 0x06, 0x0A):
                self.calls[-1] = ("0x9a+w", name)      # opened for writing
                if path is not None:
                    if path.is_dir():
                        return 7
                    if mode == 0x06:
                        return 18
                    if card.attr(path) & RO:
                        return 24
                    if mode == 0x0E:
                        card.attrs.pop(path, None)  # made again: the attributes it had are gone
                        path.write_bytes(b"")
                    data = bytearray(path.read_bytes())
                else:
                    folder, leaf = card.parent_and_name(name)
                    if folder is None:
                        return 5
                    path = folder / leaf
                    path.write_bytes(b"")
                    data = bytearray()
            else:
                self.problems.append(f"F_OPEN mode {mode:#x}")
                return 10
            if len(self.handles) >= 14:
                return 4
            handle = self.new_handle()
            self.handles[handle] = ["file", path, data, 0, mode]
            m.a = handle
            return None
        if function == 0xA3:  # F_OPENDIR
            path = card.find(name)
            if path is None or not path.is_dir():
                return 5
            entries = sorted(os.listdir(path))
            shorts = short_names(entries)
            listed = [] if path in card.drives.values() else [(DIR_ATTR, ".", 0), (DIR_ATTR, "..", 0)]
            for e in entries:
                size = 0 if (path / e).is_dir() else (path / e).stat().st_size
                listed.append((card.attr(path / e), e if m.b & 0x10 else shorts[e], size))
            handle = self.new_handle()
            self.handles[handle] = ["dir", path, listed, 0, m.b]
            m.a = handle
            return None
        if function == 0xAA:  # F_MKDIR
            if card.find(name) is not None:
                return 18
            folder, leaf = card.parent_and_name(name)
            if folder is None:
                return 5
            (folder / leaf).mkdir()
            return None
        if function == 0xAB:  # F_RMDIR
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
        if function == 0xAD:  # F_UNLINK
            path = card.find(name)
            if path is None:
                return 5
            if path.is_dir():
                return 7
            if card.attr(path) & RO:
                return 24
            path.unlink()
            card.attrs.pop(path, None)
            return None
        if function == 0xAF:  # F_CHMOD
            path = card.find(name)
            if path is None:
                return 5
            value, change = m.b, m.c & (0x01 | HIDDEN | SYSTEM | ARCHIVE)
            if bin(change).count("1") != 1 or m.c & ~(0x01 | HIDDEN | SYSTEM | ARCHIVE | 0x80):
                self.problems.append(f"F_CHMOD changing bits {m.c:#x}: NextZXOS applies one bit to a call")
                return None
            attr = card.attr(path)
            if change == 0x01:
                attr = (attr & ~RO) | (0 if value & 0x01 else RO)
            elif change in (HIDDEN, SYSTEM):
                attr = (attr | HIDDEN | SYSTEM) if value & change else (attr & ~(HIDDEN | SYSTEM))
            else:
                attr = (attr & ~ARCHIVE) | (value & ARCHIVE)
            card.attrs[path] = attr
            return None
        if function == 0xB0:  # F_RENAME
            self.buffer(m.de, 1, "a name")
            path = card.find(name)
            to = self.string(m.de)
            self.calls[-1] = (self.calls[-1][0], name + " -> " + to)
            if path is None:
                return 5
            if card.find(to) is not None:
                return 18
            folder, leaf = card.parent_and_name(to)
            if folder is None:
                return 5
            target = folder / leaf
            path.rename(target)
            if path in card.attrs:
                card.attrs[target] = card.attrs.pop(path)
            return None
        entry = self.handles.get(m.a)
        if entry is None:
            self.problems.append(f"call {function:#x} on handle {m.a}, which is not open")
            return 13
        if function == 0x9B:  # F_CLOSE
            if m.a == self.nex_handle:
                self.problems.append("INSTALL.NEX's own handle closed: what it carries can no longer be read")
            if entry[0] == "file" and entry[4] != 0x01:
                entry[1].write_bytes(bytes(entry[2]))
                card.attrs[entry[1]] = card.attr(entry[1]) | ARCHIVE
            del self.handles[m.a]
            return None
        if function == 0xA4:  # F_READDIR: attributes, the name and its 0, the date (4 bytes) and the size (4)
            if entry[0] != "dir":
                return 13
            if entry[3] >= len(entry[2]):
                m.a = 0
                return None
            attr, leaf, size = entry[2][entry[3]]
            entry[3] += 1
            data = bytes((attr,)) + leaf.encode("latin-1") + b"\0" + b"\x21\x5d\x7d\xa5" + size.to_bytes(4, "little")
            self.buffer(m.ix, len(data), "F_READDIR's buffer")
            m.set_memory_block(m.ix, data)
            m.a = 1
            return None
        if entry[0] != "file":
            return 13
        if function == 0xA1:  # F_FSTAT
            self.buffer(m.ix, 11, "F_FSTAT's buffer")
            m.set_memory_block(m.ix, b"*\x81" + bytes((card.attr(entry[1]),)) + bytes(4)
                               + len(entry[2]).to_bytes(4, "little"))
            return None
        if function == 0xA2:  # F_FTRUNCATE
            if entry[4] == 0x01:
                return 8
            size = m.bc << 16 | m.de
            entry[2][:] = entry[2][:size].ljust(size, b"\0")
            return None
        if function == 0x9F:  # F_SEEK
            offset, mode = m.bc << 16 | m.de, m.ix & 0xFF
            where = {0: offset, 1: entry[3] + offset, 2: entry[3] - offset}.get(mode)
            if where is None:
                self.problems.append(f"F_SEEK mode {mode}")
                return 10
            entry[3] = max(0, min(where, len(entry[2])))
            m.bc, m.de = entry[3] >> 16, entry[3] & 0xFFFF
            return None
        if function == 0x9D:  # F_READ
            self.buffer(m.ix, m.bc, "F_READ's buffer")
            data = bytes(entry[2][entry[3]:entry[3] + m.bc])
            m.set_memory_block(m.ix, data)
            entry[3] += len(data)
            m.bc = m.de = len(data)
            return None
        if function == 0x9E:  # F_WRITE
            if entry[4] == 0x01:
                return 8
            self.buffer(m.ix, m.bc, "F_WRITE's buffer")
            data = bytes(m.memory[m.ix:m.ix + m.bc])
            entry[2][entry[3]:entry[3] + len(data)] = data
            entry[3] += len(data)
            return None
        raise AssertionError(f"esxDOS call {function:#x}")

    # ---- running

    def run(self, limit_seconds: float = 120.0) -> "InstallMachine":
        """Runs to the soft reset at the end."""
        m = self.m
        sym = self.symbols
        putc, newline, win_at, cls = sym["putc"], sym["newline"], sym["win_at"], sym["cls"]
        limit = int(limit_seconds * 28_000_000)
        wrapping = False
        try:
            while True:
                if self.ticks > limit:
                    raise Hung(f"no end after {self.ticks} T-states, at {m.pc:#06x}")
                due = min(self.next_frame, self.next_ctc) if self.ctc_on() else self.next_frame
                run_for = max(1, min(10_000_000, due - self.ticks))
                m.ticks_to_stop = run_for
                m.run()
                self.ticks += run_for - m.ticks_to_stop
                # CTC 0's interrupt, held until interrupts are on (it plays the ident's sound)
                if self.ctc_on() and self.ticks >= self.next_ctc and m.pc not in (0x0008, putc, newline, win_at, cls):
                    if not m.int_disabled and m.iff1:
                        self.next_ctc += self.ctc_period
                        self.interrupt(3)
                    else:
                        self.next_ctc = self.ticks + 1
                    continue
                # the frame's interrupt, between whole instructions only: not after a DD or FD prefix, nor after EI
                if self.ticks >= self.next_frame and m.pc not in (0x0008, putc, newline, win_at, cls):
                    if not m.int_disabled:                  # (set after EI, and between a prefix and its opcode)
                        self.next_frame += self.FRAME
                        self.interrupt()
                        continue
                    self.next_frame = self.ticks + 1        # (soon: the next instruction's end)
                    continue
                if m.pc in self.watched:
                    kind = self.watched[m.pc]
                    what = m.memory[sym["prog_what"]] | m.memory[sym["prog_what"] + 1] << 8
                    if kind == "text" and m.a == sym["PROG_TIME_Y"]:
                        self.progress_lines.append((self.ticks, what, self.text_at(m.hl)))
                    elif kind == "start":
                        self.progress_lines.append((self.ticks, m.hl, "start"))
                    elif kind == "end" and m.memory[sym["prog_on"]]:
                        self.progress_lines.append((self.ticks, what, "end"))
                    m.ticks_to_stop = 1000
                    m.step_over_breakpoint()
                    continue
                if m.pc == 0x0008:
                    back = m.memory[m.sp] | m.memory[m.sp + 1] << 8
                    m.sp += 2
                    count = m.bc
                    function = m.memory[back]
                    code = self.esxdos(function)
                    if self.card_cost:
                        self.ticks += int(self.card_cost(function, count) * 28_000_000)
                        self.next_frame = max(self.next_frame, self.ticks)
                    if code is None:
                        m.f &= ~1
                    elif code == "p3ok":
                        m.f |= 1
                    elif function == 0x94:          # +3DOS's answers, passed on: carry clear is failure
                        m.a = code
                        m.f &= ~1
                    else:
                        m.a = code
                        m.f |= 1
                    m.pc = back + 1
                    continue
                if m.pc in (putc, newline, win_at, cls):
                    if m.pc == cls:
                        self.screens.append(self.screen_text())
                        if self.printed[-1][0]:
                            self.printed.append(("", 0))
                        self.screen_at = len(self.printed) - 1
                    elif m.pc == win_at:
                        if self.printed[-1][0]:
                            self.printed.append(("", 0))
                    elif m.pc == newline:
                        if wrapping:
                            wrapping = False         # the new line putc starts before a character: already there
                        else:
                            self.printed.append(("", 0))
                    elif m.a != 10:
                        line, _ = self.printed[-1]
                        if m.memory[sym["cur_col"]] >= sym["COLS"]:
                            self.printed.append(("", 0))
                            line = ""
                            wrapping = True
                        c = chr(m.a) if 32 <= m.a < 127 else "?"
                        self.printed[-1] = (line + c, m.memory[sym["cur_attr"]])
                    m.ticks_to_stop = 1000
                    m.step_over_breakpoint()
                    continue
                if m.halted and m.iff1:                     # HALT: on to the next interrupt
                    self.ticks = max(self.ticks, min(self.next_frame, self.next_ctc) if self.ctc_on() else
                                     self.next_frame)
                    m.halted = False
                    m.pc = (m.pc + 1) & 0xFFFF if m.memory[m.pc] == 0x76 else m.pc
                    continue
                if m.halted or not 0x8000 <= m.pc <= 0xFFFF:
                    raise Hung(f"stopped at {m.pc:#06x}")
        except Reset:
            self.screens.append(self.screen_text())
            if self.keep_pictures:
                self.pictures.append(self.layer2())
        self.card.start_in("C:/")               # for looking at the card afterwards
        return self

    def layer2(self) -> list[bytes]:
        """The Layer 2 picture shown now, 320x256, as 256 rows of palette indices: 8K pages from NextREG $12's bank,
        32 columns a page, each column top to bottom."""
        first = self.nextregs.get(0x12, 8) * 2
        pages = [self.page(first + i) for i in range(10)]
        return [bytes(pages[x >> 5][(x & 31) << 8 | y] for x in range(320)) for y in range(256)]

    def clean(self) -> list[str]:
        out = list(self.problems)
        left = [str(e[1]) for h, e in self.handles.items() if h != self.nex_handle]
        if left:
            out.append(f"left open: {left}")
        if self.bad_writes:
            out.append(f"{len(self.bad_writes)} writes out of its memory, first: pc {self.bad_writes[0][0]:#06x} "
                       f"to {self.bad_writes[0][1]:#06x}")
        if bytes(self.m.memory[0x5B00:0x6000]) != self.sysvars and self.mmu[2] == 10:
            out.append("NextZXOS's system variables were changed")
        if self.page(11) != self.basic:
            out.append("BASIC's page (11) was changed")
        if self.page(0) + self.page(1) != self.bank0:
            out.append("bank 0, its code and text, was changed")
        if self.mmu[3] != 11 and self.mmu[3] in self.page_store and self.mmu[3] < 24:
            out.append(f"page {self.mmu[3]} at 0x6000, one of NextZXOS's")
        if self.mmu[7] != 1:
            out.append(f"MMU7 left at page {self.mmu[7]}, not bank 0's")
        return out
