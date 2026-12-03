"""The crypto kernels in firmware/crypto on the Z80 harness (tests/crypto_harness.py), each checked against Python:
arithmetic mod 2^255-19 against plain big ints, and each hash's compression against hashlib, by feeding it whole
messages a block at a time. Prints what each costs: T-states per call, per byte for the hashes, the speed at 28 MHz,
and the code, table and RAM bytes it takes."""
from __future__ import annotations

import hashlib
import random
import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import crypto_harness as H  # noqa: E402

P = 2**255 - 19
EDGES = [0, 1, 2, 19, 38, P - 1, P, P + 1, 2 * P, 2**255 - 1, 2**255, 2**256 - 39, 2**256 - 38, 2**256 - 1]
A_AT, B_AT, R_AT, BLOCK_AT = 0xE000, 0xE100, 0xE200, 0xE000
LENGTHS = [0, 1, 3, 55, 56, 63, 64, 65, 111, 112, 119, 120, 127, 128, 129, 200, 256, 1000]
ROWS: list[tuple] = []          # name, fewest T, most T, bytes per call, reads per T, code, tables, RAM


def le(x: int) -> bytes:
    return x.to_bytes(32, "little")


def sizes(kernel: H.Kernel, prefix: str) -> tuple[int, int, int]:
    return tuple(kernel.symbols[f"{prefix}_{part}"] for part in ("CODE", "TABLES", "RAM"))


def reads_per_t(kernel: H.Kernel, label: str, **registers) -> float:
    """Memory reads per T-state over one call: each is a wait state at 28 MHz."""
    kernel.count_reads(True)
    t = kernel.call(label, **registers)
    kernel.count_reads(False)
    return kernel.reads / t


def tearDownModule() -> None:
    if not ROWS:
        return
    print("\n\nCrypto kernels on the Z80N, T-states as the Z80 counts them; '+waits' adds the 28 MHz wait state on")
    print("every opcode fetch and memory read (core 3.0.5).")
    print(f"{'kernel':18}{'T-states per call':>20}{'T/byte':>9}{'at 28 MHz':>24}{'+waits':>18}"
          f"{'code':>7}{'tables':>8}{'RAM':>6}")
    order = ["fe_mul", "fe_sq", "fe_add", "fe_sub", "sha256", "blake2s", "sha512"]
    for name, low, high, per_call, reads, code, tables, ram in sorted(ROWS, key=lambda row: order.index(row[0])):
        span = f"{low:,}" if low == high else f"{low:,}..{high:,}"
        if per_call:
            per_byte = high / per_call
            speed = f"{H.MHZ * 1e6 / per_byte / 1024:.1f} KB/s"
            waits = f"{H.MHZ * 1e6 / (per_byte * (1 + reads)) / 1024:.1f} KB/s"
            print(f"{name:18}{span:>20}{per_byte:>9.0f}{speed:>24}{waits:>18}{code:>7}{tables:>8}{ram:>6}")
        else:
            speed = f"{low / H.MHZ / 1000:.3f}..{high / H.MHZ / 1000:.3f} ms"
            waits = f"{high * (1 + reads) / H.MHZ / 1000:.3f} ms"
            print(f"{name:18}{span:>20}{'':>9}{speed:>24}{waits:>18}{code:>7}{tables:>8}{ram:>6}")
    print("(fe_mul, fe_sq, fe_add and fe_sub share one file: its code, tables and RAM are on each line.)")


