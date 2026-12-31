"""The update's two line readers (firmware/upd_plan_lib.asm's and firmware/upd_check.asm's `lines`), their own source run
against Python on made-up files: lines that end at, before and after the edge of a piece read, empty ones, a CR before the
LF, a last line with no LF, and lines longer than is kept."""

import random
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

try:
    import z80
except ImportError:
    z80 = None

FIRMWARE = Path(__file__).resolve().parent.parent / "firmware"
READ_AT, LINE_AT, DONE_AT = 0x0100, 0x0103, 0x0106       # where the Z80 stops for Python
MAX = 336

PLAN = """
        org $6000
start:  ld sp,$5ff0
        ld de,got
        ld hl,0
        call lines
        jp $0106
got:    jp $0103
d_off:
tick:   ret
open_read: xor a
        inc a
        ret
hclose: ret
card_fail: halt
read_to: jp $0100
LB_MAX  equ 336
IOB_SIZE equ 512
%s
ln_n:   dw 0
ln_call: dw 0
lb_len: dw 0
lb_over: db 0
h_in:   db 0
ln_base: ds 4
ln_at:  ds 4
ln_nx:  ds 4
ln_cnt: dw 0
LB:     ds LB_MAX + 1
IOB:    ds IOB_SIZE
"""

CHECK = """
F_READ  equ $9d
F_CLOSE equ $9b
E_CARD  equ 15
        org $0008
        ex (sp),hl
        ld a,(hl)
        inc hl
        ex (sp),hl
        cp F_READ
        jp z,$0100
        or a
        ret
        org $6000
start:  ld sp,$5ff0
        ld de,got
        xor a
        inc a
        call lines
        jp $0106
got:    jp $0103
d_off:
yield:
hash_piece: ret
open_r: halt
ck_fail: halt
CK_LINE_MAX equ 336
CK_IOB_SIZE equ 1024
%s
ln_call: dw 0
ln_left: dw 0
ln_hash: db 0
ck_len: dw 0
ck_over: db 0
ck_fh:  db 0
LINEB:  ds CK_LINE_MAX + 1
IOB:    ds CK_IOB_SIZE
"""


def expected(data: bytes) -> list[tuple[bytes, int, int]]:
    """Each line, whether it was too long, and where it starts."""
    out, at = [], 0
    for piece in data.split(b"\n"):
        over = len(piece) > MAX
        if piece or at + len(piece) < len(data):
            line = piece[:MAX] if over else piece[:-1] if piece.endswith(b"\r") else piece
            out.append((line, int(over), at))
        at += len(piece) + 1
    return out


@unittest.skipUnless(z80 and shutil.which("sjasmplus"), "needs sjasmplus and the z80 package")
class Lines(unittest.TestCase):

    def reader(self, file: str, frame: str, labels: tuple[str, ...]):
        text = (FIRMWARE / file).read_text()
        start = text.index("\nlines:") + 1
        body = text[start:text.index("\n.go:", start)] + "\n" + text[text.index("\n.go:", start) + 1:].split("\n\n")[0]
        with tempfile.TemporaryDirectory() as tmp:
            top = Path(tmp) / "t.asm"
            top.write_text(" device zxspectrum48\n" + frame % body + ' savebin "t.bin",0,$c000\n')
            r = subprocess.run(["sjasmplus", "--nologo", "--sym=t.sym", "t.asm"], cwd=tmp, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            syms = dict(line.split(": EQU ") for line in (Path(tmp) / "t.sym").read_text().splitlines() if ": EQU " in line)
            return (Path(tmp) / "t.bin").read_bytes(), [int(syms[n], 16) if n else 0 for n in ("start", "IOB") + labels]

    def run_on(self, made, data: bytes):
        image, (start, iob, line, over, at) = made
        m = z80.Z80Machine()
        m.set_memory_block(0, image)
        for a in (READ_AT, LINE_AT, DONE_AT):
            m.set_breakpoint(a)
        m.pc, place, got = start, 0, []
        while True:
            for _ in range(3000):                       # (run() also returns at each frame's end)
                m.ticks_to_stop = 100_000
                m.run()
                if m.pc in (READ_AT, LINE_AT, DONE_AT):
                    break
            if m.pc == DONE_AT:
                return got
            self.assertIn(m.pc, (READ_AT, LINE_AT))
            if m.pc == READ_AT:
                self.assertEqual(m.hl, iob)
                piece = data[place:place + m.bc]
                place += len(piece)
                m.set_memory_block(iob, piece)
                m.bc = len(piece)
                m.f &= 0xFE
            else:
                mem = bytes(m.memory)
                kept = mem[line:line + MAX + 1]
                got.append((kept[:kept.index(0)], mem[over], int.from_bytes(mem[at:at + 4], "little") if at else None))
            m.pc = mem_word(m, m.sp)
            m.sp += 2

    def both(self, made, place: bool):
        rng = random.Random(1231)
        files = [b"", b"\n", b"a", b"a\r\n", b"\r\n\r\n", b"x" * MAX + b"\n", b"x" * (MAX + 1) + b"\ny\n",
                 b"x" * MAX + b"\r\ny", b"x" * 3000, b"x" * 3000 + b"\nafter\n"]
        for edge in (512, 1024, 2048):
            for d in range(-3, 4):
                pad = b"p" * 99 + b"\n"
                head = pad * ((edge + d) // 100)
                files.append(head + b"q" * (edge + d - len(head)) + b"\r\nnext\r\nlast")
        for _ in range(60):
            files.append(b"".join(bytes(rng.choice(b"abc /") for _ in range(rng.choice((0, 1, 40, 130, 330, 336, 337, 700))))
                                  + rng.choice((b"\n", b"\r\n")) for _ in range(rng.randrange(1, 14))) + rng.choice((b"", b"end")))
        for data in files:
            want = [(a, b, c if place else None) for a, b, c in expected(data)]
            self.assertEqual(self.run_on(made, data), want, data[:80])

    def test_the_plans(self):
        self.both(self.reader("upd_plan_lib.asm", PLAN, ("LB", "lb_over", "ln_at")), True)

    def test_the_checks(self):
        self.both(self.reader("upd_check.asm", CHECK, ("LINEB", "ck_over", "")), False)


def mem_word(m, a: int) -> int:
    return m.memory[a] | m.memory[a + 1] << 8


if __name__ == "__main__":
    unittest.main()
