"""The launcher's ZX0 decoder (firmware/launch_key.asm's zx0_from, for a picture and a clip) never writes past its limit:
its own source run on streams that end there, stop before it, go over it, or go on when they are exactly at it."""

import re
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
GET_AT, FAIL_AT, DONE_AT = 0x0100, 0x0103, 0x0106
AT, SIZE = 0x6000, 6912

FRAME = """
        device zxspectrum48
        org $c000
PIC_END equ $6000 + 6912
start:  ld sp,$bff0
        ld (zx_sp),sp
        ld de,$6000
        call pic_zx0
        jp $0106
pic_get: jp $0100
pic_zx_fail: jp $0103
ZBUF_END:
zx_limit: dw 0
zx_sp:  dw 0
zx_last: dw 0
%s
%s
        savebin "t.bin",$c000,$1000
"""


class Bits:
    """A ZX0 stream (version 2, forwards) written by hand."""

    def __init__(self) -> None:
        self.out, self.at, self.left = bytearray(), 0, 0

    def bit(self, b: int) -> None:
        if not self.left:
            self.at, self.left = len(self.out), 8
            self.out.append(0)
        self.left -= 1
        self.out[self.at] |= b << self.left

    def number(self, n: int) -> None:
        for c in bin(n)[3:]:
            self.bit(0)
            self.bit(int(c))
        self.bit(1)

    def literals(self, data: bytes, first: bool = False) -> None:
        if not first:
            self.bit(0)
        self.number(len(data))
        self.out += data

    def again(self, n: int) -> None:
        self.bit(0)
        self.number(n)


@unittest.skipUnless(z80 and shutil.which("sjasmplus"), "needs sjasmplus and the z80 package")
class Zx0(unittest.TestCase):

    @classmethod
    def setUpClass(cls) -> None:
        text = (FIRMWARE / "launch_key.asm").read_text()
        body = text[text.index("\npic_zx0:") + 1:text.index(".fits:  pop     hl\n        pop     af\n        ret\n")]
        body += ".fits:  pop     hl\n        pop     af\n        ret\n"
        with tempfile.TemporaryDirectory() as tmp:
            stubs = ""
            for _ in range(12):                              # what else the source names, as words of its own
                (Path(tmp) / "t.asm").write_text(FRAME % (body, stubs))
                r = subprocess.run(["sjasmplus", "--nologo", "t.asm"], cwd=tmp, capture_output=True, text=True)
                missing = sorted(set(re.findall(r"Label not found: (\w+)", r.stderr)))
                if not missing:
                    break
                stubs += "".join("%s: dw 0\n" % n for n in missing)
            assert r.returncode == 0, r.stderr
            cls.image = (Path(tmp) / "t.bin").read_bytes()

    def decode(self, stream: bytes) -> tuple[bool, bytes, bytes]:
        """Whether it was refused, what lies in the screen, and what lies after it."""
        m = z80.Z80Machine()
        m.set_memory_block(0xC000, self.image)
        m.set_memory_block(AT, b"\xAA" * 0x2000)
        for a in (GET_AT, FAIL_AT, DONE_AT):
            m.set_breakpoint(a)
        m.pc, place = 0xC000, 0
        for _ in range(100_000):
            m.ticks_to_stop = 100_000
            m.run()
            if m.pc in (FAIL_AT, DONE_AT):
                mem = bytes(m.memory)
                return m.pc == FAIL_AT, mem[AT:AT + SIZE], mem[AT + SIZE:AT + 0x2000]
            if m.pc == GET_AT:
                m.a = stream[place] if place < len(stream) else 0xFF
                place += 1
                m.pc = m.memory[m.sp] | m.memory[m.sp + 1] << 8
                m.sp += 2
        self.fail("the decoder does not end")

    def stream(self, *lengths: int) -> bytes:
        """Literals and copies in turn, of these lengths."""
        s = Bits()
        for i, n in enumerate(lengths):
            if i % 2:
                s.again(n)
            else:
                s.literals(bytes(k * 7 & 0xFF for k in range(n)), first=not i)
        return bytes(s.out)

    def test_over_the_end_in_one_piece(self) -> None:
        for lengths in ((SIZE + 1,), (SIZE - 1, 2), (100, SIZE), (SIZE - 3, 2, 2)):
            refused, _, after = self.decode(self.stream(*lengths))
            self.assertTrue(refused, lengths)
            self.assertEqual(set(after), {0xAA}, lengths)

    def test_exactly_at_the_end_and_going_on(self) -> None:
        for lengths in ((SIZE, 1), (SIZE, 200), (SIZE - 5, 5, 1), (SIZE - 5, 5, 1000), (10, SIZE - 10, 9)):
            refused, _, after = self.decode(self.stream(*lengths))
            self.assertTrue(refused, lengths)
            self.assertEqual(set(after), {0xAA}, lengths)


if __name__ == "__main__":
    unittest.main()