@unittest.skipUnless(H.HAVE_ALL, H.WHY_NOT)
class Field(unittest.TestCase):
    """fe_mul, fe_sq, fe_add, fe_sub: every pair of edge and random values, the result checked mod p."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.k = H.Kernel("fe.asm")
        rng = random.Random(25519)
        cls.values = EDGES + [rng.getrandbits(256) for _ in range(16)]
        cls.times: dict[str, list[int]] = {}

    @classmethod
    def tearDownClass(cls) -> None:
        code, tables, ram = sizes(cls.k, "FE")
        cls.k.write(A_AT, le(P - 1))
        cls.k.write(B_AT, le(2**256 - 1))
        for op in ("fe_mul", "fe_sq", "fe_add", "fe_sub"):
            if op in cls.times:
                reads = reads_per_t(cls.k, op, hl=A_AT, de=B_AT, bc=R_AT)
                ROWS.append((op, min(cls.times[op]), max(cls.times[op]), 0, reads, code, tables, ram))

    def run_op(self, op: str, a: int, b: int, out: int = R_AT) -> int:
        self.k.write(A_AT, le(a))
        self.k.write(B_AT, le(b))
        self.times.setdefault(op, []).append(self.k.call(op, hl=A_AT, de=B_AT, bc=out))
        return int.from_bytes(self.k.read(out, 32), "little")

    def check(self, op: str, want) -> None:
        for a in self.values:
            for b in (self.values if op != "fe_sq" else [a]):
                r = self.run_op(op, a, b)
                self.assertEqual(r % P, want(a, b) % P, f"{op}({a:#x}, {b:#x}) = {r:#x}")

    def test_mul(self) -> None:
        self.check("fe_mul", lambda a, b: a * b)

    def test_sq(self) -> None:
        self.check("fe_sq", lambda a, b: a * a)

    def test_add(self) -> None:
        self.check("fe_add", lambda a, b: a + b)

    def test_sub(self) -> None:
        self.check("fe_sub", lambda a, b: a - b)

    def test_result_over_an_input(self) -> None:
        a, b = 2**256 - 1, P + 1
        for op, want in (("fe_mul", a * b), ("fe_sq", a * a), ("fe_add", a + b), ("fe_sub", a - b)):
            for out in (A_AT, B_AT):
                r = self.run_op(op, a, b, out)
                self.assertEqual(r % P, want % P, f"{op} into its own input")


class HashCase:
    """Mixed into each hash's test: its compression, fed whole messages a block at a time; the digest compared with hashlib's."""

    source = ""
    prefix = ""
    block = 64

    @classmethod
    def setUpClass(cls) -> None:
        cls.k = H.Kernel(cls.source)
        cls.times: list[int] = []

    @classmethod
    def tearDownClass(cls) -> None:
        cls.k.write(BLOCK_AT, bytes(range(cls.block)))
        reads = reads_per_t(cls.k, f"{cls.prefix.lower()}_compress", hl=BLOCK_AT)
        ROWS.append((cls.prefix.lower(), min(cls.times), max(cls.times), cls.block, reads, *sizes(cls.k, cls.prefix)))

    def compress(self, block: bytes) -> None:
        self.k.write(BLOCK_AT, block)
        self.times.append(self.k.call(f"{self.prefix.lower()}_compress", hl=BLOCK_AT))

    def messages(self):
        rng = random.Random(self.block)
        for n in LENGTHS + [rng.randrange(2000) for _ in range(4)]:
            yield bytes(rng.getrandbits(8) for _ in range(n))
        for n in (self.block, 3 * self.block - 9):
            yield b"\xff" * n
            yield bytes(n)

    def test_against_hashlib(self) -> None:
        for message in self.messages():
            self.assertEqual(self.digest(message).hex(), self.reference(message).hex(), f"{len(message)} bytes")


@unittest.skipUnless(H.HAVE_ALL, H.WHY_NOT)
class Sha256(HashCase, unittest.TestCase):
    source, prefix, block = "sha256.asm", "SHA256", 64
    IV = (0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19)

    def digest(self, message: bytes) -> bytes:
        state = self.k.symbols["sha256_h"]
        self.k.write(state, struct.pack("<8I", *self.IV))
        padded = message + b"\x80" + bytes((55 - len(message)) % 64) + struct.pack(">Q", 8 * len(message))
        for at in range(0, len(padded), 64):
            self.compress(padded[at:at + 64])
        return struct.pack(">8I", *struct.unpack("<8I", self.k.read(state, 32)))

    reference = staticmethod(lambda m: hashlib.sha256(m).digest())


@unittest.skipUnless(H.HAVE_ALL, H.WHY_NOT)
class Blake2s(HashCase, unittest.TestCase):
    source, prefix, block = "blake2s.asm", "BLAKE2S", 64
    IV = (0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19)

    def digest(self, message: bytes) -> bytes:
        s = self.k.symbols
        self.k.write(s["blake2s_h"], struct.pack("<8I", self.IV[0] ^ 0x01010020, *self.IV[1:]))   # 32-byte digest, no key
        blocks = [message[at:at + 64] for at in range(0, max(len(message), 1), 64)]
        done = 0
        for i, block in enumerate(blocks):
            done += len(block)
            self.k.write(s["blake2s_t"], struct.pack("<Q", done))
            self.k.write(s["blake2s_f"], bytes([i == len(blocks) - 1]))
            self.compress(block.ljust(64, b"\0"))
        return self.k.read(s["blake2s_h"], 32)

    reference = staticmethod(lambda m: hashlib.blake2s(m, digest_size=32).digest())


@unittest.skipUnless(H.HAVE_ALL, H.WHY_NOT)
class Sha512(HashCase, unittest.TestCase):
    source, prefix, block = "sha512.asm", "SHA512", 128
    IV = (0x6a09e667f3bcc908, 0xbb67ae8584caa73b, 0x3c6ef372fe94f82b, 0xa54ff53a5f1d36f1,
          0x510e527fade682d1, 0x9b05688c2b3e6c1f, 0x1f83d9abfb41bd6b, 0x5be0cd19137e2179)

    def digest(self, message: bytes) -> bytes:
        state = self.k.symbols["sha512_h"]
        self.k.write(state, struct.pack("<8Q", *self.IV))
        padded = message + b"\x80" + bytes((111 - len(message)) % 128) + (8 * len(message)).to_bytes(16, "big")
        for at in range(0, len(padded), 128):
            self.compress(padded[at:at + 128])
        return struct.pack(">8Q", *struct.unpack("<8Q", self.k.read(state, 64)))

    reference = staticmethod(lambda m: hashlib.sha512(m).digest())


if __name__ == "__main__":
    unittest.main()
